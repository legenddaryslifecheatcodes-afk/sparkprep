import { deepgramApiKey } from '../config.js';

export function hasDeepgramKey(): boolean {
  return Boolean(deepgramApiKey());
}
