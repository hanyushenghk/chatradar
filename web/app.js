import { bindEvents } from './events.js';
import { boot, startPolling } from './sync.js';

bindEvents();
boot();
startPolling();
