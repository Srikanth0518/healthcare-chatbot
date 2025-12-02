import { Component, OnInit, OnDestroy, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';

interface Message {
  role: 'user' | 'assistant';
  text: string;
  stream?: boolean;
}

@Component({
  selector: 'app-voice-mode-realtime',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './voice-mode-realtime.component.html',
  styleUrls: ['./voice-mode-realtime.component.css']
})
export class VoiceModeRealtimeComponent implements OnInit, OnDestroy {
  private readonly API_BASE_URL = 'http://localhost:8000';
  private readonly WS_BASE_URL = 'ws://localhost:8000';

  // State variables
  conversationActive = false;
  isProcessing = false;
  currentLanguage = 'en';
  conversationHistory: Message[] = [];

  // WebSocket for Realtime API
  private realtimeWs: WebSocket | null = null;
  private sessionId: string = '';

  // Audio variables
  private mediaRecorder: MediaRecorder | null = null;
  private audioChunks: Blob[] = [];
  private mediaStream: MediaStream | null = null;
  private audioContext: AudioContext | null = null;
  private audioQueue: AudioBuffer[] = [];
  private isPlayingAudio = false;
  private audioWorkletNode: ScriptProcessorNode | null = null;
  private lastAudioTime = 0;
  private silenceTimer: any = null;

  // UI state
  statusText = 'Tap to start ultra-fast conversation';
  statusClass = '';
  waveformActive = false;
  showEmptyState = true;

  constructor(private cdr: ChangeDetectorRef) { }

  ngOnInit() {
    console.log('🚀 GPT-4o Realtime Voice Mode initialized');
  }

  ngOnDestroy() {
    this.stopConversation();
  }

  // Language toggle
  setLanguage(lang: string) {
    this.currentLanguage = lang;
  }

  // Main toggle function
  async toggleConversation() {
    if (this.conversationActive) {
      this.stopConversation();
    } else {
      await this.startConversation();
    }
  }

  // Start Realtime conversation
  async startConversation() {
    try {
      // Get microphone access
      this.mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
          sampleRate: 24000
        }
      });

      // Initialize audio context at 24kHz (required by Realtime API)
      this.audioContext = new (window.AudioContext || (window as any).webkitAudioContext)({
        sampleRate: 24000
      });

      console.log('🎵 Audio context created at', this.audioContext.sampleRate, 'Hz');

      // Create WebSocket connection to Realtime API
      this.sessionId = `session_${Date.now()}`;
      const wsUrl = `${this.WS_BASE_URL}/api/voice/realtime/${this.sessionId}`;

      console.log('🔌 Connecting to Realtime API:', wsUrl);
      this.realtimeWs = new WebSocket(wsUrl);

      this.realtimeWs.onopen = () => {
        console.log('✅ Connected to GPT-4o Realtime API');
        this.conversationActive = true;
        this.statusText = 'Connected - Speak now!';
        this.statusClass = 'listening';
        this.waveformActive = true;
        this.showEmptyState = false;

        // Start recording
        this.startRecording();
      };

      this.realtimeWs.onmessage = (event) => {
        this.handleRealtimeEvent(JSON.parse(event.data));
      };

      this.realtimeWs.onerror = (error) => {
        console.error('❌ WebSocket error:', error);
        this.showError('Connection error. Please try again.');
        this.stopConversation();
      };

      this.realtimeWs.onclose = () => {
        console.log('🔌 WebSocket closed');
        if (this.conversationActive) {
          this.stopConversation();
        }
      };

    } catch (error) {
      console.error('Microphone error:', error);
      this.showError('Could not access microphone. Please check permissions.');
    }
  }

  // Start recording audio using AudioWorklet for direct PCM16 capture
  startRecording() {
    if (!this.mediaStream || !this.audioContext) return;

    try {
      // Create audio source from microphone
      const source = this.audioContext.createMediaStreamSource(this.mediaStream);

      // Create script processor for raw audio data (4096 buffer size)
      this.audioWorkletNode = this.audioContext.createScriptProcessor(4096, 1, 1);

      this.audioWorkletNode.onaudioprocess = (event) => {
        if (this.realtimeWs?.readyState === WebSocket.OPEN) {
          const inputData = event.inputBuffer.getChannelData(0);

          // Convert float32 to PCM16
          const pcm16 = new Int16Array(inputData.length);
          for (let i = 0; i < inputData.length; i++) {
            const s = Math.max(-1, Math.min(1, inputData[i]));
            pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7FFF;
          }

          // Convert to base64 using chunked approach for large arrays
          const uint8Array = new Uint8Array(pcm16.buffer);
          const base64 = this.arrayBufferToBase64(uint8Array);

          // Send to Realtime API immediately (server VAD handles turn detection)
          this.sendAudioChunk(base64);
        }
      };

      // Connect: microphone -> processor -> destination
      source.connect(this.audioWorkletNode);
      this.audioWorkletNode.connect(this.audioContext.destination);

      console.log('🎤 Recording started with direct PCM16 capture at 24kHz');

    } catch (error) {
      console.error('Recording error:', error);
      this.showError('Recording failed. Please try again.');
    }
  }



  // Send audio chunk to Realtime API
  sendAudioChunk(audioBase64: string) {
    if (this.realtimeWs?.readyState === WebSocket.OPEN && audioBase64) {
      this.realtimeWs.send(JSON.stringify({
        type: 'audio',
        audio: audioBase64
      }));

      // Server VAD handles turn detection automatically - no manual commits needed
    }
  }

  // Handle events from Realtime API
  handleRealtimeEvent(event: any) {
    const eventType = event.type;

    console.log('📨 Realtime event:', eventType);

    switch (eventType) {
      case 'input_audio_buffer.speech_started':
        console.log('🗣️ User started speaking');
        this.statusText = 'Listening...';
        this.statusClass = 'listening';
        break;

      case 'input_audio_buffer.speech_stopped':
        console.log('🤐 User stopped speaking');
        this.statusText = 'Processing...';
        this.statusClass = 'processing';
        break;

      case 'conversation.item.created':
        if (event.item?.role === 'user') {
          const transcript = event.item.content?.[0]?.transcript || '';
          if (transcript) {
            console.log('📝 User transcript:', transcript);
            this.addMessage('user', transcript, false);
          }
        }
        break;

      case 'conversation.item.input_audio_transcription.completed':
        const transcript = event.transcript;
        if (transcript) {
          console.log('✅ Transcription completed:', transcript);
          this.addMessage('user', transcript, false);
        }
        break;

      case 'response.text.delta':
      case 'response.audio_transcript.delta':
        // Stream AI response text (from text or audio transcript)
        const textDelta = event.delta;
        if (textDelta) {
          this.appendToLastMessage(textDelta);
        }
        break;

      case 'response.audio.delta':
        // Receive audio chunk from AI
        const audioDelta = event.delta;
        if (audioDelta) {
          this.playAudioDelta(audioDelta);
        }
        break;

      case 'response.audio.done':
        console.log('✅ AI audio complete');
        this.statusText = 'Listening... Your turn';
        this.statusClass = 'listening';
        break;

      case 'response.done':
        console.log('✅ Response complete');
        this.isProcessing = false;
        break;

      case 'error':
        console.error('❌ Realtime API error:', event.error);
        this.showError(event.error?.message || 'An error occurred');
        break;
    }

    this.cdr.detectChanges();
  }

  // Commit audio buffer (trigger AI response)
  commitAudio() {
    if (this.realtimeWs?.readyState === WebSocket.OPEN) {
      this.realtimeWs.send(JSON.stringify({
        type: 'commit'
      }));
      this.isProcessing = true;
      this.statusText = 'AI thinking...';
      this.statusClass = 'processing';
    }
  }

  // Play audio delta from AI
  async playAudioDelta(audioBase64: string) {
    try {
      // Decode base64 to PCM16
      const binaryString = atob(audioBase64);
      const bytes = new Uint8Array(binaryString.length);
      for (let i = 0; i < binaryString.length; i++) {
        bytes[i] = binaryString.charCodeAt(i);
      }

      // Convert PCM16 to AudioBuffer
      const int16Array = new Int16Array(bytes.buffer);
      const float32Array = new Float32Array(int16Array.length);
      for (let i = 0; i < int16Array.length; i++) {
        float32Array[i] = int16Array[i] / (int16Array[i] < 0 ? 0x8000 : 0x7FFF);
      }

      const audioBuffer = this.audioContext!.createBuffer(1, float32Array.length, 24000);
      audioBuffer.getChannelData(0).set(float32Array);

      // Play audio immediately
      const source = this.audioContext!.createBufferSource();
      source.buffer = audioBuffer;
      source.connect(this.audioContext!.destination);
      source.start();

    } catch (error) {
      console.error('Audio playback error:', error);
    }
  }

  // Add message to conversation
  addMessage(role: 'user' | 'assistant', text: string, stream = false) {
    const message: Message = { role, text, stream };
    this.conversationHistory.push(message);
    this.cdr.detectChanges();
    this.scrollToBottom();
  }

  // Append to last message (for streaming)
  appendToLastMessage(text: string) {
    if (this.conversationHistory.length > 0) {
      const lastMessage = this.conversationHistory[this.conversationHistory.length - 1];
      if (lastMessage.role === 'assistant') {
        lastMessage.text += text;
      } else {
        this.addMessage('assistant', text, true);
      }
    } else {
      this.addMessage('assistant', text, true);
    }
    this.cdr.detectChanges();
    this.scrollToBottom();
  }

  // Stop conversation
  stopConversation() {
    this.conversationActive = false;

    // Disconnect audio worklet
    if (this.audioWorkletNode) {
      this.audioWorkletNode.disconnect();
      this.audioWorkletNode = null;
    }

    // Stop recording
    if (this.mediaRecorder && this.mediaRecorder.state !== 'inactive') {
      this.mediaRecorder.stop();
    }

    // Close media stream
    if (this.mediaStream) {
      this.mediaStream.getTracks().forEach(track => track.stop());
      this.mediaStream = null;
    }

    // Close WebSocket
    if (this.realtimeWs) {
      this.realtimeWs.send(JSON.stringify({ type: 'close' }));
      this.realtimeWs.close();
      this.realtimeWs = null;
    }

    // Clear silence timer
    if (this.silenceTimer) {
      clearTimeout(this.silenceTimer);
      this.silenceTimer = null;
    }

    // Close audio context
    if (this.audioContext && this.audioContext.state !== 'closed') {
      this.audioContext.close();
      this.audioContext = null;
    }

    this.statusText = 'Tap to start ultra-fast conversation';
    this.statusClass = '';
    this.waveformActive = false;
  }

  // Utility functions
  private arrayBufferToBase64(buffer: Uint8Array): string {
    // Convert Uint8Array to base64 using chunked approach to avoid stack overflow
    let binary = '';
    const chunkSize = 8192;
    for (let i = 0; i < buffer.length; i += chunkSize) {
      const chunk = buffer.subarray(i, Math.min(i + chunkSize, buffer.length));
      binary += String.fromCharCode.apply(null, Array.from(chunk));
    }
    return btoa(binary);
  }

  private scrollToBottom() {
    setTimeout(() => {
      const conversationArea = document.querySelector('.conversation-area');
      if (conversationArea) {
        conversationArea.scrollTo({
          top: conversationArea.scrollHeight,
          behavior: 'smooth'
        });
      }
    }, 0);
  }

  private showError(message: string) {
    this.conversationHistory.push({
      role: 'assistant',
      text: `❌ ${message}`
    });
    this.cdr.detectChanges();

    setTimeout(() => {
      const index = this.conversationHistory.findIndex(m => m.text === `❌ ${message}`);
      if (index !== -1) {
        this.conversationHistory.splice(index, 1);
        this.cdr.detectChanges();
      }
    }, 5000);
  }
}
