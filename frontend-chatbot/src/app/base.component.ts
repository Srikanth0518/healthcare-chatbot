import { Component } from '@angular/core';
import { GlobalService } from './global.service';

@Component({
  template: ''
})
export class BaseComponent {
  constructor(public glblSvc: GlobalService) {}
}
