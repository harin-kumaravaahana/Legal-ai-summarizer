# streamlit_app.py
import streamlit as st
import requests
import json
import time
from PIL import Image
import io
import base64
import os
from datetime import datetime

# Configuration
API_BASE_URL = "http://localhost:8000"  # Update this with your FastAPI server URL

# Page configuration
st.set_page_config(
    page_title="Legal Document Analyzer",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        color: #1E3A8A;
        text-align: center;
        margin-bottom: 1rem;
    }
    .sub-header {
        font-size: 1.5rem;
        color: #2563EB;
        margin-bottom: 1rem;
    }
    .info-box {
        background-color: #EFF6FF;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #2563EB;
        margin-bottom: 1rem;
    }
    .success-box {
        background-color: #D1FAE5;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #10B981;
        margin-bottom: 1rem;
    }
    .warning-box {
        background-color: #FEF3C7;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #F59E0B;
        margin-bottom: 1rem;
    }
    .stButton button {
        background-color: #2563EB;
        color: white;
        border-radius: 0.375rem;
        padding: 0.5rem 1rem;
        font-weight: 600;
    }
    .stButton button:hover {
        background-color: #1E3A8A;
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if 'uploaded_text' not in st.session_state:
    st.session_state.uploaded_text = None
if 'summary' not in st.session_state:
    st.session_state.summary = None
if 'summary_pdf_url' not in st.session_state:
    st.session_state.summary_pdf_url = None
if 'insights' not in st.session_state:
    st.session_state.insights = None
if 'report_pdf_url' not in st.session_state:
    st.session_state.report_pdf_url = None
if 'translated_text' not in st.session_state:
    st.session_state.translated_text = None

def check_api_health():
    """Check if API is available"""
    try:
        response = requests.get(f"{API_BASE_URL}/health", timeout=5)
        return response.status_code == 200
    except:
        return False

def upload_file(file):
    """Upload file to API for preview"""
    files = {"file": (file.name, file.getvalue(), "application/pdf")}
    try:
        response = requests.post(f"{API_BASE_URL}/preview", files=files)
        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"Upload failed with status code: {response.status_code}")
            return None
    except Exception as e:
        st.error(f"Error uploading file: {str(e)}")
        return None

def extract_insights(text):
    """Extract insights from text"""
    try:
        data = {"text_content": text}
        response = requests.post(f"{API_BASE_URL}/extract_insights", data=data)
        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"Insight extraction failed: {response.status_code}")
            return None
    except Exception as e:
        st.error(f"Error extracting insights: {str(e)}")
        return None

def generate_summary_stream(text):
    """Generate summary with streaming"""
    try:
        with st.spinner("Generating summary..."):
            data = {"text_to_summarize": text}
            response = requests.post(
                f"{API_BASE_URL}/summarize_stream",
                data=data,
                stream=True
            )
            
            if response.status_code == 200:
                progress_placeholder = st.empty()
                
                for line in response.iter_lines():
                    if line:
                        line = line.decode('utf-8')
                        if line.startswith('data: '):
                            data = json.loads(line[6:])
                            
                            if 'progress' in data:
                                progress_placeholder.info(data['progress'])
                            elif 'done' in data and data['done']:
                                progress_placeholder.empty()
                                return {
                                    'summary': data['summary'],
                                    'pdf_url': data['pdf_url']
                                }
            else:
                st.error(f"Summary generation failed: {response.status_code}")
                return None
    except Exception as e:
        st.error(f"Error generating summary: {str(e)}")
        return None

def generate_report(text, include_summary, include_clauses):
    """Generate comprehensive report"""
    try:
        with st.spinner("Generating comprehensive report..."):
            data = {
                "text_content": text,
                "include_summary": "true" if include_summary else "false",
                "include_clauses": "true" if include_clauses else "false"
            }
            response = requests.post(f"{API_BASE_URL}/generate_comprehensive_report", data=data)
            
            if response.status_code == 200:
                result = response.json()
                if result.get('success'):
                    return result.get('pdf_url')
                else:
                    st.error(result.get('error', 'Unknown error'))
                    return None
            else:
                st.error(f"Report generation failed: {response.status_code}")
                return None
    except Exception as e:
        st.error(f"Error generating report: {str(e)}")
        return None

def translate_text(text, target_lang):
    """Translate text to target language"""
    try:
        data = {
            "text": text,
            "target_lang": target_lang
        }
        response = requests.post(f"{API_BASE_URL}/translate", json=data)
        
        if response.status_code == 200:
            result = response.json()
            return result.get('translated_text')
        else:
            st.error(f"Translation failed: {response.status_code}")
            return None
    except Exception as e:
        st.error(f"Error translating text: {str(e)}")
        return None

def display_pdf(pdf_url):
    """Display PDF in Streamlit"""
    try:
        response = requests.get(f"{API_BASE_URL}{pdf_url}")
        if response.status_code == 200:
            base64_pdf = base64.b64encode(response.content).decode('utf-8')
            pdf_display = f'<iframe src="data:application/pdf;base64,{base64_pdf}" width="700" height="500" type="application/pdf"></iframe>'
            st.markdown(pdf_display, unsafe_allow_html=True)
        else:
            st.error("Could not load PDF")
    except Exception as e:
        st.error(f"Error displaying PDF: {str(e)}")

# Main app
def main():
    # Sidebar
    with st.sidebar:
        st.image("https://img.icons8.com/color/96/000000/legal-hammer.png", width=80)
        st.title("⚖️ Legal Analyzer")
        st.markdown("---")
        
        # API Health Check
        if check_api_health():
            st.success("✅ API Connected")
        else:
            st.error("❌ API Disconnected")
            st.info(f"Make sure FastAPI server is running at {API_BASE_URL}")
        
        st.markdown("---")
        st.markdown("### About")
        st.markdown("""
        This tool helps you analyze legal documents:
        - 📄 Extract key insights
        - 📝 Generate summaries
        - 📊 Create comprehensive reports
        - 🌐 Translate content
        """)
        
        st.markdown("---")
        st.markdown("### Instructions")
        st.markdown("""
        1. Upload a PDF document
        2. Preview the content
        3. Choose analysis type
        4. Download results as PDF
        """)

    # Main content
    st.markdown('<h1 class="main-header">⚖️ Legal Document Intelligence Platform</h1>', unsafe_allow_html=True)
    
    # File upload section
    st.markdown('<h2 class="sub-header">📄 Document Upload</h2>', unsafe_allow_html=True)
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        uploaded_file = st.file_uploader("Choose a PDF file", type=['pdf'])
        
        if uploaded_file is not None:
            # Save file info
            file_details = {
                "Filename": uploaded_file.name,
                "File size": f"{uploaded_file.size / 1024:.2f} KB"
            }
            st.json(file_details)
            
            # Upload and preview button
            if st.button("🔍 Preview Document", use_container_width=True):
                with st.spinner("Uploading and processing..."):
                    result = upload_file(uploaded_file)
                    if result and 'text' in result:
                        st.session_state.uploaded_text = result['text']
                        st.success("Document uploaded successfully!")
                    elif result and 'error' in result:
                        st.error(f"Error: {result['error']}")
    
    with col2:
        if st.session_state.uploaded_text:
            st.markdown('<div class="success-box">✅ Document ready for analysis</div>', unsafe_allow_html=True)
            
            # Clear document button
            if st.button("🗑️ Clear Document", use_container_width=True):
                st.session_state.uploaded_text = None
                st.session_state.summary = None
                st.session_state.summary_pdf_url = None
                st.session_state.insights = None
                st.session_state.report_pdf_url = None
                st.rerun()
    
    # Document preview
    if st.session_state.uploaded_text:
        st.markdown("---")
        st.markdown('<h2 class="sub-header">📖 Document Preview</h2>', unsafe_allow_html=True)
        
        with st.expander("Show/Hide Preview", expanded=False):
            st.text_area("Document Content", st.session_state.uploaded_text, height=300)
    
    # Analysis tabs
    if st.session_state.uploaded_text:
        st.markdown("---")
        tabs = st.tabs(["🔍 Extract Insights", "📝 Generate Summary", "📊 Comprehensive Report", "🌐 Translate"])
        
        # Tab 1: Extract Insights
        with tabs[0]:
            st.markdown('<h3 class="sub-header">Extract Key Legislative Clauses</h3>', unsafe_allow_html=True)
            
            if st.button("🔍 Extract Insights", key="extract_insights_btn", use_container_width=True):
                result = extract_insights(st.session_state.uploaded_text)
                if result and 'core_insights' in result:
                    st.session_state.insights = result['core_insights']
                    st.markdown('<div class="success-box">✅ Insights extracted successfully!</div>', unsafe_allow_html=True)
                elif result and 'error' in result:
                    st.error(f"Error: {result['error']}")
            
            if st.session_state.insights:
                st.markdown("### 📋 Extracted Clauses")
                st.markdown(f"*Total: {len(st.session_state.insights)} clauses*")
                
                for i, insight in enumerate(st.session_state.insights, 1):
                    st.markdown(f"**{i}.** {insight}")
        
        # Tab 2: Generate Summary
        with tabs[1]:
            st.markdown('<h3 class="sub-header">Generate Document Summary</h3>', unsafe_allow_html=True)
            
            col1, col2 = st.columns([1, 1])
            
            with col1:
                if st.button("📝 Generate Summary", key="generate_summary_btn", use_container_width=True):
                    result = generate_summary_stream(st.session_state.uploaded_text)
                    if result:
                        st.session_state.summary = result['summary']
                        st.session_state.summary_pdf_url = result['pdf_url']
                        st.success("Summary generated successfully!")
            
            with col2:
                if st.session_state.summary_pdf_url:
                    # Download button for PDF
                    pdf_url_full = f"{API_BASE_URL}{st.session_state.summary_pdf_url}"
                    st.markdown(f'<a href="{pdf_url_full}" target="_blank" style="text-decoration: none;"><button style="background-color: #10B981; color: white; padding: 0.5rem 1rem; border: none; border-radius: 0.375rem; cursor: pointer; width: 100%;">📥 Download Summary PDF</button></a>', unsafe_allow_html=True)
            
            if st.session_state.summary:
                st.markdown("### 📄 Generated Summary")
                st.markdown(st.session_state.summary)
                
                if st.session_state.summary_pdf_url:
                    st.markdown("### 👁️ PDF Preview")
                    display_pdf(st.session_state.summary_pdf_url)
        
        # Tab 3: Comprehensive Report
        with tabs[2]:
            st.markdown('<h3 class="sub-header">Generate Comprehensive Legal Report</h3>', unsafe_allow_html=True)
            
            # Options
            col1, col2 = st.columns(2)
            with col1:
                include_summary = st.checkbox("Include Summary", value=True)
            with col2:
                include_clauses = st.checkbox("Include Clauses", value=True)
            
            col1, col2 = st.columns([1, 1])
            
            with col1:
                if st.button("📊 Generate Report", key="generate_report_btn", use_container_width=True):
                    pdf_url = generate_report(
                        st.session_state.uploaded_text,
                        include_summary,
                        include_clauses
                    )
                    if pdf_url:
                        st.session_state.report_pdf_url = pdf_url
                        st.success("Report generated successfully!")
            
            with col2:
                if st.session_state.report_pdf_url:
                    # Download button for PDF
                    pdf_url_full = f"{API_BASE_URL}{st.session_state.report_pdf_url}"
                    st.markdown(f'<a href="{pdf_url_full}" target="_blank" style="text-decoration: none;"><button style="background-color: #10B981; color: white; padding: 0.5rem 1rem; border: none; border-radius: 0.375rem; cursor: pointer; width: 100%;">📥 Download Report PDF</button></a>', unsafe_allow_html=True)
            
            if st.session_state.report_pdf_url:
                st.markdown("### 👁️ Report PDF Preview")
                display_pdf(st.session_state.report_pdf_url)
        
        # Tab 4: Translate
        with tabs[3]:
            st.markdown('<h3 class="sub-header">Translate Document Content</h3>', unsafe_allow_html=True)
            
            # Language selection
            languages = {
                'Spanish': 'es',
                'French': 'fr',
                'German': 'de',
                'Italian': 'it',
                'Portuguese': 'pt',
                'Dutch': 'nl',
                'Russian': 'ru',
                'Chinese (Simplified)': 'zh-CN',
                'Japanese': 'ja',
                'Arabic': 'ar',
                'Hindi': 'hi'
            }
            
            selected_lang = st.selectbox("Select target language", list(languages.keys()))
            
            # Text to translate
            text_to_translate = st.text_area(
                "Text to translate",
                value=st.session_state.summary if st.session_state.summary else "",
                height=200
            )
            
            col1, col2 = st.columns([1, 1])
            
            with col1:
                if st.button("🌐 Translate", key="translate_btn", use_container_width=True):
                    if text_to_translate:
                        translated = translate_text(text_to_translate, languages[selected_lang])
                        if translated:
                            st.session_state.translated_text = translated
                            st.success("Translation complete!")
                    else:
                        st.warning("Please enter text to translate")
            
            with col2:
                if st.session_state.translated_text:
                    # Download translated text
                    st.download_button(
                        label="📥 Download Translation",
                        data=st.session_state.translated_text,
                        file_name=f"translated_{selected_lang}.txt",
                        mime="text/plain",
                        use_container_width=True
                    )
            
            if st.session_state.translated_text:
                st.markdown("### Translated Text")
                st.markdown(f"**Language:** {selected_lang}")
                st.text_area("Translation", st.session_state.translated_text, height=250)
    
    else:
        # Welcome message when no document is uploaded
        st.markdown("---")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.markdown("""
            <div style="text-align: center; padding: 2rem;">
                <h3>📤 Step 1</h3>
                <p>Upload your legal document</p>
            </div>
            """, unsafe_allow_html=True)
        
        with col2:
            st.markdown("""
            <div style="text-align: center; padding: 2rem;">
                <h3>⚙️ Step 2</h3>
                <p>Choose analysis type</p>
            </div>
            """, unsafe_allow_html=True)
        
        with col3:
            st.markdown("""
            <div style="text-align: center; padding: 2rem;">
                <h3>📥 Step 3</h3>
                <p>Download results as PDF</p>
            </div>
            """, unsafe_allow_html=True)

if __name__ == "__main__":
    main()