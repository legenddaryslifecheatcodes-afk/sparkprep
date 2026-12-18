// Built-in cartoon voice synthesizer. It makes friendly "babble" speech from
// formant tones, so every character has a voice even without an API key.
import type { VoiceProfile } from '../../shared/types.js';
import { voiceSyllableRate } from '../../shared/characterOptions.js';

export const SYNTH_SAMPLE_RATE = 24000;

const VOWELS: Record<string, [number, number, number]> = {
  a: [800, 1250, 2500],
  e: [520, 1900, 2550],
  i: [320, 2300, 3000],
  o: [520, 950, 2450],
  u: [360, 850, 2400],
  y: [320, 2100, 2900],
};

const GENDER_BASE: Record<VoiceProfile['gender'], number> = { feminine: 226, masculine: 128, neutral: 170 };
const AGE_FACTOR: Record<VoiceProfile['age'], number> = { child: 1.32, teen: 1.12, adult: 1, senior: 0.92 };
const TONE: Record<VoiceProfile['tone'], { pitch: number; contour: number; vibrato: number }> = {
  bright: { pitch: 1.1, contour: 0.1, vibrato: 0.006 },
  warm: { pitch: 1.0, contour: -0.02, vibrato: 0.005 },
  calm: { pitch: 0.92, contour: -0.08, vibrato: 0.003 },
  bold: { pitch: 0.95, contour: -0.05, vibrato: 0.004 },
  silly: { pitch: 1.17, contour: 0.16, vibrato: 0.022 },
  mysterious: { pitch: 0.86, contour: -0.12, vibrato: 0.006 },
};
const ACCENT: Record<VoiceProfile['accent'], { f1: number; f2: number }> = {
  american: { f1: 1, f2: 1 },
  british: { f1: 1.02, f2: 1.05 },
  australian: { f1: 0.97, f2: 1.02 },
  irish: { f1: 1.0, f2: 0.97 },
  indian: { f1: 1.03, f2: 1.06 },
};

function hash(text: string, salt = 0): number {
  let h = (2166136261 ^ Math.imul(salt + 1, 2654435761)) >>> 0;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0) / 4294967296;
}

export interface Syllable {
  vowel: string;
  leadingConsonants: number;
}

/** Splits a word into rough spoken syllables (enough for cartoon speech rhythm). */
export function splitSyllables(word: string): Syllable[] {
  const w = word.toLowerCase().replace(/[^a-z]/g, '');
  if (!w) return [{ vowel: 'a', leadingConsonants: 0 }];
  const out: Syllable[] = [];
  const re = /[aeiouy]+/g;
  let match: RegExpExecArray | null;
  let previousEnd = 0;
  while ((match = re.exec(w))) {
    const atEnd = match.index + match[0].length === w.length;
    const silentE = atEnd && match[0] === 'e' && out.length > 0 && w.length > 2 && !/[td]le$/.test(w);
    if (silentE) break;
    out.push({ vowel: match[0][0], leadingConsonants: Math.max(0, match.index - previousEnd) });
    previousEnd = match.index + match[0].length;
  }
  if (!out.length) {
    const first = w[0];
    out.push({ vowel: VOWELS[first] ? first : first === 'y' ? 'i' : 'a', leadingConsonants: Math.min(2, Math.max(0, w.length - 1)) });
  }
  return out.slice(0, 6);
}

function silence(seconds: number, sampleRate: number): Float32Array {
  return new Float32Array(Math.max(1, Math.round(seconds * sampleRate)));
}

function synthSyllable(
  vowelKey: string,
  consDur: number,
  vowelDur: number,
  baseF0: number,
  contour: number,
  vibrato: number,
  accent: { f1: number; f2: number },
  seed: number,
  sampleRate: number,
): Float32Array {
  const [f1Raw, f2Raw, f3Raw] = VOWELS[vowelKey] ?? VOWELS.a;
  const f1 = f1Raw * accent.f1;
  const f2 = f2Raw * accent.f2;
  const total = Math.max(64, Math.round((consDur + vowelDur) * sampleRate));
  const consSamples = Math.min(total - 32, Math.round(consDur * sampleRate));
  const vowelSamples = Math.max(1, total - consSamples);
  const out = new Float32Array(total);
  let phase = 0;
  let noiseState = seed;
  const nextNoise = () => {
    noiseState = (Math.imul(noiseState, 1664525) + 1013904223) >>> 0;
    return (noiseState / 4294967296) * 2 - 1;
  };

  for (let n = 0; n < total; n++) {
    let sample = 0;
    if (n < consSamples) {
      // Soft consonant burst at the start of the syllable.
      const t = n / sampleRate;
      const env = Math.pow(1 - n / consSamples, 1.4);
      const burst = nextNoise() * 0.5 + nextNoise() * 0.5;
      sample = burst * env * 0.1 * Math.sin(Math.PI * Math.min(1, t / Math.max(0.001, consDur)));
    } else {
      const t = (n - consSamples) / sampleRate;
      const u = Math.min(1, Math.max(0, (n - consSamples) / vowelSamples));
      const f0 = baseF0 * (1 + contour * u) * (1 + vibrato * Math.sin(2 * Math.PI * 5.6 * t + seed * 0.01));
      phase += (2 * Math.PI * f0) / sampleRate;
      let voiced = 0;
      for (let k = 1; k <= 16; k++) {
        const fk = k * f0;
        const gain =
          (1 / Math.pow(k, 1.05)) *
          (0.12 +
            1.5 * Math.exp(-0.5 * Math.pow((fk - f1) / 170, 2)) +
            1.05 * Math.exp(-0.5 * Math.pow((fk - f2) / 230, 2)) +
            0.32 * Math.exp(-0.5 * Math.pow((fk - f3Raw) / 320, 2)));
        voiced += gain * Math.sin(k * phase);
      }
      const attack = Math.min(1, t / 0.014);
      const release = Math.min(1, Math.max(0, (vowelDur - t) / 0.03));
      const env = Math.max(0, attack * release);
      sample = (voiced * 0.2 + nextNoise() * 0.007) * env;
    }
    out[n] = sample;
  }

  // Normalise each syllable to a comfortable peak.
  let peak = 0;
  for (let i = 0; i < out.length; i++) peak = Math.max(peak, Math.abs(out[i]));
  if (peak > 0.0001) {
    const scale = 0.55 / peak;
    for (let i = 0; i < out.length; i++) out[i] *= scale;
  }
  return out;
}

/** Creates a complete mono voice clip for a line of text. */
export function synthesizeCartoonVoice(text: string, voice: VoiceProfile, sampleRate = SYNTH_SAMPLE_RATE): Float32Array {
  const clean = text.replace(/\s+/g, ' ').trim();
  const tokens = clean.match(/[A-Za-z0-9']+|[.,!?;:…—]/g) ?? ['hello'];
  const rate = voiceSyllableRate(voice);
  const basePitch = GENDER_BASE[voice.gender] * AGE_FACTOR[voice.age] * TONE[voice.tone].pitch;
  const tone = TONE[voice.tone];
  const accent = ACCENT[voice.accent];
  const pieces: Float32Array[] = [silence(0.03, sampleRate)];
  let pendingPause = 0;
  let syllableIndex = 0;

  for (const token of tokens) {
    if (/^[.,!?;:…—]$/.test(token)) {
      const strong = /[.!?…]/.test(token);
      pendingPause += strong ? 0.15 : 0.065;
      continue;
    }
    if (pendingPause > 0) {
      pieces.push(silence(pendingPause, sampleRate));
      pendingPause = 0;
    }
    const syllables = splitSyllables(token);
    for (let i = 0; i < syllables.length; i++) {
      const syl = syllables[i];
      const jitter = hash(token, i + 3);
      const dur = (1 / rate) * (0.86 + 0.32 * jitter);
      const consDur = Math.min(0.062, syl.leadingConsonants * 0.011 + (hash(token, i + 11) > 0.7 ? 0.012 : 0));
      const vowelDur = Math.max(0.075, dur - consDur);
      const sylContour = tone.contour + (hash(token, syllableIndex + 17) - 0.5) * 0.05;
      const f0 = basePitch * (1 + (hash(token, 7) - 0.5) * 0.07) * (i === syllables.length - 1 && /[.?!]$/.test(token) ? 0.97 : 1);
      pieces.push(
        synthSyllable(
          syl.vowel,
          consDur,
          vowelDur,
          f0,
          sylContour,
          tone.vibrato,
          accent,
          Math.floor(hash(token, syllableIndex + 29) * 1e9),
          sampleRate,
        ),
      );
      syllableIndex += 1;
    }
    // Digits read as one short sound each.
    if (/^\d+$/.test(token)) {
      pendingPause += 0.02;
    }
    pieces.push(silence(0.028, sampleRate));
  }
  pieces.push(silence(0.1 + pendingPause, sampleRate));

  let total = 0;
  for (const p of pieces) total += p.length;
  const out = new Float32Array(total);
  let offset = 0;
  for (const p of pieces) {
    out.set(p, offset);
    offset += p.length;
  }

  // Gentle edge fades avoid clicks.
  const fadeIn = Math.min(80, Math.floor(total / 4));
  const fadeOut = Math.min(240, Math.floor(total / 4));
  for (let i = 0; i < fadeIn; i++) out[i] *= i / fadeIn;
  for (let i = 0; i < fadeOut; i++) out[total - 1 - i] *= i / fadeOut;
  return out;
}
