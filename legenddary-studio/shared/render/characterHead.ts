// Heads, faces, hair and headwear for the cartoon renderer (normalised head space).
// Local head space: centre (0, 0), face roughly 110 wide and 112 tall.
import {
  INK,
  clamp,
  darken,
  ellipse,
  fillRoundRect,
  fillStar,
  heartPath,
  lighten,
  line,
  outlinedRoundRect,
  rgba,
  sparkle,
  strokeRoundRect,
} from './draw.js';
import type { Rig } from './rig.js';

const OUTLINE = 3.2;

// ---------------------------------------------------------------------------
// Orchestrator
// ---------------------------------------------------------------------------

export function drawHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  ctx.save();
  ctx.translate(0, r.headCY + (r.gesture === 'nod' ? Math.sin(r.t * 5) * 3.5 : 0));
  const tilt =
    Math.sin(r.t * 1.2) * 0.025 +
    (r.speaking ? Math.sin(r.t * 6.2) * 0.025 + r.talking * 0.02 : 0) +
    (r.emotion === 'sad' ? 0.05 : 0) +
    (r.emotion === 'thinking' || r.gesture === 'think' ? 0.07 : 0) +
    (r.gesture === 'nod' ? Math.sin(r.t * 5) * 0.03 : 0);
  ctx.rotate(tilt);
  ctx.scale(r.headScale * r.headX, r.headScale * r.headY);
  if (r.kind === 'human') drawHumanHead(ctx, r);
  else drawSpeciesHead(ctx, r);
  ctx.restore();
}

function headPath(ctx: CanvasRenderingContext2D, rx = 55, ry = 56): void {
  ctx.beginPath();
  ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
}

// ---------------------------------------------------------------------------
// Shared face parts
// ---------------------------------------------------------------------------

function drawEyes(
  ctx: CanvasRenderingContext2D,
  r: Rig,
  opts: { dx?: number; dy?: number; w?: number; h?: number; sillyWink?: boolean; scale?: number } = {},
): void {
  const dx = opts.dx ?? 19.5;
  const dy = opts.dy ?? -4;
  const w = (opts.w ?? 10.8) * (r.child ? 1.08 : 1) * (opts.scale ?? 1);
  const h = (opts.h ?? 13.6) * (r.child ? 1.06 : 1) * (opts.scale ?? 1);
  const e = r.emotion;
  const lookX = clamp(r.lookDir + (e === 'thinking' ? 0.35 : 0), -1, 1);
  const lookY = e === 'thinking' ? -0.55 : e === 'sad' ? 0.45 : e === 'scared' ? -0.1 : 0;
  const excited = e === 'excited';
  const pupilR = w * (e === 'scared' ? 0.42 : excited ? 0.5 : 0.56);

  for (const side of [-1, 1] as const) {
    const ex = side * dx;
    let open = 1 - r.blink;
    if (opts.sillyWink && side === 1) open = 0.08 + (r.speaking ? Math.abs(Math.sin(r.t * 7)) * 0.12 : 0);

    if (open < 0.24) {
      // Closed eye: a soft happy line.
      ctx.beginPath();
      ctx.arc(ex, dy - 1.5, w * 0.94, Math.PI * 0.12, Math.PI * 0.88);
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.5;
      ctx.lineCap = 'round';
      ctx.stroke();
      continue;
    }

    const eh = Math.max(1.4, h * open);
    // Eye white.
    ellipse(ctx, ex, dy, w, eh, '#FFFFFF', INK, 3.0);
    // Pupil, clipped inside the eye white.
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(ex, dy, w - 1.6, eh - 1.6, 0, 0, Math.PI * 2);
    ctx.clip();
    const px = ex + lookX * w * 0.36 + side * 0.8;
    const py = dy + lookY * h * 0.3;
    ellipse(ctx, px, py, pupilR, pupilR * 1.04, '#2A2145');
    ellipse(ctx, px - pupilR * 0.3, py - pupilR * 0.36, pupilR * 0.34, pupilR * 0.34, '#FFFFFF');
    if (excited) ellipse(ctx, px + pupilR * 0.38, py + pupilR * 0.3, pupilR * 0.2, pupilR * 0.2, '#FFFFFF');
    ctx.restore();
    // Thick upper lash.
    ctx.beginPath();
    ctx.ellipse(ex, dy, w, eh, 0, Math.PI * 1.04, Math.PI * 1.96);
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.6;
    ctx.lineCap = 'round';
    ctx.stroke();
  }
}

function drawBrows(ctx: CanvasRenderingContext2D, r: Rig, opts: { dx?: number; y?: number; width?: number; scale?: number } = {}): void {
  const dx = opts.dx ?? 19.5;
  const baseY = opts.y ?? -25;
  const bw = (opts.width ?? 10.5) * (opts.scale ?? 1);
  const e = r.emotion;
  const thinking = e === 'thinking' || r.gesture === 'think';
  for (const side of [-1, 1] as const) {
    let yOff = 0;
    let tilt = 0;
    if (e === 'surprised') yOff = -8;
    else if (e === 'excited') yOff = -5;
    else if (e === 'happy' || e === 'silly') yOff = -3;
    else if (e === 'scared') yOff = -6;
    else if (e === 'sad') tilt = -6; // inner end higher
    else if (e === 'angry') tilt = 6; // inner end lower
    if (thinking && side === -1) yOff = -5;
    if (thinking && side === 1) yOff = 1;

    const outerX = side * (dx + bw);
    const innerX = side * (dx - bw * 0.85);
    const outerY = baseY + yOff - tilt * 0.4;
    const innerY = baseY + yOff + tilt * 0.65;
    ctx.beginPath();
    ctx.moveTo(outerX, outerY);
    ctx.quadraticCurveTo(side * dx, (outerY + innerY) / 2 - 3.2, innerX, innerY);
    ctx.strokeStyle = r.colors.hair !== '#F7F3EA' && r.kind === 'human' ? darken(r.colors.hair, 0.25) : INK;
    ctx.globalAlpha *= 0.9;
    ctx.lineWidth = 3.4;
    ctx.lineCap = 'round';
    ctx.stroke();
    ctx.globalAlpha /= 0.9;
  }
}

function drawBlush(ctx: CanvasRenderingContext2D, r: Rig, y = 11): void {
  if (r.emotion === 'happy' || r.emotion === 'excited' || r.emotion === 'silly') {
    for (const side of [-1, 1] as const) {
      ellipse(ctx, side * 32, y, 10, 5.6, rgba('#FF7A8A', r.kind === 'human' ? 0.24 : 0.18));
    }
  }
}

function drawHumanMouth(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const open = r.speaking ? r.talking : 0;
  const e = r.emotion;
  const y = 20;

  if (open > 0.08) {
    const mw = 14 + open * 8 + (e === 'excited' ? 2 : 0);
    const mh = 4 + open * 15;
    ctx.beginPath();
    ctx.ellipse(0, y + 4 + open * 2, mw, mh, 0, 0, Math.PI * 2);
    ctx.fillStyle = c.mouth;
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3.0;
    ctx.stroke();
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(0, y + 4 + open * 2, mw - 1.6, mh - 1.6, 0, 0, Math.PI * 2);
    ctx.clip();
    // tongue
    ellipse(ctx, 2, y + 4 + open * 2 + mh * 0.55, mw * 0.56, mh * 0.62, c.tongue);
    // top teeth
    if (open > 0.45) fillRoundRect(ctx, -mw * 0.55, y + 4 + open * 2 - mh, mw * 1.1, mh * 0.44, 3, c.white);
    ctx.restore();
    return;
  }

  ctx.save();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.3;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  switch (e) {
    case 'happy':
    case 'excited': {
      ctx.beginPath();
      ctx.arc(0, y - 4, e === 'excited' ? 16 : 14, Math.PI * 0.16, Math.PI * 0.84);
      ctx.stroke();
      if (e === 'excited') {
        ctx.beginPath();
        ctx.moveTo(-12, y + 4);
        ctx.quadraticCurveTo(0, y + 19, 12, y + 4);
        ctx.closePath();
        ctx.fillStyle = c.mouth;
        ctx.fill();
        ctx.stroke();
        ellipse(ctx, 0, y + 11, 6, 3.6, c.tongue);
      }
      break;
    }
    case 'sad': {
      ctx.beginPath();
      ctx.arc(0, y + 14, 12, Math.PI * 1.16, Math.PI * 1.84);
      ctx.stroke();
      break;
    }
    case 'angry': {
      ctx.beginPath();
      ctx.moveTo(-12, y + 8);
      ctx.quadraticCurveTo(0, y + 3, 12, y + 8);
      ctx.stroke();
      break;
    }
    case 'surprised': {
      ellipse(ctx, 0, y + 4, 8, 10, c.mouth, INK, 3.0);
      break;
    }
    case 'scared': {
      ctx.beginPath();
      ctx.moveTo(-13, y + 7);
      ctx.quadraticCurveTo(-7, y + 1, 0, y + 7);
      ctx.quadraticCurveTo(7, y + 13, 13, y + 6);
      ctx.stroke();
      break;
    }
    case 'thinking': {
      ctx.beginPath();
      ctx.moveTo(-9, y + 7);
      ctx.quadraticCurveTo(1, y + 5, 12, y + 9);
      ctx.stroke();
      break;
    }
    case 'silly': {
      ctx.beginPath();
      ctx.arc(0, y - 4, 14, Math.PI * 0.14, Math.PI * 0.86);
      ctx.stroke();
      // tongue poking out
      ctx.beginPath();
      ctx.moveTo(-5, y + 6);
      ctx.quadraticCurveTo(-6, y + 21, 0, y + 22);
      ctx.quadraticCurveTo(7, y + 21, 6, y + 6);
      ctx.closePath();
      ctx.fillStyle = c.tongue;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.8;
      ctx.stroke();
      line(ctx, 0, y + 8, 0, y + 18, rgba(INK, 0.3), 2);
      break;
    }
    default: {
      ctx.beginPath();
      ctx.moveTo(-10, y + 6);
      ctx.quadraticCurveTo(0, y + 11, 10, y + 6);
      ctx.stroke();
      break;
    }
  }
  ctx.restore();
}

function drawNose(ctx: CanvasRenderingContext2D, r: Rig): void {
  ctx.save();
  ctx.strokeStyle = rgba(INK, 0.55);
  ctx.lineWidth = 2.8;
  ctx.lineCap = 'round';
  ctx.beginPath();
  ctx.moveTo(-1, 6);
  ctx.quadraticCurveTo(3, 11, 5, 13);
  ctx.quadraticCurveTo(2, 17, -3, 15);
  ctx.stroke();
  ctx.restore();
}

function drawFreckles(ctx: CanvasRenderingContext2D, r: Rig): void {
  const seed = (r.ch.id + r.ch.name).split('').reduce((a, c) => a + c.charCodeAt(0), 0);
  if (seed % 3 !== 0) return;
  for (const [fx, fy] of [[-16, 8], [-10, 11], [-20, 12], [12, 9], [18, 11], [8, 12]] as const) {
    ellipse(ctx, fx, fy, 1.6, 1.5, rgba(INK, 0.24));
  }
}

function drawAgeLines(ctx: CanvasRenderingContext2D, r: Rig): void {
  if (r.traits.age < 58 || r.kind !== 'human') return;
  ctx.save();
  ctx.strokeStyle = rgba(INK, 0.26);
  ctx.lineWidth = 2.2;
  ctx.lineCap = 'round';
  for (const side of [-1, 1] as const) {
    ctx.beginPath();
    ctx.moveTo(side * 42, 2);
    ctx.lineTo(side * 46, 6);
    ctx.moveTo(side * 42, 10);
    ctx.lineTo(side * 45, 12);
    ctx.stroke();
  }
  ctx.restore();
}

function drawEars(ctx: CanvasRenderingContext2D, r: Rig, y = 5): void {
  const c = r.colors;
  for (const side of [-1, 1] as const) {
    ellipse(ctx, side * 52, y, 10.5, 14.5, c.skin, INK, OUTLINE);
    ctx.beginPath();
    ctx.arc(side * 52, y + 1, 5.5, Math.PI * 0.35, Math.PI * 1.25, side === -1);
    ctx.strokeStyle = rgba(INK, 0.35);
    ctx.lineWidth = 2.4;
    ctx.stroke();
  }
}

// ---------------------------------------------------------------------------
// Human hair
// ---------------------------------------------------------------------------

function hairStrand(ctx: CanvasRenderingContext2D, r: Rig, x: number, y: number, w: number, h: number, rot = 0): void {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(rot);
  ctx.beginPath();
  ctx.ellipse(0, 0, w, h, 0, 0, Math.PI * 2);
  ctx.fillStyle = r.colors.hair;
  ctx.fill();
  ctx.strokeStyle = rgba(INK, 0.55);
  ctx.lineWidth = 2.6;
  ctx.stroke();
  ctx.restore();
}

function drawHairBack(ctx: CanvasRenderingContext2D, r: Rig): void {
  const style = r.traits.hairStyle;
  const c = r.colors;
  const hair = c.hair;
  ctx.save();
  ctx.fillStyle = hair;
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';

  if (style === 'afro') {
    ellipse(ctx, 0, -14, 76, 72, hair, INK, OUTLINE);
    for (let i = 0; i < 13; i++) {
      const a = -Math.PI + (i / 12) * Math.PI * 2;
      ellipse(ctx, Math.cos(a) * 63, -10 + Math.sin(a) * 57, 17, 17, hair, rgba(INK, 0.45), 2.4);
    }
    // fill the middle so the head has a solid backdrop
    ellipse(ctx, 0, -8, 61, 54, hair);
  } else if (style === 'long' || style === 'waves') {
    ctx.beginPath();
    ctx.moveTo(-56, -20);
    ctx.quadraticCurveTo(-70, 10, -70, 46);
    if (style === 'waves') {
      ctx.quadraticCurveTo(-84, 64, -66, 82);
      ctx.quadraticCurveTo(-52, 96, -38, 84);
      ctx.quadraticCurveTo(-20, 100, 0, 84);
      ctx.quadraticCurveTo(20, 100, 38, 84);
      ctx.quadraticCurveTo(52, 96, 66, 82);
      ctx.quadraticCurveTo(84, 64, 70, 46);
    } else {
      ctx.quadraticCurveTo(-76, 84, -48, 88);
      ctx.quadraticCurveTo(0, 94, 48, 88);
      ctx.quadraticCurveTo(76, 84, 70, 46);
    }
    ctx.quadraticCurveTo(70, 10, 56, -20);
    ctx.quadraticCurveTo(0, -78, -56, -20);
    ctx.closePath();
    ctx.fillStyle = hair;
    ctx.fill();
    ctx.stroke();
    // texture strokes
    ctx.strokeStyle = rgba('#FFFFFF', 0.2);
    ctx.lineWidth = 3;
    for (const sx of [-46, -20, 22, 48]) {
      ctx.beginPath();
      ctx.moveTo(sx, 6);
      ctx.quadraticCurveTo(sx + (style === 'waves' ? Math.sin(sx) * 10 : 2), 44, sx * 0.86, 74);
      ctx.stroke();
    }
  } else if (style === 'bob') {
    ctx.beginPath();
    ctx.moveTo(-57, -18);
    ctx.quadraticCurveTo(-72, 2, -64, 38);
    ctx.quadraticCurveTo(-54, 50, -34, 42);
    ctx.lineTo(34, 42);
    ctx.quadraticCurveTo(54, 50, 64, 38);
    ctx.quadraticCurveTo(72, 2, 57, -18);
    ctx.quadraticCurveTo(0, -78, -57, -18);
    ctx.closePath();
    ctx.fillStyle = hair;
    ctx.fill();
    ctx.stroke();
  } else if (style === 'ponytail') {
    // tail behind the right side
    const sway = Math.sin(r.t * 2.2) * 4;
    ctx.beginPath();
    ctx.moveTo(46, -30);
    ctx.quadraticCurveTo(86 + sway, -10, 84 + sway, 34);
    ctx.quadraticCurveTo(82 + sway * 0.5, 76, 66 + sway, 86);
    ctx.quadraticCurveTo(64, 60, 58, 34);
    ctx.quadraticCurveTo(56, 4, 36, -14);
    ctx.closePath();
    ctx.fillStyle = hair;
    ctx.fill();
    ctx.stroke();
    ctx.strokeStyle = rgba('#FFFFFF', 0.2);
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(58, -8);
    ctx.quadraticCurveTo(76, 26, 72, 66);
    ctx.stroke();
  } else if (style === 'braids') {
    for (const side of [-1, 1] as const) {
      const sway = Math.sin(r.t * 2 + side) * 2;
      for (let i = 0; i < 6; i++) {
        const bx = side * (55 + i * 2.2 + sway * (i / 6));
        const by = 2 + i * 15;
        ellipse(ctx, bx, by, 11 - i * 0.6, 11.5, i % 2 ? c.hairDark : hair, INK, 2.6);
      }
      ellipse(ctx, side * (55 + 12 + sway), 93, 5.5, 5.5, c.accent, INK, 2.2);
    }
  } else if (style === 'locs') {
    for (const side of [-1, 1] as const) {
      for (let k = 0; k < 3; k++) {
        const bx = side * (48 + k * 9);
        const len = 82 - k * 8;
        const sway = Math.sin(r.t * 1.8 + k + side) * 2.5;
        ctx.save();
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(bx, 0);
        ctx.quadraticCurveTo(bx + side * 5 + sway, len * 0.5, bx + side * 2 + sway, len);
        ctx.strokeStyle = INK;
        ctx.lineWidth = 17;
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(bx, 0);
        ctx.quadraticCurveTo(bx + side * 5 + sway, len * 0.5, bx + side * 2 + sway, len);
        ctx.strokeStyle = hair;
        ctx.lineWidth = 11;
        ctx.stroke();
        ctx.restore();
      }
    }
  } else if (style === 'curly' || style === 'coily') {
    const rad = style === 'curly' ? 17 : 12;
    const count = style === 'curly' ? 9 : 13;
    for (let i = 0; i < count; i++) {
      const a = -Math.PI * 1.08 + (i / (count - 1)) * Math.PI * 1.16;
      ellipse(ctx, Math.cos(a) * 52, -14 + Math.sin(a) * 42, rad, rad, i % 2 ? hair : c.hairDark, rgba(INK, 0.5), 2.4);
    }
  } else if (style === 'bun') {
    ellipse(ctx, 0, -72, 24, 22, hair, INK, OUTLINE);
    ctx.beginPath();
    ctx.arc(0, -72, 13, 0.3, Math.PI * 1.5);
    ctx.strokeStyle = rgba('#FFFFFF', 0.22);
    ctx.lineWidth = 3;
    ctx.stroke();
  }
  ctx.restore();
}

function drawHairFront(ctx: CanvasRenderingContext2D, r: Rig): void {
  const style = r.traits.hairStyle;
  const texture = r.traits.hairTexture;
  const c = r.colors;
  const hair = c.hair;
  if (style === 'bald') {
    ctx.save();
    ctx.strokeStyle = rgba('#FFFFFF', 0.28);
    ctx.lineWidth = 4;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.arc(0, -8, 34, Math.PI * 1.15, Math.PI * 1.42);
    ctx.stroke();
    ctx.restore();
    return;
  }

  ctx.save();
  ctx.fillStyle = hair;
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';

  if (style === 'buzz') {
    ctx.beginPath();
    ctx.ellipse(0, -22, 54, 36, 0, Math.PI, Math.PI * 2);
    ctx.quadraticCurveTo(30, -18, 0, -22);
    ctx.quadraticCurveTo(-30, -18, -54, -22);
    ctx.closePath();
    ctx.fillStyle = hair;
    ctx.globalAlpha *= 0.92;
    ctx.fill();
    ctx.globalAlpha /= 0.92;
    ctx.stroke();
    // tiny stubble dots
    for (let i = -4; i <= 4; i++) ellipse(ctx, i * 10, -32 - (4 - Math.abs(i)) * 3, 1.4, 1.4, rgba(INK, 0.25));
    ctx.restore();
    return;
  }

  if (style === 'curly' || style === 'coily' || style === 'afro') {
    const rad = style === 'afro' ? 20 : style === 'curly' ? 15 : 11;
    const count = style === 'afro' ? 8 : style === 'curly' ? 10 : 12;
    for (let i = 0; i < count; i++) {
      const p = i / (count - 1);
      const a = -Math.PI * 1.05 + p * Math.PI * 1.1;
      const cx = Math.cos(a) * 54;
      const cy = -8 + Math.sin(a) * 50;
      ellipse(ctx, cx, cy, rad, rad * 0.94, i % 2 ? hair : c.hairLight, INK, 2.8);
      if (style === 'coily' || texture === 'coily') {
        ctx.beginPath();
        ctx.arc(cx, cy, rad * 0.45, 0.2, Math.PI * 1.4);
        ctx.strokeStyle = rgba(INK, 0.25);
        ctx.lineWidth = 2;
        ctx.stroke();
      }
    }
    ctx.restore();
    return;
  }

  // Base cap for short, pixie, long, waves, bob, bun, ponytail, braids, locs.
  ctx.beginPath();
  ctx.moveTo(-56, -2);
  ctx.bezierCurveTo(-60, -54, -34, -74, 0, -74);
  ctx.bezierCurveTo(34, -74, 60, -54, 56, -2);
  ctx.quadraticCurveTo(48, -20, 30, -24);

  if (style === 'pixie') {
    ctx.quadraticCurveTo(18, -16, 40, -12);
    ctx.quadraticCurveTo(14, -8, -8, -24);
    ctx.quadraticCurveTo(-34, -18, -56, -2);
  } else if (style === 'bob') {
    ctx.quadraticCurveTo(24, -34, 48, -18);
    ctx.quadraticCurveTo(22, -12, -8, -30);
    ctx.quadraticCurveTo(-34, -22, -56, -2);
  } else if (style === 'long' || style === 'waves' || style === 'ponytail' || style === 'bun') {
    ctx.quadraticCurveTo(30, -44, 46, -16);
    ctx.quadraticCurveTo(20, -30, -10, -27);
    ctx.quadraticCurveTo(-36, -22, -56, -2);
  } else if (style === 'braids' || style === 'locs') {
    ctx.quadraticCurveTo(34, -30, 50, -10);
    ctx.quadraticCurveTo(24, -34, 0, -28);
    ctx.quadraticCurveTo(-24, -34, -50, -10);
    ctx.quadraticCurveTo(-38, -28, -56, -2);
  } else {
    // short
    ctx.quadraticCurveTo(30, -30, 52, -10);
    ctx.quadraticCurveTo(26, -36, 2, -27);
    ctx.quadraticCurveTo(-26, -28, -56, -2);
  }
  ctx.closePath();
  ctx.fillStyle = hair;
  ctx.fill();
  ctx.stroke();

  // Texture details.
  if (texture === 'wavy' || style === 'waves') {
    ctx.strokeStyle = rgba('#FFFFFF', 0.24);
    ctx.lineWidth = 3;
    ctx.lineCap = 'round';
    for (const [sx, sy, len] of [[-32, -48, 24], [0, -58, 24], [30, -48, 22]] as const) {
      ctx.beginPath();
      ctx.moveTo(sx, sy);
      ctx.quadraticCurveTo(sx + 8, sy + len * 0.4, sx + 2, sy + len * 0.75);
      ctx.quadraticCurveTo(sx - 4, sy + len, sx + 4, sy + len * 1.2);
      ctx.stroke();
    }
  } else if (texture === 'curly') {
    ctx.strokeStyle = rgba(INK, 0.25);
    ctx.lineWidth = 2.2;
    for (const [sx, sy] of [[-30, -42], [-8, -52], [18, -48], [36, -36]] as const) {
      ctx.beginPath();
      ctx.arc(sx, sy, 6, 0.2, Math.PI * 1.4);
      ctx.stroke();
    }
  } else {
    // sleek shine
    ctx.strokeStyle = rgba('#FFFFFF', 0.26);
    ctx.lineWidth = 4;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.arc(0, -10, 42, Math.PI * 1.15, Math.PI * 1.45);
    ctx.stroke();
  }

  if (style === 'ponytail') {
    ellipse(ctx, 50, -36, 9, 12, c.accent, INK, 2.6);
  }
  if (style === 'braids' || style === 'locs') {
    ellipse(ctx, 0, -70, 5.5, 5.5, c.accent, INK, 2.2);
  }
  ctx.restore();
}

// ---------------------------------------------------------------------------
// Human head
// ---------------------------------------------------------------------------

function drawHijabBack(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const color = c.accent;
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(-58, -40);
  ctx.quadraticCurveTo(-82, -6, -78, 46);
  ctx.quadraticCurveTo(-88, 88, -62, 104);
  ctx.quadraticCurveTo(-26, 116, 0, 102);
  ctx.quadraticCurveTo(26, 116, 62, 104);
  ctx.quadraticCurveTo(88, 88, 78, 46);
  ctx.quadraticCurveTo(82, -6, 58, -40);
  ctx.quadraticCurveTo(0, -82, -58, -40);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.stroke();
  ctx.restore();
}

function drawHijabFront(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  ctx.save();
  // Frame around the face, leaving an oval opening.
  ctx.beginPath();
  ctx.ellipse(0, -2, 57, 58, 0, 0, Math.PI * 2);
  ctx.ellipse(0, 3, 45, 48, 0, 0, Math.PI * 2, true);
  ctx.fillStyle = c.accent;
  ctx.fill('evenodd');
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.ellipse(0, 3, 45, 48, 0, Math.PI * 0.08, Math.PI * 0.92);
  ctx.stroke();
  // folds
  ctx.beginPath();
  ctx.moveTo(-52, 22);
  ctx.quadraticCurveTo(-68, 56, -54, 88);
  ctx.moveTo(52, 22);
  ctx.quadraticCurveTo(68, 56, 54, 88);
  ctx.strokeStyle = rgba(INK, 0.28);
  ctx.lineWidth = 2.8;
  ctx.stroke();
  ctx.restore();
}

function drawHeadwrap(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  ctx.save();
  // wrap dome
  ctx.beginPath();
  ctx.moveTo(-58, -18);
  ctx.quadraticCurveTo(-66, -66, 0, -78);
  ctx.quadraticCurveTo(66, -66, 58, -18);
  ctx.quadraticCurveTo(28, -36, 0, -34);
  ctx.quadraticCurveTo(-28, -36, -58, -18);
  ctx.closePath();
  ctx.fillStyle = c.accent;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.stroke();
  // bands
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(-58, -18);
  ctx.quadraticCurveTo(-66, -66, 0, -78);
  ctx.quadraticCurveTo(66, -66, 58, -18);
  ctx.quadraticCurveTo(28, -36, 0, -34);
  ctx.quadraticCurveTo(-28, -36, -58, -18);
  ctx.closePath();
  ctx.clip();
  ctx.strokeStyle = c.outfit;
  ctx.lineWidth = 7;
  for (const off of [0, 16, 32]) {
    ctx.beginPath();
    ctx.moveTo(-70, -50 + off);
    ctx.quadraticCurveTo(0, -74 + off, 70, -46 + off);
    ctx.stroke();
  }
  ctx.strokeStyle = c.outfitLight;
  ctx.lineWidth = 2.6;
  ctx.beginPath();
  ctx.moveTo(-66, -40);
  ctx.quadraticCurveTo(0, -66, 66, -36);
  ctx.moveTo(-62, -24);
  ctx.quadraticCurveTo(0, -50, 62, -20);
  ctx.stroke();
  ctx.restore();
  // knot with two tails on the side
  ellipse(ctx, 48, -44, 12, 10, c.accent, INK, 2.8);
  ctx.beginPath();
  ctx.moveTo(52, -42);
  ctx.quadraticCurveTo(78, -40, 80, -16);
  ctx.quadraticCurveTo(66, -26, 52, -34);
  ctx.closePath();
  ctx.fillStyle = c.accent;
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(46, -38);
  ctx.quadraticCurveTo(64, -24, 62, 2);
  ctx.quadraticCurveTo(50, -14, 40, -34);
  ctx.closePath();
  ctx.fillStyle = c.outfit;
  ctx.fill();
  ctx.stroke();
  ctx.restore();
}

function drawHumanHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const headwear = r.traits.headwear;
  const covered = headwear === 'hijab';
  const wrapped = headwear === 'headwrap';

  if (!covered) drawHairBack(ctx, r);
  if (covered) drawHijabBack(ctx, r);
  if (!covered) drawEars(ctx, r);

  // Face base
  headPath(ctx);
  ctx.fillStyle = c.skin;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  // soft highlight
  ellipse(ctx, -17, -22, 25, 17, rgba('#FFFFFF', 0.13));
  // warm jaw shade
  ctx.save();
  headPath(ctx);
  ctx.clip();
  ellipse(ctx, 0, 52, 46, 16, rgba(INK, 0.08));
  ctx.restore();

  if (!covered && !wrapped) drawHairFront(ctx, r);
  if (wrapped) drawHeadwrap(ctx, r);

  drawBrows(ctx, r);
  drawEyes(ctx, r, { sillyWink: r.emotion === 'silly' });
  drawNose(ctx, r);
  drawBlush(ctx, r);
  drawFreckles(ctx, r);
  drawHumanMouth(ctx, r);
  drawAgeLines(ctx, r);
  if (covered) drawHijabFront(ctx, r);

  drawAccessories(ctx, r);
}

// ---------------------------------------------------------------------------
// Shared animal face helpers
// ---------------------------------------------------------------------------

function drawMuzzle(ctx: CanvasRenderingContext2D, r: Rig, mw = 28, mh = 21, y = 18): void {
  ellipse(ctx, 0, y, mw, mh, r.colors.muzzle, rgba(INK, 0.45), 2.8);
  ellipse(ctx, -mw * 0.34, y - mh * 0.28, mw * 0.46, mh * 0.34, rgba('#FFFFFF', 0.26));
}

function drawCritterNose(ctx: CanvasRenderingContext2D, r: Rig, w = 9, h = 7, y = 8, color = '#2E2233'): void {
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(-w, y - h * 0.3);
  ctx.quadraticCurveTo(0, y - h * 1.15, w, y - h * 0.3);
  ctx.quadraticCurveTo(w * 0.72, y + h * 0.86, 0, y + h);
  ctx.quadraticCurveTo(-w * 0.72, y + h * 0.86, -w, y - h * 0.3);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 2.8;
  ctx.lineJoin = 'round';
  ctx.stroke();
  ellipse(ctx, -w * 0.28, y - h * 0.28, w * 0.26, h * 0.2, rgba('#FFFFFF', 0.45));
  ctx.restore();
}

function drawCritterMouth(ctx: CanvasRenderingContext2D, r: Rig, y = 24, opts: { w?: number; teeth?: boolean; fangs?: boolean } = {}): void {
  const c = r.colors;
  const open = r.speaking ? r.talking : 0;
  const e = r.emotion;
  const mw = opts.w ?? 13;
  if (open > 0.08) {
    const w = mw * (0.9 + open * 0.5);
    const h = 3.2 + open * 11;
    ctx.beginPath();
    ctx.ellipse(0, y + open * 1.5, w, h, 0, 0, Math.PI * 2);
    ctx.fillStyle = c.mouth;
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = 2.9;
    ctx.stroke();
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(0, y + open * 1.5, w - 1.4, h - 1.4, 0, 0, Math.PI * 2);
    ctx.clip();
    ellipse(ctx, 2, y + open * 1.5 + h * 0.6, w * 0.56, h * 0.66, c.tongue);
    if (opts.fangs) {
      for (const side of [-1, 1] as const) {
        ctx.beginPath();
        ctx.moveTo(side * w * 0.5, y + open * 1.5 - h);
        ctx.lineTo(side * w * 0.28, y + open * 1.5 - h + 4);
        ctx.lineTo(side * w * 0.66, y + open * 1.5 - h + 4);
        ctx.closePath();
        ctx.fillStyle = c.white;
        ctx.fill();
      }
    }
    if (opts.teeth) fillRoundRect(ctx, -w * 0.5, y + open * 1.5 - h + 1, w, Math.min(6, h * 0.5), 2, c.white);
    ctx.restore();
    if (opts.teeth) {
      fillRoundRect(ctx, -5.2, y + open * 1.5 + h - 1, 4.8, 7, 1.6, c.white);
      fillRoundRect(ctx, 0.6, y + open * 1.5 + h - 1, 4.8, 7, 1.6, c.white);
      strokeRoundRect(ctx, -5.2, y + open * 1.5 + h - 1, 10.6, 7, 1.6, rgba(INK, 0.55), 1.4);
    }
    return;
  }

  ctx.save();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.1;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  // philtrum
  line(ctx, 0, y - 8, 0, y - 2, rgba(INK, 0.65), 2.8);
  if (e === 'sad' || e === 'scared') {
    ctx.beginPath();
    ctx.arc(0, y + 10, 11, Math.PI * 1.17, Math.PI * 1.83);
    ctx.stroke();
  } else if (e === 'angry') {
    ctx.beginPath();
    ctx.moveTo(-11, y + 5);
    ctx.quadraticCurveTo(0, y, 11, y + 5);
    ctx.stroke();
  } else if (e === 'surprised') {
    ellipse(ctx, 0, y + 2, 6.2, 7.5, c.mouth, INK, 2.8);
  } else if (e === 'silly') {
    ctx.beginPath();
    ctx.arc(0, y - 6, 12, Math.PI * 0.14, Math.PI * 0.86);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(-5, y + 2);
    ctx.quadraticCurveTo(-6, y + 15, 0, y + 16);
    ctx.quadraticCurveTo(7, y + 15, 6, y + 2);
    ctx.closePath();
    ctx.fillStyle = c.tongue;
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = 2.7;
    ctx.stroke();
  } else {
    const happy = e === 'happy' || e === 'excited';
    ctx.beginPath();
    ctx.moveTo(-12, y - 2);
    ctx.quadraticCurveTo(-7, y + (happy ? 9 : 5), 0, y - 2);
    ctx.quadraticCurveTo(7, y + (happy ? 9 : 5), 12, y - 2);
    ctx.stroke();
    if (opts.teeth) {
      fillRoundRect(ctx, -4.8, y + 2, 4.4, 6.4, 1.4, c.white);
      fillRoundRect(ctx, 0.4, y + 2, 4.4, 6.4, 1.4, c.white);
      strokeRoundRect(ctx, -4.8, y + 2, 9.6, 6.4, 1.4, rgba(INK, 0.55), 1.3);
    }
  }
  ctx.restore();
}

function drawRoundEars(ctx: CanvasRenderingContext2D, r: Rig, x: number, y: number, rad: number, innerScale = 0.56): void {
  for (const side of [-1, 1] as const) {
    ellipse(ctx, side * x, y, rad, rad, r.colors.skin, INK, OUTLINE);
    ellipse(ctx, side * x, y + rad * 0.12, rad * innerScale, rad * innerScale, lighten(r.colors.skin, 0.42));
  }
}

function drawWhiskers(ctx: CanvasRenderingContext2D, r: Rig, y = 18, length = 24): void {
  ctx.save();
  ctx.strokeStyle = rgba(INK, 0.5);
  ctx.lineWidth = 2.2;
  ctx.lineCap = 'round';
  for (const side of [-1, 1] as const) {
    for (let i = 0; i < 3; i++) {
      ctx.beginPath();
      ctx.moveTo(side * 21, y - 2 + i * 5);
      ctx.quadraticCurveTo(side * (21 + length * 0.55), y - 9 + i * 8, side * (21 + length), y - 6 + i * 10);
      ctx.stroke();
    }
  }
  ctx.restore();
}

function drawAnimalEyes(ctx: CanvasRenderingContext2D, r: Rig, dx = 21, dy = -5): void {
  drawBrows(ctx, r, { dx, y: dy - 22, width: 10 });
  drawEyes(ctx, r, { dx, dy, w: 10.6, h: 13.2, sillyWink: r.emotion === 'silly' });
}

// ---------------------------------------------------------------------------
// Individual animal & creature heads
// ---------------------------------------------------------------------------

function drawDogHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  // Floppy ears behind the head.
  for (const side of [-1, 1] as const) {
    ctx.save();
    ctx.translate(side * 52, -16);
    ctx.rotate(side * (0.24 + Math.sin(r.t * 2 + side) * 0.025));
    ellipse(ctx, side * 4, 28, 20, 39, c.hair, INK, OUTLINE);
    ellipse(ctx, side * 4, 34, 9, 24, lighten(c.hair, 0.2));
    ctx.restore();
  }
  headPath(ctx);
  ctx.fillStyle = c.skin;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  // Eye patch on one side.
  ctx.save();
  headPath(ctx);
  ctx.clip();
  ellipse(ctx, 27, -12, 26, 31, rgba(darken(c.skin, 0.35), 0.55));
  ellipse(ctx, -17, -23, 22, 13, rgba('#FFFFFF', 0.14));
  ctx.restore();
  drawWhite(
    ctx,
    r,
    () => drawMuzzle(ctx, r, 29, 22, 18),
  );
  drawAnimalEyes(ctx, r, 21, -6);
  drawCritterNose(ctx, r, 9.5, 7.5, 7, '#2E2233');
  drawCritterMouth(ctx, r, 25, { w: 12 });
  drawBlush(ctx, r, 12);
  drawAccessories(ctx, r);
}

/** Runs a small drawing callback with a white face highlight pass (kept for future detail layers). */
function drawWhite(_ctx: CanvasRenderingContext2D, _r: Rig, fn: () => void): void {
  fn();
}

function drawCatHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  // Pointed ears behind the head.
  for (const side of [-1, 1] as const) {
    ctx.beginPath();
    ctx.moveTo(side * 16, -42);
    ctx.lineTo(side * 50, -76);
    ctx.lineTo(side * 53, -26);
    ctx.closePath();
    ctx.fillStyle = c.skin;
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = OUTLINE;
    ctx.lineJoin = 'round';
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(side * 28, -42);
    ctx.lineTo(side * 46, -62);
    ctx.lineTo(side * 47, -32);
    ctx.closePath();
    ctx.fillStyle = '#FFB6C8';
    ctx.fill();
  }
  headPath(ctx);
  ctx.fillStyle = c.skin;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  // Forehead stripes.
  ctx.save();
  headPath(ctx);
  ctx.clip();
  ctx.fillStyle = rgba(darken(c.skin, 0.3), 0.55);
  for (const [sx, sy, w, h] of [[0, -44, 5, 16], [-14, -42, 4, 12], [14, -42, 4, 12], [-48, 0, 8, 4], [48, 0, 8, 4]] as const) {
    ctx.beginPath();
    ctx.ellipse(sx, sy, w, h, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ellipse(ctx, -17, -24, 22, 12, rgba('#FFFFFF', 0.13));
  ctx.restore();
  drawWhiskers(ctx, r, 20, 24);
  drawMuzzle(ctx, r, 25, 18, 19);
  drawAnimalEyes(ctx, r, 21, -5);
  // Pink triangle nose.
  ctx.beginPath();
  ctx.moveTo(-7, 6);
  ctx.lineTo(7, 6);
  ctx.lineTo(0, 13.5);
  ctx.closePath();
  ctx.fillStyle = '#FF8FA8';
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 2.6;
  ctx.lineJoin = 'round';
  ctx.stroke();
  drawCritterMouth(ctx, r, 25, { w: 10 });
  drawBlush(ctx, r, 12);
  drawAccessories(ctx, r);
}

function drawLionHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  // Mane.
  for (let i = 0; i < 16; i++) {
    const a = (i / 16) * Math.PI * 2 + 0.15;
    const col = i % 3 === 0 ? c.hairDark : i % 3 === 1 ? c.hair : c.hairLight;
    ellipse(ctx, Math.cos(a) * 61, -2 + Math.sin(a) * 58, 23, 23, col, INK, OUTLINE);
  }
  ellipse(ctx, 0, -2, 64, 62, c.hair, INK, OUTLINE);
  for (const side of [-1, 1] as const) {
    ellipse(ctx, side * 43, -41, 16, 16, c.skin, INK, OUTLINE);
    ellipse(ctx, side * 43, -40, 8.5, 8.5, lighten(c.skin, 0.35));
  }
  headPath(ctx);
  ctx.fillStyle = c.skin;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  ctx.save();
  headPath(ctx);
  ctx.clip();
  ellipse(ctx, -17, -24, 22, 12, rgba('#FFFFFF', 0.14));
  ctx.restore();
  drawMuzzle(ctx, r, 30, 22, 19);
  drawAnimalEyes(ctx, r, 21, -5);
  // Tuft above the brows.
  for (const [tx, rot] of [[-8, -0.4], [2, 0.05], [11, 0.45]] as const) {
    ctx.save();
    ctx.translate(tx, -38);
    ctx.rotate(rot);
    ellipse(ctx, 0, 0, 4.5, 10, c.hairDark, INK, 2.4);
    ctx.restore();
  }
  drawCritterNose(ctx, r, 11, 8.5, 7, '#5A3128');
  drawCritterMouth(ctx, r, 26, { w: 13 });
  drawWhiskers(ctx, r, 21, 20);
  drawBlush(ctx, r, 12);
  drawAccessories(ctx, r);
}

function drawBearHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  drawRoundEars(ctx, r, 41, -43, 19);
  headPath(ctx);
  ctx.fillStyle = c.skin;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  ctx.save();
  headPath(ctx);
  ctx.clip();
  ellipse(ctx, -17, -24, 24, 13, rgba('#FFFFFF', 0.14));
  ctx.restore();
  drawMuzzle(ctx, r, 31, 23, 19);
  drawAnimalEyes(ctx, r, 21, -5);
  drawCritterNose(ctx, r, 11.5, 8.5, 7, '#3A2A2A');
  drawCritterMouth(ctx, r, 27, { w: 13 });
  drawBlush(ctx, r, 12);
  drawAccessories(ctx, r);
}

function drawRabbitHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  // Long ears behind the head.
  for (const side of [-1, 1] as const) {
    ctx.save();
    ctx.translate(side * 23, -44);
    ctx.rotate(side * (0.13 + Math.sin(r.t * 1.8 + side) * 0.03) + (side === 1 ? 0.08 : 0));
    ellipse(ctx, 0, -34, 16, 42, c.skin, INK, OUTLINE);
    ellipse(ctx, 0, -32, 7.5, 28, '#FFB6C8');
    ctx.restore();
  }
  headPath(ctx);
  ctx.fillStyle = c.skin;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  ctx.save();
  headPath(ctx);
  ctx.clip();
  ellipse(ctx, -17, -24, 22, 12, rgba('#FFFFFF', 0.16));
  ctx.restore();
  drawWhiskers(ctx, r, 20, 20);
  drawMuzzle(ctx, r, 25, 18, 20);
  drawAnimalEyes(ctx, r, 21, -5);
  // Pink nose.
  ctx.beginPath();
  ctx.moveTo(-6, 7);
  ctx.lineTo(6, 7);
  ctx.lineTo(0, 13);
  ctx.closePath();
  ctx.fillStyle = '#FF8FA8';
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 2.5;
  ctx.lineJoin = 'round';
  ctx.stroke();
  drawCritterMouth(ctx, r, 25, { w: 10, teeth: true });
  drawBlush(ctx, r, 13);
  drawAccessories(ctx, r);
}

function drawBirdHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const open = r.speaking ? r.talking : 0;
  // Crest feathers.
  for (const [fx, fy, rot, col] of [[-10, -56, -0.45, c.hair], [0, -66, 0, c.hairLight], [10, -56, 0.45, c.hair]] as const) {
    ctx.save();
    ctx.translate(fx, fy);
    ctx.rotate(rot + Math.sin(r.t * 2.2 + fx) * 0.05);
    ellipse(ctx, 0, -10, 7.5, 16, col, INK, 2.8);
    ctx.restore();
  }
  headPath(ctx);
  ctx.fillStyle = c.skin;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  ctx.save();
  headPath(ctx);
  ctx.clip();
  ellipse(ctx, -15, 12, 19, 16, lighten(c.skin, 0.35));
  ellipse(ctx, 15, 12, 19, 16, lighten(c.skin, 0.35));
  ellipse(ctx, -17, -24, 20, 11, rgba('#FFFFFF', 0.15));
  ctx.restore();
  // Lower beak first so the upper beak covers it when the mouth is closed.
  const lowerDrop = open * 15;
  ctx.beginPath();
  ctx.moveTo(-12, 9 + lowerDrop);
  ctx.lineTo(12, 9 + lowerDrop);
  ctx.lineTo(0, 24 + lowerDrop * 1.55);
  ctx.closePath();
  ctx.fillStyle = '#F08A24';
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 2.8;
  ctx.lineJoin = 'round';
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(-17, 6);
  ctx.quadraticCurveTo(0, -3, 17, 6);
  ctx.quadraticCurveTo(7, 15, 0, 24);
  ctx.quadraticCurveTo(-7, 15, -17, 6);
  ctx.closePath();
  ctx.fillStyle = '#FFA63D';
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 2.9;
  ctx.lineJoin = 'round';
  ctx.stroke();
  ellipse(ctx, -5, 7, 5, 2.4, rgba('#FFFFFF', 0.3));
  drawBrows(ctx, r, { dx: 22, y: -23, width: 8 });
  drawEyes(ctx, r, { dx: 22, dy: -8, w: 10.2, h: 12.8, sillyWink: r.emotion === 'silly' });
  drawBlush(ctx, r, 12);
  drawAccessories(ctx, r);
}

function drawDragonHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  // Horns.
  for (const side of [-1, 1] as const) {
    ctx.beginPath();
    ctx.moveTo(side * 22, -46);
    ctx.quadraticCurveTo(side * 28, -72, side * 46, -86);
    ctx.quadraticCurveTo(side * 40, -60, side * 38, -38);
    ctx.closePath();
    ctx.fillStyle = c.accentLight;
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = OUTLINE;
    ctx.lineJoin = 'round';
    ctx.stroke();
    for (let i = 1; i <= 2; i++) {
      line(ctx, side * (27 + i * 5), -48 - i * 12, side * (36 + i * 4), -44 - i * 12, rgba(INK, 0.3), 2.2);
    }
  }
  // Cheek spikes.
  for (const side of [-1, 1] as const) {
    ctx.beginPath();
    ctx.moveTo(side * 50, 4);
    ctx.lineTo(side * 74, 0);
    ctx.lineTo(side * 55, 18);
    ctx.closePath();
    ctx.fillStyle = c.accent;
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = 2.8;
    ctx.lineJoin = 'round';
    ctx.stroke();
  }
  headPath(ctx);
  ctx.fillStyle = c.skin;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  ctx.save();
  headPath(ctx);
  ctx.clip();
  // Scales.
  for (let i = 0; i < 4; i++) {
    ctx.beginPath();
    ctx.arc(-30 + i * 4, -38 + i * 4, 9, Math.PI * 0.1, Math.PI * 0.9);
    ctx.strokeStyle = rgba(lighten(c.skin, 0.45), 0.55);
    ctx.lineWidth = 2.6;
    ctx.stroke();
  }
  ellipse(ctx, -17, -24, 22, 12, rgba('#FFFFFF', 0.14));
  ctx.restore();
  drawMuzzle(ctx, r, 31, 21, 20);
  drawAnimalEyes(ctx, r, 21, -6);
  // Nostrils.
  for (const side of [-1, 1] as const) ellipse(ctx, side * 9, 11, 3.4, 2.6, rgba(INK, 0.75));
  drawCritterMouth(ctx, r, 28, { w: 15, fangs: true });
  drawBlush(ctx, r, 14);
  drawAccessories(ctx, r);
}

function drawUnicornHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  // Flowing mane behind the head.
  const maneCols = [c.hair, c.hairLight, c.accent];
  for (let i = 0; i < 3; i++) {
    ctx.beginPath();
    ctx.moveTo(-18 + i * 4, -58);
    ctx.bezierCurveTo(-54, -52 + i * 8, -82, 6 + i * 10, -68, 72 + i * 5);
    ctx.bezierCurveTo(-52, 54, -44, 16, -14, 6 + i * 8);
    ctx.closePath();
    ctx.fillStyle = maneCols[i];
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = OUTLINE;
    ctx.lineJoin = 'round';
    ctx.stroke();
  }
  // Ears.
  for (const side of [-1, 1] as const) {
    ctx.beginPath();
    ctx.moveTo(side * 22, -42);
    ctx.lineTo(side * 34, -68);
    ctx.lineTo(side * 42, -36);
    ctx.closePath();
    ctx.fillStyle = c.skin;
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = OUTLINE;
    ctx.lineJoin = 'round';
    ctx.stroke();
  }
  // Horn.
  ctx.beginPath();
  ctx.moveTo(-11, -52);
  ctx.lineTo(0, -116);
  ctx.lineTo(11, -52);
  ctx.quadraticCurveTo(0, -60, -11, -52);
  ctx.closePath();
  ctx.fillStyle = '#FFD36E';
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.stroke();
  for (let i = 0; i < 4; i++) {
    const yy = -60 - i * 12;
    const hw = 10 - i * 2.2;
    ctx.beginPath();
    ctx.moveTo(-hw, yy + 2);
    ctx.quadraticCurveTo(0, yy + 6, hw, yy - 2);
    ctx.strokeStyle = rgba(INK, 0.35);
    ctx.lineWidth = 2.2;
    ctx.stroke();
  }
  headPath(ctx);
  ctx.fillStyle = c.skin;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  // Forelock.
  ctx.beginPath();
  ctx.moveTo(-22, -44);
  ctx.quadraticCurveTo(-4, -70, 30, -48);
  ctx.quadraticCurveTo(6, -46, -4, -26);
  ctx.quadraticCurveTo(-10, -38, -22, -44);
  ctx.closePath();
  ctx.fillStyle = c.hair;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.0;
  ctx.lineJoin = 'round';
  ctx.stroke();
  ctx.save();
  headPath(ctx);
  ctx.clip();
  ellipse(ctx, -17, -24, 22, 12, rgba('#FFFFFF', 0.15));
  ctx.restore();
  drawMuzzle(ctx, r, 30, 22, 21);
  drawAnimalEyes(ctx, r, 21, -5);
  // Lashes.
  for (const side of [-1, 1] as const) {
    line(ctx, side * 30, -15, side * 37, -20, INK, 2.6);
    line(ctx, side * 32, -10, side * 40, -12, INK, 2.6);
  }
  for (const side of [-1, 1] as const) ellipse(ctx, side * 9, 11, 3.2, 2.4, rgba(INK, 0.7));
  drawCritterMouth(ctx, r, 29, { w: 13 });
  drawBlush(ctx, r, 14);
  // Star freckles.
  sparkle(ctx, 31, 6, 5, '#FFD36E', 0.9);
  sparkle(ctx, 22, 13, 3.2, '#FFFFFF', 0.9);
  drawAccessories(ctx, r);
}

function drawRobotHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const e = r.emotion;
  const open = r.speaking ? r.talking : 0;
  // Side ear bolts.
  for (const side of [-1, 1] as const) {
    outlinedRoundRect(ctx, side * 58 - 9, -14, 18, 30, 6, c.skinDark, OUTLINE);
    ellipse(ctx, side * 58, 1, 5, 5, c.accent, INK, 2);
  }
  // Antenna.
  line(ctx, 0, -50, 0, -84, INK, 8);
  line(ctx, 0, -50, 0, -84, c.skinDark, 4);
  const glow = 0.25 + 0.15 * Math.sin(r.t * 3);
  ellipse(ctx, 0, -91, 15, 15, rgba(c.accent, glow));
  ellipse(ctx, 0, -92, 9.5, 9.5, c.accent, INK, OUTLINE);
  ellipse(ctx, -3, -95, 3, 3, rgba('#FFFFFF', 0.65));

  // Head shell.
  outlinedRoundRect(ctx, -58, -52, 116, 108, 24, c.skin, 3.4);
  ctx.save();
  roundedClip(ctx, -58, -52, 116, 108, 24);
  ellipse(ctx, -22, -32, 34, 16, rgba('#FFFFFF', 0.25));
  fillRoundRect(ctx, 44, -52, 14, 108, 0, rgba(INK, 0.1));
  fillRoundRect(ctx, -58, 42, 116, 14, 0, rgba(INK, 0.1));
  ctx.restore();
  // Visor.
  outlinedRoundRect(ctx, -43, -36, 86, 44, 15, '#26305A', 3.0);
  ctx.save();
  roundedClip(ctx, -43, -36, 86, 44, 15);
  fillRoundRect(ctx, -43, -36, 86, 12, 0, rgba('#FFFFFF', 0.08));
  ctx.restore();

  // LED eyes.
  for (const side of [-1, 1] as const) {
    const closed = r.blink > 0.55 || (e === 'silly' && side === 1);
    const happy = e === 'happy' || e === 'excited';
    ctx.save();
    ctx.translate(side * 20, -14);
    ctx.shadowColor = rgba(c.hair, 0.85);
    ctx.shadowBlur = 12;
    if (closed) {
      ctx.beginPath();
      ctx.arc(0, 3, 7.5, Math.PI * 1.12, Math.PI * 1.88);
      ctx.strokeStyle = c.hair;
      ctx.lineWidth = 4.2;
      ctx.lineCap = 'round';
      ctx.stroke();
    } else if (happy) {
      ctx.beginPath();
      ctx.arc(0, 4, 7.5, Math.PI * 1.12, Math.PI * 1.88);
      ctx.strokeStyle = c.hair;
      ctx.lineWidth = 4.4;
      ctx.lineCap = 'round';
      ctx.stroke();
    } else {
      const hh = e === 'surprised' ? 15 : e === 'scared' ? 8 : 11;
      const ww = e === 'surprised' ? 6.5 : 8.5;
      ctx.save();
      ctx.rotate(e === 'angry' ? side * -0.28 : 0);
      ellipse(ctx, 0, 0, ww, hh, c.hair);
      ellipse(ctx, -2, -hh * 0.32, ww * 0.32, hh * 0.24, rgba('#FFFFFF', 0.85));
      ctx.restore();
    }
    ctx.restore();
    // brow light
    if (e !== 'surprised') {
      line(ctx, side * (10 + (e === 'angry' ? 2 : 0)), e === 'thinking' && side === -1 ? -30 : -27, side * 28, e === 'thinking' && side === -1 ? -30 : e === 'angry' ? -23 : -29, rgba(c.hair, 0.8), 3.2);
    }
  }

  // Speaker mouth.
  outlinedRoundRect(ctx, -28, 15, 56, 28, 10, '#26305A', 2.8);
  const bars = [-18, -9, 0, 9, 18];
  const vibe = e === 'excited' ? 1.3 : e === 'silly' ? 1.45 : 1;
  for (let i = 0; i < bars.length; i++) {
    const shape = [0.55, 0.9, 1.15, 0.85, 0.5][i] * vibe;
    const idle = 2 + Math.sin(r.t * 2 + i * 1.3) * 1.4;
    const loud = 3 + open * 14 * shape + Math.sin(r.t * 18 + i) * open * 2;
    const bh = Math.max(3, open > 0.05 ? loud : idle);
    line(ctx, bars[i], 29 - bh / 2, bars[i], 29 + bh / 2, c.accent, 4.6);
  }
  ellipse(ctx, -46, 38, 4, 4, c.accentDark, INK, 1.8);
  ellipse(ctx, 46, 38, 4, 4, c.accentDark, INK, 1.8);
  drawAccessories(ctx, r);
}

function roundedClip(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
  const rad = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.lineTo(x + w - rad, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + rad);
  ctx.lineTo(x + w, y + h - rad);
  ctx.quadraticCurveTo(x + w, y + h, x + w - rad, y + h);
  ctx.lineTo(x + rad, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - rad);
  ctx.lineTo(x, y + rad);
  ctx.quadraticCurveTo(x, y, x + rad, y);
  ctx.closePath();
  ctx.clip();
}

function drawAlienHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  // Antennae.
  for (const side of [-1, 1] as const) {
    ctx.save();
    ctx.lineCap = 'round';
    const wiggle = Math.sin(r.t * 2.2 + side) * 3;
    ctx.beginPath();
    ctx.moveTo(side * 22, -46);
    ctx.quadraticCurveTo(side * 34, -68, side * 31 + wiggle, -86);
    ctx.strokeStyle = INK;
    ctx.lineWidth = 9;
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(side * 22, -46);
    ctx.quadraticCurveTo(side * 34, -68, side * 31 + wiggle, -86);
    ctx.strokeStyle = c.skin;
    ctx.lineWidth = 4.4;
    ctx.stroke();
    ellipse(ctx, side * 31 + wiggle, -93, 15, 15, rgba(c.accent, 0.28));
    ellipse(ctx, side * 31 + wiggle, -93, 10, 10, c.accent, INK, OUTLINE);
    ellipse(ctx, side * 31 + wiggle - 3, -96, 3, 3, rgba('#FFFFFF', 0.65));
    ctx.restore();
  }
  // Side nubs.
  for (const side of [-1, 1] as const) ellipse(ctx, side * 56, 4, 8.5, 12, c.skinDark, INK, 2.8);
  // Big head.
  headPath(ctx);
  ctx.fillStyle = c.skin;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  ctx.save();
  headPath(ctx);
  ctx.clip();
  ellipse(ctx, -18, -24, 26, 15, rgba('#FFFFFF', 0.2));
  // Forehead spots.
  for (const [sx, sy, rad] of [[-16, -36, 4.6], [0, -42, 5.6], [16, -35, 4.2], [-30, -26, 3.2], [30, -25, 3.4]] as const) {
    ellipse(ctx, sx, sy, rad, rad * 0.86, rgba(darken(c.skin, 0.3), 0.55));
  }
  // Chin shade.
  ellipse(ctx, 0, 56, 40, 14, rgba(INK, 0.09));
  ctx.restore();

  // Big almond eyes.
  for (const side of [-1, 1] as const) {
    const closed = r.blink > 0.55 || (r.emotion === 'silly' && side === 1);
    ctx.save();
    ctx.translate(side * 22, -7);
    ctx.rotate(side * 0.16);
    if (closed) {
      ctx.beginPath();
      ctx.arc(0, 3, 12, Math.PI * 0.1, Math.PI * 0.9);
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      ctx.lineCap = 'round';
      ctx.stroke();
    } else {
      ctx.beginPath();
      ctx.ellipse(0, 0, 13.5, 19, 0, 0, Math.PI * 2);
      ctx.fillStyle = '#1F1B3D';
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.0;
      ctx.stroke();
      const lookX = clamp(r.lookDir + (r.emotion === 'thinking' ? 0.4 : 0), -1, 1) * 3.5;
      ellipse(ctx, -4 + lookX, -7, 4.8, 5.6, '#FFFFFF');
      ellipse(ctx, 4 + lookX, 5, 2.4, 2.8, rgba('#FFFFFF', 0.8));
      if (r.emotion === 'excited') sparkle(ctx, 5, -8, 3.6, '#FFE27A', 0.95);
    }
    ctx.restore();
  }

  // Nostrils + small mouth.
  for (const side of [-1, 1] as const) ellipse(ctx, side * 4, 17, 1.8, 1.4, rgba(INK, 0.45));
  ctx.save();
  ctx.translate(0, 1);
  ctx.scale(0.84, 0.84);
  drawHumanMouth(ctx, r);
  ctx.restore();
  drawBlush(ctx, r, 14);
  drawAccessories(ctx, r);
}

function drawSpeciesHead(ctx: CanvasRenderingContext2D, r: Rig): void {
  switch (r.species) {
    case 'dog':
      drawDogHead(ctx, r);
      break;
    case 'cat':
      drawCatHead(ctx, r);
      break;
    case 'lion':
      drawLionHead(ctx, r);
      break;
    case 'bear':
      drawBearHead(ctx, r);
      break;
    case 'rabbit':
      drawRabbitHead(ctx, r);
      break;
    case 'bird':
      drawBirdHead(ctx, r);
      break;
    case 'dragon':
      drawDragonHead(ctx, r);
      break;
    case 'unicorn':
      drawUnicornHead(ctx, r);
      break;
    case 'robot':
      drawRobotHead(ctx, r);
      break;
    case 'alien':
      drawAlienHead(ctx, r);
      break;
    default:
      drawHumanHead(ctx, r);
  }
}

// ---------------------------------------------------------------------------
// Hats, glasses and other accessories (drawn last, on top of everything)
// ---------------------------------------------------------------------------

function drawCap(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  // dome
  ctx.beginPath();
  ctx.moveTo(-54, -30);
  ctx.bezierCurveTo(-54, -78, 54, -78, 54, -30);
  ctx.closePath();
  ctx.fillStyle = c.outfit;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.stroke();
  // panels
  ctx.strokeStyle = rgba(INK, 0.22);
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  ctx.moveTo(0, -72);
  ctx.lineTo(0, -31);
  ctx.moveTo(-26, -66);
  ctx.quadraticCurveTo(-32, -48, -30, -31);
  ctx.moveTo(26, -66);
  ctx.quadraticCurveTo(32, -48, 30, -31);
  ctx.stroke();
  // brim
  ctx.beginPath();
  ctx.moveTo(8, -33);
  ctx.quadraticCurveTo(54, -36, 88, -21);
  ctx.quadraticCurveTo(92, -12, 74, -11);
  ctx.quadraticCurveTo(36, -18, 6, -24);
  ctx.closePath();
  ctx.fillStyle = c.outfitDark;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.stroke();
  ellipse(ctx, 0, -70, 7, 5.5, c.accent, INK, 2.4);
}

function drawBeanie(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  ctx.beginPath();
  ctx.moveTo(-55, -24);
  ctx.bezierCurveTo(-58, -82, 58, -82, 55, -24);
  ctx.closePath();
  ctx.fillStyle = c.accent;
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.stroke();
  // knit lines
  ctx.strokeStyle = rgba(INK, 0.18);
  ctx.lineWidth = 2.2;
  for (let i = -3; i <= 3; i++) {
    ctx.beginPath();
    ctx.moveTo(i * 13, -62 + Math.abs(i) * 5);
    ctx.quadraticCurveTo(i * 15, -44, i * 15, -30);
    ctx.stroke();
  }
  // folded band
  outlinedRoundRect(ctx, -57, -36, 114, 20, 9, c.outfit, OUTLINE);
  for (let i = -5; i <= 5; i++) line(ctx, i * 10, -34, i * 10, -18, rgba(INK, 0.2), 2.2);
  // pom-pom
  ellipse(ctx, 0, -83, 13, 13, c.white, INK, OUTLINE);
  ellipse(ctx, -4, -87, 4, 4, rgba(INK, 0.08));
}

function drawChefHat(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const puffs: [number, number, number][] = [[-25, -70, 22], [0, -82, 25], [25, -70, 22], [-10, -62, 22], [12, -62, 22]];
  for (const [px, py, pr] of puffs) ellipse(ctx, px, py, pr, pr, c.white, INK, OUTLINE);
  // cover inner outlines with a white cloud fill
  ctx.beginPath();
  ctx.ellipse(-25, -70, 21, 21, 0, 0, Math.PI * 2);
  ctx.ellipse(0, -82, 24, 24, 0, 0, Math.PI * 2);
  ctx.ellipse(25, -70, 21, 21, 0, 0, Math.PI * 2);
  ctx.ellipse(0, -60, 36, 18, 0, 0, Math.PI * 2);
  ctx.fillStyle = c.white;
  ctx.fill();
  // outlines of the three top puffs again
  for (const [px, py] of [[-25, -70], [0, -82], [25, -70]] as const) {
    ctx.beginPath();
    ctx.arc(px, py, px === 0 ? 25 : 22, Math.PI * 1.08, Math.PI * 1.92);
    ctx.strokeStyle = INK;
    ctx.lineWidth = OUTLINE;
    ctx.stroke();
  }
  // band
  outlinedRoundRect(ctx, -41, -58, 82, 22, 7, c.white, OUTLINE);
  for (const fx of [-18, 0, 18]) line(ctx, fx, -53, fx, -42, rgba(INK, 0.2), 2.4);
}

function drawCrown(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  ctx.beginPath();
  ctx.moveTo(-36, -42);
  ctx.lineTo(-40, -78);
  ctx.lineTo(-20, -60);
  ctx.lineTo(0, -88);
  ctx.lineTo(20, -60);
  ctx.lineTo(40, -78);
  ctx.lineTo(36, -42);
  ctx.closePath();
  ctx.fillStyle = '#FFD36E';
  ctx.fill();
  ctx.strokeStyle = INK;
  ctx.lineWidth = OUTLINE;
  ctx.lineJoin = 'round';
  ctx.stroke();
  for (const [gx, gy] of [[-40, -80], [0, -90], [40, -80]] as const) ellipse(ctx, gx, gy, 5.4, 5.4, '#FFF3A8', INK, 2.2);
  fillRoundRect(ctx, -36, -52, 72, 8, 4, rgba(INK, 0.16));
  ellipse(ctx, -20, -47, 4.6, 4.6, c.accent, INK, 2);
  ellipse(ctx, 0, -47, 5.6, 5.6, '#FF6B6B', INK, 2);
  ellipse(ctx, 20, -47, 4.6, 4.6, '#19B8A6', INK, 2);
}

function drawFlower(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  const cx = 45;
  const cy = -34 + Math.sin(r.t * 2) * 1.2;
  const size = 11;
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * Math.PI * 2 + 0.25;
    ellipse(ctx, cx + Math.cos(a) * size, cy + Math.sin(a) * size, size * 0.68, size * 0.5, i % 2 ? c.accent : '#FF8FB1', INK, 2.4);
  }
  ellipse(ctx, cx, cy, size * 0.56, size * 0.56, '#FFD36E', INK, 2.4);
}

function drawBow(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  ctx.save();
  ctx.translate(34, -52);
  ctx.rotate(0.2);
  for (const side of [-1, 1] as const) {
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.quadraticCurveTo(side * 24, -24, side * 29, -4);
    ctx.quadraticCurveTo(side * 26, 16, 0, 4);
    ctx.closePath();
    ctx.fillStyle = c.accent;
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = OUTLINE;
    ctx.lineJoin = 'round';
    ctx.stroke();
  }
  ellipse(ctx, 0, 1, 7.5, 8.5, c.accentLight, INK, OUTLINE);
  ctx.restore();
}

function drawHeadphones(ctx: CanvasRenderingContext2D, r: Rig): void {
  const c = r.colors;
  // band
  ctx.beginPath();
  ctx.arc(0, -6, 59, Math.PI * 1.06, Math.PI * 1.94);
  ctx.strokeStyle = INK;
  ctx.lineWidth = 13;
  ctx.lineCap = 'round';
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(0, -6, 59, Math.PI * 1.06, Math.PI * 1.94);
  ctx.strokeStyle = c.outfit;
  ctx.lineWidth = 8;
  ctx.lineCap = 'round';
  ctx.stroke();
  // ear cups
  for (const side of [-1, 1] as const) {
    outlinedRoundRect(ctx, side * 57 - 13, -22, 26, 42, 11, c.outfit, OUTLINE);
    ellipse(ctx, side * 57, 0, 8, 12, c.accent, INK, 2.4);
    ellipse(ctx, side * 57 - 2, -3, 3.5, 5, rgba('#FFFFFF', 0.25));
  }
}

function drawGlasses(ctx: CanvasRenderingContext2D, r: Rig, sunglasses: boolean): void {
  const dx = r.species === 'alien' ? 22 : 20;
  const ey = r.species === 'alien' ? -7 : -4;
  const rx = r.species === 'alien' ? 17 : 16;
  const ry = r.species === 'alien' ? 19 : 15;
  ctx.save();
  for (const side of [-1, 1] as const) {
    if (sunglasses) {
      ellipse(ctx, side * dx, ey, rx, ry, rgba('#1B1740', 0.86), INK, 3.4);
      ctx.beginPath();
      ctx.moveTo(side * dx - 8, ey - ry * 0.4);
      ctx.lineTo(side * dx + 3, ey - ry * 0.62);
      ctx.strokeStyle = rgba('#FFFFFF', 0.5);
      ctx.lineWidth = 3;
      ctx.lineCap = 'round';
      ctx.stroke();
    } else {
      ellipse(ctx, side * dx, ey, rx, ry, rgba('#FFFFFF', 0.18), INK, 3.4);
      ctx.beginPath();
      ctx.arc(side * dx - 5, ey - 5, rx * 0.4, Math.PI * 1.05, Math.PI * 1.45);
      ctx.strokeStyle = rgba('#FFFFFF', 0.75);
      ctx.lineWidth = 2.4;
      ctx.lineCap = 'round';
      ctx.stroke();
    }
  }
  ctx.beginPath();
  ctx.moveTo(-dx + rx, ey - 2);
  ctx.quadraticCurveTo(0, ey - 7, dx - rx, ey - 2);
  ctx.strokeStyle = INK;
  ctx.lineWidth = 3.4;
  ctx.stroke();
  line(ctx, -dx - rx, ey - 2, -52, ey + 1, INK, 3.2);
  line(ctx, dx + rx, ey - 2, 52, ey + 1, INK, 3.2);
  ctx.restore();
}

function drawAccessories(ctx: CanvasRenderingContext2D, r: Rig): void {
  const hw = r.traits.headwear;
  if (hw === 'none') return;
  // Hijab and head wraps for human characters are handled while drawing the head.
  if (hw === 'hijab' || hw === 'headwrap') {
    if (r.kind !== 'human') drawHeadwrap(ctx, r);
    return;
  }
  switch (hw) {
    case 'cap':
      drawCap(ctx, r);
      break;
    case 'beanie':
      drawBeanie(ctx, r);
      break;
    case 'chefHat':
      drawChefHat(ctx, r);
      break;
    case 'crown':
      drawCrown(ctx, r);
      break;
    case 'flower':
      drawFlower(ctx, r);
      break;
    case 'bow':
      drawBow(ctx, r);
      break;
    case 'headphones':
      drawHeadphones(ctx, r);
      break;
    default:
      break;
  }
  if (hw === 'glasses') drawGlasses(ctx, r, false);
  if (hw === 'sunglasses') drawGlasses(ctx, r, true);
}

// Used by the body module to place small sparkles near hats when needed.
void fillStar;
void heartPath;

// __SPECIES_AND_ACCESSORIES__
