import os
import faiss
import uuid
import shutil
import json
import re
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_groq import ChatGroq
from langchain.chains import RetrievalQA
from deep_translator import GoogleTranslator
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from xml.sax.saxutils import escape
from pydantic import BaseModel

# Load environment variables
load_dotenv()

# Initialize FastAPI
app = FastAPI()

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create upload folder
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Create static folder for PDF outputs
os.makedirs("static", exist_ok=True)

# Initialize LLM
llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0,
    groq_api_key=os.getenv("GROQ_API_KEY")
)

# Initialize embeddings
embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2"
)

# Mount static files (after directory is created)
app.mount("/static", StaticFiles(directory="static"), name="static")

# Prompts
SUMMARY_PROMPT = """You are a legal analysis AI.
Return output exactly in this structure:

Document Overview:
(text)

Key Legislative Actions:
- item
- item
- item

Important Implications:
- item
- item

Summary:
(8-10 sentences)"""

REPORT_PROMPT = """You are an expert legal analyst.
Produce a structured legal report.
Sections must appear exactly in this order:

Document Overview
Legislative Clauses
Authorities and Obligations
Regulatory Changes
Policy Impact
Risk Analysis
Programs Affected
Governance Implications
Final Interpretation"""

class TranslationRequest(BaseModel):
    text: str
    target_lang: str

def build_rag(text):
    """Build RAG chain from text"""
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200
    )
    docs = text_splitter.create_documents([text])
    
    # Create vector store
    vectorstore = FAISS.from_documents(docs, embeddings)
    
    # Create retrieval QA chain
    qa = RetrievalQA.from_llm(
        llm=llm,
        retriever=vectorstore.as_retriever()
    )
    return qa

def format_text(text):
    """Format text for PDF output"""
    # Remove carriage returns
    text = re.sub(r"\r", "", text)
    
    # Normalize multiple newlines
    text = re.sub(r"\n{3,}", "\n\n", text)
    
    # Ensure headers are properly formatted
    headers = [
        "Document Overview", "Key Legislative Actions", "Important Implications",
        "Summary", "Legislative Clauses", "Authorities and Obligations",
        "Regulatory Changes", "Policy Impact", "Risk Analysis",
        "Programs Affected", "Governance Implications", "Final Interpretation"
    ]
    
    for header in headers:
        # More robust header formatting
        text = re.sub(rf"(?i){re.escape(header)}", f"\n\n{header}\n", text)
    
    # Convert numbered lists to bullet points
    text = re.sub(r"\n\s*\d+\.\s+", r"\n• ", text)
    text = re.sub(r"\n\s*-\s+", r"\n• ", text)
    
    return text.strip()

def create_pdf(content, filename):
    """Create PDF from formatted content"""
    os.makedirs("static", exist_ok=True)
    filepath = f"static/{filename}"
    
    # Create PDF document
    doc = SimpleDocTemplate(filepath, pagesize=letter)
    styles = getSampleStyleSheet()
    
    # Create custom styles
    normal_style = styles["Normal"]
    heading_style = styles["Heading2"]
    
    story = []
    
    # Headers for detection
    headers = [
        "Document Overview", "Key Legislative Actions", "Important Implications",
        "Summary", "Legislative Clauses", "Authorities and Obligations",
        "Regulatory Changes", "Policy Impact", "Risk Analysis",
        "Programs Affected", "Governance Implications", "Final Interpretation"
    ]
    
    # Process content
    paragraphs = content.split("\n\n")
    
    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        
        # Check if this paragraph is a header
        is_header = any(paragraph.startswith(h) for h in headers)
        
        if is_header:
            # Add header
            story.append(Paragraph(f"<b>{paragraph}</b>", heading_style))
        else:
            # Add regular paragraph
            lines = paragraph.split("\n")
            for line in lines:
                if line.strip():
                    # Escape XML special characters
                    safe_line = escape(line.strip())
                    story.append(Paragraph(safe_line, normal_style))
        
        # Add space after paragraph
        story.append(Spacer(1, 12))
    
    # Build PDF
    doc.build(story)
    return filepath

@app.post("/preview")
async def preview(file: UploadFile = File(...)):
    """Preview document content"""
    try:
        file_id = str(uuid.uuid4())
        file_path = f"{UPLOAD_FOLDER}/{file_id}.pdf"
        
        # Save uploaded file
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Load and extract text
        loader = PyPDFLoader(file_path)
        docs = loader.load()
        text = "\n".join([doc.page_content for doc in docs])
        
        return {"text": text[:4000]}  # Return first 4000 chars
        
    except Exception as e:
        return {"error": str(e)}

@app.post("/extract_insights")
async def extract_insights(text_content: str = Form(...)):
    """Extract key insights from document"""
    try:
        qa = build_rag(text_content)
        
        prompt = """Extract all key legislative clauses from the document 
                   as a detailed list of bullet points."""
        
        result = qa.invoke({"query": prompt})
        clauses = [x.strip() for x in result["result"].split("\n") if x.strip()]
        
        return {"core_insights": clauses, "count": len(clauses)}
        
    except Exception as e:
        return {"error": str(e)}

@app.post("/summarize_stream")
async def summarize_stream(text_to_summarize: str = Form(...)):
    """Generate summary with streaming response"""
    try:
        qa = build_rag(text_to_summarize)
        
        async def generate():
            # Send progress update
            progress_data = {"progress": "Analyzing document..."}
            yield f"data: {json.dumps(progress_data)}\n\n"
            
            # Generate summary
            result = qa.invoke({"query": SUMMARY_PROMPT})
            formatted_result = format_text(result["result"])
            
            # Create PDF
            filename = f"summary_{uuid.uuid4()}.pdf"
            pdf_path = create_pdf(formatted_result, filename)
            
            # Get just the filename for URL
            pdf_filename = os.path.basename(pdf_path)
            
            # Send final result with summary and PDF URL
            final_data = {
                "done": True,
                "summary": formatted_result,
                "pdf_url": f"/static/{pdf_filename}"
            }
            yield f"data: {json.dumps(final_data)}\n\n"
        
        return StreamingResponse(generate(), media_type="text/event-stream")
        
    except Exception as e:
        return {"error": str(e)}

@app.post("/translate")
async def translate(req: TranslationRequest):
    """Translate text to target language"""
    try:
        translator = GoogleTranslator(source="auto", target=req.target_lang)
        translated = translator.translate(req.text)
        return {"translated_text": translated}
    except Exception as e:
        return {"error": str(e)}

@app.post("/generate_comprehensive_report")
async def generate_report(
    text_content: str = Form(...),
    include_summary: str = Form(...),
    include_clauses: str = Form(...)
):
    """Generate comprehensive report"""
    try:
        qa = build_rag(text_content)
        
        # Generate report
        result = qa.invoke({"query": REPORT_PROMPT})
        formatted_result = format_text(result["result"])
        
        # Create PDF
        filename = f"report_{uuid.uuid4()}.pdf"
        pdf_path = create_pdf(formatted_result, filename)
        
        # Get just the filename for URL
        pdf_filename = os.path.basename(pdf_path)
        
        return {
            "success": True,
            "pdf_url": f"/static/{pdf_filename}"
        }
        
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "python_version": "3.11.5"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)