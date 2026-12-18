// Turns a script into a timed timeline. The preview and the final 1080p render use
// the same function, so what you see is what gets exported.
import type {
  BackgroundId,
  Character,
  MusicId,
  StoryLine,
  StoryScript,
  Timeline,
  TimelineLine,
  TimelineScene,
  VideoDuration,
  AspectRatio,
} from './types.js';
import { aspectDimensions, voiceSyllableRate } from './characterOptions.js';

export const FPS = 30;
/** Duration of the branded Legenddary intro in seconds. */
export const INTRO_DURATION = 1.5;

const LEAD = 0.34;
const BETWEEN = 0.22;
const TAIL = 0.5;

export interface TimelineInput {
  title: string;
  script: StoryScript;
  characters: Character[];
  aspect: AspectRatio;
  duration: VideoDuration;
  backgroundId: BackgroundId;
  musicId: MusicId;
  captions: boolean;
  /** Real or estimated audio length for each line id, in seconds. */
  lineDurations?: Record<string, number>;
  fps?: number;
}

/** Rough syllable count for speech timing. Good enough for previews and for budget checks. */
export function estimateSyllables(text: string): number {
  const words = text.toLowerCase().match(/[a-z0-9']+/g) ?? [];
  let syllables = 0;
  for (const word of words) {
    const groups = word.replace(/e$/, '').match(/[aeiouy]+/g);
    let n = groups ? groups.length : 1;
    if (/\d/.test(word)) n = Math.max(1, String(word).replace(/\D/g, '').length);
    syllables += Math.min(6, Math.max(1, n));
  }
  return Math.max(1, syllables);
}

export function estimateLineDuration(text: string, voice: Character['voice']): number {
  const syllables = estimateSyllables(text);
  const words = text.trim().split(/\s+/).filter(Boolean).length || 1;
  const rate = voiceSyllableRate(voice);
  const pauses = (text.match(/[,;:]/g)?.length ?? 0) * 0.09 + (text.match(/[.!?…]/g)?.length ?? 0) * 0.14;
  const dur = 0.2 + syllables / rate + pauses;
  // Keep extremely short lines from flashing by too quickly.
  return Math.max(0.75, Math.min(14, dur + Math.min(0.25, words * 0.01)));
}

export function buildEstimatedTimeline(input: Omit<TimelineInput, 'lineDurations'>): Timeline {
  const byId = new Map(input.characters.map((c) => [c.id, c]));
  const lineDurations: Record<string, number> = {};
  for (const scene of input.script.scenes) {
    for (const line of scene.lines) {
      const char = byId.get(line.speakerId) ?? input.characters[0];
      lineDurations[line.id] = estimateLineDuration(line.text, char.voice);
    }
  }
  return buildTimeline({ ...input, lineDurations });
}

/**
 * Builds the final timeline. Each scene gets a share of the available time.
 * If the voices need more time than selected, `tempo` is raised and every line is
 * shortened by that factor (the render worker applies the same tempo to the audio).
 */
export function buildTimeline(input: TimelineInput): Timeline {
  const { script, characters, aspect, duration, backgroundId, musicId, captions } = input;
  const fps = input.fps ?? FPS;
  const dims = aspectDimensions(aspect);
  const introDuration = INTRO_DURATION;
  const available = duration - introDuration;
  const byId = new Map(characters.map((c) => [c.id, c]));
  const fallback = characters[0];
  if (!fallback) throw new Error('A timeline needs at least one character.');

  const rawScenes = script.scenes
    .map((scene) => ({ ...scene, lines: scene.lines.filter((l) => l.text.trim()) }))
    .filter((scene) => scene.lines.length > 0);
  if (!rawScenes.length) throw new Error('A timeline needs at least one line of dialogue.');

  const durationsById = new Map<string, number>();
  for (const scene of rawScenes) {
    for (const line of scene.lines) {
      const raw =
        input.lineDurations?.[line.id] ??
        estimateLineDuration(line.text, (byId.get(line.speakerId) ?? fallback).voice);
      durationsById.set(line.id, Math.max(0.35, raw));
    }
  }

  const gapTotalFor = (n: number) => LEAD + Math.max(0, n - 1) * BETWEEN + TAIL;

  let speechTotalAll = 0;
  let gapsTotalAll = 0;
  for (const scene of rawScenes) {
    gapsTotalAll += gapTotalFor(scene.lines.length);
    for (const line of scene.lines) speechTotalAll += durationsById.get(line.id) ?? 1;
  }
  const rawTotal = speechTotalAll + gapsTotalAll;

  // If the speech is longer than the video, speed it up so it fits. Gaps keep their
  // normal length unless there are so many scenes that the gaps alone would not fit;
  // then the gaps are tightened too.
  let gapScale = 1;
  let tempo = 1;
  if (rawTotal > available) {
    let gapBudget = gapsTotalAll;
    if (gapBudget > available * 0.5) {
      gapBudget = available * 0.5;
      gapScale = gapsTotalAll > 0 ? gapBudget / gapsTotalAll : 1;
    }
    tempo = speechTotalAll / Math.max(0.25, available - gapBudget);
    if (tempo < 1) tempo = 1;
  }
  const lead = LEAD * gapScale;
  const between = BETWEEN * gapScale;
  const tail = TAIL * gapScale;
  const gapTotalForScaled = (n: number) => lead + Math.max(0, n - 1) * between + tail;

  const weights = rawScenes.map((scene) => {
    let w = gapTotalForScaled(scene.lines.length);
    for (const line of scene.lines) w += (durationsById.get(line.id) ?? 1) / tempo;
    return w;
  });
  const weightTotal = weights.reduce((a, b) => a + b, 0);
  const stretch = available / weightTotal; // >= 1; spreads leftover time across scenes

  const scenes: TimelineScene[] = [];
  let cursor = introDuration;
  let lineCounter = 0;

  rawScenes.forEach((scene, sceneIndex) => {
    const n = scene.lines.length;
    const sceneDuration = weights[sceneIndex] * stretch;
    const sceneStart = cursor;
    const sceneEnd = sceneIndex === rawScenes.length - 1 ? duration : sceneStart + sceneDuration;
    const scaledDurations = scene.lines.map((l) => (durationsById.get(l.id) ?? 1) / tempo);
    const speechTotal = scaledDurations.reduce((a, b) => a + b, 0);
    const baseGaps = gapTotalForScaled(n);
    const extra = Math.max(0, sceneDuration - speechTotal - baseGaps);
    const extraPerGap = extra / (n + 1);

    const lines: TimelineLine[] = [];
    let t = sceneStart + lead + extraPerGap;
    scene.lines.forEach((line, i) => {
      const dur = scaledDurations[i];
      const char = byId.get(line.speakerId) ?? fallback;
      lines.push({
        id: line.id,
        sceneIndex,
        speakerId: char.id,
        text: line.text.trim(),
        start: Number(t.toFixed(4)),
        end: Number((t + dur).toFixed(4)),
        emotion: line.emotion,
        gesture: line.gesture,
      });
      lineCounter += 1;
      t += dur;
      if (i < n - 1) t += between + extraPerGap;
    });

    scenes.push({
      index: sceneIndex,
      start: Number(sceneStart.toFixed(4)),
      end: Number(sceneEnd.toFixed(4)),
      background: backgroundId,
      summary: scene.summary,
      lines,
    });
    cursor = sceneEnd;
  });

  return {
    title: input.title || script.title || 'My Cartoon Story',
    duration,
    introDuration,
    fps,
    aspect,
    width: dims.width,
    height: dims.height,
    musicId,
    captions,
    scenes,
    characters,
    tempo,
  };
}

export function getSceneAt(timeline: Timeline, time: number): TimelineScene {
  const t = Math.max(timeline.introDuration, Math.min(timeline.duration - 0.0001, time));
  for (let i = timeline.scenes.length - 1; i >= 0; i--) {
    if (t >= timeline.scenes[i].start) return timeline.scenes[i];
  }
  return timeline.scenes[0];
}

export function getActiveLine(timeline: Timeline, time: number): TimelineLine | null {
  if (time < timeline.introDuration) return null;
  for (const scene of timeline.scenes) {
    for (const line of scene.lines) {
      if (time >= line.start && time < line.end) return line;
    }
  }
  return null;
}

/** Splits a line into readable caption chunks for portrait or landscape screens. */
export function splitCaption(text: string, aspect: AspectRatio): string[] {
  const maxChars = aspect === '9:16' ? 46 : 92;
  const clean = text.replace(/\s+/g, ' ').trim();
  if (clean.length <= maxChars) return [clean];
  const words = clean.split(' ');
  const chunks: string[] = [];
  let current = '';
  for (const word of words) {
    if (!current.length) {
      current = word;
    } else if (current.length + 1 + word.length <= maxChars) {
      current += ` ${word}`;
    } else {
      chunks.push(current);
      current = word;
    }
  }
  if (current) chunks.push(current);
  // Balance two very uneven chunks (e.g. 90 chars then 4 chars) by moving a word.
  if (chunks.length === 2 && chunks[0].length > maxChars * 0.78) {
    const w0 = chunks[0].split(' ');
    const w1 = chunks[1].split(' ');
    while (w0.length > 2 && chunks[0].length - w0[w0.length - 1].length - 1 > maxChars * 0.55) {
      const moved = w0.pop();
      if (!moved) break;
      if (chunks[1].length + 1 + moved.length > maxChars + 12) {
        w0.push(moved);
        break;
      }
      w1.unshift(moved);
      chunks[0] = w0.join(' ');
      chunks[1] = w1.join(' ');
    }
  }
  return chunks;
}

export interface ActiveCaption {
  speakerId: string;
  speakerName: string;
  text: string;
  line: TimelineLine;
  chunkIndex: number;
  chunkCount: number;
}

export function getActiveCaption(timeline: Timeline, time: number): ActiveCaption | null {
  const line = getActiveLine(timeline, time);
  if (!line) return null;
  const speaker = timeline.characters.find((c) => c.id === line.speakerId) ?? timeline.characters[0];
  const chunks = splitCaption(line.text, timeline.aspect);
  const span = Math.max(0.001, line.end - line.start);
  const progress = Math.max(0, Math.min(0.9999, (time - line.start) / span));
  const chunkIndex = Math.min(chunks.length - 1, Math.floor(progress * chunks.length));
  return {
    speakerId: speaker.id,
    speakerName: speaker.name,
    text: chunks[chunkIndex],
    line,
    chunkIndex,
    chunkCount: chunks.length,
  };
}

/** Deterministic pseudo-random number in [0, 1) from a string seed. */
export function seeded(seed: string): number {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) % 100000) / 100000;
}

// Re-export for callers that only need line-level helpers.
export function lineWordCount(line: StoryLine): number {
  return line.text.trim().split(/\s+/).filter(Boolean).length;
}
