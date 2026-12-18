// Voice provider: Deepgram Flux TTS when a key is set, built-in cartoon voice otherwise.
import type { VoiceAccent, VoiceProfile } from '../../shared/types.js';
import { deepgramApiKey } from '../config.js';
import { encodeWav, parseWavInfo } from './wav.js';
import { SYNTH_SAMPLE_RATE, synthesizeCartoonVoice } from './voiceSynth.js';

export interface VoiceSynthesisResult {
  buffer: Buffer;
  provider: 'deepgram' | 'builtin';
}

// Flux English voices grouped by accent and voice character. Each list is
// ordered by tone: bright, warm, calm, bold, silly, mysterious.
const FLUX_VOICES: Record<VoiceAccent, { feminine: string[]; masculine: string[] }> = {
  american: {
    feminine: ['sienna', 'hannah', 'jess', 'bree', 'paige', 'alexis'],
    masculine: ['jordan', 'marcus', 'cole', 'cliff', 'drew', 'clark'],
  },
  british: {
    feminine: ['florence', 'gemma', 'claire', 'harriet', 'steph', 'nasreen'],
    masculine: ['sean', 'colin', 'jack', 'warren', 'kit', 'rufus'],
  },
  australian: {
    feminine: ['tegan', 'tegan', 'sharon', 'sharon', 'tegan', 'sharon'],
    masculine: ['ross', 'ross', 'ross', 'ross', 'ross', 'ross'],
  },
  irish: {
    feminine: ['maeve', 'maeve', 'maeve', 'maeve', 'maeve', 'maeve'],
    masculine: ['conor', 'conor', 'conor', 'conor', 'conor', 'conor'],
  },
  indian: {
    feminine: ['priya', 'meena', 'harpreet', 'riya', 'nandini', 'smriti'],
    masculine: ['rohan', 'deepak', 'naveen', 'sandip', 'rajesh', 'rohan'],
  },
};

const TONE_INDEX: Record<VoiceProfile['tone'], number> = {
  bright: 0,
  warm: 1,
  calm: 2,
  bold: 3,
  silly: 4,
  mysterious: 5,
};

/** Picks the Flux voice name for a character voice profile. */
export function deepgramVoiceName(voice: VoiceProfile): string {
  const accent = FLUX_VOICES[voice.accent] ?? FLUX_VOICES.american;
  const tone = TONE_INDEX[voice.tone] ?? 0;
  if (voice.gender === 'masculine') {
    return accent.masculine[tone % accent.masculine.length];
  }
  if (voice.gender === 'neutral') {
    // Balanced voices alternate between the two pools, picked by tone.
    return tone % 2 === 0
      ? accent.masculine[Math.min(5, tone + 1)]
      : accent.feminine[Math.min(5, tone + 1)];
  }
  return accent.feminine[tone % accent.feminine.length];
}

export async function callDeepgram(text: string, voice: VoiceProfile): Promise<Buffer> {
  const voiceName = deepgramVoiceName(voice);
  const url = `https://api.deepgram.com/v2/speak?model=flux-${voiceName}-en&encoding=linear16&container=wav&sample_rate=24000`;
  const response = await fetch(url, {
    method: 'POST',
    headers: {
      Authorization: `Token ${deepgramApiKey()}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ text }),
    signal: AbortSignal.timeout(25000),
  });
  if (!response.ok) {
    const detail = (await response.text().catch(() => '')).slice(0, 200);
    throw new Error(`Deepgram returned ${response.status}: ${detail}`);
  }
  const data = Buffer.from(await response.arrayBuffer());
  if (data.length < 100) throw new Error('Deepgram returned empty audio.');
  return data;
}

export function synthesizeBuiltinVoice(text: string, voice: VoiceProfile): VoiceSynthesisResult {
  const samples = synthesizeCartoonVoice(text, voice, SYNTH_SAMPLE_RATE);
  return { buffer: encodeWav(samples, SYNTH_SAMPLE_RATE), provider: 'builtin' };
}

/**
 * Makes speech for one line. Tries Deepgram Flux first when configured, then
 * falls back to the built-in cartoon voice so a render never fails on a voice.
 */
export async function synthesizeVoiceWav(
  text: string,
  voice: VoiceProfile,
  options: { forceBuiltin?: boolean } = {},
): Promise<VoiceSynthesisResult> {
  const clean = text.trim();
  if (!clean) throw new Error('Cannot make a voice for an empty line.');
  if (!options.forceBuiltin && deepgramApiKey()) {
    try {
      const buffer = await callDeepgram(clean, voice);
      const info = parseWavInfo(buffer);
      if (info.duration > 0.15) return { buffer, provider: 'deepgram' };
      throw new Error('Deepgram returned audio that is too short.');
    } catch (error) {
      console.warn(`[voice] Deepgram voice failed, using built-in voice: ${(error as Error).message}`);
    }
  }
  return synthesizeBuiltinVoice(clean, voice);
}
