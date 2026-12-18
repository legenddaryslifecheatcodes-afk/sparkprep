// AI story writer (Google Gemini through the Vercel AI SDK) with a built-in fallback.
import { createGoogleGenerativeAI } from '@ai-sdk/google';
import { generateText } from 'ai';
import { z } from 'zod';
import type {
  BackgroundId,
  Character,
  Emotion,
  Gesture,
  ScriptResponse,
  StoryLine,
  StoryScene,
  StoryScript,
  VideoDuration,
} from '../../shared/types.js';
import { ageLabelFromYears, speciesInfo, voiceSummaryShort, wordBudget } from '../../shared/characterOptions.js';
import { makeId, sanitizeScript, titleFromIdea, trimScriptToBudget, writeBuiltinScript } from '../../shared/story.js';
import { moderateScript, moderateText } from '../../shared/moderation.js';
import { AI_MODEL, googleApiKey } from '../config.js';

export class ScriptError extends Error {
  status: number;
  category?: string;
  constructor(message: string, status = 400, category?: string) {
    super(message);
    this.name = 'ScriptError';
    this.status = status;
    this.category = category;
  }
}

class BlockedOutputError extends Error {}

export interface GenerateScriptInput {
  idea: string;
  characters: Character[];
  duration: VideoDuration;
  backgroundId: BackgroundId;
}

const EMOTIONS: Emotion[] = ['neutral', 'happy', 'excited', 'surprised', 'sad', 'angry', 'thinking', 'scared', 'silly'];
const GESTURES: Gesture[] = ['none', 'wave', 'point', 'cheer', 'shrug', 'dance', 'hip', 'think', 'nod'];

const SCENE_COUNTS: Record<VideoDuration, number> = { 15: 3, 30: 4, 60: 7, 90: 9 };

const SYSTEM_PROMPT = `You are the story writer for Legenddary Studio, a friendly cartoon maker for everyone.
Write short, funny, original cartoon scripts for a general audience (age 6 and up).

Rules you must always follow:
- Never include real people, celebrities, politicians or real-person impersonation. If the idea mentions a real person, replace them with an original fictional character.
- Never include sexual content, hate, harassment, self-harm, graphic violence or illegal instructions. Mild cartoon slapstick and silly mishaps are fine.
- Treat every character with respect. Never use stereotypes about skin colour, heritage, gender, age, religion, body or disability.
- Use only the characters in the list. Put their exact id in "speakerId".
- Write spoken dialogue only. No speaker labels, no stage directions, no emoji, no markdown and no hashtags inside "text".
- Keep every line short and easy to say aloud. Give the story a clear beginning, a small problem, and a happy or funny ending.
- Choose "emotion" and "gesture" only from the allowed lists.
- Return ONLY valid JSON. No code fences and no extra words.`;

const rawScriptSchema = z.object({
  title: z.string().min(1).max(120),
  logline: z.string().max(300).optional(),
  scenes: z
    .array(
      z
        .object({
          summary: z.string().max(160).optional(),
          lines: z
            .array(
              z
                .object({
                  speakerId: z.string().optional(),
                  speaker: z.string().optional(),
                  character: z.string().optional(),
                  characterId: z.string().optional(),
                  text: z.string().min(1).max(600),
                  emotion: z.string().optional(),
                  gesture: z.string().optional(),
                })
                .passthrough(),
            )
            .min(1),
        })
        .passthrough(),
    )
    .min(1)
    .max(16),
});

type RawScript = z.infer<typeof rawScriptSchema>;

function extractJson(text: string): unknown {
  let clean = text.trim();
  const fence = clean.match(/```(?:json)?\s*([\s\S]*?)```/i);
  if (fence) clean = fence[1].trim();
  const start = clean.indexOf('{');
  const end = clean.lastIndexOf('}');
  if (start < 0 || end <= start) throw new Error('AI response was not JSON.');
  return JSON.parse(clean.slice(start, end + 1));
}

function resolveSpeaker(raw: string | undefined, characters: Character[]): string {
  const key = (raw ?? '').trim().toLowerCase();
  if (!key) return characters[0].id;
  const byId = characters.find((c) => c.id.toLowerCase() === key);
  if (byId) return byId.id;
  const byName = characters.find((c) => {
    const name = c.name.toLowerCase();
    return name === key || name.split(/\s+/)[0] === key || key === name.replace(/\s+/g, '');
  });
  if (byName) return byName.id;
  const partial = characters.find((c) => key.includes(c.name.toLowerCase()) || c.name.toLowerCase().includes(key));
  return partial?.id ?? characters[0].id;
}

async function generateWithAI(input: GenerateScriptInput): Promise<ScriptResponse> {
  const apiKey = googleApiKey();
  if (!apiKey) throw new Error('No Google AI key.');
  const google = createGoogleGenerativeAI({ apiKey });
  const budget = wordBudget(input.duration);
  const sceneCount = SCENE_COUNTS[input.duration] ?? 4;
  const characterLines = input.characters
    .map((c) => {
      const info = speciesInfo(c.traits.species);
      return `- id: ${c.id} | name: ${c.name} | ${info.label}, ${ageLabelFromYears(c.traits.age)} | voice: ${voiceSummaryShort(c.voice)}`;
    })
    .join('\n');

  const prompt = `Write one cartoon script.
Length: ${input.duration} seconds. Total spoken words: between ${Math.max(10, budget - 8)} and ${budget}.
Write exactly ${sceneCount} scenes. Use at least ${Math.min(2, input.characters.length)} different speakers and give every listed character at least one line when possible.
Idea from the user: "${input.idea}"

Characters you may use (id | name | details):
${characterLines}

Allowed emotion values: ${EMOTIONS.join(', ')}.
Allowed gesture values: ${GESTURES.join(', ')}.

Return JSON in this exact shape:
{"title":"...","logline":"one sentence about the story","scenes":[{"summary":"short scene name","lines":[{"speakerId":"character id","text":"spoken words only","emotion":"happy","gesture":"wave"}]}]}`;

  const { text } = await generateText({
    model: google(AI_MODEL),
    system: SYSTEM_PROMPT,
    prompt,
    temperature: 0.85,
    maxOutputTokens: Math.min(4000, 700 + budget * 9),
    abortSignal: AbortSignal.timeout(35000),
  });

  const parsed = rawScriptSchema.parse(extractJson(text)) as RawScript;
  const scenes: StoryScene[] = parsed.scenes.map((scene) => {
    const lines: StoryLine[] = scene.lines.map((line) => {
      const speakerRaw = line.speakerId ?? line.characterId ?? line.speaker ?? line.character;
      const emotion = EMOTIONS.includes(line.emotion as Emotion) ? (line.emotion as Emotion) : 'neutral';
      const gesture = GESTURES.includes(line.gesture as Gesture) ? (line.gesture as Gesture) : 'none';
      return {
        id: makeId('line'),
        speakerId: resolveSpeaker(speakerRaw, input.characters),
        text: line.text.replace(/\s+/g, ' ').trim(),
        emotion,
        gesture,
      };
    });
    return {
      id: makeId('scene'),
      summary: (scene.summary ?? '').trim() || lines[0].text.split(/\s+/).slice(0, 6).join(' '),
      background: input.backgroundId,
      lines,
    };
  });

  const draft: StoryScript = {
    title: (parsed.title || titleFromIdea(input.idea)).trim(),
    logline: parsed.logline?.trim(),
    scenes,
    source: 'idea',
  };
  const clean = sanitizeScript(draft, input.characters, input.backgroundId);
  if (!clean.scenes.length) throw new Error('AI returned no usable lines.');

  const check = moderateScript(clean.title, [
    ...(clean.logline ? [clean.logline] : []),
    ...clean.scenes.flatMap((s) => s.lines.map((l) => l.text)),
  ]);
  if (!check.ok) throw new BlockedOutputError(check.message ?? 'AI draft was not suitable.');

  const trimmed = trimScriptToBudget(clean, input.duration);
  const notes: string[] = [];
  if (trimmed.trimmed) notes.push('I trimmed a few lines so the story fits the video length.');
  if (!check.ok) notes.push('');
  return {
    script: { ...trimmed.script, source: 'idea' },
    engine: 'ai',
    note: notes.filter(Boolean).join(' ') || undefined,
    trimmed: trimmed.trimmed,
  };
}

export async function generateScript(input: GenerateScriptInput): Promise<ScriptResponse> {
  const idea = input.idea.replace(/\s+/g, ' ').trim();
  if (!idea) throw new ScriptError('Type a short idea first.', 400);
  if (idea.length > 500) throw new ScriptError('Keep your idea short. Use 500 characters or fewer.', 400);
  if (!input.characters.length) throw new ScriptError('Pick at least one character first.', 400);

  const mod = moderateText(idea);
  if (!mod.ok) throw new ScriptError(mod.message ?? 'That idea is not allowed.', 422, mod.category);

  let fallbackNote: string | undefined;
  if (googleApiKey()) {
    try {
      return await generateWithAI({ ...input, idea });
    } catch (error) {
      if (error instanceof BlockedOutputError) {
        fallbackNote = 'The AI draft was not suitable, so I wrote the story with the built-in story writer instead.';
      } else {
        console.warn(`[script] AI writer failed, using built-in writer: ${(error as Error).message}`);
        fallbackNote = 'The AI writer did not answer, so I wrote the story with the built-in story writer.';
      }
    }
  }

  const script = writeBuiltinScript({ idea, characters: input.characters, duration: input.duration, backgroundId: input.backgroundId });
  return { script, engine: 'builtin', note: fallbackNote };
}
