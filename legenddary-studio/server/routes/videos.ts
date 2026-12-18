import { existsSync, rmSync } from 'node:fs';
import path from 'node:path';
import { Router } from 'express';
import { z } from 'zod';
import type { BackgroundId, Character, MusicId, StoryScript, VideoDuration } from '../../shared/types.js';
import { MAX_CHARACTERS_PER_STORY, maxAllowedWords, wordBudget } from '../../shared/characterOptions.js';
import { moderateScript, moderateText } from '../../shared/moderation.js';
import { countScriptWords, sanitizeScript, trimScriptToBudget } from '../../shared/story.js';
import { MEDIA_DIR } from '../config.js';
import * as repo from '../repo.js';
import { requireAuth } from '../services/auth.js';
import { kickQueue } from '../services/renderQueue.js';

const router = Router();
router.use(requireAuth);

const MAX_ACTIVE_RENDERS = 2;

const settingsSchema = z.object({
  aspect: z.enum(['16:9', '9:16']),
  duration: z.union([z.literal(15), z.literal(30), z.literal(60), z.literal(90)]),
  backgroundId: z.enum(['city', 'kitchen', 'jungle', 'beach', 'school']),
  musicId: z.enum(['upbeat', 'playful', 'adventure', 'lofi', 'none']),
  captions: z.boolean(),
});

const scriptSchema = z.object({
  title: z.string().max(200).optional(),
  logline: z.string().max(400).optional(),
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
              text: z.string().max(600),
              emotion: z.string().max(30).optional(),
              gesture: z.string().max(30).optional(),
            }),
          )
          .min(1, 'Each scene needs at least one line.')
          .max(40),
      }),
    )
    .min(1, 'Add at least one scene to your story.')
    .max(20, 'Your story has too many scenes. Keep it under 20.'),
});

const createSchema = z.object({
  title: z.string().trim().max(80, 'Keep the title under 80 characters.').optional().default(''),
  script: scriptSchema,
  characterIds: z
    .array(z.string().min(1))
    .min(1, 'Pick at least one character first.')
    .max(MAX_CHARACTERS_PER_STORY, 'Pick up to four characters.'),
  settings: settingsSchema,
});

function firstIssue(error: z.ZodError): string {
  return error.issues[0]?.message || 'Please check your video details and try again.';
}

function absoluteMediaPath(relativePath: string): string | null {
  const resolved = path.resolve(MEDIA_DIR, relativePath);
  if (!resolved.startsWith(path.resolve(MEDIA_DIR) + path.sep)) return null;
  return resolved;
}

router.get('/', (req, res) => {
  res.json({ videos: repo.listVideos(req.user!.id) });
});

router.post('/', (req, res) => {
  const parsed = createSchema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ error: firstIssue(parsed.error) });
    return;
  }
  const userId = req.user!.id;
  const { settings } = parsed.data;

  // Load the selected characters, keeping the order the user picked.
  const uniqueIds = [...new Set(parsed.data.characterIds)];
  const characters: Character[] = [];
  for (const id of uniqueIds) {
    const character = repo.getCharacter(userId, id);
    if (!character) {
      res.status(400).json({ error: 'One of the selected characters could not be found. Pick your characters again.' });
      return;
    }
    characters.push(character);
  }

  const clean = sanitizeScript(parsed.data.script as unknown as StoryScript, characters, settings.backgroundId);
  if (!clean.scenes.length) {
    res.status(400).json({ error: 'Your story has no lines yet. Add a line of dialogue first.' });
    return;
  }
  for (const scene of clean.scenes) {
    for (const line of scene.lines) {
      if (!characters.some((c) => c.id === line.speakerId)) {
        res.status(400).json({ error: 'Every line needs a character. Pick a speaker for each line.' });
        return;
      }
    }
  }

  const limited = trimScriptToBudget(clean, settings.duration);
  const script: StoryScript = { ...limited.script, source: clean.source };
  const title = (parsed.data.title || script.title || 'My Cartoon Story').replace(/\s+/g, ' ').trim().slice(0, 80);
  script.title = title;

  const check = moderateScript(title, [
    ...(script.logline ? [script.logline] : []),
    ...script.scenes.flatMap((s) => s.lines.map((l) => l.text)),
  ]);
  if (!check.ok) {
    res.status(422).json({ error: check.message, category: check.category });
    return;
  }

  // trimScriptToBudget already trims to the budget, so this only catches unusual input.
  if (countScriptWords(script) > maxAllowedWords(settings.duration)) {
    res.status(400).json({
      error: `This script is a little too long for a ${settings.duration}-second video. Shorten it to about ${wordBudget(settings.duration)} words or fewer, or pick a longer video.`,
    });
    return;
  }

  if (repo.countActiveVideos(userId) >= MAX_ACTIVE_RENDERS) {
    res.status(429).json({ error: 'You already have two videos in progress. Wait for one to finish, then try again.' });
    return;
  }

  const video = repo.insertVideo(userId, {
    title,
    script,
    characters,
    settings: {
      aspect: settings.aspect,
      duration: settings.duration as VideoDuration,
      backgroundId: settings.backgroundId as BackgroundId,
      musicId: settings.musicId as MusicId,
      captions: settings.captions,
    },
  });
  kickQueue();
  res.status(201).json({ video });
});

router.get('/:id', (req, res) => {
  const row = repo.getVideoRow(req.user!.id, req.params.id);
  if (!row) {
    res.status(404).json({ error: 'I could not find that video.' });
    return;
  }
  res.json({ video: repo.rowToVideoRecord(row) });
});

router.get('/:id/file', (req, res) => {
  const row = repo.getVideoRow(req.user!.id, req.params.id);
  if (!row) {
    res.status(404).json({ error: 'I could not find that video.' });
    return;
  }
  if (row.status !== 'done' || !row.file_path) {
    res.status(409).json({ error: 'This video is not ready yet.' });
    return;
  }
  const abs = absoluteMediaPath(row.file_path);
  if (!abs || !existsSync(abs)) {
    res.status(404).json({ error: 'The video file is missing. Try making the video again.' });
    return;
  }
  const safeName =
    (row.title || 'cartoon')
      .replace(/[^a-z0-9-_ ]/gi, '')
      .trim()
      .replace(/\s+/g, '-')
      .slice(0, 60) || 'legenddary-cartoon';
  const download = req.query.download === '1';
  res.setHeader('Content-Type', 'video/mp4');
  res.setHeader('Cache-Control', 'private, max-age=3600');
  res.setHeader('Content-Disposition', `${download ? 'attachment' : 'inline'}; filename="${safeName}.mp4"`);
  res.sendFile(abs, (error) => {
    if (error && !res.headersSent) {
      res.status(500).json({ error: 'I could not send the video file. Please try again.' });
    }
  });
});

router.post('/:id/retry', (req, res) => {
  const userId = req.user!.id;
  const row = repo.getVideoRow(userId, req.params.id);
  if (!row) {
    res.status(404).json({ error: 'I could not find that video.' });
    return;
  }
  if (row.status === 'done') {
    res.status(409).json({ error: 'This video is already ready to watch.' });
    return;
  }
  if (row.status === 'queued' || row.status === 'processing') {
    res.status(409).json({ error: 'This video is already in the works. Give it a moment.' });
    return;
  }
  if (repo.countActiveVideos(userId) >= MAX_ACTIVE_RENDERS) {
    res.status(429).json({ error: 'You already have two videos in progress. Wait for one to finish, then try again.' });
    return;
  }
  const reset = repo.resetVideoForRetry(userId, req.params.id);
  kickQueue();
  res.json({ video: reset ? repo.rowToVideoRecord(reset) : null });
});

router.delete('/:id', (req, res) => {
  const userId = req.user!.id;
  const row = repo.getVideoRow(userId, req.params.id);
  if (!row) {
    res.status(404).json({ error: 'I could not find that video.' });
    return;
  }
  if (row.status === 'queued' || row.status === 'processing') {
    res.status(409).json({ error: 'This video is still rendering. Wait until it finishes, then delete it.' });
    return;
  }
  if (row.file_path) {
    const abs = absoluteMediaPath(row.file_path);
    if (abs && existsSync(abs)) {
      try {
        rmSync(abs, { force: true });
      } catch {
        // The record is still removed even if the file is already gone.
      }
    }
  }
  repo.deleteVideoCascade(userId, req.params.id);
  res.status(204).end();
});

export default router;
