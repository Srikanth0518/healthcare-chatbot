import { Component, OnInit, OnDestroy, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';

interface Message {
  role: 'user' | 'assistant';
  text: string;
  stream?: boolean;
}

@Component({
  selector: 'app-voice-mode',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './voice-mode.component.html',
  styleUrls: ['./voice-mode.component.css']
})
export class VoiceModeComponent implements OnInit, OnDestroy {
  private readonly API_BASE_URL = 'http://localhost:8000';
  
  // State variables
  conversationActive = false;
  isProcessing = false;
  currentLanguage = 'en';
  conversationHistory: Message[] = [];
  
  // Audio recording
  private mediaRecorder: MediaRecorder | null = null;
  private audioChunks: Blob[] = [];
  private mediaStream: MediaStream | null = null;
  private audioContext: AudioContext | null = null;
  private isPlayingAudio = false;
  
  // Continuous conversation mode
  private continuousMode = true; // Always on for live conversation
  private vadCheckInterval: any = null;
  private isSpeaking = false;
  private silenceStart = 0;
  private readonly SILENCE_THRESHOLD = 1500; // 1.5 seconds of silence to stop
  private readonly SPEECH_THRESHOLD = 0.02; // Audio level threshold (increased from 0.01)
  
  // Rate limiting
  private lastRequestTime = 0;
  private readonly MIN_REQUEST_INTERVAL = 3000; // 3 seconds between requests
  
  // UI state
  statusText = 'Tap to start ultra-fast conversation';
  statusClass = '';
  waveformActive = false;
  showEmptyState = true;
  
  // Scroll helper
  private shouldScrollToBottom = false;
  
  constructor(             
    private cdr: ChangeDetectorRef,
    private http: HttpClient
  ) {}

  ngOnInit() {
    console.log('🚀 Voice Mode initialized with working backend');
  }

  ngOnDestroy() {
    this.stopConversation();
  }

  // Language toggle
  setLanguage(lang: string) {
    this.currentLanguage = lang;
    console.log(`🌐 Language set to: ${lang}`);
  }

  // Suggestion chip click
  onSuggestionClick(text: string) {
    console.log('💡 Suggestion clicked:', text);
    this.showEmptyState = false;
    this.addMessage('user', text, false);
    // Process as text (could add text-to-speech later)
    this.processTextQuery(text);
  }

  // Process text query
  async processTextQuery(text: string) {
    try {
      this.isProcessing = true;
      this.statusText = 'Processing...';
      
      const response = await this.http.post<any>(
        `${this.API_BASE_URL}/api/chat/`,
        {
          message: text,
          user_id: 'web_user',
          chat_type: 'general'
        }
      ).toPromise();
      
      if (response.response) {
        this.addMessage('assistant', response.response, false);
      }
      
      this.statusText = 'Ready';
      this.isProcessing = false;
      
    } catch (error) {
      console.error('❌ Text query error:', error);
      this.addMessage('assistant', '❌ Sorry, there was an error.', false);
      this.isProcessing = false;
    }
  }

  // Main toggle function
  async toggleConversation() {
    if (this.conversationActive) {
      this.stopConversation();
    } else {
      await this.startConversation();
    }
  }

  // Start conversation with continuous mode
  async startConversation() {
    try {
      console.log('🚀 Starting continuous voice conversation...');
      this.statusText = 'Requesting microphone access...';
      
      // Get microphone access
      this.mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      });
      
      console.log('✅ Microphone access granted');
      this.conversationActive = true;
      this.statusText = 'Listening... Speak naturally';
      this.statusClass = 'listening';
      this.waveformActive = true;
      this.showEmptyState = false;
      
      // Start continuous recording with VAD
      this.startContinuousRecording();
      
    } catch (error) {
      console.error('❌ Microphone error:', error);
      this.statusText = 'Microphone access denied';
      this.statusClass = 'error';
      alert('Please allow microphone access to use voice mode');
    }
  }

  // Start continuous recording with Voice Activity Detection
  startContinuousRecording() {
    if (!this.mediaStream || !this.audioContext) {
      this.audioContext = new (window.AudioContext || (window as any).webkitAudioContext)();
    }
    
    const source = this.audioContext!.createMediaStreamSource(this.mediaStream!);
    const analyser = this.audioContext!.createAnalyser();
    analyser.fftSize = 2048;
    source.connect(analyser);
    
    const bufferLength = analyser.frequencyBinCount;
    const dataArray = new Uint8Array(bufferLength);
    
    // Check for voice activity
    this.vadCheckInterval = setInterval(() => {
      if (!this.conversationActive || this.isProcessing) return;
      
      analyser.getByteTimeDomainData(dataArray);
      
      // Calculate audio level
      let sum = 0;
      for (let i = 0; i < bufferLength; i++) {
        const normalized = (dataArray[i] - 128) / 128;
        sum += normalized * normalized;
      }
      const rms = Math.sqrt(sum / bufferLength);
      
      // Detect speech
      if (rms > this.SPEECH_THRESHOLD) {
        if (!this.isSpeaking) {
          // User started speaking (even if AI is playing - interruption!)
          console.log(`🎤 Speech detected! RMS: ${rms.toFixed(4)}, AI playing: ${this.isPlayingAudio}`);
          this.isSpeaking = true;
          this.silenceStart = 0;
          this.startRecording(); // This will stop AI if playing
        }
        this.silenceStart = 0; // Reset silence timer
      } else {
        // Silence detected
        if (this.isSpeaking) {
          if (this.silenceStart === 0) {
            this.silenceStart = Date.now();
          } else if (Date.now() - this.silenceStart > this.SILENCE_THRESHOLD) {
            // User stopped speaking
            this.isSpeaking = false;
            this.stopRecording();
          }
        }
      }
    }, 100); // Check every 100ms
    
    console.log('🎙️ Continuous recording with VAD started');
  }
  
  // Toggle recording (for manual control if needed)
  toggleRecording() {
    if (!this.conversationActive) {
      return;
    }
    
    if (this.mediaRecorder && this.mediaRecorder.state === 'recording') {
      this.stopRecording();
    } else if (!this.isProcessing && !this.isPlayingAudio) {
      this.startRecording();
    }
  }

  // Start recording
  startRecording() {
    if (!this.mediaStream) {
      console.warn('⚠️ No media stream available');
      return;
    }
    
    if (this.isProcessing) {
      console.warn('⚠️ Already processing, skipping recording');
      return;
    }
    
    // Interrupt AI if it's speaking
    if (this.isPlayingAudio) {
      console.log('🛑 User interrupted AI - stopping playback');
      this.stopAudioPlayback();
    }
    
    try {
      this.audioChunks = [];
      
      // Create MediaRecorder
      const options = { mimeType: 'audio/webm' };
      this.mediaRecorder = new MediaRecorder(this.mediaStream, options);
      
      this.mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          this.audioChunks.push(event.data);
        }
      };
      
      this.mediaRecorder.onstop = async () => {
        await this.processAudio();
      };
      
      this.mediaRecorder.start();
      this.statusText = 'Listening...';
      this.statusClass = 'recording';
      this.waveformActive = true;
      
      console.log('🎤 Recording started');
      
    } catch (error) {
      console.error('❌ Recording error:', error);
      this.statusText = 'Recording failed';
      this.statusClass = 'error';
    }
  }
  
  // Stop audio playback (for interruption)
  private currentAudioSource: AudioBufferSourceNode | null = null;
  private currentUtterance: SpeechSynthesisUtterance | null = null;
  
  stopAudioPlayback() {
    // Stop browser TTS
    if ('speechSynthesis' in window && window.speechSynthesis.speaking) {
      window.speechSynthesis.cancel();
      console.log('🛑 Browser TTS interrupted');
    }
    
    // Stop audio buffer source
    if (this.currentAudioSource) {
      try {
        this.currentAudioSource.stop();
        this.currentAudioSource.disconnect();
      } catch (e) {
        // Already stopped
      }
      this.currentAudioSource = null;
    }
    
    this.isPlayingAudio = false;
    this.statusText = 'Listening... Speak naturally';
    this.statusClass = 'listening';
  }

  // Stop recording
  stopRecording() {
    if (this.mediaRecorder && this.mediaRecorder.state === 'recording') {
      this.mediaRecorder.stop();
      this.waveformActive = false;
      console.log('🛑 Recording stopped');
    }
  }

  // Process audio with working backend
  async processAudio() {
    if (this.audioChunks.length === 0) {
      console.warn('⚠️ No audio chunks to process');
      this.statusText = 'Ready - Tap microphone to speak';
      this.statusClass = 'ready';
      return;
    }
    
    // Rate limiting check
    const now = Date.now();
    const timeSinceLastRequest = now - this.lastRequestTime;
    if (timeSinceLastRequest < this.MIN_REQUEST_INTERVAL) {
      const waitTime = this.MIN_REQUEST_INTERVAL - timeSinceLastRequest;
      console.warn(`⏱️ Rate limit: waiting ${waitTime}ms before next request`);
      this.statusText = `Please wait ${Math.ceil(waitTime / 1000)}s...`;
      this.audioChunks = []; // Clear chunks
      return;
    }
    
    this.lastRequestTime = now;
    
    try {
      this.isProcessing = true;
      this.statusText = 'Processing...';
      this.statusClass = 'processing';
      
      // Create audio blob
      const audioBlob = new Blob(this.audioChunks, { type: 'audio/webm' });
      console.log(`📦 Audio blob created: ${audioBlob.size} bytes`);
      
      // Create form data
      const formData = new FormData();
      formData.append('audio_file', audioBlob, 'recording.webm');
      formData.append('action', 'voice_chat');
      formData.append('language', this.currentLanguage);
      
      // Send to backend
      console.log('📤 Sending to backend...');
      const response = await this.http.post<any>(
        `${this.API_BASE_URL}/api/voice/stream`,
        formData
      ).toPromise();
      
      console.log('✅ Response received:', response);
      
      // Add user message
      if (response.transcribed_text) {
        this.addMessage('user', response.transcribed_text, false);
      }
      
      // Add AI response placeholder (will be streamed)
      if (response.ai_response) {
        this.addMessage('assistant', '', true); // Empty text, will stream
      }
      
      // Play audio response with synchronized text
      if (response.audio_data && response.audio_data.length > 0) {
        console.log('🎵 Audio data received, length:', response.audio_data.length);
        // For audio buffer, show text immediately (can't sync easily)
        const lastMsg = this.conversationHistory[this.conversationHistory.length - 1];
        if (lastMsg) lastMsg.text = response.ai_response;
        await this.playAudioResponse(response.audio_data);
      } else {
        console.warn('⚠️ No audio_data in response, using browser TTS with streaming');
        // Fallback to browser TTS with synchronized streaming
        if (response.ai_response) {
          this.speakWithBrowserTTS(response.ai_response);
        }
      }
      
      this.statusText = 'Listening... Speak naturally';
      this.statusClass = 'listening';
      
    } catch (error: any) {
      console.error('❌ Processing error:', error);
      
      // Check if it's a rate limit error
      if (error?.error?.detail?.includes('Rate limit exceeded')) {
        this.statusText = 'Rate limit - please wait 60s';
        this.statusClass = 'error';
        this.addMessage('assistant', '⏱️ Rate limit exceeded. Please wait a moment before trying again.', false);
      } else {
        this.statusText = 'Error processing audio';
        this.statusClass = 'error';
        this.addMessage('assistant', '❌ Sorry, there was an error processing your request.', false);
      }
    } finally {
      this.isProcessing = false;
      this.audioChunks = [];
    }
  }

  // Remove emojis from text
  removeEmojis(text: string): string {
    // Remove all emojis and special characters
    return text.replace(/[\u{1F600}-\u{1F64F}]/gu, '') // Emoticons
               .replace(/[\u{1F300}-\u{1F5FF}]/gu, '') // Symbols & Pictographs
               .replace(/[\u{1F680}-\u{1F6FF}]/gu, '') // Transport & Map
               .replace(/[\u{1F1E0}-\u{1F1FF}]/gu, '') // Flags
               .replace(/[\u{2600}-\u{26FF}]/gu, '')   // Misc symbols
               .replace(/[\u{2700}-\u{27BF}]/gu, '')   // Dingbats
               .replace(/[\u{1F900}-\u{1F9FF}]/gu, '') // Supplemental Symbols
               .replace(/[\u{1FA00}-\u{1FA6F}]/gu, '') // Chess Symbols
               .replace(/[\u{1FA70}-\u{1FAFF}]/gu, '') // Symbols and Pictographs Extended-A
               .replace(/[\u{FE00}-\u{FE0F}]/gu, '')   // Variation Selectors
               .replace(/[\u{200D}]/gu, '')            // Zero Width Joiner
               .trim();
  }

  // Browser TTS fallback with synchronized text streaming
  speakWithBrowserTTS(text: string) {
    if ('speechSynthesis' in window) {
      // Stop any ongoing speech
      window.speechSynthesis.cancel();
      
      // Remove emojis before speaking
      const cleanText = this.removeEmojis(text);
      
      if (!cleanText || cleanText.length === 0) {
        console.warn('⚠️ No text to speak after removing emojis');
        return;
      }
      
      this.isPlayingAudio = true;
      this.statusText = 'AI speaking...';
      this.statusClass = 'speaking';
      
      // Start streaming text word by word
      this.streamTextWithVoice(text, cleanText);
    }
  }
  
  // Stream text synchronized with voice (handles long text)
  private streamTextWithVoice(originalText: string, cleanText: string) {
    // Find the last assistant message and mark it for streaming
    const lastMessage = this.conversationHistory[this.conversationHistory.length - 1];
    if (lastMessage && lastMessage.role === 'assistant') {
      // Clear the text and stream it
      lastMessage.text = '';
      lastMessage.stream = true;
      
      // Split into words
      const words = originalText.split(' ');
      let currentIndex = 0;
      
      // Calculate timing: estimate speech duration
      const wordsPerSecond = 2.5; // Average speaking speed
      const totalDuration = (cleanText.split(' ').length / wordsPerSecond) * 1000;
      const delayPerWord = totalDuration / words.length;
      
      // Stream words
      const streamInterval = setInterval(() => {
        if (currentIndex < words.length) {
          lastMessage.text += (currentIndex > 0 ? ' ' : '') + words[currentIndex];
          currentIndex++;
          this.cdr.detectChanges();
          this.scrollToBottom();
        } else {
          clearInterval(streamInterval);
          lastMessage.stream = false;
        }
      }, delayPerWord);
      
      // Split long text into chunks for TTS (browser limit ~200 chars)
      const chunks = this.splitTextIntoChunks(cleanText, 200);
      console.log(`📝 Split into ${chunks.length} chunks for TTS`);
      
      // Speak chunks sequentially
      this.speakChunksSequentially(chunks, streamInterval, lastMessage, originalText);
    }
  }
  
  // Split text into chunks at sentence boundaries
  private splitTextIntoChunks(text: string, maxLength: number): string[] {
    const chunks: string[] = [];
    
    // If text is short enough, return as single chunk
    if (text.length <= maxLength) {
      return [text];
    }
    
    // Split by sentences (at . ! ? followed by space or end)
    const sentences = text.match(/[^.!?]+[.!?]+[\s]*/g) || [text];
    console.log(`📄 Found ${sentences.length} sentences in text`);
    
    let currentChunk = '';
    for (const sentence of sentences) {
      const trimmedSentence = sentence.trim();
      
      if ((currentChunk + ' ' + trimmedSentence).length <= maxLength) {
        currentChunk += (currentChunk ? ' ' : '') + trimmedSentence;
      } else {
        // Current chunk is full, save it
        if (currentChunk) {
          chunks.push(currentChunk.trim());
          console.log(`✂️ Chunk ${chunks.length}: ${currentChunk.length} chars`);
        }
        
        // Start new chunk with current sentence
        // If sentence itself is too long, split it by words
        if (trimmedSentence.length > maxLength) {
          const words = trimmedSentence.split(' ');
          let wordChunk = '';
          for (const word of words) {
            if ((wordChunk + ' ' + word).length <= maxLength) {
              wordChunk += (wordChunk ? ' ' : '') + word;
            } else {
              if (wordChunk) {
                chunks.push(wordChunk.trim());
                console.log(`✂️ Chunk ${chunks.length}: ${wordChunk.length} chars`);
              }
              wordChunk = word;
            }
          }
          currentChunk = wordChunk;
        } else {
          currentChunk = trimmedSentence;
        }
      }
    }
    
    // Add remaining chunk
    if (currentChunk) {
      chunks.push(currentChunk.trim());
      console.log(`✂️ Chunk ${chunks.length}: ${currentChunk.length} chars`);
    }
    
    return chunks.filter(chunk => chunk.length > 0);
  }
  
  // Speak chunks one by one
  private speakChunksSequentially(
    chunks: string[], 
    streamInterval: any, 
    lastMessage: Message, 
    originalText: string,
    index: number = 0
  ) {
    if (index >= chunks.length) {
      // All chunks spoken
      clearInterval(streamInterval);
      lastMessage.text = originalText;
      lastMessage.stream = false;
      this.isPlayingAudio = false;
      this.currentUtterance = null;
      this.statusText = 'Listening... Speak naturally';
      this.statusClass = 'listening';
      this.cdr.detectChanges();
      return;
    }
    
    // Speak current chunk
    this.currentUtterance = new SpeechSynthesisUtterance(chunks[index]);
    this.currentUtterance.lang = this.currentLanguage === 'hi' ? 'hi-IN' : 'en-US';
    this.currentUtterance.rate = 1.0;
    this.currentUtterance.pitch = 1.0;
    this.currentUtterance.volume = 1.0;
    
    this.currentUtterance.onend = () => {
      // Speak next chunk
      this.speakChunksSequentially(chunks, streamInterval, lastMessage, originalText, index + 1);
    };
    
    this.currentUtterance.onerror = (error) => {
      console.error(`❌ Browser TTS error on chunk ${index}:`, error);
      clearInterval(streamInterval);
      lastMessage.text = originalText;
      lastMessage.stream = false;
      this.isPlayingAudio = false;
      this.currentUtterance = null;
      this.statusText = 'Listening... Speak naturally';
      this.statusClass = 'listening';
      this.cdr.detectChanges();
    };
    
    window.speechSynthesis.speak(this.currentUtterance);
    console.log(`🔊 Speaking chunk ${index + 1}/${chunks.length}`);
  }

  // Play audio response
  async playAudioResponse(audioBase64: string) {
    try {
      this.isPlayingAudio = true;
      this.statusText = 'AI speaking...';
      this.statusClass = 'speaking';
      
      // Decode base64 to audio
      const binaryString = atob(audioBase64);
      const bytes = new Uint8Array(binaryString.length);
      for (let i = 0; i < binaryString.length; i++) {
        bytes[i] = binaryString.charCodeAt(i);
      }
      
      // Create audio context if needed
      if (!this.audioContext) {
        this.audioContext = new (window.AudioContext || (window as any).webkitAudioContext)();
      }
      
      // Decode audio data
      const audioBuffer = await this.audioContext.decodeAudioData(bytes.buffer);
      
      // Play audio
      this.currentAudioSource = this.audioContext.createBufferSource();
      this.currentAudioSource.buffer = audioBuffer;
      this.currentAudioSource.connect(this.audioContext.destination);
      
      this.currentAudioSource.onended = () => {
        this.isPlayingAudio = false;
        this.currentAudioSource = null;
        this.statusText = 'Listening... Speak naturally';
        this.statusClass = 'listening';
      };
      
      this.currentAudioSource.start(0);
      console.log('🔊 Playing audio response');
      
    } catch (error) {
      console.error('❌ Audio playback error:', error);
      this.isPlayingAudio = false;
      this.currentAudioSource = null;
      this.statusText = 'Listening... Speak naturally';
      this.statusClass = 'listening';
    }
  }

  // Stop conversation
  stopConversation() {
    this.conversationActive = false;
    
    // Stop VAD checking
    if (this.vadCheckInterval) {
      clearInterval(this.vadCheckInterval);
      this.vadCheckInterval = null;
    }
    
    // Stop audio playback
    this.stopAudioPlayback();
    
    // Stop recording
    if (this.mediaRecorder && this.mediaRecorder.state === 'recording') {
      this.mediaRecorder.stop();
    }
    
    // Close media stream
    if (this.mediaStream) {
      this.mediaStream.getTracks().forEach(track => track.stop());
      this.mediaStream = null;
    }
    
    // Close audio context
    if (this.audioContext && this.audioContext.state !== 'closed') {
      this.audioContext.close();
      this.audioContext = null;
    }
    
    this.statusText = 'Tap to start ultra-fast conversation';
    this.statusClass = '';
    this.waveformActive = false;
    this.isProcessing = false;
    this.isPlayingAudio = false;
    this.isSpeaking = false;
    
    console.log('✅ Conversation stopped');
  }

  // Add message to conversation
  addMessage(role: 'user' | 'assistant', text: string, stream = false) {
    const message: Message = { role, text, stream };
    this.conversationHistory.push(message);
    this.shouldScrollToBottom = true;
    this.cdr.detectChanges();
    this.scrollToBottom();
  }

  // Scroll to bottom
  private scrollToBottom() {
    if (this.shouldScrollToBottom) {
      setTimeout(() => {
        const conversationArea = document.querySelector('.conversation-area');
        if (conversationArea) {
          conversationArea.scrollTo({
            top: conversationArea.scrollHeight,
            behavior: 'smooth'
          });
        }
        this.shouldScrollToBottom = false;
      }, 100);
    }
  }

  // Show error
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


// import { Component, OnInit, OnDestroy, ChangeDetectorRef } from '@angular/core';
// import { CommonModule } from '@angular/common';
// import { HttpClient } from '@angular/common/http';

// interface Message {
//   id: string;
//   role: 'user' | 'assistant';
//   text: string;
//   stream?: boolean;
// }

// @Component({
//   selector: 'app-voice-mode',
//   standalone: true,
//   imports: [CommonModule],
//   templateUrl: './voice-mode.component.html',
//   styleUrls: ['./voice-mode.component.css']
// })
// export class VoiceModeComponent implements OnInit, OnDestroy {
//   private readonly API_BASE_URL = 'http://localhost:8000';
  
//   // State variables
//   conversationActive = false;
//   isProcessing = false;
//   currentLanguage = 'en';
//   conversationHistory: Message[] = [];
  
//   // Audio recording
//   private mediaRecorder: MediaRecorder | null = null;
//   private audioChunks: Blob[] = [];
//   private mediaStream: MediaStream | null = null;
//   private audioContext: AudioContext | null = null;
//   private isPlayingAudio = false;
  
//   // VAD control - REMOVED PAUSE DURING AI SPEECH TO ENABLE INTERRUPTION (RELY ON ECHO CANCELLATION)
//   private pauseVADMonitoring = false; // No longer pausing to allow user interruption
  
//   // Continuous conversation mode
//   private continuousMode = true;
//   private vadCheckInterval: any = null;
//   private isSpeaking = false;
//   private silenceStart = 0;
//   private readonly SILENCE_THRESHOLD = 2000; // INCREASED to 2 seconds to capture full speech
//   private readonly SPEECH_THRESHOLD = 0.012; // LOWERED to 0.012 for better detection and interruption
//   private readonly MIN_RECORDING_DURATION = 800; // Minimum 800ms recording to capture full speech
  
//   // Rate limiting
//   private lastRequestTime = 0;
//   private readonly MIN_REQUEST_INTERVAL = 3000;
  
//   // Recording tracking
//   private recordingStartTime = 0;
  
//   // UI state
//   statusText = 'Tap to start ultra-fast conversation';
//   statusClass = '';
//   waveformActive = false;
//   showEmptyState = true;
  
//   // Scroll helper
//   private shouldScrollToBottom = false;
  
//   // Audio source tracking
//   private currentAudioSource: AudioBufferSourceNode | null = null;
//   private currentUtterance: SpeechSynthesisUtterance | null = null;
//   private streamInterval: any = null;
  
//   constructor(             
//     private cdr: ChangeDetectorRef,
//     private http: HttpClient
//   ) {}

//   ngOnInit() {
//     console.log('🚀 Voice Mode initialized with working backend');
//   }

//   ngOnDestroy() {
//     this.stopConversation();
//   }

//   // Language toggle
//   setLanguage(lang: string) {
//     this.currentLanguage = lang;
//     console.log(`🌐 Language set to: ${lang}`);
//   }

//   // Suggestion chip click
//   onSuggestionClick(text: string) {
//     console.log('💡 Suggestion clicked:', text);
//     this.showEmptyState = false;
//     this.addMessage('user', text, false);
//     this.processTextQuery(text);
//   }

//   // Process text query
//   async processTextQuery(text: string) {
//     try {
//       this.isProcessing = true;
//       this.statusText = 'Processing...';
      
//       const response = await this.http.post<any>(
//         `${this.API_BASE_URL}/api/chat/`,
//         {
//           message: text,
//           user_id: 'web_user',
//           chat_type: 'general'
//         }
//       ).toPromise();
      
//       if (response.response) {
//         this.addMessage('assistant', response.response, false);
//       }
      
//       this.statusText = 'Ready';
//       this.isProcessing = false;
      
//     } catch (error) {
//       console.error('❌ Text query error:', error);
//       this.addMessage('assistant', '❌ Sorry, there was an error.', false);
//       this.isProcessing = false;
//     }
//   }

//   // Main toggle function
//   async toggleConversation() {
//     if (this.conversationActive) {
//       this.stopConversation();
//     } else {
//       await this.startConversation();
//     }
//   }

//   // Start conversation with continuous mode
//   async startConversation() {
//     try {
//       console.log('🚀 Starting continuous voice conversation...');
//       this.statusText = 'Requesting microphone access...';
      
//       this.mediaStream = await navigator.mediaDevices.getUserMedia({
//         audio: {
//           echoCancellation: true,
//           noiseSuppression: true,
//           autoGainControl: true
//         }
//       });
      
//       console.log('✅ Microphone access granted');
//       this.conversationActive = true;
//       this.pauseVADMonitoring = false;
//       this.statusText = 'Listening... Speak naturally';
//       this.statusClass = 'listening';
//       this.waveformActive = true;
//       this.showEmptyState = false;
      
//       this.startContinuousRecording();
      
//     } catch (error) {
//       console.error('❌ Microphone error:', error);
//       this.statusText = 'Microphone access denied';
//       this.statusClass = 'error';
//       alert('Please allow microphone access to use voice mode');
//     }
//   }

//   // Start continuous recording with Voice Activity Detection
//   startContinuousRecording() {
//     if (!this.mediaStream) return;
    
//     if (!this.audioContext) {
//       this.audioContext = new (window.AudioContext || (window as any).webkitAudioContext)();
//     }
    
//     const source = this.audioContext!.createMediaStreamSource(this.mediaStream!);
//     const analyser = this.audioContext!.createAnalyser();
//     analyser.fftSize = 2048;
//     source.connect(analyser);
    
//     const bufferLength = analyser.frequencyBinCount;
//     const dataArray = new Uint8Array(bufferLength);
    
//     let consecutiveFrames = 0;
//     const REQUIRED_FRAMES = 3; // REDUCED to 3 frames for faster detection and interruption
    
//     // Check for voice activity
//     this.vadCheckInterval = setInterval(() => {
//       // CRITICAL FIX: Only skip if conversation stopped - ALLOW detection during AI speech for interruption
//       if (!this.conversationActive) {
//         consecutiveFrames = 0;
//         return;
//       }
      
//       // Skip detection only if we're processing user's speech (not during AI playback)
//       if (this.isProcessing && !this.isPlayingAudio) {
//         consecutiveFrames = 0;
//         return;
//       }
      
//       analyser.getByteTimeDomainData(dataArray);
      
//       // Calculate audio level
//       let sum = 0;
//       for (let i = 0; i < bufferLength; i++) {
//         const normalized = (dataArray[i] - 128) / 128;
//         sum += normalized * normalized;
//       }
//       const rms = Math.sqrt(sum / bufferLength);
      
//       // DEBUG: Log audio levels when AI is speaking (helps diagnose interruption)
//       if (this.isPlayingAudio && rms > 0.01) {
//         console.log(`🎤 Audio: ${rms.toFixed(4)} | Threshold: ${this.SPEECH_THRESHOLD} | Frames: ${consecutiveFrames}`);
//       }
      
//       // Detect speech with stricter requirements
//       if (rms > this.SPEECH_THRESHOLD) {
//         consecutiveFrames++;
        
//         if (consecutiveFrames >= REQUIRED_FRAMES && !this.isSpeaking) {
//           // User started speaking
//           const wasAIPlaying = this.isPlayingAudio;
//           console.log(`🎤 Speech detected! RMS: ${rms.toFixed(4)}, AI playing: ${wasAIPlaying}`);
          
//           // CRITICAL: If AI is playing, this is an INTERRUPTION
//           if (wasAIPlaying) {
//             console.log('🗣️ USER INTERRUPTED AI! Stopping playback...');
//           }
          
//           this.isSpeaking = true;
//           this.silenceStart = 0;
          
//           // Interrupt AI if speaking
//           if (wasAIPlaying) {
//             console.log('🛑 User interrupted AI!');
//             this.stopAudioPlayback();
//           }
          
//           this.startRecording();
//           consecutiveFrames = 0;
//         }
        
//         this.silenceStart = 0;
//       } else {
//         consecutiveFrames = 0;
        
//         // Silence detected
//         if (this.isSpeaking) {
//           if (this.silenceStart === 0) {
//             this.silenceStart = Date.now();
//           } else if (Date.now() - this.silenceStart > this.SILENCE_THRESHOLD) {
//             // CRITICAL FIX: Ensure minimum recording duration before stopping
//             const recordingDuration = Date.now() - this.recordingStartTime;
//             if (recordingDuration >= this.MIN_RECORDING_DURATION) {
//               console.log(`✅ Recording duration: ${recordingDuration}ms - stopping`);
//               this.isSpeaking = false;
//               this.stopRecording();
//             } else {
//               console.log(`⏱️ Recording too short (${recordingDuration}ms), continuing...`);
//               // Reset silence timer to give more time
//               this.silenceStart = Date.now();
//             }
//           }
//         }
//       }
//     }, 100);
    
//     console.log('🎙️ Continuous recording with VAD started');
//   }
  
//   // Toggle recording (for manual control if needed)
//   toggleRecording() {
//     if (!this.conversationActive) return;
    
//     if (this.mediaRecorder && this.mediaRecorder.state === 'recording') {
//       this.stopRecording();
//     } else if (!this.isProcessing && !this.isPlayingAudio) {
//       this.startRecording();
//     }
//   }

//   // Start recording
//   startRecording() {
//     if (!this.mediaStream || this.isProcessing || !this.conversationActive) {
//       return;
//     }
    
//     // CRITICAL FIX: Stop AI if it's speaking (INTERRUPTION)
//     if (this.isPlayingAudio) {
//       console.log('🛑 Interrupting AI in startRecording - stopping playback');
//       this.stopAudioPlayback();
//     }
    
//     // Stop any ongoing recording first
//     if (this.mediaRecorder && this.mediaRecorder.state === 'recording') {
//       return;
//     }
    
//     try {
//       this.audioChunks = [];
      
//       const options = { mimeType: 'audio/webm' };
//       this.mediaRecorder = new MediaRecorder(this.mediaStream, options);
      
//       this.mediaRecorder.ondataavailable = (event) => {
//         if (event.data.size > 0) {
//           this.audioChunks.push(event.data);
//         }
//       };
      
//       this.mediaRecorder.onstop = async () => {
//         // Only process if conversation is still active
//         if (this.conversationActive) {
//           await this.processAudio();
//         } else {
//           this.audioChunks = [];
//         }
//       };
      
//       this.mediaRecorder.start();
//       this.recordingStartTime = Date.now(); // Track when recording started
//       this.statusText = 'Listening...';
//       this.statusClass = 'recording';
//       this.waveformActive = true;
      
//       console.log('🎤 Recording started');
      
//     } catch (error) {
//       console.error('❌ Recording error:', error);
//       this.statusText = 'Recording failed';
//       this.statusClass = 'error';
//     }
//   }
  
//   // Stop audio playback (for interruption)
//   stopAudioPlayback() {
//     console.log('🛑 Stopping audio playback...');
    
//     // Stop browser TTS
//     if ('speechSynthesis' in window && window.speechSynthesis.speaking) {
//       window.speechSynthesis.cancel();
//       console.log('🛑 Browser TTS cancelled');
//     }
    
//     // Stop audio buffer source
//     if (this.currentAudioSource) {
//       try {
//         this.currentAudioSource.stop();
//         this.currentAudioSource.disconnect();
//       } catch (e) {
//         // Already stopped
//       }
//       this.currentAudioSource = null;
//     }
    
//     // Stop text streaming
//     if (this.streamInterval) {
//       clearInterval(this.streamInterval);
//       this.streamInterval = null;
//     }
    
//     this.currentUtterance = null;
//     this.isPlayingAudio = false;
//     this.pauseVADMonitoring = false; // Ensure VAD resumes
    
//     if (this.conversationActive) {
//       this.statusText = 'Listening... Speak naturally';
//       this.statusClass = 'listening';
//     }
//   }

//   // Stop recording
//   stopRecording() {
//     if (this.mediaRecorder && this.mediaRecorder.state === 'recording') {
//       this.mediaRecorder.stop();
//       this.waveformActive = false;
//       console.log('🛑 Recording stopped');
//     }
//   }

//   // Process audio with working backend
//   async processAudio() {
//     if (this.audioChunks.length === 0 || !this.conversationActive) {
//       this.audioChunks = [];
//       return;
//     }
    
//     // Rate limiting check
//     const now = Date.now();
//     const timeSinceLastRequest = now - this.lastRequestTime;
//     if (timeSinceLastRequest < this.MIN_REQUEST_INTERVAL) {
//       const waitTime = this.MIN_REQUEST_INTERVAL - timeSinceLastRequest;
//       console.warn(`⏱️ Rate limit: waiting ${waitTime}ms`);
//       this.statusText = `Please wait ${Math.ceil(waitTime / 1000)}s...`;
//       this.audioChunks = [];
//       return;
//     }
    
//     this.lastRequestTime = now;
    
//     try {
//       this.isProcessing = true;
//       this.statusText = 'Processing...';
//       this.statusClass = 'processing';
      
//       const audioBlob = new Blob(this.audioChunks, { type: 'audio/webm' });
//       console.log(`📦 Audio blob: ${audioBlob.size} bytes`);
      
//       const formData = new FormData();
//       formData.append('audio_file', audioBlob, 'recording.webm');
//       formData.append('action', 'voice_chat');
//       formData.append('language', this.currentLanguage);
      
//       console.log('📤 Sending to backend...');
//       const response = await this.http.post<any>(
//         `${this.API_BASE_URL}/api/voice/stream`,
//         formData
//       ).toPromise();
      
//       // Check if still active after API call
//       if (!this.conversationActive) {
//         this.audioChunks = [];
//         return;
//       }
      
//       console.log('✅ Response received:', response);
      
//       // Add user message with detailed logging
//       if (response.transcribed_text) {
//         console.log(`📝 Transcribed: "${response.transcribed_text}" (${response.transcribed_text.length} chars)`);
//         this.addMessage('user', response.transcribed_text, false);
//       } else {
//         console.warn('⚠️ No transcription received from backend');
//       }
      
//       // Handle AI response with streaming
//       if (response.ai_response) {
//         const messageId = this.addMessage('assistant', '', true);
        
//         this.isPlayingAudio = true;
        
//         // Play with synchronized streaming
//         if (response.audio_data && response.audio_data.length > 0) {
//           await this.playAudioWithStreaming(response.audio_data, response.ai_response, messageId);
//         } else {
//           await this.speakWithStreamingText(response.ai_response, messageId);
//         }
        
//         // Resume normal state
//         this.isPlayingAudio = false;
//       }
      
//       if (this.conversationActive) {
//         this.statusText = 'Listening... Speak naturally';
//         this.statusClass = 'listening';
//       }
      
//     } catch (error: any) {
//       console.error('❌ Processing error:', error);
      
//       if (error?.error?.detail?.includes('Rate limit exceeded')) {
//         this.statusText = 'Rate limit - please wait 60s';
//         this.addMessage('assistant', '⏱️ Rate limit exceeded. Please wait.', false);
//       } else {
//         this.statusText = 'Error processing audio';
//         this.addMessage('assistant', '❌ Sorry, there was an error.', false);
//       }
//     } finally {
//       this.isProcessing = false;
//       this.audioChunks = [];
//     }
//   }

//   // Play audio with synchronized text streaming
//   async playAudioWithStreaming(audioBase64: string, text: string, messageId: string) {
//     try {
//       this.statusText = 'AI speaking...';
//       this.statusClass = 'speaking';
      
//       // Start text streaming immediately
//       this.streamTextDisplay(text, messageId);
      
//       // Decode and play audio
//       const binaryString = atob(audioBase64);
//       const bytes = new Uint8Array(binaryString.length);
//       for (let i = 0; i < binaryString.length; i++) {
//         bytes[i] = binaryString.charCodeAt(i);
//       }
      
//       if (!this.audioContext) {
//         this.audioContext = new (window.AudioContext || (window as any).webkitAudioContext)();
//       }
      
//       const audioBuffer = await this.audioContext.decodeAudioData(bytes.buffer);
      
//       this.currentAudioSource = this.audioContext.createBufferSource();
//       this.currentAudioSource.buffer = audioBuffer;
//       this.currentAudioSource.connect(this.audioContext.destination);
      
//       return new Promise<void>((resolve) => {
//         this.currentAudioSource!.onended = () => {
//           this.currentAudioSource = null;
//           resolve();
//         };
        
//         this.currentAudioSource!.start(0);
//         console.log('🔊 Playing audio response');
//       });
      
//     } catch (error) {
//       console.error('❌ Audio playback error:', error);
//       // Fallback to TTS
//       await this.speakWithStreamingText(text, messageId);
//     }
//   }

//   // Browser TTS with synchronized text streaming
//   async speakWithStreamingText(text: string, messageId: string) {
//     if (!('speechSynthesis' in window)) return;
    
//     const cleanText = this.removeEmojis(text);
//     if (!cleanText || cleanText.length === 0) return;
    
//     this.statusText = 'AI speaking...';
//     this.statusClass = 'speaking';
    
//     // Start text streaming
//     this.streamTextDisplay(text, messageId);
    
//     // Speak in chunks
//     const chunks = this.splitTextIntoChunks(cleanText, 200);
    
//     return new Promise<void>((resolve) => {
//       this.speakChunksSequentially(chunks, 0, () => {
//         resolve();
//       });
//     });
//   }
  
//   // Stream text word by word
//   private streamTextDisplay(text: string, messageId: string) {
//     const words = text.split(' ');
//     let currentIndex = 0;
    
//     const message = this.conversationHistory.find(m => m.id === messageId);
//     if (!message) return;
    
//     message.text = '';
//     message.stream = true;
    
//     // Calculate timing (2.5 words per second average)
//     const wordDelay = 1000 / 2.5;
    
//     this.streamInterval = setInterval(() => {
//       if (!this.conversationActive || currentIndex >= words.length) {
//         clearInterval(this.streamInterval);
//         this.streamInterval = null;
//         if (message) {
//           message.text = text;
//           message.stream = false;
//         }
//         this.cdr.detectChanges();
//         return;
//       }
      
//       message.text += (currentIndex > 0 ? ' ' : '') + words[currentIndex];
//       currentIndex++;
//       this.cdr.detectChanges();
//       this.scrollToBottom();
//     }, wordDelay);
//   }

//   // Remove emojis
//   removeEmojis(text: string): string {
//     return text.replace(/[\u{1F600}-\u{1F64F}]/gu, '')
//                .replace(/[\u{1F300}-\u{1F5FF}]/gu, '')
//                .replace(/[\u{1F680}-\u{1F6FF}]/gu, '')
//                .replace(/[\u{1F1E0}-\u{1F1FF}]/gu, '')
//                .replace(/[\u{2600}-\u{26FF}]/gu, '')
//                .replace(/[\u{2700}-\u{27BF}]/gu, '')
//                .replace(/[\u{1F900}-\u{1F9FF}]/gu, '')
//                .replace(/[\u{1FA00}-\u{1FA6F}]/gu, '')
//                .replace(/[\u{1FA70}-\u{1FAFF}]/gu, '')
//                .replace(/[\u{FE00}-\u{FE0F}]/gu, '')
//                .replace(/[\u{200D}]/gu, '')
//                .trim();
//   }

//   // Split text into chunks
//   private splitTextIntoChunks(text: string, maxLength: number): string[] {
//     const chunks: string[] = [];
//     if (text.length <= maxLength) return [text];
    
//     const sentences = text.match(/[^.!?]+[.!?]+[\s]*/g) || [text];
//     let currentChunk = '';
    
//     for (const sentence of sentences) {
//       const trimmed = sentence.trim();
      
//       if ((currentChunk + ' ' + trimmed).length <= maxLength) {
//         currentChunk += (currentChunk ? ' ' : '') + trimmed;
//       } else {
//         if (currentChunk) chunks.push(currentChunk.trim());
        
//         if (trimmed.length > maxLength) {
//           const words = trimmed.split(' ');
//           let wordChunk = '';
//           for (const word of words) {
//             if ((wordChunk + ' ' + word).length <= maxLength) {
//               wordChunk += (wordChunk ? ' ' : '') + word;
//             } else {
//               if (wordChunk) chunks.push(wordChunk.trim());
//               wordChunk = word;
//             }
//           }
//           currentChunk = wordChunk;
//         } else {
//           currentChunk = trimmed;
//         }
//       }
//     }
    
//     if (currentChunk) chunks.push(currentChunk.trim());
//     return chunks.filter(c => c.length > 0);
//   }
  
//   // Speak chunks sequentially
//   private speakChunksSequentially(chunks: string[], index: number, onComplete: () => void) {
//     if (!this.conversationActive || index >= chunks.length) {
//       onComplete();
//       return;
//     }
    
//     this.currentUtterance = new SpeechSynthesisUtterance(chunks[index]);
//     this.currentUtterance.lang = this.currentLanguage === 'hi' ? 'hi-IN' : 'en-US';
//     this.currentUtterance.rate = 1.0;
    
//     this.currentUtterance.onend = () => {
//       this.speakChunksSequentially(chunks, index + 1, onComplete);
//     };
    
//     this.currentUtterance.onerror = (error) => {
//       console.error(`❌ TTS error on chunk ${index}:`, error);
//       onComplete();
//     };
    
//     window.speechSynthesis.speak(this.currentUtterance);
//   }

//   // Stop conversation - FIXED
//   stopConversation() {
//     console.log('🛑 Stopping conversation...');
    
//     // Set flag FIRST
//     this.conversationActive = false;
//     this.pauseVADMonitoring = false;
    
//     // Stop VAD
//     if (this.vadCheckInterval) {
//       clearInterval(this.vadCheckInterval);
//       this.vadCheckInterval = null;
//     }
    
//     // Stop audio playback
//     this.stopAudioPlayback();
    
//     // Stop recording
//     if (this.mediaRecorder) {
//       if (this.mediaRecorder.state === 'recording') {
//         this.mediaRecorder.stop();
//       }
//       this.mediaRecorder = null;
//     }
    
//     // Close media stream
//     if (this.mediaStream) {
//       this.mediaStream.getTracks().forEach(track => track.stop());
//       this.mediaStream = null;
//     }
    
//     // Close audio context
//     if (this.audioContext && this.audioContext.state !== 'closed') {
//       this.audioContext.close();
//       this.audioContext = null;
//     }
    
//     this.statusText = 'Tap to start ultra-fast conversation';
//     this.statusClass = '';
//     this.waveformActive = false;
//     this.isProcessing = false;
//     this.isPlayingAudio = false;
//     this.isSpeaking = false;
//     this.audioChunks = [];
    
//     console.log('✅ Conversation stopped');
//   }

//   // Add message with ID
//   addMessage(role: 'user' | 'assistant', text: string, stream = false): string {
//     const messageId = `msg_${Date.now()}_${Math.random()}`;
//     const message: Message = { id: messageId, role, text, stream };
//     this.conversationHistory.push(message);
//     this.shouldScrollToBottom = true;
//     this.cdr.detectChanges();
//     this.scrollToBottom();
//     return messageId;
//   }

//   // Scroll to bottom
//   private scrollToBottom() {
//     if (this.shouldScrollToBottom) {
//       setTimeout(() => {
//         const conversationArea = document.querySelector('.conversation-area');
//         if (conversationArea) {
//           conversationArea.scrollTo({
//             top: conversationArea.scrollHeight,
//             behavior: 'smooth'
//           });
//         }
//         this.shouldScrollToBottom = false;
//       }, 100);
//     }
//   }
// }
