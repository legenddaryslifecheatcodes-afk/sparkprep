// Royalty-free background music made in code. Every track is generated on the
// server, so there are no music licences to worry about.
import type { MusicId } from '../../shared/types.js';

export const MUSIC_SAMPLE_RATE = 24000;

type Timbre = 'bell' | 'pluck' | 'soft';

interface MusicStyle {
  bpm: number;
  /** Chords as MIDI note lists (root, third, fifth, colour). */
  prog: number[][];
  pattern: number[];
  timbre: Timbre;
  padAmp: number;
  padChordSize: number;
  pluckAmp: number;
  bassAmp: number;
  bassBeat: number;
  drumAmp: number;
  kickBeats: number[];
  snareBeats: number[];
  hatEvery: number;
  hatAmp: number;
  octaveUp: boolean;
}

const STYLES: Record<Exclude<MusicId, 'none'>, MusicStyle> = {
  upbeat: {
    bpm: 116,
    prog: [
      [60, 64, 67, 72],
      [55, 59, 62, 67],
      [57, 60, 64, 69],
      [53, 57, 60, 65],
    ],
    pattern: [0, 1, 2, 3, 2, 1, 2, 3],
    timbre: 'pluck',
    padAmp: 0.08,
    padChordSize: 3,
    pluckAmp: 0.13,
    bassAmp: 0.23,
    bassBeat: 2,
    drumAmp: 1,
    kickBeats: [0, 2],
    snareBeats: [1, 3],
    hatEvery: 2,
    hatAmp: 0.055,
    octaveUp: true,
  },
  playful: {
    bpm: 126,
    prog: [
      [65, 69, 72, 77],
      [60, 64, 67, 72],
      [62, 65, 69, 74],
      [67, 71, 74, 79],
    ],
    pattern: [0, 2, 1, 3, 2, 3, 1, 2],
    timbre: 'bell',
    padAmp: 0.055,
    padChordSize: 3,
    pluckAmp: 0.15,
    bassAmp: 0.2,
    bassBeat: 2,
    drumAmp: 0.85,
    kickBeats: [0, 2],
    snareBeats: [1, 3],
    hatEvery: 2,
    hatAmp: 0.045,
    octaveUp: true,
  },
  adventure: {
    bpm: 104,
    prog: [
      [50, 53, 57, 62],
      [46, 50, 53, 58],
      [48, 52, 55, 60],
      [45, 48, 52, 57],
    ],
    pattern: [0, 1, 2, 3, 1, 2, 3, 2],
    timbre: 'pluck',
    padAmp: 0.11,
    padChordSize: 4,
    pluckAmp: 0.13,
    bassAmp: 0.26,
    bassBeat: 2,
    drumAmp: 1.05,
    kickBeats: [0, 1.5, 2],
    snareBeats: [1, 3],
    hatEvery: 2,
    hatAmp: 0.05,
    octaveUp: true,
  },
  lofi: {
    bpm: 82,
    prog: [
      [53, 57, 60, 64],
      [52, 55, 59, 62],
      [50, 53, 57, 60],
      [48, 52, 55, 59],
    ],
    pattern: [0, 2, 1, 3, 1, 2, 3, 1],
    timbre: 'soft',
    padAmp: 0.13,
    padChordSize: 4,
    pluckAmp: 0.075,
    bassAmp: 0.2,
    bassBeat: 2.5,
    drumAmp: 0.55,
    kickBeats: [0, 2.5],
    snareBeats: [2],
    hatEvery: 4,
    hatAmp: 0.035,
    octaveUp: false,
  },
};

function mtof(midi: number): number {
  return 440 * Math.pow(2, (midi - 69) / 12);
}

function addPad(buf: Float32Array, sr: number, start: number, dur: number, freq: number, amp: number): void {
  const s0 = Math.round(start * sr);
  const len = Math.round(dur * sr);
  for (let n = 0; n < len; n++) {
    const i = s0 + n;
    if (i >= buf.length) break;
    const t = n / sr;
    const attack = Math.min(1, t / 0.32);
    const release = Math.min(1, Math.max(0, (dur - t) / 0.45));
    const env = attack * release;
    const w = 2 * Math.PI * t;
    const tone = Math.sin(w * freq) + 0.28 * Math.sin(w * freq * 2.002 + 0.6) + 0.1 * Math.sin(w * freq * 3.0);
    buf[i] += tone * env * amp;
  }
}

function addPluck(buf: Float32Array, sr: number, start: number, dur: number, freq: number, amp: number, timbre: Timbre): void {
  const s0 = Math.round(start * sr);
  const len = Math.round(dur * sr);
  for (let n = 0; n < len; n++) {
    const i = s0 + n;
    if (i >= buf.length) break;
    const t = n / sr;
    const attack = Math.min(1, t / 0.006);
    const w = 2 * Math.PI * freq * t;
    let tone: number;
    let decay: number;
    if (timbre === 'bell') {
      tone = Math.sin(w) + 0.42 * Math.sin(w * 2.76 + 0.4) + 0.16 * Math.sin(w * 5.4) * Math.exp(-t * 14);
      decay = Math.exp(-t * 5.2);
    } else if (timbre === 'soft') {
      tone = Math.sin(w) + 0.22 * Math.sin(w * 2 + 0.3) + 0.07 * Math.sin(w * 3);
      decay = Math.exp(-t * 4.2);
    } else {
      tone = Math.sin(w) + 0.36 * Math.sin(w * 2 + 0.2) + 0.17 * Math.sin(w * 3) + 0.07 * Math.sin(w * 4);
      decay = Math.exp(-t * 6);
    }
    // Small fade at the very end of the note.
    const tail = Math.min(1, Math.max(0, (dur - t) / 0.03));
    buf[i] += tone * decay * attack * tail * amp;
  }
}

function addBass(buf: Float32Array, sr: number, start: number, dur: number, freq: number, amp: number): void {
  const s0 = Math.round(start * sr);
  const len = Math.round(dur * sr);
  for (let n = 0; n < len; n++) {
    const i = s0 + n;
    if (i >= buf.length) break;
    const t = n / sr;
    const env = Math.min(1, t / 0.012) * Math.exp(-t * 3.4) * Math.min(1, Math.max(0, (dur - t) / 0.04));
    const w = 2 * Math.PI * freq * t;
    buf[i] += (Math.sin(w) + 0.28 * Math.sin(2 * w) + 0.08 * Math.sin(3 * w)) * env * amp;
  }
}

function addKick(buf: Float32Array, sr: number, start: number, amp: number): void {
  const s0 = Math.round(start * sr);
  const len = Math.round(0.19 * sr);
  for (let n = 0; n < len; n++) {
    const i = s0 + n;
    if (i >= buf.length) break;
    const t = n / sr;
    const phase = 2 * Math.PI * (46 * t + ((115 - 46) * (1 - Math.exp(-24 * t))) / 24);
    buf[i] += Math.sin(phase) * Math.exp(-t * 13) * amp;
  }
}

function addSnare(buf: Float32Array, sr: number, start: number, amp: number, seed: number): void {
  const s0 = Math.round(start * sr);
  const len = Math.round(0.14 * sr);
  let state = seed >>> 0;
  for (let n = 0; n < len; n++) {
    const i = s0 + n;
    if (i >= buf.length) break;
    const t = n / sr;
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    const noise = (state / 4294967296) * 2 - 1;
    const env = Math.exp(-t * 30);
    buf[i] += (noise * 0.55 + Math.sin(2 * Math.PI * 185 * t) * 0.4) * env * amp;
  }
}

function addHat(buf: Float32Array, sr: number, start: number, amp: number, seed: number): void {
  const s0 = Math.round(start * sr);
  const len = Math.round(0.055 * sr);
  let state = seed >>> 0;
  let prev = 0;
  for (let n = 0; n < len; n++) {
    const i = s0 + n;
    if (i >= buf.length) break;
    const t = n / sr;
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    const noise = (state / 4294967296) * 2 - 1;
    const high = noise - prev;
    prev = noise;
    buf[i] += high * Math.exp(-t * 75) * amp;
  }
}

/** Creates a complete background track for the selected length. */
export function synthesizeMusic(trackId: MusicId, duration: number, sampleRate = MUSIC_SAMPLE_RATE): Float32Array {
  const total = Math.max(1, Math.round(duration * sampleRate));
  const buf = new Float32Array(total);
  if (trackId === 'none') return buf;
  const style = STYLES[trackId] ?? STYLES.upbeat;
  const beat = 60 / style.bpm;
  const barDuration = beat * 4;
  const bars = Math.ceil(duration / barDuration) + 1;
  let noiseSeed = 987654321;

  for (let bar = 0; bar < bars; bar++) {
    const chord = style.prog[bar % style.prog.length];
    const tBar = bar * barDuration;
    const sectionLift = bar % 4 === 3 ? 1.12 : 1;

    // Warm pad chord.
    for (let i = 0; i < Math.min(style.padChordSize, chord.length); i++) {
      addPad(buf, sampleRate, tBar, barDuration * 0.98, mtof(chord[i]), style.padAmp);
    }
    // Bass on the root.
    addBass(buf, sampleRate, tBar, beat * 0.92, mtof(chord[0] - 12), style.bassAmp);
    if (style.bassBeat && style.bassBeat !== 2) {
      addBass(buf, sampleRate, tBar + beat * style.bassBeat, beat * 0.8, mtof(chord[0] - 12), style.bassAmp * 0.82);
    } else if (style.bassBeat === 2) {
      addBass(buf, sampleRate, tBar + beat * 2, beat * 0.9, mtof(chord[0] - 12), style.bassAmp * 0.88);
    }
    // Bouncing arpeggio.
    for (let step = 0; step < 8; step++) {
      const chordIndex = style.pattern[step % style.pattern.length] % chord.length;
      const octave = style.octaveUp && step >= 4 && bar % 2 === 1 ? 12 : 0;
      const t = tBar + (step * beat) / 2;
      addPluck(buf, sampleRate, t, (beat / 2) * 0.52, mtof(chord[chordIndex] + octave), style.pluckAmp * sectionLift * (step % 2 ? 0.82 : 1), style.timbre);
    }
    // Light percussion.
    for (const kb of style.kickBeats) addKick(buf, sampleRate, tBar + kb * beat, 0.5 * style.drumAmp);
    for (const sb of style.snareBeats) {
      noiseSeed = (Math.imul(noiseSeed, 1103515245) + 12345) >>> 0;
      addSnare(buf, sampleRate, tBar + sb * beat, 0.2 * style.drumAmp, noiseSeed + bar * 31 + sb * 7);
    }
    if (style.hatAmp > 0) {
      const stepBeats = 4 / style.hatEvery;
      for (let h = 0; h < style.hatEvery; h++) {
        noiseSeed = (Math.imul(noiseSeed, 1103515245) + 12345) >>> 0;
        addHat(buf, sampleRate, tBar + h * stepBeats * beat, style.hatAmp * (h % 2 === 0 ? 1 : 0.65), noiseSeed + bar * 17 + h);
      }
    }
  }

  // Fade edges and normalise to a comfortable peak.
  const fadeIn = Math.min(total, Math.round(0.25 * sampleRate));
  const fadeOut = Math.min(total, Math.round(1.1 * sampleRate));
  let peak = 0;
  for (let i = 0; i < total; i++) {
    let v = buf[i];
    if (i < fadeIn) v *= i / fadeIn;
    if (i >= total - fadeOut) v *= (total - 1 - i) / fadeOut;
    buf[i] = v;
    peak = Math.max(peak, Math.abs(v));
  }
  if (peak > 0.0001) {
    const scale = 0.82 / peak;
    for (let i = 0; i < total; i++) buf[i] *= scale;
  }
  return buf;
}
