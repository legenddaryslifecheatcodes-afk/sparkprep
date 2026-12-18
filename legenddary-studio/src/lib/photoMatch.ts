// Browser-only photo reader. It draws the photo on a small canvas, samples the
// face, hair and clothes areas, and matches them to the cartoon palettes.
// The photo never leaves the browser: no upload, no storage, no network call.
import {
  dominantColor,
  isNearColor,
  isSkinLike,
  matchPhotoColors,
  type PhotoColorMatch,
  type Rgb,
} from '../../shared/photoMatch.js';

const PHOTO_MAX_BYTES = 40 * 1024 * 1024;
const PHOTO_EXT = /\.(jpe?g|png|webp|gif|bmp|avif|heic|heif)$/i;
const SAMPLE_SIZE = 160;
const MIN_PIXELS = 12;
const PATCH = 10;

function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error('load'));
    image.src = url;
  });
}

export async function analyzePhoto(file: File): Promise<PhotoColorMatch> {
  const mime = (file.type || '').toLowerCase();
  const isImage = mime ? mime.startsWith('image/') : PHOTO_EXT.test(file.name || '');
  const isHeic = /hei[cf]/i.test(mime) || /\.(heic|heif)$/i.test(file.name || '');
  if (!isImage) throw new Error('Pick a photo file, like a JPG, PNG, WebP or HEIC image.');
  if (file.size > PHOTO_MAX_BYTES) throw new Error('That photo is too big. Pick one under 40 MB.');

  const url = URL.createObjectURL(file);
  try {
    const image = await loadImage(url);
    if (!image.naturalWidth || !image.naturalHeight) throw new Error('empty');
    const size = SAMPLE_SIZE;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (!ctx) throw new Error('canvas');

    // Center-crop the photo into a square so the face stays near the middle.
    const scale = Math.max(size / image.naturalWidth, size / image.naturalHeight);
    const drawWidth = image.naturalWidth * scale;
    const drawHeight = image.naturalHeight * scale;
    ctx.drawImage(image, (size - drawWidth) / 2, (size - drawHeight) / 2, drawWidth, drawHeight);
    const data = ctx.getImageData(0, 0, size, size).data;

    const pixel = (x: number, y: number): Rgb | null => {
      const i = (y * size + x) * 4;
      if (data[i + 3] < 128) return null;
      return { r: data[i], g: data[i + 1], b: data[i + 2] };
    };

    const patch = (startX: number, startY: number): Rgb[] => {
      const out: Rgb[] = [];
      for (let y = startY; y < startY + PATCH; y++) {
        for (let x = startX; x < startX + PATCH; x++) {
          const p = pixel(x, y);
          if (p) out.push(p);
        }
      }
      return out;
    };

    // The top corners are the best guess for the background. Shoulders often
    // fill the bottom corners, so only use those when the top is transparent.
    let cornerPixels = [...patch(0, 0), ...patch(size - PATCH, 0)];
    if (cornerPixels.length < PATCH * 2) {
      cornerPixels = [...cornerPixels, ...patch(0, size - PATCH), ...patch(size - PATCH, size - PATCH)];
    }
    const background = dominantColor(cornerPixels) ?? { r: 255, g: 255, b: 255 };
    // Keep the tolerance tight so cream clothes on a white background still count.
    const notBackground = (p: Rgb) => !isNearColor(p, background, 40);

    const collect = (x0: number, x1: number, y0: number, y1: number, keep: (p: Rgb) => boolean): Rgb[] => {
      const out: Rgb[] = [];
      const startX = Math.floor(x0 * size);
      const endX = Math.ceil(x1 * size);
      const startY = Math.floor(y0 * size);
      const endY = Math.ceil(y1 * size);
      for (let y = startY; y < endY; y++) {
        for (let x = startX; x < endX; x++) {
          const p = pixel(x, y);
          if (p && keep(p)) out.push(p);
        }
      }
      return out;
    };

    // Face: skin-like pixels in the center. If none, use the main color there.
    let skin = collect(0.34, 0.66, 0.28, 0.58, (p) => isSkinLike(p) && notBackground(p));
    if (skin.length < MIN_PIXELS) skin = collect(0.34, 0.66, 0.28, 0.58, notBackground);

    // Hair and clothes only filter out the background. Brown, ginger and blonde
    // hair and cream or chocolate clothes can look skin-like, so filtering those
    // out would drop common colors. The largest color cluster wins instead.
    const hair = collect(0.22, 0.78, 0.03, 0.22, notBackground);
    const outfit = collect(0.15, 0.85, 0.72, 0.98, notBackground);

    return matchPhotoColors({
      skin: skin.length >= MIN_PIXELS ? skin : [],
      hair: hair.length >= MIN_PIXELS ? hair : [],
      outfit: outfit.length >= MIN_PIXELS ? outfit : [],
    });
  } catch {
    if (isHeic) {
      throw new Error('Your browser cannot open HEIC photos. Take a screenshot of the photo, or save it as JPG, then upload that.');
    }
    throw new Error('I could not read that photo. Try a clear JPG, PNG or WebP photo of one person, or take a screenshot of it.');
  } finally {
    URL.revokeObjectURL(url);
  }
}
