// Character choices, voice profiles and presentation options shared by the UI and the renderer.
import type {
  AspectRatio,
  BackgroundId,
  BodyTypeId,
  Character,
  CharacterTraits,
  Emotion,
  Gesture,
  HairStyleId,
  HairTextureId,
  HeadwearId,
  HeritageId,
  MusicId,
  OutfitId,
  SpeciesId,
  VideoDuration,
  VoiceAccent,
  VoiceAge,
  VoiceGender,
  VoiceProfile,
  VoiceTone,
} from './types.js';

export interface Option<T extends string> {
  id: T;
  label: string;
  emoji?: string;
  group?: string;
  hint?: string;
}

// ---------------------------------------------------------------------------
// Species
// ---------------------------------------------------------------------------

export const SPECIES_OPTIONS: readonly (Option<SpeciesId> & {
  emoji: string;
  kind: 'human' | 'animal' | 'fantasy';
  colorLabel: string;
})[] = [
  { id: 'human', label: 'Human', emoji: '🧑', kind: 'human', group: 'People', colorLabel: 'Skin tone' },
  { id: 'dog', label: 'Dog', emoji: '🐶', kind: 'animal', group: 'Animals', colorLabel: 'Fur color' },
  { id: 'cat', label: 'Cat', emoji: '🐱', kind: 'animal', group: 'Animals', colorLabel: 'Fur color' },
  { id: 'lion', label: 'Lion', emoji: '🦁', kind: 'animal', group: 'Animals', colorLabel: 'Fur color' },
  { id: 'bird', label: 'Bird', emoji: '🐦', kind: 'animal', group: 'Animals', colorLabel: 'Feather color' },
  { id: 'bear', label: 'Bear', emoji: '🐻', kind: 'animal', group: 'Animals', colorLabel: 'Fur color' },
  { id: 'rabbit', label: 'Rabbit', emoji: '🐰', kind: 'animal', group: 'Animals', colorLabel: 'Fur color' },
  { id: 'dragon', label: 'Dragon', emoji: '🐲', kind: 'fantasy', group: 'Fantasy', colorLabel: 'Scale color' },
  { id: 'unicorn', label: 'Unicorn', emoji: '🦄', kind: 'fantasy', group: 'Fantasy', colorLabel: 'Coat color' },
  { id: 'robot', label: 'Robot', emoji: '🤖', kind: 'fantasy', group: 'Fantasy', colorLabel: 'Body color' },
  { id: 'alien', label: 'Alien', emoji: '👽', kind: 'fantasy', group: 'Fantasy', colorLabel: 'Body color' },
];

const SPECIES_MAP = new Map(SPECIES_OPTIONS.map((s) => [s.id, s]));

export function speciesInfo(id: SpeciesId) {
  return SPECIES_MAP.get(id) ?? SPECIES_OPTIONS[0];
}

export function speciesKind(id: SpeciesId): 'human' | 'animal' | 'fantasy' {
  return speciesInfo(id).kind;
}

// ---------------------------------------------------------------------------
// Heritage & skin tones
// ---------------------------------------------------------------------------

export const HERITAGE_OPTIONS: readonly (Option<HeritageId> & { defaultSkin?: string })[] = [
  { id: 'black', label: 'Black / African diaspora', defaultSkin: '#683D25' },
  { id: 'white', label: 'White / European', defaultSkin: '#F4CFB0' },
  { id: 'latino', label: 'Latino / Mexican', defaultSkin: '#B3784A' },
  { id: 'chinese', label: 'Chinese / East Asian', defaultSkin: '#EDBE98' },
  { id: 'south_asian', label: 'South Asian', defaultSkin: '#9C6239' },
  { id: 'middle_eastern', label: 'Middle Eastern / North African', defaultSkin: '#C98F5F' },
  { id: 'native', label: 'Native / Indigenous', defaultSkin: '#B3784A' },
  { id: 'pacific_islander', label: 'Pacific Islander', defaultSkin: '#84502F' },
  { id: 'southeast_asian', label: 'Southeast Asian', defaultSkin: '#DDA773' },
  { id: 'caribbean', label: 'Caribbean', defaultSkin: '#5C3824' },
  { id: 'mixed', label: 'Mixed heritage', defaultSkin: '#DDA773' },
  { id: 'own', label: 'Choose my own palette', hint: 'Keep the current skin tone. Every tone is welcome.' },
];

// ---------------------------------------------------------------------------
// Colour palettes
// ---------------------------------------------------------------------------

export interface Swatch {
  name: string;
  hex: string;
}

export const SKIN_TONES: readonly Swatch[] = [
  { name: 'Porcelain', hex: '#FBE0C9' },
  { name: 'Ivory', hex: '#F4CFB0' },
  { name: 'Rose beige', hex: '#E8B89B' },
  { name: 'Peach', hex: '#EDBE98' },
  { name: 'Sun-kissed', hex: '#DDA773' },
  { name: 'Honey', hex: '#D09A68' },
  { name: 'Golden tan', hex: '#C98F5F' },
  { name: 'Olive tan', hex: '#BE8A5C' },
  { name: 'Warm bronze', hex: '#B3784A' },
  { name: 'Caramel', hex: '#9C6239' },
  { name: 'Chestnut', hex: '#84502F' },
  { name: 'Cool brown', hex: '#7A503A' },
  { name: 'Mocha', hex: '#5C3824' },
  { name: 'Deep brown', hex: '#683D25' },
  { name: 'Rich espresso', hex: '#4E2C1C' },
  { name: 'Deep umber', hex: '#3A2115' },
];

export const CREATURE_COLORS: readonly Swatch[] = [
  { name: 'Cream', hex: '#FFF1DC' },
  { name: 'Snow', hex: '#F8F5F0' },
  { name: 'Sand', hex: '#E8C99B' },
  { name: 'Honey gold', hex: '#E3A857' },
  { name: 'Ginger', hex: '#DB7A3D' },
  { name: 'Caramel', hex: '#B97845' },
  { name: 'Chestnut', hex: '#8A5533' },
  { name: 'Chocolate', hex: '#623B25' },
  { name: 'Charcoal', hex: '#3A3A46' },
  { name: 'Silver', hex: '#B9C0CE' },
  { name: 'Sky blue', hex: '#6BB9F5' },
  { name: 'Mint', hex: '#72D6BE' },
  { name: 'Teal', hex: '#1E9E9A' },
  { name: 'Lavender', hex: '#B79AF5' },
  { name: 'Bubblegum', hex: '#FF9CC2' },
  { name: 'Tangerine', hex: '#FF8B4D' },
  { name: 'Lime', hex: '#9AD25C' },
  { name: 'Midnight', hex: '#34306B' },
];

export const HAIR_COLORS: readonly Swatch[] = [
  { name: 'Soft black', hex: '#1E1B26' },
  { name: 'Espresso', hex: '#3A261F' },
  { name: 'Chestnut', hex: '#6B4226' },
  { name: 'Auburn', hex: '#9A4A2E' },
  { name: 'Copper', hex: '#C75B32' },
  { name: 'Honey', hex: '#D99A4E' },
  { name: 'Sunny blonde', hex: '#F2C65C' },
  { name: 'Silver', hex: '#C9C7D4' },
  { name: 'Snow', hex: '#F7F3EA' },
  { name: 'Bubblegum', hex: '#FF7FB0' },
  { name: 'Violet', hex: '#7C4DFF' },
  { name: 'Ocean', hex: '#2F6FED' },
  { name: 'Teal', hex: '#19A99C' },
  { name: 'Lime', hex: '#7BC950' },
];

export const OUTFIT_COLORS: readonly Swatch[] = [
  { name: 'Violet', hex: '#5B3DF5' },
  { name: 'Coral', hex: '#FF6B4A' },
  { name: 'Sunny', hex: '#FFC83D' },
  { name: 'Mint', hex: '#19B8A6' },
  { name: 'Sky', hex: '#4CA9F5' },
  { name: 'Bubblegum', hex: '#FF8FB1' },
  { name: 'Cherry', hex: '#E63958' },
  { name: 'Tangerine', hex: '#FF9642' },
  { name: 'Leaf', hex: '#54B36B' },
  { name: 'Teal', hex: '#128C8C' },
  { name: 'Navy', hex: '#26356E' },
  { name: 'Plum', hex: '#7B3F9E' },
  { name: 'Cream', hex: '#FFF1DC' },
  { name: 'White', hex: '#F8F5F0' },
  { name: 'Chocolate', hex: '#6B4632' },
  { name: 'Ink', hex: '#2A2740' },
];

// ---------------------------------------------------------------------------
// Hair, body, outfits and headwear
// ---------------------------------------------------------------------------

export const HAIR_STYLES: readonly Option<HairStyleId>[] = [
  { id: 'short', label: 'Short' },
  { id: 'buzz', label: 'Buzz cut' },
  { id: 'pixie', label: 'Pixie' },
  { id: 'curly', label: 'Curly crop' },
  { id: 'coily', label: 'Coily' },
  { id: 'afro', label: 'Afro' },
  { id: 'long', label: 'Long' },
  { id: 'waves', label: 'Waves' },
  { id: 'bob', label: 'Bob' },
  { id: 'bun', label: 'Top bun' },
  { id: 'ponytail', label: 'Ponytail' },
  { id: 'braids', label: 'Braids' },
  { id: 'locs', label: 'Locs' },
  { id: 'bald', label: 'Bald' },
];

export const HAIR_TEXTURES: readonly Option<HairTextureId>[] = [
  { id: 'straight', label: 'Straight' },
  { id: 'wavy', label: 'Wavy' },
  { id: 'curly', label: 'Curly' },
  { id: 'coily', label: 'Coily' },
];

export const BODY_TYPES: readonly Option<BodyTypeId>[] = [
  { id: 'slim', label: 'Slim' },
  { id: 'average', label: 'Average' },
  { id: 'athletic', label: 'Athletic' },
  { id: 'curvy', label: 'Curvy' },
  { id: 'broad', label: 'Broad' },
  { id: 'plus', label: 'Plus' },
];

export const OUTFIT_GROUPS = ['Everyday', 'Work & school', 'Cultural & festive'] as const;

export const OUTFITS: readonly (Option<OutfitId> & { group: (typeof OUTFIT_GROUPS)[number] })[] = [
  { id: 'tee', label: 'Everyday tee', group: 'Everyday' },
  { id: 'hoodie', label: 'Cozy hoodie', group: 'Everyday' },
  { id: 'dress', label: 'Sunny dress', group: 'Everyday' },
  { id: 'buttonShirt', label: 'Button shirt', group: 'Everyday' },
  { id: 'overalls', label: 'Overalls', group: 'Everyday' },
  { id: 'alohaShirt', label: 'Aloha shirt', group: 'Everyday' },
  { id: 'apron', label: 'Art apron', group: 'Work & school' },
  { id: 'chef', label: 'Chef coat', group: 'Work & school' },
  { id: 'schoolUniform', label: 'School sweater', group: 'Work & school' },
  { id: 'spaceSuit', label: 'Space suit', group: 'Work & school' },
  { id: 'sari', label: 'Sari', group: 'Cultural & festive' },
  { id: 'salwar', label: 'Salwar kameez', group: 'Cultural & festive' },
  { id: 'hanfu', label: 'Hanfu', group: 'Cultural & festive' },
  { id: 'huipil', label: 'Huipil', group: 'Cultural & festive' },
  { id: 'kente', label: 'Kente wrap', group: 'Cultural & festive' },
  { id: 'dashiki', label: 'Dashiki', group: 'Cultural & festive' },
  { id: 'thobe', label: 'Thobe', group: 'Cultural & festive' },
  { id: 'abaya', label: 'Abaya', group: 'Cultural & festive' },
  { id: 'ribbonSkirt', label: 'Ribbon skirt', group: 'Cultural & festive' },
];

export function outfitInfo(id: OutfitId) {
  return OUTFITS.find((o) => o.id === id) ?? OUTFITS[0];
}

export const HEADWEAR: readonly Option<HeadwearId>[] = [
  { id: 'none', label: 'None' },
  { id: 'glasses', label: 'Glasses' },
  { id: 'sunglasses', label: 'Sunglasses' },
  { id: 'cap', label: 'Cap' },
  { id: 'beanie', label: 'Beanie' },
  { id: 'chefHat', label: 'Chef hat' },
  { id: 'flower', label: 'Flower' },
  { id: 'crown', label: 'Crown' },
  { id: 'hijab', label: 'Hijab' },
  { id: 'headwrap', label: 'Head wrap' },
  { id: 'bow', label: 'Bow' },
  { id: 'headphones', label: 'Headphones' },
];

// ---------------------------------------------------------------------------
// Voices
// ---------------------------------------------------------------------------

export const VOICE_AGES: readonly Option<VoiceAge>[] = [
  { id: 'child', label: 'Child' },
  { id: 'teen', label: 'Teen' },
  { id: 'adult', label: 'Adult' },
  { id: 'senior', label: 'Senior' },
];

export const VOICE_GENDERS: readonly Option<VoiceGender>[] = [
  { id: 'feminine', label: 'Feminine' },
  { id: 'masculine', label: 'Masculine' },
  { id: 'neutral', label: 'Neutral' },
];

export const VOICE_ACCENTS: readonly Option<VoiceAccent>[] = [
  { id: 'american', label: 'American' },
  { id: 'british', label: 'British' },
  { id: 'australian', label: 'Australian' },
  { id: 'irish', label: 'Irish' },
  { id: 'indian', label: 'Indian' },
];

export const VOICE_TONES: readonly Option<VoiceTone>[] = [
  { id: 'bright', label: 'Bright' },
  { id: 'warm', label: 'Warm' },
  { id: 'calm', label: 'Calm' },
  { id: 'bold', label: 'Bold' },
  { id: 'silly', label: 'Silly' },
  { id: 'mysterious', label: 'Mysterious' },
];

export const DEFAULT_VOICE: VoiceProfile = {
  age: 'adult',
  gender: 'feminine',
  accent: 'american',
  tone: 'bright',
};

export function voiceAgeFromYears(age: number): VoiceAge {
  if (age < 13) return 'child';
  if (age < 18) return 'teen';
  if (age < 55) return 'adult';
  return 'senior';
}

export function ageLabelFromYears(age: number): string {
  if (age < 13) return 'Kid';
  if (age < 18) return 'Teen';
  if (age < 30) return 'Young adult';
  if (age < 55) return 'Adult';
  return 'Senior';
}

export function voiceLabel(voice: VoiceProfile): string {
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
  return `${cap(voice.age)} ${voice.gender} voice · ${cap(voice.accent)} · ${cap(voice.tone)}`;
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function voiceSummaryShort(voice: VoiceProfile): string {
  return `${cap(voice.tone)}, ${voice.accent}`;
}

/**
 * Fallback / preview speech rate. Also used to estimate how long a line will take.
 * Values are tuned so an average seven-word line takes about two seconds.
 */
export function voiceSyllableRate(voice: VoiceProfile): number {
  const tone = { bright: 1.08, warm: 0.98, calm: 0.9, bold: 0.97, silly: 1.14, mysterious: 0.86 }[voice.tone];
  const age = { child: 1.04, teen: 1.02, adult: 1, senior: 0.9 }[voice.age];
  const accent = { american: 1, british: 0.98, australian: 0.97, irish: 1.0, indian: 1.03 }[voice.accent];
  return 5.05 * tone * age * accent;
}

/** Multiplier used for the natural voice preview and final render. */
export function voicePitchFactor(voice: VoiceProfile): number {
  const age = { child: 1.18, teen: 1.07, adult: 1, senior: 0.94 }[voice.age];
  const gender = { feminine: 1.06, masculine: 0.92, neutral: 0.99 }[voice.gender];
  return Number((age * gender).toFixed(3));
}

export function voiceCreativity(voice: VoiceProfile): number {
  return { bright: 1.1, warm: 0.7, calm: -0.2, bold: 1.0, silly: 1.6, mysterious: 0.1 }[voice.tone];
}

// ---------------------------------------------------------------------------
// Video presentation
// ---------------------------------------------------------------------------

export const DURATION_OPTIONS: readonly { value: VideoDuration; label: string; hint: string }[] = [
  { value: 15, label: '15s', hint: 'Quick hook' },
  { value: 30, label: '30s', hint: 'Short story' },
  { value: 60, label: '60s', hint: 'Full scene' },
  { value: 90, label: '90s', hint: 'Mini episode' },
];

/** Spoken-word budgets that fit each length after the brand intro. */
export const WORD_BUDGETS: Record<VideoDuration, number> = {
  15: 36,
  30: 72,
  60: 144,
  90: 216,
};

export function wordBudget(duration: VideoDuration): number {
  return WORD_BUDGETS[duration] ?? 72;
}

export function maxAllowedWords(duration: VideoDuration): number {
  return Math.round(wordBudget(duration) * 1.12);
}

export const ASPECT_OPTIONS: readonly {
  id: AspectRatio;
  label: string;
  hint: string;
  width: number;
  height: number;
}[] = [
  { id: '16:9', label: 'YouTube', hint: '1920 × 1080', width: 1920, height: 1080 },
  { id: '9:16', label: 'Shorts', hint: '1080 × 1920', width: 1080, height: 1920 },
];

export function aspectDimensions(aspect: AspectRatio) {
  return aspect === '9:16' ? { width: 1080, height: 1920 } : { width: 1920, height: 1080 };
}

export const BACKGROUND_IDS: readonly BackgroundId[] = ['city', 'kitchen', 'jungle', 'beach', 'school'];

export const MUSIC_OPTIONS: readonly { id: MusicId; label: string; hint: string }[] = [
  { id: 'upbeat', label: 'Upbeat', hint: 'Happy and bouncy' },
  { id: 'playful', label: 'Playful', hint: 'Silly and light' },
  { id: 'adventure', label: 'Adventure', hint: 'Brave and bold' },
  { id: 'lofi', label: 'Cozy lofi', hint: 'Soft and chill' },
  { id: 'none', label: 'No music', hint: 'Voices only' },
];

export const EMOTIONS: readonly Option<Emotion>[] = [
  { id: 'neutral', label: 'Neutral' },
  { id: 'happy', label: 'Happy' },
  { id: 'excited', label: 'Excited' },
  { id: 'surprised', label: 'Surprised' },
  { id: 'sad', label: 'Sad' },
  { id: 'angry', label: 'Angry' },
  { id: 'thinking', label: 'Thinking' },
  { id: 'scared', label: 'Scared' },
  { id: 'silly', label: 'Silly' },
];

export const GESTURES: readonly Option<Gesture>[] = [
  { id: 'none', label: 'Natural' },
  { id: 'wave', label: 'Wave' },
  { id: 'point', label: 'Point' },
  { id: 'cheer', label: 'Cheer' },
  { id: 'shrug', label: 'Shrug' },
  { id: 'dance', label: 'Dance' },
  { id: 'hip', label: 'Hands on hips' },
  { id: 'think', label: 'Think' },
  { id: 'nod', label: 'Nod' },
];

// ---------------------------------------------------------------------------
// Defaults, randomiser and validation helpers
// ---------------------------------------------------------------------------

export const MAX_CHARACTERS_PER_STORY = 4;
export const MAX_NAME_LENGTH = 40;
export const MAX_TRAIT_SLIDER = { build: [0, 100], height: [0, 100], age: [8, 80] } as const;

export function defaultTraitsForSpecies(species: SpeciesId, heritage?: HeritageId): CharacterTraits {
  const base: CharacterTraits = {
    species,
    heritage: heritage ?? (species === 'human' ? 'mixed' : 'own'),
    skinTone: species === 'human' ? '#DDA773' : species === 'robot' ? '#B9C0CE' : species === 'alien' ? '#72D6BE' : '#E3A857',
    hairStyle: 'waves',
    hairTexture: 'wavy',
    hairColor: '#3A261F',
    bodyType: 'average',
    build: 45,
    height: 50,
    age: 28,
    outfit: 'tee',
    outfitColor: '#5B3DF5',
    outfitAccent: '#FFC83D',
    headwear: 'none',
  };
  if (species === 'human' && heritage) {
    const found = HERITAGE_OPTIONS.find((h) => h.id === heritage);
    if (found?.defaultSkin) base.skinTone = found.defaultSkin;
  }
  if (species === 'robot') {
    base.hairColor = '#19B8A6';
    base.outfitColor = '#4CA9F5';
    base.headwear = 'none';
  }
  if (species === 'dragon') {
    base.outfitColor = '#FF6B4A';
    base.hairColor = '#FFC83D';
  }
  if (species === 'unicorn') {
    base.skinTone = '#B79AF5';
    base.hairColor = '#FF8FB1';
    base.outfitColor = '#4CA9F5';
  }
  if (species === 'bird') {
    base.skinTone = '#6BB9F5';
    base.outfitColor = '#FFC83D';
  }
  return base;
}

export function makeCharacter(partial: Partial<Character> & { id: string; name: string }): Character {
  const species = partial.traits?.species ?? 'human';
  return {
    id: partial.id,
    name: partial.name,
    traits: { ...defaultTraitsForSpecies(species), ...(partial.traits ?? {}) },
    voice: { ...DEFAULT_VOICE, ...(partial.voice ?? {}) },
    createdAt: partial.createdAt,
    updatedAt: partial.updatedAt,
  };
}

export function createCharacterDraft(name = 'New Character'): Character {
  return makeCharacter({ id: 'draft', name, traits: defaultTraitsForSpecies('human', 'mixed'), voice: { ...DEFAULT_VOICE } });
}

function pick<T>(arr: readonly T[], rng: () => number): T {
  return arr[Math.min(arr.length - 1, Math.floor(rng() * arr.length))];
}

export function randomVoice(rng: () => number = Math.random): VoiceProfile {
  return {
    age: pick(VOICE_AGES, rng).id,
    gender: pick(VOICE_GENDERS, rng).id,
    accent: pick(VOICE_ACCENTS, rng).id,
    tone: pick(VOICE_TONES, rng).id,
  };
}

export function randomTraits(rng: () => number = Math.random, current?: CharacterTraits): CharacterTraits {
  const species = pick(SPECIES_OPTIONS, rng).id;
  const heritage = pick(HERITAGE_OPTIONS, rng).id;
  const kind = speciesKind(species);
  const bodyType = pick(BODY_TYPES, rng).id;
  const traits = defaultTraitsForSpecies(species, heritage);
  const age = 8 + Math.floor(rng() * 70);
  const outfit = pick(OUTFITS, rng).id;
  return {
    species,
    heritage,
    skinTone:
      kind === 'human'
        ? current && heritage === 'own'
          ? current.skinTone
          : (HERITAGE_OPTIONS.find((h) => h.id === heritage)?.defaultSkin ?? pick(SKIN_TONES, rng).hex)
        : pick(CREATURE_COLORS, rng).hex,
    hairStyle: pick(HAIR_STYLES, rng).id,
    hairTexture: pick(HAIR_TEXTURES, rng).id,
    hairColor: pick(HAIR_COLORS, rng).hex,
    bodyType,
    build: Math.floor(rng() * 101),
    height: Math.floor(rng() * 101),
    age,
    outfit,
    outfitColor: pick(OUTFIT_COLORS, rng).hex,
    outfitAccent: pick(OUTFIT_COLORS, rng).hex,
    headwear: pick(HEADWEAR, rng).id,
  };
}

export function randomCharacterDraft(id = 'draft', name = 'New Character', rng: () => number = Math.random): Character {
  const traits = randomTraits(rng, defaultTraitsForSpecies('human', 'mixed'));
  const voice = randomVoice(rng);
  voice.age = voiceAgeFromYears(traits.age);
  return { id, name, traits, voice };
}

/** Two friendly starter characters that help a new account make a first cartoon quickly. */
export function starterCharacters(createdAt = new Date().toISOString()): Character[] {
  return [
    makeCharacter({
      id: 'starter-maya',
      name: 'Maya',
      traits: {
        ...defaultTraitsForSpecies('human', 'south_asian'),
        skinTone: '#9C6239',
        hairStyle: 'long',
        hairTexture: 'wavy',
        hairColor: '#1E1B26',
        bodyType: 'average',
        build: 42,
        height: 52,
        age: 27,
        outfit: 'tee',
        outfitColor: '#5B3DF5',
        outfitAccent: '#FFC83D',
        headwear: 'none',
      },
      voice: { age: 'adult', gender: 'feminine', accent: 'american', tone: 'warm' },
      createdAt,
      updatedAt: createdAt,
    }),
    makeCharacter({
      id: 'starter-taco',
      name: 'Taco',
      traits: {
        ...defaultTraitsForSpecies('dog', 'own'),
        skinTone: '#E3A857',
        hairStyle: 'short',
        hairColor: '#8A5533',
        bodyType: 'average',
        build: 50,
        height: 46,
        age: 6,
        outfit: 'chef',
        outfitColor: '#FFF1DC',
        outfitAccent: '#FF6B4A',
        headwear: 'chefHat',
      },
      voice: { age: 'adult', gender: 'masculine', accent: 'american', tone: 'silly' },
      createdAt,
      updatedAt: createdAt,
    }),
  ];
}

export const ALL_TRAIT_VALUES = {
  species: SPECIES_OPTIONS.map((o) => o.id),
  heritage: HERITAGE_OPTIONS.map((o) => o.id),
  hairStyle: HAIR_STYLES.map((o) => o.id),
  hairTexture: HAIR_TEXTURES.map((o) => o.id),
  bodyType: BODY_TYPES.map((o) => o.id),
  outfit: OUTFITS.map((o) => o.id),
  headwear: HEADWEAR.map((o) => o.id),
  voiceAge: VOICE_AGES.map((o) => o.id),
  voiceGender: VOICE_GENDERS.map((o) => o.id),
  voiceAccent: VOICE_ACCENTS.map((o) => o.id),
  voiceTone: VOICE_TONES.map((o) => o.id),
} as const;

export const ALL_HEX_PALETTE = new Set(
  [...SKIN_TONES, ...CREATURE_COLORS, ...HAIR_COLORS, ...OUTFIT_COLORS].map((s) => s.hex.toUpperCase()),
);
