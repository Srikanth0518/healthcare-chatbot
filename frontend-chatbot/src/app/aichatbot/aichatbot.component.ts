import { Component, ViewChild, ElementRef, OnInit, AfterViewChecked, ChangeDetectorRef } from '@angular/core';
import { BaseComponent } from '../base.component';
import { FormsModule } from '@angular/forms';
import { CommonModule } from '@angular/common';
import { GlobalService } from '../global.service';
import { SimpleVoiceChatComponent } from '../components/simple-voice-chat/simple-voice-chat.component';

interface ChatMessage {
  from: 'user' | 'bot';
  text: string;
  type?: 'text' | 'file';
  filename?: string;
  question?: string;
  isThinking?: boolean;
  isStreaming?: boolean;
}

@Component({
  selector: 'app-aichatbot',
  standalone: true,
  imports: [FormsModule, CommonModule, SimpleVoiceChatComponent],
  templateUrl: './aichatbot.component.html',
  styleUrl: './aichatbot.component.css'
})
export class AIChatbotComponent extends BaseComponent implements OnInit, AfterViewChecked {
  @ViewChild('chatBox') chatBox!: ElementRef;
  @ViewChild('fileInput') fileInput!: ElementRef<HTMLInputElement>;

  API_BASE_URL = 'http://localhost:8000/';

  messages: ChatMessage[] = [
    { from: 'bot', text: "Hello! I'm your healthcare assistant. How can I help you today?" }
  ];
  userInput: string = '';
  isSending = false;

  // Voice
  isRecording = false;
  isPlayingAudio = false;
  mediaRecorder!: MediaRecorder;
  audioChunks: Blob[] = [];
  
  // Continuous conversation mode
  continuousConversationMode = false;
  isProcessingVoice = false;
  mediaStream: MediaStream | null = null;

  // File upload
  selectedFile: File | null = null;
  uploading = false;
  uploadedFile: File | null = null;
  uploadedFileId: string | null = null;
  selectedAction: string | null = null;
  fileModeActive = false; // Show upload area while uploading or before question is sent
  
  // Voice streaming mode
  voiceStreamingMode = false;
  backendConnected = false;
  private shouldScrollToBottom = false;
  
  // Conversation tracking
  conversationId: string = '';
  
  // History sidebar
  showHistory = false;
  loadingHistory = false;
  conversationList: any[] = [];

  constructor(private globalService: GlobalService, private cdr: ChangeDetectorRef) {
    super(globalService);
  }

  ngOnInit(): void {
    this.checkBackendStatus();
    // Generate a unique conversation ID for this session (must start with user_id)
    this.conversationId = `web_user_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    console.log('Conversation ID:', this.conversationId);
    // Load history in background (but don't show sidebar)
    this.loadConversationHistory();
  }

  onTextareaInput(event: any): void {
    const textarea = event.target;
    // Reset height to auto to get the correct scrollHeight
    textarea.style.height = 'auto';
    // Set height based on scrollHeight, with min and max constraints
    const newHeight = Math.min(Math.max(textarea.scrollHeight, 40), 120);
    textarea.style.height = newHeight + 'px';
  }

  ngAfterViewChecked(): void {
    if (this.shouldScrollToBottom) {
      this.scrollToBottom();
      this.shouldScrollToBottom = false;
    }
  }

  async checkBackendStatus() {
    try {
      const response = await fetch(`${this.API_BASE_URL}health`);
      this.backendConnected = response.ok;
    } catch {
      this.backendConnected = false;
    }
  }

  formatMessage(message: string) {
    if (!message) return '';
    
    return message
      .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')  // Bold text
      .replace(/\*(.*?)\*/g, '<em>$1</em>')              // Italic text
      .replace(/### (.*?)(?=\n|$)/g, '<h4>$1</h4>')     // H4 headers
      .replace(/## (.*?)(?=\n|$)/g, '<h3>$1</h3>')      // H3 headers
      .replace(/# (.*?)(?=\n|$)/g, '<h2>$1</h2>')       // H2 headers
      .replace(/\n\n+/g, '<br><br>')                     // Multiple line breaks
      .replace(/\n/g, '<br>')                            // Single line breaks
      .replace(/^- (.*?)(?=<br>|$)/gm, '• $1')          // Bullet points
      .replace(/^\* (.*?)(?=<br>|$)/gm, '• $1')         // Alternative bullet points
      .replace(/(\d+)\. (.*?)(?=<br>|$)/g, '<strong>$1.</strong> $2') // Numbered lists
      .replace(/📄|🆔|📊|📏|⚡|📋|📝|✅|❌|📤|🤖|🔍|💡|⚠️/g, '<span style="font-size: 1.1em;">$&</span>'); // Emojis
  }

  addMessage(from: 'user' | 'bot', text: string, type: 'text' | 'file' = 'text', filename?: string, question?: string) {
    this.messages.push({ from, text, type, filename, question });
    this.messages = [...this.messages]; // Create new array reference to trigger change detection
    this.shouldScrollToBottom = true;
    // Use multiple timeouts to ensure scrolling works with dynamic content
    setTimeout(() => this.scrollToBottom(), 0);
    setTimeout(() => this.scrollToBottom(), 100);
    setTimeout(() => this.scrollToBottom(), 300);
  }

  scrollToBottom() {
    try {
      if (this.chatBox && this.chatBox.nativeElement) {
        const element = this.chatBox.nativeElement;
        element.scrollTop = element.scrollHeight;
        
        // Force smooth scrolling as backup
        element.scrollTo({
          top: element.scrollHeight,
          behavior: 'smooth'
        });
      }
    } catch (error) {
      console.error('Error scrolling to bottom:', error);
    }
  }

  async sendMessage() {
    const message = this.userInput.trim();
    console.log('sendMessage called with:', message);
    console.log('fileModeActive:', this.fileModeActive);
    console.log('Current messages count:', this.messages.length);
    
    if (!message && !this.fileModeActive) {
      console.log('Returning early - no message and not in file mode');
      return;
    }
    
    // Add user message and force change detection
    if (message) {
      console.log('Adding user message:', message);
      this.addMessage('user', message);
      console.log('Messages after adding:', this.messages.length);
      this.cdr.detectChanges(); // Force Angular to update the view
      console.log('Change detection triggered');
      
      // Update history immediately after user message (optimistic update)
      console.log('Updating history optimistically after user message');
      console.log('Conversation ID:', this.conversationId);
      console.log('Show History sidebar:', this.showHistory);
      // Wait a bit for the message to be processed, then update history
      setTimeout(() => {
        this.updateHistoryAfterMessage();
      }, 1500); // Wait 1.5 seconds for backend to process
    }
    
    this.userInput = '';
    this.isSending = true;

    try {
      if (this.fileModeActive && this.uploadedFileId && this.selectedAction) {
        const questionText = message || this.selectedAction;

        // Add file card
        this.addMessage('user', '', 'file', this.uploadedFile?.name, questionText);

        // Hide upload area
        this.fileModeActive = false;
        this.uploadedFile = null;

        // Use CHAT endpoint instead of file query endpoint
        // This way the conversation is saved to history!
        const response = await fetch(`${this.API_BASE_URL}api/chat/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message: questionText,
            user_id: 'web_user',
            chat_type: 'general',
            conversation_id: this.conversationId,
            file_id: this.uploadedFileId  // File context will be added by backend
          })
        });
        const data = await response.json();

        this.addMessage('bot', data.response || data.detail || 'No response.');

        // Auto-update history after file message (always update for file uploads)
        await this.updateHistoryAfterMessage();

        // DON'T clear uploadedFileId - keep it for the conversation
        // this.uploadedFileId = null;
        this.selectedAction = null;

      } else {
        console.log('Sending message:', message);
        console.log('API URL:', `${this.API_BASE_URL}api/chat/`);
        
        // Small delay to let user message render
        await new Promise(resolve => setTimeout(resolve, 100));
        
        // Add thinking indicator (like ChatGPT)
        const thinkingMessage = {
          from: 'bot' as 'bot' | 'user',
          text: '💭 Thinking...',
          type: 'text' as 'text' | 'file',
          isThinking: true
        };
        this.messages.push(thinkingMessage);
        this.messages = [...this.messages]; // Trigger change detection
        this.cdr.detectChanges(); // Force update
        this.shouldScrollToBottom = true;
        
        // Simulate thinking delay (like ChatGPT - 800ms to 1.5s)
        await new Promise(resolve => setTimeout(resolve, 1000));
        
        const response = await fetch(`${this.API_BASE_URL}api/chat/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message,
            user_id: 'web_user',
            chat_type: 'general',
            conversation_id: this.conversationId,
            file_id: this.uploadedFileId || undefined  // Include file_id if available
          })
        });
        
        console.log('Response status:', response.status);
        console.log('Response ok:', response.ok);
        
        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        console.log('Response data:', data);
        console.log('AI Response text:', data.response);
        console.log('AI Response length:', data.response?.length);
        
        // Remove thinking indicator
        const thinkingIndex = this.messages.findIndex(m => m.isThinking);
        if (thinkingIndex !== -1) {
          console.log('Removing thinking indicator');
          this.messages.splice(thinkingIndex, 1);
          this.messages = [...this.messages]; // Trigger change detection
          this.cdr.detectChanges(); // Force update
        }
        
        // Add streaming response
        console.log('Starting streaming response...');
        await this.addStreamingMessage(data.response || 'Sorry, I could not process your request.');
        console.log('Streaming response completed');
        
        // Update history again after AI response to ensure it's current
        console.log('Response completed, updating history with complete conversation');
        await this.updateHistoryAfterMessage();
      }
    } catch (error) {
      console.error('Error in sendMessage:', error);
      
      // CRITICAL FIX: Remove thinking indicator on error
      const thinkingIndex = this.messages.findIndex(m => m.isThinking);
      if (thinkingIndex !== -1) {
        console.log('Removing thinking indicator due to error');
        this.messages.splice(thinkingIndex, 1);
        this.cdr.detectChanges();
      }
      
      this.addMessage('bot', `Error connecting to backend: ${error}`);
    } finally {
      this.isSending = false;
    }
  }

  // File Upload
  onFileSelect(event: any) {
    this.selectedFile = event.target.files[0] || null;
    if (this.selectedFile) this.uploadFile();
  }

  async uploadFile() {
    if (!this.selectedFile) return;

    this.uploading = true;
    this.fileModeActive = true;
    this.uploadedFile = null;
    this.uploadedFileId = null;

    const formData = new FormData();
    formData.append('file', this.selectedFile);
    formData.append('user_id', 'web_user');
    formData.append('auto_format', 'true');  // Enable AI formatting
    formData.append('auto_summarize', 'false');  // Disable summary for now

    try {
      console.log('Uploading file:', this.selectedFile.name);
      const response = await fetch(`${this.API_BASE_URL}api/uploads/file`, { method: 'POST', body: formData });
      
      if (!response.ok) {
        throw new Error(`Upload failed: ${response.status} ${response.statusText}`);
      }
      
      const data = await response.json();
      console.log('Upload response:', data);
      console.log('Extracted text length:', data.extracted_text?.length);
      console.log('First 200 chars of extracted text:', data.extracted_text?.substring(0, 200));
      
      this.uploading = false;

      if (data.file_id) {
        this.uploadedFile = this.selectedFile;
        this.uploadedFileId = data.file_id;
        
        // Display the extracted/formatted text immediately
        if (data.extracted_text) {
          // The extracted_text already contains the AI-formatted content
          const fileMessage = `📄 **File processed:** ${this.selectedFile.name}\n\n${data.extracted_text}`;
          this.addMessage('bot', fileMessage);
          
          // Save file upload to conversation history via chat endpoint
          try {
            await fetch(`${this.API_BASE_URL}api/chat/`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                message: `[Uploaded file: ${this.selectedFile.name}]`,
                user_id: 'web_user',
                chat_type: 'general',
                conversation_id: this.conversationId,
                file_id: data.file_id
              })
            });
            console.log('File upload saved to conversation history');
          } catch (error) {
            console.error('Error saving file upload to history:', error);
          }
          
          // Only show summary if it's different from extracted text and available
          if (data.summary && data.summary !== data.extracted_text) {
            this.addMessage('bot', `📋 **Summary:**\n${data.summary}`);
          }
        } else {
          this.addMessage('bot', `📄 File uploaded: ${this.selectedFile.name}\nYou can now ask questions about it.`);
        }
      } else {
        console.error('File upload response missing file_id:', data);
        this.addMessage('bot', `❌ File upload failed: ${data.detail || data.error || 'File ID not returned from server'}`);
      }
      this.selectedFile = null;
    } catch (error) {
      console.error('Upload error:', error);
      this.uploading = false;
      this.uploadedFile = null;
      this.uploadedFileId = null;
      this.addMessage('bot', `Error uploading file: ${error}`);
    }
  }

  onFileAction(event: any) {
    const action = event.target.value;
    if (!action) return;
    this.selectedAction = action;
  }

  // Health Tips
  async getHealthTips() {
    try {
      const response = await fetch(`${this.API_BASE_URL}api/chat/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: 'Give me daily health tips', user_id: 'web_user', chat_type: 'tips' })
      });
      const data = await response.json();
      this.addMessage('bot', data.response || 'Stay hydrated, exercise, sleep well, and eat balanced meals.');
    } catch {
      this.addMessage('bot', 'Error fetching health tips.');
    }
  }

  // Voice Chat - Continuous Conversation Mode
  async toggleVoiceChat() {
    if (!this.continuousConversationMode) {
      await this.startContinuousConversation();
    } else {
      await this.stopContinuousConversation();
    }
  }

  async startContinuousConversation() {
    try {
      console.log('🎤 Starting continuous conversation mode...');
      
      // Request microphone access
      this.mediaStream = await navigator.mediaDevices.getUserMedia({ 
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
          sampleRate: 48000
        } 
      });
      
      this.continuousConversationMode = true;
      this.addMessage('bot', '🎤 Continuous conversation started! Speak anytime, I\'ll respond and keep listening. Click 🛑 to stop.');
      
      // Start first recording
      await this.startSingleRecording();
      
    } catch (error) {
      console.error('❌ Microphone error:', error);
      this.addMessage('bot', '❌ Error accessing microphone. Please check permissions.');
    }
  }

  async stopContinuousConversation() {
    console.log('🛑 Stopping continuous conversation mode...');
    
    this.continuousConversationMode = false;
    
    // Stop current recording if active
    if (this.mediaRecorder && this.isRecording) {
      this.mediaRecorder.stop();
      this.isRecording = false;
    }
    
    // Stop media stream
    if (this.mediaStream) {
      this.mediaStream.getTracks().forEach(track => track.stop());
      this.mediaStream = null;
    }
    
    this.addMessage('bot', '🛑 Conversation ended. Click 🎤 to start again.');
  }

  async startSingleRecording() {
    console.log('📞 startSingleRecording called');
    console.log('   continuousConversationMode:', this.continuousConversationMode);
    console.log('   mediaStream:', this.mediaStream ? 'Active' : 'Null');
    console.log('   isRecording:', this.isRecording);
    
    if (!this.continuousConversationMode || !this.mediaStream) {
      console.log('⚠️ Cannot start recording - mode or stream not available');
      return;
    }

    try {
      // Check if already recording
      if (this.isRecording) {
        console.log('⚠️ Already recording, skipping...');
        return;
      }

      // Try to use better audio format
      let options: any = { mimeType: 'audio/webm;codecs=opus' };
      if (!MediaRecorder.isTypeSupported(options.mimeType)) {
        options = { mimeType: 'audio/webm' };
      }
      
      console.log('🎙️ Creating new MediaRecorder...');
      this.mediaRecorder = new MediaRecorder(this.mediaStream, options);
      this.audioChunks = [];

      this.mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          this.audioChunks.push(event.data);
        }
      };

      this.mediaRecorder.onstop = async () => {
        console.log('🛑 MediaRecorder stopped');
        if (!this.continuousConversationMode) {
          console.log('   User stopped conversation, not processing');
          return;
        }

        const blob = new Blob(this.audioChunks, { type: this.mediaRecorder.mimeType });
        console.log('📦 Recording chunk:', blob.size, 'bytes');
        
        // Process this recording
        await this.processVoiceInput(blob);
      };

      console.log('▶️ Starting MediaRecorder...');
      this.mediaRecorder.start();
      this.isRecording = true;
      console.log('✅ Recording started successfully');
      
      // Show listening indicator
      if (this.continuousConversationMode) {
        this.addMessage('bot', '👂 Listening...');
      }
      
      // Auto-stop after 5 seconds to process (shorter for more responsive conversation)
      setTimeout(() => {
        if (this.isRecording && this.continuousConversationMode) {
          console.log('⏱️ Auto-stopping recording after 5s');
          this.mediaRecorder.stop();
          this.isRecording = false;
        }
      }, 5000);
      
    } catch (error) {
      console.error('❌ Recording error:', error);
      this.addMessage('bot', '❌ Recording error. Please try again.');
    }
  }

  async startRecording() {
    // Legacy method - kept for compatibility
    await this.startContinuousConversation();
  }

  async stopRecording() {
    // Legacy method - kept for compatibility
    await this.stopContinuousConversation();
  }

  async processVoiceInput(blob: Blob) {
    if (!blob || blob.size === 0) {
      console.log('⚠️ No audio recorded');
      // In continuous mode, just start next recording
      if (this.continuousConversationMode) {
        this.startSingleRecording();
      }
      return;
    }

    this.isProcessingVoice = true;

    const formData = new FormData();
    formData.append('audio_file', blob, 'recording.webm');
    formData.append('action', 'voice_chat');
    formData.append('user_id', 'web_user');
    formData.append('language', 'en');

    try {
      console.log('🎤 Processing voice input with streaming...');
      
      // Use streaming endpoint
      const response = await fetch(`${this.API_BASE_URL}api/voice/process/stream`, { 
        method: 'POST', 
        body: formData 
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const reader = response.body?.getReader();
      const decoder = new TextDecoder();

      if (!reader) {
        throw new Error('No reader available');
      }

      let streamingMessage: ChatMessage | null = null;
      let fullResponse = '';
      let audioData = '';
      let hasTranscription = false;

      while (true) {
        const { done, value } = await reader.read();
        
        if (done) {
          console.log('✅ Stream complete');
          break;
        }

        const chunk = decoder.decode(value, { stream: true });
        const lines = chunk.split('\n');

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.substring(6));
              console.log('📦 Received:', data.type);

              switch (data.type) {
                case 'transcription':
                  // Show what user said
                  hasTranscription = true;
                  this.addMessage('user', `🎤 "${data.text}"`);
                  console.log('📝 Transcription:', data.text);
                  
                  // Update history immediately for first voice message
                  if (this.messages.length <= 3) {
                    console.log('First voice message detected, updating history immediately');
                    await this.updateHistoryAfterMessage();
                  }
                  
                  // Show thinking indicator (like ChatGPT)
                  const thinkingMessage: ChatMessage = {
                    from: 'bot',
                    text: '💭 Thinking...',
                    isThinking: true
                  };
                  this.messages.push(thinkingMessage);
                  this.cdr.detectChanges();
                  this.scrollToBottom();
                  break;

                case 'emotion':
                  // Optional: show emotion detected
                  console.log('😊 Emotion:', data.emotion);
                  break;

                case 'response_chunk':
                  // Remove thinking indicator on first chunk
                  if (!streamingMessage) {
                    // Remove thinking message
                    const thinkingIndex = this.messages.findIndex(m => m.isThinking);
                    if (thinkingIndex !== -1) {
                      this.messages.splice(thinkingIndex, 1);
                    }
                    
                    // Create new streaming message
                    streamingMessage = { 
                      from: 'bot', 
                      text: data.text,
                      isStreaming: true 
                    };
                    this.messages.push(streamingMessage);
                  } else {
                    // Append to existing message
                    streamingMessage.text += data.text;
                  }
                  fullResponse += data.text;
                  
                  // Trigger change detection
                  this.cdr.detectChanges();
                  this.scrollToBottom();
                  break;

                case 'audio':
                  // Store audio data for playback
                  audioData = data.audio_data;
                  console.log('🔊 Audio received');
                  break;

                case 'use_browser_tts':
                  // Use browser TTS instead
                  console.log('🔊 Using browser TTS');
                  await this.speakWithBrowserTTS(data.text);
                  break;

                case 'complete':
                  // Mark streaming as complete
                  if (streamingMessage) {
                    streamingMessage.isStreaming = false;
                  }
                  
                  // Play audio if available (in continuous mode, skip audio to keep conversation flowing)
                  if (audioData && !this.continuousConversationMode) {
                    console.log('🔊 Playing audio response...');
                    try {
                      await this.playAudioFromBase64(audioData);
                    } catch (error) {
                      console.error('Audio playback failed:', error);
                      await this.speakWithBrowserTTS(fullResponse);
                    }
                  } else if (fullResponse && this.continuousConversationMode) {
                    // In continuous mode, use quick browser TTS
                    console.log('🔊 Quick TTS for continuous mode');
                    await this.speakWithBrowserTTS(fullResponse);
                  }
                  
                  console.log('✅ Voice processing complete');
                  
                  // In continuous mode, show ready indicator
                  if (this.continuousConversationMode) {
                    this.addMessage('bot', '🎤 Ready for your next message...');
                  }
                  
                  // Auto-update history after voice message (if not already updated for first message)
                  if (this.messages.length > 4) {
                    await this.updateHistoryAfterMessage();
                  }
                  break;

                case 'error':
                  console.error('❌ Error:', data.message);
                  this.addMessage('bot', `❌ Error: ${data.message}`);
                  break;
              }
            } catch (e) {
              console.error('Error parsing SSE data:', e);
            }
          }
        }
      }

      // If no transcription was received (silence), don't show error in continuous mode
      if (!hasTranscription && this.continuousConversationMode) {
        console.log('⚠️ No speech detected, continuing...');
      }

    } catch (error) {
      console.error('❌ Error processing voice input:', error);
      if (!this.continuousConversationMode) {
        this.addMessage('bot', 'Error processing voice input.');
      }
    } finally {
      this.isProcessingVoice = false;
      
      // AUTO-RESTART: Start next recording automatically in continuous mode
      if (this.continuousConversationMode) {
        console.log('🔄 Auto-restarting recording for continuous conversation...');
        console.log('   continuousConversationMode:', this.continuousConversationMode);
        console.log('   isProcessingVoice:', this.isProcessingVoice);
        console.log('   mediaStream:', this.mediaStream ? 'Active' : 'Null');
        
        setTimeout(() => {
          if (this.continuousConversationMode) {
            console.log('✅ Starting next recording now...');
            this.startSingleRecording();
          } else {
            console.log('⚠️ Continuous mode was disabled, not restarting');
          }
        }, 2000); // 2 second delay to let TTS finish
      } else {
        console.log('⚠️ Not in continuous mode, not auto-restarting');
      }
    }
  }

  async playAudioFromBase64(base64Audio: string) {
    try {
      this.isPlayingAudio = true;
      
      // Convert base64 to blob
      const audioData = atob(base64Audio);
      const arrayBuffer = new ArrayBuffer(audioData.length);
      const uint8Array = new Uint8Array(arrayBuffer);
      
      for (let i = 0; i < audioData.length; i++) {
        uint8Array[i] = audioData.charCodeAt(i);
      }
      
      const audioBlob = new Blob([arrayBuffer], { type: 'audio/mp3' });
      const audioUrl = URL.createObjectURL(audioBlob);
      
      // Create and play audio element
      const audio = new Audio(audioUrl);
      
      audio.onended = () => {
        URL.revokeObjectURL(audioUrl);
        this.isPlayingAudio = false;
        console.log('Audio playback completed');
      };
      
      audio.onerror = (error) => {
        console.error('Audio playback error:', error);
        URL.revokeObjectURL(audioUrl);
        this.isPlayingAudio = false;
        this.addMessage('bot', '❌ Error playing audio response');
      };
      
      await audio.play();
      console.log('Audio started playing');
      
    } catch (error) {
      console.error('Error playing audio:', error);
      this.isPlayingAudio = false;
      this.addMessage('bot', '❌ Error playing audio response');
    }
  }

  // Test TTS function - now uses browser TTS as primary
  async testTextToSpeech() {
    try {
      this.addMessage('bot', '🔊 Testing browser text-to-speech...');
      console.log('Testing browser TTS');
      
      await this.speakWithBrowserTTS('Hello! This is a test of the browser text to speech functionality. It works reliably without requiring external API credits.');
      this.addMessage('bot', '✅ Browser TTS test completed!');
      
    } catch (error) {
      console.error('Browser TTS test error:', error);
      this.addMessage('bot', `❌ Browser TTS test failed: ${error instanceof Error ? error.message : String(error)}`);
    }
  }

  // Test microphone
  async testMicrophone() {
    try {
      this.addMessage('bot', '🎤 Testing microphone... Please say "Hello, this is a test"');
      
      const stream = await navigator.mediaDevices.getUserMedia({ 
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        } 
      });
      
      const audioContext = new AudioContext();
      const source = audioContext.createMediaStreamSource(stream);
      const analyser = audioContext.createAnalyser();
      source.connect(analyser);
      
      const dataArray = new Uint8Array(analyser.frequencyBinCount);
      
      let maxVolume = 0;
      const checkVolume = () => {
        analyser.getByteFrequencyData(dataArray);
        const volume = dataArray.reduce((a, b) => a + b) / dataArray.length;
        maxVolume = Math.max(maxVolume, volume);
      };
      
      const interval = setInterval(checkVolume, 100);
      
      setTimeout(() => {
        clearInterval(interval);
        stream.getTracks().forEach(track => track.stop());
        audioContext.close();
        
        if (maxVolume > 10) {
          this.addMessage('bot', `✅ Microphone working! Volume detected: ${maxVolume.toFixed(0)}/255. You can use voice chat.`);
        } else {
          this.addMessage('bot', `⚠️ Microphone issue! Very low volume: ${maxVolume.toFixed(0)}/255. Please check:\n1. Microphone permissions\n2. Microphone is not muted\n3. Correct microphone selected in browser settings`);
        }
      }, 3000);
      
    } catch (error) {
      this.addMessage('bot', `❌ Microphone test failed: ${error}. Please check browser permissions.`);
    }
  }

  // Streaming message method for ChatGPT-like experience
  async addStreamingMessage(text: string): Promise<void> {
    console.log('addStreamingMessage called with text:', text?.substring(0, 100) + '...');
    
    if (!text || text.trim().length === 0) {
      console.warn('Empty text provided to addStreamingMessage');
      this.addMessage('bot', 'Sorry, I could not generate a response.');
      return;
    }
    
    return new Promise((resolve) => {
      // Add empty bot message
      const streamingMessage = {
        from: 'bot' as const,
        text: '',
        type: 'text' as const,
        isStreaming: true
      };
      
      this.messages.push(streamingMessage);
      this.messages = [...this.messages]; // Trigger change detection
      this.cdr.detectChanges();
      this.shouldScrollToBottom = true;
      
      let index = 0;
      const speed = 25; // milliseconds per character (adjust for speed)
      
      console.log('Starting character-by-character streaming...');
      
      const streamingInterval = setInterval(() => {
        if (index < text.length) {
          streamingMessage.text += text[index];
          index++;
          this.cdr.detectChanges();
          this.scrollToBottom();
        } else {
          // Streaming complete
          console.log('Streaming completed');
          clearInterval(streamingInterval);
          streamingMessage.isStreaming = false;
          this.cdr.detectChanges();
          resolve();
        }
      }, speed);
      
      // Fallback timeout in case something goes wrong
      setTimeout(() => {
        if (streamingMessage.isStreaming) {
          console.warn('Streaming timeout, completing immediately');
          clearInterval(streamingInterval);
          streamingMessage.text = text;
          streamingMessage.isStreaming = false;
          this.cdr.detectChanges();
          resolve();
        }
      }, text.length * speed + 5000); // Give extra 5 seconds
    });
  }

  // Button helpers
  onVoiceChatClick() { this.toggleVoiceChat(); }
  onUploadClick() { if (this.fileInput) this.fileInput.nativeElement.click(); }
  onHealthTipsClick() { this.getHealthTips(); }
  onTestTTSClick() { this.testTextToSpeech(); }
  onTestMicClick() { this.testMicrophone(); }

  // Test formatting function
  testFormatting() {
    const testText = `**Document Analysis Report**
==========================

### Introduction

The following report is based on the extracted text from the document "reportlab (1).pdf".

### Document Processing

* **Page Count**: 1
* **Processing Method**: EasyOCR (image-based)
* **Text Quality**: Minimal extraction

### Key Information

1. **Patient Details**: 26-year-old female
2. **Procedure**: Hemodialysis at JSK Healthcare
3. **Blood Pressure**: 120/80 mmHg (pre and post-dialysis)
4. **URR**: Greater than 65%
5. **Hemoglobin**: 13 g/dl (normal range: 12-15 g/dl)

### Status
⚠️ Report pending verification
💡 Clinicians advised to correlate findings`;

    this.addMessage('bot', testText);
  }

  // Browser TTS function for voice responses
  async speakWithBrowserTTS(text: string): Promise<void> {
    return new Promise((resolve, reject) => {
      try {
        if ('speechSynthesis' in window) {
          const utterance = new SpeechSynthesisUtterance(text);
          utterance.rate = 0.8;
          utterance.pitch = 1;
          utterance.volume = 1;
          
          utterance.onend = () => {
            console.log('Browser TTS completed');
            resolve();
          };
          
          utterance.onerror = (error) => {
            console.error('Browser TTS error:', error);
            reject(error);
          };
          
          speechSynthesis.speak(utterance);
        } else {
          reject(new Error('Browser TTS not supported'));
        }
      } catch (error) {
        reject(error);
      }
    });
  }


  // Keyboard event handler
  onKeyDown(event: KeyboardEvent) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      this.sendMessage();
    }
  }

  // ============ CHAT HISTORY FUNCTIONS ============

  toggleHistory() {
    this.showHistory = !this.showHistory;
    if (this.showHistory) {
      this.loadConversationHistory();
    }
  }

  async updateHistoryAfterMessage() {
    // Always update history when called (since we're calling it strategically)
    console.log('Auto-updating conversation history...');
    console.log('Current showHistory:', this.showHistory);
    console.log('Current messages length:', this.messages.length);
    console.log('Current conversation ID:', this.conversationId);
    
    // Multiple attempts to catch the conversation as soon as it's saved
    for (let attempt = 1; attempt <= 8; attempt++) {
      console.log(`History update attempt ${attempt}/8`);
      
      try {
        await this.loadConversationHistory();
        
        // Check if our conversation appeared in the history
        const currentConvExists = this.conversationList.some(conv => 
          conv.conversation_id === this.conversationId
        );
        
        console.log(`Attempt ${attempt}: Current conversation exists in history:`, currentConvExists);
        console.log(`Attempt ${attempt}: Total conversations in history:`, this.conversationList.length);
        
        if (currentConvExists) {
          console.log('✅ Current conversation found in history!');
          break;
        }
        
        // Wait before next attempt (increasing delay)
        const delay = Math.min(attempt * 500, 2000); // Max 2 seconds
        console.log(`Waiting ${delay}ms before next attempt...`);
        await new Promise(resolve => setTimeout(resolve, delay));
        
      } catch (error) {
        console.error(`History update attempt ${attempt} failed:`, error);
      }
    }
  }

  async loadConversationHistory() {
    this.loadingHistory = true;
    
    try {
      console.log('Fetching conversation history from:', `${this.API_BASE_URL}api/chat/conversations/web_user`);
      
      const response = await fetch(`${this.API_BASE_URL}api/chat/conversations/web_user`);
      
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }
      
      const data = await response.json();
      
      console.log('Conversation history response:', data);
      console.log('Number of conversations:', Object.keys(data.conversations || {}).length);
      
      // Transform conversations into list format
      this.conversationList = [];
      
      if (data.conversations && Object.keys(data.conversations).length > 0) {
        for (const [convId, messages] of Object.entries(data.conversations)) {
          const messageArray = messages as any[];
          
          if (messageArray && messageArray.length > 0) {
            // Get first user message as title
            const firstUserMsg = messageArray.find((m: any) => m.role === 'user');
            const title = firstUserMsg ? 
              (firstUserMsg.content.substring(0, 50) + (firstUserMsg.content.length > 50 ? '...' : '')) : 
              'Untitled Conversation';
            
            // Get last message as preview
            const lastMsg = messageArray[messageArray.length - 1];
            const preview = lastMsg ? 
              (lastMsg.content.substring(0, 60) + (lastMsg.content.length > 60 ? '...' : '')) : 
              '';
            
            // Get date from last message
            const date = lastMsg?.timestamp ? 
              new Date(lastMsg.timestamp).toLocaleDateString() : 
              'Unknown date';
            
            this.conversationList.push({
              conversation_id: convId,
              title: title,
              preview: preview,
              date: date,
              message_count: messageArray.length,
              messages: messageArray,
              isCurrentSession: convId === this.conversationId // Mark current conversation
            });
          }
        }
        
        // Sort by most recent first (based on conversation_id which has timestamp)
        this.conversationList.sort((a, b) => b.conversation_id.localeCompare(a.conversation_id));
      }
      
      console.log('Processed conversation list:', this.conversationList);
      console.log('Setting loadingHistory to false');
      
    } catch (error) {
      console.error('Error loading conversation history:', error);
    } finally {
      this.loadingHistory = false;
      console.log('loadingHistory is now:', this.loadingHistory);
    }
  }

  async loadConversation(convId: string) {
    try {
      console.log('Loading conversation:', convId);
      
      // Find conversation in list
      const conv = this.conversationList.find(c => c.conversation_id === convId);
      
      if (!conv || !conv.messages) {
        console.error('Conversation not found or has no messages');
        return;
      }
      
      // Clear current messages
      this.messages = [
        { from: 'bot', text: "Hello! I'm your healthcare assistant. How can I help you today?" }
      ];
      
      // Load messages from conversation
      for (const msg of conv.messages) {
        const from = msg.role === 'user' ? 'user' : 'bot';
        this.messages.push({
          from: from,
          text: msg.content,
          type: 'text'
        });
      }
      
      // Set conversation ID
      this.conversationId = convId;
      
      // Close history sidebar
      this.showHistory = false;
      
      // Scroll to bottom
      this.shouldScrollToBottom = true;
      
      console.log('Loaded conversation with', this.messages.length, 'messages');
      
    } catch (error) {
      console.error('Error loading conversation:', error);
      this.addMessage('bot', 'Error loading conversation.');
    }
  }

  async deleteConversation(conversationId: string, event: Event) {
    // Prevent triggering conversation load when clicking delete
    event.stopPropagation();
    
    // Confirm deletion
    if (!confirm('Are you sure you want to delete this conversation? This action cannot be undone.')) {
      return;
    }
    
    try {
      console.log('Deleting conversation:', conversationId);
      
      const response = await fetch(`${this.API_BASE_URL}api/chat/conversations/${conversationId}`, {
        method: 'DELETE'
      });
      
      if (response.ok) {
        const result = await response.json();
        console.log('✅ Conversation deleted successfully:', result.message);
        
        // If we deleted the current conversation, reset to new conversation
        if (this.conversationId === conversationId) {
          this.conversationId = `web_user_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
          this.messages = [
            { from: 'bot', text: "Hello! I'm your healthcare assistant. How can I help you today?" }
          ];
          console.log('Reset to new conversation ID:', this.conversationId);
        }
        
        // Refresh history to remove deleted conversation
        await this.loadConversationHistory();
        
        // Show success message briefly
        const tempMessage = { from: 'bot' as const, text: '🗑️ Conversation deleted successfully.', type: 'text' as const };
        this.messages.push(tempMessage);
        this.cdr.detectChanges();
        
        setTimeout(() => {
          // Remove the success message after 3 seconds
          const index = this.messages.indexOf(tempMessage);
          if (index > -1) {
            this.messages.splice(index, 1);
            this.cdr.detectChanges();
          }
        }, 3000);
        
      } else {
        const errorData = await response.json();
        console.error('❌ Failed to delete conversation:', errorData);
        alert('Failed to delete conversation. Please try again.');
      }
    } catch (error) {
      console.error('❌ Error deleting conversation:', error);
      alert('Error deleting conversation. Please try again.');
    }
  }

  startNewChat() {
    // Clear messages
    this.messages = [
      { from: 'bot', text: "Hello! I'm your healthcare assistant. How can I help you today?" }
    ];
    
    // Generate new conversation ID (must start with user_id)
    this.conversationId = `web_user_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    
    // Clear file upload
    this.uploadedFileId = null;
    this.uploadedFile = null;
    this.fileModeActive = false;
    
    // Close history sidebar
    this.showHistory = false;
    
    console.log('Started new chat with ID:', this.conversationId);
  }


}
