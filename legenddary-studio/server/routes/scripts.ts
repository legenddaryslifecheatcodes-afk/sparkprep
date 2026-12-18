import { Router } from 'express';
import { z } from 'zod';
import type { BackgroundId, Character, VideoDuration } from '../../shared/types.js';
import { MAX_CHARACTERS_PER_STORY } from '../../shared/characterOptions.js';
import { moderateScript, moderateText } from '../../shared/moderation.js';
import { parsePastedStory } from '../../shared/story.js';
import * as repo from '../repo.js';
import { requireAuth } from '../services/auth.js';
import { generateScript, ScriptError } from '../services/scriptAI.js';

const router = Router();
router.use(requireAuth);

const durationSchema = z.union([z.literal(15), z.literal(30), z.literal(60), z.literal(90)]);
const backgroundSchema = z.enum(['city', 'kitchen', 'jungle', 'beach', 'school']);

const generateSchema = z.object({
  idea: z.string().trim().min(1, 'Type a short idea first.').max(500, 'Keep your idea short. Use 500 characters or fewer.'),
  characterIds: z.array(z.string().min(1)).min(1, 'Pick at least one character first.').max(MAX_CHARACTERS_PER_STORY, 'Pick up to four characters.'),
  duration: durationSchema,
  backgroundId: backgroundSchema,
});

const parseSchema = z.object({
  text: z.string().trim().min(1, 'Paste a story or some dialogue first.').max(12000, 'That story is very long. Paste 12,000 characters or fewer.'),
  characterIds: z.array(z.string().min(1)).min(1, 'Pick at least one character first.').max(MAX_CHARACTERS_PER_STORY, 'Pick up to four characters.'),
  duration: durationSchema,
  backgroundId: backgroundSchema,
});

function firstIssue(error: z.ZodError): string {
  return error.issues[0]?.message || 'Please check your story details and try again.';
}

function loadCharacters(userId: string, ids: string[]): { characters?: Character[]; error?: string } {
  const unique = [...new Set(ids)];
  const characters: Character[] = [];
  for (const id of unique) {
    const character = repo.getCharacter(userId, id);
    if (!character) return { error: 'One of the selected characters could not be found. Pick your characters again.' };
    characters.push(character);
  }
  if (!characters.length) return { error: 'Pick at least one character first.' };
  return { characters };
}

router.post('/generate', async (req, res) => {
  const parsed = generateSchema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ error: firstIssue(parsed.error) });
    return;
  }
  const loaded = loadCharacters(req.user!.id, parsed.data.characterIds);
  if (!loaded.characters) {
    res.status(400).json({ error: loaded.error });
    return;
  }
  try {
    const result = await generateScript({
      idea: parsed.data.idea,
      characters: loaded.characters,
      duration: parsed.data.duration as VideoDuration,
      backgroundId: parsed.data.backgroundId as BackgroundId,
    });
    res.json(result);
  } catch (error) {
    if (error instanceof ScriptError) {
      res.status(error.status).json({ error: error.message, category: error.category });
      return;
    }
    console.error('[scripts] generate failed:', error);
    res.status(500).json({ error: 'I could not write a story right now. Please try again.' });
  }
});

router.post('/parse', (req, res) => {
  const parsed = parseSchema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ error: firstIssue(parsed.error) });
    return;
  }
  const mod = moderateText(parsed.data.text);
  if (!mod.ok) {
    res.status(422).json({ error: mod.message, category: mod.category });
    return;
  }
  const loaded = loadCharacters(req.user!.id, parsed.data.characterIds);
  if (!loaded.characters) {
    res.status(400).json({ error: loaded.error });
    return;
  }
  try {
    const result = parsePastedStory({
      text: parsed.data.text,
      characters: loaded.characters,
      duration: parsed.data.duration as VideoDuration,
      backgroundId: parsed.data.backgroundId as BackgroundId,
    });
    const check = moderateScript(
      result.script.title,
      result.script.scenes.flatMap((s) => s.lines.map((l) => l.text)),
    );
    if (!check.ok) {
      res.status(422).json({ error: check.message, category: check.category });
      return;
    }
    res.json({ script: result.script, engine: 'paste', note: result.note, trimmed: result.trimmed });
  } catch (error) {
    res.status(400).json({ error: (error as Error).message || 'I could not read that story. Check the lines and try again.' });
  }
});

export default router;
