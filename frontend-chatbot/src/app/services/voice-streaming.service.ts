import { Injectable } from '@angular/core';
import { BehaviorSubject, Observable, Subject } from 'rxjs';

export interface TranscriptionResult {
  text: string;
  language: string;
  audio_features?: any;
}

export interface EmotionData {
  primary_emotion: string;
  confidence: number;
  emotions: { [key: string]: number };
  sentiment: { label: string; score: number };
  tone: string;
  intensity: string;
  audio_features?: any;
}

export interface VoiceMessage {
  type: 'user' | 'bot';
  text: string;
  emotion?: EmotionData;
  timestamp: Date;
  language?: string;
  audioUrl?: string;
}

export interface StreamingStatus {
  connected: boolean;
  processing: boolean;
  currentStatus: string;
  language: string;
  hasAudioSupport: boolean;
}

@Injectable({
  providedIn: 'root'
})
export class VoiceStreamingService {
  private websocket: WebSocket | null = null;
  private mediaRecorder: MediaRecorder | null = null;
  private audioStream: MediaStream | null = null;
  private isRecording = false;
  private audioChunks: Blob[] = [];
  
  // Observables
  private statusSubject = new BehaviorSubject<StreamingStatus>({
    connected: false,
    processing: false,
    currentStatus: 'Disconnected',
    language: 'en',
    hasAudioSupport: false
  });
  
  private messagesSubject = new Subject<VoiceMessage>();
  private transcriptionSubject = new Subject<TranscriptionResult>();
  private emotionSubject = new Subject<EmotionData>();
  private errorSubject = new Subject<string>();
  
  public status$ = this.statusSubject.asObservable();
  public messages$ = this.messagesSubject.asObservable();
  public transcription$ = this.transcriptionSubject.asObservable();
  public emotion$ = this.emotionSubject.asObservable();
  public error$ = this.errorSubject.asObservable();
  
  private supportedLanguages: { [key: string]: any } = {};
  private currentLanguage = 'en';
  private connectionId: string = '';
  
  constructor() {
    this.checkAudioSupport();
  }
  
  private checkAudioSupport(): void {
    const hasAudioSupport = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
    this.updateStatus({ hasAudioSupport });
  }
  
  private updateStatus(updates: Partial<StreamingStatus>): void {
    const currentStatus = this.statusSubject.value;
    this.statusSubject.next({ ...currentStatus, ...updates });
  }
  
  async connect(): Promise<boolean> {
    try {
      if (this.websocket?.readyState === WebSocket.OPEN) {
        return true;
      }
      
      this.updateStatus({ currentStatus: 'Connecting...' });
      
      const wsUrl = 'ws://localhost:8000/api/voice/stream';
      this.websocket = new WebSocket(wsUrl);
      
      return new Promise((resolve, reject) => {
        if (!this.websocket) {
          reject(new Error('WebSocket not initialized'));
          return;
        }
        
        this.websocket.onopen = () => {
          console.log('✅ Voice streaming WebSocket connected');
          this.updateStatus({ 
            connected: true, 
            currentStatus: 'Connected - Ready for voice input' 
          });
          resolve(true);
        };
        
        this.websocket.onmessage = (event) => {
          this.handleWebSocketMessage(event);
        };
        
        this.websocket.onclose = () => {
          console.log('🔌 Voice streaming WebSocket disconnected');
          this.updateStatus({ 
            connected: false, 
            currentStatus: 'Disconnected',
            processing: false
          });
        };
        
        this.websocket.onerror = (error) => {
          console.error('❌ WebSocket error:', error);
          this.errorSubject.next('Connection error. Please check if the backend is running.');
          this.updateStatus({ 
            connected: false, 
            currentStatus: 'Connection failed' 
          });
          reject(error);
        };
        
        // Timeout after 5 seconds
        setTimeout(() => {
          if (this.websocket?.readyState !== WebSocket.OPEN) {
            reject(new Error('Connection timeout'));
          }
        }, 5000);
      });
      
    } catch (error) {
      console.error('Connection error:', error);
      this.errorSubject.next(`Connection failed: ${error}`);
      return false;
    }
  }
  
  private handleWebSocketMessage(event: MessageEvent): void {
    try {
      const data = JSON.parse(event.data);
      
      switch (data.type) {
        case 'connection_established':
          this.connectionId = data.connection_id;
          this.supportedLanguages = data.supported_languages || {};
          console.log('🎯 Connection established:', data);
          break;
          
        case 'processing':
          this.updateStatus({ 
            processing: true, 
            currentStatus: this.getStatusMessage(data.status) 
          });
          break;
          
        case 'transcription':
          const transcription: TranscriptionResult = {
            text: data.text,
            language: data.language,
            audio_features: data.audio_features
          };
          this.transcriptionSubject.next(transcription);
          
          // Add user message
          this.messagesSubject.next({
            type: 'user',
            text: data.text,
            timestamp: new Date(),
            language: data.language
          });
          break;
          
        case 'emotion_analysis':
          this.emotionSubject.next(data.emotion_data);
          break;
          
        case 'response':
          // Add bot message
          this.messagesSubject.next({
            type: 'bot',
            text: data.text,
            emotion: data.emotion_context,
            timestamp: new Date()
          });
          break;
          
        case 'audio_response':
          this.playAudioResponse(data.audio_data);
          break;
          
        case 'processing_complete':
          this.updateStatus({ 
            processing: false, 
            currentStatus: 'Ready for voice input' 
          });
          break;
          
        case 'no_speech_detected':
          this.updateStatus({ 
            processing: false, 
            currentStatus: 'No speech detected - try speaking louder' 
          });
          break;
          
        case 'error':
          this.errorSubject.next(data.message);
          this.updateStatus({ 
            processing: false, 
            currentStatus: 'Error occurred' 
          });
          break;
          
        case 'language_set':
          this.currentLanguage = data.language;
          this.updateStatus({ language: data.language });
          break;
          
        case 'supported_languages':
          this.supportedLanguages = data.languages;
          break;
      }
    } catch (error) {
      console.error('Error parsing WebSocket message:', error);
    }
  }
  
  private getStatusMessage(status: string): string {
    const statusMessages: { [key: string]: string } = {
      'transcribing': '🎤 Transcribing speech...',
      'analyzing_emotion': '😊 Analyzing emotion...',
      'generating_response': '🤖 Generating response...',
      'generating_speech': '🔊 Generating speech...'
    };
    return statusMessages[status] || status;
  }
  
  async startRecording(): Promise<boolean> {
    try {
      if (this.isRecording) {
        return false;
      }
      
      if (!this.websocket || this.websocket.readyState !== WebSocket.OPEN) {
        await this.connect();
      }
      
      // Request microphone access
      this.audioStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          sampleRate: 16000,
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      });
      
      // Create MediaRecorder
      this.mediaRecorder = new MediaRecorder(this.audioStream, {
        mimeType: 'audio/webm;codecs=opus'
      });
      
      this.audioChunks = [];
      
      this.mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          this.audioChunks.push(event.data);
        }
      };
      
      this.mediaRecorder.onstop = () => {
        this.processRecordedAudio();
      };
      
      // Start recording
      this.mediaRecorder.start(1000); // Collect data every second
      this.isRecording = true;
      
      this.updateStatus({ 
        currentStatus: '🎤 Recording - speak clearly...' 
      });
      
      return true;
      
    } catch (error) {
      console.error('Error starting recording:', error);
      this.errorSubject.next(`Recording failed: ${error}`);
      return false;
    }
  }
  
  stopRecording(): void {
    if (this.mediaRecorder && this.isRecording) {
      this.mediaRecorder.stop();
      this.isRecording = false;
      
      // Stop audio stream
      if (this.audioStream) {
        this.audioStream.getTracks().forEach(track => track.stop());
        this.audioStream = null;
      }
      
      this.updateStatus({ 
        currentStatus: '⏳ Processing audio...' 
      });
    }
  }
  
  private async processRecordedAudio(): Promise<void> {
    try {
      if (this.audioChunks.length === 0) {
        this.errorSubject.next('No audio data recorded');
        return;
      }
      
      // Create audio blob
      const audioBlob = new Blob(this.audioChunks, { type: 'audio/webm' });
      
      // Convert to ArrayBuffer and send via WebSocket
      const arrayBuffer = await audioBlob.arrayBuffer();
      
      if (this.websocket && this.websocket.readyState === WebSocket.OPEN) {
        this.websocket.send(arrayBuffer);
      } else {
        this.errorSubject.next('WebSocket not connected');
      }
      
    } catch (error) {
      console.error('Error processing audio:', error);
      this.errorSubject.next(`Audio processing failed: ${error}`);
    }
  }
  
  private async playAudioResponse(base64Audio: string): Promise<void> {
    try {
      // Convert base64 to blob
      const audioData = atob(base64Audio);
      const arrayBuffer = new ArrayBuffer(audioData.length);
      const uint8Array = new Uint8Array(arrayBuffer);
      
      for (let i = 0; i < audioData.length; i++) {
        uint8Array[i] = audioData.charCodeAt(i);
      }
      
      const audioBlob = new Blob([arrayBuffer], { type: 'audio/mp3' });
      const audioUrl = URL.createObjectURL(audioBlob);
      
      // Create and play audio
      const audio = new Audio(audioUrl);
      
      audio.onended = () => {
        URL.revokeObjectURL(audioUrl);
      };
      
      audio.onerror = (error) => {
        console.error('Audio playback error:', error);
        URL.revokeObjectURL(audioUrl);
      };
      
      await audio.play();
      
    } catch (error) {
      console.error('Error playing audio response:', error);
      this.errorSubject.next('Audio playback failed');
    }
  }
  
  setLanguage(language: string): void {
    if (this.websocket && this.websocket.readyState === WebSocket.OPEN) {
      this.websocket.send(JSON.stringify({
        type: 'set_language',
        language: language
      }));
    }
  }
  
  clearHistory(): void {
    if (this.websocket && this.websocket.readyState === WebSocket.OPEN) {
      this.websocket.send(JSON.stringify({
        type: 'clear_history'
      }));
    }
  }
  
  getSupportedLanguages(): { [key: string]: any } {
    return this.supportedLanguages;
  }
  
  getCurrentLanguage(): string {
    return this.currentLanguage;
  }
  
  isConnected(): boolean {
    return this.websocket?.readyState === WebSocket.OPEN || false;
  }
  
  isCurrentlyRecording(): boolean {
    return this.isRecording;
  }
  
  disconnect(): void {
    if (this.isRecording) {
      this.stopRecording();
    }
    
    if (this.websocket) {
      this.websocket.close();
      this.websocket = null;
    }
    
    this.updateStatus({ 
      connected: false, 
      currentStatus: 'Disconnected',
      processing: false
    });
  }
}
