// Story helpers: local script writer, pasted-story parser, word budgets and blank scripts.
// The server uses the same module for the built-in writer and for inspection after LLM output.
import type {
  BackgroundId,
  Character,
  Emotion,
  Gesture,
  ScriptSource,
  StoryLine,
  StoryScene,
  StoryScript,
  VideoDuration,
} from './types.js';
import { wordBudget } from './characterOptions.js';

// ---------------------------------------------------------------------------
// Basic helpers
// ---------------------------------------------------------------------------

export function countWords(text: string): number {
  const trimmed = text.trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}

export function countScriptWords(script: StoryScript): number {
  let total = 0;
  for (const scene of script.scenes) for (const line of scene.lines) total += countWords(line.text);
  return total;
}

export function makeId(prefix: string): string {
  const c = (globalThis as { crypto?: { randomUUID?: () => string } }).crypto;
  if (c?.randomUUID) return `${prefix}_${c.randomUUID().slice(0, 8)}`;
  return `${prefix}_${Math.random().toString(36).slice(2, 10)}`;
}

function capitalize(text: string): string {
  const t = text.trim();
  return t ? t.charAt(0).toUpperCase() + t.slice(1) : t;
}

function endWithPeriod(text: string): string {
  const t = text.trim();
  if (!t) return t;
  return /[.!?…]$/.test(t) ? t : `${t}.`;
}

export function titleFromIdea(idea: string): string {
  const words = idea
    .replace(/["“”]/g, '')
    .replace(/[^\w\s'-]/g, ' ')
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  while (words.length > 1 && /^(a|an|the|our|my)$/i.test(words[0])) words.shift();
  const small = new Set(['a', 'an', 'the', 'and', 'or', 'of', 'to', 'in', 'on', 'for', 'with', 'at', 'by']);
  const linkWords = new Set(['to', 'of', 'for', 'with', 'in', 'on', 'at', 'by', 'from']);
  const articles = new Set(['a', 'an', 'the']);
  let picked = words.slice(0, 5);
  // Do not end a title on a small linking word like "to" or "on".
  const removed: string[] = [];
  while (picked.length > 1 && small.has(picked[picked.length - 1].toLowerCase())) {
    removed.push(picked.pop()!);
  }
  // If one linking word was dropped and the next words finish the phrase, keep them.
  if (removed.length === 1 && linkWords.has(removed[0].toLowerCase()) && picked.length === 4) {
    const extra = [removed[0]];
    for (let i = picked.length + removed.length; i < words.length && extra.length < 3; i++) {
      extra.push(words[i]);
      if (!articles.has(words[i].toLowerCase())) break;
    }
    if (extra.length > 1) picked = picked.concat(extra);
  }
  const titled = picked.map((w, i) => {
    if (i > 0 && small.has(w.toLowerCase())) return w.toLowerCase();
    return w.charAt(0).toUpperCase() + w.slice(1);
  });
  return titled.join(' ') || 'My Big Cartoon';
}

// ---------------------------------------------------------------------------
// Emotion & gesture detection for pasted writing and edits
// ---------------------------------------------------------------------------

const EMOTION_WORDS: [Emotion, RegExp][] = [
  ['silly', /\b(silly|funny|goofy|oops|whoops|hiccup|banana|tickle|wacky)\b/i],
  ['excited', /\b(wow|amazing|awesome|incredible|hooray|yay|big news|listen up|finally|let's go|we did it|best day|party|adventure)\b/i],
  ['surprised', /\b(whoa|no way|really\?|what just|wait\.|wait,|look at that|surprise|unbelievable|did that just)\b/i],
  ['scared', /\b(scared|afraid|help!|oh no|uh-oh|worried|terrified|monster|danger)\b/i],
  ['sad', /\b(sorry|sad|crying|miss you|alone|heartbroken|too bad)\b/i],
  ['angry', /\b(how dare|furious|angry|stop it|never!|grr|that's not fair)\b/i],
  ['thinking', /\b(hmm+|maybe|let me think|what if|i have an idea|a plan|i wonder|what should)\b/i],
  ['happy', /\b(happy|smile|smiling|love|wonderful|thank you|thanks|great job|kind|friendly|sweet|joy)\b/i],
];

export function detectEmotion(text: string): Emotion {
  for (const [emotion, re] of EMOTION_WORDS) if (re.test(text)) return emotion;
  return 'neutral';
}

const GESTURE_WORDS: [Gesture, RegExp][] = [
  ['dance', /\b(dance|dancing|party|sing|music|boogie|wiggle)\b/i],
  ['cheer', /\b(yay|hooray|we did it|best day|let's go|woohoo|hooray|high five|yes!)\b/i],
  ['wave', /\b(hello|hi!|hey|welcome|goodbye|bye|good morning|good night)\b/i],
  ['point', /\b(look|over there|right there|see that|there it is|look at that)\b/i],
  ['shrug', /\b(i don't know|not sure|no idea|maybe|i guess)\b/i],
  ['think', /\b(hmm+|let me think|what if|i have an idea|i wonder|maybe we)\b/i],
  ['hip', /\b(listen up|stop it|how dare|never!|hold on)\b/i],
  ['nod', /\b(yes|okay|sure|count me in|i agree|got it|let's do it)\b/i],
];

export function detectGesture(text: string): Gesture {
  for (const [gesture, re] of GESTURE_WORDS) if (re.test(text)) return gesture;
  return 'none';
}

// ---------------------------------------------------------------------------
// Budget trimming
// ---------------------------------------------------------------------------

export interface TrimResult {
  script: StoryScript;
  trimmed: boolean;
  originalWords: number;
  finalWords: number;
}

export function trimScriptToBudget(script: StoryScript, duration: VideoDuration): TrimResult {
  const budget = wordBudget(duration);
  const originalWords = countScriptWords(script);
  let remaining = budget;
  let trimmed = false;
  const scenes: StoryScene[] = [];

  for (const scene of script.scenes) {
    const lines: StoryLine[] = [];
    for (const line of scene.lines) {
      if (remaining <= 0) {
        trimmed = true;
        break;
      }
      const words = line.text.trim().split(/\s+/).filter(Boolean);
      if (words.length > remaining) {
        const kept = words.slice(0, remaining).join(' ');
        lines.push({ ...line, text: kept });
        remaining = 0;
        trimmed = true;
        break;
      }
      lines.push({ ...line, text: line.text.trim() });
      remaining -= words.length;
    }
    if (lines.length) scenes.push({ ...scene, lines });
    if (remaining <= 0) {
      if (scenes.length < script.scenes.length) trimmed = true;
      break;
    }
  }

  const safeScenes = scenes.length ? scenes : [{ ...script.scenes[0], lines: [{ ...script.scenes[0].lines[0], text: script.scenes[0].lines[0]?.text?.slice(0, 80) || 'Hello!' }] }];
  const out: StoryScript = { ...script, scenes: safeScenes };
  return { script: out, trimmed, originalWords, finalWords: countScriptWords(out) };
}

// ---------------------------------------------------------------------------
// Built-in story writer (no API key needed)
// ---------------------------------------------------------------------------

type SpeakerSlot = 0 | 1;

interface Beat {
  speaker: SpeakerSlot;
  text: string;
  emotion: Emotion;
  gesture: Gesture;
}

interface BeatScene {
  summary: string;
  beats: Beat[];
}

const BUILTIN_STORIES: Record<VideoDuration, BeatScene[]> = {
  15: [
    {
      summary: 'The big idea',
      beats: [
        { speaker: 0, text: 'Everyone, listen up! {premise}', emotion: 'excited', gesture: 'wave' },
        { speaker: 1, text: "Let's do it!", emotion: 'happy', gesture: 'cheer' },
      ],
    },
    {
      summary: 'A bumpy start',
      beats: [
        { speaker: 1, text: 'Uh-oh. That did not go as planned.', emotion: 'surprised', gesture: 'shrug' },
        { speaker: 0, text: "Keep going. Let's try again!", emotion: 'happy', gesture: 'cheer' },
      ],
    },
    {
      summary: 'Happy ending',
      beats: [
        { speaker: 0, text: 'We did it! Everyone is smiling.', emotion: 'excited', gesture: 'cheer' },
        { speaker: 1, text: 'Best day ever!', emotion: 'happy', gesture: 'dance' },
      ],
    },
  ],
  30: [
    {
      summary: 'The big idea',
      beats: [
        { speaker: 0, text: 'Everyone, listen up! {premise}', emotion: 'excited', gesture: 'wave' },
        { speaker: 1, text: "Count me in! Let's make it happen.", emotion: 'happy', gesture: 'cheer' },
      ],
    },
    {
      summary: 'A bumpy start',
      beats: [
        { speaker: 1, text: 'Uh-oh. That did not go as planned.', emotion: 'surprised', gesture: 'shrug' },
        { speaker: 0, text: 'No worries. We can fix this together.', emotion: 'happy', gesture: 'nod' },
      ],
    },
    {
      summary: 'A small step',
      beats: [
        { speaker: 0, text: "Let's try one small step at a time.", emotion: 'thinking', gesture: 'think' },
        { speaker: 1, text: 'Yes! Teamwork makes it better.', emotion: 'happy', gesture: 'cheer' },
      ],
    },
    {
      summary: 'It works!',
      beats: [
        { speaker: 1, text: 'Look at that. It is really working!', emotion: 'excited', gesture: 'point' },
        { speaker: 0, text: 'We did it! Everyone is smiling.', emotion: 'excited', gesture: 'cheer' },
      ],
    },
    {
      summary: 'Happy ending',
      beats: [
        { speaker: 0, text: 'The best ideas grow when we share them.', emotion: 'happy', gesture: 'nod' },
        { speaker: 1, text: "Let's dream even bigger tomorrow!", emotion: 'excited', gesture: 'dance' },
      ],
    },
  ],
  60: [
    {
      summary: 'The big idea',
      beats: [
        { speaker: 0, text: 'Everyone, listen up! {premise}', emotion: 'excited', gesture: 'wave' },
        { speaker: 1, text: "Count me in! Let's make it happen.", emotion: 'happy', gesture: 'cheer' },
        { speaker: 0, text: 'I have been waiting for this day!', emotion: 'excited', gesture: 'hip' },
      ],
    },
    {
      summary: 'A bumpy start',
      beats: [
        { speaker: 1, text: 'Uh-oh. That did not go as planned.', emotion: 'surprised', gesture: 'shrug' },
        { speaker: 0, text: 'Wait. What just happened?', emotion: 'surprised', gesture: 'point' },
        { speaker: 1, text: 'No worries. We can fix this together.', emotion: 'happy', gesture: 'nod' },
      ],
    },
    {
      summary: 'Make a plan',
      beats: [
        { speaker: 0, text: "Let's take one small step together.", emotion: 'thinking', gesture: 'think' },
        { speaker: 1, text: 'First, we make a plan.', emotion: 'thinking', gesture: 'point' },
        { speaker: 0, text: 'Then we try again.', emotion: 'happy', gesture: 'nod' },
      ],
    },
    {
      summary: 'Teamwork',
      beats: [
        { speaker: 1, text: 'You help here. I will help there.', emotion: 'happy', gesture: 'point' },
        { speaker: 0, text: 'Yes! Teamwork makes it better.', emotion: 'happy', gesture: 'cheer' },
        { speaker: 1, text: 'We are almost there!', emotion: 'excited', gesture: 'cheer' },
      ],
    },
    {
      summary: 'It works!',
      beats: [
        { speaker: 0, text: 'Look at that. It is really working!', emotion: 'excited', gesture: 'point' },
        { speaker: 1, text: 'I told you we could do it!', emotion: 'happy', gesture: 'hip' },
        { speaker: 0, text: "Let's make it even better.", emotion: 'excited', gesture: 'dance' },
      ],
    },
    {
      summary: 'Celebration',
      beats: [
        { speaker: 1, text: 'We did it! Everyone is smiling.', emotion: 'excited', gesture: 'cheer' },
        { speaker: 0, text: 'That was scary, but worth it.', emotion: 'happy', gesture: 'nod' },
        { speaker: 1, text: 'Best day ever!', emotion: 'happy', gesture: 'dance' },
      ],
    },
    {
      summary: 'Happy ending',
      beats: [
        { speaker: 0, text: 'The best ideas grow when we share them.', emotion: 'happy', gesture: 'nod' },
        { speaker: 1, text: 'Thank you for believing in us.', emotion: 'happy', gesture: 'wave' },
        { speaker: 0, text: "Let's dream even bigger tomorrow!", emotion: 'excited', gesture: 'cheer' },
      ],
    },
  ],
  90: [
    {
      summary: 'The big idea',
      beats: [
        { speaker: 0, text: 'Everyone, listen up! {premise}', emotion: 'excited', gesture: 'wave' },
        { speaker: 1, text: "Count me in! Let's make it happen.", emotion: 'happy', gesture: 'cheer' },
        { speaker: 0, text: 'I brought the big idea!', emotion: 'happy', gesture: 'hip' },
      ],
    },
    {
      summary: 'Getting ready',
      beats: [
        { speaker: 1, text: 'We have everything we need.', emotion: 'happy', gesture: 'nod' },
        { speaker: 0, text: 'Map? Check. Snacks? Check.', emotion: 'silly', gesture: 'point' },
        { speaker: 1, text: "Then let's begin!", emotion: 'excited', gesture: 'cheer' },
      ],
    },
    {
      summary: 'A bumpy start',
      beats: [
        { speaker: 0, text: 'Uh-oh. That did not go as planned.', emotion: 'surprised', gesture: 'shrug' },
        { speaker: 1, text: 'Wait. What just happened?', emotion: 'surprised', gesture: 'point' },
        { speaker: 0, text: 'Hold on. Did that just happen?', emotion: 'thinking', gesture: 'think' },
      ],
    },
    {
      summary: 'A new plan',
      beats: [
        { speaker: 1, text: 'No worries. We can fix this together.', emotion: 'happy', gesture: 'nod' },
        { speaker: 0, text: "Let's take one small step together.", emotion: 'thinking', gesture: 'think' },
        { speaker: 1, text: 'First, we make a plan.', emotion: 'thinking', gesture: 'point' },
      ],
    },
    {
      summary: 'A clever idea',
      beats: [
        { speaker: 0, text: 'What if we tried it a different way?', emotion: 'thinking', gesture: 'point' },
        { speaker: 1, text: 'That is a great idea!', emotion: 'excited', gesture: 'cheer' },
        { speaker: 0, text: "Let's give it a go.", emotion: 'happy', gesture: 'nod' },
      ],
    },
    {
      summary: 'Teamwork',
      beats: [
        { speaker: 1, text: 'What do we need?', emotion: 'thinking', gesture: 'shrug' },
        { speaker: 0, text: 'A little courage.', emotion: 'excited', gesture: 'cheer' },
      ],
    },
    {
      summary: 'Almost there',
      beats: [
        { speaker: 1, text: 'You help here. I will help there.', emotion: 'happy', gesture: 'point' },
        { speaker: 0, text: 'One more push. We can do it!', emotion: 'excited', gesture: 'cheer' },
        { speaker: 1, text: 'We are almost there!', emotion: 'excited', gesture: 'cheer' },
      ],
    },
    {
      summary: 'It works!',
      beats: [
        { speaker: 0, text: 'Look at that. It is really working!', emotion: 'excited', gesture: 'point' },
        { speaker: 1, text: 'I told you we could do it!', emotion: 'happy', gesture: 'hip' },
        { speaker: 0, text: "Let's make it even better.", emotion: 'excited', gesture: 'dance' },
      ],
    },
    {
      summary: 'One more time',
      beats: [
        { speaker: 1, text: 'Can we do it again?', emotion: 'happy', gesture: 'wave' },
        { speaker: 0, text: 'Only if we make it bigger!', emotion: 'silly', gesture: 'dance' },
      ],
    },
    {
      summary: 'Celebration',
      beats: [
        { speaker: 1, text: 'We did it! Everyone is smiling.', emotion: 'excited', gesture: 'cheer' },
        { speaker: 0, text: 'That was scary, but worth it.', emotion: 'happy', gesture: 'nod' },
        { speaker: 1, text: 'Best day ever!', emotion: 'happy', gesture: 'dance' },
      ],
    },
    {
      summary: 'Happy ending',
      beats: [
        { speaker: 0, text: 'The best ideas grow when we share them.', emotion: 'happy', gesture: 'nod' },
        { speaker: 1, text: 'Thank you for believing in us.', emotion: 'happy', gesture: 'wave' },
        { speaker: 0, text: "Let's dream even bigger tomorrow!", emotion: 'excited', gesture: 'cheer' },
        { speaker: 1, text: 'Same time next week?', emotion: 'happy', gesture: 'wave' },
      ],
    },
  ],
};

export interface BuiltinScriptInput {
  idea: string;
  characters: Character[];
  duration: VideoDuration;
  backgroundId: BackgroundId;
}

export function writeBuiltinScript({ idea, characters, duration, backgroundId }: BuiltinScriptInput): StoryScript {
  if (!characters.length) throw new Error('Pick at least one character first.');
  const cleanIdea = idea.replace(/\s+/g, ' ').trim();
  if (!cleanIdea) throw new Error('Type a short idea first.');

  const title = titleFromIdea(cleanIdea);
  const premiseFull = endWithPeriod(capitalize(cleanIdea));
  const maxPremiseWords = duration <= 30 ? 9 : 12;
  const premiseWords = premiseFull.split(/\s+/);
  let premiseShort: string;
  if (premiseWords.length <= maxPremiseWords) {
    premiseShort = premiseFull;
  } else {
    // Shorten at a natural phrase break: a linking word (for, with, on...) or a comma.
    const breaks = new Set(['for', 'with', 'to', 'of', 'in', 'on', 'at', 'and', 'or', 'but', 'because', 'when', 'while', 'so', 'from', 'by', 'as', 'after', 'before', 'until', 'if', 'then']);
    let cutAt = 0;
    for (let i = 3; i <= Math.min(maxPremiseWords, premiseWords.length - 1); i++) {
      const w = premiseWords[i].toLowerCase().replace(/[^a-z']/g, '');
      if (breaks.has(w) || /,$/.test(premiseWords[i - 1])) cutAt = i;
    }
    let pickedPremise = cutAt >= 3 ? premiseWords.slice(0, cutAt) : premiseWords.slice(0, maxPremiseWords);
    if (cutAt < 3) {
      // Do not end a shortened premise on a word like "on" or "the".
      const dangling = new Set(['a', 'an', 'the', 'on', 'in', 'at', 'of', 'to', 'for', 'with', 'and', 'or', 'but', 'by', 'from', 'into', 'onto', 'over', 'under', 'that', 'his', 'her', 'their', 'my', 'our', 'its']);
      while (pickedPremise.length > 3) {
        const last = pickedPremise[pickedPremise.length - 1].toLowerCase().replace(/[^a-z']/g, '');
        if (!dangling.has(last)) break;
        pickedPremise = pickedPremise.slice(0, -1);
      }
    }
    premiseShort = endWithPeriod(pickedPremise.join(' ').replace(/[,;:.-]+$/, ''));
  }

  const n = characters.length;
  const template = BUILTIN_STORIES[duration] ?? BUILTIN_STORIES[30];
  let ordinal = 0;
  const scenes: StoryScene[] = template.map((scene) => {
    const lines: StoryLine[] = scene.beats.map((beat) => {
      const speakerIndex = n === 1 ? 0 : n === 2 ? beat.speaker : ordinal % n;
      ordinal += 1;
      const text = beat.text.replace('{premise}', premiseShort);
      return {
        id: makeId('line'),
        speakerId: characters[speakerIndex].id,
        text,
        emotion: beat.emotion as Emotion,
        gesture: beat.gesture,
      };
    });
    return {
      id: makeId('scene'),
      summary: scene.summary,
      lines,
      background: backgroundId,
    };
  });

  const script: StoryScript = {
    title,
    logline: premiseFull,
    scenes,
    source: 'idea',
  };
  const trimmed = trimScriptToBudget(script, duration);
  return trimmed.script;
}

// ---------------------------------------------------------------------------
// Pasted story / dialogue parser
// ---------------------------------------------------------------------------

const SCENE_COUNTS: Record<VideoDuration, number> = { 15: 3, 30: 4, 60: 6, 90: 8 };

function isSceneHeading(line: string): boolean {
  return (
    /^(scene|part|chapter|episode)\s+([0-9]+|[ivxlcdm]+)(\s*[:.\-–—]\s*.*|\s*)$/i.test(line) ||
    /^(INT|EXT)\.?\s+/i.test(line) ||
    /^\[[^\]]{2,60}\]$/.test(line) ||
    /^[-=*_]{3,}$/.test(line)
  );
}

function stripStageDirections(text: string): string {
  return text
    .replace(/\((?:[^()]{0,80})\)/g, ' ')
    .replace(/\[(?:[^\[\]]{0,80})\]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function cleanDialogue(text: string): string {
  let t = stripStageDirections(text);
  t = t.replace(/^[-–—]\s*/, '').replace(/^["“”']+|["“”']+$/g, '').trim();
  return t;
}

function splitSentences(text: string): string[] {
  return text
    .split(/(?<=[.!?…])\s+|(?<=[.!?…]["”'])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function splitIntoChunks(text: string, maxWords: number): string[] {
  const sentences = splitSentences(text);
  const pieces: string[] = [];
  for (const sentence of sentences) {
    const words = sentence.split(/\s+/).filter(Boolean);
    if (words.length <= maxWords) {
      pieces.push(sentence);
      continue;
    }
    // Try to split very long sentences at commas or semicolons first.
    const parts = sentence.split(/(?<=[,;:])\s+/);
    let buffer: string[] = [];
    for (const part of parts) {
      const partWords = part.split(/\s+/).filter(Boolean);
      if (buffer.length && buffer.length + partWords.length > maxWords) {
        pieces.push(buffer.join(' '));
        buffer = [];
      }
      if (partWords.length > maxWords) {
        for (let i = 0; i < partWords.length; i += maxWords) {
          pieces.push(partWords.slice(i, i + maxWords).join(' '));
        }
      } else {
        buffer.push(...partWords);
      }
    }
    if (buffer.length) pieces.push(buffer.join(' '));
  }
  return pieces.map((p) => p.trim()).filter(Boolean);
}

function speakerKey(name: string): string {
  return name
    .toLowerCase()
    .replace(/\([^)]*\)|\[[^\]]*\]/g, '')
    .replace(/[^a-z0-9\s'-]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function matchCharacter(name: string, characters: Character[]): Character | undefined {
  const key = speakerKey(name);
  if (!key) return undefined;
  const withoutThe = key.replace(/^(the|a|an)\s+/, '');
  return characters.find((c) => {
    const full = speakerKey(c.name);
    const first = full.split(' ')[0];
    return key === full || withoutThe === full || key === first || withoutThe === first;
  });
}

export interface ParsePastedInput {
  text: string;
  characters: Character[];
  duration: VideoDuration;
  backgroundId: BackgroundId;
}

export interface ParsePastedResult {
  script: StoryScript;
  trimmed: boolean;
  note?: string;
}

interface RawItem {
  speaker?: string;
  text: string;
}

interface RawScene {
  heading?: string;
  items: RawItem[];
}

export function parsePastedStory({ text, characters, duration, backgroundId }: ParsePastedInput): ParsePastedResult {
  if (!characters.length) throw new Error('Pick at least one character first.');
  const source = text.replace(/\r\n?/g, '\n').replace(/\u00a0/g, ' ').trim();
  if (!source) throw new Error('Paste a story or some dialogue first.');

  const rawScenes: RawScene[] = [{ items: [] }];
  let hasHeadings = false;
  let hasLabels = false;
  // Keys are normalised names; values keep the user's original spelling for the note.
  const unknownNames = new Map<string, string>();

  for (const rawLine of source.split('\n')) {
    const line = rawLine.trim();
    if (!line) {
      if (hasHeadings && rawScenes[rawScenes.length - 1].items.length > 0) rawScenes.push({ items: [] });
      continue;
    }
    if (isSceneHeading(line)) {
      hasHeadings = true;
      if (rawScenes[rawScenes.length - 1].items.length > 0) rawScenes.push({ heading: line, items: [] });
      else rawScenes[rawScenes.length - 1].heading = line;
      continue;
    }
    // A parenthetical-only line is a stage direction. Skip it.
    if (/^[\(\[].*[\)\]]$/.test(line) && line.length < 120) continue;

    const dialogue = line.match(/^([A-Za-z][A-Za-z0-9 .'_-]{0,23}?)\s*[:：]\s*(.+)$/);
    if (dialogue && dialogue[2].trim()) {
      const candidate = dialogue[1].trim();
      // Reject "Scene 1:" style fragments even if spacing was unusual.
      if (!/^scene\s*\d+$/i.test(candidate)) {
        rawScenes[rawScenes.length - 1].items.push({ speaker: candidate, text: dialogue[2].trim() });
        hasLabels = true;
        continue;
      }
    }
    // Stage direction inline with narration: strip and keep any words that remain.
    const cleaned = line.replace(/^[-*•]\s*/, '');
    if (cleaned) rawScenes[rawScenes.length - 1].items.push({ text: cleaned });
  }

  // Drop empty scenes.
  let scenesIn = rawScenes.filter((s) => s.items.length > 0);
  if (!scenesIn.length) throw new Error('I could not find any story lines. Add a sentence or some dialogue.');

  // Build ordered lines with speaker ids.
  interface Draft {
    speakerId: string;
    text: string;
    rawSceneIndex: number;
  }
  const drafts: Draft[] = [];
  let rr = 0;
  const nextNarrationSpeaker = () => characters[rr++ % characters.length].id;

  // If there are no scene headings, first measure all chunks so we can divide them into balanced scenes.
  const targetSceneCount = Math.max(1, Math.min(SCENE_COUNTS[duration] ?? 4, 14));
  const chunkMax = hasLabels ? 16 : 12;

  let sceneCounter = 0;
  for (const rawScene of scenesIn) {
    for (const item of rawScene.items) {
      let fixedSpeakerId: string | undefined;
      if (item.speaker && hasLabels) {
        const char = matchCharacter(item.speaker, characters);
        if (char) fixedSpeakerId = char.id;
        else {
          const unknownKey = speakerKey(item.speaker) || item.speaker;
          if (!unknownNames.has(unknownKey)) unknownNames.set(unknownKey, item.speaker.trim());
          fixedSpeakerId = characters[rr++ % characters.length].id;
        }
      }
      const cleaned = item.speaker ? cleanDialogue(item.text) : stripStageDirections(item.text);
      for (const chunk of splitIntoChunks(cleaned, chunkMax)) {
        // With labels, every chunk keeps its speaker. Plain narration is shared out line by line.
        drafts.push({ speakerId: fixedSpeakerId ?? nextNarrationSpeaker(), text: chunk, rawSceneIndex: sceneCounter });
      }
    }
    sceneCounter += 1;
  }
  if (!drafts.length) throw new Error('I could not find any words to turn into a story. Add a sentence or some dialogue.');

  // Group drafts into scenes, keeping any heading text as the scene name.
  const grouped: Draft[][] = [];
  const sceneNames: (string | undefined)[] = [];
  if (hasHeadings) {
    const map = new Map<number, Draft[]>();
    for (const d of drafts) {
      if (!map.has(d.rawSceneIndex)) map.set(d.rawSceneIndex, []);
      map.get(d.rawSceneIndex)!.push(d);
    }
    for (const [rawIndex, arr] of map.entries()) {
      grouped.push(arr);
      const heading = scenesIn[rawIndex]?.heading;
      const cleanedHeading = heading
        ?.replace(/^(scene|part|chapter|episode)\s+([0-9]+|[ivxlcdm]+)\s*[:.\-–—]?\s*/i, '')
        .replace(/^\[(.*)\]$/, '$1')
        .replace(/^[-=*_]{3,}$/, '')
        .replace(/\s+/g, ' ')
        .trim();
      sceneNames.push(cleanedHeading ? cleanedHeading.slice(0, 80) : undefined);
    }
  } else {
    const count = Math.min(targetSceneCount, drafts.length);
    const per = Math.ceil(drafts.length / count);
    for (let i = 0; i < drafts.length; i += per) {
      grouped.push(drafts.slice(i, i + per));
      sceneNames.push(undefined);
    }
  }
  // Collapse anything over 16 scenes into the last scene.
  let finalGroups = grouped;
  if (finalGroups.length > 16) {
    finalGroups = [...finalGroups.slice(0, 15), finalGroups.slice(15).flat()];
  }

  const scenes: StoryScene[] = finalGroups.map((group, index) => {
    const lines: StoryLine[] = group.map((d) => ({
      id: makeId('line'),
      speakerId: d.speakerId,
      text: d.text,
      emotion: detectEmotion(d.text),
      gesture: detectGesture(d.text),
    }));
    return {
      id: makeId('scene'),
      summary: sceneNames[index] ?? group[0].text.split(/\s+/).slice(0, 7).join(' '),
      lines,
      background: backgroundId,
    };
  });

  const script: StoryScript = {
    title: 'My Cartoon Story',
    scenes,
    source: 'paste',
  };

  const trimmedResult = trimScriptToBudget(script, duration);
  const notes: string[] = [];
  if (unknownNames.size) {
    const names = [...unknownNames.values()].slice(0, 3).join(', ');
    notes.push(`I did not find a character named "${names}", so those lines use your selected characters. Rename a character to match, or leave it as is.`);
  }
  if (trimmedResult.trimmed) {
    notes.push(`I shortened your story to fit a ${duration}-second video. Pick a longer length to keep more of it.`);
  }
  return {
    script: trimmedResult.script,
    trimmed: trimmedResult.trimmed,
    note: notes.length ? notes.join(' ') : undefined,
  };
}

// ---------------------------------------------------------------------------
// Blank starter and sanitation helpers
// ---------------------------------------------------------------------------

export function createStarterScript(characters: Character[], backgroundId: BackgroundId, source: ScriptSource = 'manual'): StoryScript {
  const a = characters[0];
  const b = characters[1] ?? a;
  return {
    title: 'My Cartoon Story',
    scenes: [
      {
        id: makeId('scene'),
        summary: 'A friendly hello',
        background: backgroundId,
        lines: [
          { id: makeId('line'), speakerId: a.id, text: 'Hello, everyone! Welcome to our story.', emotion: 'excited', gesture: 'wave' },
          { id: makeId('line'), speakerId: b.id, text: 'We have something fun to share today.', emotion: 'happy', gesture: 'nod' },
        ],
      },
      {
        id: makeId('scene'),
        summary: 'What happens next?',
        background: backgroundId,
        lines: [
          { id: makeId('line'), speakerId: a.id, text: 'What should happen next?', emotion: 'thinking', gesture: 'think' },
          { id: makeId('line'), speakerId: b.id, text: "Let's find out together!", emotion: 'excited', gesture: 'cheer' },
        ],
      },
    ],
    source,
  };
}

/** Normalises a script from any source; never trusts ids or speaker ids. */
export function sanitizeScript(input: StoryScript, characters: Character[], backgroundId: BackgroundId): StoryScript {
  const ids = new Set(characters.map((c) => c.id));
  const validEmotions = new Set<Emotion>(['neutral', 'happy', 'excited', 'surprised', 'sad', 'angry', 'thinking', 'scared', 'silly']);
  const validGestures = new Set<Gesture>(['none', 'wave', 'point', 'cheer', 'shrug', 'dance', 'hip', 'think', 'nod']);
  const scenes: StoryScene[] = [];
  const usedLineIds = new Set<string>();
  for (const scene of input.scenes ?? []) {
    const lines: StoryLine[] = [];
    for (const line of scene.lines ?? []) {
      const text = String(line.text ?? '').replace(/\s+/g, ' ').trim().slice(0, 320);
      if (!text) continue;
      let id = String(line.id ?? '');
      if (!id || usedLineIds.has(id)) id = makeId('line');
      usedLineIds.add(id);
      const speakerId = ids.has(line.speakerId) ? line.speakerId : characters[0]?.id;
      if (!speakerId) continue;
      lines.push({
        id,
        speakerId,
        text,
        emotion: validEmotions.has(line.emotion) ? line.emotion : 'neutral',
        gesture: validGestures.has(line.gesture) ? line.gesture : 'none',
      });
    }
    if (!lines.length) continue;
    scenes.push({
      id: makeId('scene'),
      summary: String(scene.summary ?? '').replace(/\s+/g, ' ').trim().slice(0, 100) || lines[0].text.split(/\s+/).slice(0, 6).join(' '),
      background: backgroundId,
      lines,
    });
  }
  return {
    title: String(input.title ?? '').replace(/\s+/g, ' ').trim().slice(0, 80) || 'My Cartoon Story',
    logline: input.logline ? String(input.logline).replace(/\s+/g, ' ').trim().slice(0, 180) : undefined,
    scenes: scenes.slice(0, 20),
    source: input.source === 'idea' || input.source === 'paste' ? input.source : 'manual',
  };
}
