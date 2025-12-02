"""
Enhanced Real-time Voice Assistant with Streaming, Emotion Detection, and Multilingual Support
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, File, UploadFile, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import asyncio
import json
import io
import tempfile
import os
import base64
import numpy as np
import soundfile as sf
import noisereduce as nr
from typing import Optional, List, Dict, Any
from datetime import datetime
import requests
from groq import Groq
import sys
from textblob import TextBlob
import librosa
try:
    from transformers import pipeline
    import torch
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    print("⚠️ Transformers not available, using basic emotion detection")
# try:
#     import webrtcvad
#     WEBRTC_AVAILABLE = True
# except ImportError:
#     WEBRTC_AVAILABLE = False
#     print("⚠️ WebRTC VAD not available, using fallback implementation")

from .vad_fallback import create_vad
import collections
import threading
import queue
import time

# Add parent directory to path for config import
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import settings

router = APIRouter()

class VoiceStreamingService:
    def __init__(self):
        self.groq_client = None
        self.elevenlabs_api_key = settings.ELEVENLABS_API_KEY
        self.voice_id = settings.ELEVENLABS_VOICE_ID
        self.active_connections: Dict[str, WebSocket] = {}
        self.conversation_states: Dict[str, Dict] = {}
        
        # Enhanced language support with voice models
        self.supported_languages = {
            "en": {"name": "English", "voice_model": "eleven_multilingual_v2", "whisper_code": "en"},
            "hi": {"name": "Hindi", "voice_model": "eleven_multilingual_v2", "whisper_code": "hi"},
            "es": {"name": "Spanish", "voice_model": "eleven_multilingual_v2", "whisper_code": "es"},
            "fr": {"name": "French", "voice_model": "eleven_multilingual_v2", "whisper_code": "fr"},
            "de": {"name": "German", "voice_model": "eleven_multilingual_v2", "whisper_code": "de"},
            "it": {"name": "Italian", "voice_model": "eleven_multilingual_v2", "whisper_code": "it"},
            "pt": {"name": "Portuguese", "voice_model": "eleven_multilingual_v2", "whisper_code": "pt"},
            "zh": {"name": "Chinese", "voice_model": "eleven_multilingual_v2", "whisper_code": "zh"},
            "ja": {"name": "Japanese", "voice_model": "eleven_multilingual_v2", "whisper_code": "ja"},
            "ko": {"name": "Korean", "voice_model": "eleven_multilingual_v2", "whisper_code": "ko"},
            "ar": {"name": "Arabic", "voice_model": "eleven_multilingual_v2", "whisper_code": "ar"},
            "te": {"name": "Telugu", "voice_model": "eleven_multilingual_v2", "whisper_code": "te"},
            "ta": {"name": "Tamil", "voice_model": "eleven_multilingual_v2", "whisper_code": "ta"},
            "mr": {"name": "Marathi", "voice_model": "eleven_multilingual_v2", "whisper_code": "mr"},
            "pa": {"name": "Punjabi", "voice_model": "eleven_multilingual_v2", "whisper_code": "pa"}
        }
        
        # Voice Activity Detection with fallback
        self.vad = create_vad(aggressiveness=2, use_advanced=True)
        self.sample_rate = 16000
        self.frame_duration_ms = 30
        self.frame_size = int(self.sample_rate * self.frame_duration_ms / 1000)
        # self.vad_type = "WebRTC" if WEBRTC_AVAILABLE else "Fallback"
        
        self.init_clients()
        self.init_emotion_models()
    
    def init_clients(self):
        """Initialize Groq and ElevenLabs clients"""
        try:
            if settings.GROQ_API_KEY:
                self.groq_client = Groq(api_key=settings.GROQ_API_KEY)
                print("✅ Groq client initialized for real-time STT")
            else:
                print("⚠️ Groq API key not found")
            
            if self.elevenlabs_api_key and self.elevenlabs_api_key != "your_elevenlabs_api_key_here":
                print("✅ ElevenLabs configured for multilingual TTS")
            else:
                print("⚠️ ElevenLabs API key not configured")
                
        except Exception as e:
            print(f"❌ Error initializing clients: {e}")
    
    def init_emotion_models(self):
        """Initialize advanced emotion detection models"""
        if not TRANSFORMERS_AVAILABLE:
            print("⚠️ Transformers not available, using basic emotion detection")
            self.emotion_classifier = None
            self.sentiment_classifier = None
            return
            
        try:
            # Initialize emotion detection pipeline
            self.emotion_classifier = pipeline(
                "text-classification",
                model="j-hartmann/emotion-english-distilroberta-base",
                device=0 if torch.cuda.is_available() else -1
            )
            
            # Initialize sentiment analysis
            self.sentiment_classifier = pipeline(
                "sentiment-analysis",
                model="cardiffnlp/twitter-roberta-base-sentiment-latest",
                device=0 if torch.cuda.is_available() else -1
            )
            
            print("✅ Advanced emotion detection models loaded")
        except Exception as e:
            print(f"⚠️ Could not load advanced models, using fallback: {e}")
            self.emotion_classifier = None
            self.sentiment_classifier = None
    
    async def detect_voice_activity(self, audio_data: bytes) -> bool:
        """Detect if audio contains speech using WebRTC VAD or fallback"""
        # try:
        #     if WEBRTC_AVAILABLE and hasattr(self.vad, 'is_speech'):
        #         # Use WebRTC VAD
        #         return await self._webrtc_vad_detection(audio_data)
        #     else:
        #         # Use fallback VAD
        #         return await self._fallback_vad_detection(audio_data)
            
        # except Exception as e:
        #     print(f"VAD error: {e}")
        #     return True  # Assume speech if VAD fails
    
    async def _webrtc_vad_detection(self, audio_data: bytes) -> bool:
        """WebRTC VAD detection"""
        try:
            # Convert to 16kHz mono if needed
            audio_array, sr = librosa.load(io.BytesIO(audio_data), sr=16000, mono=True)
            
            # Convert to 16-bit PCM
            audio_16bit = (audio_array * 32767).astype(np.int16)
            
            # Process in frames
            frames = []
            for i in range(0, len(audio_16bit), self.frame_size):
                frame = audio_16bit[i:i + self.frame_size]
                if len(frame) == self.frame_size:
                    frames.append(frame.tobytes())
            
            # Check VAD for each frame
            speech_frames = 0
            for frame in frames:
                if self.vad.is_speech(frame, self.sample_rate):
                    speech_frames += 1
            
            # Return True if more than 30% of frames contain speech
            return speech_frames / len(frames) > 0.3 if frames else False
            
        except Exception as e:
            print(f"WebRTC VAD error: {e}")
            return True
    
    async def _fallback_vad_detection(self, audio_data: bytes) -> bool:
        """Fallback VAD detection using librosa"""
        try:
            if hasattr(self.vad, 'detect_voice_activity_advanced'):
                # Use advanced librosa VAD
                return self.vad.detect_voice_activity_advanced(audio_data)
            elif hasattr(self.vad, 'is_speech'):
                # Use simple fallback VAD
                audio_array, sr = librosa.load(io.BytesIO(audio_data), sr=16000, mono=True)
                audio_16bit = (audio_array * 32767).astype(np.int16)
                
                # Process in chunks
                chunk_size = self.frame_size
                speech_chunks = 0
                total_chunks = 0
                
                for i in range(0, len(audio_16bit), chunk_size):
                    chunk = audio_16bit[i:i + chunk_size]
                    if len(chunk) == chunk_size:
                        if self.vad.is_speech(chunk.tobytes(), self.sample_rate):
                            speech_chunks += 1
                        total_chunks += 1
                
                return speech_chunks / total_chunks > 0.3 if total_chunks > 0 else False
            else:
                # Basic energy-based detection
                audio_array, sr = librosa.load(io.BytesIO(audio_data), sr=16000, mono=True)
                rms_energy = np.sqrt(np.mean(audio_array ** 2))
                return rms_energy > 0.01
                
        except Exception as e:
            print(f"Fallback VAD error: {e}")
            return True
    
    async def enhanced_emotion_detection(self, text: str, audio_features: Optional[Dict] = None) -> Dict[str, Any]:
        """Advanced emotion and tone detection combining text and audio analysis"""
        try:
            result = {
                "primary_emotion": "neutral",
                "confidence": 0.0,
                "emotions": {},
                "sentiment": {"label": "neutral", "score": 0.0},
                "tone": "neutral",
                "intensity": "medium",
                "audio_features": audio_features or {}
            }
            
            if not text.strip():
                return result
            
            # Advanced text-based emotion detection
            if self.emotion_classifier:
                emotions = self.emotion_classifier(text)
                if emotions:
                    emotion_scores = {}
                    for emotion in emotions:
                        emotion_scores[emotion['label']] = emotion['score']
                    
                    result["emotions"] = emotion_scores
                    result["primary_emotion"] = max(emotion_scores, key=emotion_scores.get)
                    result["confidence"] = max(emotion_scores.values())
            
            # Enhanced sentiment analysis
            if self.sentiment_classifier:
                sentiment = self.sentiment_classifier(text)
                if sentiment:
                    result["sentiment"] = {
                        "label": sentiment[0]['label'],
                        "score": sentiment[0]['score']
                    }
            
            # Fallback to TextBlob if advanced models fail
            if result["confidence"] == 0.0:
                blob = TextBlob(text)
                polarity = blob.sentiment.polarity
                
                if polarity > 0.3:
                    result["primary_emotion"] = "joy"
                    result["confidence"] = abs(polarity)
                elif polarity < -0.3:
                    result["primary_emotion"] = "sadness"
                    result["confidence"] = abs(polarity)
                else:
                    result["primary_emotion"] = "neutral"
                    result["confidence"] = 1 - abs(polarity)
            
            # Determine tone and intensity
            if result["confidence"] > 0.7:
                result["intensity"] = "high"
            elif result["confidence"] > 0.4:
                result["intensity"] = "medium"
            else:
                result["intensity"] = "low"
            
            # Map emotion to tone
            emotion_to_tone = {
                "joy": "positive",
                "happiness": "positive",
                "love": "positive",
                "excitement": "energetic",
                "sadness": "somber",
                "anger": "aggressive",
                "fear": "anxious",
                "surprise": "curious",
                "disgust": "negative",
                "neutral": "neutral"
            }
            
            result["tone"] = emotion_to_tone.get(result["primary_emotion"], "neutral")
            
            return result
            
        except Exception as e:
            print(f"Emotion detection error: {e}")
            return {
                "primary_emotion": "neutral",
                "confidence": 0.0,
                "emotions": {},
                "sentiment": {"label": "neutral", "score": 0.0},
                "tone": "neutral",
                "intensity": "medium",
                "audio_features": {}
            }
    
    async def extract_audio_features(self, audio_data: bytes) -> Dict[str, float]:
        """Extract audio features for emotion analysis"""
        try:
            # Load audio
            audio_array, sr = librosa.load(io.BytesIO(audio_data), sr=22050, mono=True)
            
            # Extract features
            features = {}
            
            # Spectral features
            features["spectral_centroid"] = float(np.mean(librosa.feature.spectral_centroid(y=audio_array, sr=sr)))
            features["spectral_rolloff"] = float(np.mean(librosa.feature.spectral_rolloff(y=audio_array, sr=sr)))
            features["zero_crossing_rate"] = float(np.mean(librosa.feature.zero_crossing_rate(audio_array)))
            
            # MFCC features
            mfccs = librosa.feature.mfcc(y=audio_array, sr=sr, n_mfcc=13)
            for i in range(min(5, mfccs.shape[0])):  # First 5 MFCCs
                features[f"mfcc_{i+1}"] = float(np.mean(mfccs[i]))
            
            # Tempo and rhythm
            tempo, _ = librosa.beat.beat_track(y=audio_array, sr=sr)
            features["tempo"] = float(tempo)
            
            # Energy and loudness
            features["rms_energy"] = float(np.mean(librosa.feature.rms(y=audio_array)))
            
            return features
            
        except Exception as e:
            print(f"Audio feature extraction error: {e}")
            return {}
    
    async def detect_language_from_audio(self, audio_data: bytes) -> str:
        """Detect language from audio using Whisper"""
        try:
            if not self.groq_client:
                return "en"
            
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_file:
                temp_file.write(audio_data)
                temp_path = temp_file.name
            
            try:
                with open(temp_path, "rb") as audio_file:
                    # Use Whisper for language detection
                    transcription = self.groq_client.audio.transcriptions.create(
                        file=audio_file,
                        model="whisper-large-v3",
                        response_format="json"
                    )
                
                detected_lang = transcription.get("language", "en")
                
                # Map Whisper language codes to our supported languages
                lang_mapping = {
                    "english": "en", "hindi": "hi", "spanish": "es", "french": "fr",
                    "german": "de", "italian": "it", "portuguese": "pt", "chinese": "zh",
                    "japanese": "ja", "korean": "ko", "arabic": "ar", "telugu": "te",
                    "tamil": "ta", "marathi": "mr", "punjabi": "pa"
                }
                
                return lang_mapping.get(detected_lang, detected_lang[:2] if len(detected_lang) > 2 else "en")
                
            finally:
                os.unlink(temp_path)
                
        except Exception as e:
            print(f"Language detection error: {e}")
            return "en"
    
    async def stream_transcription(self, audio_data: bytes, language: Optional[str] = None) -> Dict[str, Any]:
        """Real-time transcription with streaming support"""
        try:
            if not self.groq_client:
                return {"error": "STT service not available"}
            
            # Detect language if not provided
            if not language:
                language = await self.detect_language_from_audio(audio_data)
            
            # Extract audio features for emotion analysis
            audio_features = await self.extract_audio_features(audio_data)
            
            # Check for voice activity
            has_speech = await self.detect_voice_activity(audio_data)
            if not has_speech:
                return {
                    "transcribed_text": "",
                    "language": language,
                    "has_speech": False,
                    "audio_features": audio_features
                }
            
            # Preprocess audio
            audio_array, sr = librosa.load(io.BytesIO(audio_data), sr=16000, mono=True)
            
            # Apply noise reduction
            reduced_audio = nr.reduce_noise(y=audio_array, sr=sr, stationary=True)
            
            # Save processed audio
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_file:
                sf.write(temp_file.name, reduced_audio, sr)
                temp_path = temp_file.name
            
            try:
                with open(temp_path, "rb") as audio_file:
                    transcription = self.groq_client.audio.transcriptions.create(
                        file=audio_file,
                        model="whisper-large-v3",
                        response_format="json",
                        language=self.supported_languages.get(language, {}).get("whisper_code", language)
                    )
                
                transcribed_text = transcription.get("text", "").strip()
                detected_language = transcription.get("language", language)
                
                return {
                    "transcribed_text": transcribed_text,
                    "language": detected_language,
                    "has_speech": True,
                    "audio_features": audio_features,
                    "confidence": 1.0  # Whisper doesn't provide confidence scores
                }
                
            finally:
                os.unlink(temp_path)
                
        except Exception as e:
            print(f"Streaming transcription error: {e}")
            return {"error": str(e)}
    
    async def generate_multilingual_response(self, text: str, language: str, emotion_data: Dict, conversation_history: List = None) -> str:
        """Generate contextual response considering language and emotion"""
        try:
            from modules_consolidated.chat import groq_chat
            
            # Create emotion-aware prompt
            emotion_context = f"""
Language: {self.supported_languages.get(language, {}).get('name', language)}
Detected Emotion: {emotion_data.get('primary_emotion', 'neutral')} (confidence: {emotion_data.get('confidence', 0):.2f})
Tone: {emotion_data.get('tone', 'neutral')}
Intensity: {emotion_data.get('intensity', 'medium')}

Please respond appropriately to the user's emotional state and in their preferred language style.
If the user seems distressed, be more empathetic. If excited, match their energy appropriately.
"""
            
            enhanced_prompt = f"{emotion_context}\n\nUser message: {text}"
            
            response = groq_chat.generate_healthcare_response(
                enhanced_prompt, 
                chat_type="general",
                conversation_history=conversation_history,
                language=language,
                force_english=False
            )
            
            return response
            
        except Exception as e:
            print(f"Response generation error: {e}")
            return "I'm sorry, I couldn't process your request at the moment."
    
    async def stream_text_to_speech(self, text: str, language: str = "en", voice_id: Optional[str] = None, emotion_data: Optional[Dict] = None) -> bytes:
        """Generate speech with emotion-aware voice settings"""
        try:
            if not self.elevenlabs_api_key or self.elevenlabs_api_key == "your_elevenlabs_api_key_here":
                return b""
            
            voice_id = voice_id or self.voice_id
            
            # Adjust voice settings based on emotion
            base_settings = {
                "stability": 0.5,
                "similarity_boost": 0.5,
                "style": 0.0,
                "use_speaker_boost": True
            }
            
            if emotion_data:
                emotion = emotion_data.get("primary_emotion", "neutral")
                intensity = emotion_data.get("intensity", "medium")
                
                # Adjust settings based on emotion
                if emotion in ["joy", "excitement", "happiness"]:
                    base_settings["style"] = 0.3 if intensity == "high" else 0.1
                    base_settings["stability"] = 0.6
                elif emotion in ["sadness", "fear"]:
                    base_settings["stability"] = 0.7
                    base_settings["style"] = -0.2
                elif emotion == "anger":
                    base_settings["stability"] = 0.4
                    base_settings["style"] = 0.4
            
            # Select appropriate model for language
            lang_config = self.supported_languages.get(language, self.supported_languages["en"])
            model = lang_config["voice_model"]
            
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
            headers = {
                "Accept": "audio/mpeg",
                "Content-Type": "application/json",
                "xi-api-key": self.elevenlabs_api_key
            }
            
            data = {
                "text": text,
                "model_id": model,
                "voice_settings": base_settings
            }
            
            response = requests.post(url, json=data, headers=headers, timeout=30)
            
            if response.status_code == 200:
                return response.content
            else:
                print(f"TTS API error: {response.status_code} - {response.text}")
                return b""
                
        except Exception as e:
            print(f"Streaming TTS error: {e}")
            return b""

# Global instance
streaming_service = VoiceStreamingService()

@router.websocket("/stream")
async def voice_streaming_websocket(websocket: WebSocket):
    """WebSocket endpoint for real-time voice streaming"""
    await websocket.accept()
    
    connection_id = f"conn_{int(time.time() * 1000)}"
    streaming_service.active_connections[connection_id] = websocket
    streaming_service.conversation_states[connection_id] = {
        "language": "en",
        "conversation_history": [],
        "user_preferences": {},
        "session_start": datetime.now()
    }
    
    try:
        await websocket.send_json({
            "type": "connection_established",
            "connection_id": connection_id,
            "supported_languages": list(streaming_service.supported_languages.keys()),
            "features": ["real_time_transcription", "emotion_detection", "multilingual_support", "voice_activity_detection"]
        })
        
        while True:
            try:
                # Receive audio data or control messages
                data = await websocket.receive()
                
                if data["type"] == "websocket.receive":
                    if "bytes" in data:
                        # Handle audio data
                        audio_data = data["bytes"]
                        await process_streaming_audio(websocket, connection_id, audio_data)
                    
                    elif "text" in data:
                        # Handle control messages
                        message = json.loads(data["text"])
                        await handle_control_message(websocket, connection_id, message)
                        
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
        if connection_id in streaming_service.active_connections:
            del streaming_service.active_connections[connection_id]
        if connection_id in streaming_service.conversation_states:
            del streaming_service.conversation_states[connection_id]

async def process_streaming_audio(websocket: WebSocket, connection_id: str, audio_data: bytes):
    """Process streaming audio data in real-time"""
    try:
        state = streaming_service.conversation_states[connection_id]
        
        # Send processing status
        await websocket.send_json({
            "type": "processing",
            "status": "transcribing"
        })
        
        # Stream transcription
        transcription_result = await streaming_service.stream_transcription(
            audio_data, 
            state.get("language")
        )
        
        if "error" in transcription_result:
            await websocket.send_json({
                "type": "error",
                "message": transcription_result["error"]
            })
            return
        
        if not transcription_result.get("has_speech"):
            await websocket.send_json({
                "type": "no_speech_detected"
            })
            return
        
        transcribed_text = transcription_result["transcribed_text"]
        if not transcribed_text:
            return
        
        # Send transcription result
        await websocket.send_json({
            "type": "transcription",
            "text": transcribed_text,
            "language": transcription_result["language"],
            "audio_features": transcription_result.get("audio_features", {})
        })
        
        # Enhanced emotion detection
        await websocket.send_json({
            "type": "processing",
            "status": "analyzing_emotion"
        })
        
        emotion_data = await streaming_service.enhanced_emotion_detection(
            transcribed_text,
            transcription_result.get("audio_features")
        )
        
        await websocket.send_json({
            "type": "emotion_analysis",
            "emotion_data": emotion_data
        })
        
        # Generate response
        await websocket.send_json({
            "type": "processing",
            "status": "generating_response"
        })
        
        response_text = await streaming_service.generate_multilingual_response(
            transcribed_text,
            transcription_result["language"],
            emotion_data,
            state["conversation_history"]
        )
        
        # Update conversation history
        state["conversation_history"].extend([
            {"role": "user", "content": transcribed_text, "timestamp": datetime.now().isoformat()},
            {"role": "assistant", "content": response_text, "timestamp": datetime.now().isoformat()}
        ])
        
        # Keep only last 20 messages
        if len(state["conversation_history"]) > 20:
            state["conversation_history"] = state["conversation_history"][-20:]
        
        await websocket.send_json({
            "type": "response",
            "text": response_text,
            "emotion_context": emotion_data
        })
        
        # Generate speech
        await websocket.send_json({
            "type": "processing",
            "status": "generating_speech"
        })
        
        audio_response = await streaming_service.stream_text_to_speech(
            response_text,
            transcription_result["language"],
            emotion_data=emotion_data
        )
        
        if audio_response:
            await websocket.send_json({
                "type": "audio_response",
                "audio_data": base64.b64encode(audio_response).decode('utf-8'),
                "format": "mp3"
            })
        
        await websocket.send_json({
            "type": "processing_complete"
        })
        
    except Exception as e:
        await websocket.send_json({
            "type": "error",
            "message": f"Audio processing error: {str(e)}"
        })

async def handle_control_message(websocket: WebSocket, connection_id: str, message: Dict):
    """Handle control messages from client"""
    try:
        msg_type = message.get("type")
        state = streaming_service.conversation_states[connection_id]
        
        if msg_type == "set_language":
            language = message.get("language", "en")
            if language in streaming_service.supported_languages:
                state["language"] = language
                await websocket.send_json({
                    "type": "language_set",
                    "language": language,
                    "language_name": streaming_service.supported_languages[language]["name"]
                })
        
        elif msg_type == "get_status":
            await websocket.send_json({
                "type": "status",
                "connection_id": connection_id,
                "language": state["language"],
                "conversation_length": len(state["conversation_history"]),
                "session_duration": str(datetime.now() - state["session_start"])
            })
        
        elif msg_type == "clear_history":
            state["conversation_history"] = []
            await websocket.send_json({
                "type": "history_cleared"
            })
        
        elif msg_type == "get_languages":
            await websocket.send_json({
                "type": "supported_languages",
                "languages": streaming_service.supported_languages
            })
            
    except Exception as e:
        await websocket.send_json({
            "type": "error",
            "message": f"Control message error: {str(e)}"
        })

@router.get("/streaming/status")
async def get_streaming_status():
    """Get status of streaming service"""
    return {
        "service": "Dhanush AI Real-time Voice Streaming",
        "active_connections": len(streaming_service.active_connections),
        "supported_languages": len(streaming_service.supported_languages),
        "features": {
            "real_time_transcription": True,
            "emotion_detection": streaming_service.emotion_classifier is not None,
            "multilingual_support": True,
            "voice_activity_detection": True,
            "audio_feature_extraction": True,
            "streaming_tts": bool(streaming_service.elevenlabs_api_key)
        },
        "models": {
            "stt": "Groq Whisper Large V3",
            "emotion": "DistilRoBERTa + Twitter RoBERTa" if streaming_service.emotion_classifier else "TextBlob",
            "tts": "ElevenLabs Multilingual V2",
            "vad": f"{streaming_service.vad_type} VAD"
        },
        "timestamp": datetime.now().isoformat()
    }
