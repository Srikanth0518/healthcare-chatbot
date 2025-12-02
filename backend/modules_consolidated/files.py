from fastapi import APIRouter, File, UploadFile, HTTPException, Form
from pydantic import BaseModel
from typing import List, Optional
import PyPDF2
from PIL import Image
import os
import faiss
from datetime import datetime
import sys
from pdf2image import convert_from_path
import tempfile
import pdfplumber
# Try to import PyMuPDF, make it optional if it fails
try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError as e:
    print(f"⚠️ PyMuPDF import failed: {e}")
    print("💡 PDF processing with PyMuPDF will be disabled. Using pdfplumber as fallback.")
    PYMUPDF_AVAILABLE = False
    fitz = None
import pandas as pd
import numpy as np
from dotenv import load_dotenv

# Load .env file FIRST
load_dotenv()

from groq import Groq

# Fix OpenMP conflict for EasyOCR on Windows
os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'

# Add parent directory to path for config import
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import settings

router = APIRouter()

class FileInfo(BaseModel):
    file_id: Optional[str] = None
    filename: str
    file_type: str
    file_size: int
    processed: bool
    extracted_text: Optional[str] = None
    summary: Optional[str] = None
    timestamp: str

class FileQuery(BaseModel):
    file_id: str
    question: str
    action: str = "analyze"  # analyze, search, summarize

class FileProcessingService:
    def __init__(self):
        self.supported_image_formats = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.gif'}
        self.supported_document_formats = {'.pdf', '.txt'}
        self.processed_files = {}  # In-memory storage
        self.groq_client = None
        self.init_groq_client()
    
    def init_groq_client(self):
        try:
            if settings.GROQ_API_KEY:
                self.groq_client = Groq(api_key=settings.GROQ_API_KEY)
                print("✅ Groq client initialized for file processing")
            else:
                print("⚠️ Groq API key not found")
        except Exception as e:
            print(f"❌ Error initializing Groq client: {e}")
            self.groq_client = None
    
    async def save_uploaded_file(self, file_content: bytes, filename: str) -> str:
        try:
            os.makedirs("uploads", exist_ok=True)
            file_path = os.path.join("uploads", filename)
            with open(file_path, 'wb') as f:
                f.write(file_content)
            return file_path
        except Exception as e:
            print(f"❌ Error saving file {filename}: {e}")
            raise
    
    def extract_text_from_pdf(self, file_path: str) -> str:
        try:
            print(f"📄 Attempting to extract text from PDF: {file_path}")
            
            # Method 1: PyPDF2
            text = self.extract_with_pypdf2(file_path)
            if text and text.strip() and len(text.strip()) > 50:
                print(f"✅ PyPDF2 extracted {len(text)} characters")
                return text.strip()
            
            # Method 2: pdfplumber
            text = self.extract_with_pdfplumber(file_path)
            if text and text.strip() and len(text.strip()) > 50:
                print(f"✅ pdfplumber extracted {len(text)} characters")
                return text.strip()
            
            # Method 3: PyMuPDF
            text = self.extract_with_pymupdf(file_path)
            if text and text.strip() and len(text.strip()) > 50:
                print(f"✅ PyMuPDF extracted {len(text)} characters")
                return text.strip()
            
            # If no substantial text was extracted with any method, try EasyOCR
            print("📄 No substantial text found in PDF - trying EasyOCR for image-based content...")
            ocr_text = self.extract_text_from_pdf_with_ocr(file_path)
            if ocr_text and ocr_text.strip() and len(ocr_text.strip()) > 50:
                print(f"✅ EasyOCR extracted {len(ocr_text)} characters")
                return ocr_text
            
            # If EasyOCR also fails, provide helpful message
            print("📄 No text found in PDF - appears to be image-based or corrupted")
            return self.generate_no_ocr_message(file_path)
            
        except Exception as e:
            print(f"❌ Error extracting PDF text: {e}")
            return f"Error processing PDF file: {str(e)}. Please ensure the PDF is not corrupted."
    
    def extract_with_pypdf2(self, file_path: str) -> str:
        try:
            text = ""
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                for i, page in enumerate(pdf_reader.pages):
                    try:
                        page_text = page.extract_text()
                        if page_text and page_text.strip():
                            text += page_text + "\n"
                    except Exception:
                        continue
            return text.strip() if text.strip() else ""
        except Exception:
            return ""
    
    def extract_with_pdfplumber(self, file_path: str) -> str:
        try:
            text = ""
            with pdfplumber.open(file_path) as pdf:
                for i, page in enumerate(pdf.pages):
                    try:
                        page_text = page.extract_text()
                        if page_text and page_text.strip():
                            text += page_text + "\n"
                    except Exception:
                        continue
            return text.strip() if text.strip() else ""
        except ImportError:
            return ""
        except Exception:
            return ""
    
    def extract_with_pymupdf(self, file_path: str) -> str:
        try:
            text = ""
            doc = fitz.open(file_path)
            for i in range(len(doc)):
                try:
                    page = doc.load_page(i)
                    page_text = page.get_text()
                    if page_text and page_text.strip():
                        text += page_text + "\n"
                except Exception:
                    continue
            doc.close()
            return text.strip() if text.strip() else ""
        except ImportError:
            return ""
        except Exception:
            return ""
    
    def generate_no_ocr_message(self, file_path: str) -> str:
        try:
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                page_count = len(pdf_reader.pages)
            return f"""📄 PDF Analysis Complete
- Pages: {page_count}
- Type: Image-based or scanned PDF
- Text extraction: Not possible without OCR

Alternative Solutions:
1. 📝 Convert to text-based PDF using online tools
2. 🖼️ Upload as image files
3. ⌨️ Copy and paste text manually
4. 🔧 Enable OCR with Tesseract and Poppler"""
        except Exception:
            return "PDF uploaded but appears to be image-based. Text extraction requires OCR setup."
    
    def preprocess_image_for_ocr(self, image):
        """Enhance image quality for better OCR results"""
        try:
            from PIL import ImageEnhance, ImageFilter, ImageOps
            
            # Convert to RGB first if needed, then to grayscale
            if image.mode != 'RGB':
                image = image.convert('RGB')
            image = image.convert('L')
            
            # Auto-contrast to improve text visibility
            image = ImageOps.autocontrast(image)
            
            # Moderate contrast enhancement
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(1.5)
            
            # Moderate sharpness enhancement
            enhancer = ImageEnhance.Sharpness(image)
            image = enhancer.enhance(1.3)
            
            # Optional: Apply slight gaussian blur to reduce noise (smaller filter)
            # image = image.filter(ImageFilter.GaussianBlur(radius=0.5))
            
            return image
        except Exception as e:
            print(f"⚠️ Image preprocessing failed: {e}, using original")
            return image
    
    def extract_text_from_pdf_with_ocr(self, file_path: str) -> str:
        """Extract text from PDF using EasyOCR with enhanced preprocessing"""
        try:
            print("🔍 Converting PDF to images for EasyOCR...")
            
            # Try PyMuPDF first (no Poppler dependency)
            pages = self.convert_pdf_to_images_pymupdf(file_path)
            
            # Fallback to pdf2image if PyMuPDF fails
            if not pages:
                try:
                    pages = convert_from_path(file_path, dpi=300, first_page=1, last_page=5)  # Higher DPI, more pages
                except Exception as pdf2image_error:
                    print(f"⚠️ Both PDF conversion methods failed: {pdf2image_error}")
                    return "PDF to image conversion failed. This may be due to missing Poppler or corrupted PDF."
            
            if not pages:
                return "No pages could be extracted for OCR."
            
            # Use EasyOCR
            try:
                print("🤖 Initializing EasyOCR...")
                import easyocr
                
                # Initialize EasyOCR with better settings
                reader = easyocr.Reader(['en'], gpu=False, verbose=False)
                print("✅ EasyOCR initialized")
                
                extracted_text = ""
                successful_pages = 0
                total_chars = 0
                
                for i, page in enumerate(pages):
                    try:
                        print(f"📖 Processing page {i+1}/{len(pages)} with EasyOCR...")
                        
                        # Try multiple OCR approaches for better results
                        page_text = ""
                        
                        # Approach 1: Original image
                        try:
                            page_array = np.array(page)
                            results = reader.readtext(page_array, detail=0, paragraph=True, width_ths=0.7, height_ths=0.7)
                            if results:
                                page_text = ' '.join(results)
                                print(f"🔍 Original image: {len(results)} text blocks, {len(page_text)} chars")
                        except Exception as e:
                            print(f"⚠️ Original image OCR failed: {e}")
                        
                        # Approach 2: Preprocessed image if first approach didn't work well
                        if len(page_text.strip()) < 50:
                            try:
                                processed_page = self.preprocess_image_for_ocr(page)
                                page_array = np.array(processed_page)
                                results = reader.readtext(page_array, detail=0, paragraph=True, width_ths=0.7, height_ths=0.7)
                                if results:
                                    processed_text = ' '.join(results)
                                    if len(processed_text) > len(page_text):
                                        page_text = processed_text
                                    print(f"🔍 Preprocessed image: {len(results)} text blocks, {len(processed_text)} chars")
                            except Exception as e:
                                print(f"⚠️ Preprocessed image OCR failed: {e}")
                        
                        # Approach 3: Try with different EasyOCR settings
                        if len(page_text.strip()) < 50:
                            try:
                                page_array = np.array(page)
                                results = reader.readtext(page_array, detail=0, paragraph=False, width_ths=0.5, height_ths=0.5)
                                if results:
                                    alt_text = ' '.join(results)
                                    if len(alt_text) > len(page_text):
                                        page_text = alt_text
                                    print(f"🔍 Alternative settings: {len(results)} text blocks, {len(alt_text)} chars")
                            except Exception as e:
                                print(f"⚠️ Alternative settings OCR failed: {e}")
                        
                        print(f"🔍 Final result for page {i+1}: {len(page_text)} characters")
                        
                        if page_text.strip():
                            extracted_text += f"\n--- Page {i+1} ---\n{page_text.strip()}\n"
                            successful_pages += 1
                            total_chars += len(page_text)
                            print(f"✅ EasyOCR extracted {len(page_text)} characters from page {i+1}")
                            # Print first 100 chars for debugging
                            print(f"📝 Sample text: {page_text.strip()[:100]}...")
                        else:
                            print(f"⚠️ No text found on page {i+1}")
                            
                    except Exception as page_error:
                        print(f"⚠️ EasyOCR failed for page {i+1}: {page_error}")
                        continue
                
                if extracted_text.strip() and total_chars > 10:
                    print(f"✅ EasyOCR completed: {total_chars} characters from {successful_pages}/{len(pages)} pages")
                    print(f"📝 First 200 chars of extracted text: {extracted_text.strip()[:200]}...")
                    return extracted_text.strip()
                else:
                    print(f"⚠️ EasyOCR found minimal text: {total_chars} chars from {successful_pages} pages")
                    # Don't return a generic message - let the calling function handle this
                    return ""
                    
            except Exception as easyocr_error:
                print(f"❌ EasyOCR failed: {easyocr_error}")
                return f"EasyOCR processing failed: {str(easyocr_error)}. Please ensure compatible versions of torch and easyocr are installed."
                
        except Exception as e:
            print(f"❌ OCR processing failed: {e}")
            return f"OCR processing failed: {str(e)}"
    
    def convert_pdf_to_images_pymupdf(self, file_path: str) -> list:
        """Convert PDF to images using PyMuPDF (no Poppler dependency)"""
        try:
            import fitz  # PyMuPDF
            from PIL import Image
            import io
            
            print("🔄 Converting PDF to images using PyMuPDF...")
            
            doc = fitz.open(file_path)
            pages = []
            
            # Process up to 5 pages for OCR
            max_pages = min(5, len(doc))
            
            for page_num in range(max_pages):
                page = doc.load_page(page_num)
                
                # Convert page to high-quality image for better OCR
                mat = fitz.Matrix(2.0, 2.0)  # 2x zoom for better OCR quality (balanced resolution)
                pix = page.get_pixmap(matrix=mat, alpha=False)  # No alpha channel for better OCR
                
                # Convert to PIL Image
                img_data = pix.tobytes("ppm")
                img = Image.open(io.BytesIO(img_data))
                pages.append(img)
                
                print(f"✅ Converted page {page_num + 1} to image ({img.size[0]}x{img.size[1]}) using PyMuPDF")
            
            doc.close()
            print(f"✅ PyMuPDF converted {len(pages)} pages to high-resolution images")
            return pages
            
        except ImportError:
            print("⚠️ PyMuPDF not available for PDF to image conversion")
            return []
        except Exception as e:
            print(f"⚠️ PyMuPDF conversion failed: {e}")
            return []
    
    def extract_text_from_image(self, file_path: str) -> str:
        """Extract text from image using EasyOCR"""
        try:
            print(f"🖼️ Processing image with EasyOCR: {file_path}")
            
            # Load image
            image = Image.open(file_path).convert('RGB')
            
            # Use EasyOCR
            try:
                import easyocr
                
                print("🤖 Initializing EasyOCR...")
                reader = easyocr.Reader(['en'], gpu=False, verbose=False)
                image_array = np.array(image)
                results = reader.readtext(image_array, detail=0)
                
                if results:
                    text = ' '.join(results)
                    if text.strip():
                        print(f"✅ EasyOCR extracted {len(text)} characters from image")
                        return text.strip()
                    else:
                        return "No text found in image. The image may not contain readable text."
                else:
                    return "No text found in image. The image may not contain readable text."
                    
            except Exception as easyocr_error:
                print(f"❌ EasyOCR failed: {easyocr_error}")
                return f"EasyOCR processing failed: {str(easyocr_error)}. Please ensure compatible versions of torch and easyocr are installed."
            
        except Exception as e:
            print(f"❌ Error processing image: {e}")
            return f"Error processing image: {str(e)}"
    
    def extract_text_from_file(self, file_path: str, file_extension: str) -> str:
        try:
            if file_extension.lower() == '.pdf':
                result = self.extract_text_from_pdf(file_path)
                if not result or result.strip() == "":
                    return self.extract_text_from_pdf_with_ocr(file_path)
                return result
            elif file_extension.lower() in self.supported_image_formats:
                return self.extract_text_from_image(file_path)
            elif file_extension.lower() == '.txt':
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    return f.read().strip() if f.read().strip() else "Text file appears to be empty."
            return f"File type {file_extension} not supported."
        except Exception:
            return "Error processing file."
    
    def is_supported_format(self, filename: str) -> bool:
        _, ext = os.path.splitext(filename.lower())
        return ext in (self.supported_image_formats | self.supported_document_formats)
    
    def get_file_info(self, file_path: str) -> tuple:
        try:
            file_size = os.path.getsize(file_path)
            _, ext = os.path.splitext(file_path.lower())
            if ext == '.pdf':
                file_type = 'document'
            elif ext in self.supported_image_formats:
                file_type = 'image'
            elif ext == '.txt':
                file_type = 'text'
            else:
                file_type = 'unknown'
            return file_type, file_size
        except Exception:
            return 'unknown', 0
    
    def ai_summarize(self, text: str) -> str:
        try:
            if not self.groq_client or len(text) < 100:
                return self.simple_summarize(text)
            prompt = f"Summarize the following medical document in 2-3 sentences:\n{text}\nSummary:"
            response = self.groq_client.chat.completions.create(
                model=settings.GROQ_MODEL,
                messages=[{"role": "system", "content": "You are a medical document summarization assistant."}, {"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=256
            )
            return response.choices[0].message.content.strip()
        except Exception:
            return self.simple_summarize(text)
    
    def ai_format_extracted_text(self, text: str, filename: str) -> str:
        """Format extracted text into a structured, readable format using AI"""
        try:
            print(f"🔍 AI Format Check - Groq client exists: {self.groq_client is not None}, Text length: {len(text)}")
            
            if not self.groq_client:
                print("❌ Groq client not initialized, returning raw text")
                return text
                
            if len(text) < 50:
                print(f"⚠️ Text too short ({len(text)} chars), returning raw text")
                return text
            
            print(f"🤖 Calling Groq API to format text...")
            
            prompt = f"""Format the following extracted text from a medical/health document into a clean, structured, and readable format.

Document: {filename}

Extracted Text:
{text}

Instructions:
1. Organize the content with clear sections and headings
2. Format key information like test results, values, and dates clearly
3. Use bullet points or numbered lists where appropriate
4. Highlight important health parameters
5. Make it easy to read and understand
6. Keep all original information intact

Provide the formatted output:"""

            response = self.groq_client.chat.completions.create(
                model=settings.GROQ_MODEL,
                messages=[
                    {"role": "system", "content": "You are a medical document formatting assistant. Format extracted text into clean, structured, readable content."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=2048
            )
            
            formatted_text = response.choices[0].message.content.strip()
            print(f"✅ AI formatted {len(text)} chars into {len(formatted_text)} chars")
            print(f"📝 First 200 chars of formatted text: {formatted_text[:200]}...")
            return formatted_text
            
        except Exception as e:
            print(f"❌ AI formatting failed with error: {e}")
            import traceback
            print(f"📋 Full traceback: {traceback.format_exc()}")
            return text
    
    def simple_summarize(self, text: str, max_sentences: int = 3) -> str:
        try:
            sentences = text.split('. ')
            return '. '.join(sentences[:max_sentences]) + '.'
        except Exception:
            return text[:200] + "..." if len(text) > 200 else text
    
    def ai_analyze_document(self, text: str, question: str, action: str = "analyze") -> str:
        try:
            if not self.groq_client:
                return self.simple_document_search(text, question)
            prompt = f"Based on the following medical document, answer the question:\nDocument:\n{text}\nQuestion: {question}\nAnswer:"
            response = self.groq_client.chat.completions.create(
                model=settings.GROQ_MODEL,
                messages=[{"role": "system", "content": "You are a medical document analysis assistant."}, {"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=512
            )
            return response.choices[0].message.content.strip()
        except Exception:
            return self.simple_document_search(text, question)
    
    def simple_document_search(self, text: str, question: str) -> str:
        question_words = question.lower().split()
        sentences = text.split('. ')
        relevant_sentences = [(s, sum(1 for word in question_words if word in s.lower())) for s in sentences if sum(1 for word in question_words if word in s.lower()) > 0]
        relevant_sentences.sort(key=lambda x: x[1], reverse=True)
        return ". ".join([s[0] for s in relevant_sentences[:3]]) if relevant_sentences else "No relevant information found."
    
    def handle_no_text_query(self, file_info: dict, action: str, question: str) -> dict:
        filename = file_info.get("filename", "Unknown file")
        if action == "summarize":
            result = f"📄 Summary for {filename}\nThis appears to be an image-based PDF. Provide key text or convert to text-searchable format."
        elif action == "analyze":
            result = f"📄 Analysis for {filename}\nProvide document type and key details for analysis of '{question}'."
        else:
            result = f"🔍 Search in {filename}\nDescribe content related to '{question}' for assistance."
        return {
            "file_id": file_info.get("file_id", "unknown"),
            "filename": filename,
            "action": action,
            "question": question,
            "result": result,
            "confidence": "guidance",
            "text_extracted": False,
            "requires_user_input": True,
            "timestamp": datetime.now().isoformat()
        }

file_service = FileProcessingService()

@router.post("/file", response_model=FileInfo)
async def upload_and_process_file(
    file: UploadFile = File(...), 
    user_id: str = Form(default="default"), 
    auto_summarize: bool = Form(default=False),
    auto_format: bool = Form(default=True)
):
    try:
        if not file_service.is_supported_format(file.filename):
            raise HTTPException(status_code=400, detail="Unsupported file format.")
        file_content = await file.read()
        if len(file_content) > settings.max_file_size_bytes:
            raise HTTPException(status_code=400, detail="File too large.")
        file_path = await file_service.save_uploaded_file(file_content, file.filename)
        file_type, file_size = file_service.get_file_info(file_path)
        _, file_extension = os.path.splitext(file.filename)
        
        # Extract raw text
        extracted_text = file_service.extract_text_from_file(file_path, file_extension)
        
        # Format text with AI if requested (default: True)
        formatted_text = extracted_text
        if auto_format and extracted_text and len(extracted_text.strip()) > 50 and not extracted_text.startswith("📄 PDF Analysis Complete"):
            print(f"🤖 Attempting to format {len(extracted_text)} characters with AI...")
            formatted_text = file_service.ai_format_extracted_text(extracted_text, file.filename)
            if formatted_text != extracted_text:
                print(f"✅ Text formatted successfully")
            else:
                print(f"⚠️ Formatting returned same text (AI may have failed)")
        else:
            print(f"⚠️ Skipping formatting: auto_format={auto_format}, text_length={len(extracted_text.strip()) if extracted_text else 0}, is_error_message={extracted_text.startswith('📄 PDF Analysis Complete') if extracted_text else False}")
        
        # Generate summary if requested
        summary = file_service.ai_summarize(extracted_text) if auto_summarize and extracted_text and len(extracted_text.strip()) > 50 else None
        
        file_id = f"{user_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{file.filename}"
        file_info = {
            "filename": file.filename,
            "file_path": file_path,
            "file_type": file_type,
            "file_size": file_size,
            "extracted_text": extracted_text,  # Store raw text
            "formatted_text": formatted_text,   # Store formatted text
            "summary": summary,
            "processed": True,
            "user_id": user_id,
            "timestamp": datetime.now().isoformat()
        }
        file_service.processed_files[file_id] = file_info
        
        return FileInfo(
            file_id=file_id,
            filename=file.filename,
            file_type=file_type,
            file_size=file_size,
            processed=True,
            extracted_text=formatted_text,  # Return formatted text by default
            summary=summary,
            timestamp=datetime.now().isoformat()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error uploading file: {str(e)}")

@router.post("/query")
async def query_document(query: FileQuery):
    try:
        if query.file_id not in file_service.processed_files:
            raise HTTPException(status_code=404, detail="File not found")
        file_info = file_service.processed_files[query.file_id]
        extracted_text = file_info.get("extracted_text", "")
        if not extracted_text or "📄 PDF Analysis Complete" in extracted_text:
            return file_service.handle_no_text_query(file_info, query.action, query.question)
        if query.action not in ["analyze", "search", "summarize"]:
            raise HTTPException(status_code=400, detail="Invalid action.")
        result = file_service.ai_analyze_document(extracted_text, query.question, query.action)
        return {
            "file_id": query.file_id,
            "filename": file_info["filename"],
            "action": query.action,
            "question": query.question,
            "result": result,
            "confidence": "medium" if result and len(result) > 50 else "low",
            "timestamp": datetime.now().isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error querying document: {str(e)}")

@router.get("/files/{user_id}")
async def list_user_files(user_id: str, limit: int = 20):
    try:
        user_files = [
            {
                "file_id": fid,
                "filename": fi["filename"],
                "file_type": fi["file_type"],
                "file_size": fi["file_size"],
                "processed": fi["processed"],
                "has_summary": bool(fi.get("summary")),
                "timestamp": fi["timestamp"]
            }
            for fid, fi in file_service.processed_files.items() if fi.get("user_id") == user_id
        ]
        user_files.sort(key=lambda x: x["timestamp"], reverse=True)
        user_files = user_files[:limit]
        return {
            "user_id": user_id,
            "files": user_files,
            "total_files": len(user_files),
            "supported_formats": list(file_service.supported_image_formats | file_service.supported_document_formats)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error listing files: {str(e)}")

@router.delete("/file/{file_id}")
async def delete_file(file_id: str):
    try:
        if file_id not in file_service.processed_files:
            raise HTTPException(status_code=404, detail="File not found")
        file_info = file_service.processed_files[file_id]
        if os.path.exists(file_info["file_path"]):
            os.remove(file_info["file_path"])
        del file_service.processed_files[file_id]
        return {
            "message": "File deleted successfully",
            "file_id": file_id,
            "filename": file_info["filename"],
            "timestamp": datetime.now().isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error deleting file: {str(e)}")

@router.get("/system/status")
async def check_system_status():
    try:
        status = {
            "pdf_text_extraction": True,
            "ocr_available": False,
            "missing_dependencies": []
        }
        # try:
        #     pytesseract.get_tesseract_version()
        #     status["ocr_available"] = True
        # except:
        #     status["missing_dependencies"].append("tesseract")
        # try:
        #     convert_from_path("nonexistent.pdf")
        # except:
        #     status["missing_dependencies"].append("poppler")
        # status["overall_status"] = "ready" if status["ocr_available"] else "limited"
        # return status
    except Exception as e:
        return {"error": str(e), "overall_status": "error"}