import { Router } from 'express';
import { z } from 'zod';
import type { Character, MusicId, StoryScript, VideoDuration } from '../../shared/types.js';
import { MAX_CHARACTERS_PER_STORY, voicePitchFactor } from '../../shared/characterOptions.js';
import { moderateText } from '../../shared/moderation.js';
import { sanitizeScript } from '../../shared/story.js';
import { pitchShiftWav } from '../audio/ffmpeg.js';
import { synthesizeVoiceWav } from '../audio/voice.js';
import { parseWavInfo } from '../audio/wav.js';
import * as repo from '../repo.js';
import { requireAuth } from '../services/auth.js';
import { hasDeepgramKey } from '../services/flags.js';
import { buildPreviewTrack } from '../services/previewTrack.js';

const router = Router();
router.use(requireAuth);

const oneOf = <T extends string>(values: readonly T[]) =>
  z.string().refine((v): v is T => (values as readonly string[]).includes(v), { message: 'Pick a valid voice option.' });

const previewSchema = z.object({
  age: oneOf(['child', 'teen', 'adult', 'senior'] as const),
  gender: oneOf(['feminine', 'masculine', 'neutral'] as const),
  accent: oneOf(['american', 'british', 'australian', 'irish', 'indian'] as const),
  tone: oneOf(['bright', 'warm', 'calm', 'bold', 'silly', 'mysterious'] as const),
  name: z.string().trim().max(40).optional(),
  text: z.string().trim().max(240).optional(),
});

router.post('/preview', async (req, res) => {
  const parsed = previewSchema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ error: parsed.error.issues[0]?.message || 'Pick a valid voice.' });
    return;
  }
  const voice = {
    age: parsed.data.age,
    gender: parsed.data.gender,
    accent: parsed.data.accent,
    tone: parsed.data.tone,
  };
  const cleanName = (parsed.data.name || 'your new character').replace(/[^\p{L}\p{N} '\-]/gu, '').trim() || 'your new character';
  const text = parsed.data.text || `Hi! I am ${cleanName}. Ready for a cartoon adventure?`;
  const mod = moderateText(text);
  if (!mod.ok) {
    res.status(422).json({ error: mod.message, category: mod.category });
    return;
  }
  try {
    const result = await synthesizeVoiceWav(text, voice);
    let buffer = result.buffer;
    if (result.provider === 'deepgram') {
      try {
        const info = parseWavInfo(buffer);
        buffer = await pitchShiftWav(buffer, info.sampleRate, voicePitchFactor(voice));
      } catch (error) {
        console.warn('[voice] Pitch shift for preview failed, sending the raw voice:', (error as Error).message);
      }
    }
    res.setHeader('Content-Type', 'audio/wav');
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('X-Voice-Provider', result.provider);
    res.send(buffer);
  } catch (error) {
    console.error('[voice] preview failed:', error);
    res.status(500).json({ error: 'I could not make a voice preview right now. Please try again.' });
  }
});

router.get('/status', (_req, res) => {
  res.json({ naturalVoices: hasDeepgramKey() });
});

const trackSchema = z.object({
  script: z.object({
    title: z.string().max(200).optional(),
    source: z.enum(['idea', 'paste', 'manual']).optional(),
    scenes: z
      .array(
        z.object({
          summary: z.string().max(300).optional(),
          lines: z
            .array(
              z.object({
                id: z.string().max(80).optional(),
                speakerId: z.string().min(1).max(80),
                text: z.string().min(1).max(600),
                emotion: z.string().max(30).optional(),
                gesture: z.string().max(30).optional(),
              }),
            )
            .min(1)
            .max(40),
        }),
      )
      .min(1)
      .max(20),
  }),
  characterIds: z.array(z.string().min(1)).min(1).max(MAX_CHARACTERS_PER_STORY),
  duration: z.union([z.literal(15), z.literal(30), z.literal(60), z.literal(90)]),
  musicId: z.enum(['upbeat', 'playful', 'adventure', 'lofi', 'none']),
});

/** Makes the soundtrack for the live Studio preview: real voices plus music. */
router.post('/preview-track', async (req, res) => {
  const parsed = trackSchema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ error: parsed.error.issues[0]?.message || 'Please check the story and try again.' });
    return;
  }
  const characters: Character[] = [];
  for (const id of [...new Set(parsed.data.characterIds)]) {
    const character = repo.getCharacter(req.user!.id, id);
    if (!character) {
      res.status(400).json({ error: 'One of the selected characters could not be found. Pick your characters again.' });
      return;
    }
    characters.push(character);
  }
  const script = sanitizeScript(parsed.data.script as unknown as StoryScript, characters, 'city');
  if (!script.scenes.length) {
    res.status(400).json({ error: 'Add a line of dialogue first to hear the preview.' });
    return;
  }
  try {
    const track = await buildPreviewTrack({
      script,
      characters,
      duration: parsed.data.duration as VideoDuration,
      musicId: parsed.data.musicId as MusicId,
    });
    res.setHeader('Content-Type', 'audio/wav');
    res.setHeader('Cache-Control', 'no-store');
    res.send(track);
  } catch (error) {
    console.error('[voice] preview track failed:', error);
    res.status(500).json({ error: 'I could not make the preview sound right now. Please try again.' });
  }
});

export default router;
