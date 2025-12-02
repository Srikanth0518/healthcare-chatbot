import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';

@Component({
  selector: 'app-voice-chat-test',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="test-container">
      <h3>🎤 Voice Chat Test Component</h3>
      <p>This is a simplified test component to verify Angular compilation.</p>
      
      <div *ngIf="testData && getTestKeys().length > 0">
        <p>Test data available with {{ getTestKeys().length }} items</p>
        <ul>
          <li *ngFor="let item of getTestOptions()" [attr.data-code]="item.code">
            {{ item.name }}
          </li>
        </ul>
      </div>
      
      <button (click)="testFunction()">Test Button</button>
      <p *ngIf="testMessage">{{ testMessage }}</p>
    </div>
  `,
  styles: [`
    .test-container {
      padding: 20px;
      border: 1px solid #ccc;
      border-radius: 8px;
      margin: 20px;
    }
    
    button {
      padding: 10px 20px;
      background: #007bff;
      color: white;
      border: none;
      border-radius: 4px;
      cursor: pointer;
    }
    
    button:hover {
      background: #0056b3;
    }
  `]
})
export class VoiceChatTestComponent {
  testData = {
    'en': { name: 'English' },
    'es': { name: 'Spanish' },
    'fr': { name: 'French' }
  };
  
  testMessage = '';

  getTestKeys(): string[] {
    return Object.keys(this.testData);
  }

  getTestOptions(): Array<{code: string, name: string}> {
    return Object.entries(this.testData).map(([code, info]) => ({
      code,
      name: info.name || code.toUpperCase()
    }));
  }

  testFunction(): void {
    this.testMessage = `Test successful! Found ${this.getTestKeys().length} items.`;
  }
}
