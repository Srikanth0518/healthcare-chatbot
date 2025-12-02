import { Component, OnInit, OnDestroy, ViewChild, ElementRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Subscription } from 'rxjs';
import { VoiceStreamingService, VoiceMessage, EmotionData, StreamingStatus } from '../../services/voice-streaming.service';

@Component({
  selector: 'app-voice-chat',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="voice-chat-container">
      <!-- Header -->
      <div class="voice-header">
        <h3>🎤 Real-time Voice Assistant</h3>
        <div class="connection-status" [class.connected]="status.connected" [class.processing]="status.processing">
          <span class="status-indicator"></span>
          {{ status.currentStatus }}
        </div>
      </div>

      <!-- Language Selection -->
      <div class="language-selector" *ngIf="supportedLanguages && getLanguageKeys().length > 0">
        <label>Language:</label>
        <select [(ngModel)]="selectedLanguage" (change)="onLanguageChange()">
          <option *ngFor="let lang of getLanguageOptions()" [value]="lang.code">
            {{ lang.name }}
          </option>
        </select>
      </div>

      <!-- Voice Controls -->
      <div class="voice-controls">
        <button 
          class="record-btn" 
          [class.recording]="isRecording"
          [class.processing]="status.processing"
          [disabled]="!status.hasAudioSupport || status.processing"
          (click)="toggleRecording()">
          <span class="record-icon">
            {{ isRecording ? '⏹️' : '🎤' }}
          </span>
          <span class="record-text">
            {{ getRecordButtonText() }}
          </span>
        </button>

        <button 
          class="connect-btn"
          [class.connected]="status.connected"
          (click)="toggleConnection()">
          {{ status.connected ? '🔌 Disconnect' : '🔗 Connect' }}
        </button>

        <button 
          class="clear-btn"
          [disabled]="!status.connected"
          (click)="clearHistory()">
          🗑️ Clear
        </button>
      </div>

      <!-- Live Transcription -->
      <div class="live-transcription" *ngIf="currentTranscription">
        <div class="transcription-header">
          <span class="transcription-icon">📝</span>
          Live Transcription ({{ currentTranscription.language }})
        </div>
        <div class="transcription-text">
          {{ currentTranscription.text }}
        </div>
      </div>

      <!-- Emotion Analysis -->
      <div class="emotion-analysis" *ngIf="currentEmotion">
        <div class="emotion-header">
          <span class="emotion-icon">{{ getEmotionIcon(currentEmotion.primary_emotion) }}</span>
          Emotion Analysis
        </div>
        <div class="emotion-details">
          <div class="primary-emotion">
            <strong>{{ currentEmotion.primary_emotion }}</strong>
            <span class="confidence">({{ (currentEmotion.confidence * 100).toFixed(1) }}%)</span>
          </div>
          <div class="emotion-tone">
            Tone: <span class="tone-{{ currentEmotion.tone }}">{{ currentEmotion.tone }}</span>
            | Intensity: {{ currentEmotion.intensity }}
          </div>
          <div class="sentiment" *ngIf="currentEmotion.sentiment">
            Sentiment: {{ currentEmotion.sentiment.label }} 
            ({{ (currentEmotion.sentiment.score * 100).toFixed(1) }}%)
          </div>
        </div>
      </div>

      <!-- Messages -->
      <div class="messages-container" #messagesContainer>
        <div class="message" 
             *ngFor="let message of messages" 
             [class.user-message]="message.type === 'user'"
             [class.bot-message]="message.type === 'bot'">
          
          <div class="message-header">
            <span class="message-icon">
              {{ message.type === 'user' ? '👤' : '🤖' }}
            </span>
            <span class="message-time">
              {{ formatTime(message.timestamp) }}
            </span>
            <span class="message-language" *ngIf="message.language">
              {{ getLanguageName(message.language) }}
            </span>
            <span class="message-emotion" *ngIf="message.emotion">
              {{ getEmotionIcon(message.emotion.primary_emotion) }}
              {{ message.emotion.primary_emotion }}
            </span>
          </div>
          
          <div class="message-content" [innerHTML]="formatMessage(message.text)">
          </div>
          
          <div class="message-audio" *ngIf="message.audioUrl">
            <audio controls [src]="message.audioUrl"></audio>
          </div>
        </div>
      </div>

      <!-- Audio Features Visualization -->
      <div class="audio-features" *ngIf="showAudioFeatures && currentTranscription?.audio_features">
        <div class="features-header">🎵 Audio Analysis</div>
        <div class="features-grid">
          <div class="feature-item" *ngFor="let feature of getAudioFeatures()">
            <span class="feature-name">{{ feature.name }}</span>
            <div class="feature-bar">
              <div class="feature-value" [style.width.%]="feature.percentage"></div>
            </div>
            <span class="feature-number">{{ feature.value }}</span>
          </div>
        </div>
      </div>

      <!-- Error Messages -->
      <div class="error-message" *ngIf="errorMessage">
        ❌ {{ errorMessage }}
        <button class="close-error" (click)="clearError()">×</button>
      </div>

      <!-- Settings Panel -->
      <div class="settings-panel" [class.expanded]="showSettings">
        <button class="settings-toggle" (click)="toggleSettings()">
          ⚙️ Settings
        </button>
        
        <div class="settings-content" *ngIf="showSettings">
          <div class="setting-item">
            <label>
              <input type="checkbox" [(ngModel)]="showAudioFeatures">
              Show Audio Features
            </label>
          </div>
          
          <div class="setting-item">
            <label>
              <input type="checkbox" [(ngModel)]="autoScroll">
              Auto-scroll Messages
            </label>
          </div>
          
          <div class="setting-item">
            <label>
              <input type="checkbox" [(ngModel)]="showTimestamps">
              Show Timestamps
            </label>
          </div>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .voice-chat-container {
      max-width: 800px;
      margin: 0 auto;
      padding: 20px;
      font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    }

    .voice-header {
      text-align: center;
      margin-bottom: 20px;
      padding: 15px;
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      color: white;
      border-radius: 10px;
    }

    .connection-status {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      margin-top: 10px;
      font-size: 14px;
    }

    .status-indicator {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: #ff4444;
      animation: pulse 2s infinite;
    }

    .connection-status.connected .status-indicator {
      background: #44ff44;
    }

    .connection-status.processing .status-indicator {
      background: #ffaa44;
      animation: pulse 0.5s infinite;
    }

    @keyframes pulse {
      0% { opacity: 1; }
      50% { opacity: 0.5; }
      100% { opacity: 1; }
    }

    .language-selector {
      margin-bottom: 20px;
      text-align: center;
    }

    .language-selector select {
      padding: 8px 15px;
      border-radius: 5px;
      border: 1px solid #ddd;
      font-size: 14px;
    }

    .voice-controls {
      display: flex;
      justify-content: center;
      gap: 15px;
      margin-bottom: 20px;
    }

    .record-btn {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 8px;
      padding: 20px;
      border: none;
      border-radius: 50%;
      background: linear-gradient(135deg, #ff6b6b, #ee5a24);
      color: white;
      cursor: pointer;
      transition: all 0.3s ease;
      min-width: 100px;
      min-height: 100px;
    }

    .record-btn:hover:not(:disabled) {
      transform: scale(1.05);
      box-shadow: 0 5px 15px rgba(0,0,0,0.2);
    }

    .record-btn.recording {
      background: linear-gradient(135deg, #ff4757, #c44569);
      animation: recording-pulse 1s infinite;
    }

    .record-btn.processing {
      background: linear-gradient(135deg, #ffa726, #ff9800);
    }

    .record-btn:disabled {
      opacity: 0.6;
      cursor: not-allowed;
    }

    @keyframes recording-pulse {
      0% { box-shadow: 0 0 0 0 rgba(255, 75, 87, 0.7); }
      70% { box-shadow: 0 0 0 10px rgba(255, 75, 87, 0); }
      100% { box-shadow: 0 0 0 0 rgba(255, 75, 87, 0); }
    }

    .record-icon {
      font-size: 24px;
    }

    .record-text {
      font-size: 12px;
      font-weight: bold;
    }

    .connect-btn, .clear-btn {
      padding: 10px 20px;
      border: none;
      border-radius: 25px;
      background: #6c757d;
      color: white;
      cursor: pointer;
      transition: all 0.3s ease;
    }

    .connect-btn.connected {
      background: #28a745;
    }

    .connect-btn:hover, .clear-btn:hover {
      transform: translateY(-2px);
      box-shadow: 0 3px 10px rgba(0,0,0,0.2);
    }

    .live-transcription, .emotion-analysis {
      margin-bottom: 20px;
      padding: 15px;
      border-radius: 10px;
      background: #f8f9fa;
      border-left: 4px solid #007bff;
    }

    .transcription-header, .emotion-header {
      font-weight: bold;
      margin-bottom: 10px;
      color: #495057;
    }

    .transcription-text {
      font-style: italic;
      color: #6c757d;
    }

    .emotion-details {
      display: flex;
      flex-direction: column;
      gap: 5px;
    }

    .primary-emotion {
      font-size: 16px;
      color: #495057;
    }

    .confidence {
      color: #6c757d;
      font-size: 14px;
    }

    .tone-positive { color: #28a745; }
    .tone-negative { color: #dc3545; }
    .tone-neutral { color: #6c757d; }
    .tone-energetic { color: #ffc107; }
    .tone-somber { color: #6f42c1; }
    .tone-aggressive { color: #fd7e14; }
    .tone-anxious { color: #e83e8c; }
    .tone-curious { color: #20c997; }

    .messages-container {
      max-height: 400px;
      overflow-y: auto;
      padding: 15px;
      background: #ffffff;
      border-radius: 10px;
      box-shadow: 0 2px 10px rgba(0,0,0,0.1);
      margin-bottom: 20px;
    }

    .message {
      margin-bottom: 15px;
      padding: 12px;
      border-radius: 8px;
    }

    .user-message {
      background: #e3f2fd;
      margin-left: 20px;
    }

    .bot-message {
      background: #f1f8e9;
      margin-right: 20px;
    }

    .message-header {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 8px;
      font-size: 12px;
      color: #6c757d;
    }

    .message-content {
      line-height: 1.5;
    }

    .audio-features {
      margin-bottom: 20px;
      padding: 15px;
      background: #fff3cd;
      border-radius: 10px;
      border-left: 4px solid #ffc107;
    }

    .features-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 10px;
      margin-top: 10px;
    }

    .feature-item {
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 12px;
    }

    .feature-name {
      min-width: 80px;
      font-weight: bold;
    }

    .feature-bar {
      flex: 1;
      height: 8px;
      background: #e9ecef;
      border-radius: 4px;
      overflow: hidden;
    }

    .feature-value {
      height: 100%;
      background: linear-gradient(90deg, #28a745, #ffc107, #dc3545);
      transition: width 0.3s ease;
    }

    .feature-number {
      min-width: 40px;
      text-align: right;
      color: #6c757d;
    }

    .error-message {
      background: #f8d7da;
      color: #721c24;
      padding: 12px;
      border-radius: 5px;
      margin-bottom: 20px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }

    .close-error {
      background: none;
      border: none;
      font-size: 18px;
      cursor: pointer;
      color: #721c24;
    }

    .settings-panel {
      background: #f8f9fa;
      border-radius: 10px;
      overflow: hidden;
    }

    .settings-toggle {
      width: 100%;
      padding: 12px;
      background: #6c757d;
      color: white;
      border: none;
      cursor: pointer;
      font-weight: bold;
    }

    .settings-content {
      padding: 15px;
    }

    .setting-item {
      margin-bottom: 10px;
    }

    .setting-item label {
      display: flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
    }

    /* Responsive */
    @media (max-width: 768px) {
      .voice-chat-container {
        padding: 10px;
      }
      
      .voice-controls {
        flex-direction: column;
        align-items: center;
      }
      
      .features-grid {
        grid-template-columns: 1fr;
      }
    }
  `]
})
export class VoiceChatComponent implements OnInit, OnDestroy {
  @ViewChild('messagesContainer') messagesContainer!: ElementRef;

  // Component state
  messages: VoiceMessage[] = [];
  status: StreamingStatus = {
    connected: false,
    processing: false,
    currentStatus: 'Disconnected',
    language: 'en',
    hasAudioSupport: false
  };
  
  currentTranscription: any = null;
  currentEmotion: EmotionData | null = null;
  errorMessage: string = '';
  
  // Settings
  selectedLanguage: string = 'en';
  supportedLanguages: { [key: string]: any } = {};
  showAudioFeatures: boolean = false;
  autoScroll: boolean = true;
  showTimestamps: boolean = true;
  showSettings: boolean = false;
  
  // Subscriptions
  private subscriptions: Subscription[] = [];

  constructor(private voiceService: VoiceStreamingService) {}

  ngOnInit(): void {
    this.subscribeToVoiceService();
    this.loadSupportedLanguages();
  }

  ngOnDestroy(): void {
    this.subscriptions.forEach(sub => sub.unsubscribe());
    this.voiceService.disconnect();
  }

  private subscribeToVoiceService(): void {
    // Status updates
    this.subscriptions.push(
      this.voiceService.status$.subscribe(status => {
        this.status = status;
      })
    );

    // Messages
    this.subscriptions.push(
      this.voiceService.messages$.subscribe(message => {
        this.messages.push(message);
        if (this.autoScroll) {
          setTimeout(() => this.scrollToBottom(), 100);
        }
      })
    );

    // Transcription
    this.subscriptions.push(
      this.voiceService.transcription$.subscribe(transcription => {
        this.currentTranscription = transcription;
      })
    );

    // Emotion analysis
    this.subscriptions.push(
      this.voiceService.emotion$.subscribe(emotion => {
        this.currentEmotion = emotion;
      })
    );

    // Errors
    this.subscriptions.push(
      this.voiceService.error$.subscribe(error => {
        this.errorMessage = error;
      })
    );
  }

  private loadSupportedLanguages(): void {
    // Will be populated when connected
    this.supportedLanguages = this.voiceService.getSupportedLanguages();
  }

  async toggleConnection(): Promise<void> {
    if (this.status.connected) {
      this.voiceService.disconnect();
    } else {
      const connected = await this.voiceService.connect();
      if (connected) {
        this.supportedLanguages = this.voiceService.getSupportedLanguages();
      }
    }
  }

  async toggleRecording(): Promise<void> {
    if (this.isRecording) {
      this.voiceService.stopRecording();
    } else {
      const started = await this.voiceService.startRecording();
      if (!started) {
        this.errorMessage = 'Failed to start recording. Please check microphone permissions.';
      }
    }
  }

  onLanguageChange(): void {
    this.voiceService.setLanguage(this.selectedLanguage);
  }

  clearHistory(): void {
    this.voiceService.clearHistory();
    this.messages = [];
    this.currentTranscription = null;
    this.currentEmotion = null;
  }

  clearError(): void {
    this.errorMessage = '';
  }

  toggleSettings(): void {
    this.showSettings = !this.showSettings;
  }

  // Getters
  get isRecording(): boolean {
    return this.voiceService.isCurrentlyRecording();
  }

  getRecordButtonText(): string {
    if (this.status.processing) return 'Processing...';
    if (this.isRecording) return 'Stop Recording';
    return 'Start Recording';
  }

  getLanguageKeys(): string[] {
    return Object.keys(this.supportedLanguages);
  }

  getLanguageOptions(): Array<{code: string, name: string}> {
    return Object.entries(this.supportedLanguages).map(([code, info]) => ({
      code,
      name: info.name || code.toUpperCase()
    }));
  }

  getLanguageName(code: string): string {
    return this.supportedLanguages[code]?.name || code.toUpperCase();
  }

  getEmotionIcon(emotion: string): string {
    const icons: { [key: string]: string } = {
      'joy': '😊',
      'happiness': '😄',
      'love': '❤️',
      'excitement': '🎉',
      'sadness': '😢',
      'anger': '😠',
      'fear': '😨',
      'surprise': '😲',
      'disgust': '🤢',
      'neutral': '😐',
      'positive': '😊',
      'negative': '😞'
    };
    return icons[emotion] || '😐';
  }

  getAudioFeatures(): Array<{name: string, value: string, percentage: number}> {
    if (!this.currentTranscription?.audio_features) return [];
    
    const features = this.currentTranscription.audio_features;
    const result = [];
    
    for (const [key, value] of Object.entries(features)) {
      if (typeof value === 'number') {
        result.push({
          name: this.formatFeatureName(key),
          value: value.toFixed(3),
          percentage: Math.min(Math.abs(value) * 100, 100)
        });
      }
    }
    
    return result;
  }

  private formatFeatureName(name: string): string {
    return name.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
  }

  formatMessage(message: string): string {
    if (!message) return '';
    
    return message
      .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.*?)\*/g, '<em>$1</em>')
      .replace(/### (.*?)(?=\n|$)/g, '<h4>$1</h4>')
      .replace(/## (.*?)(?=\n|$)/g, '<h3>$1</h3>')
      .replace(/# (.*?)(?=\n|$)/g, '<h2>$1</h2>')
      .replace(/\n\n+/g, '<br><br>')
      .replace(/\n/g, '<br>')
      .replace(/^- (.*?)(?=<br>|$)/gm, '• $1')
      .replace(/^\* (.*?)(?=<br>|$)/gm, '• $1');
  }

  formatTime(timestamp: Date): string {
    if (!this.showTimestamps) return '';
    return timestamp.toLocaleTimeString();
  }

  private scrollToBottom(): void {
    if (this.messagesContainer) {
      const element = this.messagesContainer.nativeElement;
      element.scrollTop = element.scrollHeight;
    }
  }
}
