// Starter backgrounds. To add a new setting later, create a definition with the same
// shape and add it to BACKGROUND_LIST / BACKGROUNDS. The rest of the app needs no changes.
import type { BackgroundId } from '../types.js';
import {
  CORAL,
  CREAM,
  INK,
  MINT,
  SUNNY,
  VIOLET,
  darken,
  drawText,
  ellipse,
  fillRoundRect,
  fillStar,
  font,
  heartPath,
  lighten,
  line,
  outlinedRoundRect,
  rgba,
  roundRectPath,
  sparkle,
  strokeRoundRect,
  clamp,
  hash01,
} from './draw.js';

export interface BackgroundDef {
  id: BackgroundId;
  label: string;
  tagline: string;
  emoji: string;
  draw: (ctx: CanvasRenderingContext2D, w: number, h: number, t: number) => void;
}

function sky(ctx: CanvasRenderingContext2D, w: number, h: number, top: string, bottom: string, bottomY: number): void {
  const g = ctx.createLinearGradient(0, 0, 0, bottomY);
  g.addColorStop(0, top);
  g.addColorStop(1, bottom);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, bottomY + 2);
}

function cloud(ctx: CanvasRenderingContext2D, x: number, y: number, s: number, color = '#FFFFFF', alpha = 0.9): void {
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.ellipse(x, y, s * 1.15, s * 0.42, 0, 0, Math.PI * 2);
  ctx.ellipse(x - s * 0.55, y - s * 0.12, s * 0.55, s * 0.38, 0, 0, Math.PI * 2);
  ctx.ellipse(x + s * 0.1, y - s * 0.38, s * 0.62, s * 0.5, 0, 0, Math.PI * 2);
  ctx.ellipse(x + s * 0.65, y - s * 0.06, s * 0.48, s * 0.32, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function sun(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, color = '#FFE066'): void {
  const glow = ctx.createRadialGradient(x, y, r * 0.4, x, y, r * 3.4);
  glow.addColorStop(0, rgba('#FFF3B0', 0.75));
  glow.addColorStop(1, rgba('#FFF3B0', 0));
  ctx.fillStyle = glow;
  ctx.beginPath();
  ctx.arc(x, y, r * 3.4, 0, Math.PI * 2);
  ctx.fill();
  ellipse(ctx, x, y, r, r, color);
  ellipse(ctx, x - r * 0.28, y - r * 0.28, r * 0.34, r * 0.22, rgba('#FFFFFF', 0.35));
}

function leaf(ctx: CanvasRenderingContext2D, x: number, y: number, len: number, wid: number, rot: number, fill: string, vein?: string): void {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(rot);
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.quadraticCurveTo(len * 0.45, -wid, len, 0);
  ctx.quadraticCurveTo(len * 0.45, wid, 0, 0);
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();
  if (vein) {
    ctx.beginPath();
    ctx.moveTo(len * 0.06, 0);
    ctx.lineTo(len * 0.9, 0);
    ctx.strokeStyle = vein;
    ctx.lineWidth = Math.max(1.5, wid * 0.06);
    ctx.stroke();
  }
  ctx.restore();
}

function pawShape(ctx: CanvasRenderingContext2D, x: number, y: number, s: number, fill: string): void {
  ellipse(ctx, x, y + s * 0.2, s * 0.52, s * 0.42, fill);
  ellipse(ctx, x - s * 0.5, y - s * 0.25, s * 0.2, s * 0.26, fill);
  ellipse(ctx, x - s * 0.18, y - s * 0.48, s * 0.2, s * 0.27, fill);
  ellipse(ctx, x + s * 0.18, y - s * 0.48, s * 0.2, s * 0.27, fill);
  ellipse(ctx, x + s * 0.5, y - s * 0.25, s * 0.2, s * 0.26, fill);
}

// ---------------------------------------------------------------------------
// 1. City street
// ---------------------------------------------------------------------------

function drawCity(ctx: CanvasRenderingContext2D, w: number, h: number, t: number): void {
  const portrait = h > w;
  const horizon = h * (portrait ? 0.56 : 0.61);
  sky(ctx, w, h, '#6FCBFF', '#FFE6C4', horizon + h * 0.05);
  sun(ctx, w * 0.8, h * 0.14, Math.min(w, h) * 0.065, '#FFE06A');

  // Clouds drift slowly.
  const drift = (t * w * 0.008) % (w * 1.3);
  cloud(ctx, ((w * 0.14 + drift) % (w * 1.3)) - w * 0.1, h * 0.18, Math.min(w, h) * 0.055);
  cloud(ctx, ((w * 0.62 + drift * 0.6) % (w * 1.3)) - w * 0.1, h * 0.1, Math.min(w, h) * 0.042, '#FFFFFF', 0.78);
  cloud(ctx, ((w * 0.95 + drift * 0.4) % (w * 1.3)) - w * 0.1, h * 0.26, Math.min(w, h) * 0.038, '#FFF5E6', 0.7);

  const base = horizon + h * 0.03;
  const min = Math.min(w, h);

  // Far skyline.
  const farColors = ['#C7B8F2', '#B8A9EC', '#D3C5F5', '#C1B2EE'];
  const farCount = Math.ceil(w / (min * 0.12)) + 2;
  for (let i = 0; i < farCount; i++) {
    const fw = w * (0.1 + ((i * 7) % 3) * 0.022);
    const fh = h * (0.15 + hash01(`far${i}`) * 0.13);
    const fx = i * (w * 0.095) - w * 0.02;
    fillRoundRect(ctx, fx, base - fh, fw, fh + h * 0.01, 6, farColors[i % farColors.length]);
    if (i % 3 === 0) line(ctx, fx + fw * 0.5, base - fh, fx + fw * 0.5, base - fh - h * 0.035, farColors[i % farColors.length], Math.max(2, w * 0.003));
  }

  // Main shopfronts.
  const buildings = [
    { x: -0.02, bw: 0.2, bh: 0.34, color: '#FF9E86', roof: '#E65C4F', sign: 'BAKERY' },
    { x: 0.18, bw: 0.19, bh: 0.42, color: '#FFD36E', roof: '#E9A93A', sign: 'BOOKS' },
    { x: 0.37, bw: 0.2, bh: 0.31, color: '#8EDDD5', roof: '#4BB8B0', sign: 'CAFE' },
    { x: 0.57, bw: 0.19, bh: 0.39, color: '#B7A4F4', roof: '#8A73DE', sign: 'MUSIC' },
    { x: 0.76, bw: 0.2, bh: 0.35, color: '#FFA9BE', roof: '#E56E8D', sign: 'FLOWERS' },
    { x: 0.95, bw: 0.14, bh: 0.4, color: '#FFB76B', roof: '#E68A3E', sign: 'TOYS' },
  ];

  for (let bi = 0; bi < buildings.length; bi++) {
    const b = buildings[bi];
    const x = b.x * w;
    const bw = b.bw * w;
    const bh = b.bh * h;
    const y = base - bh;
    const radius = min * 0.018;
    // body
    outlinedRoundRect(ctx, x, y, bw, bh + h * 0.05, radius, b.color, Math.max(2, min * 0.006), rgba(INK, 0.75));
    // roof cap
    outlinedRoundRect(ctx, x - bw * 0.03, y - min * 0.022, bw * 1.06, min * 0.05, radius * 0.7, b.roof, Math.max(2, min * 0.006), rgba(INK, 0.75));
    // windows
    const cols = bw > w * 0.17 ? 3 : 2;
    const rows = Math.max(2, Math.round(b.bh * (portrait ? 9 : 11)));
    const padX = bw * 0.12;
    const gapX = bw * 0.07;
    const winW = (bw - padX * 2 - gapX * (cols - 1)) / cols;
    const topY = y + bh * 0.15;
    const winZoneH = bh * 0.46;
    const gapY = winZoneH * 0.12;
    const winH = (winZoneH - gapY * (rows - 1)) / rows;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const wx = x + padX + c * (winW + gapX);
        const wy = topY + r * (winH + gapY);
        const lit = hash01(`win${bi}-${r}-${c}`) > 0.55;
        fillRoundRect(ctx, wx, wy, winW, winH, Math.min(winW, winH) * 0.22, lit ? '#FFF2B8' : '#DDF4FF');
        strokeRoundRect(ctx, wx, wy, winW, winH, Math.min(winW, winH) * 0.22, rgba(INK, 0.4), Math.max(1.2, min * 0.003));
        line(ctx, wx + winW * 0.5, wy, wx + winW * 0.5, wy + winH, rgba(INK, 0.25), Math.max(1, min * 0.002));
      }
    }
    // awning
    const awY = y + bh * 0.66;
    const awH = bh * 0.1;
    const stripes = 6;
    for (let s = 0; s < stripes; s++) {
      const sx = x + (bw / stripes) * s;
      ctx.fillStyle = s % 2 === 0 ? CREAM : b.roof;
      ctx.beginPath();
      ctx.moveTo(sx, awY);
      ctx.lineTo(sx + bw / stripes, awY);
      ctx.lineTo(sx + bw / stripes, awY + awH);
      ctx.quadraticCurveTo(sx + bw / stripes / 2, awY + awH * 1.35, sx, awY + awH);
      ctx.closePath();
      ctx.fill();
    }
    ctx.strokeStyle = rgba(INK, 0.55);
    ctx.lineWidth = Math.max(2, min * 0.005);
    ctx.beginPath();
    ctx.moveTo(x, awY);
    ctx.lineTo(x + bw, awY);
    ctx.stroke();
    // shop window + door
    const shopY = awY + awH * 1.3;
    const shopH = base + h * 0.025 - shopY;
    fillRoundRect(ctx, x + bw * 0.1, shopY, bw * 0.52, shopH, min * 0.012, '#FFF7DE');
    strokeRoundRect(ctx, x + bw * 0.1, shopY, bw * 0.52, shopH, min * 0.012, rgba(INK, 0.55), Math.max(2, min * 0.005));
    // tiny display inside shop window
    fillRoundRect(ctx, x + bw * 0.14, shopY + shopH * 0.56, bw * 0.18, shopH * 0.36, 4, lighten(b.roof, 0.25));
    fillRoundRect(ctx, x + bw * 0.37, shopY + shopH * 0.42, bw * 0.2, shopH * 0.5, 4, lighten(b.color, 0.3));
    line(ctx, x + bw * 0.1, shopY + shopH * 0.5, x + bw * 0.62, shopY + shopH * 0.5, rgba(INK, 0.18), Math.max(1, min * 0.002));
    fillRoundRect(ctx, x + bw * 0.68, shopY, bw * 0.22, shopH, min * 0.012, darken(b.roof, 0.08));
    strokeRoundRect(ctx, x + bw * 0.68, shopY, bw * 0.22, shopH, min * 0.012, rgba(INK, 0.55), Math.max(2, min * 0.005));
    ellipse(ctx, x + bw * 0.72, shopY + shopH * 0.55, min * 0.005, min * 0.005, SUNNY);
    // sign board
    const signSize = Math.min(bw * 0.12, h * 0.034);
    if (signSize > 7) {
      ctx.save();
      ctx.font = font(700, signSize, true);
      const tw = ctx.measureText(b.sign).width;
      const sw = Math.min(bw * 0.86, tw + signSize * 1.2);
      const sx = x + (bw - sw) / 2;
      const sy = y + bh * 0.035;
      fillRoundRect(ctx, sx, sy, sw, signSize * 1.7, signSize * 0.5, CREAM);
      strokeRoundRect(ctx, sx, sy, sw, signSize * 1.7, signSize * 0.5, rgba(INK, 0.6), Math.max(1.5, min * 0.004));
      ctx.fillStyle = INK;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(b.sign, x + bw / 2, sy + signSize * 0.85);
      ctx.restore();
    }
  }

  // Sidewalk and road.
  ctx.fillStyle = '#F0DDC4';
  ctx.fillRect(0, base, w, h - base);
  const roadY = h * 0.862;
  ctx.fillStyle = '#5B638B';
  ctx.fillRect(0, roadY, w, h - roadY);
  ctx.fillStyle = '#FFD36E';
  for (let x = -w * 0.05; x < w; x += w * 0.13) fillRoundRect(ctx, x, roadY + (h - roadY) * 0.42, w * 0.07, Math.max(3, h * 0.007), 4, '#FFD36E');
  ctx.fillStyle = rgba(INK, 0.25);
  ctx.fillRect(0, roadY, w, Math.max(2, h * 0.004));
  // sidewalk seams
  ctx.strokeStyle = rgba(INK, 0.1);
  ctx.lineWidth = Math.max(1, min * 0.002);
  for (let i = 1; i < 6; i++) {
    const x = (w * i) / 6;
    line(ctx, x, base, x - (x - w / 2) * 0.08, roadY, rgba(INK, 0.1), Math.max(1, min * 0.002));
  }

  // Street lamp with bunting.
  const lampX = w * 0.075;
  const lampTop = h * 0.24;
  line(ctx, lampX, base + (roadY - base) * 0.9, lampX, lampTop, '#39406B', Math.max(4, min * 0.009));
  ctx.beginPath();
  ctx.moveTo(lampX, lampTop);
  ctx.quadraticCurveTo(lampX + w * 0.02, lampTop - h * 0.02, lampX + w * 0.05, lampTop + h * 0.015);
  ctx.strokeStyle = '#39406B';
  ctx.lineWidth = Math.max(4, min * 0.009);
  ctx.lineCap = 'round';
  ctx.stroke();
  fillRoundRect(ctx, lampX + w * 0.03, lampTop + h * 0.008, w * 0.038, h * 0.028, min * 0.02, '#FFF2B0');
  strokeRoundRect(ctx, lampX + w * 0.03, lampTop + h * 0.008, w * 0.038, h * 0.028, min * 0.02, rgba(INK, 0.7), Math.max(2, min * 0.005));
  // bunting between lamp and the next corner
  const buntY = h * 0.2;
  const buntPoints = 9;
  for (let i = 0; i < buntPoints; i++) {
    const p = i / (buntPoints - 1);
    const x1 = lampX + w * 0.01 + p * w * 0.3;
    const y1 = buntY + Math.sin(p * Math.PI) * h * 0.07;
    const x2 = lampX + w * 0.01 + ((i + 1) / (buntPoints - 1)) * w * 0.3;
    const y2 = buntY + Math.sin(((i + 1) / (buntPoints - 1)) * Math.PI) * h * 0.07;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.strokeStyle = rgba(INK, 0.35);
    ctx.lineWidth = Math.max(1.2, min * 0.002);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.lineTo((x1 + x2) / 2, (y1 + y2) / 2 + h * 0.03);
    ctx.closePath();
    ctx.fillStyle = [CORAL, SUNNY, MINT, VIOLET, '#FF8FB1'][i % 5];
    ctx.fill();
  }

  // Balloons tied near the flowers shop.
  const bx = w * 0.87;
  const by = h * 0.26;
  for (let i = 0; i < 3; i++) {
    const px = bx + (i - 1) * w * 0.035 + Math.sin(t * 1.2 + i) * w * 0.006;
    const py = by - i * h * 0.018 + Math.sin(t * 1.6 + i * 2) * h * 0.012;
    const r = min * 0.032;
    ellipse(ctx, px, py, r * 0.84, r, [CORAL, SUNNY, '#8EDDD5'][i]);
    ellipse(ctx, px - r * 0.25, py - r * 0.3, r * 0.2, r * 0.28, rgba('#FFFFFF', 0.45));
    ctx.beginPath();
    ctx.moveTo(px, py + r);
    ctx.quadraticCurveTo(px - w * 0.012, py + r * 3, w * 0.9, base);
    ctx.strokeStyle = rgba(INK, 0.4);
    ctx.lineWidth = Math.max(1.2, min * 0.0022);
    ctx.stroke();
  }

  // A small potted tree by the bakery.
  const tx = w * 0.205;
  line(ctx, tx, base + h * 0.015, tx, base - h * 0.085, '#7A4B2A', Math.max(5, min * 0.012));
  ellipse(ctx, tx, base - h * 0.115, min * 0.075, min * 0.07, '#54B36B', rgba(INK, 0.5), Math.max(2, min * 0.004));
  ellipse(ctx, tx - min * 0.04, base - h * 0.09, min * 0.05, min * 0.045, '#6CC77A', rgba(INK, 0.45), Math.max(2, min * 0.004));
  ellipse(ctx, tx + min * 0.045, base - h * 0.092, min * 0.045, min * 0.04, '#46A25F', rgba(INK, 0.45), Math.max(2, min * 0.004));
  fillRoundRect(ctx, tx - min * 0.055, base - h * 0.012, min * 0.11, h * 0.035, min * 0.012, '#E0794B');

  // Little birds in the sky.
  const birdColor = rgba(INK, 0.55);
  const birdFlock: [number, number, number][] = [
    [0.46, 0.17, 0],
    [0.52, 0.12, 1.4],
    [0.58, 0.19, 2.3],
  ];
  for (const [fx, fy, ph] of birdFlock) {
    const flap = Math.sin(t * 5 + ph) * min * 0.012;
    const bx2 = w * fx + Math.sin(t * 0.7 + ph) * w * 0.012;
    const by2 = h * fy + Math.cos(t * 0.9 + ph) * h * 0.01;
    ctx.beginPath();
    ctx.moveTo(bx2 - min * 0.028, by2 - min * 0.008 - flap);
    ctx.quadraticCurveTo(bx2 - min * 0.012, by2 - min * 0.012, bx2, by2);
    ctx.quadraticCurveTo(bx2 + min * 0.012, by2 - min * 0.012, bx2 + min * 0.028, by2 - min * 0.008 - flap);
    ctx.strokeStyle = birdColor;
    ctx.lineWidth = Math.max(2, min * 0.005);
    ctx.lineCap = 'round';
    ctx.stroke();
  }
}

// ---------------------------------------------------------------------------
// 2. Kitchen
// ---------------------------------------------------------------------------

function drawKitchen(ctx: CanvasRenderingContext2D, w: number, h: number, t: number): void {
  const portrait = h > w;
  const min = Math.min(w, h);
  const floorY = h * 0.78;
  // wall
  const wall = ctx.createLinearGradient(0, 0, 0, floorY);
  wall.addColorStop(0, '#FFEFD8');
  wall.addColorStop(1, '#FFDDBD');
  ctx.fillStyle = wall;
  ctx.fillRect(0, 0, w, floorY);

  // backsplash tiles
  const tileTop = h * 0.4;
  const tileBottom = h * 0.625;
  const tileSize = Math.max(26, min * 0.085);
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, tileTop, w, tileBottom - tileTop);
  ctx.clip();
  ctx.fillStyle = '#FFF9EF';
  ctx.fillRect(0, tileTop, w, tileBottom - tileTop);
  ctx.strokeStyle = '#F2D9BD';
  ctx.lineWidth = Math.max(2, min * 0.004);
  for (let x = 0; x <= w + tileSize; x += tileSize) {
    ctx.beginPath();
    ctx.moveTo(x, tileTop);
    ctx.lineTo(x, tileBottom);
    ctx.stroke();
  }
  for (let y = tileTop; y <= tileBottom + tileSize; y += tileSize * 0.55) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }
  // a few pastel accent tiles
  const accents = ['#FFE1E9', '#E3F3FF', '#FFF0BE'];
  for (let i = 0; i < 9; i++) {
    const cx = ((i * 0.37 + 0.08) % 1) * w;
    const cy = tileTop + ((i * 0.61) % 1) * (tileBottom - tileTop);
    ctx.fillStyle = rgba(accents[i % 3], 0.75);
    ctx.fillRect(Math.floor(cx / tileSize) * tileSize + 2, Math.floor(cy / (tileSize * 0.55)) * (tileSize * 0.55) + 2, tileSize - 3, tileSize * 0.55 - 3);
  }
  ctx.restore();
  line(ctx, 0, tileTop, w, tileTop, '#F0D3B5', Math.max(3, min * 0.006));
  line(ctx, 0, tileBottom, w, tileBottom, '#EAC8A5', Math.max(3, min * 0.006));

  // Floor: warm checker tiles.
  ctx.fillStyle = '#F1D2B0';
  ctx.fillRect(0, floorY, w, h - floorY);
  const cs = Math.max(44, min * 0.15);
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, floorY, w, h - floorY);
  ctx.clip();
  for (let row = 0; row < 4; row++) {
    for (let col = -1; col < Math.ceil(w / cs) + 2; col++) {
      if ((row + col) % 2 === 0) {
        ctx.fillStyle = '#E9BE93';
        ctx.fillRect(col * cs, floorY + row * cs * 0.52, cs, cs * 0.52);
      }
    }
  }
  ctx.restore();

  // Upper cabinets left and right.
  const cabH = h * 0.22;
  const cabY = h * 0.045;
  const cabColor = '#F7E3C6';
  const cabData = [
    { x: 0.02, w: portrait ? 0.3 : 0.25 },
    { x: portrait ? 0.68 : 0.74, w: portrait ? 0.3 : 0.24 },
  ];
  for (const c of cabData) {
    const cx = c.x * w;
    const cw = c.w * w;
    outlinedRoundRect(ctx, cx, cabY, cw, cabH, min * 0.018, cabColor, Math.max(2, min * 0.005), rgba(INK, 0.45));
    // two doors
    const doorW = (cw - min * 0.03) / 2;
    for (let d = 0; d < 2; d++) {
      const dx = cx + min * 0.01 + d * (doorW + min * 0.01);
      outlinedRoundRect(ctx, dx, cabY + min * 0.014, doorW, cabH - min * 0.028, min * 0.012, lighten(cabColor, 0.25), Math.max(1.5, min * 0.0035), rgba(INK, 0.3));
      const hx = d === 0 ? dx + doorW - min * 0.022 : dx + min * 0.022;
      fillRoundRect(ctx, hx - min * 0.006, cabY + cabH * 0.62, min * 0.012, cabH * 0.26, min * 0.006, '#C48E5A');
    }
  }

  // Window with curtains.
  const winX = (portrait ? 0.34 : 0.31) * w;
  const winW = (portrait ? 0.33 : 0.36) * w;
  const winY = h * 0.09;
  const winH = h * 0.29;
  // sky inside window
  ctx.save();
  roundRectPath(ctx, winX, winY, winW, winH, min * 0.025);
  ctx.clip();
  const skyGrad = ctx.createLinearGradient(0, winY, 0, winY + winH);
  skyGrad.addColorStop(0, '#7FD4FF');
  skyGrad.addColorStop(1, '#D6F3FF');
  ctx.fillStyle = skyGrad;
  ctx.fillRect(winX, winY, winW, winH);
  sun(ctx, winX + winW * 0.74, winY + winH * 0.28, min * 0.04, '#FFE06A');
  cloud(ctx, winX + winW * 0.28 + Math.sin(t * 0.25) * winW * 0.03, winY + winH * 0.44, min * 0.045);
  // distant hills/trees
  ellipse(ctx, winX + winW * 0.2, winY + winH * 1.02, winW * 0.42, winH * 0.28, '#8ED27E');
  ellipse(ctx, winX + winW * 0.76, winY + winH * 1.0, winW * 0.38, winH * 0.24, '#6BC17A');
  ctx.restore();
  strokeRoundRect(ctx, winX, winY, winW, winH, min * 0.025, '#FFFFFF', Math.max(8, min * 0.02));
  strokeRoundRect(ctx, winX, winY, winW, winH, min * 0.025, rgba(INK, 0.45), Math.max(2, min * 0.005));
  line(ctx, winX + winW / 2, winY, winX + winW / 2, winY + winH, '#FFFFFF', Math.max(5, min * 0.014));
  line(ctx, winX, winY + winH / 2, winX + winW, winY + winH / 2, '#FFFFFF', Math.max(5, min * 0.014));

  // Curtains.
  const curtainColor = '#FF9C8C';
  const curtainW = winW * 0.2;
  for (const side of [0, 1]) {
    const cx = side === 0 ? winX - curtainW * 0.32 : winX + winW - curtainW * 0.68;
    ctx.beginPath();
    ctx.moveTo(cx, winY - min * 0.04);
    ctx.lineTo(cx + curtainW, winY - min * 0.04);
    ctx.quadraticCurveTo(cx + curtainW * (side === 0 ? 0.55 : 1.35), winY + winH * 0.55, cx + curtainW * (side === 0 ? 0.92 : 1.08), winY + winH * 0.96);
    ctx.lineTo(cx, winY + winH * 0.96);
    ctx.closePath();
    ctx.fillStyle = curtainColor;
    ctx.fill();
    ctx.strokeStyle = rgba(INK, 0.35);
    ctx.lineWidth = Math.max(1.5, min * 0.0035);
    ctx.stroke();
    ctx.strokeStyle = rgba('#FFFFFF', 0.35);
    for (let i = 1; i < 3; i++) {
      ctx.beginPath();
      ctx.moveTo(cx + (curtainW * i) / 3, winY);
      ctx.quadraticCurveTo(cx + (curtainW * i) / 3, winY + winH * 0.5, cx + (curtainW * i) / 3.2, winY + winH * 0.94);
      ctx.stroke();
    }
  }
  // curtain rod
  line(ctx, winX - curtainW * 0.55, winY - min * 0.045, winX + winW + curtainW * 0.55, winY - min * 0.045, '#8A5A3B', Math.max(4, min * 0.011));
  ellipse(ctx, winX - curtainW * 0.55, winY - min * 0.045, min * 0.016, min * 0.016, '#FFD36E');
  ellipse(ctx, winX + winW + curtainW * 0.55, winY - min * 0.045, min * 0.016, min * 0.016, '#FFD36E');

  // Sill with plant.
  fillRoundRect(ctx, winX - winW * 0.05, winY + winH, winW * 1.1, min * 0.028, min * 0.01, '#FFFFFF');
  strokeRoundRect(ctx, winX - winW * 0.05, winY + winH, winW * 1.1, min * 0.028, min * 0.01, rgba(INK, 0.4), Math.max(2, min * 0.004));
  const plantX = winX + winW * 0.82;
  const plantY = winY + winH;
  fillRoundRect(ctx, plantX - min * 0.038, plantY - min * 0.052, min * 0.076, min * 0.055, min * 0.012, '#E27D5A');
  for (let i = 0; i < 5; i++) {
    const angle = -Math.PI * 0.86 + i * 0.42 + Math.sin(t * 1.1 + i) * 0.05;
    leaf(ctx, plantX, plantY - min * 0.05, min * 0.085, min * 0.026, angle, i % 2 ? '#4FAE63' : '#75C77D', rgba('#FFFFFF', 0.25));
  }

  // Fridge on the left.
  const fridgeX = w * 0.025;
  const fridgeW = (portrait ? 0.21 : 0.165) * w;
  const fridgeY = h * 0.24;
  const fridgeH = floorY - fridgeY + h * 0.008;
  outlinedRoundRect(ctx, fridgeX, fridgeY, fridgeW, fridgeH, min * 0.032, '#DDF1F2', Math.max(2, min * 0.005), rgba(INK, 0.5));
  fillRoundRect(ctx, fridgeX + min * 0.012, fridgeY + min * 0.012, fridgeW - min * 0.024, fridgeH * 0.34, min * 0.024, '#ECF9F9');
  line(ctx, fridgeX + min * 0.012, fridgeY + fridgeH * 0.37, fridgeX + fridgeW - min * 0.012, fridgeY + fridgeH * 0.37, rgba(INK, 0.3), Math.max(2, min * 0.004));
  // handles
  fillRoundRect(ctx, fridgeX + fridgeW - min * 0.045, fridgeY + fridgeH * 0.17, min * 0.014, fridgeH * 0.14, min * 0.007, '#7C93A4');
  fillRoundRect(ctx, fridgeX + fridgeW - min * 0.045, fridgeY + fridgeH * 0.42, min * 0.014, fridgeH * 0.16, min * 0.007, '#7C93A4');
  // magnets & notes
  const noteW = fridgeW * 0.34;
  fillRoundRect(ctx, fridgeX + fridgeW * 0.14, fridgeY + fridgeH * 0.46, noteW, noteW * 1.1, 3, '#FFF3A8');
  ctx.save();
  ctx.translate(fridgeX + fridgeW * 0.14 + noteW / 2, fridgeY + fridgeH * 0.46 + noteW * 0.55);
  ctx.rotate(-0.06);
  const chalk = rgba(INK, 0.55);
  line(ctx, -noteW * 0.3, -noteW * 0.15, noteW * 0.3, -noteW * 0.15, chalk, Math.max(1.5, min * 0.003));
  line(ctx, -noteW * 0.3, 0, noteW * 0.2, 0, chalk, Math.max(1.5, min * 0.003));
  line(ctx, -noteW * 0.3, noteW * 0.15, noteW * 0.26, noteW * 0.15, chalk, Math.max(1.5, min * 0.003));
  ctx.restore();
  heartPath(ctx, fridgeX + fridgeW * 0.32, fridgeY + fridgeH * 0.46, min * 0.018);
  ctx.fillStyle = CORAL;
  ctx.fill();
  ellipse(ctx, fridgeX + fridgeW * 0.62, fridgeY + fridgeH * 0.52, min * 0.02, min * 0.02, SUNNY);
  fillStar(ctx, fridgeX + fridgeW * 0.68, fridgeY + fridgeH * 0.64, min * 0.024, min * 0.011, VIOLET);
  ellipse(ctx, fridgeX + fridgeW * 0.45, fridgeY + fridgeH * 0.4, min * 0.016, min * 0.016, MINT);

  // Hanging pans above the counter on the right.
  const railY = h * 0.375;
  const railX1 = w * (portrait ? 0.7 : 0.68);
  const railX2 = w * 0.97;
  line(ctx, railX1, railY, railX2, railY, '#4C567A', Math.max(4, min * 0.01));
  const pans = [
    { fx: 0.15, r: 0.05, color: '#5D688C' },
    { fx: 0.38, r: 0.06, color: '#FF7D62' },
    { fx: 0.64, r: 0.047, color: '#5D688C' },
    { fx: 0.85, r: 0.055, color: '#FFC83D' },
  ];
  for (const p of pans) {
    const px = railX1 + (railX2 - railX1) * p.fx;
    const pr = p.r * min;
    const sway = Math.sin(t * 0.9 + p.fx * 7) * 0.025;
    ctx.save();
    ctx.translate(px, railY);
    ctx.rotate(sway);
    line(ctx, 0, 0, 0, min * 0.045, '#4C567A', Math.max(2, min * 0.005));
    ellipse(ctx, 0, min * 0.045 + pr, pr, pr, p.color, rgba(INK, 0.55), Math.max(2, min * 0.004));
    ellipse(ctx, 0, min * 0.045 + pr, pr * 0.62, pr * 0.62, rgba(INK, 0.15));
    ctx.restore();
  }

  // Countertop and cabinets.
  const counterY = floorY - h * 0.115;
  const counterH = h * 0.035;
  const cabFrontTop = counterY + counterH;
  // base cabinets spread across the whole width
  ctx.fillStyle = '#E9C29A';
  ctx.fillRect(0, cabFrontTop, w, floorY - cabFrontTop);
  const baseDoorCount = Math.max(4, Math.round(w / (min * 0.24)));
  const baseDoorW = w / baseDoorCount;
  for (let i = 0; i < baseDoorCount; i++) {
    const dx = i * baseDoorW + min * 0.01;
    outlinedRoundRect(ctx, dx, cabFrontTop + min * 0.02, baseDoorW - min * 0.02, floorY - cabFrontTop - min * 0.035, min * 0.014, i % 2 === 0 ? '#F5DFC3' : '#F1D5B2', Math.max(1.6, min * 0.004), rgba(INK, 0.35));
    ellipse(ctx, dx + (baseDoorW - min * 0.02) * (i % 2 === 0 ? 0.84 : 0.16), cabFrontTop + (floorY - cabFrontTop) * 0.36, min * 0.014, min * 0.014, '#B5804F');
  }
  // stove/oven front
  const stoveX = w * (portrait ? 0.26 : 0.3);
  const stoveW = w * (portrait ? 0.38 : 0.3);
  fillRoundRect(ctx, stoveX, cabFrontTop, stoveW, floorY - cabFrontTop, 0, '#56618A');
  outlinedRoundRect(ctx, stoveX + stoveW * 0.08, cabFrontTop + (floorY - cabFrontTop) * 0.16, stoveW * 0.84, (floorY - cabFrontTop) * 0.58, min * 0.014, '#39456F', Math.max(2, min * 0.004), rgba(INK, 0.6));
  fillRoundRect(ctx, stoveX + stoveW * 0.16, cabFrontTop + (floorY - cabFrontTop) * 0.24, stoveW * 0.68, (floorY - cabFrontTop) * 0.34, min * 0.01, '#7FD4EA');
  ctx.fillStyle = rgba('#FFFFFF', 0.28);
  ctx.beginPath();
  ctx.moveTo(stoveX + stoveW * 0.22, cabFrontTop + (floorY - cabFrontTop) * 0.58);
  ctx.lineTo(stoveX + stoveW * 0.44, cabFrontTop + (floorY - cabFrontTop) * 0.24);
  ctx.lineTo(stoveX + stoveW * 0.54, cabFrontTop + (floorY - cabFrontTop) * 0.24);
  ctx.lineTo(stoveX + stoveW * 0.32, cabFrontTop + (floorY - cabFrontTop) * 0.58);
  ctx.closePath();
  ctx.fill();
  for (let k = 0; k < 4; k++) {
    ellipse(ctx, stoveX + stoveW * (0.15 + k * 0.23), cabFrontTop + (floorY - cabFrontTop) * 0.09, min * 0.014, min * 0.014, '#FFF1D0', rgba(INK, 0.4), Math.max(1.5, min * 0.003));
  }

  // Countertop slab
  ctx.fillStyle = '#FFF6E8';
  ctx.fillRect(0, counterY, w, counterH);
  line(ctx, 0, counterY, w, counterY, '#FFFFFF', Math.max(3, min * 0.007));
  line(ctx, 0, counterY + counterH, w, counterY + counterH, rgba(INK, 0.35), Math.max(2, min * 0.005));

  // Stove top with pot and steam.
  const potX = stoveX + stoveW * 0.36;
  const potY = counterY;
  ellipse(ctx, potX + stoveW * 0.3, potY - min * 0.008, stoveW * 0.36, min * 0.016, '#39456F');
  fillRoundRect(ctx, potX, potY - min * 0.095, stoveW * 0.44, min * 0.09, min * 0.022, '#FF7D62');
  strokeRoundRect(ctx, potX, potY - min * 0.095, stoveW * 0.44, min * 0.09, min * 0.022, rgba(INK, 0.55), Math.max(2, min * 0.004));
  fillRoundRect(ctx, potX - min * 0.02, potY - min * 0.108, stoveW * 0.44 + min * 0.04, min * 0.024, min * 0.012, '#D85A45');
  fillRoundRect(ctx, potX + stoveW * 0.1, potY - min * 0.126, min * 0.032, min * 0.02, min * 0.008, '#39456F');
  for (let s = 0; s < 3; s++) {
    const phase = (t * 0.42 + s * 0.33) % 1;
    const sx = potX + stoveW * (0.16 + s * 0.13) + Math.sin(phase * Math.PI * 2 + s) * min * 0.012;
    const sy = potY - min * 0.13 - phase * min * 0.13;
    ctx.save();
    ctx.globalAlpha = Math.sin(phase * Math.PI) * 0.55;
    ellipse(ctx, sx, sy, min * 0.022 + phase * min * 0.012, min * 0.03 + phase * min * 0.012, '#FFFFFF');
    ctx.restore();
  }

  // Kettle and fruit bowl on the counter.
  const bowlX = w * 0.7;
  if (!portrait) {
    // kettle on the left of the window
    const kx = w * 0.235;
    ellipse(ctx, kx, counterY - min * 0.036, min * 0.045, min * 0.045, '#8EDDD5', rgba(INK, 0.5), Math.max(2, min * 0.004));
    fillRoundRect(ctx, kx - min * 0.032, counterY - min * 0.085, min * 0.064, min * 0.02, min * 0.008, '#56618A');
    line(ctx, kx + min * 0.036, counterY - min * 0.045, kx + min * 0.072, counterY - min * 0.07, '#56618A', Math.max(3, min * 0.008));
    ctx.beginPath();
    ctx.arc(kx, counterY - min * 0.083, min * 0.042, Math.PI * 1.1, Math.PI * 1.9);
    ctx.strokeStyle = '#56618A';
    ctx.lineWidth = Math.max(2.5, min * 0.007);
    ctx.stroke();
  }
  // fruit bowl
  ellipse(ctx, bowlX, counterY - min * 0.012, min * 0.09, min * 0.03, '#B7A4F4', rgba(INK, 0.45), Math.max(2, min * 0.004));
  ellipse(ctx, bowlX - min * 0.035, counterY - min * 0.03, min * 0.03, min * 0.03, '#FF8A5B');
  ellipse(ctx, bowlX + min * 0.012, counterY - min * 0.036, min * 0.032, min * 0.032, '#FFD36E');
  ellipse(ctx, bowlX + min * 0.05, counterY - min * 0.025, min * 0.028, min * 0.028, '#E95D74');
  leaf(ctx, bowlX + min * 0.012, counterY - min * 0.066, min * 0.034, min * 0.014, -0.6, '#54B36B');

  // Utensil crock.
  const crockX = w * 0.875;
  fillRoundRect(ctx, crockX - min * 0.03, counterY - min * 0.08, min * 0.06, min * 0.08, min * 0.012, '#FFD36E');
  strokeRoundRect(ctx, crockX - min * 0.03, counterY - min * 0.08, min * 0.06, min * 0.08, min * 0.012, rgba(INK, 0.45), Math.max(2, min * 0.004));
  for (let i = 0; i < 3; i++) {
    const ux = crockX - min * 0.02 + i * min * 0.02;
    line(ctx, ux, counterY - min * 0.08, ux + (i - 1) * min * 0.02, counterY - min * 0.16, '#6B4632', Math.max(2.5, min * 0.006));
    ellipse(ctx, ux + (i - 1) * min * 0.02, counterY - min * 0.166, min * 0.014, min * 0.02, i === 1 ? '#D1D8E3' : '#C48E5A');
  }

  // Wall clock with a moving second hand.
  const clockX = w * (portrait ? 0.86 : 0.64);
  const clockY = h * 0.105;
  const clockR = min * 0.056;
  if (clockR > 12) {
    ellipse(ctx, clockX, clockY, clockR, clockR, '#FFFFFF', rgba(INK, 0.55), Math.max(2.5, min * 0.006));
    ellipse(ctx, clockX, clockY, clockR * 0.84, clockR * 0.84, '#FFF6E6');
    for (let i = 0; i < 12; i++) {
      const a = (i / 12) * Math.PI * 2;
      const r1 = clockR * (i % 3 === 0 ? 0.66 : 0.74);
      line(ctx, clockX + Math.cos(a) * r1, clockY + Math.sin(a) * r1, clockX + Math.cos(a) * clockR * 0.84, clockY + Math.sin(a) * clockR * 0.84, rgba(INK, 0.55), Math.max(1.5, clockR * 0.05));
    }
    line(ctx, clockX, clockY, clockX + clockR * 0.34, clockY - clockR * 0.24, INK, Math.max(2.5, clockR * 0.08));
    line(ctx, clockX, clockY, clockX - clockR * 0.1, clockY - clockR * 0.56, INK, Math.max(2, clockR * 0.06));
    const sa = t * 0.6 - Math.PI / 2;
    line(ctx, clockX, clockY, clockX + Math.cos(sa) * clockR * 0.68, clockY + Math.sin(sa) * clockR * 0.68, CORAL, Math.max(1.5, clockR * 0.045));
    ellipse(ctx, clockX, clockY, clockR * 0.09, clockR * 0.09, CORAL);
  }
}

// ---------------------------------------------------------------------------
// 3. Jungle
// ---------------------------------------------------------------------------

function drawJungle(ctx: CanvasRenderingContext2D, w: number, h: number, t: number): void {
  const portrait = h > w;
  const min = Math.min(w, h);
  const horizon = h * (portrait ? 0.56 : 0.6);
  sky(ctx, w, h, '#8FE3D6', '#FFF2B8', horizon + 2);

  // Sun with soft rays.
  const sx = w * 0.78;
  const sy = h * 0.14;
  const sr = min * 0.07;
  for (let i = 0; i < 10; i++) {
    const a = (i / 10) * Math.PI * 2 + t * 0.03;
    ctx.save();
    ctx.globalAlpha = 0.12;
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.lineTo(sx + Math.cos(a - 0.08) * w * 0.6, sy + Math.sin(a - 0.08) * w * 0.6);
    ctx.lineTo(sx + Math.cos(a + 0.08) * w * 0.6, sy + Math.sin(a + 0.08) * w * 0.6);
    ctx.closePath();
    ctx.fillStyle = '#FFF7C2';
    ctx.fill();
    ctx.restore();
  }
  sun(ctx, sx, sy, sr, '#FFE77A');

  // Distant hills and volcano.
  ellipse(ctx, w * 0.18, horizon + h * 0.01, w * 0.42, h * 0.13, '#7FD3AE');
  ellipse(ctx, w * 0.6, horizon + h * 0.02, w * 0.45, h * 0.11, '#6FC9A4');
  ctx.beginPath();
  ctx.moveTo(w * 0.24, horizon + h * 0.01);
  ctx.lineTo(w * 0.4, horizon - h * 0.2);
  ctx.quadraticCurveTo(w * 0.44, horizon - h * 0.15, w * 0.48, horizon - h * 0.2);
  ctx.lineTo(w * 0.64, horizon + h * 0.01);
  ctx.closePath();
  ctx.fillStyle = '#63BFAE';
  ctx.fill();

  // Mist band.
  ctx.fillStyle = rgba('#FFFFFF', 0.24);
  ctx.fillRect(0, horizon - h * 0.05, w, h * 0.09);

  // Back tree line.
  const backCount = 9;
  for (let i = 0; i < backCount; i++) {
    const x = (i / (backCount - 1)) * w + (hash01(`jb${i}`) - 0.5) * w * 0.08;
    const trunkH = h * (0.13 + hash01(`jbt${i}`) * 0.09);
    const baseY = horizon + h * 0.03;
    line(ctx, x, baseY, x + (hash01(`jbs${i}`) - 0.5) * w * 0.02, baseY - trunkH, '#2F7F68', Math.max(4, min * 0.012));
    const r = min * (0.07 + hash01(`jbc${i}`) * 0.035);
    ellipse(ctx, x, baseY - trunkH, r * 1.35, r * 0.72, '#3A9477');
    ellipse(ctx, x - r * 0.6, baseY - trunkH + r * 0.2, r * 0.75, r * 0.55, '#2F886B');
    ellipse(ctx, x + r * 0.65, baseY - trunkH + r * 0.16, r * 0.8, r * 0.55, '#47A182');
  }

  // Ground.
  const ground = ctx.createLinearGradient(0, horizon, 0, h);
  ground.addColorStop(0, '#6FCB76');
  ground.addColorStop(1, '#2F8E58');
  ctx.fillStyle = ground;
  ctx.fillRect(0, horizon + h * 0.035, w, h);
  // A warm dirt path for the characters.
  ctx.beginPath();
  ctx.moveTo(w * 0.2, horizon + h * 0.05);
  ctx.quadraticCurveTo(w * 0.32, h * 0.72, w * 0.06, h);
  ctx.lineTo(w * 0.94, h);
  ctx.quadraticCurveTo(w * 0.68, h * 0.72, w * 0.8, horizon + h * 0.05);
  ctx.closePath();
  const pathGrad = ctx.createLinearGradient(0, horizon, 0, h);
  pathGrad.addColorStop(0, '#E7C48D');
  pathGrad.addColorStop(1, '#C99B62');
  ctx.fillStyle = pathGrad;
  ctx.fill();

  // River glint at the left.
  ctx.save();
  ctx.globalAlpha = 0.8;
  ctx.beginPath();
  ctx.moveTo(0, horizon + h * 0.055);
  ctx.quadraticCurveTo(w * 0.15, horizon + h * 0.1, w * 0.12, h * 0.8);
  ctx.lineTo(-w * 0.05, h * 0.8);
  ctx.lineTo(-w * 0.05, horizon + h * 0.055);
  ctx.closePath();
  ctx.fillStyle = '#60C8E8';
  ctx.fill();
  for (let i = 0; i < 5; i++) {
    const yy = horizon + h * (0.1 + i * 0.075);
    const off = Math.sin(t * 1.2 + i) * w * 0.014;
    ctx.beginPath();
    ctx.moveTo(w * 0.01 + off, yy);
    ctx.quadraticCurveTo(w * 0.05 + off, yy - h * 0.012, w * 0.09 + off, yy);
    ctx.strokeStyle = rgba('#FFFFFF', 0.65);
    ctx.lineWidth = Math.max(2, min * 0.004);
    ctx.stroke();
  }
  ctx.restore();

  // Grass tufts.
  for (let i = 0; i < 24; i++) {
    const gx = hash01(`jgx${i}`) * w;
    const gy = horizon + h * (0.08 + hash01(`jgy${i}`) * 0.36);
    if (gx > w * 0.16 && gx < w * 0.84 && gy > h * 0.64) continue;
    const hh = h * (0.02 + hash01(`jgh${i}`) * 0.018);
    ctx.strokeStyle = i % 2 ? '#2F8E58' : '#52B368';
    ctx.lineWidth = Math.max(2, min * 0.004);
    ctx.lineCap = 'round';
    for (let k = -1; k <= 1; k++) {
      ctx.beginPath();
      ctx.moveTo(gx + k * min * 0.008, gy);
      ctx.quadraticCurveTo(gx + k * min * 0.014, gy - hh * 0.6, gx + k * min * 0.02 + Math.sin(t + i) * 2, gy - hh);
      ctx.stroke();
    }
  }

  // Large jungle trees framing the scene.
  const trees = [
    { fx: 0.02, top: 0.08, lean: 0.07, scale: 1 },
    { fx: 0.98, top: 0.1, lean: -0.07, scale: 0.95 },
    { fx: 0.17, top: 0.03, lean: -0.03, scale: 0.72 },
    { fx: 0.84, top: 0.02, lean: 0.03, scale: 0.7 },
  ];
  for (let ti = 0; ti < trees.length; ti++) {
    const tree = trees[ti];
    const baseX = w * tree.fx;
    const baseY = horizon + h * 0.11;
    const topX = baseX + w * tree.lean;
    const topY = h * tree.top;
    const trunkW = min * 0.07 * tree.scale;
    ctx.beginPath();
    ctx.moveTo(baseX - trunkW * 0.62, baseY);
    ctx.quadraticCurveTo(baseX - trunkW * 0.34 + (topX - baseX) * 0.4, (baseY + topY) / 2, topX - trunkW * 0.28, topY);
    ctx.lineTo(topX + trunkW * 0.28, topY);
    ctx.quadraticCurveTo(baseX + trunkW * 0.34 + (topX - baseX) * 0.6, (baseY + topY) / 2, baseX + trunkW * 0.62, baseY);
    ctx.closePath();
    ctx.fillStyle = '#8B5A3C';
    ctx.fill();
    ctx.strokeStyle = rgba(INK, 0.35);
    ctx.lineWidth = Math.max(2, min * 0.004);
    ctx.stroke();
    // trunk vines / bark lines
    ctx.strokeStyle = rgba('#5E3A23', 0.5);
    ctx.lineWidth = Math.max(2, min * 0.004);
    for (let k = 0; k < 3; k++) {
      ctx.beginPath();
      ctx.moveTo(baseX + (k - 1) * trunkW * 0.26, baseY - (baseY - topY) * 0.12);
      ctx.quadraticCurveTo(baseX + (k - 1) * trunkW * 0.3 + (topX - baseX) * 0.35, (baseY + topY) / 2, topX + (k - 1) * trunkW * 0.16, topY + (baseY - topY) * 0.2);
      ctx.stroke();
    }
    // canopy
    const cr = min * 0.13 * tree.scale;
    const canopy = ['#2E8B57', '#3FA462', '#57BA72', '#2E8B57', '#4CB06B'];
    for (let k = 0; k < 5; k++) {
      const a = (k / 5) * Math.PI * 2 + ti;
      ellipse(ctx, topX + Math.cos(a) * cr * 0.7, topY + Math.sin(a) * cr * 0.36 + cr * 0.18, cr * 0.78, cr * 0.56, canopy[k]);
    }
    ellipse(ctx, topX, topY + cr * 0.12, cr * 0.85, cr * 0.56, '#3EA060');
    // highlight leaves
    for (let k = 0; k < 6; k++) {
      const a = k * 1.3 + ti * 0.8;
      leaf(ctx, topX + Math.cos(a) * cr * 0.4, topY + Math.sin(a) * cr * 0.25, cr * 0.55, cr * 0.14, a + 0.4, k % 2 ? '#74CC7E' : '#58BD73', rgba('#FFFFFF', 0.2));
    }
  }

  // Hanging vines with leaves.
  for (let v = 0; v < 5; v++) {
    const vx = w * (0.12 + v * 0.19 + (hash01(`jv${v}`) - 0.5) * 0.05);
    const len = h * (0.16 + hash01(`jvl${v}`) * 0.14);
    const sway = Math.sin(t * 0.8 + v * 1.7) * w * 0.012;
    ctx.beginPath();
    ctx.moveTo(vx, 0);
    ctx.quadraticCurveTo(vx + sway * 0.4, len * 0.5, vx + sway, len);
    ctx.strokeStyle = '#3D8F5E';
    ctx.lineWidth = Math.max(3, min * 0.006);
    ctx.stroke();
    for (let k = 1; k <= 4; k++) {
      const p = k / 4.5;
      const lx = vx + sway * p * p;
      const ly = len * p;
      leaf(ctx, lx, ly, min * 0.048, min * 0.018, 0.5 + (k % 2) * 1.2 + sway, k % 2 ? '#61C477' : '#49AE66', rgba('#1B1740', 0.12));
    }
  }

  // Big foreground monstera leaves in corners.
  const fgLeaves: [number, number, number, number, number, string][] = [
    [-w * 0.01, h * 0.72, min * 0.22, min * 0.09, -0.45, '#2F9460'],
    [-w * 0.02, h * 0.84, min * 0.24, min * 0.1, -0.15, '#237C52'],
    [w * 1.01, h * 0.7, min * 0.21, min * 0.085, Math.PI + 0.5, '#2F9460'],
    [w * 1.02, h * 0.84, min * 0.22, min * 0.1, Math.PI + 0.18, '#237C52'],
    [w * 0.02, h * 0.1, min * 0.15, min * 0.06, 0.55, '#4BB06E'],
    [w * 0.98, h * 0.12, min * 0.15, min * 0.06, Math.PI - 0.6, '#4BB06E'],
  ];
  for (const [lx, ly, len, wid, rot, color] of fgLeaves) {
    leaf(ctx, lx, ly + Math.sin(t * 0.9 + lx) * h * 0.004, len, wid, rot, color, rgba('#B8F2C2', 0.35));
    leaf(ctx, lx, ly, len * 0.82, wid * 0.86, rot + 0.28, color, rgba('#B8F2C2', 0.25));
  }

  // Flowers.
  const flowers = [
    [0.1, 0.645], [0.9, 0.65], [0.24, 0.87], [0.8, 0.9],
  ];
  flowers.forEach(([fx, fy], i) => {
    const fxx = w * fx;
    const fyy = h * fy;
    const fr = min * 0.022;
    line(ctx, fxx, fyy, fxx + Math.sin(t * 1.1 + i) * w * 0.007, fyy - h * 0.05, '#3D8F5E', Math.max(2.5, min * 0.005));
    for (let k = 0; k < 6; k++) {
      const a = (k / 6) * Math.PI * 2;
      ellipse(ctx, fxx + Math.cos(a) * fr, fyy - h * 0.052 + Math.sin(a) * fr, fr * 0.62, fr * 0.62, i % 2 ? '#FF8FB1' : '#FFC83D');
    }
    ellipse(ctx, fxx, fyy - h * 0.052, fr * 0.48, fr * 0.48, i % 2 ? '#FFD36E' : '#FF9642');
  });

  // Butterflies and fireflies.
  for (let i = 0; i < 3; i++) {
    const bx = w * (0.3 + i * 0.2) + Math.sin(t * 0.8 + i * 2.2) * w * 0.07;
    const by = h * (0.32 + i * 0.07) + Math.sin(t * 1.7 + i) * h * 0.04;
    const flap = 0.35 + Math.abs(Math.sin(t * 9 + i)) * 0.65;
    const cols = ['#FFD36E', '#FF9CC2', '#B79AF5'];
    ctx.save();
    ctx.translate(bx, by);
    ctx.rotate(Math.sin(t * 0.8 + i) * 0.25);
    ellipse(ctx, -min * 0.017 * flap, -min * 0.004, min * 0.022 * flap, min * 0.028, cols[i]);
    ellipse(ctx, min * 0.017 * flap, -min * 0.004, min * 0.022 * flap, min * 0.028, cols[i]);
    ellipse(ctx, -min * 0.013 * flap, min * 0.018, min * 0.016 * flap, min * 0.018, lighten(cols[i], 0.2));
    ellipse(ctx, min * 0.013 * flap, min * 0.018, min * 0.016 * flap, min * 0.018, lighten(cols[i], 0.2));
    line(ctx, 0, -min * 0.018, 0, min * 0.022, INK, Math.max(2, min * 0.004));
    ctx.restore();
  }
  for (let i = 0; i < 10; i++) {
    const fx = hash01(`fire${i}`) * w;
    const fy = h * (0.42 + hash01(`firey${i}`) * 0.35);
    const glow = 0.35 + 0.65 * Math.abs(Math.sin(t * 1.3 + i));
    ctx.save();
    ctx.globalAlpha = glow * 0.5;
    ellipse(ctx, fx, fy, min * 0.018, min * 0.018, '#FFF6A8');
    ctx.globalAlpha = glow;
    ellipse(ctx, fx, fy, min * 0.006, min * 0.006, '#FFFFFF');
    ctx.restore();
  }
}

// ---------------------------------------------------------------------------
// 4. Beach
// ---------------------------------------------------------------------------

function drawBeach(ctx: CanvasRenderingContext2D, w: number, h: number, t: number): void {
  const portrait = h > w;
  const min = Math.min(w, h);
  const horizon = h * (portrait ? 0.46 : 0.47);
  const shore = h * (portrait ? 0.62 : 0.63);
  sky(ctx, w, h, '#67C7FF', '#FFE9D4', horizon + 2);
  sun(ctx, w * 0.78, h * 0.14, min * 0.075, '#FFE06A');

  const drift = (t * w * 0.006) % (w * 1.3);
  cloud(ctx, ((w * 0.1 + drift) % (w * 1.3)) - w * 0.1, h * 0.2, min * 0.06);
  cloud(ctx, ((w * 0.48 + drift * 0.5) % (w * 1.3)) - w * 0.1, h * 0.1, min * 0.045, '#FFFFFF', 0.8);
  cloud(ctx, ((w * 0.9 + drift * 0.7) % (w * 1.3)) - w * 0.1, h * 0.25, min * 0.05, '#FFF6EA', 0.75);

  // Ocean.
  const sea = ctx.createLinearGradient(0, horizon, 0, shore);
  sea.addColorStop(0, '#2F9EE0');
  sea.addColorStop(0.6, '#56C3EA');
  sea.addColorStop(1, '#93E4F1');
  ctx.fillStyle = sea;
  ctx.fillRect(0, horizon, w, shore - horizon + h * 0.02);
  line(ctx, 0, horizon, w, horizon, rgba('#FFFFFF', 0.45), Math.max(2, min * 0.004));
  // sun reflection
  for (let i = 0; i < 6; i++) {
    const yy = horizon + (shore - horizon) * (0.12 + i * 0.14);
    const ww = w * (0.04 + i * 0.012) * (0.8 + 0.3 * Math.sin(t * 2 + i));
    fillRoundRect(ctx, w * 0.78 - ww / 2 + Math.sin(t * 1.5 + i) * w * 0.01, yy, ww, Math.max(2, h * 0.006), 4, rgba('#FFF3B0', 0.55));
  }
  // waves
  for (let row = 0; row < 4; row++) {
    const yy = horizon + (shore - horizon) * (0.2 + row * 0.2);
    for (let i = 0; i < 7; i++) {
      const xx = ((i / 6) * w + row * w * 0.09 + t * w * (0.01 + row * 0.004)) % (w + w * 0.15) - w * 0.075;
      ctx.beginPath();
      ctx.moveTo(xx - w * 0.04, yy);
      ctx.quadraticCurveTo(xx - w * 0.018, yy - h * (0.008 + row * 0.003), xx + w * 0.02, yy);
      ctx.strokeStyle = rgba('#FFFFFF', 0.45 - row * 0.05);
      ctx.lineWidth = Math.max(2, min * (0.004 + row * 0.001));
      ctx.lineCap = 'round';
      ctx.stroke();
    }
  }
  // sailboat
  const boatX = w * 0.2 + Math.sin(t * 0.4) * w * 0.01;
  const boatY = horizon + (shore - horizon) * 0.22;
  ctx.beginPath();
  ctx.moveTo(boatX - min * 0.04, boatY);
  ctx.quadraticCurveTo(boatX, boatY + min * 0.035, boatX + min * 0.045, boatY);
  ctx.closePath();
  ctx.fillStyle = '#E9604B';
  ctx.fill();
  line(ctx, boatX, boatY, boatX, boatY - min * 0.08, '#75513B', Math.max(2, min * 0.005));
  ctx.beginPath();
  ctx.moveTo(boatX + min * 0.006, boatY - min * 0.078);
  ctx.lineTo(boatX + min * 0.055, boatY - min * 0.02);
  ctx.lineTo(boatX + min * 0.006, boatY - min * 0.02);
  ctx.closePath();
  ctx.fillStyle = '#FFF8EE';
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(boatX - min * 0.006, boatY - min * 0.068);
  ctx.lineTo(boatX - min * 0.04, boatY - min * 0.02);
  ctx.lineTo(boatX - min * 0.006, boatY - min * 0.02);
  ctx.closePath();
  ctx.fillStyle = '#FFD36E';
  ctx.fill();

  // Sand.
  const sand = ctx.createLinearGradient(0, shore, 0, h);
  sand.addColorStop(0, '#FFE8B0');
  sand.addColorStop(1, '#F5CB7E');
  ctx.fillStyle = sand;
  ctx.fillRect(0, shore, w, h - shore);
  // Foam edge.
  ctx.beginPath();
  ctx.moveTo(0, shore + h * 0.01);
  for (let x = 0; x <= w + w * 0.05; x += w * 0.05) {
    ctx.quadraticCurveTo(x - w * 0.025, shore - h * 0.014 + Math.sin(x * 0.01 + t * 1.4) * h * 0.008, x + w * 0.025, shore + h * 0.012 + Math.sin(x * 0.013 + t * 1.2) * h * 0.01);
  }
  ctx.lineTo(w, shore + h * 0.035);
  ctx.lineTo(0, shore + h * 0.035);
  ctx.closePath();
  ctx.fillStyle = rgba('#FFFFFF', 0.72);
  ctx.fill();

  // Sand dots / shells / starfish.
  for (let i = 0; i < 26; i++) {
    const px = hash01(`sand${i}`) * w;
    const py = shore + h * 0.05 + hash01(`sandy${i}`) * (h - shore - h * 0.08);
    ellipse(ctx, px, py, min * 0.004 + hash01(`sandr${i}`) * min * 0.004, min * 0.003, rgba('#B8874C', 0.32));
  }
  // Starfish.
  const starX = w * 0.14;
  const starY = h * 0.93;
  ctx.save();
  ctx.translate(starX, starY);
  ctx.rotate(-0.25);
  for (let i = 0; i < 5; i++) {
    ctx.rotate((Math.PI * 2) / 5);
    ctx.beginPath();
    ctx.ellipse(0, -min * 0.024, min * 0.012, min * 0.026, 0, 0, Math.PI * 2);
    ctx.fillStyle = '#FF9B6A';
    ctx.fill();
  }
  ellipse(ctx, 0, 0, min * 0.014, min * 0.014, '#FFB588');
  ctx.restore();

  // Surfboard stuck in the sand at the left.
  ctx.save();
  ctx.translate(w * 0.065, h * 0.72);
  ctx.rotate(0.12);
  ellipse(ctx, 0, 0, min * 0.04, min * 0.17, '#FF8FB1', rgba(INK, 0.45), Math.max(2, min * 0.004));
  const stripeGrad = ctx.createLinearGradient(-min * 0.04, 0, min * 0.04, 0);
  stripeGrad.addColorStop(0, rgba('#FFD36E', 0));
  stripeGrad.addColorStop(0.5, '#FFD36E');
  stripeGrad.addColorStop(1, rgba('#FFD36E', 0));
  fillRoundRect(ctx, -min * 0.04, -min * 0.012, min * 0.08, min * 0.024, 2, stripeGrad);
  fillRoundRect(ctx, -min * 0.032, min * 0.025, min * 0.064, min * 0.02, 2, rgba('#FFFFFF', 0.65));
  ctx.restore();

  // Palm tree on the right.
  const palmBaseX = w * 0.9;
  const palmBaseY = h * 0.88;
  const palmTopX = w * (portrait ? 0.82 : 0.86);
  const palmTopY = h * 0.25;
  ctx.beginPath();
  ctx.moveTo(palmBaseX - min * 0.04, palmBaseY);
  ctx.quadraticCurveTo(palmBaseX - min * 0.075, h * 0.55, palmTopX - min * 0.022, palmTopY);
  ctx.lineTo(palmTopX + min * 0.022, palmTopY);
  ctx.quadraticCurveTo(palmBaseX - min * 0.015, h * 0.55, palmBaseX + min * 0.04, palmBaseY);
  ctx.closePath();
  ctx.fillStyle = '#B57A4D';
  ctx.fill();
  ctx.strokeStyle = rgba(INK, 0.45);
  ctx.lineWidth = Math.max(2, min * 0.005);
  ctx.stroke();
  for (let i = 1; i < 6; i++) {
    const p = i / 6;
    const xx = palmBaseX + (palmTopX - palmBaseX) * p * 0.75;
    const yy = palmBaseY + (palmTopY - palmBaseY) * p;
    ctx.beginPath();
    ctx.moveTo(xx - min * 0.03, yy);
    ctx.quadraticCurveTo(xx, yy - min * 0.012, xx + min * 0.03, yy);
    ctx.strokeStyle = rgba('#7A4B2A', 0.45);
    ctx.lineWidth = Math.max(2, min * 0.004);
    ctx.stroke();
  }
  const frondCount = 8;
  for (let i = 0; i < frondCount; i++) {
    const a = -Math.PI + (i / (frondCount - 1)) * Math.PI;
    const len = min * (0.2 + (i % 2) * 0.035);
    const sway = Math.sin(t * 1.1 + i * 0.7) * 0.06;
    const droop = a + (a < -0.1 && a > -Math.PI + 0.1 ? 0 : (a > 0 ? 0.6 : -0.6)) + sway;
    const ex = palmTopX + Math.cos(a) * len;
    const ey = palmTopY + Math.sin(a) * len * 0.55 + len * 0.36 + Math.cos(a) * 0;
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(palmTopX, palmTopY);
    ctx.quadraticCurveTo(palmTopX + Math.cos(a) * len * 0.55, palmTopY + Math.sin(a) * len * 0.2 - min * 0.04, ex, ey + len * 0.12);
    ctx.quadraticCurveTo(palmTopX + Math.cos(a) * len * 0.45, palmTopY + Math.sin(a) * len * 0.35 + len * 0.18, palmTopX, palmTopY + min * 0.012);
    ctx.closePath();
    ctx.fillStyle = i % 2 === 0 ? '#2F9460' : '#3FAE6C';
    ctx.fill();
    ctx.strokeStyle = rgba(INK, 0.3);
    ctx.lineWidth = Math.max(1.6, min * 0.004);
    ctx.stroke();
    // leaflets
    ctx.strokeStyle = rgba('#1F6E48', 0.55);
    ctx.lineWidth = Math.max(1.2, min * 0.003);
    for (let k = 1; k <= 5; k++) {
      const p = k / 6;
      const lx = palmTopX + (ex - palmTopX) * p;
      const ly = palmTopY + (ey - palmTopY) * p;
      ctx.beginPath();
      ctx.moveTo(lx, ly);
      ctx.lineTo(lx + Math.cos(a) * min * 0.03, ly + min * 0.032);
      ctx.stroke();
    }
    ctx.restore();
    void droop;
  }
  // Coconuts
  ellipse(ctx, palmTopX - min * 0.022, palmTopY + min * 0.024, min * 0.024, min * 0.024, '#8A5A3B', rgba(INK, 0.4), Math.max(2, min * 0.004));
  ellipse(ctx, palmTopX + min * 0.024, palmTopY + min * 0.028, min * 0.024, min * 0.024, '#7A4B2A', rgba(INK, 0.4), Math.max(2, min * 0.004));

  // Beach umbrella on the right.
  const umbX = w * 0.67;
  const umbBaseY = h * 0.86;
  line(ctx, umbX, umbBaseY, umbX - min * 0.02, h * 0.5, '#F4E6D0', Math.max(4, min * 0.01));
  const umbCx = umbX - min * 0.02;
  const umbCy = h * 0.5;
  const umbRx = min * 0.17;
  const umbRy = min * 0.095;
  for (let i = 0; i < 6; i++) {
    const a1 = Math.PI + (i / 6) * Math.PI;
    const a2 = Math.PI + ((i + 1) / 6) * Math.PI;
    ctx.beginPath();
    ctx.moveTo(umbCx, umbCy - umbRy * 0.55);
    ctx.lineTo(umbCx + Math.cos(a1) * umbRx, umbCy + Math.sin(a1) * umbRy);
    ctx.quadraticCurveTo(umbCx + Math.cos((a1 + a2) / 2) * umbRx * 0.86, umbCy + Math.sin((a1 + a2) / 2) * umbRy * 0.86, umbCx + Math.cos(a2) * umbRx, umbCy + Math.sin(a2) * umbRy);
    ctx.closePath();
    ctx.fillStyle = i % 2 === 0 ? CORAL : CREAM;
    ctx.fill();
  }
  ctx.beginPath();
  ctx.moveTo(umbCx - umbRx, umbCy);
  ctx.quadraticCurveTo(umbCx, umbCy + umbRy * 0.24, umbCx + umbRx, umbCy);
  ctx.strokeStyle = rgba(INK, 0.35);
  ctx.lineWidth = Math.max(2, min * 0.005);
  ctx.stroke();
  ellipse(ctx, umbCx, umbCy - umbRy * 0.56, min * 0.012, min * 0.012, '#FFD36E');

  // Beach ball and towel near the umbrella.
  const ballX = w * 0.6;
  const ballY = h * 0.9;
  const br = min * 0.065;
  const ballCols = ['#FF6B4A', '#FFF8EE', '#4CA9F5', '#FFF8EE', '#FFC83D', '#FFF8EE'];
  for (let i = 0; i < 6; i++) {
    const a1 = (i / 6) * Math.PI * 2 + t * 0.25;
    const a2 = ((i + 1) / 6) * Math.PI * 2 + t * 0.25;
    ctx.beginPath();
    ctx.moveTo(ballX, ballY);
    ctx.arc(ballX, ballY, br, a1, a2);
    ctx.closePath();
    ctx.fillStyle = ballCols[i];
    ctx.fill();
  }
  ellipse(ctx, ballX, ballY, br, br, undefined, rgba(INK, 0.5), Math.max(2.5, min * 0.005));
  ellipse(ctx, ballX, ballY, br * 0.22, br * 0.22, '#FFF8EE', rgba(INK, 0.4), Math.max(2, min * 0.004));
  ellipse(ctx, ballX - br * 0.32, ballY - br * 0.38, br * 0.22, br * 0.13, rgba('#FFFFFF', 0.5));

  // Towel.
  ctx.save();
  ctx.translate(w * 0.7, h * 0.93);
  ctx.rotate(-0.03);
  outlinedRoundRect(ctx, 0, 0, min * 0.25, min * 0.085, min * 0.012, '#8EDDD5', Math.max(2, min * 0.004), rgba(INK, 0.4));
  for (let i = 1; i < 4; i++) line(ctx, (min * 0.25 * i) / 4, min * 0.01, (min * 0.25 * i) / 4, min * 0.075, rgba('#FFFFFF', 0.65), Math.max(3, min * 0.009));
  ctx.restore();

  // Seagulls.
  for (let i = 0; i < 3; i++) {
    const gx = w * (0.3 + i * 0.13) + Math.sin(t * 0.6 + i) * w * 0.02;
    const gy = h * (0.2 + (i % 2) * 0.05) + Math.cos(t * 0.9 + i) * h * 0.012;
    const flap = Math.sin(t * 4 + i) * min * 0.014;
    ctx.beginPath();
    ctx.moveTo(gx - min * 0.03, gy - flap);
    ctx.quadraticCurveTo(gx - min * 0.012, gy - min * 0.016, gx, gy);
    ctx.quadraticCurveTo(gx + min * 0.012, gy - min * 0.016, gx + min * 0.03, gy - flap);
    ctx.strokeStyle = rgba(INK, 0.55);
    ctx.lineWidth = Math.max(2, min * 0.005);
    ctx.lineCap = 'round';
    ctx.stroke();
  }
}

// ---------------------------------------------------------------------------
// 5. School classroom
// ---------------------------------------------------------------------------

function bookRow(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, hRow: number, seedBase: string, min: number): void {
  const colors = ['#FF6B4A', '#FFC83D', '#5B3DF5', '#19B8A6', '#4CA9F5', '#FF8FB1', '#54B36B'];
  const count = Math.max(3, Math.floor(w / (min * 0.036)));
  let cursor = x + min * 0.012;
  for (let i = 0; i < count; i++) {
    const bw = min * (0.022 + hash01(`${seedBase}bw${i}`) * 0.024);
    const bh = hRow * (0.62 + hash01(`${seedBase}bh${i}`) * 0.34);
    if (cursor + bw > x + w - min * 0.01) break;
    outlinedRoundRect(ctx, cursor, y - bh, bw, bh, min * 0.005, colors[Math.floor(hash01(`${seedBase}c${i}`) * colors.length)], Math.max(1.4, min * 0.003), rgba(INK, 0.5));
    if (i % 2 === 0) line(ctx, cursor + min * 0.005, y - bh * 0.78, cursor + bw - min * 0.005, y - bh * 0.78, rgba('#FFFFFF', 0.5), Math.max(1.5, min * 0.003));
    cursor += bw + min * 0.005;
  }
}

function drawSchool(ctx: CanvasRenderingContext2D, w: number, h: number, t: number): void {
  const portrait = h > w;
  const min = Math.min(w, h);
  const floorY = h * 0.76;

  // Wall + wainscot.
  const wall = ctx.createLinearGradient(0, 0, 0, floorY);
  wall.addColorStop(0, '#FFF2DC');
  wall.addColorStop(1, '#FBE6C8');
  ctx.fillStyle = wall;
  ctx.fillRect(0, 0, w, floorY);
  ctx.fillStyle = '#BFE6E0';
  ctx.fillRect(0, h * 0.64, w, floorY - h * 0.64);
  line(ctx, 0, h * 0.64, w, h * 0.64, '#8CCBC4', Math.max(3, min * 0.007));
  line(ctx, 0, floorY, w, floorY, rgba(INK, 0.4), Math.max(3, min * 0.007));

  // Wooden floor with plank lines.
  const floor = ctx.createLinearGradient(0, floorY, 0, h);
  floor.addColorStop(0, '#DCAE7B');
  floor.addColorStop(1, '#C38F5E');
  ctx.fillStyle = floor;
  ctx.fillRect(0, floorY, w, h - floorY);
  ctx.strokeStyle = rgba('#7A4B2A', 0.28);
  ctx.lineWidth = Math.max(1.5, min * 0.003);
  for (let i = 0; i < 5; i++) {
    const yy = floorY + ((h - floorY) * (i + 0.6)) / 5;
    ctx.beginPath();
    ctx.moveTo(0, yy);
    ctx.lineTo(w, yy);
    ctx.stroke();
  }
  const plankCols = Math.max(5, Math.round(w / (min * 0.3)));
  for (let r = 0; r < 5; r++) {
    for (let c = 0; c < plankCols; c++) {
      const xx = ((c + (r % 2) * 0.5) / plankCols) * w;
      const y1 = floorY + ((h - floorY) * r) / 5;
      const y2 = floorY + ((h - floorY) * (r + 1)) / 5;
      ctx.beginPath();
      ctx.moveTo(xx, y1);
      ctx.lineTo(xx, y2);
      ctx.strokeStyle = rgba('#7A4B2A', 0.2);
      ctx.lineWidth = Math.max(1.2, min * 0.0025);
      ctx.stroke();
    }
  }

  // Chalkboard.
  const boardX = (portrait ? 0.06 : 0.07) * w;
  const boardW = (portrait ? 0.9 : 0.53) * w;
  const boardY = h * 0.17;
  const boardH = h * (portrait ? 0.27 : 0.34);
  // frame
  outlinedRoundRect(ctx, boardX - min * 0.022, boardY - min * 0.022, boardW + min * 0.044, boardH + min * 0.044, min * 0.016, '#B27A4B', Math.max(2.5, min * 0.005), rgba(INK, 0.5));
  // green board
  const boardGrad = ctx.createLinearGradient(boardX, boardY, boardX + boardW, boardY + boardH);
  boardGrad.addColorStop(0, '#2E6B59');
  boardGrad.addColorStop(1, '#275A4D');
  fillRoundRect(ctx, boardX, boardY, boardW, boardH, min * 0.008, boardGrad);
  ctx.save();
  roundRectPath(ctx, boardX, boardY, boardW, boardH, min * 0.008);
  ctx.clip();
  // chalk dust smudges
  for (let i = 0; i < 4; i++) {
    ctx.save();
    ctx.globalAlpha = 0.05;
    ellipse(ctx, boardX + boardW * (0.2 + i * 0.2), boardY + boardH * (0.65 + (i % 2) * 0.12), boardW * 0.14, boardH * 0.08, '#FFFFFF');
    ctx.restore();
  }
  // chalk lettering
  const chalk = '#FFF8E7';
  const alphaChalk = rgba(chalk, 0.92);
  const fs = Math.min(boardH * 0.3, boardW * 0.16);
  drawText(ctx, 'A  B  C', boardX + boardW * 0.33, boardY + boardH * 0.36, { size: fs, weight: 600, color: alphaChalk, display: true });
  drawText(ctx, '1  2  3', boardX + boardW * 0.33, boardY + boardH * 0.68, { size: fs * 0.72, weight: 600, color: alphaChalk, display: true });
  // chalk doodles: star, heart, smiley
  ctx.save();
  ctx.translate(boardX + boardW * 0.74, boardY + boardH * 0.3);
  ctx.rotate(-0.08 + Math.sin(t * 0.5) * 0.02);
  fillStar(ctx, 0, 0, fs * 0.42, fs * 0.19, rgba(chalk, 0.85));
  ctx.restore();
  ctx.save();
  ctx.translate(boardX + boardW * 0.84, boardY + boardH * 0.64);
  heartPath(ctx, 0, 0, fs * 0.3);
  ctx.strokeStyle = rgba('#FFB3C1', 0.9);
  ctx.lineWidth = Math.max(2.5, min * 0.007);
  ctx.stroke();
  ctx.restore();
  ellipse(ctx, boardX + boardW * 0.64, boardY + boardH * 0.68, fs * 0.26, fs * 0.26, undefined, rgba('#FFE27A', 0.9), Math.max(2.5, min * 0.007));
  ellipse(ctx, boardX + boardW * 0.64 - fs * 0.09, boardY + boardH * 0.68 - fs * 0.06, fs * 0.028, fs * 0.04, rgba('#FFE27A', 0.95));
  ellipse(ctx, boardX + boardW * 0.64 + fs * 0.09, boardY + boardH * 0.68 - fs * 0.06, fs * 0.028, fs * 0.04, rgba('#FFE27A', 0.95));
  ctx.beginPath();
  ctx.arc(boardX + boardW * 0.64, boardY + boardH * 0.68 + fs * 0.02, fs * 0.16, 0.25, Math.PI - 0.25);
  ctx.strokeStyle = rgba('#FFE27A', 0.9);
  ctx.lineWidth = Math.max(2.5, min * 0.007);
  ctx.lineCap = 'round';
  ctx.stroke();
  ctx.restore();
  // chalk tray & chalk sticks
  fillRoundRect(ctx, boardX - min * 0.012, boardY + boardH + min * 0.01, boardW + min * 0.024, min * 0.026, min * 0.008, '#8A5A3B');
  fillRoundRect(ctx, boardX + boardW * 0.1, boardY + boardH + min * 0.003, min * 0.05, min * 0.013, min * 0.005, '#FFF8E7');
  fillRoundRect(ctx, boardX + boardW * 0.19, boardY + boardH + min * 0.003, min * 0.035, min * 0.013, min * 0.005, '#FFC6D2');
  fillRoundRect(ctx, boardX + boardW * 0.73, boardY + boardH + min * 0.002, min * 0.075, min * 0.018, min * 0.005, '#DDE1EA');

  // Clock above the board.
  const clockX = boardX + boardW * 0.86;
  const clockY = boardY - min * 0.085;
  const clockR = min * 0.052;
  if (clockY - clockR > 0) {
    ellipse(ctx, clockX, clockY, clockR, clockR, '#FFFFFF', rgba(INK, 0.55), Math.max(2.5, min * 0.006));
    ellipse(ctx, clockX, clockY, clockR * 0.84, clockR * 0.84, '#FFF6E6');
    for (let i = 0; i < 12; i++) {
      const a = (i / 12) * Math.PI * 2;
      const r1 = clockR * (i % 3 === 0 ? 0.64 : 0.72);
      line(ctx, clockX + Math.cos(a) * r1, clockY + Math.sin(a) * r1, clockX + Math.cos(a) * clockR * 0.84, clockY + Math.sin(a) * clockR * 0.82, rgba(INK, 0.55), Math.max(1.4, clockR * 0.055));
    }
    line(ctx, clockX, clockY, clockX + clockR * 0.36, clockY - clockR * 0.2, INK, Math.max(2.2, clockR * 0.085));
    line(ctx, clockX, clockY, clockX - clockR * 0.08, clockY - clockR * 0.55, INK, Math.max(1.8, clockR * 0.065));
    const sa = t * 0.6 - Math.PI / 2;
    line(ctx, clockX, clockY, clockX + Math.cos(sa) * clockR * 0.64, clockY + Math.sin(sa) * clockR * 0.64, CORAL, Math.max(1.5, clockR * 0.05));
    ellipse(ctx, clockX, clockY, clockR * 0.085, clockR * 0.085, CORAL);
  }

  // Window on the right (in portrait, move it above the board? Keep small at top right).
  const winX = (portrait ? 0.6 : 0.645) * w;
  const winW = (portrait ? 0.34 : 0.3) * w;
  const winY = h * (portrait ? 0.045 : 0.12);
  const winH = h * (portrait ? 0.1 : 0.3);
  ctx.save();
  roundRectPath(ctx, winX, winY, winW, winH, min * 0.018);
  ctx.clip();
  const skyGrad = ctx.createLinearGradient(0, winY, 0, winY + winH);
  skyGrad.addColorStop(0, '#79D1FF');
  skyGrad.addColorStop(1, '#DFF5FF');
  ctx.fillStyle = skyGrad;
  ctx.fillRect(winX, winY, winW, winH);
  sun(ctx, winX + winW * 0.78, winY + winH * 0.25, min * 0.035, '#FFE06A');
  cloud(ctx, winX + winW * 0.3 + Math.sin(t * 0.3) * winW * 0.03, winY + winH * 0.3, min * 0.04);
  // tree top
  ellipse(ctx, winX + winW * 0.2, winY + winH * 1.06, winW * 0.3, winH * 0.3, '#6BC17A');
  ellipse(ctx, winX + winW * 0.36, winY + winH * 1.02, winW * 0.24, winH * 0.24, '#54B36B');
  ctx.restore();
  strokeRoundRect(ctx, winX, winY, winW, winH, min * 0.018, '#FFFFFF', Math.max(7, min * 0.018));
  strokeRoundRect(ctx, winX, winY, winW, winH, min * 0.018, rgba(INK, 0.45), Math.max(2, min * 0.0045));
  line(ctx, winX + winW / 2, winY, winX + winW / 2, winY + winH, '#FFFFFF', Math.max(4, min * 0.012));
  line(ctx, winX, winY + winH / 2, winX + winW, winY + winH / 2, '#FFFFFF', Math.max(4, min * 0.012));

  // Bookshelf under the window.
  const shelfX = (portrait ? 0.58 : 0.65) * w;
  const shelfW = (portrait ? 0.38 : 0.3) * w;
  const shelfY = winY + winH + min * 0.035;
  const shelfH = Math.min(floorY - shelfY - min * 0.01, h * 0.33);
  if (shelfH > min * 0.12) {
    outlinedRoundRect(ctx, shelfX, shelfY, shelfW, shelfH, min * 0.014, '#C9925F', Math.max(2, min * 0.005), rgba(INK, 0.5));
    const innerX = shelfX + min * 0.012;
    const innerW = shelfW - min * 0.024;
    const rows = 3;
    const rowH = (shelfH - min * 0.03) / rows;
    for (let r = 0; r < rows; r++) {
      const bottom = shelfY + min * 0.012 + (r + 1) * rowH - min * 0.012;
      fillRoundRect(ctx, innerX, shelfY + min * 0.012 + r * rowH, innerW, rowH - min * 0.016, min * 0.006, '#7A4B2A');
      if (r === 0) {
        // globe and a plant on the top shelf
        ellipse(ctx, innerX + innerW * 0.18, bottom - rowH * 0.32, rowH * 0.2, rowH * 0.2, '#4CA9F5', rgba(INK, 0.5), Math.max(1.4, min * 0.003));
        ellipse(ctx, innerX + innerW * 0.14, bottom - rowH * 0.38, rowH * 0.07, rowH * 0.05, '#72D6A0');
        ellipse(ctx, innerX + innerW * 0.23, bottom - rowH * 0.28, rowH * 0.06, rowH * 0.04, '#72D6A0');
        fillRoundRect(ctx, innerX + innerW * 0.14, bottom - rowH * 0.12, innerW * 0.09, rowH * 0.1, 3, '#FFD36E');
        for (let k = 0; k < 5; k++) leaf(ctx, innerX + innerW * 0.62, bottom - rowH * 0.12, rowH * 0.3, rowH * 0.07, -1.9 + k * 0.35 + Math.sin(t * 1.1 + k) * 0.04, k % 2 ? '#54B36B' : '#75C77D');
        fillRoundRect(ctx, innerX + innerW * 0.56, bottom - rowH * 0.22, innerW * 0.12, rowH * 0.2, 4, '#E79B6B');
        bookRow(ctx, innerX + innerW * 0.38, bottom - rowH * 0.05, innerW * 0.26, rowH * 0.72, `top${r}`, min);
      } else {
        bookRow(ctx, innerX + min * 0.008, bottom - min * 0.012, innerW - min * 0.016, rowH * 0.72, `row${r}`, min);
      }
      fillRoundRect(ctx, innerX, bottom, innerW, min * 0.012, 2, '#B27A4B');
    }
  }

  // Alphabet cards along the top of the wall (landscape only, to keep portrait clean).
  if (!portrait) {
    const cards = ['A', 'B', 'C', 'D', 'E', 'F'];
    const cardW = min * 0.058;
    const startX = w * 0.085;
    cards.forEach((letter, i) => {
      const cx = startX + i * cardW * 1.28 + Math.sin(t * 0.8 + i) * 1.5;
      const cy = h * 0.095;
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(((i % 3) - 1) * 0.035);
      outlinedRoundRect(ctx, -cardW / 2, -cardW / 2, cardW, cardW, min * 0.01, ['#FFE08A', '#FFB3C1', '#A9E5DD', '#C9B8FA', '#FFC59B', '#B8E6A1'][i], Math.max(1.8, min * 0.004), rgba(INK, 0.45));
      drawText(ctx, letter, 0, 1, { size: cardW * 0.56, weight: 600, color: INK, display: true });
      ctx.restore();
    });
  }

  // Teacher's desk on the far left (landscape only).
  if (!portrait) {
    const deskX = w * 0.025;
    const deskY = h * 0.64;
    const deskW = w * 0.14;
    outlinedRoundRect(ctx, deskX, deskY, deskW, h * 0.11, min * 0.012, '#C9925F', Math.max(2, min * 0.005), rgba(INK, 0.5));
    outlinedRoundRect(ctx, deskX - min * 0.012, deskY - min * 0.025, deskW + min * 0.024, min * 0.04, min * 0.012, '#E2B27A', Math.max(2, min * 0.005), rgba(INK, 0.5));
    // apple
    ellipse(ctx, deskX + deskW * 0.24, deskY - min * 0.05, min * 0.028, min * 0.028, '#E95D74', rgba(INK, 0.45), Math.max(2, min * 0.004));
    leaf(ctx, deskX + deskW * 0.25, deskY - min * 0.073, min * 0.03, min * 0.012, -0.8, '#54B36B');
    // pencil cup
    fillRoundRect(ctx, deskX + deskW * 0.66, deskY - min * 0.085, min * 0.05, min * 0.065, min * 0.008, '#4CA9F5');
    line(ctx, deskX + deskW * 0.7, deskY - min * 0.085, deskX + deskW * 0.68, deskY - min * 0.14, '#FFC83D', Math.max(2.5, min * 0.006));
    line(ctx, deskX + deskW * 0.74, deskY - min * 0.085, deskX + deskW * 0.76, deskY - min * 0.135, '#FF6B4A', Math.max(2.5, min * 0.006));
    // stack of books
    fillRoundRect(ctx, deskX + deskW * 0.4, deskY - min * 0.05, deskW * 0.2, min * 0.022, 3, '#5B3DF5');
    fillRoundRect(ctx, deskX + deskW * 0.42, deskY - min * 0.072, deskW * 0.17, min * 0.022, 3, '#19B8A6');
  }

  // Pencil sketch poster on the board side in portrait? Keep clean.

  // Paper plane drifting across the top.
  const planeX = w * (0.45 + 0.08 * Math.sin(t * 0.5));
  const planeY = h * 0.05 + Math.sin(t * 1.2) * h * 0.012;
  ctx.save();
  ctx.translate(planeX, planeY);
  ctx.rotate(-0.18 + Math.sin(t * 0.7) * 0.08);
  ctx.beginPath();
  ctx.moveTo(-min * 0.03, 0);
  ctx.lineTo(min * 0.038, -min * 0.018);
  ctx.lineTo(min * 0.008, min * 0.02);
  ctx.lineTo(0, min * 0.006);
  ctx.closePath();
  ctx.fillStyle = '#FFFFFF';
  ctx.fill();
  ctx.strokeStyle = rgba(INK, 0.45);
  ctx.lineWidth = Math.max(1.5, min * 0.004);
  ctx.stroke();
  ctx.restore();
}

// ---------------------------------------------------------------------------
// Registry
// ---------------------------------------------------------------------------

export const BACKGROUND_LIST: readonly BackgroundDef[] = [
  { id: 'city', label: 'City street', tagline: 'Busy shops, balloons and sunshine', emoji: '🏙️', draw: drawCity },
  { id: 'kitchen', label: 'Kitchen', tagline: 'Warm tiles and a pot on the stove', emoji: '🍳', draw: drawKitchen },
  { id: 'jungle', label: 'Jungle', tagline: 'Vines, butterflies and big green leaves', emoji: '🌿', draw: drawJungle },
  { id: 'beach', label: 'Beach', tagline: 'Ocean waves, palm trees and sand', emoji: '🏖️', draw: drawBeach },
  { id: 'school', label: 'School', tagline: 'Chalkboard, books and big ideas', emoji: '🎒', draw: drawSchool },
];

export const BACKGROUNDS: Record<BackgroundId, BackgroundDef> = {
  city: BACKGROUND_LIST[0],
  kitchen: BACKGROUND_LIST[1],
  jungle: BACKGROUND_LIST[2],
  beach: BACKGROUND_LIST[3],
  school: BACKGROUND_LIST[4],
};

export function drawBackground(
  ctx: CanvasRenderingContext2D,
  id: BackgroundId,
  w: number,
  h: number,
  t: number,
): void {
  const bg = BACKGROUNDS[id] ?? BACKGROUNDS.city;
  ctx.save();
  bg.draw(ctx, w, h, t);
  ctx.restore();
}

// Keep helpers referenced for future backgrounds.
export const BACKGROUND_KIT = {
  sky, cloud, sun, leaf, pawShape, bookRow,
  sparkle, font, clamp, strokeRoundRect, fillRoundRect,
};
