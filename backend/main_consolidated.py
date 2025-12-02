from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import os

# Import modules directly (they're in the root directory)
import modules_consolidated.chat as chat
import modules_consolidated.voice as voice
import modules_consolidated.files as files
import modules_consolidated.voice_live as voice_live
import modules_consolidated.voice_realtime as voice_realtime
from config import settings

app = FastAPI(
    title=settings.API_TITLE,
    description="Streamlined AI-powered healthcare guidance system with 6 core endpoints",
    version=settings.API_VERSION,
    debug=settings.DEBUG
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(voice.router, prefix="/api/voice", tags=["voice"])
app.include_router(files.router, prefix="/api/uploads", tags=["files"])
app.include_router(voice_live.router, prefix="/api/voice", tags=["voice-live"])
app.include_router(voice_realtime.router, prefix="/api/voice", tags=["voice-realtime"])

@app.get("/")
async def root():
    return {
        "version": settings.API_VERSION,
        "endpoints": {
            "chat": [
                "POST /api/chat/ - Unified chat (general/symptoms/diet/tips/vitals)",
                "GET /api/chat/conversations/{user_id} - Get user conversations",
                "POST /api/chat/vitals - Vitals suggestions (suggestions/completions/trend)",
                "GET /api/chat/vitals/types - Get supported vital types"
            ],
            "voice": [
                "POST /api/voice/process - Unified voice (voice_chat/stt/tts)",
                "POST /api/voice/process/stream - Streaming voice (SSE)",
                "POST /api/voice/stream - Voice Mode endpoint (non-streaming)",
                "WS /api/voice/live - Live voice conversation (Google Cloud)",
                "GET /api/voice/config - Voice service configuration",
                "GET /api/voice/live/config - Live voice configuration"
            ],
            "files": [
                "POST /api/uploads/file - Upload and process files",
                "POST /api/uploads/query - Query documents",
                "GET /api/uploads/files/{user_id} - List user files",
                "DELETE /api/uploads/file/{file_id} - Delete file"
            ]
        },
        "total_endpoints": 12,
        "core_endpoints": 10
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy", 
        "service": "dhanush-ai-chatbot-streamlined",
        "version": settings.API_VERSION
    }

@app.get("/api/status")
async def get_api_status():
    """Get overall API status and configuration"""
    return {
        "service": "Dhanush AI Healthcare Chatbot",
        "version": settings.API_VERSION,
        "status": "operational",
        "features": {
            "chat": {
                "enabled": True,
                "provider": "Groq",
                "model": settings.GROQ_MODEL,
                "configured": bool(settings.GROQ_API_KEY)
            },
            "voice": {
                "enabled": True,
                "stt_provider": "Groq Whisper",
                "tts_provider": "ElevenLabs",
                "stt_configured": bool(settings.GROQ_API_KEY),
                "tts_configured": bool(settings.ELEVENLABS_API_KEY and settings.ELEVENLABS_API_KEY != "your_elevenlabs_api_key_here")
            },
            "voice_live": {
                "enabled": True,
                "provider": "Google Cloud",
                "languages": ["en", "hi"]
            }
        },
        "endpoints_summary": {
            "total": 12,
            "core_functional": 10,
            "status_info": 2
        }
    }

if __name__ == "__main__":
    print("🏥" + "="*60 + "🏥")
    print("   Dhanush AI Healthcare Chatbot with Live Voice")
    print("   10 Core Endpoints + 2 Status/Info Endpoints")
    print("🏥" + "="*60 + "🏥")
    print()
    print("📋 Configuration Check:")
    print(f"   GROQ_API_KEY: {'✅ Set' if settings.GROQ_API_KEY else '❌ Missing'}")
    print(f"   GROQ_MODEL: {settings.GROQ_MODEL}")
    print(f"   ELEVENLABS_API_KEY: {'✅ Set' if settings.ELEVENLABS_API_KEY else '❌ Missing'}")
    print(f"   GOOGLE_CLOUD: {'✅ Configured' if hasattr(settings, '') and settings.GOOGLE_CLOUD_PROJECT else '⚠️  Not configured'}")
    print()
    print("📋 API Endpoints Summary:")
    print("   Chat (4): /api/chat/")
    print("   Voice (6): /api/voice/ (includes Voice Mode and live voice)")
    print("   Files (4): /api/uploads/ (file upload and processing)")
    print("   Status (2): /, /health, /api/status")
    print()
    print("🚀 Starting server on http://localhost:8000")
    print("📖 API Documentation: http://localhost:8000/docs")
    print()
    
    uvicorn.run("main_consolidated:app", host="0.0.0.0", port=8000, reload=True)