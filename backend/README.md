# 🏥 Dhanush AI Healthcare Chatbot - Backend

## 🚀 Production-Ready Healthcare AI System

Advanced healthcare chatbot backend with EasyOCR-powered document processing, voice capabilities, and AI-driven medical guidance.

## ✅ Features

- **📄 Advanced PDF Processing**: Text extraction + EasyOCR for scanned documents
- **🤖 AI Chat**: Healthcare-focused conversations with Groq
- **🌐 Multilingual Support**: Hindi, Telugu, Tamil, Marathi, Punjabi via transliteration
- **🎤 Voice Support**: Speech-to-text and text-to-speech
- **📁 File Upload**: PDF, images, text files with intelligent processing
- **🔍 Document Analysis**: Query uploaded medical documents

## 🛠️ Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment
```bash
cp .env.example .env
# Edit .env with your API keys
```

### 3. Start Server
```bash
python main_consolidated.py
```

### 4. Access API
- **Server**: http://localhost:8000
- **Documentation**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/health

## 📋 API Endpoints

### Chat (7 endpoints)
- `POST /api/chat/` - Unified multilingual chat (general/symptoms/diet/tips)
- `GET /api/chat/conversations/{user_id}` - Get conversations
- `POST /api/chat/vitals` - Vitals analysis
- `GET /api/chat/vitals/types` - Supported vital types
- `GET /api/chat/languages` - Supported languages info
- `POST /api/chat/test-language` - Test language detection

### Voice (2 endpoints)
- `POST /api/voice/process` - Voice processing (STT/TTS/voice chat)
- `GET /api/voice/config` - Voice configuration

### Files (4 endpoints)
- `POST /api/uploads/file` - Upload and process files
- `POST /api/uploads/query` - Query documents
- `GET /api/uploads/files/{user_id}` - List user files
- `DELETE /api/uploads/file/{file_id}` - Delete file

## 🔧 Configuration

### Required API Keys 
- `GROQ_API_KEY` - For AI chat and analysis
- `ELEVENLABS_API_KEY` - For text-to-speech (optional)

### Optional Settings
- `GROQ_MODEL` - AI model selection
- `MAX_FILE_SIZE_MB` - File upload limit
- `DEBUG` - Debug mode

## 📄 Document Processing

### Supported Formats
- **PDFs**: Text-based and scanned (via EasyOCR)
- **Images**: JPG, PNG, BMP, TIFF, GIF
- **Text**: TXT files

### Processing Pipeline
1. **Text-based PDFs**: PyPDF2 → pdfplumber → PyMuPDF
2. **Image-based PDFs**: EasyOCR extraction
3. **Images**: EasyOCR text recognition
4. **AI Analysis**: Groq-powered medical insights

## 🌐 Multilingual Support
### Supported Languages
- **Hindi**: `namaste kaise hain` → Responds in Hindi-English mix
- **Telugu**: `namaste ela unnaru` → Responds in Telugu-English mix  
- **Tamil**: `vanakkam epdi iruke` → Responds in Tamil-English mix
- **Marathi**: `namaskar kasa ahe` → Responds in Marathi-English mix
- **Punjabi**: `sat sri akal kivean ho` → Responds in Punjabi-English mix

### How It Works
1. **Automatic Detection**: Detects language from transliterated input
2. **Roman Script Only**: All responses use English letters (a-z), never native scripts
3. **Natural Responses**: AI responds in detected language + English mix
4. **Cultural Context**: Appropriate greetings and expressions
5. **Fallback Support**: Graceful handling of unclear input

## 🎯 Production Ready

- ✅ **No system dependencies** - Pure Python
- ✅ **Advanced OCR** - EasyOCR integration
- ✅ **Multilingual AI** - 5 Indian languages supported
- ✅ **Error handling** - Graceful fallbacks
- ✅ **Healthcare focused** - Medical document processing
- ✅ **Scalable architecture** - Modular design

## 📊 Performance

- **Text PDFs**: Instant extraction
- **Scanned PDFs**: EasyOCR processing (~5-10 seconds)
- **Images**: Real-time OCR
- **AI Analysis**: Sub-second responses

Built with FastAPI, EasyOCR, and Groq AI for professional healthcare document processing.