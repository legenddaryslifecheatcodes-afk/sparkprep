// Body, clothing, arms, tails and wings for the cartoon renderer.
import type { Gesture } from '../types.js';
import {
  INK,
  clamp,
  darken,
  ellipse,
  fillRoundRect,
  fillStar,
  lighten,
  line,
  outlinedRoundRect,
  rgba,
  roundRectPath,
  strokeRoundRect,
} from './draw.js';
import type { Rig } from './rig.js';

const OUTLINE = 3.2;

// ---------------------------------------------------------------------------
// Small drawing helpers
// ---------------------------------------------------------------------------

/** A thick rounded limb with a darker ink outline. */
function limb(
  ctx: CanvasRenderingContext2D,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  width: number,
  color: string,
  outline = OUTLINE,
): void {
  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.strokeStyle = INK;
  ctx.lineWidth = width + outline * 2;
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.stroke();
  ctx.restore();
}

function outlinedCurve(
  ctx: CanvasRenderingContext2D,
  build: () => void,
  width: number,
  color: string,
  outline = OUTLINE,
): void {
  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  build();
  ctx.strokeStyle = INK;
  ctx.lineWidth = width + outline * 2;
  ctx.stroke();
  ctx.beginPath();
  build();
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.stroke();
  ctx.restore();
}

function torsoPath(
  ctx: CanvasRenderingContext2D,
  topHalf: number,
  waistHalf: number,
  hipHalf: number,
  topY: number,
  waistY: number,
  bottomY: number,
): void {
  ctx.beginPath();
  ctx.moveTo(-topHalf, topY + 14);
  ctx.quadraticCurveTo(-topHalf, topY - 4, -topHalf + 13, topY - 6);
  ctx.lineTo(topHalf - 13, topY - 6);
  ctx.quadraticCurveTo(topHalf, topY - 4, topHalf, topY + 14);
  ctx.quadraticCurveTo(waistHalf + 4, waistY, hipHalf, bottomY - 12);
  ctx.quadraticCurveTo(hipHalf, bottomY + 2, hipHalf - 11, bottomY + 2);
  ctx.lineTo(-hipHalf + 11, bottomY + 2);
  ctx.quadraticCurveTo(-hipHalf, bottomY + 2, -hipHalf, bottomY - 12);
  ctx.quadraticCurveTo(-(waistHalf + 4), waistY, -topHalf, topY + 14);
  ctx.closePath();
}

function diamond(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, fill: string): void {
  ctx.beginPath();
  ctx.moveTo(x, y - h);
  ctx.lineTo(x + w, y);
  ctx.lineTo(x, y + h);
  ctx.lineTo(x - w, y);
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();
}

function flower(ctx: CanvasRenderingContext2D, x: number, y: number, size: number, petal: string, center: string): void {
  for (let i = 0; i < 5; i++) {
    const a = (i / 5) * Math.PI * 2;
    ellipse(ctx, x + Math.cos(a) * size * 0.62, y + Math.sin(a) * size * 0.62, size * 0.46, size * 0.34, petal);
  }
  ellipse(ctx, x, y, size * 0.36, size * 0.36, center);
}

// ---------------------------------------------------------------------------
// Tails, wings and other parts that sit behind the body
// ---------------------------------------------------------------------------

export function drawBackExtras(ctx: CanvasRenderingContext2D, r: Rig): void {
  const t = r.t;
  const hp = r.hipY + r.bodyDy;
  const c = r.colors;
  const excited = r.emotion === 'happy' || r.emotion === 'excited' || r.emotion === 'silly';

  // Dragon wings.
  if (r.species === 'dragon') {
    const flap = Math.sin(t * 1.9) * 0.08 + (r.gesture === 'cheer' ? 0.16 : 0);
    for (const side of [-1, 1] as const) {
      ctx.save();
      ctx.translate(side * r.shoulderHalf * 0.25, r.shoulderY + r.bodyDy + 40);
      ctx.scale(side, 1);
      ctx.rotate(-0.12 + flap);
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.quadraticCurveTo(58, -76, 132, -60);
      ctx.quadraticCurveTo(116, -28, 136, 6);
      ctx.quadraticCurveTo(94, -8, 82, 36);
      ctx.quadraticCurveTo(60, 4, 44, 50);
      ctx.quadraticCurveTo(26, 12, 0, 22);
      ctx.closePath();
      ctx.fillStyle = c.accent;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = OUTLINE;
      ctx.lineJoin = 'round';
      ctx.stroke();
      // wing ribs
      ctx.strokeStyle = rgba(INK, 0.35);
      ctx.lineWidth = 2.4;
      for (const [tx, ty] of [[130, -58], [132, 4], [80, 34], [44, 46]] as const) {
        ctx.beginPath();
        ctx.moveTo(0, 4);
        ctx.quadraticCurveTo(tx * 0.5, ty * 0.4 - 10, tx, ty);
        ctx.stroke();
      }
      ctx.restore();
    }
  }

  // Tail base near the hip on the right side of the screen.
  const tx = r.hipHalf * 0.62;
  const ty = hp + 14;

  if (r.species === 'dog') {
    const wag = -0.35 + Math.sin(t * (excited ? 10 : 5)) * 0.32;
    ctx.save();
    ctx.translate(tx + 2, ty - 4);
    ctx.rotate(wag);
    outlinedCurve(
      ctx,
      () => {
        ctx.moveTo(0, 2);
        ctx.quadraticCurveTo(34, -8, 44, -56);
      },
      17,
      c.skin,
    );
    ellipse(ctx, 44, -58, 13, 15, c.skinLight, INK, OUTLINE);
    ctx.restore();
  } else if (r.species === 'cat') {
    const sway = Math.sin(t * 3.2) * 0.16;
    ctx.save();
    ctx.translate(tx - 2, ty + 4);
    ctx.rotate(sway);
    outlinedCurve(
      ctx,
      () => {
        ctx.moveTo(0, 0);
        ctx.bezierCurveTo(48, 4, 66, -32, 60, -78);
      },
      11,
      c.skin,
    );
    ellipse(ctx, 60, -82, 9, 11, c.skinLight, INK, OUTLINE);
    ctx.restore();
  } else if (r.species === 'lion') {
    const wag = -0.2 + Math.sin(t * (excited ? 8 : 4)) * 0.28;
    ctx.save();
    ctx.translate(tx + 2, ty);
    ctx.rotate(wag);
    outlinedCurve(
      ctx,
      () => {
        ctx.moveTo(0, 0);
        ctx.bezierCurveTo(36, 10, 54, -6, 56, -36);
      },
      7,
      c.skin,
    );
    ellipse(ctx, 58, -46, 19, 23, c.hair, INK, OUTLINE);
    ellipse(ctx, 52, -52, 8, 10, c.hairLight, undefined as unknown as string);
    ctx.restore();
  } else if (r.species === 'rabbit') {
    ellipse(ctx, r.hipHalf + 8, hp + 22, 15, 15, lighten(c.skin, 0.6), INK, OUTLINE);
    ellipse(ctx, r.hipHalf + 5, hp + 17, 7, 6, c.white);
  } else if (r.species === 'dragon') {
    const swish = Math.sin(t * 2.2) * 0.12;
    ctx.save();
    ctx.translate(tx, ty + 2);
    ctx.rotate(swish);
    outlinedCurve(
      ctx,
      () => {
        ctx.moveTo(0, 0);
        ctx.bezierCurveTo(40, 40, 74, 44, 92, 4);
        ctx.quadraticCurveTo(100, -14, 106, -30);
      },
      22,
      c.skin,
    );
    // tail spikes
    ctx.fillStyle = c.accent;
    ctx.strokeStyle = INK;
    ctx.lineWidth = 2.4;
    for (const [sx, sy, ang] of [[30, 28, 0.9], [54, 38, 0.5], [78, 30, 0.1], [96, 4, -0.4]] as const) {
      ctx.save();
      ctx.translate(sx, sy);
      ctx.rotate(ang);
      ctx.beginPath();
      ctx.moveTo(-8, 0);
      ctx.lineTo(0, -18);
      ctx.lineTo(8, 0);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    }
    ellipse(ctx, 108, -36, 12, 14, c.accent, INK, OUTLINE);
    ctx.restore();
  } else if (r.species === 'unicorn') {
    const sway = Math.sin(t * 2) * 0.1;
    ctx.save();
    ctx.translate(tx - 4, ty + 2);
    ctx.rotate(sway);
    const tailCols = [c.hair, c.hairLight, c.accentLight];
    for (let i = 0; i < 3; i++) {
      ctx.beginPath();
      ctx.moveTo(0, -6 + i * 6);
      ctx.bezierCurveTo(36, -10 + i * 12, 52, 30 + i * 8, 86, 58 - i * 8);
      ctx.bezierCurveTo(62, 46 - i * 6, 42, 42 + i * 8, 10, 18 + i * 6);
      ctx.closePath();
      ctx.fillStyle = tailCols[i];
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = OUTLINE;
      ctx.lineJoin = 'round';
      ctx.stroke();
    }
    ctx.restore();
  } else if (r.species === 'bird') {
    ctx.save();
    ctx.translate(tx - 4, ty - 12);
    for (let i = 0; i < 3; i++) {
      ctx.save();
      ctx.rotate(0.45 + i * 0.24 + Math.sin(t * 2.4 + i) * 0.04);
      ellipse(ctx, 0, 28, 9, 30, i === 1 ? c.hair : c.skinDark, INK, OUTLINE);
      ctx.restore();
    }
    ctx.restore();
  }
}

// ---------------------------------------------------------------------------
// Legs and feet
// ---------------------------------------------------------------------------

export function drawLegs(ctx: CanvasRenderingContext2D, r: Rig): void {
  const top = r.hipY + r.bodyDy + 10;
  const ankle = -18;
  const c = r.colors;

  if (r.species === 'bird') {
    const legColor = '#FF9B3D';
    for (const side of [-1, 1] as const) {
      const lx = side * r.legOffset * 0.72;
      limb(ctx, lx, top, lx, ankle, 6.5, legColor, 2.6);
      // three toes
      for (const [dx, dy] of [[-16, 4], [0, 7], [16, 4]] as const) {
        limb(ctx, lx, ankle, lx + dx, -2 + dy, 5.5, legColor, 2.4);
      }
    }
    return;
  }

  for (const side of [-1, 1] as const) {
    const lx = side * r.legOffset;
    if (r.species === 'robot') {
      // Metal legs with knee joints and boxy feet.
      limb(ctx, lx, top, lx, ankle + 6, r.legW * 0.92, c.skinDark, OUTLINE);
      ellipse(ctx, lx, (top + ankle) / 2, r.legW * 0.56, r.legW * 0.5, c.skin, INK, OUTLINE);
      ellipse(ctx, lx, (top + ankle) / 2, r.legW * 0.24, r.legW * 0.22, c.accent);
      outlinedRoundRect(ctx, lx - r.legW * 0.72 + side * 3, -17, r.legW * 1.5, 17, 6, c.skin, OUTLINE);
      fillRoundRect(ctx, lx - r.legW * 0.58 + side * 3, -8, r.legW * 1.22, 5, 2.5, c.accent);
      continue;
    }

    const wide = r.traits.outfit === 'salwar' ? 1.13 : r.traits.outfit === 'overalls' || r.traits.outfit === 'hoodie' ? 1.04 : 1;
    const legColor = c.pants;
    limb(ctx, lx, top, lx, ankle + 4, r.legW * wide, legColor, OUTLINE);

    // Shoe or foot.
    const shoe = c.shoe;
    ellipse(ctx, lx + side * 3, -7, r.legW * 0.78, 11.5, shoe, INK, OUTLINE);
    fillRoundRect(ctx, lx + side * 3 - r.legW * 0.66, -2.5, r.legW * 1.32, 5, 2.5, rgba('#FFFFFF', 0.65));
    ellipse(ctx, lx + side * 3 - 4, -11, r.legW * 0.28, 3.5, rgba('#FFFFFF', 0.32));
    // Ankle trim for trousers.
    if (c.pants !== c.skin) {
      line(ctx, lx - r.legW * 0.36 * wide, ankle + 2, lx + r.legW * 0.36 * wide, ankle + 2, rgba(INK, 0.28), 2.2);
    }
  }
}

// ---------------------------------------------------------------------------
// Skirts, robes and tunics (drawn over the legs, under the torso)
// ---------------------------------------------------------------------------

function drawSkirt(
  ctx: CanvasRenderingContext2D,
  topHalf: number,
  bottomHalf: number,
  topY: number,
  hemY: number,
  color: string,
): void {
  ctx.beginPath();
  ctx.moveTo(-topHalf, topY);
  ctx.lineTo(topHalf, topY);
  ctx.quadraticCurveTo(bottomHalf * 0.94, topY + (hemY - topY) * 0.55, bottomHalf, hemY - 12);
  ctx.quadraticCurveTo(bottomHalf, hemY + 3, bottomHalf - 14, hemY + 3);
  ctx.lineTo(-bottomHalf + 14, hemY + 3);
  ctx.quadraticCurveTo(-bottomHalf, hemY + 3, -bottomHalf, hemY - 12);
  ctx.quadraticCurveTo(-bottomHalf * 0.94, topY + (hemY - topY) * 0.55, -topHalf, topY);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.stroke();
}

function reoutlineSkirt(
  ctx: CanvasRenderingContext2D,
  topHalf: number,
  bottomHalf: number,
  topY: number,
  hemY: number,
): void {
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(-topHalf, topY);
  ctx.lineTo(topHalf, topY);
  ctx.quadraticCurveTo(bottomHalf * 0.94, topY + (hemY - topY) * 0.55, bottomHalf, hemY - 12);
  ctx.quadraticCurveTo(bottomHalf, hemY + 3, bottomHalf - 14, hemY + 3);
  ctx.lineTo(-bottomHalf + 14, hemY + 3);
  ctx.quadraticCurveTo(-bottomHalf, hemY + 3, -bottomHalf, hemY - 12);
  ctx.quadraticCurveTo(-bottomHalf * 0.94, topY + (hemY - topY) * 0.55, -topHalf, topY);
  ctx.closePath();
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.stroke();
  ctx.restore();
}

export function drawLowerGarment(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const top = r.hipY + r.bodyDy - 4;
  const hip = r.hipHalf;
  const waist = r.waistHalf;
  const outfit = r.traits.outfit;

  if (r.species === 'robot') {
    // Robots show a simple hip panel instead of fabric.
    outlinedRoundRect(ctx, -hip * 0.96, top - 10, hip * 1.92, 24, 8, c.skin, OUTLINE);
    fillRoundRect(ctx, -hip * 0.3, top - 5, hip * 0.6, 6, 3, c.accent);
    return;
  }

  const kneeY = top + r.legLen * 0.58;
  const midCalfY = top + r.legLen * 0.8;
  const ankleY = top + r.legLen - 6;

  if (outfit === 'dress') {
    const hem = Math.min(kneeY + 12, ankleY - 8);
    const bot = hip * 1.52;
    drawSkirt(ctx, hip * 0.96, bot, top, hem, c.outfit);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(-hip * 0.9, top);
    ctx.lineTo(hip * 0.9, top);
    ctx.lineTo(bot, hem + 4);
    ctx.lineTo(-bot, hem + 4);
    ctx.closePath();
    ctx.clip();
    fillRoundRect(ctx, -bot, hem - 8, bot * 2, 9, 0, c.accent);
    ctx.restore();
    reoutlineSkirt(ctx, hip * 0.96, bot, top, hem);
    // little folds
    line(ctx, -hip * 0.3, top + 24, -bot * 0.5, hem - 12, rgba(INK, 0.18), 2.4);
    line(ctx, hip * 0.3, top + 24, bot * 0.5, hem - 12, rgba(INK, 0.18), 2.4);
  } else if (outfit === 'sari') {
    const hem = ankleY;
    const bot = hip * 1.42;
    drawSkirt(ctx, hip * 0.96, bot, top, hem, c.outfit);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(-hip * 0.9, top);
    ctx.lineTo(hip * 0.9, top);
    ctx.lineTo(bot, hem + 4);
    ctx.lineTo(-bot, hem + 4);
    ctx.closePath();
    ctx.clip();
    fillRoundRect(ctx, -bot, hem - 11, bot * 2, 12, 0, c.accent);
    for (let i = -4; i <= 4; i++) {
      ellipse(ctx, i * bot * 0.2 + 4, hem - 5, 3.2, 3.2, c.outfitDark);
    }
    // pleats
    for (const px of [-0.42, -0.2, 0.04, 0.26]) {
      line(ctx, hip * px * 0.5, top + 12, bot * px, hem - 12, rgba(INK, 0.2), 2.2);
    }
    ctx.restore();
    reoutlineSkirt(ctx, hip * 0.96, bot, top, hem);
  } else if (outfit === 'kente') {
    const hem = kneeY + 20;
    const bot = hip * 1.46;
    drawSkirt(ctx, hip * 0.96, bot, top, hem, c.outfit);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(-hip * 0.9, top);
    ctx.lineTo(hip * 0.9, top);
    ctx.lineTo(bot, hem + 4);
    ctx.lineTo(-bot, hem + 4);
    ctx.closePath();
    ctx.clip();
    const bands: [number, number, string][] = [
      [top + 16, 9, c.accent],
      [top + 30, 5, '#FFD36E'],
      [top + 40, 12, INK],
      [top + 58, 6, c.accent],
      [top + 70, 10, '#FFD36E'],
      [hem - 18, 8, c.accent],
      [hem - 6, 8, INK],
    ];
    for (const [by, bh, bc] of bands) fillRoundRect(ctx, -bot, by, bot * 2, bh, 0, bc);
    // woven dashes
    for (let i = -6; i < 7; i++) {
      fillRoundRect(ctx, i * bot * 0.16, top + 42, 3, 8, 1, '#FFD36E');
      fillRoundRect(ctx, i * bot * 0.16 + 4, top + 60, 3, 8, 1, c.outfit);
    }
    ctx.restore();
    reoutlineSkirt(ctx, hip * 0.96, bot, top, hem);
  } else if (outfit === 'ribbonSkirt') {
    const hem = midCalfY + 20;
    const bot = hip * 1.55;
    drawSkirt(ctx, hip * 0.96, bot, top, hem, c.outfit);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(-hip * 0.9, top);
    ctx.lineTo(hip * 0.9, top);
    ctx.lineTo(bot, hem + 4);
    ctx.lineTo(-bot, hem + 4);
    ctx.closePath();
    ctx.clip();
    fillRoundRect(ctx, -bot, hem - 44, bot * 2, 12, 0, c.accent);
    fillRoundRect(ctx, -bot, hem - 24, bot * 2, 8, 0, '#FFD36E');
    fillRoundRect(ctx, -bot, hem - 70, bot * 2, 7, 0, c.accentLight);
    ctx.restore();
    reoutlineSkirt(ctx, hip * 0.96, bot, top, hem);
    line(ctx, -hip * 0.26, top + 18, -bot * 0.42, hem - 8, rgba(INK, 0.16), 2.2);
    line(ctx, hip * 0.26, top + 18, bot * 0.42, hem - 8, rgba(INK, 0.16), 2.2);
  } else if (outfit === 'hanfu') {
    const hem = ankleY;
    const bot = hip * 1.14;
    drawSkirt(ctx, hip * 0.94, bot, top, hem, c.outfit);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(-hip * 0.9, top);
    ctx.lineTo(hip * 0.9, top);
    ctx.lineTo(bot, hem + 4);
    ctx.lineTo(-bot, hem + 4);
    ctx.closePath();
    ctx.clip();
    fillRoundRect(ctx, -bot, hem - 12, bot * 2, 13, 0, c.accent);
    fillRoundRect(ctx, -bot, hem - 3, bot * 2, 5, 0, c.white);
    fillRoundRect(ctx, -bot, top + 6, bot * 2, 6, 0, rgba(INK, 0.14));
    ctx.restore();
    reoutlineSkirt(ctx, hip * 0.94, bot, top, hem);
    line(ctx, 0, top + 28, 0, hem - 14, rgba(INK, 0.16), 2.2);
  } else if (outfit === 'thobe') {
    const hem = ankleY;
    const bot = hip * 1.12;
    drawSkirt(ctx, hip * 0.95, bot, top, hem, c.outfit);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(-hip * 0.9, top);
    ctx.lineTo(hip * 0.9, top);
    ctx.lineTo(bot, hem + 4);
    ctx.lineTo(-bot, hem + 4);
    ctx.closePath();
    ctx.clip();
    fillRoundRect(ctx, -bot, hem - 8, bot * 2, 10, 0, c.accent);
    fillRoundRect(ctx, -3.5, top, 7, hem - top, 0, c.outfitLight);
    ctx.restore();
    reoutlineSkirt(ctx, hip * 0.95, bot, top, hem);
    line(ctx, 0, top, 0, hem - 8, rgba(INK, 0.25), 2.2);
    for (let i = 1; i <= 3; i++) ellipse(ctx, 0, top + i * 34, 3.2, 3.2, c.accent, INK, 1.4);
  } else if (outfit === 'abaya') {
    const hem = ankleY;
    const bot = hip * 1.2;
    drawSkirt(ctx, hip * 0.95, bot, top, hem, c.outfit);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(-hip * 0.9, top);
    ctx.lineTo(hip * 0.9, top);
    ctx.lineTo(bot, hem + 4);
    ctx.lineTo(-bot, hem + 4);
    ctx.closePath();
    ctx.clip();
    fillRoundRect(ctx, -bot, hem - 9, bot * 2, 11, 0, c.accent);
    fillRoundRect(ctx, -16, top, 5, hem - top, 0, c.accent);
    fillRoundRect(ctx, 11, top, 5, hem - top, 0, c.accent);
    ctx.restore();
    reoutlineSkirt(ctx, hip * 0.95, bot, top, hem);
  } else if (outfit === 'salwar') {
    const hem = top + 82;
    const bot = hip * 1.12;
    drawSkirt(ctx, hip * 0.95, bot, top, hem, c.outfit);
    ctx.save();
    ctx.beginPath();
    ctx.rect(-bot, top, bot * 2, hem - top + 5);
    ctx.clip();
    fillRoundRect(ctx, -bot, hem - 6, bot * 2, 9, 0, c.accent);
    for (let i = -5; i <= 5; i++) {
      diamond(ctx, i * 15, hem - 24, 4.5, 6, c.accent);
    }
    ctx.restore();
    reoutlineSkirt(ctx, hip * 0.95, bot, top, hem);
    line(ctx, -hip * 0.78, hem - 20, -hip * 0.82, hem + 2, INK, 2.6);
    line(ctx, hip * 0.78, hem - 20, hip * 0.82, hem + 2, INK, 2.6);
  } else if (outfit === 'huipil') {
    const hem = top + 88;
    const bot = hip * 1.08;
    drawSkirt(ctx, hip * 0.95, bot, top, hem, c.outfit);
    ctx.save();
    ctx.beginPath();
    ctx.rect(-bot, top, bot * 2, hem - top + 5);
    ctx.clip();
    fillRoundRect(ctx, -bot, hem - 8, bot * 2, 11, 0, c.accent);
    // embroidered band of diamonds
    for (let i = -5; i <= 5; i++) {
      diamond(ctx, i * 16, hem - 26, 5.5, 8, c.accent);
      diamond(ctx, i * 16 + 8, hem - 26, 2.4, 3.4, c.white);
    }
    ctx.restore();
    reoutlineSkirt(ctx, hip * 0.95, bot, top, hem);
  } else if (outfit === 'dashiki') {
    const hem = top + 92;
    const bot = hip * 1.16;
    drawSkirt(ctx, hip * 0.95, bot, top, hem, c.outfit);
    ctx.save();
    ctx.beginPath();
    ctx.rect(-bot, top, bot * 2, hem - top + 5);
    ctx.clip();
    fillRoundRect(ctx, -bot, hem - 8, bot * 2, 10, 0, c.accent);
    for (let row = 0; row < 4; row++) {
      for (let i = -4; i <= 4; i++) {
        const px = i * 17 + (row % 2 ? 8.5 : 0);
        const py = top + 22 + row * 17;
        if (Math.abs(px) < 15 && row < 2) continue;
        ellipse(ctx, px, py, 3.2, 3.8, row % 2 ? c.accent : c.white);
      }
    }
    ctx.restore();
    reoutlineSkirt(ctx, hip * 0.95, bot, top, hem);
  }
  void waist;
}

// ---------------------------------------------------------------------------
// Torso and outfit
// ---------------------------------------------------------------------------

export function drawTorsoOutfit(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const outfit = r.traits.outfit;
  const topY = r.shoulderY + r.bodyDy + 2;
  const bottomY = r.hipY + r.bodyDy + 2;
  const waistY = topY + (bottomY - topY) * 0.56;
  const topH = r.shoulderHalf;
  const waH = r.waistHalf;
  const hiH = r.hipHalf;

  // Robots get a mechanical chest instead of clothing.
  if (r.species === 'robot') {
    torsoPath(ctx, topH, waH, hiH, topY, waistY, bottomY);
    ctx.fillStyle = c.skin;
    ctx.fill();
    ctx.save();
    torsoPath(ctx, topH, waH, hiH, topY, waistY, bottomY);
    ctx.clip();
    fillRoundRect(ctx, -topH, topY - 8, topH * 2, 26, 0, c.outfit);
    fillRoundRect(ctx, -topH, bottomY - 16, topH * 2, 22, 0, c.outfit);
    // chest panel
    outlinedRoundRect(ctx, -waH * 0.72, topY + 34, waH * 1.44, 48, 10, c.outfitLight, 2.6);
    ellipse(ctx, -waH * 0.34, topY + 52, 6.5, 6.5, c.accent, INK, 2);
    ellipse(ctx, -waH * 0.08, topY + 52, 6.5, 6.5, '#FFF3A8', INK, 2);
    ellipse(ctx, waH * 0.18, topY + 52, 6.5, 6.5, c.outfit, INK, 2);
    fillRoundRect(ctx, -waH * 0.34, topY + 65, waH * 1.0, 6, 3, rgba(INK, 0.35));
    // plate seams
    line(ctx, -topH * 0.9, topY + 98, topH * 0.9, topY + 98, rgba(INK, 0.3), 2.2);
    ellipse(ctx, 0, topY + 12, 10, 10, c.accent, INK, 2.4);
    ctx.restore();
    torsoPath(ctx, topH, waH, hiH, topY, waistY, bottomY);
    ctx.strokeStyle = INK;
    ctx.lineWidth = OUTLINE;
    ctx.lineJoin = 'round';
    ctx.stroke();
    return;
  }

  const isApronBase = outfit === 'apron' || outfit === 'overalls';
  const baseColor = isApronBase ? c.accent : c.outfit;

  // Base torso garment.
  torsoPath(ctx, topH, waH, hiH, topY, waistY, bottomY);
  ctx.fillStyle = baseColor;
  ctx.fill();

  // Clipped decoration layer.
  ctx.save();
  torsoPath(ctx, topH, waH, hiH, topY, waistY, bottomY);
  ctx.clip();

  if (outfit === 'kente') {
    const bands: [number, number, string][] = [
      [topY + 24, 7, c.accent],
      [topY + 36, 5, '#FFD36E'],
      [topY + 46, 9, INK],
      [bottomY - 24, 7, c.accent],
      [bottomY - 12, 8, '#FFD36E'],
      [bottomY - 3, 6, INK],
    ];
    for (const [by, bh, bc] of bands) fillRoundRect(ctx, -topH - 2, by, topH * 2 + 4, bh, 0, bc);
    for (let i = -5; i < 6; i++) fillRoundRect(ctx, i * 15, topY + 48, 3, 7, 1, '#FFD36E');
  } else if (outfit === 'spaceSuit') {
    fillRoundRect(ctx, -topH - 2, bottomY - 26, topH * 2 + 4, 12, 0, c.accent);
    fillRoundRect(ctx, -topH - 2, waistY - 4, topH * 2 + 4, 8, 0, rgba(INK, 0.22));
  } else if (outfit === 'hoodie') {
    fillRoundRect(ctx, -topH - 2, bottomY - 14, topH * 2 + 4, 18, 0, c.outfitDark);
  } else if (outfit === 'schoolUniform') {
    fillRoundRect(ctx, -topH - 2, bottomY - 15, topH * 2 + 4, 20, 0, c.outfitDark);
    for (let i = -5; i <= 5; i++) line(ctx, i * 9, bottomY - 15, i * 9, bottomY, rgba(INK, 0.16), 2);
  } else if (outfit === 'dashiki') {
    for (let row = 0; row < 2; row++) {
      for (let i = -3; i <= 3; i++) {
        ellipse(ctx, i * 15, topY + 52 + row * 16, 2.8, 3.4, row % 2 ? c.accent : c.white);
      }
    }
    fillRoundRect(ctx, -topH - 2, bottomY - 9, topH * 2 + 4, 14, 0, c.accent);
  } else if (outfit === 'huipil') {
    fillRoundRect(ctx, -topH - 2, bottomY - 10, topH * 2 + 4, 15, 0, c.accent);
    for (let i = -3; i <= 3; i++) diamond(ctx, i * 16, bottomY - 30, 5, 7, c.accent);
  } else if (outfit === 'alohaShirt') {
    for (const [fx, fy, fs] of [[-topH * 0.55, topY + 56, 8], [topH * 0.45, topY + 82, 9], [-topH * 0.2, topY + 110, 7], [topH * 0.6, topY + 48, 7], [-topH * 0.65, topY + 100, 8]] as const) {
      flower(ctx, fx, fy, fs, c.accent, c.white);
    }
  } else if (outfit === 'buttonShirt') {
    fillRoundRect(ctx, 0, topY, 3.5, bottomY - topY + 4, 1.5, rgba(INK, 0.18));
  } else if (outfit === 'chef') {
    fillRoundRect(ctx, -topH - 2, bottomY - 8, topH * 2 + 4, 10, 0, c.outfitDark);
  } else if (outfit === 'hanfu' || outfit === 'thobe' || outfit === 'abaya') {
    // subtle side shadows
    fillRoundRect(ctx, -topH - 2, topY, 10, bottomY - topY + 6, 0, rgba(INK, 0.1));
    fillRoundRect(ctx, topH - 8, topY, 10, bottomY - topY + 6, 0, rgba(INK, 0.1));
  }
  ctx.restore();

  // V-neck skin cut-outs for open-collar outfits.
  const openV = outfit === 'dashiki' || outfit === 'thobe' || outfit === 'buttonShirt' || outfit === 'alohaShirt' || outfit === 'schoolUniform';
  if (openV) {
    ctx.save();
    torsoPath(ctx, topH, waH, hiH, topY, waistY, bottomY);
    ctx.clip();
    ctx.beginPath();
    ctx.moveTo(-13, topY - 8);
    ctx.lineTo(0, topY + (outfit === 'schoolUniform' ? 36 : 24));
    ctx.lineTo(13, topY - 8);
    ctx.closePath();
    ctx.fillStyle = c.skin;
    ctx.fill();
    ctx.restore();
  }

  torsoPath(ctx, topH, waH, hiH, topY, waistY, bottomY);
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.stroke();

  // Outfit-specific front details (not clipped to the torso so collars and straps can pop).
  switch (outfit) {
    case 'tee': {
      fillStar(ctx, 0, topY + 64, 15, 7, c.accent, 5);
    }
    break;
    case 'dress': {
      // neckline
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(0, topY - 2, 19, 12, 0, 0, Math.PI);
      ctx.fillStyle = c.skin;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.6;
      ctx.stroke();
      ctx.restore();
      outlinedRoundRect(ctx, -waH - 3, waistY - 7, waH * 2 + 6, 12, 6, c.accent, 2.8);
      ellipse(ctx, 0, waistY - 1, 5.5, 5.5, c.outfitLight, INK, 2);
    }
    break;
    case 'hoodie': {
      // kangaroo pocket
      ctx.beginPath();
      ctx.moveTo(-waH * 0.74, bottomY - 46);
      ctx.lineTo(waH * 0.74, bottomY - 46);
      ctx.quadraticCurveTo(waH * 0.8, bottomY - 18, waH * 0.6, bottomY - 12);
      ctx.lineTo(-waH * 0.6, bottomY - 12);
      ctx.quadraticCurveTo(-waH * 0.8, bottomY - 18, -waH * 0.74, bottomY - 46);
      ctx.closePath();
      ctx.fillStyle = rgba(INK, 0.12);
      ctx.fill();
      ctx.strokeStyle = rgba(INK, 0.35);
      ctx.lineWidth = 2.4;
      ctx.stroke();
      // drawstrings
      for (const sx of [-8, 8]) {
        outlinedCurve(ctx, () => { ctx.moveTo(sx, topY + 6); ctx.lineTo(sx * 1.1, topY + 42); }, 3.4, c.white, 2.2);
        ellipse(ctx, sx * 1.1, topY + 45, 4.6, 5.6, c.accent, INK, 2);
      }
    }
    break;
    case 'buttonShirt': {
      for (let i = 0; i < 4; i++) ellipse(ctx, 0, topY + 42 + i * 22, 4, 4, c.white, INK, 2);
      // pointed collar
      for (const side of [-1, 1] as const) {
        ctx.beginPath();
        ctx.moveTo(0, topY - 2);
        ctx.lineTo(side * 21, topY - 6);
        ctx.lineTo(side * 12, topY + 17);
        ctx.closePath();
        ctx.fillStyle = c.outfitLight;
        ctx.fill();
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2.8;
        ctx.stroke();
      }
      fillRoundRect(ctx, topH * 0.28, topY + 42, 19, 18, 4, rgba(INK, 0.14));
    }
    break;
    case 'alohaShirt': {
      for (let i = 0; i < 4; i++) ellipse(ctx, 0, topY + 38 + i * 23, 3.6, 3.6, c.white, INK, 1.8);
      for (const side of [-1, 1] as const) {
        ctx.beginPath();
        ctx.moveTo(0, topY - 2);
        ctx.lineTo(side * 22, topY - 8);
        ctx.lineTo(side * 11, topY + 15);
        ctx.closePath();
        ctx.fillStyle = c.outfitLight;
        ctx.fill();
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2.8;
        ctx.stroke();
      }
    }
    break;
    case 'apron': {
      // crossed shoulder straps + bib, in the apron colour
      for (const side of [-1, 1] as const) {
        limb(ctx, side * waH * 0.5, waistY - 14, side * topH * 0.55, topY - 4, 9, c.outfit, 2.8);
      }
      outlinedRoundRect(ctx, -waH * 0.86, waistY - 16, waH * 1.72, bottomY - waistY + 38, 9, c.outfit, OUTLINE);
      fillRoundRect(ctx, -waH * 0.36, waistY + 28, waH * 0.72, 22, 5, c.accent);
      line(ctx, -waH * 0.86, waistY - 14, waH * 0.86, waistY - 14, rgba(INK, 0.25), 2.4);
      ellipse(ctx, 0, waistY + 6, 4.6, 4.6, c.white, INK, 2);
    }
    break;
    case 'overalls': {
      // bib and straps
      for (const side of [-1, 1] as const) {
        limb(ctx, side * waH * 0.46, waistY - 12, side * topH * 0.56, topY - 4, 10, c.outfit, 2.8);
      }
      ctx.beginPath();
      ctx.moveTo(-waH * 0.7, topY + 36);
      ctx.lineTo(waH * 0.7, topY + 36);
      ctx.lineTo(hiH * 0.94, bottomY + 2);
      ctx.quadraticCurveTo(hiH * 0.98, bottomY + 6, hiH * 0.94, bottomY + 8);
      ctx.lineTo(-hiH * 0.94, bottomY + 8);
      ctx.quadraticCurveTo(-hiH * 0.98, bottomY + 6, -hiH * 0.94, bottomY + 2);
      ctx.closePath();
      ctx.fillStyle = c.outfit;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = OUTLINE;
      ctx.lineJoin = 'round';
      ctx.stroke();
      ellipse(ctx, -waH * 0.48, topY + 40, 5.4, 5.4, c.accent, INK, 2);
      ellipse(ctx, waH * 0.48, topY + 40, 5.4, 5.4, c.accent, INK, 2);
      outlinedRoundRect(ctx, -waH * 0.34, topY + 58, waH * 0.68, 26, 5, c.outfitLight, 2.2);
    }
    break;
    case 'chef': {
      // neckerchief
      ctx.beginPath();
      ctx.moveTo(-topH * 0.62, topY - 2);
      ctx.lineTo(0, topY + 28);
      ctx.lineTo(topH * 0.62, topY - 2);
      ctx.quadraticCurveTo(0, topY + 10, -topH * 0.62, topY - 2);
      ctx.closePath();
      ctx.fillStyle = c.accent;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.8;
      ctx.stroke();
      // double-breasted buttons
      for (let i = 0; i < 3; i++) {
        ellipse(ctx, -15, topY + 58 + i * 28, 4.6, 4.6, c.accent, INK, 2);
        ellipse(ctx, 15, topY + 58 + i * 28, 4.6, 4.6, c.accent, INK, 2);
      }
      line(ctx, 0, topY + 40, 0, bottomY - 8, rgba(INK, 0.22), 2.2);
      // waist tie
      line(ctx, -waH, bottomY - 18, waH, bottomY - 18, rgba(INK, 0.22), 4);
    }
    break;
    case 'schoolUniform': {
      // white collar and tie
      for (const side of [-1, 1] as const) {
        ctx.beginPath();
        ctx.moveTo(0, topY);
        ctx.lineTo(side * 22, topY - 5);
        ctx.lineTo(side * 9, topY + 22);
        ctx.closePath();
        ctx.fillStyle = c.white;
        ctx.fill();
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2.8;
        ctx.stroke();
      }
      // tie
      ctx.beginPath();
      ctx.moveTo(0, topY + 14);
      ctx.lineTo(8, topY + 24);
      ctx.lineTo(4, topY + 54);
      ctx.lineTo(0, topY + 62);
      ctx.lineTo(-4, topY + 54);
      ctx.lineTo(-8, topY + 24);
      ctx.closePath();
      ctx.fillStyle = c.accent;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.6;
      ctx.stroke();
      // V stripe
      for (const side of [-1, 1] as const) {
        line(ctx, side * 10, topY + 4, side * 2, topY + 32, c.accent, 4);
      }
    }
    break;
    case 'spaceSuit': {
      outlinedRoundRect(ctx, -waH * 0.62, topY + 42, waH * 1.24, 42, 8, c.outfitLight, 2.6);
      ellipse(ctx, -waH * 0.3, topY + 56, 5, 5, c.accent, INK, 1.8);
      ellipse(ctx, 0, topY + 56, 5, 5, '#FFD36E', INK, 1.8);
      fillRoundRect(ctx, -waH * 0.3, topY + 68, waH * 0.6, 6, 3, rgba(INK, 0.3));
      ellipse(ctx, 0, topY + 24, 25, 11, c.skinLight, INK, 3);
      ellipse(ctx, 0, topY + 24, 14, 5.5, c.outfitDark);
    }
    break;
    case 'sari': {
      // blouse neckline
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(0, topY - 2, 18, 11, 0, 0, Math.PI);
      ctx.fillStyle = c.skin;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.4;
      ctx.stroke();
      ctx.restore();
      // pallu drape from the right hip to the left shoulder
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(hiH * 0.78, waistY + 14);
      ctx.quadraticCurveTo(waH * 0.9, topY + 40, -topH * 0.78, topY - 8);
      ctx.lineTo(-topH * 0.44, topY - 6);
      ctx.quadraticCurveTo(waH * 0.7, topY + 26, hiH * 0.42, waistY + 18);
      ctx.closePath();
      ctx.fillStyle = c.accent;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = OUTLINE;
      ctx.lineJoin = 'round';
      ctx.stroke();
      line(ctx, hiH * 0.66, waistY + 12, -topH * 0.68, topY - 4, c.outfitLight, 3);
      ctx.restore();
      outlinedRoundRect(ctx, -waH - 2, waistY + 2, waH * 2 + 4, 8, 4, c.accentDark, 2.4);
    }
    break;
    case 'salwar': {
      // neckline and dupatta scarf
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(0, topY - 2, 15, 12, 0, 0, Math.PI);
      ctx.fillStyle = c.skin;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.4;
      ctx.stroke();
      ctx.restore();
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(-topH * 0.72, topY - 4);
      ctx.quadraticCurveTo(0, topY + 48, topH * 0.45, topY + 14);
      ctx.lineTo(topH * 0.62, topY + 24);
      ctx.quadraticCurveTo(0, topY + 72, -topH * 0.86, topY + 6);
      ctx.closePath();
      ctx.fillStyle = c.accent;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = OUTLINE;
      ctx.lineJoin = 'round';
      ctx.stroke();
      ctx.restore();
      for (let i = -2; i <= 2; i++) ellipse(ctx, i * 14, topY + 22 - Math.abs(i) * 2, 2.8, 2.8, c.outfitLight);
    }
    break;
    case 'hanfu': {
      // cross-collar bands
      ctx.save();
      torsoPath(ctx, topH, waH, hiH, topY, waistY, bottomY);
      ctx.clip();
      ctx.beginPath();
      ctx.moveTo(-20, topY - 6);
      ctx.lineTo(-6, topY - 6);
      ctx.lineTo(30, waistY + 6);
      ctx.lineTo(14, waistY + 6);
      ctx.closePath();
      ctx.fillStyle = c.white;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.6;
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(20, topY - 6);
      ctx.lineTo(6, topY - 6);
      ctx.lineTo(-18, waistY - 28);
      ctx.lineTo(-2, waistY - 28);
      ctx.closePath();
      ctx.fillStyle = c.accent;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.6;
      ctx.stroke();
      ctx.restore();
      // wide sash
      outlinedRoundRect(ctx, -waH - 4, waistY - 8, waH * 2 + 8, 18, 6, c.accent, OUTLINE);
      ellipse(ctx, 0, waistY + 1, 8, 8, c.accentLight, INK, 2.4);
      outlinedCurve(ctx, () => { ctx.moveTo(8, waistY + 8); ctx.quadraticCurveTo(20, waistY + 34, 14, waistY + 54); }, 5, c.accent, 2.4);
      ellipse(ctx, 14, waistY + 58, 5, 6, c.accentLight, INK, 2);
    }
    break;
    case 'huipil': {
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(0, topY - 2, 20, 12, 0, 0, Math.PI);
      ctx.fillStyle = c.skin;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.6;
      ctx.stroke();
      ctx.restore();
      // neckline embroidery
      for (let i = -3; i <= 3; i++) {
        diamond(ctx, i * 15, topY + 22 + Math.abs(i) * 2.5, 4.6, 6, c.accent);
      }
      for (const side of [-1, 1] as const) {
        ellipse(ctx, side * (topH - 4), topY + 54, 13, 13, c.accent, INK, 2.4);
        ellipse(ctx, side * (topH - 4), topY + 54, 6, 6, c.white);
      }
    }
    break;
    case 'dashiki': {
      // embroidered V neckline
      line(ctx, -14, topY - 2, 0, topY + 26, c.accent, 4.6);
      line(ctx, 14, topY - 2, 0, topY + 26, c.accent, 4.6);
      line(ctx, -14, topY - 2, 0, topY + 26, rgba(INK, 0.3), 1.4);
      line(ctx, 14, topY - 2, 0, topY + 26, rgba(INK, 0.3), 1.4);
      for (const side of [-1, 1] as const) {
        ellipse(ctx, side * 8, topY + 34, 2.8, 2.8, c.white);
      }
    }
    break;
    case 'thobe': {
      // collar and placket buttons
      outlinedRoundRect(ctx, -19, topY - 4, 38, 11, 5, c.outfitLight, 2.8);
      for (let i = 0; i < 3; i++) ellipse(ctx, 0, topY + 34 + i * 24, 3.4, 3.4, c.accent, INK, 1.8);
      for (const side of [-1, 1] as const) {
        ctx.beginPath();
        ctx.arc(side * 26, topY + 16, 9, side === 1 ? Math.PI * 0.6 : 0.4, side === 1 ? Math.PI * 1.2 : Math.PI * 1.9);
        ctx.strokeStyle = c.accent;
        ctx.lineWidth = 2.6;
        ctx.stroke();
      }
    }
    break;
    case 'abaya': {
      // front trim and belt
      line(ctx, 0, topY + 4, 0, bottomY, c.accent, 3.6);
      outlinedRoundRect(ctx, -waH - 3, waistY - 4, waH * 2 + 6, 10, 5, c.accent, 2.6);
      ellipse(ctx, 0, waistY + 1, 5, 5, c.accentLight, INK, 2);
    }
    break;
    case 'ribbonSkirt': {
      // shawl triangles over the shoulders
      for (const side of [-1, 1] as const) {
        ctx.beginPath();
        ctx.moveTo(side * topH * 0.96, topY - 2);
        ctx.lineTo(side * topH * 0.2, topY - 6);
        ctx.quadraticCurveTo(side * topH * 0.5, topY + 34, side * topH * 0.94, topY + 36);
        ctx.closePath();
        ctx.fillStyle = c.accent;
        ctx.fill();
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2.8;
        ctx.stroke();
      }
      ellipse(ctx, 0, topY + 20, 8, 8, '#FFD36E', INK, 2.4);
    }
    break;
    default:
      break;
  }
}

// ---------------------------------------------------------------------------
// Neck, hood and arms
// ---------------------------------------------------------------------------

export function drawNeck(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const y = r.shoulderY + r.bodyDy;

  if (r.traits.outfit === 'hoodie') {
    // Hood sits behind the neck and over the shoulders.
    ctx.beginPath();
    ctx.moveTo(-r.shoulderHalf * 0.82, y + 4);
    ctx.quadraticCurveTo(-r.shoulderHalf * 0.6, y - 30, 0, y - 26);
    ctx.quadraticCurveTo(r.shoulderHalf * 0.6, y - 30, r.shoulderHalf * 0.82, y + 4);
    ctx.quadraticCurveTo(0, y + 26, -r.shoulderHalf * 0.82, y + 4);
    ctx.closePath();
    ctx.fillStyle = c.outfitDark;
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = OUTLINE;
    ctx.lineJoin = 'round';
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(-r.shoulderHalf * 0.6, y + 2);
    ctx.quadraticCurveTo(0, y - 12, r.shoulderHalf * 0.6, y + 2);
    ctx.strokeStyle = rgba(INK, 0.3);
    ctx.lineWidth = 2.4;
    ctx.stroke();
  }

  if (r.species === 'robot') {
    const yTop = y - 26;
    outlinedRoundRect(ctx, -15, yTop, 30, 26, 6, darken(c.skin, 0.12), OUTLINE);
    for (let i = 0; i < 3; i++) line(ctx, -12, yTop + 7 + i * 6, 12, yTop + 7 + i * 6, rgba(INK, 0.3), 2);
    return;
  }

  const neckW = r.kind === 'human' ? 24 : 28;
  const neck = ctx.createLinearGradient(-neckW / 2, 0, neckW / 2, 0);
  neck.addColorStop(0, c.skinDark);
  neck.addColorStop(0.45, c.skin);
  neck.addColorStop(1, c.skin);
  outlinedRoundRect(ctx, -neckW / 2, y - 22, neckW, 34, 10, neck, OUTLINE);
  // soft shadow under the chin
  fillRoundRect(ctx, -neckW / 2 + 3, y - 22, neckW - 6, 12, 6, rgba(INK, 0.18));
}

function armPose(r: Rig, side: -1 | 1): { raise: number; bend: number } {
  const t = r.t;
  const rest = {
    raise: 0.16 + Math.sin(t * 1.7 + side) * 0.035 + (side === 1 && r.speaking ? r.talking * 0.22 : 0),
    bend: 0.12 + (side === 1 && r.speaking ? r.talking * 0.4 : 0),
  };
  type ArmPose = Gesture | 'surprised' | 'scared';
  let g: ArmPose = r.gesture;
  if (g === 'none') {
    if (r.emotion === 'thinking') g = 'think';
    else if (r.emotion === 'surprised') g = 'surprised';
    else if (r.emotion === 'scared') g = 'scared';
  }
  switch (g) {
    case 'wave':
      return side === 1 ? { raise: 2.3 + Math.sin(t * 9) * 0.13, bend: 0.28 + Math.sin(t * 9 + 0.9) * 0.2 } : rest;
    case 'cheer':
      return { raise: 2.5 + Math.sin(t * 6 + side * 0.6) * 0.1, bend: 0.16 };
    case 'point':
      return side === 1 ? { raise: 1.55 + Math.sin(t * 3) * 0.03, bend: 0.02 } : rest;
    case 'shrug':
      return { raise: 0.76, bend: 1.05 + Math.sin(t * 4) * 0.05 };
    case 'hip':
      return { raise: 0.72, bend: -0.9 };
    case 'think':
      return side === 1 ? { raise: 1.85 + Math.sin(t * 2) * 0.04, bend: 1.3 } : { raise: 0.14, bend: 0.25 };
    case 'dance':
      return { raise: 1.75 + 0.65 * Math.sin(t * 6 + side * 1.3), bend: 0.55 + 0.25 * Math.sin(t * 6 + side) };
    case 'surprised':
      return { raise: 1.1, bend: 0.85 };
    case 'scared':
      return { raise: 2.15 + Math.sin(t * 12) * 0.03, bend: 1.1 };
    case 'nod':
      return { raise: rest.raise, bend: 0.15 + (side === 1 ? 0.25 : 0) };
    default:
      return rest;
  }
}

const LONG_SLEEVES = new Set(['hoodie', 'chef', 'schoolUniform', 'spaceSuit', 'salwar', 'hanfu', 'thobe', 'abaya', 'ribbonSkirt']);

export function drawArms(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const outfit = r.traits.outfit;
  const pivotY = r.shoulderY + r.bodyDy + 16;

  if (r.species === 'bird') {
    // Wings take the place of arms.
    for (const side of [-1, 1] as const) {
      const pose = armPose(r, side);
      ctx.save();
      ctx.translate(side * (r.shoulderHalf + 2), pivotY - 6);
      ctx.rotate(-side * pose.raise);
      // main wing
      ellipse(ctx, side * 6, 34, r.armW + 3, 42, c.skin, INK, OUTLINE);
      // layered feathers at the tip
      for (let i = 0; i < 3; i++) {
        ctx.save();
        ctx.translate(side * 8, 58);
        ctx.rotate(side * (0.15 + i * 0.24));
        ellipse(ctx, side * 2, 8 + i * 2, 8, 23, i === 1 ? c.hair : c.skinDark, INK, 2.6);
        ctx.restore();
      }
      // soft highlight
      ellipse(ctx, side * 8, 20, 8, 16, rgba('#FFFFFF', 0.16));
      ctx.restore();
    }
    return;
  }

  const longSleeve = LONG_SLEEVES.has(outfit);
  const sleeveColor = outfit === 'apron' || outfit === 'overalls' ? c.accent : c.outfit;

  for (const side of [-1, 1] as const) {
    const pose = armPose(r, side);
    const shrug = (r.gesture === 'shrug' || (r.gesture === 'none' && r.emotion === 'surprised')) ? -5 : 0;
    const pivotX = side * (r.shoulderHalf - 1);

    ctx.save();
    ctx.translate(pivotX, pivotY + shrug);
    ctx.rotate(-side * pose.raise);

    let upperY = 0;
    if (r.species === 'robot') {
      // Shoulder joint, metal upper arm and elbow joint.
      ellipse(ctx, 0, 0, r.armW * 0.7, r.armW * 0.7, c.skin, INK, OUTLINE);
      ellipse(ctx, 0, 0, r.armW * 0.26, r.armW * 0.26, c.accent);
      limb(ctx, 0, 6, 0, 42, r.armW - 2, c.skin, OUTLINE);
      upperY = 50;
    } else {
      // Upper arm.
      limb(ctx, 0, 0, 0, 52, r.armW - 0.5, longSleeve ? sleeveColor : c.skin, OUTLINE);
      if (!longSleeve) {
        // Short sleeve cap.
        ctx.save();
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(0, 1);
        ctx.lineTo(0, 23);
        ctx.strokeStyle = INK;
        ctx.lineWidth = r.armW + 8;
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(0, 1);
        ctx.lineTo(0, 23);
        ctx.strokeStyle = sleeveColor;
        ctx.lineWidth = r.armW + 1.6;
        ctx.stroke();
        ctx.restore();
        // sleeve trim
        line(ctx, -(r.armW + 1.6) / 2, 22, (r.armW + 1.6) / 2, 22, rgba(INK, 0.22), 2);
      }
      upperY = 52;
    }

    ctx.translate(0, upperY);
    ctx.rotate(-side * pose.bend);

    if (r.species === 'robot') {
      limb(ctx, 0, 0, 0, 40, r.armW - 3, c.skin, OUTLINE);
      ellipse(ctx, 0, 38, r.armW * 0.62, r.armW * 0.62, c.accent, INK, OUTLINE);
      ellipse(ctx, 0, 38, r.armW * 0.25, r.armW * 0.25, c.skin, INK, 2);
    } else {
      limb(ctx, 0, 0, 0, 43, r.armW - 2, longSleeve ? sleeveColor : c.skin, OUTLINE);
      if (longSleeve) {
        // Cuff.
        const cuffColor = outfit === 'spaceSuit' || outfit === 'schoolUniform' ? c.accent : c.outfitDark;
        line(ctx, -(r.armW - 2) / 2 + 1, 33, (r.armW - 2) / 2 - 1, 33, cuffColor, 5);
        line(ctx, -(r.armW - 2) / 2 + 1, 33, (r.armW - 2) / 2 - 1, 33, rgba(INK, 0.35), 1.5);
      }
      // Hand.
      const handR = 11.6;
      ellipse(ctx, 0, 50, handR, handR + 0.6, c.skin, INK, OUTLINE);
      // thumb
      ellipse(ctx, side * -handR * 0.72, 46, 4.6, 6, c.skin, INK, 2.4);
      ellipse(ctx, -2.5, 47, 4.2, 4, rgba('#FFFFFF', 0.16));
    }
    ctx.restore();
  }
}

export const BODY_RENDER_KIT = { limb, outlinedCurve, torsoPath, diamond, flower, clamp };
