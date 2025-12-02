import os
from dotenv import load_dotenv
from typing import Optional

# Load environment variables
load_dotenv()

# Debug: Print if .env was loaded
import os
env_file_path = os.path.join(os.path.dirname(__file__), '.env')
if os.path.exists(env_file_path):
    print(f"✅ .env file found at: {env_file_path}")
else:
    print(f"⚠️ .env file NOT found at: {env_file_path}")

class Settings:
    # Groq API Configuration
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
    
    # OpenAI API Configuration (for GPT-4o Realtime)
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_REALTIME_MODEL: str = os.getenv("OPENAI_REALTIME_MODEL", "gpt-4o-realtime-preview")
    
    # Available Groq models (current as of 2024)
    AVAILABLE_GROQ_MODELS = [
        "llama-3.1-8b-instant",     # Llama 3.1 8B (fastest)
        "llama-3.1-70b-versatile",  # Llama 3.1 70B (best quality)
        "llama-3.2-1b-preview",     # Llama 3.2 1B (preview)
        "llama-3.2-3b-preview",     # Llama 3.2 3B (preview)
        "mixtral-8x7b-32768",       # Mixtral 8x7B (large context)
        "gemma2-9b-it",             # Gemma 2 9B (instruction tuned)
    ]
    
    # Voice API Configuration
    ELEVENLABS_API_KEY: str = os.getenv("ELEVENLABS_API_KEY", "")
    ELEVENLABS_VOICE_ID: str = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
    
    # Google Cloud Configuration for Voice
    GOOGLE_CLOUD_PROJECT: str = os.getenv("GOOGLE_CLOUD_PROJECT", "")
    GOOGLE_APPLICATION_CREDENTIALS: str = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
    USE_GOOGLE_VOICE: bool = os.getenv("USE_GOOGLE_VOICE", "true").lower() == "true"
    
    # Available ElevenLabs voices
    AVAILABLE_VOICES = {
        "21m00Tcm4TlvDq8ikWAM": "Rachel - Calm, professional female voice",
        "EXAVITQu4vr4xnSDxMaL": "Bella - Warm, friendly female voice", 
        "AZnzlk1XvdvUeBnXmlld": "Domi - Confident, clear female voice",
        "VR6AewLTigWG4xSOukaG": "Josh - Professional male voice",
        "pNInz6obpgDQGcFmaJgB": "Adam - Deep, authoritative male voice",
        "yoZ06aMxZJJ28mfd3POQ": "Sam - Casual, friendly male voice"
    }
    
    # File Upload
    MAX_FILE_SIZE_MB: int = int(os.getenv("MAX_FILE_SIZE_MB", "10"))
    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "uploads")
    
    # Authentication
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    
    # API Settings
    API_TITLE: str = os.getenv("API_TITLE", "Dhanush AI Healthcare Chatbot")
    API_VERSION: str = os.getenv("API_VERSION", "1.0.0")
    DEBUG: bool = os.getenv("DEBUG", "True").lower() == "true"
    
    @property
    def max_file_size_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024
    
    def validate_groq_config(self) -> bool:
        """Validate Groq API configuration"""
        if not self.GROQ_API_KEY:
            return False
        if self.GROQ_MODEL not in self.AVAILABLE_GROQ_MODELS:
            return False
        return True

# Global settings instance
settings = Settings()

# Create necessary directories
os.makedirs("models", exist_ok=True)
os.makedirs("data", exist_ok=True)
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs("logs", exist_ok=True)