import { Router } from 'express';
import { z } from 'zod';
import type { CharacterTraits, VoiceProfile } from '../../shared/types.js';
import { ALL_TRAIT_VALUES, MAX_NAME_LENGTH } from '../../shared/characterOptions.js';
import { moderateText } from '../../shared/moderation.js';
import * as repo from '../repo.js';
import { requireAuth } from '../services/auth.js';

const router = Router();
router.use(requireAuth);

const MAX_LIBRARY = 60;
const hex = z
  .string()
  .regex(/^#[0-9a-fA-F]{6}$/, 'Pick a valid color.')
  .transform((v) => v.toUpperCase());

const oneOf = <T extends string>(values: readonly T[], message = 'Pick a valid option.') =>
  z.string().refine((v): v is T => (values as readonly string[]).includes(v), { message });

const traitsSchema = z.object({
  species: oneOf(ALL_TRAIT_VALUES.species),
  heritage: oneOf(ALL_TRAIT_VALUES.heritage),
  skinTone: hex,
  hairStyle: oneOf(ALL_TRAIT_VALUES.hairStyle),
  hairTexture: oneOf(ALL_TRAIT_VALUES.hairTexture),
  hairColor: hex,
  bodyType: oneOf(ALL_TRAIT_VALUES.bodyType),
  build: z.number().min(0).max(100),
  height: z.number().min(0).max(100),
  age: z.number().min(8).max(80),
  outfit: oneOf(ALL_TRAIT_VALUES.outfit),
  outfitColor: hex,
  outfitAccent: hex,
  headwear: oneOf(ALL_TRAIT_VALUES.headwear),
});

const voiceSchema = z.object({
  age: oneOf(ALL_TRAIT_VALUES.voiceAge),
  gender: oneOf(ALL_TRAIT_VALUES.voiceGender),
  accent: oneOf(ALL_TRAIT_VALUES.voiceAccent),
  tone: oneOf(ALL_TRAIT_VALUES.voiceTone),
});

const characterSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Give your character a name.')
    .max(MAX_NAME_LENGTH, `Keep the name under ${MAX_NAME_LENGTH} characters.`),
  traits: traitsSchema,
  voice: voiceSchema,
});

function firstIssue(error: z.ZodError): string {
  return error.issues[0]?.message || 'Please check the character details and try again.';
}

function validateBody(body: unknown) {
  const parsed = characterSchema.safeParse(body ?? {});
  if (!parsed.success) return { error: firstIssue(parsed.error) } as const;
  const name = parsed.data.name.replace(/\s+/g, ' ');
  const mod = moderateText(name);
  if (!mod.ok) return { error: mod.message ?? 'Please pick a different name.', category: mod.category } as const;
  return {
    value: {
      name,
      traits: parsed.data.traits as CharacterTraits,
      voice: parsed.data.voice as VoiceProfile,
    },
  } as const;
}

router.get('/', (req, res) => {
  res.json({ characters: repo.listCharacters(req.user!.id) });
});

router.post('/', (req, res) => {
  const result = validateBody(req.body);
  if ('error' in result) {
    res.status(result.category ? 422 : 400).json({ error: result.error, category: result.category });
    return;
  }
  if (repo.countCharacters(req.user!.id) >= MAX_LIBRARY) {
    res.status(400).json({ error: `Your library is full. Delete a character before adding more than ${MAX_LIBRARY}.` });
    return;
  }
  const character = repo.insertCharacter(req.user!.id, result.value);
  res.status(201).json({ character });
});

router.put('/:id', (req, res) => {
  const result = validateBody(req.body);
  if ('error' in result) {
    res.status(result.category ? 422 : 400).json({ error: result.error, category: result.category });
    return;
  }
  const character = repo.updateCharacterRow(req.user!.id, req.params.id, result.value);
  if (!character) {
    res.status(404).json({ error: 'I could not find that character. It may have been deleted.' });
    return;
  }
  res.json({ character });
});

router.delete('/:id', (req, res) => {
  const removed = repo.deleteCharacterRow(req.user!.id, req.params.id);
  if (!removed) {
    res.status(404).json({ error: 'I could not find that character. It may have been deleted.' });
    return;
  }
  res.status(204).end();
});

export default router;
