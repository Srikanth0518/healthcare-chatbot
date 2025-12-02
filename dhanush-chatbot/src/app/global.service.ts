import { Injectable } from '@angular/core';

@Injectable({
  providedIn: 'root'
})
export class GlobalService {
  // Global configuration and shared state
  private apiBaseUrl = 'http://localhost:8000';
  
  constructor() { }

  getApiBaseUrl(): string {
    return this.apiBaseUrl;
  }

  setApiBaseUrl(url: string): void {
    this.apiBaseUrl = url;
  }

  // Add any other global methods or properties needed
  showNotification(message: string, type: 'success' | 'error' | 'info' = 'info'): void {
    console.log(`[${type.toUpperCase()}] ${message}`);
    // You can implement toast notifications here if needed
  }
}
