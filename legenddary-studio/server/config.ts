import fs from 'node:fs';
import path from 'node:path';
import ffmpegStatic from 'ffmpeg-static';
import type { FeatureFlags } from '../shared/types.js';

export const ROOT_DIR = process.cwd();
export const DATA_DIR = path.resolve(ROOT_DIR, process.env.DATA_DIR || 'data');
export const MEDIA_DIR = path.join(DATA_DIR, 'media');
export const TMP_DIR = path.join(DATA_DIR, 'tmp');
export const DB_PATH = path.join(DATA_DIR, 'studio.db');

export const PORT = Number(process.env.PORT || 3001);
export const COOKIE_SECURE = /^(1|true|yes)$/i.test(process.env.COOKIE_SECURE || '');
export const FFMPEG_PATH = ffmpegStatic || 'ffmpeg';

export const AI_MODEL = process.env.GOOGLE_MODEL || 'gemini-2.5-flash';

export function googleApiKey(): string {
  return (process.env.GOOGLE_GENERATIVE_AI_API_KEY || process.env.GOOGLE_API_KEY || '').trim();
}

export function deepgramApiKey(): string {
  return (process.env.DEEPGRAM_API_KEY || process.env.deepend_api_key || '').trim();
}

export function ensureDataDirs(): void {
  for (const dir of [DATA_DIR, MEDIA_DIR, TMP_DIR]) {
    fs.mkdirSync(dir, { recursive: true });
  }
}

export function getFeatures(): FeatureFlags {
  const natural = Boolean(deepgramApiKey());
  return {
    aiScripts: Boolean(googleApiKey()),
    naturalVoices: natural,
    scriptModel: AI_MODEL,
    voiceProvider: natural ? 'deepgram-flux' : 'builtin-cartoon',
  };
}
