"""
Live Voice Conversation with Google Cloud Speech-to-Text and Text-to-Speech
Supports English and Hindi real-time conversations
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from pydantic import BaseModel
import asyncio
import json
import base64
import os
import sys
from typing import Optional, Dict, Any
from datetime import datetime
import io

# Google Cloud imports
try:
    from google.cloud import speech_v1p1beta1 as speech
    from google.cloud import texttospeech
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False
    print("⚠️ Google Cloud libraries not installed. Run: pip install google-cloud-speech google-cloud-texttospeech")

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import settings

router = APIRouter()

class LiveVoiceService:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.conversation_states: Dict[str, Dict] = {}
        
        # Language configurations for Google Cloud
        self.language_configs = {
            "en": {
                "name": "English",
                "speech_code": "en-US",
                "tts_code": "en-US",
                "voice_name": "en-US-Neural2-F",  # Female voice
                "alternative_codes": ["en-IN"]  # Indian English
            },
            "hi": {
                "name": "Hindi", 
                "speech_code": "hi-IN",
                "tts_code": "hi-IN",
                "voice_name": "hi-IN-Neural2-A",  # Hindi voice
                "alternative_codes": []
            }
        }
        
        self.init_google_clients()
    
    def init_google_clients(self):
        """Initialize Google Cloud Speech and TTS clients"""
        try:
            if not GOOGLE_AVAILABLE:
                print("❌ Google Cloud libraries not available")
                self.speech_client = None
                self.tts_client = None
                return
            
            # Set credentials if provided
            if settings.GOOGLE_APPLICATION_CREDENTIALS:
                os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = settings.GOOGLE_APPLICATION_CREDENTIALS
            
            self.speech_client = speech.SpeechClient()
            self.tts_client = texttospeech.TextToSpeechClient()
            
            print("✅ Google Cloud Speech and TTS clients initialized")
            print(f"   Project ID: {settings.GOOGLE_CLOUD_PROJECT or 'Using default'}")
            
        except Exception as e:
            print(f"❌ Error initializing Google Cloud clients: {e}")
            self.speech_client = None
            self.tts_client = None
    
    async def stream_speech_to_text(self, audio_data: bytes, language: str = "en") -> Dict[str, Any]:
        """Convert speech to text using Google Cloud Speech-to-Text"""
        try:
            if not self.speech_client:
                return {"error": "Google Cloud Speech not available"}
            
            lang_config = self.language_configs.get(language, self.language_configs["en"])
            
            # Configure recognition
            config = speech.RecognitionConfig(
                encoding=speech.RecognitionConfig.AudioEncoding.WEBM_OPUS,
                sample_rate_hertz=48000,
                language_code=lang_config["speech_code"],
                alternative_language_codes=lang_config.get("alternative_codes", []),
                enable_automatic_punctuation=True,
                model="latest_long",
                use_enhanced=True
            )
            
            audio = speech.RecognitionAudio(content=audio_data)
            
            # Perform recognition
            response = self.speech_client.recognize(config=config, audio=audio)
            
            if not response.results:
                return {
                    "transcribed_text": "",
                    "language": language,
                    "confidence": 0.0,
                    "has_speech": False
                }
            
            # Get best result
            result = response.results[0]
            alternative = result.alternatives[0]
            
            return {
                "transcribed_text": alternative.transcript,
                "language": language,
                "confidence": alternative.confidence,
                "has_speech": True
            }
            
        except Exception as e:
            print(f"Speech-to-text error: {e}")
            return {"error": str(e)}
    
    async def stream_text_to_speech(self, text: str, language: str = "en") -> bytes:
        """Convert text to speech using Google Cloud Text-to-Speech"""
        try:
            if not self.tts_client:
                return b""
            
            lang_config = self.language_configs.get(language, self.language_configs["en"])
            
            # Set the text input
            synthesis_input = texttospeech.SynthesisInput(text=text)
            
            # Build the voice request
            voice = texttospeech.VoiceSelectionParams(
                language_code=lang_config["tts_code"],
                name=lang_config["voice_name"],
                ssml_gender=texttospeech.SsmlVoiceGender.FEMALE
            )
            
            # Select the audio config
            audio_config = texttospeech.AudioConfig(
                audio_encoding=texttospeech.AudioEncoding.MP3,
                speaking_rate=1.0,
                pitch=0.0
            )
            
            # Perform the text-to-speech request
            response = self.tts_client.synthesize_speech(
                input=synthesis_input,
                voice=voice,
                audio_config=audio_config
            )
            
            return response.audio_content
            
        except Exception as e:
            print(f"Text-to-speech error: {e}")
            return b""
    
    async def generate_ai_response(self, text: str, language: str, conversation_history: list) -> str:
        """Generate AI response using existing chat module"""
        try:
            from chat import groq_chat
            
            response = groq_chat.generate_healthcare_response(
                message=text,
                chat_type="general",
                conversation_history=conversation_history,
                language="hindi" if language == "hi" else "english",
                force_english=True  # Use Roman script for Hindi
            )
            
            return response
            
        except Exception as e:
            print(f"AI response error: {e}")
            return "I'm sorry, I couldn't process your request at the moment."

# Global instance
live_voice_service = LiveVoiceService()

@router.websocket("/live")
async def live_voice_websocket(websocket: WebSocket):
    """WebSocket endpoint for live voice conversation"""
    await websocket.accept()
    
    connection_id = f"live_{int(datetime.now().timestamp() * 1000)}"
    live_voice_service.active_connections[connection_id] = websocket
    live_voice_service.conversation_states[connection_id] = {
        "language": "en",
        "conversation_history": [],
        "session_start": datetime.now()
    }
    
    try:
        # Send connection confirmation
        await websocket.send_json({
            "type": "connected",
            "connection_id": connection_id,
            "supported_languages": ["en", "hi"],
            "message": "Live voice conversation started"
        })
        
        while True:
            try:
                data = await websocket.receive()
                
                if data["type"] == "websocket.receive":
                    if "bytes" in data:
                        # Handle audio data
                        await process_live_audio(websocket, connection_id, data["bytes"])
                    
                    elif "text" in data:
                        # Handle control messages
                        message = json.loads(data["text"])
                        await handle_live_control(websocket, connection_id, message)
                        
            except WebSocketDisconnect:
                break
            except Exception as e:
                await websocket.send_json({
                    "type": "error",
                    "message": f"Processing error: {str(e)}"
                })
                
    except WebSocketDisconnect:
        pass
    finally:
        # Cleanup
        if connection_id in live_voice_service.active_connections:
            del live_voice_service.active_connections[connection_id]
        if connection_id in live_voice_service.conversation_states:
            del live_voice_service.conversation_states[connection_id]

async def process_live_audio(websocket: WebSocket, connection_id: str, audio_data: bytes):
    """Process live audio data"""
    try:
        state = live_voice_service.conversation_states[connection_id]
        language = state.get("language", "en")
        
        # Send processing status
        await websocket.send_json({
            "type": "processing",
            "status": "transcribing"
        })
        
        # Transcribe audio
        transcription_result = await live_voice_service.stream_speech_to_text(audio_data, language)
        
        if "error" in transcription_result:
            await websocket.send_json({
                "type": "error",
                "message": transcription_result["error"]
            })
            return
        
        if not transcription_result.get("has_speech"):
            await websocket.send_json({
                "type": "no_speech"
            })
            return
        
        transcribed_text = transcription_result["transcribed_text"]
        if not transcribed_text:
            return
        
        # Send transcription
        await websocket.send_json({
            "type": "transcription",
            "text": transcribed_text,
            "language": language,
            "confidence": transcription_result.get("confidence", 0.0)
        })
        
        # Generate AI response
        await websocket.send_json({
            "type": "processing",
            "status": "generating_response"
        })
        
        response_text = await live_voice_service.generate_ai_response(
            transcribed_text,
            language,
            state["conversation_history"]
        )
        
        # Update conversation history
        state["conversation_history"].extend([
            {"role": "user", "content": transcribed_text},
            {"role": "assistant", "content": response_text}
        ])
        
        # Keep only last 20 messages
        if len(state["conversation_history"]) > 20:
            state["conversation_history"] = state["conversation_history"][-20:]
        
        # Send text response
        await websocket.send_json({
            "type": "response",
            "text": response_text
        })
        
        # Generate speech
        await websocket.send_json({
            "type": "processing",
            "status": "generating_speech"
        })
        
        audio_response = await live_voice_service.stream_text_to_speech(response_text, language)
        
        if audio_response:
            await websocket.send_json({
                "type": "audio",
                "audio_data": base64.b64encode(audio_response).decode('utf-8'),
                "format": "mp3"
            })
        else:
            # Fallback to browser TTS
            await websocket.send_json({
                "type": "use_browser_tts",
                "text": response_text,
                "language": language
            })
        
        await websocket.send_json({
            "type": "complete"
        })
        
    except Exception as e:
        await websocket.send_json({
            "type": "error",
            "message": f"Audio processing error: {str(e)}"
        })

async def handle_live_control(websocket: WebSocket, connection_id: str, message: Dict):
    """Handle control messages"""
    try:
        msg_type = message.get("type")
        state = live_voice_service.conversation_states[connection_id]
        
        if msg_type == "set_language":
            language = message.get("language", "en")
            if language in ["en", "hi"]:
                state["language"] = language
                await websocket.send_json({
                    "type": "language_set",
                    "language": language,
                    "language_name": live_voice_service.language_configs[language]["name"]
                })
        
        elif msg_type == "clear_history":
            state["conversation_history"] = []
            await websocket.send_json({
                "type": "history_cleared"
            })
        
        elif msg_type == "get_status":
            await websocket.send_json({
                "type": "status",
                "connection_id": connection_id,
                "language": state["language"],
                "conversation_length": len(state["conversation_history"]),
                "session_duration": str(datetime.now() - state["session_start"])
            })
        
    except Exception as e:
        await websocket.send_json({
            "type": "error",
            "message": f"Control message error: {str(e)}"
        })

@router.get("/live/config")
async def get_live_config():
    """Get live voice configuration"""
    return {
        "service": "Google Cloud Voice",
        "speech_provider": "Google Cloud Speech-to-Text",
        "tts_provider": "Google Cloud Text-to-Speech",
        "available": GOOGLE_AVAILABLE and live_voice_service.speech_client is not None,
        "supported_languages": [
            {"code": "en", "name": "English"},
            {"code": "hi", "name": "Hindi"}
        ],
        "features": [
            "real_time_transcription",
            "natural_voice_synthesis",
            "bilingual_support",
            "continuous_conversation"
        ]
    }
