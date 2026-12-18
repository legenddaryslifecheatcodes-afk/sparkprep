// Shared domain types used by the browser app, the API server and the render worker.

export type SpeciesId =
  | 'human'
  | 'dog'
  | 'cat'
  | 'lion'
  | 'bird'
  | 'bear'
  | 'rabbit'
  | 'dragon'
  | 'unicorn'
  | 'robot'
  | 'alien';

export type HeritageId =
  | 'black'
  | 'white'
  | 'latino'
  | 'chinese'
  | 'south_asian'
  | 'middle_eastern'
  | 'native'
  | 'pacific_islander'
  | 'southeast_asian'
  | 'caribbean'
  | 'mixed'
  | 'own';

export type HairStyleId =
  | 'short'
  | 'buzz'
  | 'pixie'
  | 'curly'
  | 'coily'
  | 'afro'
  | 'long'
  | 'waves'
  | 'bob'
  | 'bun'
  | 'ponytail'
  | 'braids'
  | 'locs'
  | 'bald';

export type HairTextureId = 'straight' | 'wavy' | 'curly' | 'coily';

export type BodyTypeId = 'slim' | 'average' | 'athletic' | 'curvy' | 'broad' | 'plus';

export type OutfitId =
  | 'tee'
  | 'hoodie'
  | 'dress'
  | 'buttonShirt'
  | 'overalls'
  | 'alohaShirt'
  | 'apron'
  | 'chef'
  | 'schoolUniform'
  | 'spaceSuit'
  | 'sari'
  | 'salwar'
  | 'hanfu'
  | 'huipil'
  | 'kente'
  | 'dashiki'
  | 'thobe'
  | 'abaya'
  | 'ribbonSkirt';

export type HeadwearId =
  | 'none'
  | 'glasses'
  | 'sunglasses'
  | 'cap'
  | 'beanie'
  | 'chefHat'
  | 'flower'
  | 'crown'
  | 'hijab'
  | 'headwrap'
  | 'bow'
  | 'headphones';

export type VoiceGender = 'feminine' | 'masculine' | 'neutral';
export type VoiceAge = 'child' | 'teen' | 'adult' | 'senior';
export type VoiceAccent = 'american' | 'british' | 'australian' | 'irish' | 'indian';
export type VoiceTone = 'bright' | 'warm' | 'calm' | 'bold' | 'silly' | 'mysterious';

export interface VoiceProfile {
  age: VoiceAge;
  gender: VoiceGender;
  accent: VoiceAccent;
  tone: VoiceTone;
}

export interface CharacterTraits {
  species: SpeciesId;
  /** Heritage is self-described background. It never limits hair, clothes or personality. */
  heritage: HeritageId;
  /** Skin tone for humans. Fur, feather, scale, metal or body colour for other species. */
  skinTone: string;
  hairStyle: HairStyleId;
  hairTexture: HairTextureId;
  hairColor: string;
  bodyType: BodyTypeId;
  /** 0 = lightest build, 100 = fullest build. */
  build: number;
  /** 0 = shortest, 100 = tallest. */
  height: number;
  /** Age in years (8 to 80). */
  age: number;
  outfit: OutfitId;
  outfitColor: string;
  outfitAccent: string;
  headwear: HeadwearId;
}

export interface Character {
  id: string;
  name: string;
  traits: CharacterTraits;
  voice: VoiceProfile;
  createdAt?: string;
  updatedAt?: string;
}

export type BackgroundId = 'city' | 'kitchen' | 'jungle' | 'beach' | 'school';
export type MusicId = 'upbeat' | 'playful' | 'adventure' | 'lofi' | 'none';
export type AspectRatio = '16:9' | '9:16';
export type VideoDuration = 15 | 30 | 60 | 90;

export type Emotion =
  | 'neutral'
  | 'happy'
  | 'excited'
  | 'surprised'
  | 'sad'
  | 'angry'
  | 'thinking'
  | 'scared'
  | 'silly';

export type Gesture =
  | 'none'
  | 'wave'
  | 'point'
  | 'cheer'
  | 'shrug'
  | 'dance'
  | 'hip'
  | 'think'
  | 'nod';

export type ScriptSource = 'idea' | 'paste' | 'manual';

export interface StoryLine {
  id: string;
  speakerId: string;
  text: string;
  emotion: Emotion;
  gesture: Gesture;
}

export interface StoryScene {
  id: string;
  summary: string;
  lines: StoryLine[];
  background?: BackgroundId;
}

export interface StoryScript {
  title: string;
  logline?: string;
  scenes: StoryScene[];
  source: ScriptSource;
  note?: string;
}

export interface VideoSettings {
  aspect: AspectRatio;
  duration: VideoDuration;
  backgroundId: BackgroundId;
  musicId: MusicId;
  captions: boolean;
}

export interface TimelineLine {
  id: string;
  sceneIndex: number;
  speakerId: string;
  text: string;
  /** Absolute time in seconds from the start of the video. */
  start: number;
  /** Absolute end time in seconds. */
  end: number;
  emotion: Emotion;
  gesture: Gesture;
}

export interface TimelineScene {
  index: number;
  start: number;
  end: number;
  background: BackgroundId;
  summary: string;
  lines: TimelineLine[];
}

export interface Timeline {
  title: string;
  duration: number;
  introDuration: number;
  fps: number;
  aspect: AspectRatio;
  width: number;
  height: number;
  musicId: MusicId;
  captions: boolean;
  scenes: TimelineScene[];
  characters: Character[];
  /** Speed applied to voice audio when the text needs more time than the selected length. */
  tempo: number;
}

export type VideoStatus = 'queued' | 'processing' | 'done' | 'failed';

export interface User {
  id: string;
  name: string;
  email: string;
  createdAt?: string;
  /** True for a temporary private demo account. */
  isDemo?: boolean;
}

export interface FeatureFlags {
  aiScripts: boolean;
  naturalVoices: boolean;
  scriptModel: string;
  voiceProvider: 'deepgram-flux' | 'builtin-cartoon';
}

export interface VideoRecord {
  id: string;
  title: string;
  status: VideoStatus;
  progress: number;
  stage: string;
  aspect: AspectRatio;
  duration: VideoDuration;
  backgroundId: BackgroundId;
  musicId: MusicId;
  captions: boolean;
  script: StoryScript;
  characters: Character[];
  error?: string | null;
  createdAt: string;
  updatedAt: string;
  completedAt?: string | null;
  fileBytes?: number | null;
  hasFile?: boolean;
}

export interface ScriptRequest {
  idea?: string;
  text?: string;
  characters: Character[];
  duration: VideoDuration;
  backgroundId: BackgroundId;
}

export interface ScriptResponse {
  script: StoryScript;
  engine: 'ai' | 'builtin' | 'paste';
  note?: string;
  trimmed?: boolean;
}

export interface CreateVideoRequest {
  title: string;
  script: StoryScript;
  characterIds: string[];
  settings: VideoSettings;
}

export interface ApiError {
  error: string;
  code?: string;
  category?: string;
}
