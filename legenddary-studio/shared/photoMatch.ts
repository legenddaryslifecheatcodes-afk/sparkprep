// Matches the main colors in an uploaded photo to the cartoon palettes.
// These helpers are pure so the browser, tests and server can share them.
import { HAIR_COLORS, OUTFIT_COLORS, SKIN_TONES, type Swatch } from './characterOptions.js';

export interface Rgb {
  r: number;
  g: number;
  b: number;
}

export interface PhotoColorSamples {
  skin: readonly Rgb[];
  hair: readonly Rgb[];
  outfit: readonly Rgb[];
}

export interface PhotoColorMatch {
  skinTone?: string;
  hairColor?: string;
  outfitColor?: string;
}

export function hexToRgb(hex: string): Rgb | null {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!match) return null;
  const value = parseInt(match[1], 16);
  return { r: (value >> 16) & 255, g: (value >> 8) & 255, b: value & 255 };
}

export function rgbToHex({ r, g, b }: Rgb): string {
  const clamp = (value: number) => Math.max(0, Math.min(255, Math.round(value)));
  return (
    '#' +
    [r, g, b]
      .map((value) => clamp(value).toString(16).padStart(2, '0'))
      .join('')
      .toUpperCase()
  );
}

/** A weighted RGB distance that follows how people see color differences. */
export function colorDistance(a: Rgb, b: Rgb): number {
  const rmean = (a.r + b.r) / 2;
  const dr = a.r - b.r;
  const dg = a.g - b.g;
  const db = a.b - b.b;
  return Math.sqrt((2 + rmean / 256) * dr * dr + 4 * dg * dg + (2 + (255 - rmean) / 256) * db * db);
}

export function isNearColor(a: Rgb, b: Rgb, tolerance = 55): boolean {
  return colorDistance(a, b) <= tolerance;
}

export function nearestColor(rgb: Rgb, palette: readonly Swatch[]): string {
  if (!palette.length) return rgbToHex(rgb);
  let best = palette[0];
  let bestDistance = Infinity;
  for (const swatch of palette) {
    const color = hexToRgb(swatch.hex);
    if (!color) continue;
    const distance = colorDistance(rgb, color);
    if (distance < bestDistance) {
      bestDistance = distance;
      best = swatch;
    }
  }
  return best.hex;
}

/** Standard YCbCr skin test. It works across light, medium and dark skin tones. */
export function isSkinLike({ r, g, b }: Rgb): boolean {
  const y = 0.299 * r + 0.587 * g + 0.114 * b;
  const cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b;
  const cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b;
  return y > 35 && cb >= 77 && cb <= 132 && cr >= 132 && cr <= 175 && r > b && r >= g * 0.82;
}

/** Finds the most common color cluster and returns its average color. */
export function dominantColor(pixels: readonly Rgb[]): Rgb | null {
  if (!pixels.length) return null;
  const buckets = new Map<number, { sumR: number; sumG: number; sumB: number; count: number }>();
  for (const pixel of pixels) {
    const key = ((pixel.r >> 5) << 10) | ((pixel.g >> 5) << 5) | (pixel.b >> 5);
    const bucket = buckets.get(key);
    if (bucket) {
      bucket.sumR += pixel.r;
      bucket.sumG += pixel.g;
      bucket.sumB += pixel.b;
      bucket.count += 1;
    } else {
      buckets.set(key, { sumR: pixel.r, sumG: pixel.g, sumB: pixel.b, count: 1 });
    }
  }
  let best: { sumR: number; sumG: number; sumB: number; count: number } | null = null;
  for (const bucket of buckets.values()) {
    if (!best || bucket.count > best.count) best = bucket;
  }
  return best ? { r: best.sumR / best.count, g: best.sumG / best.count, b: best.sumB / best.count } : null;
}

/** Maps sampled photo pixels to the closest skin, hair and outfit palette colors. */
export function matchPhotoColors(samples: PhotoColorSamples): PhotoColorMatch {
  const match: PhotoColorMatch = {};
  const skin = dominantColor(samples.skin);
  if (skin) match.skinTone = nearestColor(skin, SKIN_TONES);
  const hair = dominantColor(samples.hair);
  if (hair) match.hairColor = nearestColor(hair, HAIR_COLORS);
  const outfit = dominantColor(samples.outfit);
  if (outfit) match.outfitColor = nearestColor(outfit, OUTFIT_COLORS);
  return match;
}
