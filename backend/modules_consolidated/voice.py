from fastapi import APIRouter, File, UploadFile, HTTPException, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import io
import tempfile
import os
from typing import Optional, List
from datetime import datetime
import requests
from groq import Groq
import sys
import soundfile as sf
import numpy as np
import noisereduce as nr
from textblob import TextBlob
import base64
import librosa
import subprocess
import re

# Add parent directory to path for config import
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import settings
router = APIRouter()

def remove_emojis(text: str) -> str:
    """Remove emojis from text for TTS to prevent reading emoji descriptions"""
    emoji_pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"  # emoticons
        "\U0001F300-\U0001F5FF"  # symbols & pictographs
        "\U0001F680-\U0001F6FF"  # transport & map symbols
        "\U0001F1E0-\U0001F1FF"  # flags (iOS)
        "\U00002702-\U000027B0"
        "\U000024C2-\U0001F251"
        "\U0001F900-\U0001F9FF"  # Supplemental Symbols and Pictographs
        "\U0001FA00-\U0001FAFF"  # Chess Symbols
        "]+",
        flags=re.UNICODE
    )
    return emoji_pattern.sub('', text).strip()

class VoiceRequest(BaseModel):
    text: str
    voice_id: Optional[str] = None
    action: str = "tts"  # tts, stt, voice_chat
    language: Optional[str] = None  # e.g., "en", "es", "fr", None for auto-detect

class VoiceService:
    def __init__(self):
        self.groq_client = None
        self.elevenlabs_api_key = settings.ELEVENLABS_API_KEY
        self.voice_id = settings.ELEVENLABS_VOICE_ID
        self.supported_languages = ["en", "es", "fr", "de", "it", "hi", "zh", "ja", "ko", "ar"]
        self.init_clients()
    
    def init_clients(self):
        """Initialize Groq and ElevenLabs clients"""
        try:
            if settings.GROQ_API_KEY:
                self.groq_client = Groq(api_key=settings.GROQ_API_KEY)
                print("✅ Groq client initialized for Whisper STT")
            else:
                print("⚠️ Groq API key not found for speech-to-text")
            
            if self.elevenlabs_api_key and self.elevenlabs_api_key != "your_elevenlabs_api_key_here":
                print("✅ ElevenLabs API key configured for TTS")
            else:
                print("⚠️ ElevenLabs API key not configured for text-to-speech")
                
        except Exception as e:
            print(f"❌ Error initializing voice clients: {e}")
            self.groq_client = None
    
    async def validate_audio(self, audio_content: bytes, content_type: str = None) -> tuple:
        """Validate audio file duration and format, return audio data and sample rate"""
        temp_audio_path = None
        temp_wav_path = None
        
        try:
            # Determine file extension based on content type
            if content_type and 'webm' in content_type:
                suffix = '.webm'
            elif content_type and 'mp4' in content_type:
                suffix = '.mp4'
            elif content_type and 'wav' in content_type:
                suffix = '.wav'
            elif content_type and 'mp3' in content_type:
                suffix = '.mp3'
            else:
                suffix = '.webm'  # Default for browser recordings
            
            # Save original audio file
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_audio:
                temp_audio.write(audio_content)
                temp_audio_path = temp_audio.name
            
            print(f"Saved audio file: {temp_audio_path} ({len(audio_content)} bytes)")
            
            # For WebM files, try to convert using pydub first
            if suffix == '.webm':
                try:
                    from pydub import AudioSegment
                    print("Converting WebM to WAV using pydub...")
                    audio = AudioSegment.from_file(temp_audio_path, format="webm")
                    
                    # Export to WAV
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_wav:
                        audio.export(temp_wav.name, format="wav")
                        temp_wav_path = temp_wav.name
                    
                    # Load the converted WAV
                    audio_data, sample_rate = sf.read(temp_wav_path)
                    if len(audio_data.shape) > 1:  # Convert stereo to mono
                        audio_data = np.mean(audio_data, axis=1)
                    
                    # Resample to 16kHz if needed
                    if sample_rate != 16000:
                        audio_data = librosa.resample(audio_data, orig_sr=sample_rate, target_sr=16000)
                        sample_rate = 16000
                    
                    print(f"Loaded audio: {len(audio_data)} samples at {sample_rate}Hz")
                except Exception as e:
                    print(f"Pydub conversion failed: {e}")
                    # Try librosa as fallback
                    audio_data, sample_rate = librosa.load(temp_audio_path, sr=16000, mono=True)
                    print(f"Loaded audio with librosa: {len(audio_data)} samples at {sample_rate}Hz")
            else:
                # Use librosa to load audio (handles multiple formats)
                try:
                    audio_data, sample_rate = librosa.load(temp_audio_path, sr=16000, mono=True)
                    print(f"Loaded audio: {len(audio_data)} samples at {sample_rate}Hz")
                except Exception as e:
                    print(f"Librosa failed, trying soundfile: {e}")
                    # Fallback to soundfile for WAV files
                    audio_data, sample_rate = sf.read(temp_audio_path)
                    if len(audio_data.shape) > 1:  # Convert stereo to mono
                        audio_data = np.mean(audio_data, axis=1)
            
            duration = len(audio_data) / sample_rate
            print(f"Audio duration: {duration:.2f} seconds")
            
            if duration < 0.5:
                raise HTTPException(status_code=400, detail="Audio too short (minimum 0.5 seconds)")
            if duration > 300.0:  # Increased to 5 minutes (300 seconds)
                raise HTTPException(status_code=400, detail="Audio too long (maximum 5 minutes)")
            
            # Normalize audio volume for better recognition
            audio_data = audio_data / np.max(np.abs(audio_data)) if np.max(np.abs(audio_data)) > 0 else audio_data
            print(f"Audio normalized, max amplitude: {np.max(np.abs(audio_data)):.3f}")
            
            # Save as WAV for Whisper
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_wav:
                sf.write(temp_wav.name, audio_data, sample_rate)
                temp_wav_path = temp_wav.name
            
            return audio_data, sample_rate, temp_wav_path
            
        except Exception as e:
            print(f"Audio validation error: {e}")
            # Cleanup
            if temp_audio_path and os.path.exists(temp_audio_path):
                os.unlink(temp_audio_path)
            if temp_wav_path and os.path.exists(temp_wav_path):
                os.unlink(temp_wav_path)
            raise HTTPException(status_code=400, detail=f"Invalid audio file: {str(e)}")
    
    async def reduce_noise(self, audio_data: np.ndarray, sample_rate: int) -> np.ndarray:
        """Apply background noise reduction to audio data"""
        try:
            reduced_audio = nr.reduce_noise(y=audio_data, sr=sample_rate, stationary=True)
            return reduced_audio
        except Exception as e:
            print(f"Error in noise reduction: {e}")
            return audio_data  # Return original audio if noise reduction fails
    
    async def detect_emotion(self, text: str) -> dict:
        """Detect emotion from text using sentiment analysis"""
        try:
            blob = TextBlob(text)
            sentiment = blob.sentiment
            polarity = sentiment.polarity  # -1 (negative) to 1 (positive)
            if polarity > 0.3:
                emotion = "positive"
            elif polarity < -0.3:
                emotion = "negative"
            else:
                emotion = "neutral"
            return {
                "emotion": emotion,
                "confidence": abs(polarity)
            }
        except Exception as e:
            print(f"Error in emotion detection: {e}")
            return {"emotion": "unknown", "confidence": 0.0}
    
    async def speech_to_text(self, audio_file: bytes, language: Optional[str] = None, content_type: str = None) -> tuple:
        """Convert speech to text using Groq Whisper, return text and detected language"""
        try:
            if not self.groq_client:
                return "Speech recognition service not available. Please configure GROQ_API_KEY.", None
            
            # For WebM files, send directly to Groq without local processing
            if content_type and 'webm' in content_type:
                print("🎤 Sending WebM audio directly to Groq Whisper...")
                temp_audio_path = None
                try:
                    # Save WebM file temporarily
                    with tempfile.NamedTemporaryFile(delete=False, suffix='.webm') as temp_audio:
                        temp_audio.write(audio_file)
                        temp_audio_path = temp_audio.name
                    
                    print(f"Saved WebM file: {temp_audio_path} ({len(audio_file)} bytes)")
                    
                    # Send directly to Groq
                    with open(temp_audio_path, "rb") as audio_file_handle:
                        transcription = self.groq_client.audio.transcriptions.create(
                            file=(os.path.basename(temp_audio_path), audio_file_handle, "audio/webm"),
                            model="whisper-large-v3",
                            response_format="verbose_json",
                            temperature=0.0
                        )
                    
                    # Handle response
                    if hasattr(transcription, 'text'):
                        transcribed_text = transcription.text.strip()
                        detected_language = getattr(transcription, 'language', 'en')
                    else:
                        transcribed_text = transcription.get("text", "").strip()
                        detected_language = transcription.get("language", "en")
                    
                    print(f"✅ Transcription: '{transcribed_text}' (Language: {detected_language})")
                    
                    if temp_audio_path and os.path.exists(temp_audio_path):
                        os.unlink(temp_audio_path)
                    
                    if not transcribed_text:
                        return "Could not transcribe audio. Please speak clearly.", detected_language
                    
                    return transcribed_text, detected_language
                    
                except Exception as e:
                    print(f"Error processing WebM: {e}")
                    if temp_audio_path and os.path.exists(temp_audio_path):
                        os.unlink(temp_audio_path)
                    return "Sorry, I couldn't understand the audio. Please try again.", None
            
            # For other formats, use validation
            audio_data, sample_rate, temp_audio_path = await self.validate_audio(audio_file, content_type)
            
            print(f"🎤 Sending to Whisper API...")
            print(f"   Audio duration: {len(audio_data) / sample_rate:.2f} seconds")
            print(f"   Sample rate: {sample_rate} Hz")
            print(f"   File size: {os.path.getsize(temp_audio_path)} bytes")
            
            # Try multiple times with different settings if needed
            transcribed_text = None
            detected_language = None
            
            try:
                # First attempt: Standard transcription
                with open(temp_audio_path, "rb") as audio_file_handle:
                    transcription = self.groq_client.audio.transcriptions.create(
                        file=(os.path.basename(temp_audio_path), audio_file_handle, "audio/wav"),
                        model="whisper-large-v3",
                        response_format="verbose_json",
                        temperature=0.0
                        # No language parameter = auto-detect (supports Hindi, English, etc.)
                    )
                print(f"✅ Whisper API response received")
                
                # Handle both dict and object responses
                if hasattr(transcription, 'text'):
                    transcribed_text = transcription.text.strip()
                    detected_language = getattr(transcription, 'language', 'en')
                else:
                    detected_language = transcription.get("language", "en")
                    transcribed_text = transcription.get("text", "").strip()
                
                print(f"📝 Whisper transcription result:")
                print(f"   Text: '{transcribed_text}'")
                print(f"   Language: '{detected_language}'")
                print(f"   Length: {len(transcribed_text)} characters")
                
                # Check for common misrecognitions and warn user
                common_errors = ["thank you", "thanks", "grazie", "merci", "danke"]
                if transcribed_text.lower() in common_errors and duration > 2.0:
                    print(f"⚠️ WARNING: Detected common misrecognition '{transcribed_text}' for {duration:.1f}s audio")
                    print(f"   This usually means microphone volume is too low or wrong mic is selected")
                
                os.unlink(temp_audio_path)
                
                if not transcribed_text:
                    return "Could not transcribe audio", detected_language
                return transcribed_text, detected_language
                
            finally:
                if os.path.exists(temp_audio_path):
                    os.unlink(temp_audio_path)
                
        except Exception as e:
            print(f"Error in Groq speech-to-text: {e}")
            return "Sorry, I couldn't understand the audio.", None
    
    async def text_to_speech(self, text: str, voice_id: str = None, language: Optional[str] = None) -> bytes:
        """Convert text to speech using ElevenLabs"""
        try:
            if not self.elevenlabs_api_key or self.elevenlabs_api_key == "your_elevenlabs_api_key_here":
                return b""
            
            voice_id = voice_id or self.voice_id
            
            # Check if text contains native script (Devanagari, etc.)
            # If text is in Roman script (Hinglish), use English voice
            has_native_script = any(ord(char) > 127 for char in text[:100])  # Check first 100 chars
            
            # If Hindi/other language detected but text is in Roman script (Hinglish), use English
            if language in ['hi', 'hindi'] and not has_native_script:
                print(f"Detected Hinglish (Roman script), using English voice")
                language = "en"
            
            # Adjust voice settings based on language if needed
            voice_settings = {
                "stability": 0.5,
                "similarity_boost": 0.5,
                "style": 0.0,
                "use_speaker_boost": True
            }
            
            try:
                from elevenlabs import generate, set_api_key
                set_api_key(self.elevenlabs_api_key)
                audio = generate(
                    text=text,
                    voice=voice_id,
                    model="eleven_multilingual_v2" if language in self.supported_languages else "eleven_monolingual_v1",
                    voice_settings=voice_settings
                )
                return audio
                
            except ImportError:
                return await self._text_to_speech_requests(text, voice_id, language)
            except Exception as e:
                print(f"ElevenLabs client error: {e}")
                return await self._text_to_speech_requests(text, voice_id, language)
            
        except Exception as e:
            print(f"Error in ElevenLabs text-to-speech: {e}")
            return b""
    
    async def _text_to_speech_requests(self, text: str, voice_id: str, language: Optional[str] = None) -> bytes:
        """Fallback TTS using requests"""
        try:
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
            headers = {
                "Accept": "audio/mpeg",
                "Content-Type": "application/json",
                "xi-api-key": self.elevenlabs_api_key
            }
            data = {
                "text": text,
                "model_id": "eleven_multilingual_v2" if language in self.supported_languages else "eleven_monolingual_v1",
                "voice_settings": {
                    "stability": 0.5,
                    "similarity_boost": 0.5,
                    "style": 0.0,
                    "use_speaker_boost": True
                }
            }
            
            response = requests.post(url, json=data, headers=headers, timeout=30)
            
            if response.status_code == 200:
                return response.content
            else:
                print(f"ElevenLabs API error: {response.status_code} - {response.text}")
                return b""
                
        except Exception as e:
            print(f"Error in requests fallback: {e}")
            return b""

# Global instance
voice_service = VoiceService()

@router.post("/stream")
async def voice_stream_endpoint_non_streaming(
    audio_file: UploadFile = File(None),
    text: str = Form(None),
    action: str = Form("voice_chat"),
    voice_id: Optional[str] = Form(None),
    language: Optional[str] = Form(None),
    user_id: str = Form("web_user"),
    conversation_id: str = Form(None)
):
    """
    Voice Mode endpoint - Non-streaming voice processing
    Same functionality as /process but with /stream path for Voice Mode component
    """
    try:
        print(f"Voice Mode endpoint called with action: {action}, user_id: {user_id}, language: {language}")
        
        if action == "voice_chat":
            if not audio_file:
                print("No audio file provided")
                raise HTTPException(status_code=400, detail="Audio file required for voice chat")
            
            print(f"Audio file received: {audio_file.filename}, content_type: {audio_file.content_type}")
            # Accept audio files and also application/octet-stream (some browsers send this)
            valid_types = ['audio/', 'application/octet-stream', 'video/webm']
            is_valid = any(audio_file.content_type and ct in audio_file.content_type for ct in valid_types)
            if not is_valid:
                print(f"Invalid content type: {audio_file.content_type}")
                raise HTTPException(status_code=400, detail=f"Invalid file type: {audio_file.content_type}. Expected audio file.")
            
            # Step 1: Convert speech to text
            audio_content = await audio_file.read()
            print(f"Audio content size: {len(audio_content)} bytes")
            
            transcribed_text, detected_language = await voice_service.speech_to_text(audio_content, language, audio_file.content_type)
            print(f"Transcribed text: {transcribed_text}, Detected language: {detected_language}")
            
            # Check for common misrecognitions
            common_errors = ["thank you", "thanks", "grazie", "merci", "danke", "gracias", "thank", "you"]
            if transcribed_text.lower().strip() in common_errors:
                print(f"⚠️ MICROPHONE ISSUE: Whisper heard '{transcribed_text}' - likely wrong microphone or low volume")
                # Provide helpful feedback
                transcribed_text = f"{transcribed_text} (Microphone may not be working correctly. Please check: 1) Correct microphone selected 2) Volume is high 3) Speaking clearly)"
            
            if not transcribed_text or "couldn't understand" in transcribed_text.lower() or "could not transcribe" in transcribed_text.lower():
                print("Transcription failed")
                raise HTTPException(status_code=400, detail="Could not transcribe audio")
            
            # Step 2: Detect emotion
            emotion_data = await voice_service.detect_emotion(transcribed_text)
            print(f"Detected emotion: {emotion_data}")
            
            # Step 3: Generate healthcare response with context
            from modules_consolidated.chat import groq_chat
            
            # Use provided conversation_id or create new one
            if not conversation_id:
                conversation_id = f"{user_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            
            print(f"Using conversation_id: {conversation_id}")
            recent_history = groq_chat.get_recent_messages(conversation_id, limit=5)
            context = "\n".join([f"{msg['role']}: {msg['content']}" for msg in recent_history])
            
            # Generate healthcare response with proper context
            print(f"🤖 Generating healthcare response for: '{transcribed_text}'")
            
            # Use the chat module's method directly with proper parameters
            healthcare_response = groq_chat.generate_healthcare_response(
                message=transcribed_text,
                chat_type="symptoms",
                conversation_history=recent_history,
                language="hindi" if detected_language in ['hi', 'hindi'] else "english",
                force_english=True  # Force Roman script (Hinglish), not Devanagari
            )
            
            print(f"✅ Healthcare response generated ({len(healthcare_response)} chars)")
            print(f"   Preview: {healthcare_response[:150]}...")
            
            # Save conversation
            groq_chat.save_message(conversation_id, "user", transcribed_text, "voice_chat")
            groq_chat.save_message(conversation_id, "assistant", healthcare_response, "voice_chat")
            
            # Step 4: Convert response to speech (try Google Cloud TTS first, then ElevenLabs, fallback to browser TTS)
            audio_response = None
            
            # Try Google Cloud TTS first
            try:
                from modules_consolidated.voice_live import live_voice_service
                if live_voice_service.tts_client:
                    print("🔊 Using Google Cloud TTS")
                    audio_response = await live_voice_service.stream_text_to_speech(remove_emojis(healthcare_response), 
                        detected_language or language or "en"
                    )
                    print(f"✅ Google Cloud TTS audio generated: {len(audio_response) if audio_response else 0} bytes")
            except Exception as e:
                print(f"⚠️ Google Cloud TTS failed: {e}")
            
            # Fallback to ElevenLabs if Google TTS didn't work
            if not audio_response or len(audio_response) == 0:
                print("🔊 Trying ElevenLabs TTS")
                audio_response = await voice_service.text_to_speech(remove_emojis(healthcare_response), voice_id, detected_language or language)
                print(f"Audio response size: {len(audio_response) if audio_response else 0} bytes")
            
            # Prepare response
            response_data = {
                "transcribed_text": transcribed_text,
                "ai_response": healthcare_response,
                "conversation_id": conversation_id,
                "audio_available": bool(audio_response and len(audio_response) > 0),
                "use_browser_tts": not bool(audio_response and len(audio_response) > 0),  # Tell frontend to use browser TTS
                "detected_language": detected_language or language or "en",
                "emotion": emotion_data,
                "timestamp": datetime.now().isoformat()
            }
            
            if audio_response and len(audio_response) > 0:
                response_data["audio_data"] = base64.b64encode(audio_response).decode('utf-8')
                response_data["audio_format"] = "mp3"
            else:
                print("⚠️ No audio from ElevenLabs, frontend will use browser TTS")
            
            return response_data
        
        elif action == "stt":
            if not audio_file:
                raise HTTPException(status_code=400, detail="Audio file required for speech-to-text")
            
            if not audio_file.content_type or not audio_file.content_type.startswith('audio/'):
                raise HTTPException(status_code=400, detail="File must be an audio file")
            
            audio_content = await audio_file.read()
            transcribed_text, detected_language = await voice_service.speech_to_text(audio_content, language, audio_file.content_type)
            
            return {
                "transcribed_text": transcribed_text,
                "detected_language": detected_language,
                "timestamp": datetime.now().isoformat()
            }
        
        elif action == "tts":
            if not text:
                raise HTTPException(status_code=400, detail="Text required for text-to-speech")
            
            audio_response = await voice_service.text_to_speech(remove_emojis(text), voice_id, language)
            
            if audio_response and len(audio_response) > 0:
                return StreamingResponse(
                    io.BytesIO(audio_response),
                    media_type="audio/mpeg",
                    headers={"Content-Disposition": "attachment; filename=speech.mp3"}
                )
            else:
                raise HTTPException(status_code=500, detail="Failed to generate speech")
        
        else:
            raise HTTPException(status_code=400, detail="Invalid action. Use 'voice_chat', 'stt', or 'tts'")
            
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in voice stream endpoint: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.post("/process/stream")
async def voice_stream_endpoint(
    audio_file: UploadFile = File(...),
    action: str = Form("voice_chat"),
    language: str = Form("en"),
    user_id: str = Form("web_user"),
    conversation_id: str = Form(None),
    voice_id: str = Form(None)
):
    """Streaming voice endpoint - returns Server-Sent Events for real-time text"""
    from fastapi.responses import StreamingResponse
    from modules_consolidated.chat import groq_chat
    import json
    
    # Read audio content BEFORE starting the stream generator
    try:
        audio_content = await audio_file.read()
        print(f"Audio content size: {len(audio_content)} bytes")
    except Exception as e:
        print(f"Error reading audio file: {e}")
        
        async def error_stream():
            yield f"data: {json.dumps({'type': 'error', 'message': f'Failed to read audio file: {str(e)}'})}\n\n"
        
        return StreamingResponse(error_stream(), media_type="text/event-stream")
    
    # Prepare conversation_id before the generator function
    conv_id = conversation_id if conversation_id else f"{user_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    print(f"Using conversation_id: {conv_id}")
    
    async def generate_stream():
        try:
            # Step 1: Transcribe audio (use the audio_content we read earlier)
            print("Starting transcription...")
            transcribed_text, detected_language = await voice_service.speech_to_text(
                audio_content, 
                language, 
                audio_file.content_type
            )
            
            print(f"Transcription complete: {transcribed_text}")
            
            # Send transcription
            yield f"data: {json.dumps({'type': 'transcription', 'text': transcribed_text, 'language': detected_language})}\n\n"
            
            if not transcribed_text or "couldn't understand" in transcribed_text.lower():
                yield f"data: {json.dumps({'type': 'error', 'message': 'Could not transcribe audio'})}\n\n"
                return
            
            # Step 2: Detect emotion (optional, send early feedback)
            try:
                emotion_data = await voice_service.detect_emotion(transcribed_text)
                yield f"data: {json.dumps({'type': 'emotion', 'emotion': emotion_data})}\n\n"
            except Exception as e:
                print(f"Emotion detection error: {e}")
            
            # Step 3: Stream AI response
            recent_history = groq_chat.get_recent_messages(conv_id, limit=5)
            
            print("Generating AI response stream...")
            full_response = ""
            
            try:
                for chunk in groq_chat.generate_healthcare_response_stream(
                    message=transcribed_text,
                    chat_type="symptoms",
                    conversation_history=recent_history,
                    language="hindi" if detected_language in ['hi', 'hindi'] else "english",
                    force_english=True  # Force Roman script (Hinglish), not Devanagari
                ):
                    full_response += chunk
                    yield f"data: {json.dumps({'type': 'response_chunk', 'text': chunk})}\n\n"
            except Exception as e:
                print(f"Error generating response stream: {e}")
                yield f"data: {json.dumps({'type': 'error', 'message': f'Response generation failed: {str(e)}'})}\n\n"
                return
            
            # Save conversation
            groq_chat.save_message(conv_id, "user", transcribed_text, "voice_stream")
            groq_chat.save_message(conv_id, "assistant", full_response, "voice_stream")
            
            # Step 4: Generate audio (optional)
            try:
                print("Generating audio response...")
                audio_response = await voice_service.text_to_speech(remove_emojis(full_response), 
                    voice_id, 
                    detected_language or language  # Use detected language for voice
                )
                
                if audio_response and len(audio_response) > 0:
                    audio_base64 = base64.b64encode(audio_response).decode('utf-8')
                    yield f"data: {json.dumps({'type': 'audio', 'audio_data': audio_base64, 'format': 'mp3'})}\n\n"
                else:
                    # Signal frontend to use browser TTS
                    yield f"data: {json.dumps({'type': 'use_browser_tts', 'text': full_response})}\n\n"
            except Exception as e:
                print(f"Audio generation error: {e}")
                yield f"data: {json.dumps({'type': 'use_browser_tts', 'text': full_response})}\n\n"
            
            # Send completion
            yield f"data: {json.dumps({'type': 'complete', 'full_text': full_response, 'conversation_id': conv_id})}\n\n"
            
        except Exception as e:
            print(f"Error in streaming: {e}")
            import traceback
            traceback.print_exc()
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
    
    return StreamingResponse(
        generate_stream(), 
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )

@router.post("/process")
async def unified_voice_endpoint(
    audio_file: UploadFile = File(None),
    text: str = Form(None),
    action: str = Form("voice_chat"),
    voice_id: Optional[str] = Form(None),
    language: Optional[str] = Form(None),
    user_id: str = Form("web_user"),
    conversation_id: str = Form(None)
):
    """
    Unified voice endpoint that handles:
    - voice_chat: Complete voice-to-voice chat (audio input -> text -> AI response -> audio output)
    - stt: Speech-to-text only (audio input -> text output)
    - tts: Text-to-speech only (text input -> audio output)
    Supports multi-language, noise reduction, and emotion detection.
    """
    try:
        print(f"Voice endpoint called with action: {action}, user_id: {user_id}, language: {language}")
        
        if action == "voice_chat":
            if not audio_file:
                print("No audio file provided")
                raise HTTPException(status_code=400, detail="Audio file required for voice chat")
            
            print(f"Audio file received: {audio_file.filename}, content_type: {audio_file.content_type}")
            # Accept audio files and also application/octet-stream (some browsers send this)
            valid_types = ['audio/', 'application/octet-stream', 'video/webm']
            is_valid = any(audio_file.content_type and ct in audio_file.content_type for ct in valid_types)
            if not is_valid:
                print(f"Invalid content type: {audio_file.content_type}")
                raise HTTPException(status_code=400, detail=f"Invalid file type: {audio_file.content_type}. Expected audio file.")
            
            # Step 1: Convert speech to text
            audio_content = await audio_file.read()
            print(f"Audio content size: {len(audio_content)} bytes")
            
            transcribed_text, detected_language = await voice_service.speech_to_text(audio_content, language, audio_file.content_type)
            print(f"Transcribed text: {transcribed_text}, Detected language: {detected_language}")
            
            # Check for common misrecognitions
            common_errors = ["thank you", "thanks", "grazie", "merci", "danke", "gracias", "thank", "you"]
            if transcribed_text.lower().strip() in common_errors:
                print(f"⚠️ MICROPHONE ISSUE: Whisper heard '{transcribed_text}' - likely wrong microphone or low volume")
                # Provide helpful feedback
                transcribed_text = f"{transcribed_text} (Microphone may not be working correctly. Please check: 1) Correct microphone selected 2) Volume is high 3) Speaking clearly)"
            
            if not transcribed_text or "couldn't understand" in transcribed_text.lower() or "could not transcribe" in transcribed_text.lower():
                print("Transcription failed")
                raise HTTPException(status_code=400, detail="Could not transcribe audio")
            
            # Step 2: Detect emotion
            emotion_data = await voice_service.detect_emotion(transcribed_text)
            print(f"Detected emotion: {emotion_data}")
            
            # Step 3: Generate healthcare response with context
            from modules_consolidated.chat import groq_chat
            
            # Use provided conversation_id or create new one
            if not conversation_id:
                conversation_id = f"{user_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            
            print(f"Using conversation_id: {conversation_id}")
            recent_history = groq_chat.get_recent_messages(conversation_id, limit=5)
            context = "\n".join([f"{msg['role']}: {msg['content']}" for msg in recent_history])
            
            # Generate healthcare response with proper context
            print(f"🤖 Generating healthcare response for: '{transcribed_text}'")
            
            # Use the chat module's method directly with proper parameters
            healthcare_response = groq_chat.generate_healthcare_response(
                message=transcribed_text,
                chat_type="symptoms",
                conversation_history=recent_history,
                language="hindi" if detected_language in ['hi', 'hindi'] else "english",
                force_english=True  # Force Roman script (Hinglish), not Devanagari
            )
            
            print(f"✅ Healthcare response generated ({len(healthcare_response)} chars)")
            print(f"   Preview: {healthcare_response[:150]}...")
            
            # Save conversation
            groq_chat.save_message(conversation_id, "user", transcribed_text, "voice_chat")
            groq_chat.save_message(conversation_id, "assistant", healthcare_response, "voice_chat")
            
            # Step 4: Convert response to speech (try Google Cloud TTS first, then ElevenLabs, fallback to browser TTS)
            audio_response = None
            
            # Try Google Cloud TTS first
            try:
                from modules_consolidated.voice_live import live_voice_service
                if live_voice_service.tts_client:
                    print("🔊 Using Google Cloud TTS")
                    audio_response = await live_voice_service.stream_text_to_speech(remove_emojis(healthcare_response), 
                        detected_language or language or "en"
                    )
                    print(f"✅ Google Cloud TTS audio generated: {len(audio_response) if audio_response else 0} bytes")
            except Exception as e:
                print(f"⚠️ Google Cloud TTS failed: {e}")
            
            # Fallback to ElevenLabs if Google TTS didn't work
            if not audio_response or len(audio_response) == 0:
                print("🔊 Trying ElevenLabs TTS")
                audio_response = await voice_service.text_to_speech(remove_emojis(healthcare_response), voice_id, detected_language or language)
                print(f"Audio response size: {len(audio_response) if audio_response else 0} bytes")
            
            # Prepare response
            response_data = {
                "transcribed_text": transcribed_text,
                "ai_response": healthcare_response,
                "conversation_id": conversation_id,
                "audio_available": bool(audio_response and len(audio_response) > 0),
                "use_browser_tts": not bool(audio_response and len(audio_response) > 0),  # Tell frontend to use browser TTS
                "detected_language": detected_language or language or "en",
                "emotion": emotion_data,
                "timestamp": datetime.now().isoformat()
            }
            
            if audio_response and len(audio_response) > 0:
                response_data["audio_data"] = base64.b64encode(audio_response).decode('utf-8')
                response_data["audio_format"] = "mp3"
            else:
                print("⚠️ No audio from ElevenLabs, frontend will use browser TTS")
            
            return response_data
        
        elif action == "stt":
            if not audio_file:
                raise HTTPException(status_code=400, detail="Audio file required for speech-to-text")
            
            if not audio_file.content_type or not audio_file.content_type.startswith('audio/'):
                raise HTTPException(status_code=400, detail="File must be an audio file")
            
            audio_content = await audio_file.read()
            transcribed_text, detected_language = await voice_service.speech_to_text(audio_content, language, audio_file.content_type)
            
            emotion_data = await voice_service.detect_emotion(transcribed_text)
            
            return {
                "transcribed_text": transcribed_text,
                "detected_language": detected_language or language or "en",
                "emotion": emotion_data,
                "timestamp": datetime.now().isoformat()
            }
        
        elif action == "tts":
            if not text:
                raise HTTPException(status_code=400, detail="Text required for text-to-speech")
            
            if len(text) > 5000:
                raise HTTPException(status_code=400, detail="Text too long (max 5000 characters)")
            
            if not voice_service.elevenlabs_api_key or voice_service.elevenlabs_api_key == "your_elevenlabs_api_key_here":
                raise HTTPException(
                    status_code=503, 
                    detail="ElevenLabs API key not configured. Please set ELEVENLABS_API_KEY in .env file"
                )
            
            audio_data = await voice_service.text_to_speech(remove_emojis(text), voice_id, language)
            
            if not audio_data:
                raise HTTPException(
                    status_code=500, 
                    detail="Failed to generate speech. Check ElevenLabs API key and voice ID."
                )
            
            return StreamingResponse(
                io.BytesIO(audio_data),
                media_type="audio/mpeg",
                headers={"Content-Disposition": "attachment; filename=speech.mp3"}
            )
        
        else:
            raise HTTPException(status_code=400, detail="Invalid action. Use 'voice_chat', 'stt', or 'tts'")
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error processing voice request: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error processing voice request: {str(e)}")

@router.get("/config")
async def get_voice_config():
    """Get voice service configuration and available voices"""
    try:
        api_voices = []
        if voice_service.elevenlabs_api_key and voice_service.elevenlabs_api_key != "your_elevenlabs_api_key_here":
            try:
                url = "https://api.elevenlabs.io/v1/voices"
                headers = {"xi-api-key": voice_service.elevenlabs_api_key}
                response = requests.get(url, headers=headers, timeout=10)
                
                if response.status_code == 200:
                    voices_data = response.json()
                    api_voices = [
                        {
                            "voice_id": voice["voice_id"],
                            "name": voice["name"],
                            "category": voice.get("category", "premade"),
                            "supported_languages": voice.get("supported_languages", ["en"])
                        }
                        for voice in voices_data.get("voices", [])[:10]
                    ]
            except Exception as e:
                print(f"Error fetching voices: {e}")
        
        return {
            "service": "Dhanush AI Voice Service",
            "stt_provider": "Groq Whisper",
            "tts_provider": "ElevenLabs",
            "groq_configured": voice_service.groq_client is not None,
            "elevenlabs_configured": bool(voice_service.elevenlabs_api_key and voice_service.elevenlabs_api_key != "your_elevenlabs_api_key_here"),
            "default_voice_id": voice_service.voice_id,
            "predefined_voices": settings.AVAILABLE_VOICES,
            "api_voices": api_voices,
            "whisper_model": "whisper-large-v3",
            "supported_languages": voice_service.supported_languages,
            "noise_reduction_enabled": True,
            "emotion_detection_enabled": True,
            "supported_actions": ["voice_chat", "stt", "tts"],
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting voice config: {str(e)}")

@router.get("/test")
async def test_voice_service():
    """Test voice service availability"""
    return {
        "service": "Voice Service Test",
        "groq_available": voice_service.groq_client is not None,
        "elevenlabs_available": bool(voice_service.elevenlabs_api_key and voice_service.elevenlabs_api_key != "your_elevenlabs_api_key_here"),
        "noise_reduction_available": True,
        "emotion_detection_available": True,
        "supported_languages": voice_service.supported_languages,
        "timestamp": datetime.now().isoformat()
    }
