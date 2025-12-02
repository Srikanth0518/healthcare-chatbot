"""
GPT-4o Realtime API Integration
Ultra-low latency speech-to-speech using OpenAI Realtime API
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
import websockets

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import settings

router = APIRouter()

class RealtimeVoiceService:
    def __init__(self):
        self.openai_api_key = settings.OPENAI_API_KEY
        self.model = settings.OPENAI_REALTIME_MODEL
        self.active_sessions: Dict[str, Any] = {}
        
    async def create_realtime_session(
        self,
        session_id: str,
        language: str = "en",
        instructions: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create a new GPT-4o Realtime session"""
        
        if not self.openai_api_key or self.openai_api_key == "your_openai_api_key_here":
            raise HTTPException(
                status_code=500,
                detail="OpenAI API key not configured. Please set OPENAI_API_KEY in .env"
            )
        
        # Default healthcare instructions with STRONG language enforcement
        if not instructions:
            if language == "en":
                instructions = """You are a helpful healthcare assistant.
                CRITICAL RULES:
                1. MUST respond in ENGLISH language ONLY
                2. MAXIMUM 2 short sentences per response
                3. Be direct and concise
                DO NOT use Indonesian, Malay, Hindi, or any other language."""
            else:
                instructions = """You are a helpful healthcare assistant.
                CRITICAL RULES:
                1. MUST respond in HINDI language ONLY
                2. MAXIMUM 2 short sentences per response
                3. Be direct and concise
                DO NOT use English, Indonesian, or any other language."""
        
        # Realtime API WebSocket URL
        ws_url = f"wss://api.openai.com/v1/realtime?model={self.model}"
        
        headers = {
            "Authorization": f"Bearer {self.openai_api_key}",
            "OpenAI-Beta": "realtime=v1"
        }
        
        try:
            # Connect to OpenAI Realtime API with timeout
            # Note: websockets 12.0+ uses 'extra_headers' parameter
            print(f"🔌 Connecting to OpenAI Realtime API...")
            ws = await asyncio.wait_for(
                websockets.connect(
                    ws_url, 
                    extra_headers=headers,
                    ping_interval=20,
                    ping_timeout=10
                ),
                timeout=30.0  # 30 second connection timeout
            )
            print(f"✅ Connected to OpenAI Realtime API")
            
            # Configure session with AUDIO-FIRST response
            session_config = {
                "type": "session.update",
                "session": {
                    "modalities": ["text", "audio"],
                    "instructions": instructions,
                    "voice": "alloy",  # Options: alloy, echo, shimmer
                    "input_audio_format": "pcm16",
                    "output_audio_format": "pcm16",
                    "input_audio_transcription": {
                        "model": "whisper-1"
                    },
                    "turn_detection": {
                        "type": "server_vad",
                        "threshold": 0.5,
                        "prefix_padding_ms": 300,
                        "silence_duration_ms": 700
                    },
                    "temperature": 0.8,
                    "max_response_output_tokens": 150  # Allow slightly longer responses
                }
            }
            
            print(f"📤 Sending session configuration...")
            await ws.send(json.dumps(session_config))
            print(f"✅ Session configuration sent")
            
            # Store session
            self.active_sessions[session_id] = {
                "ws": ws,
                "language": language,
                "created_at": datetime.now().isoformat()
            }
            
            print(f"✅ GPT-4o Realtime session created: {session_id}")
            
            return {
                "session_id": session_id,
                "status": "connected",
                "model": self.model
            }
            
        except asyncio.TimeoutError:
            print(f"❌ Timeout connecting to OpenAI Realtime API (30s)")
            raise HTTPException(status_code=504, detail="Timeout connecting to OpenAI Realtime API. Please check your internet connection and API key.")
        except websockets.exceptions.InvalidStatusCode as e:
            print(f"❌ OpenAI API returned error: {e.status_code}")
            if e.status_code == 401:
                raise HTTPException(status_code=401, detail="Invalid OpenAI API key. Please check your OPENAI_API_KEY in .env file.")
            elif e.status_code == 429:
                raise HTTPException(status_code=429, detail="OpenAI API rate limit exceeded. Please try again later.")
            else:
                raise HTTPException(status_code=500, detail=f"OpenAI API error: {e.status_code}")
        except Exception as e:
            print(f"❌ Error creating Realtime session: {e}")
            print(f"   Error type: {type(e).__name__}")
            raise HTTPException(status_code=500, detail=f"Failed to create Realtime session: {str(e)}")
    
    async def send_audio(self, session_id: str, audio_data: bytes) -> None:
        """Send audio to GPT-4o Realtime API"""
        
        if session_id not in self.active_sessions:
            raise HTTPException(status_code=404, detail="Session not found")
        
        ws = self.active_sessions[session_id]["ws"]
        
        # Convert audio to base64
        audio_base64 = base64.b64encode(audio_data).decode('utf-8')
        
        print(f"🎵 Sending {len(audio_data)} bytes ({len(audio_base64)} base64 chars) to OpenAI")
        
        # Send audio append event
        audio_event = {
            "type": "input_audio_buffer.append",
            "audio": audio_base64
        }
        
        await ws.send(json.dumps(audio_event))
        print(f"✅ Audio append event sent to OpenAI")
        
        # Small delay to ensure OpenAI processes the audio
        await asyncio.sleep(0.05)
    
    async def commit_audio(self, session_id: str) -> None:
        """Commit audio buffer and trigger response"""
        
        if session_id not in self.active_sessions:
            raise HTTPException(status_code=404, detail="Session not found")
        
        ws = self.active_sessions[session_id]["ws"]
        
        # Commit audio buffer so OpenAI can process it
        commit_event = {
            "type": "input_audio_buffer.commit"
        }
        
        print(f"📤 Committing audio buffer for session: {session_id}")
        await ws.send(json.dumps(commit_event))
        
        # Small delay to let OpenAI process the commit
        await asyncio.sleep(0.1)
        
        # Get language from session
        language = self.active_sessions[session_id].get("language", "en")
        
        # Create response with STRONG language enforcement
        if language == "en":
            instructions = """YOU MUST RESPOND IN ENGLISH ONLY.
            DO NOT use Indonesian, Malay, Hindi, or any other language.
            ONLY use ENGLISH language.
            Keep response brief (2-3 sentences).
            Be a helpful healthcare assistant."""
        else:
            instructions = """YOU MUST RESPOND IN HINDI ONLY.
            DO NOT use English, Indonesian, or any other language.
            ONLY use HINDI language.
            Keep response brief (2-3 sentences).
            Be a helpful healthcare assistant."""
        
        # Don't add a fake user message - let OpenAI use the committed audio
        
        # Small delay to ensure message is processed
        await asyncio.sleep(0.1)
        
        # Now create response with audio
        response_event = {
            "type": "response.create",
            "response": {
                "modalities": ["text", "audio"],
                "instructions": instructions + "\n\nProvide a helpful, empathetic response to the user's health question. Keep it to 2-3 short sentences.",
                "voice": "alloy",
                "output_audio_format": "pcm16",
                "max_output_tokens": 100
            }
        }
        
        print(f"📤 Requesting response from OpenAI for session: {session_id}")
        await ws.send(json.dumps(response_event))
    
    async def cancel_response(self, session_id: str) -> None:
        """Cancel current AI response (for interruption)"""
        
        if session_id not in self.active_sessions:
            raise HTTPException(status_code=404, detail="Session not found")
        
        ws = self.active_sessions[session_id]["ws"]
        
        # Send cancel event to OpenAI
        cancel_event = {
            "type": "response.cancel"
        }
        
        print(f"🛑 Canceling response for session: {session_id}")
        await ws.send(json.dumps(cancel_event))
    
    async def receive_events(self, session_id: str):
        """Receive events from GPT-4o Realtime API with timeout handling"""
        
        if session_id not in self.active_sessions:
            raise HTTPException(status_code=404, detail="Session not found")
        
        ws = self.active_sessions[session_id]["ws"]
        
        try:
            async for message in ws:
                try:
                    event = json.loads(message)
                    yield event
                except json.JSONDecodeError as e:
                    print(f"⚠️ Failed to parse OpenAI event: {e}")
                    continue
        except websockets.exceptions.ConnectionClosed as e:
            print(f"⚠️ Realtime session closed: {session_id} (code: {e.code}, reason: {e.reason})")
            await self.close_session(session_id)
        except Exception as e:
            print(f"❌ Error receiving events: {e}")
            await self.close_session(session_id)
    
    async def close_session(self, session_id: str) -> None:
        """Close a Realtime session"""
        
        if session_id in self.active_sessions:
            ws = self.active_sessions[session_id]["ws"]
            await ws.close()
            del self.active_sessions[session_id]
            print(f"✅ Realtime session closed: {session_id}")

# Global instance
realtime_service = RealtimeVoiceService()

@router.websocket("/realtime/{session_id}")
async def realtime_voice_endpoint(websocket: WebSocket, session_id: str):
    """
    WebSocket endpoint for GPT-4o Realtime voice conversations
    Ultra-low latency speech-to-speech
    """
    await websocket.accept()
    
    try:
        print(f"🎤 Realtime voice session started: {session_id}")
        
        # Send initial connection status
        await websocket.send_json({
            "type": "connection_status",
            "status": "connecting",
            "message": "Connecting to OpenAI Realtime API..."
        })
        
        # Create OpenAI Realtime session
        try:
            await realtime_service.create_realtime_session(session_id)
            
            # Send success status
            await websocket.send_json({
                "type": "connection_status",
                "status": "connected",
                "message": "Connected to OpenAI Realtime API"
            })
        except HTTPException as e:
            # Send error to client
            await websocket.send_json({
                "type": "error",
                "error": {
                    "message": e.detail,
                    "code": e.status_code
                }
            })
            return
        
        # Handle bidirectional communication
        async def receive_from_client():
            """Receive audio from client and forward to OpenAI"""
            try:
                while True:
                    data = await websocket.receive_json()
                    
                    if data.get("type") == "audio":
                        # Receive audio from client
                        audio_base64 = data.get("audio")
                        if audio_base64:
                            audio_bytes = base64.b64decode(audio_base64)
                            print(f"📥 Received audio from client: {len(audio_bytes)} bytes")
                            
                            # Send to OpenAI Realtime API (server VAD will handle turn detection)
                            await realtime_service.send_audio(session_id, audio_bytes)
                            print(f"📤 Forwarded audio to OpenAI: {len(audio_bytes)} bytes")
                        else:
                            print("⚠️ Received empty audio data")
                    
                    elif data.get("type") == "commit":
                        # With server VAD, we don't need manual commits
                        # Server VAD automatically detects when user stops speaking
                        print(f"ℹ️ Ignoring manual commit - server VAD handles turn detection")
                        pass
                    
                    elif data.get("type") == "response.cancel":
                        # User interrupted AI - cancel current response
                        print(f"🛑 User interrupted - canceling response for session: {session_id}")
                        await realtime_service.cancel_response(session_id)
                    
                    elif data.get("type") == "close":
                        break
                        
            except WebSocketDisconnect:
                print(f"Client disconnected: {session_id}")
        
        async def send_to_client():
            """Receive events from OpenAI and forward to client"""
            try:
                async for event in realtime_service.receive_events(session_id):
                    event_type = event.get("type")
                    
                    # DEBUG: Log all events from OpenAI
                    print(f"📨 OpenAI Event: {event_type}")
                    if event_type == "response.audio.delta":
                        print(f"   🔊 Audio delta size: {len(event.get('delta', ''))}")
                    elif event_type == "response.text.delta":
                        print(f"   📝 Text delta: {event.get('delta', '')}")
                    elif event_type == "conversation.item.created":
                        item = event.get('item', {})
                        if item.get('role') == 'user':
                            content = item.get('content', [])
                            if content:
                                transcript = content[0].get('transcript', '')
                                if transcript:
                                    print(f"   🎤 USER SAID: '{transcript}'")
                                else:
                                    print(f"   ⚠️ Transcript is None - waiting for transcription.completed event")
                                    print(f"   📋 Item ID: {item.get('id', 'unknown')}")
                        elif item.get('role') == 'assistant':
                            print(f"   🤖 AI RESPONSE ITEM CREATED")
                    elif event_type == "conversation.item.input_audio_transcription.completed":
                        transcript = event.get('transcript', '')
                        item_id = event.get('item_id', '')
                        print(f"   ✅ TRANSCRIPTION COMPLETED: '{transcript}' (item: {item_id})")
                    elif event_type == "conversation.item.input_audio_transcription.failed":
                        error = event.get('error', {})
                        print(f"   ❌ TRANSCRIPTION FAILED: {error}")
                    elif event_type == "response.audio_transcript.delta":
                        print(f"   📝 AI saying: {event.get('delta', '')}")
                    elif event_type == "response.created":
                        print(f"   ✅ AI RESPONSE STARTED - should generate audio")
                    elif event_type == "response.output_item.added":
                        print(f"   ➕ Output item added: {event.get('item', {}).get('type', 'unknown')}")
                    elif event_type == "input_audio_buffer.speech_started":
                        print(f"   🗣️ SERVER VAD: User started speaking")
                    elif event_type == "input_audio_buffer.speech_stopped":
                        print(f"   🤐 SERVER VAD: User stopped speaking - will auto-generate response")
                    elif event_type == "input_audio_buffer.committed":
                        print(f"   ✅ Audio buffer committed by server VAD")
                    elif event_type == "error":
                        print(f"   ❌ Error: {event.get('error', {})}")
                    
                    # Forward relevant events to client
                    if event_type in [
                        "response.audio.delta",
                        "response.audio.done",
                        "response.audio_transcript.delta",  # AI's speech text
                        "response.audio_transcript.done",
                        "response.text.delta",
                        "response.text.done",
                        "response.done",
                        "response.created",  # Response started
                        "response.output_item.added",  # Output item added
                        "input_audio_buffer.speech_started",
                        "input_audio_buffer.speech_stopped",
                        "input_audio_buffer.committed",  # Buffer committed
                        "conversation.item.created",
                        "conversation.item.input_audio_transcription.completed",
                        "conversation.item.input_audio_transcription.failed",
                        "error",
                        "session.created",
                        "session.updated"
                    ]:
                        await websocket.send_json(event)
                    else:
                        # Log unhandled events
                        print(f"   ⚠️ Unhandled event type: {event_type}")
                        
            except Exception as e:
                print(f"Error in send_to_client: {e}")
        
        # Run both tasks concurrently
        try:
            await asyncio.gather(
                receive_from_client(),
                send_to_client(),
                return_exceptions=True
            )
        except Exception as e:
            print(f"❌ Error in concurrent tasks: {e}")
        
    except WebSocketDisconnect:
        print(f"WebSocket disconnected: {session_id}")
    except Exception as e:
        print(f"Error in realtime endpoint: {e}")
        await websocket.send_json({
            "type": "error",
            "error": str(e)
        })
    finally:
        await realtime_service.close_session(session_id)
        print(f"✅ Realtime session ended: {session_id}")

@router.get("/realtime/status")
async def realtime_status():
    """Get Realtime API status"""
    return {
        "available": bool(settings.OPENAI_API_KEY and settings.OPENAI_API_KEY != "your_openai_api_key_here"),
        "model": settings.OPENAI_REALTIME_MODEL,
        "active_sessions": len(realtime_service.active_sessions),
        "sessions": list(realtime_service.active_sessions.keys())
    }
