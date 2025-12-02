import { Component, OnInit, OnDestroy, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';

interface VoiceResponse {
  transcribed_text: string;
  ai_response: string;
  audio_data?: string;
  audio_format?: string;
  detected_language: string;
  emotion: {
    emotion: string;
    confidence: number;
  };
}

@Component({
  selector: 'app-simple-voice-chat',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="simple-voice-chat">
      <div class="voice-header">
        <h3>🎤 Voice Assistant</h3>
        <div class="status" [ngClass]="currentStatus">
          <span class="status-dot"></span>
          {{ statusText }}
        </div>
        <button class="new-chat-btn" (click)="startNewVoiceChat()" title="Start New Voice Chat">
          🔄 New Chat
        </button>
      </div>

      <div class="voice-controls">
        <button 
          class="voice-btn"
          [ngClass]="{ 'recording': isRecording, 'processing': isProcessing }"
          [disabled]="isProcessing"
          (click)="toggleRecording()">
          
          <div class="btn-content">
            <span class="icon">{{ getButtonIcon() }}</span>
            <span class="text">{{ getButtonText() }}</span>
          </div>
        </button>
      </div>

      <!-- Show transcription while processing -->
      <div class="transcription-preview" *ngIf="currentTranscription">
        <div class="transcription-label">🎤 You said:</div>
        <div class="transcription-text">{{ currentTranscription }}</div>
      </div>

      <div class="conversation" *ngIf="messages.length > 0">
        <div class="message" 
             *ngFor="let msg of messages" 
             [ngClass]="msg.type">
          
          <div class="message-content">
            <div class="text">
              {{ msg.text }}
              <span class="streaming-cursor" *ngIf="msg.isStreaming">▊</span>
            </div>
            <div class="meta" *ngIf="msg.emotion">
              <span class="emotion">{{ msg.emotion }}</span>
              <span class="language">{{ msg.language }}</span>
            </div>
          </div>
          
          <button 
            *ngIf="msg.audioData && msg.type === 'bot'" 
            class="play-btn"
            (click)="playAudio(msg.audioData)">
            🔊
          </button>
        </div>
      </div>

      <div class="error-message" *ngIf="errorMessage">
        ❌ {{ errorMessage }}
      </div>
    </div>
  `,
  styles: [`
    .simple-voice-chat {
      max-width: 600px;
      margin: 0 auto;
      padding: 20px;
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    }

    .voice-header {
      text-align: center;
      margin-bottom: 30px;
    }

    .voice-header h3 {
      margin: 0 0 10px 0;
      color: #333;
    }

    .new-chat-btn {
      margin-top: 10px;
      padding: 8px 16px;
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      color: white;
      border: none;
      border-radius: 20px;
      cursor: pointer;
      font-size: 14px;
      font-weight: 500;
      transition: all 0.3s ease;
    }

    .new-chat-btn:hover {
      transform: scale(1.05);
      box-shadow: 0 4px 15px rgba(102, 126, 234, 0.4);
    }

    .status {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      font-size: 14px;
      color: #666;
    }

    .status-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #ccc;
    }

    .status.ready .status-dot { background: #4CAF50; }
    .status.recording .status-dot { background: #f44336; animation: pulse 1s infinite; }
    .status.processing .status-dot { background: #ff9800; animation: pulse 1s infinite; }
    .status.error .status-dot { background: #f44336; }

    @keyframes pulse {
      0%, 100% { opacity: 1; }
      50% { opacity: 0.5; }
    }

    .voice-controls {
      text-align: center;
      margin-bottom: 20px;
    }

    .transcription-preview {
      background: linear-gradient(135deg, #667eea25 0%, #764ba225 100%);
      border: 3px solid #667eea;
      border-radius: 16px;
      padding: 20px;
      margin: 0 20px 20px 20px;
      text-align: center;
      animation: fadeInBounce 0.5s ease;
      box-shadow: 0 4px 15px rgba(102, 126, 234, 0.3);
    }

    .transcription-label {
      font-size: 14px;
      color: #667eea;
      font-weight: 700;
      margin-bottom: 10px;
      text-transform: uppercase;
      letter-spacing: 1px;
    }

    .transcription-text {
      font-size: 18px;
      color: #2c3e50;
      font-weight: 600;
      line-height: 1.5;
      padding: 10px;
      background: white;
      border-radius: 8px;
    }

    @keyframes fadeInBounce {
      0% { 
        opacity: 0; 
        transform: translateY(-20px) scale(0.9); 
      }
      60% { 
        opacity: 1; 
        transform: translateY(5px) scale(1.02); 
      }
      100% { 
        opacity: 1; 
        transform: translateY(0) scale(1); 
      }
    }

    .voice-btn {
      width: 120px;
      height: 120px;
      border-radius: 50%;
      border: none;
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      color: white;
      cursor: pointer;
      transition: all 0.3s ease;
      box-shadow: 0 4px 15px rgba(0,0,0,0.2);
    }

    .voice-btn:hover:not(:disabled) {
      transform: scale(1.05);
      box-shadow: 0 6px 20px rgba(0,0,0,0.3);
    }

    .voice-btn.recording {
      background: linear-gradient(135deg, #ff6b6b 0%, #ee5a24 100%);
      animation: recordPulse 1.5s infinite;
    }

    .voice-btn.processing {
      background: linear-gradient(135deg, #feca57 0%, #ff9ff3 100%);
      animation: processPulse 2s infinite;
    }

    .voice-btn:disabled {
      opacity: 0.7;
      cursor: not-allowed;
    }

    @keyframes recordPulse {
      0%, 100% { transform: scale(1); }
      50% { transform: scale(1.1); }
    }

    @keyframes processPulse {
      0%, 100% { opacity: 1; }
      50% { opacity: 0.7; }
    }

    .btn-content {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 8px;
    }

    .icon {
      font-size: 32px;
    }

    .text {
      font-size: 12px;
      font-weight: 500;
    }

    .conversation {
      max-height: 400px;
      overflow-y: auto;
      border: 1px solid #e0e0e0;
      border-radius: 12px;
      padding: 20px;
      background: #fafafa;
    }

    .message {
      display: flex;
      margin-bottom: 15px;
      gap: 10px;
    }

    .message.user {
      justify-content: flex-end;
    }

    .message.user .message-content {
      background: #667eea;
      color: white;
      border-radius: 18px 18px 4px 18px;
    }

    .message.bot .message-content {
      background: white;
      color: #333;
      border-radius: 18px 18px 18px 4px;
      border: 1px solid #e0e0e0;
    }

    .message-content {
      max-width: 70%;
      padding: 12px 16px;
    }

    .message-content .text {
      margin-bottom: 5px;
      line-height: 1.4;
      word-wrap: break-word;
    }

    .streaming-cursor {
      display: inline-block;
      animation: blink 1s infinite;
      color: #667eea;
      font-weight: bold;
      margin-left: 2px;
    }

    @keyframes blink {
      0%, 49% { opacity: 1; }
      50%, 100% { opacity: 0; }
    }

    .meta {
      font-size: 11px;
      opacity: 0.7;
      display: flex;
      gap: 10px;
    }

    .play-btn {
      background: none;
      border: none;
      font-size: 20px;
      cursor: pointer;
      padding: 5px;
      border-radius: 50%;
      width: 35px;
      height: 35px;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .play-btn:hover {
      background: #f0f0f0;
    }

    .error-message {
      background: #ffebee;
      color: #c62828;
      padding: 12px;
      border-radius: 8px;
      margin-top: 15px;
      text-align: center;
    }
  `]
})
export class SimpleVoiceChatComponent implements OnInit, OnDestroy {
  private mediaRecorder: MediaRecorder | null = null;
  private audioChunks: Blob[] = [];
  
  isRecording = false;
  isProcessing = false;
  currentStatus = 'ready';
  statusText = 'Ready to record';
  errorMessage = '';
  currentTranscription = '';
  
  messages: Array<{
    type: 'user' | 'bot';
    text: string;
    audioData?: string;
    emotion?: string;
    language?: string;
    isStreaming?: boolean;
  }> = [];

  private readonly API_BASE_URL = 'http://localhost:8000';
  private conversationId: string = '';

  constructor(
    private http: HttpClient,
    private cdr: ChangeDetectorRef
  ) {}

  ngOnInit() {
    this.checkMicrophonePermission();
    // Generate conversation ID that matches text chat format
    this.conversationId = `web_user_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    console.log('Voice conversation ID:', this.conversationId);
  }

  ngOnDestroy() {
    if (this.mediaRecorder && this.mediaRecorder.state !== 'inactive') {
      this.mediaRecorder.stop();
    }
  }

  async checkMicrophonePermission() {
    try {
      await navigator.mediaDevices.getUserMedia({ audio: true });
      this.updateStatus('ready', 'Ready to record');
    } catch (error) {
      this.updateStatus('error', 'Microphone access denied');
      this.errorMessage = 'Please allow microphone access to use voice features';
    }
  }

  async toggleRecording() {
    if (this.isRecording) {
      this.stopRecording();
    } else {
      await this.startRecording();
    }
  }

  async startRecording() {
    try {
      this.errorMessage = '';
      const stream = await navigator.mediaDevices.getUserMedia({ 
        audio: {
          sampleRate: 16000,
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true
        }
      });

      this.audioChunks = [];
      this.mediaRecorder = new MediaRecorder(stream, {
        mimeType: 'audio/webm;codecs=opus'
      });

      this.mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          this.audioChunks.push(event.data);
        }
      };

      this.mediaRecorder.onstop = () => {
        stream.getTracks().forEach(track => track.stop());
        this.processAudio();
      };

      this.mediaRecorder.start();
      this.isRecording = true;
      this.updateStatus('recording', 'Recording... Click to stop');

    } catch (error) {
      console.error('Error starting recording:', error);
      this.updateStatus('error', 'Failed to start recording');
      this.errorMessage = 'Could not access microphone. Please check permissions.';
    }
  }

  stopRecording() {
    if (this.mediaRecorder && this.mediaRecorder.state !== 'inactive') {
      this.mediaRecorder.stop();
      this.isRecording = false;
      this.updateStatus('processing', 'Processing...');
    }
  }

  async processAudio() {
    try {
      this.isProcessing = true;
      
      const audioBlob = new Blob(this.audioChunks, { type: 'audio/webm' });
      
      if (audioBlob.size < 1000) {
        throw new Error('Audio too short or empty');
      }

      const formData = new FormData();
      formData.append('audio_file', audioBlob, 'recording.webm');
      formData.append('action', 'voice_chat');
      formData.append('language', 'en');
      formData.append('user_id', 'web_user');
      formData.append('conversation_id', this.conversationId);

      console.log('Sending audio for streaming processing...', audioBlob.size, 'bytes');

      // Use streaming endpoint for real-time text
      await this.processStreamingVoice(formData);

      // Streaming is now handled in processStreamingVoice method

    } catch (error: any) {
      console.error('Error processing audio:', error);
      this.updateStatus('error', 'Processing failed');
      
      if (error.status === 400) {
        this.errorMessage = 'Audio processing failed. Please try speaking longer and clearer.';
      } else if (error.status === 0) {
        this.errorMessage = 'Cannot connect to server. Please check if the backend is running.';
      } else {
        this.errorMessage = `Error: ${error.error?.detail || error.message || 'Unknown error'}`;
      }
    } finally {
      this.isProcessing = false;
    }
  }

  playAudio(audioData: string) {
    try {
      const audio = new Audio(`data:audio/mpeg;base64,${audioData}`);
      audio.play().catch(error => {
        console.error('Error playing audio:', error);
        // Fallback to browser TTS if audio playback fails
        const lastMessage = this.messages[this.messages.length - 1];
        if (lastMessage && lastMessage.type === 'bot') {
          this.speakText(lastMessage.text);
        }
      });
    } catch (error) {
      console.error('Error creating audio:', error);
    }
  }

  async processStreamingVoice(formData: FormData) {
    try {
      console.log('🚀 Starting streaming request...');
      
      const response = await fetch(`${this.API_BASE_URL}/api/voice/process/stream`, {
        method: 'POST',
        body: formData
      });

      console.log('📡 Response received:', response.status, response.statusText);

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }

      if (!response.body) {
        throw new Error('No response body');
      }
      
      console.log('✅ Starting to read stream...');

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      
      let userMessage: any = null;
      let botMessage: any = null;
      let fullResponse = '';
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        
        if (done) {
          console.log('✅ Stream ended');
          break;
        }

        // Decode the chunk
        buffer += decoder.decode(value, { stream: true });
        
        // Process complete lines
        const lines = buffer.split('\n');
        buffer = lines.pop() || ''; // Keep incomplete line in buffer

        for (const line of lines) {
          if (line.trim().startsWith('data: ')) {
            try {
              const jsonStr = line.trim().slice(6);
              if (!jsonStr) continue;
              
              const data = JSON.parse(jsonStr);
              console.log('📦 Received:', data.type, data);

              if (data.type === 'transcription') {
                // Show transcription in preview area immediately
                this.currentTranscription = data.text;
                console.log('📝 Transcription:', data.text);
                console.log('📝 currentTranscription set to:', this.currentTranscription);
                
                // Force Angular change detection
                this.cdr.detectChanges();
                
                // Add user message to conversation
                userMessage = {
                  type: 'user',
                  text: data.text,
                  emotion: 'neutral',
                  language: data.language
                };
                this.messages = [...this.messages, userMessage];
                this.cdr.detectChanges();
                
                // Keep transcription visible longer (2 seconds)
                await new Promise(resolve => setTimeout(resolve, 2000));
              }
              else if (data.type === 'response_chunk') {
                // Add or update bot message with streaming text
                if (!botMessage) {
                  botMessage = {
                    type: 'bot',
                    text: '',
                    emotion: 'neutral',
                    language: 'en',
                    isStreaming: true
                  };
                  this.messages = [...this.messages, botMessage];
                  console.log('🤖 Starting bot response stream...');
                }
                
                // Append chunk to bot message
                botMessage.text += data.text;
                fullResponse += data.text;
                
                // Force Angular change detection by creating new array
                this.messages = [...this.messages];
                this.cdr.detectChanges();
                
                console.log('💬 Chunk added:', data.text, '| Total length:', botMessage.text.length);
                
                // Small delay for visual effect (adjust for speed)
                await new Promise(resolve => setTimeout(resolve, 20));
              }
              else if (data.type === 'complete') {
                console.log('✅ Streaming complete. Full response:', fullResponse.length, 'chars');
                
                if (botMessage) {
                  botMessage.isStreaming = false;
                  this.messages = [...this.messages];
                  this.cdr.detectChanges();
                }
                
                // Start speaking the complete response
                console.log('🔊 Starting speech for complete response...');
                setTimeout(() => {
                  this.speakText(fullResponse);
                }, 500);
                
                // Clear transcription preview after speech starts
                setTimeout(() => {
                  this.currentTranscription = '';
                  this.cdr.detectChanges();
                  console.log('📝 Transcription cleared');
                }, 3000);
                
                this.updateStatus('ready', 'Ready to record');
              }
              else if (data.type === 'error') {
                console.error('❌ Stream error:', data.message);
                this.errorMessage = data.message;
                this.updateStatus('error', 'Error occurred');
              }
            } catch (parseError) {
              console.error('❌ JSON parse error:', parseError, 'Line:', line);
            }
          }
        }
      }

    } catch (error: any) {
      console.error('❌ Streaming error:', error);
      console.log('🔄 Falling back to non-streaming endpoint...');
      
      // Fallback to non-streaming endpoint
      try {
        const response = await this.http.post<any>(
          `${this.API_BASE_URL}/api/voice/process`,
          formData
        ).toPromise();

        if (response) {
          console.log('✅ Fallback response received:', response);
          
          // Show transcription
          this.currentTranscription = response.transcribed_text;
          
          // Add user message
          this.messages.push({
            type: 'user',
            text: response.transcribed_text,
            emotion: response.emotion?.emotion || 'neutral',
            language: response.detected_language
          });

          // Add bot response
          this.messages.push({
            type: 'bot',
            text: response.ai_response,
            audioData: response.audio_data,
            emotion: response.emotion?.emotion || 'neutral',
            language: response.detected_language
          });

          this.messages = [...this.messages];
          
          // Clear transcription
          setTimeout(() => {
            this.currentTranscription = '';
          }, 1000);

          // Speak response
          if (response.audio_data) {
            setTimeout(() => this.playAudio(response.audio_data), 500);
          } else {
            setTimeout(() => this.speakText(response.ai_response), 500);
          }

          this.updateStatus('ready', 'Ready to record');
        }
      } catch (fallbackError: any) {
        console.error('❌ Fallback also failed:', fallbackError);
        this.errorMessage = `Both streaming and fallback failed: ${error.message}`;
        this.updateStatus('error', 'Processing failed');
      }
    } finally {
      this.isProcessing = false;
      this.currentTranscription = '';
    }
  }

  speakText(text: string) {
    try {
      if ('speechSynthesis' in window) {
        // Cancel any ongoing speech
        window.speechSynthesis.cancel();
        
        console.log('🔊 Preparing to speak:', text.substring(0, 50) + '...');
        
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.rate = 0.9;
        utterance.pitch = 1;
        utterance.volume = 1;
        utterance.lang = 'en-US';
        
        utterance.onstart = () => {
          console.log('🔊 Browser TTS started speaking');
        };
        
        utterance.onend = () => {
          console.log('✅ Browser TTS completed');
        };
        
        utterance.onerror = (error) => {
          console.error('❌ Browser TTS error:', error);
        };
        
        window.speechSynthesis.speak(utterance);
        console.log('🔊 Browser TTS queued');
      } else {
        console.warn('⚠️ Browser TTS not supported');
      }
    } catch (error) {
      console.error('❌ Error in browser TTS:', error);
    }
  }

  private updateStatus(status: string, text: string) {
    this.currentStatus = status;
    this.statusText = text;
  }

  getButtonIcon(): string {
    if (this.isProcessing) return '⏳';
    if (this.isRecording) return '⏹️';
    return '🎤';
  }

  getButtonText(): string {
    if (this.isProcessing) return 'Processing...';
    if (this.isRecording) return 'Stop';
    return 'Record';
  }

  startNewVoiceChat() {
    // Clear current messages
    this.messages = [];
    
    // Generate new conversation ID
    this.conversationId = `web_user_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    
    // Clear any errors
    this.errorMessage = '';
    this.currentTranscription = '';
    
    console.log('Started new voice chat with ID:', this.conversationId);
    
    // Update status
    this.updateStatus('ready', 'Ready to record - New conversation started');
    
    // Reset status after 2 seconds
    setTimeout(() => {
      this.updateStatus('ready', 'Ready to record');
    }, 2000);
  }
}
