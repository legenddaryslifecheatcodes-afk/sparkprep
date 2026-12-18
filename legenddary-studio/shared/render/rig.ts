// Shared character rig. Everything the body and head drawing modules need is computed once here.
import type { Character, CharacterTraits, Emotion, Gesture, SpeciesId } from '../types.js';
import { clamp, darken, hash01, lighten, mixColor, INK } from './draw.js';
import { speciesKind } from '../characterOptions.js';

export interface CharacterDrawOptions {
  /** Feet position in canvas pixels. */
  x: number;
  y: number;
  /** Pixels per local unit. The character is about 420 local units tall. */
  scale: number;
  /** Global time in seconds. Used for blinking, head motion and gestures. */
  time: number;
  /** 0..1 mouth opening. Leave undefined to start closed. */
  talking?: number;
  speaking?: boolean;
  emotion?: Emotion;
  gesture?: Gesture;
  lookDir?: number;
  alpha?: number;
  flip?: boolean;
  shadow?: boolean;
}

export const NOMINAL_CHARACTER_HEIGHT = 430;

export interface CharacterColors {
  skin: string;
  skinDark: string;
  skinLight: string;
  hair: string;
  hairDark: string;
  hairLight: string;
  outfit: string;
  outfitDark: string;
  outfitLight: string;
  accent: string;
  accentDark: string;
  accentLight: string;
  pants: string;
  shoe: string;
  white: string;
  ink: string;
  muzzle: string;
  pink: string;
  mouth: string;
  tongue: string;
}

export interface Rig {
  ch: Character;
  traits: CharacterTraits;
  species: SpeciesId;
  kind: 'human' | 'animal' | 'fantasy';
  colors: CharacterColors;

  time: number;
  t: number;
  phase: number;
  talking: number;
  speaking: boolean;
  emotion: Emotion;
  gesture: Gesture;
  lookDir: number;
  blink: number;

  /** Total body offset and bounce from the current gesture. */
  bodyDy: number;
  jump: number;
  swayX: number;

  // Local coordinates: y is negative above the feet.
  legLen: number;
  hipY: number;
  shoulderY: number;
  headCY: number;

  shoulderHalf: number;
  waistHalf: number;
  hipHalf: number;
  legW: number;
  legGap: number;
  legOffset: number;
  armW: number;

  headRX: number;
  headRY: number;
  headX: number;
  headY: number;
  headScale: number;
  child: boolean;
}

const BODY_SHAPES = {
  slim: { sh: 0.84, wa: 0.8, hi: 0.84, leg: 0.86, head: 0.99 },
  average: { sh: 1, wa: 1, hi: 1, leg: 1, head: 1 },
  athletic: { sh: 1.12, wa: 0.98, hi: 0.97, leg: 1.02, head: 0.98 },
  curvy: { sh: 0.98, wa: 1.08, hi: 1.16, leg: 1.04, head: 1 },
  broad: { sh: 1.19, wa: 1.08, hi: 1.04, leg: 1.07, head: 0.98 },
  plus: { sh: 1.17, wa: 1.22, hi: 1.28, leg: 1.14, head: 1.02 },
} as const;

const HEAD_DIMS: Record<SpeciesId, { x: number; y: number }> = {
  human: { x: 1, y: 1 },
  dog: { x: 1.06, y: 0.98 },
  cat: { x: 1.05, y: 0.98 },
  lion: { x: 1.06, y: 1.04 },
  bear: { x: 1.12, y: 1.04 },
  rabbit: { x: 1.0, y: 0.98 },
  bird: { x: 0.93, y: 0.96 },
  dragon: { x: 1.08, y: 1.02 },
  unicorn: { x: 0.94, y: 1.04 },
  robot: { x: 1.02, y: 1.0 },
  alien: { x: 1.18, y: 1.22 },
};

export function pantsColorFor(traits: CharacterTraits, colors: Pick<CharacterColors, 'skin' | 'outfit' | 'accent'>): string {
  switch (traits.outfit) {
    case 'overalls':
      return colors.outfit;
    case 'apron':
      return mixColor(colors.accent, INK, 0.5);
    case 'hoodie':
    case 'chef':
    case 'schoolUniform':
    case 'spaceSuit':
      return mixColor(colors.outfit, INK, 0.48);
    case 'buttonShirt':
    case 'alohaShirt':
      return mixColor(colors.outfit, INK, 0.5);
    case 'tee':
      return mixColor(colors.outfit, INK, 0.48);
    case 'salwar':
      return lighten(colors.outfit, 0.08);
    case 'hanfu':
    case 'abaya':
      return darken(colors.outfit, 0.18);
    case 'dress':
    case 'sari':
    case 'kente':
    case 'ribbonSkirt':
    case 'thobe':
    case 'dashiki':
    case 'huipil':
      return colors.skin;
    default:
      return colors.skin;
  }
}

export function createRig(ch: Character, o: CharacterDrawOptions): Rig {
  const traits = ch.traits;
  const species = traits.species;
  const kind = speciesKind(species);
  const build = clamp(traits.build, 0, 100);
  const shape = BODY_SHAPES[traits.bodyType] ?? BODY_SHAPES.average;
  const buildAdj = 0.88 + (build / 100) * 0.24;

  const skin = traits.skinTone;
  const outfit = traits.outfitColor;
  const accent = traits.outfitAccent;
  const hair = traits.hairColor;
  const colors: CharacterColors = {
    skin,
    skinDark: darken(skin, 0.2),
    skinLight: lighten(skin, 0.28),
    hair,
    hairDark: darken(hair, 0.22),
    hairLight: lighten(hair, 0.3),
    outfit,
    outfitDark: darken(outfit, 0.2),
    outfitLight: lighten(outfit, 0.28),
    accent,
    accentDark: darken(accent, 0.18),
    accentLight: lighten(accent, 0.35),
    pants: colorsPlaceholder(skin, outfit, accent, traits),
    shoe: mixColor(accent, INK, 0.15),
    white: '#FFF8EE',
    ink: INK,
    muzzle: kind === 'human' ? skin : lighten(skin, 0.55),
    pink: '#FF9BB5',
    mouth: '#5A1E2C',
    tongue: '#FF7A8A',
  };

  const phase = hash01(`${ch.id}:${ch.name}`) * Math.PI * 2;
  const phase2 = hash01(`${ch.name}:${ch.id}:blink`) * 6.283;
  const time = o.time;
  const t = time + phase;
  const emotion = o.emotion ?? 'neutral';
  const gesture = o.gesture ?? 'none';
  const talking = clamp(o.talking ?? 0, 0, 1);
  const speaking = o.speaking ?? talking > 0.02;

  // Blink every few seconds. A quick sine pulse closes and opens the eyes.
  const blinkCycle = (((time + phase2) % 3.6) + 3.6) % 3.6 / 3.6;
  const blink = blinkCycle > 0.94 ? Math.sin(((blinkCycle - 0.94) / 0.06) * Math.PI) : 0;

  const headScale = traits.age < 13 ? 1.13 : traits.age < 18 ? 1.05 : 1;
  const dims = HEAD_DIMS[species] ?? HEAD_DIMS.human;
  const child = traits.age < 13;

  const legLen = 102 + clamp(traits.height, 0, 100) * 0.34;
  const hipY = -22 - legLen;
  const shoulderY = hipY - 110;
  const headCY = shoulderY - 64 + Math.sin(t * 1.25) * 1.6 + (speaking ? talking * 1.4 : 0);

  const shoulderHalf = 40 * shape.sh * buildAdj;
  const waistHalf = 31 * shape.wa * buildAdj;
  const hipHalf = 37 * shape.hi * buildAdj;
  const legW = 22 * shape.leg * buildAdj;
  const legGap = 7 * shape.hi * buildAdj;
  const legOffset = legW * 0.52 + legGap;
  const armW = 21 * (0.92 + (build / 100) * 0.16);

  const bodyDy = Math.sin(t * 2.1) * 1.8 + (speaking ? Math.sin(t * 8.5) * talking * 1.4 : 0);
  const jump = gesture === 'cheer' || gesture === 'dance' ? Math.abs(Math.sin(t * 4.8)) * 9 + 1.5 : 0;
  const swayX = gesture === 'dance' ? Math.sin(t * 5.2) * 9 : 0;

  return {
    ch,
    traits,
    species,
    kind,
    colors,
    time,
    t,
    phase,
    talking,
    speaking,
    emotion,
    gesture,
    lookDir: o.lookDir ?? (emotion === 'thinking' ? 0.4 : 0),
    blink: emotion === 'silly' ? 0 : blink,
    bodyDy,
    jump,
    swayX,
    legLen,
    hipY,
    shoulderY,
    headCY,
    shoulderHalf,
    waistHalf,
    hipHalf,
    legW,
    legGap,
    legOffset,
    armW,
    headRX: 55 * (child ? 1.07 : 1) * shape.head * dims.x,
    headRY: 56 * (child ? 1.04 : 1) * shape.head * dims.y,
    headX: dims.x,
    headY: dims.y,
    headScale,
    child,
  };
}

function colorsPlaceholder(skin: string, outfit: string, accent: string, traits: CharacterTraits): string {
  return pantsColorFor(traits, { skin, outfit, accent });
}
