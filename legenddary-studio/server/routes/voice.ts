import { Router } from 'express';
import { z } from 'zod';
import { voicePitchFactor } from '../../shared/characterOptions.js';
import { moderateText } from '../../shared/moderation.js';
import { pitchShiftWav } from '../audio/ffmpeg.js';
import { synthesizeVoiceWav } from '../audio/voice.js';
import { parseWavInfo } from '../audio/wav.js';
import { requireAuth } from '../services/auth.js';
import { hasDeepgramKey } from '../services/flags.js';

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

export default router;
