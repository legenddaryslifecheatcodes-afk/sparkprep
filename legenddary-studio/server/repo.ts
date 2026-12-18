// Data access helpers. All SQL for the app lives in this file.
import { randomUUID } from 'node:crypto';
import { rmSync } from 'node:fs';
import path from 'node:path';
import { MEDIA_DIR, TMP_DIR } from './config.js';
import { all, get, run } from './db.js';
import { makeCharacter, starterCharacters } from '../shared/characterOptions.js';
import type {
  AspectRatio,
  BackgroundId,
  Character,
  CharacterTraits,
  MusicId,
  StoryScript,
  User,
  VideoDuration,
  VideoRecord,
  VideoSettings,
  VoiceProfile,
} from '../shared/types.js';

export function nowIso(): string {
  return new Date().toISOString();
}

export function newId(prefix: string): string {
  return `${prefix}_${randomUUID()}`;
}

// ---------------------------------------------------------------------------
// Users & sessions
// ---------------------------------------------------------------------------

export interface UserRow {
  id: string;
  name: string;
  email: string;
  password_hash: string;
  is_demo: number;
  created_at: string;
}

export function toPublicUser(row: UserRow): User {
  return { id: row.id, name: row.name, email: row.email, createdAt: row.created_at, isDemo: Boolean(row.is_demo) };
}

export function findUserByEmail(email: string): UserRow | undefined {
  return get<UserRow>('SELECT * FROM users WHERE email = ?', email.trim().toLowerCase());
}

export function findUserById(id: string): UserRow | undefined {
  return get<UserRow>('SELECT * FROM users WHERE id = ?', id);
}

export function insertUser(input: { id: string; name: string; email: string; passwordHash: string; isDemo?: boolean }): UserRow {
  const createdAt = nowIso();
  const isDemo = input.isDemo ? 1 : 0;
  run(
    'INSERT INTO users (id, name, email, password_hash, is_demo, created_at) VALUES (?, ?, ?, ?, ?, ?)',
    input.id,
    input.name,
    input.email.trim().toLowerCase(),
    input.passwordHash,
    isDemo,
    createdAt,
  );
  return {
    id: input.id,
    name: input.name,
    email: input.email.trim().toLowerCase(),
    password_hash: input.passwordHash,
    is_demo: isDemo,
    created_at: createdAt,
  };
}

export function insertSession(tokenHash: string, userId: string, expiresAt: string): void {
  run('INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)', tokenHash, userId, nowIso(), expiresAt);
}

export function findUserBySession(tokenHash: string): UserRow | undefined {
  const now = nowIso();
  run('DELETE FROM sessions WHERE expires_at <= ?', now);
  return get<UserRow>(
    `SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ? AND s.expires_at > ?`,
    tokenHash,
    now,
  );
}

export function deleteSession(tokenHash: string): void {
  run('DELETE FROM sessions WHERE token_hash = ?', tokenHash);
}

const LEGACY_DEMO_EMAIL = 'demo@legenddary.studio';
const DEMO_TTL_HOURS = 24;
const MAX_DEMO_ACCOUNTS = 100;

function removeDirInside(root: string, name: string): void {
  const base = path.resolve(root);
  const dir = path.resolve(base, name);
  if (!dir.startsWith(base + path.sep)) return;
  try {
    rmSync(dir, { recursive: true, force: true });
  } catch {
    // The database row is still removed if a folder is already gone.
  }
}

function removeUserFiles(userId: string): void {
  removeDirInside(MEDIA_DIR, userId);
  const videos = all<{ id: string }>('SELECT id FROM videos WHERE user_id = ?', userId);
  for (const video of videos) removeDirInside(TMP_DIR, video.id);
}

/**
 * Removes old private demo accounts and the old shared demo account. Each demo
 * account owns its characters, videos and files, so deleting the user row
 * (which cascades) and its folders leaves nothing behind.
 *
 * Active renders are kept unless `includeActive` is true (used on startup,
 * before any worker runs), so cleanup never removes files a worker is writing.
 */
export function cleanupDemoAccounts(includeActive = false): number {
  const cutoff = new Date(Date.now() - DEMO_TTL_HOURS * 60 * 60 * 1000).toISOString();
  const rows = all<{ id: string; email: string; created_at: string; has_active: number }>(
    `SELECT u.id, u.email, u.created_at,
            EXISTS(
              SELECT 1 FROM videos v
              WHERE v.user_id = u.id AND v.status IN ('queued', 'processing')
            ) AS has_active
     FROM users u
     WHERE u.is_demo = 1 OR u.email = ?
     ORDER BY u.created_at DESC`,
    LEGACY_DEMO_EMAIL,
  );
  const ids = new Set<string>();
  let kept = 0;
  for (const row of rows) {
    if (row.email === LEGACY_DEMO_EMAIL) {
      ids.add(row.id);
      continue;
    }
    const expired = row.created_at <= cutoff;
    if (row.has_active && !(includeActive && expired)) {
      kept += 1;
      continue;
    }
    if (expired) {
      ids.add(row.id);
      continue;
    }
    kept += 1;
    if (kept > MAX_DEMO_ACCOUNTS) ids.add(row.id);
  }
  for (const id of ids) {
    removeUserFiles(id);
    run('DELETE FROM users WHERE id = ?', id);
  }
  return ids.size;
}

// ---------------------------------------------------------------------------
// Characters
// ---------------------------------------------------------------------------

interface CharacterRow {
  id: string;
  user_id: string;
  name: string;
  traits_json: string;
  voice_json: string;
  created_at: string;
  updated_at: string;
}

function parseJson<T>(text: string, fallback: T): T {
  try {
    return JSON.parse(text) as T;
  } catch {
    return fallback;
  }
}

function rowToCharacter(row: CharacterRow): Character {
  return makeCharacter({
    id: row.id,
    name: row.name,
    traits: parseJson<CharacterTraits | undefined>(row.traits_json, undefined) as CharacterTraits,
    voice: parseJson<VoiceProfile | undefined>(row.voice_json, undefined),
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  });
}

export function listCharacters(userId: string): Character[] {
  const rows = all<CharacterRow>('SELECT * FROM characters WHERE user_id = ? ORDER BY created_at ASC', userId);
  return rows.map(rowToCharacter);
}

export function getCharacter(userId: string, id: string): Character | undefined {
  const row = get<CharacterRow>('SELECT * FROM characters WHERE user_id = ? AND id = ?', userId, id);
  return row ? rowToCharacter(row) : undefined;
}

export function countCharacters(userId: string): number {
  const row = get<{ c: number }>('SELECT COUNT(*) AS c FROM characters WHERE user_id = ?', userId);
  return row?.c ?? 0;
}

export function insertCharacter(
  userId: string,
  data: { name: string; traits: CharacterTraits; voice: VoiceProfile },
  fixedId?: string,
): Character {
  const id = fixedId ?? newId('char');
  const now = nowIso();
  run(
    'INSERT INTO characters (id, user_id, name, traits_json, voice_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
    id,
    userId,
    data.name,
    JSON.stringify(data.traits),
    JSON.stringify(data.voice),
    now,
    now,
  );
  return makeCharacter({ id, name: data.name, traits: data.traits, voice: data.voice, createdAt: now, updatedAt: now });
}

export function updateCharacterRow(
  userId: string,
  id: string,
  data: { name: string; traits: CharacterTraits; voice: VoiceProfile },
): Character | undefined {
  const existing = getCharacter(userId, id);
  if (!existing) return undefined;
  const now = nowIso();
  run(
    'UPDATE characters SET name = ?, traits_json = ?, voice_json = ?, updated_at = ? WHERE id = ? AND user_id = ?',
    data.name,
    JSON.stringify(data.traits),
    JSON.stringify(data.voice),
    now,
    id,
    userId,
  );
  return makeCharacter({ id, name: data.name, traits: data.traits, voice: data.voice, createdAt: existing.createdAt, updatedAt: now });
}

export function deleteCharacterRow(userId: string, id: string): boolean {
  const result = run('DELETE FROM characters WHERE id = ? AND user_id = ?', id, userId);
  return Number(result.changes) > 0;
}

/** Adds the two starter characters to a new account. Each user gets own row ids. */
export function seedStarterCharacters(userId: string): Character[] {
  return starterCharacters().map((starter) =>
    insertCharacter(userId, { name: starter.name, traits: starter.traits, voice: starter.voice }),
  );
}

// ---------------------------------------------------------------------------
// Videos & jobs
// ---------------------------------------------------------------------------

export interface VideoRow {
  id: string;
  user_id: string;
  title: string;
  status: 'queued' | 'processing' | 'done' | 'failed';
  progress: number;
  stage: string;
  error: string | null;
  aspect: AspectRatio;
  duration: VideoDuration;
  background_id: BackgroundId;
  music_id: MusicId;
  captions: number;
  script_json: string;
  characters_json: string;
  file_path: string | null;
  file_bytes: number | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface JobRow {
  id: string;
  video_id: string;
  status: 'queued' | 'processing' | 'done' | 'failed';
  progress: number;
  stage: string;
  error: string | null;
  attempts: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export function rowToVideoRecord(row: VideoRow): VideoRecord {
  return {
    id: row.id,
    title: row.title,
    status: row.status,
    progress: row.progress,
    stage: row.stage,
    aspect: row.aspect,
    duration: row.duration,
    backgroundId: row.background_id,
    musicId: row.music_id,
    captions: Boolean(row.captions),
    script: parseJson<StoryScript>(row.script_json, { title: row.title, scenes: [], source: 'manual' }),
    characters: parseJson<Character[]>(row.characters_json, []),
    error: row.error,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
    completedAt: row.completed_at,
    fileBytes: row.file_bytes ?? null,
    hasFile: Boolean(row.file_path),
  };
}

export function countActiveVideos(userId: string): number {
  const row = get<{ c: number }>(
    "SELECT COUNT(*) AS c FROM videos WHERE user_id = ? AND status IN ('queued', 'processing')",
    userId,
  );
  return row?.c ?? 0;
}

export function insertVideo(
  userId: string,
  input: { title: string; script: StoryScript; characters: Character[]; settings: VideoSettings },
): VideoRecord {
  const id = newId('vid');
  const now = nowIso();
  run(
    `INSERT INTO videos (id, user_id, title, status, progress, stage, aspect, duration, background_id, music_id, captions,
       script_json, characters_json, created_at, updated_at)
     VALUES (?, ?, ?, 'queued', 0, 'Waiting in line', ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
    id,
    userId,
    input.title,
    input.settings.aspect,
    input.settings.duration,
    input.settings.backgroundId,
    input.settings.musicId,
    input.settings.captions ? 1 : 0,
    JSON.stringify(input.script),
    JSON.stringify(input.characters),
    now,
    now,
  );
  run(
    "INSERT INTO jobs (id, video_id, status, progress, stage, attempts, created_at) VALUES (?, ?, 'queued', 0, 'Waiting in line', 0, ?)",
    newId('job'),
    id,
    now,
  );
  const row = get<VideoRow>('SELECT * FROM videos WHERE id = ?', id)!;
  return rowToVideoRecord(row);
}

export function listVideos(userId: string): VideoRecord[] {
  const rows = all<VideoRow>('SELECT * FROM videos WHERE user_id = ? ORDER BY created_at DESC', userId);
  return rows.map(rowToVideoRecord);
}

export function getVideoRow(userId: string, id: string): VideoRow | undefined {
  return get<VideoRow>('SELECT * FROM videos WHERE user_id = ? AND id = ?', userId, id);
}

export function getVideoById(id: string): VideoRow | undefined {
  return get<VideoRow>('SELECT * FROM videos WHERE id = ?', id);
}

export function deleteVideoCascade(userId: string, id: string): VideoRow | undefined {
  const row = getVideoRow(userId, id);
  if (!row) return undefined;
  run('DELETE FROM videos WHERE id = ? AND user_id = ?', id, userId);
  return row;
}

export function resetVideoForRetry(userId: string, id: string): VideoRow | undefined {
  const row = getVideoRow(userId, id);
  if (!row) return undefined;
  const now = nowIso();
  run('DELETE FROM jobs WHERE video_id = ?', id);
  run(
    "INSERT INTO jobs (id, video_id, status, progress, stage, attempts, created_at) VALUES (?, ?, 'queued', 0, 'Waiting in line', 0, ?)",
    newId('job'),
    id,
    now,
  );
  run(
    "UPDATE videos SET status = 'queued', progress = 0, stage = 'Waiting in line', error = NULL, completed_at = NULL, updated_at = ? WHERE id = ? AND user_id = ?",
    now,
    id,
    userId,
  );
  return getVideoRow(userId, id);
}

/** Puts jobs interrupted by a server restart back in the queue. */
export function recoverInterruptedJobs(): void {
  const now = nowIso();
  run("UPDATE jobs SET status = 'queued', progress = 0, stage = 'Waiting in line', error = NULL WHERE status = 'processing'");
  run(
    "UPDATE videos SET status = 'queued', progress = 0, stage = 'Waiting in line', error = NULL, updated_at = ? WHERE status = 'processing'",
    now,
  );
}

export function claimNextJob(): { job: JobRow; video: VideoRow } | undefined {
  const job = get<JobRow>("SELECT * FROM jobs WHERE status = 'queued' ORDER BY created_at ASC LIMIT 1");
  if (!job) return undefined;
  const video = getVideoById(job.video_id);
  if (!video) {
    run("UPDATE jobs SET status = 'failed', error = 'Video was removed.', finished_at = ? WHERE id = ?", nowIso(), job.id);
    return undefined;
  }
  const now = nowIso();
  run("UPDATE jobs SET status = 'processing', attempts = attempts + 1, started_at = ?, stage = 'Starting' WHERE id = ?", now, job.id);
  run("UPDATE videos SET status = 'processing', updated_at = ? WHERE id = ?", now, video.id);
  return { job, video };
}

export function updateJobProgress(videoId: string, progress: number, stage: string): void {
  const p = Math.max(0, Math.min(99, Math.round(progress)));
  const now = nowIso();
  run("UPDATE jobs SET progress = ?, stage = ? WHERE video_id = ? AND status = 'processing'", p, stage, videoId);
  run('UPDATE videos SET progress = ?, stage = ?, updated_at = ? WHERE id = ?', p, stage, now, videoId);
}

export function finishJob(videoId: string, filePath: string, fileBytes: number): void {
  const now = nowIso();
  run(
    "UPDATE jobs SET status = 'done', progress = 100, stage = 'Ready!', error = NULL, finished_at = ? WHERE video_id = ?",
    now,
    videoId,
  );
  run(
    "UPDATE videos SET status = 'done', progress = 100, stage = 'Ready!', error = NULL, file_path = ?, file_bytes = ?, completed_at = ?, updated_at = ? WHERE id = ?",
    filePath,
    fileBytes,
    now,
    now,
    videoId,
  );
}

export function failJob(videoId: string, message: string): void {
  const now = nowIso();
  run(
    "UPDATE jobs SET status = 'failed', stage = 'Could not finish', error = ?, finished_at = ? WHERE video_id = ?",
    message,
    now,
    videoId,
  );
  run(
    "UPDATE videos SET status = 'failed', stage = 'Could not finish', error = ?, updated_at = ? WHERE id = ?",
    message,
    now,
    videoId,
  );
}
