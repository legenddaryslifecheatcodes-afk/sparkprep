// Full-frame timeline renderer. Used for the live browser preview and the 1080p export.
import type { Character, Emotion, Gesture, Timeline, TimelineLine, TimelineScene } from '../types.js';
import { clamp, easeInOut, hash01 } from './draw.js';
import { drawBackground } from './backgrounds.js';
import { drawCharacter } from './character.js';
import { NOMINAL_CHARACTER_HEIGHT } from './rig.js';
import { drawCaptionBar, drawIntroCard, drawVignette, drawWatermark } from './brand.js';
import { estimateSyllables, getActiveCaption, getActiveLine, getSceneAt } from '../timeline.js';

interface Spot {
  x: number;
  y: number;
  scale: number;
}

const SCENE_TRANSITION = 0.42;

/** Character placement for 1–4 characters in landscape or portrait. */
export function computeSpots(count: number, w: number, h: number): Spot[] {
  const portrait = h > w;
  const n = Math.max(1, count);
  if (portrait) {
    const feet = h * 0.775;
    if (n === 1) return [{ x: w * 0.5, y: feet, scale: (h * 0.45) / NOMINAL_CHARACTER_HEIGHT }];
    if (n === 2) {
      const scale = (h * 0.38) / NOMINAL_CHARACTER_HEIGHT;
      return [
        { x: w * 0.28, y: feet, scale },
        { x: w * 0.72, y: feet, scale },
      ];
    }
    if (n === 3) {
      const scale = (h * 0.33) / NOMINAL_CHARACTER_HEIGHT;
      return [
        { x: w * 0.2, y: feet, scale },
        { x: w * 0.5, y: feet + h * 0.004, scale: scale * 1.02 },
        { x: w * 0.8, y: feet, scale },
      ];
    }
    const scale = (h * 0.3) / NOMINAL_CHARACTER_HEIGHT;
    return [
      { x: w * 0.24, y: h * 0.62, scale },
      { x: w * 0.76, y: h * 0.62, scale },
      { x: w * 0.32, y: h * 0.782, scale: scale * 1.02 },
      { x: w * 0.68, y: h * 0.782, scale: scale * 1.02 },
    ];
  }

  const feet = h * 0.845;
  const heightFrac = n === 1 ? 0.62 : n === 2 ? 0.58 : n === 3 ? 0.53 : 0.48;
  const scale = (h * heightFrac) / NOMINAL_CHARACTER_HEIGHT;
  const xs: Record<number, number[]> = {
    1: [0.5],
    2: [0.33, 0.67],
    3: [0.22, 0.5, 0.78],
    4: [0.16, 0.39, 0.61, 0.84],
  };
  const list = xs[n] ?? xs[4];
  return list.map((fx) => ({ x: w * fx, y: feet, scale }));
}

function mouthOpen(line: TimelineLine, time: number, seed: number): number {
  const span = Math.max(0.2, line.end - line.start);
  const p = (time - line.start) / span;
  if (p < 0.015 || p > 0.985) return 0;
  const syllables = estimateSyllables(line.text);
  const syllableRate = syllables / Math.max(0.6, span * 0.86);
  const phase = (time - line.start) * syllableRate * Math.PI * 2.1 + seed * 5.1;
  const wave = 0.5 + 0.5 * Math.sin(phase);
  const flutter = 0.72 + 0.28 * Math.abs(Math.sin(phase * 0.47 + seed * 2.3));
  const fade = Math.min(1, (time - line.start) / 0.09, (line.end - time) / 0.12);
  return clamp((0.1 + 0.82 * Math.pow(wave, 0.8) * flutter) * fade, 0, 1);
}

function listenerEmotion(line: TimelineLine | null): Emotion {
  if (!line) return 'happy';
  switch (line.emotion) {
    case 'excited':
    case 'happy':
    case 'silly':
      return 'happy';
    case 'surprised':
      return 'surprised';
    case 'scared':
      return 'surprised';
    case 'sad':
      return 'sad';
    case 'angry':
      return 'surprised';
    case 'thinking':
      return 'thinking';
    default:
      return 'neutral';
  }
}

interface CameraState {
  zoom: number;
  x: number;
  y: number;
}

function cameraFor(scene: TimelineScene, time: number, w: number, h: number): CameraState {
  const span = Math.max(0.1, scene.end - scene.start);
  const p = clamp((time - scene.start) / span, 0, 1);
  const dir = scene.index % 2 === 0 ? 1 : -1;
  const eased = easeInOut(p);
  const zoom = 1.055 + 0.022 * Math.sin(clamp(p, 0, 1) * Math.PI);
  const panX = -dir * (eased - 0.5) * w * (h > w ? 0.008 : 0.018) + Math.sin(scene.index * 1.7) * w * 0.004;
  const panY = -(eased - 0.5) * h * 0.012;
  return { zoom, x: panX, y: panY };
}

/** Draws one scene (background + staged characters) at an absolute timeline time. */
function renderScene(
  ctx: CanvasRenderingContext2D,
  timeline: Timeline,
  scene: TimelineScene,
  time: number,
  w: number,
  h: number,
): void {
  const cam = cameraFor(scene, time, w, h);
  const characters = timeline.characters;
  const spots = computeSpots(characters.length, w, h);

  ctx.save();
  ctx.translate(w / 2 + cam.x, h / 2 + cam.y);
  ctx.scale(cam.zoom, cam.zoom);
  ctx.translate(-w / 2, -h / 2);

  drawBackground(ctx, scene.background, w, h, time + scene.index * 2.7);

  const activeLine = scene.lines.find((l) => time >= l.start && time < l.end) ?? null;
  const activeIdx = activeLine ? characters.findIndex((c) => c.id === activeLine.speakerId) : -1;
  let lineOrdinal = 0;

  // Draw back-to-front in portrait rows so front characters overlap correctly.
  const order = characters
    .map((ch, i) => ({ ch, i }))
    .sort((a, b) => spots[a.i].y - spots[b.i].y || a.i - b.i);

  // Speaker glow on the floor.
  if (activeIdx >= 0) {
    const sp = spots[activeIdx];
    const pulse = 0.22 + 0.06 * Math.sin(time * 3.5);
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(sp.x, sp.y + 2, 105 * sp.scale, 20 * sp.scale, 0, 0, Math.PI * 2);
    ctx.fillStyle = `rgba(255, 238, 170, ${pulse})`;
    ctx.fill();
    ctx.restore();
  }

  for (const { ch, i } of order) {
    const spot = spots[i];
    const isSpeaker = activeLine !== null && ch.id === activeLine.speakerId;
    // If two characters share an id (defensive), only the first one talks.
    const reallySpeaking = isSpeaker && activeIdx === i;
    let emotion: Emotion;
    let gesture: Gesture = 'none';
    let talking = 0;
    let speaking = false;
    let lookDir = 0;

    if (activeLine && reallySpeaking) {
      speaking = true;
      talking = mouthOpen(activeLine, time, hash01(ch.id) + i * 0.13);
      emotion = activeLine.emotion;
      gesture = activeLine.gesture;
    } else if (activeLine) {
      emotion = listenerEmotion(activeLine);
      const span = Math.max(0.2, activeLine.end - activeLine.start);
      const p = (time - activeLine.start) / span;
      // Listeners nod along to cheerful lines now and then.
      if ((activeLine.emotion === 'happy' || activeLine.emotion === 'excited' || activeLine.emotion === 'silly') && p > 0.3 && p < 0.82 && (lineOrdinal + i) % 2 === 0) {
        gesture = 'nod';
      }
      const speakerIdx = characters.findIndex((c) => c.id === activeLine.speakerId);
      if (speakerIdx >= 0) lookDir = clamp((spots[speakerIdx].x - spot.x) / (w * 0.3), -1, 1);
      lineOrdinal += 1;
    } else {
      // Idle between lines: gentle smiles that cycle per character.
      const phase = hash01(`${ch.id}:idle`);
      emotion = ['happy', 'neutral', 'happy', 'thinking'][Math.floor((time * 0.35 + phase * 4 + i * 0.7) % 4)] as Emotion;
      if (emotion === 'happy') gesture = 'none';
    }

    drawCharacter(ctx, ch, {
      x: spot.x,
      y: spot.y,
      scale: spot.scale,
      time,
      talking,
      speaking,
      emotion,
      gesture,
      lookDir,
    });
  }
  ctx.restore();
}

/**
 * Renders a complete frame at `time` seconds (0 ≤ time ≤ timeline.duration).
 * The caller creates the canvas with timeline.width × timeline.height.
 */
export function renderTimelineFrame(ctx: CanvasRenderingContext2D, timeline: Timeline, time: number): void {
  const w = timeline.width;
  const h = timeline.height;
  const t = clamp(time, 0, timeline.duration);
  ctx.save();
  ctx.globalAlpha = 1;

  // Intro card.
  if (t < timeline.introDuration) {
    drawIntroCard(ctx, timeline, t, t / timeline.introDuration, 1);
    ctx.restore();
    return;
  }

  const scene = getSceneAt(timeline, t);
  const local = t - scene.start;
  const previousSamplingTime = () => Math.max(timeline.introDuration, scene.start - 0.001);

  // Scene transition: previous scene, then current scene fading in.
  if (local < SCENE_TRANSITION && scene.index > 0) {
    const prev = timeline.scenes[scene.index - 1];
    const prevTime = previousSamplingTime();
    renderScene(ctx, timeline, prev, prevTime, w, h);
    const p = easeInOut(local / SCENE_TRANSITION);
    ctx.save();
    ctx.globalAlpha = p;
    renderScene(ctx, timeline, scene, t, w, h);
    ctx.restore();
    // Soft white flash at the cross-over midpoint.
    ctx.save();
    ctx.globalAlpha = Math.sin(p * Math.PI) * 0.12;
    ctx.fillStyle = '#FFF8EE';
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
  } else {
    renderScene(ctx, timeline, scene, t, w, h);
  }

  drawVignette(ctx, w, h);

  // Intro fades away over the first moments of the first scene.
  const firstSceneFade = scene.index === 0 && local < 0.38;
  if (firstSceneFade) {
    const p = easeInOut(clamp(local / 0.38, 0, 1));
    drawIntroCard(ctx, timeline, Math.min(t, timeline.introDuration), 1, 1 - p);
  }

  if (!firstSceneFade) drawWatermark(ctx, w, h);

  if (timeline.captions) {
    const caption = getActiveCaption(timeline, t);
    if (caption) drawCaptionBar(ctx, timeline, caption, t);
  }

  ctx.restore();
}

/** Helper for character builders: draws a single character in a portrait card at time t. */
export function drawCharacterPreview(
  ctx: CanvasRenderingContext2D,
  character: Character,
  w: number,
  h: number,
  time: number,
  opts: { gesture?: Gesture; emotion?: Emotion; talking?: boolean } = {},
): void {
  ctx.clearRect(0, 0, w, h);
  const scale = (Math.min(h * 0.8, w * 0.95) / NOMINAL_CHARACTER_HEIGHT);
  const alive = opts.talking !== false;
  const talking = alive ? 0.3 + 0.22 * Math.sin(time * 11) : 0;
  drawCharacter(ctx, character, {
    x: w * 0.5,
    y: h * 0.93,
    scale,
    time,
    talking,
    speaking: alive,
    emotion: opts.emotion ?? 'happy',
    gesture: opts.gesture ?? 'wave',
    shadow: true,
  });
}
