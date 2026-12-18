// Brand marks, the Legenddary intro card, watermark and automatic captions.
import type { Timeline } from '../types.js';
import type { ActiveCaption } from '../timeline.js';
import {
  CREAM,
  CORAL,
  INK,
  SUNNY,
  VIOLET,
  clamp,
  drawText,
  easeOutCubic,
  ellipse,
  fillRoundRect,
  fillStar,
  fitFontSize,
  font,
  lighten,
  line,
  rgba,
  sparkle,
  wrapText,
} from './draw.js';

export const BRAND_NAME = 'Legenddary Studio';

/** Rounded-square brand mark with the letter L and a sparkle. (x, y) is the top-left corner. */
export function drawBrandMark(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  size: number,
  opts: { border?: string; borderWidth?: number; alpha?: number } = {},
): void {
  ctx.save();
  if (opts.alpha !== undefined) ctx.globalAlpha *= opts.alpha;
  const r = size * 0.28;
  const g = ctx.createLinearGradient(x, y, x + size, y + size);
  g.addColorStop(0, VIOLET);
  g.addColorStop(1, CORAL);
  fillRoundRect(ctx, x, y, size, size, r, g);
  // glossy top highlight
  ctx.save();
  ctx.beginPath();
  ctx.ellipse(x + size * 0.36, y + size * 0.2, size * 0.3, size * 0.15, -0.35, 0, Math.PI * 2);
  ctx.fillStyle = rgba('#FFFFFF', 0.18);
  ctx.fill();
  ctx.restore();
  if (opts.border) {
    ctx.lineWidth = opts.borderWidth ?? Math.max(2, size * 0.05);
    ctx.strokeStyle = opts.border;
    ctx.lineJoin = 'round';
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + size - r, y);
    ctx.quadraticCurveTo(x + size, y, x + size, y + r);
    ctx.lineTo(x + size, y + size - r);
    ctx.quadraticCurveTo(x + size, y + size, x + size - r, y + size);
    ctx.lineTo(x + r, y + size);
    ctx.quadraticCurveTo(x, y + size, x, y + size - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
    ctx.stroke();
  }
  // Letter L
  ctx.strokeStyle = CREAM;
  ctx.lineWidth = size * 0.14;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(x + size * 0.33, y + size * 0.25);
  ctx.lineTo(x + size * 0.33, y + size * 0.72);
  ctx.lineTo(x + size * 0.7, y + size * 0.72);
  ctx.stroke();
  // Sparkle
  fillStar(ctx, x + size * 0.7, y + size * 0.31, size * 0.16, size * 0.062, SUNNY, 4, 0);
  ctx.restore();
}

/** Draws the full "Legenddary Studio" wordmark centred at (cx, cy). */
export function drawWordmark(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  fontSize: number,
  color = INK,
  weight = 600,
): void {
  drawText(ctx, BRAND_NAME, cx, cy, { size: fontSize, weight, color, display: true, align: 'center', baseline: 'middle' });
}

/** Persistent watermark in the top-right corner. */
export function drawWatermark(ctx: CanvasRenderingContext2D, w: number, h: number): void {
  const u = Math.min(w, h) / 1080;
  const fs = clamp(25 * u, 11, 30);
  ctx.save();
  ctx.font = font(600, fs, true);
  const textW = ctx.measureText(BRAND_NAME).width;
  const mark = fs * 1.55;
  const padX = fs * 0.75;
  const gap = fs * 0.5;
  const pillH = fs * 2.35;
  const pillW = padX * 2 + mark + gap + textW;
  const margin = 30 * u;
  const x = w - margin - pillW;
  const y = margin;
  fillRoundRect(ctx, x, y, pillW, pillH, pillH / 2, rgba(INK, 0.78));
  ctx.strokeStyle = rgba(CREAM, 0.2);
  ctx.lineWidth = Math.max(1, 1.6 * u);
  ctx.stroke();
  drawBrandMark(ctx, x + padX, y + (pillH - mark) / 2, mark);
  ctx.font = font(600, fs, true);
  ctx.fillStyle = CREAM;
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText(BRAND_NAME, x + padX + mark + gap, y + pillH / 2 + fs * 0.04);
  ctx.restore();
}

/** Animated brand intro card. `progress` runs from 0 to 1 across the intro. */
export function drawIntroCard(
  ctx: CanvasRenderingContext2D,
  timeline: Timeline,
  time: number,
  progress: number,
  alpha = 1,
): void {
  const w = timeline.width;
  const h = timeline.height;
  const p = clamp(progress, 0, 1);
  const u = Math.min(w, h) / 1080;
  ctx.save();
  ctx.globalAlpha *= alpha;

  // Deep violet backdrop with moving colour glows.
  const bg = ctx.createLinearGradient(0, 0, w, h);
  bg.addColorStop(0, '#3A22C8');
  bg.addColorStop(0.55, VIOLET);
  bg.addColorStop(1, '#7A3BF0');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);

  // Rotating sun rays.
  ctx.save();
  ctx.translate(w * 0.5, h * 0.46);
  ctx.rotate(time * 0.16);
  const rayR = Math.max(w, h) * 0.95;
  for (let i = 0; i < 16; i++) {
    ctx.rotate((Math.PI * 2) / 16);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(rayR, -rayR * 0.11);
    ctx.lineTo(rayR, rayR * 0.11);
    ctx.closePath();
    ctx.fillStyle = rgba('#FFFFFF', i % 2 === 0 ? 0.045 : 0.02);
    ctx.fill();
  }
  ctx.restore();

  // Soft glows.
  const glow1 = ctx.createRadialGradient(w * 0.82, h * 0.16, 0, w * 0.82, h * 0.16, Math.min(w, h) * 0.6);
  glow1.addColorStop(0, rgba(CORAL, 0.55));
  glow1.addColorStop(1, rgba(CORAL, 0));
  ctx.fillStyle = glow1;
  ctx.fillRect(0, 0, w, h);
  const glow2 = ctx.createRadialGradient(w * 0.12, h * 0.86, 0, w * 0.12, h * 0.86, Math.min(w, h) * 0.55);
  glow2.addColorStop(0, rgba(SUNNY, 0.32));
  glow2.addColorStop(1, rgba(SUNNY, 0));
  ctx.fillStyle = glow2;
  ctx.fillRect(0, 0, w, h);

  // Top and bottom waves.
  ctx.beginPath();
  ctx.moveTo(0, h);
  ctx.lineTo(0, h * 0.9);
  ctx.quadraticCurveTo(w * 0.25, h * 0.84, w * 0.5, h * 0.9);
  ctx.quadraticCurveTo(w * 0.75, h * 0.96, w, h * 0.88);
  ctx.lineTo(w, h);
  ctx.closePath();
  ctx.fillStyle = rgba(CREAM, 0.08);
  ctx.fill();

  const cx = w * 0.5;
  const cy = h * 0.455;
  const mark = Math.min(w, h) * (timeline.aspect === '9:16' ? 0.19 : 0.165);
  const ease = easeOutCubic(Math.min(1, p * 2.4));
  const pop = 0.86 + 0.14 * ease + (1 - p) * 0.01;
  const bob = Math.sin(time * 3.2) * mark * 0.025;

  // Kicker pill.
  const kickerFs = Math.max(14, 24 * u);
  ctx.save();
  ctx.font = font(800, kickerFs, false);
  const kicker = 'A BRAND-NEW CARTOON';
  const kw = ctx.measureText(kicker).width + kickerFs * 1.8;
  fillRoundRect(ctx, cx - kw / 2, cy - mark * 1.02 - kickerFs, kw, kickerFs * 2, kickerFs, rgba(SUNNY, 0.95 * ease));
  drawText(ctx, kicker, cx, cy - mark * 1.02, { size: kickerFs, weight: 800, color: INK, alpha: ease });
  ctx.restore();

  // Brand mark with a cream ring.
  const mx = cx - mark / 2;
  const my = cy - mark * 0.55 + bob;
  ctx.save();
  ctx.translate(mx + mark / 2, my + mark / 2);
  ctx.scale(pop, pop);
  ctx.translate(-(mx + mark / 2), -(my + mark / 2));
  fillRoundRect(ctx, mx - mark * 0.08, my - mark * 0.08, mark * 1.16, mark * 1.16, mark * 0.34, rgba(CREAM, 0.16));
  drawBrandMark(ctx, mx, my, mark, { border: rgba(CREAM, 0.85), borderWidth: Math.max(3, mark * 0.045) });
  ctx.restore();

  // Wordmark.
  const desired = Math.min(h * 0.095, 110 * u + 30 * u);
  const wordSize = fitFontSize(ctx, BRAND_NAME, 600, desired, w * 0.86, true, 12);
  ctx.save();
  ctx.globalAlpha *= ease;
  ctx.shadowColor = 'rgba(17, 10, 55, 0.35)';
  ctx.shadowBlur = 18 * u;
  ctx.shadowOffsetY = 6 * u;
  drawWordmark(ctx, cx, cy + mark * 0.74, wordSize, CREAM);
  ctx.restore();

  // Title.
  const titleSize = fitFontSize(ctx, timeline.title, 500, Math.min(h * 0.055, 60 * u), w * 0.82, true, 12);
  drawText(ctx, timeline.title, cx, cy + mark * 1.36, {
    size: titleSize,
    weight: 500,
    color: '#FFE27A',
    display: true,
    align: 'center',
    alpha: ease,
  });

  // Sparkles.
  const sparkles: [number, number, number, string][] = [
    [0.16, 0.22, 0.035, SUNNY],
    [0.86, 0.3, 0.026, '#FFFFFF'],
    [0.8, 0.72, 0.032, '#FF9CC2'],
    [0.2, 0.68, 0.024, '#8FE3FF'],
    [0.5, 0.12, 0.018, '#FFFFFF'],
    [0.93, 0.52, 0.02, SUNNY],
  ];
  sparkles.forEach(([fx, fy, fs, color], i) => {
    const tw = 0.65 + 0.35 * Math.sin(time * 4 + i * 1.7);
    ctx.save();
    ctx.translate(w * fx, h * fy + Math.sin(time * 2 + i) * 8 * u);
    ctx.rotate(time * 0.5 + i);
    sparkle(ctx, 0, 0, Math.min(w, h) * fs * tw, color, 0.92 * ease);
    ctx.restore();
  });

  // Footer line.
  const footFs = Math.max(12, 24 * u);
  drawText(ctx, 'Turn your idea into a cartoon', cx, h * 0.925, {
    size: footFs,
    weight: 700,
    color: rgba(CREAM, 0.9),
    alpha: ease,
  });
  drawText(ctx, 'legenddary.studio', cx, h * 0.955, {
    size: footFs * 0.78,
    weight: 600,
    color: rgba(CREAM, 0.55),
    alpha: ease,
    display: true,
  });
  ctx.restore();
}

const SPEAKER_CHIP_COLORS = [CORAL, SUNNY, '#7FE0D2', '#FF9CC2'];

/** Rounded caption bar with a speaker name chip. */
export function drawCaptionBar(
  ctx: CanvasRenderingContext2D,
  timeline: Timeline,
  caption: ActiveCaption,
  time: number,
): void {
  const w = timeline.width;
  const h = timeline.height;
  const portrait = h > w;
  const u = Math.min(w, h) / 1080;
  const fs = clamp(portrait ? w * 0.044 : w * 0.027, 15, 56);
  const maxW = w * (portrait ? 0.86 : 0.8);
  const padX = fs * 0.7;
  const padY = fs * 0.5;
  const lineH = fs * 1.28;

  ctx.save();
  ctx.font = font(700, fs, false);
  const lines = wrapText(ctx, caption.text, maxW - padX * 2);
  let widest = 0;
  for (const l of lines) widest = Math.max(widest, ctx.measureText(l).width);
  const barW = Math.max(widest + padX * 2, fs * 5.6);
  const barH = lines.length * lineH + padY * 2;
  const marginBottom = h * (portrait ? 0.045 : 0.055);
  const x = (w - barW) / 2;
  const y = h - marginBottom - barH;
  const lineProgress = clamp((time - caption.line.start) / Math.max(0.1, caption.line.end - caption.line.start), 0, 1);

  // Slight pop-in at the start of each line.
  const enter = clamp((time - caption.line.start) / 0.16, 0, 1);
  ctx.translate(w / 2, y + barH);
  ctx.scale(0.97 + 0.03 * easeOutCubic(enter), 0.97 + 0.03 * easeOutCubic(enter));
  ctx.translate(-w / 2, -(y + barH));

  // Shadow + bar.
  ctx.save();
  ctx.shadowColor = 'rgba(10, 7, 30, 0.35)';
  ctx.shadowBlur = fs * 0.6;
  ctx.shadowOffsetY = fs * 0.18;
  fillRoundRect(ctx, x, y, barW, barH, fs * 0.85, rgba(INK, 0.9));
  ctx.restore();
  ctx.strokeStyle = rgba(CREAM, 0.18);
  ctx.lineWidth = Math.max(1.4, 2.2 * u);
  ctx.stroke();

  // Speaker chip sitting on the top-left edge.
  const speakerIndex = Math.max(0, timeline.characters.findIndex((c) => c.id === caption.speakerId));
  const chipColor = SPEAKER_CHIP_COLORS[speakerIndex % SPEAKER_CHIP_COLORS.length];
  const chipFs = fs * 0.6;
  ctx.font = font(800, chipFs, false);
  const nameText = caption.speakerName.toUpperCase();
  const chipW = ctx.measureText(nameText).width + chipFs * 1.5;
  const chipH = chipFs * 1.75;
  const chipX = x + fs * 0.8;
  const chipY = y - chipH * 0.62;
  fillRoundRect(ctx, chipX, chipY, chipW, chipH, chipH / 2, chipColor);
  ctx.strokeStyle = INK;
  ctx.lineWidth = Math.max(1.6, 2.2 * u);
  ctx.stroke();
  drawText(ctx, nameText, chipX + chipW / 2, chipY + chipH / 2 + 0.5, { size: chipFs, weight: 800, color: INK });

  // Caption text.
  ctx.font = font(700, fs, false);
  ctx.fillStyle = CREAM;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  lines.forEach((l, i) => {
    ctx.fillText(l, w / 2, y + padY + lineH * (i + 0.5));
  });

  // Tiny progress ticks for multi-part captions.
  if (caption.chunkCount > 1) {
    const dotW = fs * 0.9;
    const gap = fs * 0.22;
    const total = caption.chunkCount * dotW + (caption.chunkCount - 1) * gap;
    const startX = w / 2 - total / 2;
    for (let i = 0; i < caption.chunkCount; i++) {
      fillRoundRect(ctx, startX + i * (dotW + gap), y + barH - fs * 0.34, dotW, fs * 0.13, fs * 0.07, i <= caption.chunkIndex ? chipColor : rgba(CREAM, 0.25));
    }
  }
  ctx.restore();
  void lineProgress;
  void ellipse;
  void lighten;
  void CORAL;
  void line;
}

/** Very light vignette to make characters pop. */
export function drawVignette(ctx: CanvasRenderingContext2D, w: number, h: number): void {
  const g = ctx.createRadialGradient(w / 2, h * 0.46, Math.min(w, h) * 0.38, w / 2, h * 0.5, Math.max(w, h) * 0.72);
  g.addColorStop(0, 'rgba(27, 23, 64, 0)');
  g.addColorStop(1, 'rgba(27, 23, 64, 0.22)');
  ctx.save();
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
  ctx.restore();
}
