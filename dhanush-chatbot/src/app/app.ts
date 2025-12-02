import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { AIChatbotComponent } from './aichatbot/aichatbot.component';
import { VoiceModeComponent } from './components/voice-mode/voice-mode.component';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, AIChatbotComponent, VoiceModeComponent],
  template: `
    <div class="app-container">
      <!-- Navigation -->
      <nav class="app-nav">
        <div class="nav-brand">
          <h1>🏥 Dhanush AI</h1>
        </div>
        <div class="nav-buttons">
          <button 
            class="nav-btn" 
            [class.active]="currentMode === 'chat'"
            (click)="setMode('chat')">
            💬 Chat Mode
          </button>
          <button 
            class="nav-btn" 
            [class.active]="currentMode === 'voice'"
            (click)="setMode('voice')">
            🎤 Voice Mode
          </button>
        </div>
      </nav>

      <!-- Content -->
      <div class="app-content">
        <app-aichatbot *ngIf="currentMode === 'chat'"></app-aichatbot>
        <app-voice-mode *ngIf="currentMode === 'voice'"></app-voice-mode>
      </div>
    </div>
  `,
  styles: [`
    .app-container {
      height: 100vh;
      display: flex;
      flex-direction: column;
      background: #f5f5f5;
    }

    .app-nav {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 1rem 2rem;
      background: white;
      box-shadow: 0 2px 10px rgba(0,0,0,0.1);
      z-index: 1000;
    }

    .nav-brand h1 {
      margin: 0;
      font-size: 1.5rem;
      font-weight: 600;
      color: #333;
    }

    .nav-buttons {
      display: flex;
      gap: 1rem;
    }

    .nav-btn {
      padding: 0.75rem 1.5rem;
      border: 2px solid #10a37f;
      background: white;
      color: #10a37f;
      border-radius: 25px;
      cursor: pointer;
      font-weight: 500;
      transition: all 0.3s ease;
      font-size: 0.9rem;
    }

    .nav-btn:hover {
      background: #10a37f;
      color: white;
      transform: translateY(-2px);
      box-shadow: 0 4px 15px rgba(16, 163, 127, 0.3);
    }

    .nav-btn.active {
      background: #10a37f;
      color: white;
      box-shadow: 0 4px 15px rgba(16, 163, 127, 0.3);
    }

    .app-content {
      flex: 1;
      overflow: hidden;
    }

    /* Chat mode styling */
    .app-content app-aichatbot {
      display: block;
      height: 100%;
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      padding: 2rem;
    }

    /* Voice mode styling */
    .app-content app-voice-mode {
      display: block;
      height: 100%;
    }

    @media (max-width: 768px) {
      .app-nav {
        padding: 1rem;
        flex-direction: column;
        gap: 1rem;
      }

      .nav-buttons {
        width: 100%;
        justify-content: center;
      }

      .nav-btn {
        flex: 1;
        max-width: 150px;
      }

      .app-content app-aichatbot {
        padding: 1rem;
      }
    }
  `]
})
export class App {
  title = 'Dhanush AI Healthcare Chatbot';
  currentMode: 'chat' | 'voice' = 'chat';

  setMode(mode: 'chat' | 'voice') {
    this.currentMode = mode;
  }
}
