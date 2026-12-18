import test, { after, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import type { Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { tmpdir } from 'node:os';
import path from 'node:path';
import express from 'express';
import { starterCharacters } from '../shared/characterOptions.js';
import type { StoryScript, VideoSettings } from '../shared/types.js';

// Point the server modules at a throwaway database before importing them.
const dataDir = mkdtempSync(path.join(tmpdir(), 'legenddary-demo-test-'));
process.env.DATA_DIR = dataDir;
delete process.env.DEEPGRAM_API_KEY;
delete process.env.GOOGLE_GENERATIVE_AI_API_KEY;
delete process.env.GOOGLE_API_KEY;

const { db, run } = await import('../server/db.js');
const repo = await import('../server/repo.js');
const { MEDIA_DIR, TMP_DIR } = await import('../server/config.js');
const { attachUser } = await import('../server/services/auth.js');
const authRoutes = (await import('../server/routes/auth.js')).default;
const characterRoutes = (await import('../server/routes/characters.js')).default;
const videoRoutes = (await import('../server/routes/videos.js')).default;

const app = express();
app.use(express.json());
app.use(attachUser);
app.use('/api/auth', authRoutes);
app.use('/api/characters', characterRoutes);
app.use('/api/videos', videoRoutes);

const server = await new Promise<Server>((resolve) => {
  const started = app.listen(0, '127.0.0.1', () => resolve(started));
});
const base = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;

function jar() {
  let cookie = '';
  return {
    async req(pathname: string, opts: { method?: string; body?: unknown } = {}) {
      const headers: Record<string, string> = {};
      if (opts.body !== undefined) headers['Content-Type'] = 'application/json';
      if (cookie) headers.Cookie = cookie;
      const res = await fetch(base + pathname, {
        method: opts.method ?? 'GET',
        headers,
        body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
      });
      const setCookie = res.headers.get('set-cookie');
      if (setCookie) cookie = setCookie.split(';')[0];
      const text = await res.text();
      let data: any = null;
      try {
        data = text ? JSON.parse(text) : null;
      } catch {
        data = text;
      }
      return { status: res.status, data };
    },
  };
}

function videoInput(charId: string, title: string) {
  return {
    title,
    script: { title, scenes: [{ lines: [{ speakerId: charId, text: 'Hello from the demo!' }] }] },
    characterIds: [charId],
    settings: { aspect: '16:9', duration: 15, backgroundId: 'city', musicId: 'none', captions: true },
  };
}

function createVideoFor(userId: string, charId: string, title: string) {
  const script: StoryScript = {
    title,
    source: 'manual',
    scenes: [
      {
        id: 'scene_1',
        summary: 'Test scene',
        lines: [{ id: 'line_1', speakerId: charId, text: 'Hello from the demo!', emotion: 'happy', gesture: 'none' }],
      },
    ],
  };
  const settings: VideoSettings = { aspect: '16:9', duration: 15, backgroundId: 'city', musicId: 'none', captions: true };
  const character = { ...starterCharacters()[0], id: charId };
  return repo.insertVideo(userId, { title, script, characters: [character], settings });
}

function makeDir(dir: string, file = 'file.txt'): void {
  mkdirSync(dir, { recursive: true });
  writeFileSync(path.join(dir, file), 'x');
}

beforeEach(() => {
  db.exec('DELETE FROM users');
  rmSync(MEDIA_DIR, { recursive: true, force: true });
  rmSync(TMP_DIR, { recursive: true, force: true });
  mkdirSync(MEDIA_DIR, { recursive: true });
  mkdirSync(TMP_DIR, { recursive: true });
});

after(async () => {
  await new Promise<void>((resolve) => {
    server.close(() => resolve());
    server.closeAllConnections?.();
  });
  db.close();
  rmSync(dataDir, { recursive: true, force: true });
});

test('each visitor gets a private demo with isolated characters and videos', async () => {
  const A = jar();
  const B = jar();

  const aDemo = await A.req('/api/auth/demo', { method: 'POST', body: {} });
  assert.equal(aDemo.status, 200);
  assert.equal(aDemo.data.demo, true);
  assert.equal(aDemo.data.user.isDemo, true);
  assert.match(aDemo.data.user.email, /^demo\+.+@legenddary\.studio$/);

  const bDemo = await B.req('/api/auth/demo', { method: 'POST', body: {} });
  assert.equal(bDemo.status, 200);
  assert.equal(bDemo.data.demo, true);
  assert.notEqual(bDemo.data.user.id, aDemo.data.user.id);
  assert.notEqual(bDemo.data.user.email, aDemo.data.user.email);

  const aChars = await A.req('/api/characters');
  const bChars = await B.req('/api/characters');
  assert.deepEqual(aChars.data.characters.map((c: any) => c.name), ['Maya', 'Taco']);
  assert.deepEqual(bChars.data.characters.map((c: any) => c.name), ['Maya', 'Taco']);

  const starter = aChars.data.characters[0];
  const created = await A.req('/api/characters', {
    method: 'POST',
    body: { name: 'A Only', traits: starter.traits, voice: starter.voice },
  });
  assert.equal(created.status, 201);
  const charA = created.data.character;

  const bCharsAfter = await B.req('/api/characters');
  assert.equal(bCharsAfter.data.characters.length, 2);
  assert.equal(bCharsAfter.data.characters.some((c: any) => c.name === 'A Only'), false);
  assert.equal(
    (await B.req(`/api/characters/${charA.id}`, {
      method: 'PUT',
      body: { name: 'Hacked', traits: charA.traits, voice: charA.voice },
    })).status,
    404,
  );
  assert.equal((await B.req(`/api/characters/${charA.id}`, { method: 'DELETE' })).status, 404);
  const steal = await B.req('/api/videos', { method: 'POST', body: videoInput(charA.id, 'Steal') });
  assert.equal(steal.status, 400);
  assert.match(steal.data.error, /could not be found/i);

  const video = createVideoFor(aDemo.data.user.id, charA.id, 'A Private Video');
  const relativePath = path.join(aDemo.data.user.id, `${video.id}.mp4`);
  const filePath = path.join(MEDIA_DIR, relativePath);
  mkdirSync(path.dirname(filePath), { recursive: true });
  writeFileSync(filePath, 'fake video');
  repo.finishJob(video.id, relativePath, 10);

  assert.equal((await A.req(`/api/videos/${video.id}`)).status, 200);
  assert.equal((await B.req(`/api/videos/${video.id}`)).status, 404);
  assert.equal((await B.req(`/api/videos/${video.id}/file`)).status, 404);
  assert.equal((await B.req(`/api/videos/${video.id}`, { method: 'DELETE' })).status, 404);
  assert.equal((await A.req(`/api/videos/${video.id}/file`)).status, 200);
  assert.equal((await A.req(`/api/videos/${video.id}`, { method: 'DELETE' })).status, 204);
  assert.equal((await B.req('/api/videos')).data.videos.length, 0);
});

test('active demo session is reused and an expired session gets a fresh demo', async () => {
  const A = jar();
  const first = await A.req('/api/auth/demo', { method: 'POST', body: {} });
  const oldId = first.data.user.id;
  const chars = await A.req('/api/characters');
  const starter = chars.data.characters[0];
  const created = await A.req('/api/characters', {
    method: 'POST',
    body: { name: 'Keep Me', traits: starter.traits, voice: starter.voice },
  });
  const char = created.data.character;
  const video = createVideoFor(oldId, char.id, 'Old Video');
  repo.failJob(video.id, 'test');

  const oldMedia = path.join(MEDIA_DIR, oldId);
  const oldTmp = path.join(TMP_DIR, video.id);
  makeDir(oldMedia, 'old.mp4');
  makeDir(oldTmp, 'old.wav');

  const reused = await A.req('/api/auth/demo', { method: 'POST', body: {} });
  assert.equal(reused.data.user.id, oldId);
  assert.equal((await A.req('/api/characters')).data.characters.length, 3);

  run('UPDATE users SET created_at = ? WHERE id = ?', new Date(Date.now() - 25 * 3600 * 1000).toISOString(), oldId);
  const fresh = await A.req('/api/auth/demo', { method: 'POST', body: {} });
  assert.equal(fresh.status, 200);
  assert.equal(fresh.data.demo, true);
  assert.notEqual(fresh.data.user.id, oldId);

  const freshChars = await A.req('/api/characters');
  assert.equal(freshChars.data.characters.length, 2);
  assert.equal(freshChars.data.characters.some((c: any) => c.name === 'Keep Me'), false);
  assert.equal(existsSync(oldMedia), false);
  assert.equal(existsSync(oldTmp), false);
  assert.equal(repo.findUserById(oldId), undefined);
  assert.equal((await A.req('/api/auth/me')).data.user.id, fresh.data.user.id);
});

test('runtime cleanup keeps active renders and removes expired idle demos', async () => {
  const C = jar();
  const cDemo = await C.req('/api/auth/demo', { method: 'POST', body: {} });
  const cId = cDemo.data.user.id;
  const cChars = await C.req('/api/characters');
  const video = createVideoFor(cId, cChars.data.characters[0].id, 'Active Render');

  const mediaDir = path.join(MEDIA_DIR, cId);
  const tmpDir = path.join(TMP_DIR, video.id);
  makeDir(mediaDir, 'part.mp4');
  makeDir(tmpDir, 'part.wav');
  run('UPDATE users SET created_at = ? WHERE id = ?', new Date(Date.now() - 25 * 3600 * 1000).toISOString(), cId);

  const D = jar();
  const dDemo = await D.req('/api/auth/demo', { method: 'POST', body: {} });
  assert.equal(dDemo.status, 200);
  assert.ok(repo.findUserById(cId), 'expired demo with an active render is kept');
  assert.equal((await C.req(`/api/videos/${video.id}`)).status, 200);

  repo.failJob(video.id, 'test');
  const E = jar();
  const eDemo = await E.req('/api/auth/demo', { method: 'POST', body: {} });
  assert.equal(eDemo.status, 200);
  assert.equal(repo.findUserById(cId), undefined);
  assert.equal(existsSync(mediaDir), false);
  assert.equal(existsSync(tmpDir), false);
  assert.equal((await C.req('/api/auth/me')).data.user, null);
  assert.ok(repo.findUserById(dDemo.data.user.id));
  assert.ok(repo.findUserById(eDemo.data.user.id));
});

test('startup cleanup removes the old shared demo and expired demos, even with active renders', () => {
  const old = new Date(Date.now() - 25 * 3600 * 1000).toISOString();
  const legacy = repo.insertUser({
    id: 'user_legacy',
    name: 'Demo Explorer',
    email: 'demo@legenddary.studio',
    passwordHash: 'x',
  });
  const expired = repo.insertUser({
    id: 'user_expired',
    name: 'Demo Explorer',
    email: 'demo+expired@legenddary.studio',
    passwordHash: 'x',
    isDemo: true,
  });
  const recent = repo.insertUser({
    id: 'user_recent',
    name: 'Demo Explorer',
    email: 'demo+recent@legenddary.studio',
    passwordHash: 'x',
    isDemo: true,
  });
  run('UPDATE users SET created_at = ? WHERE id = ?', old, expired.id);

  const legacyVideo = createVideoFor(legacy.id, 'char_legacy', 'Legacy');
  const expiredVideo = createVideoFor(expired.id, 'char_expired', 'Expired');
  const legacyMedia = path.join(MEDIA_DIR, legacy.id);
  const legacyTmp = path.join(TMP_DIR, legacyVideo.id);
  const expiredMedia = path.join(MEDIA_DIR, expired.id);
  const expiredTmp = path.join(TMP_DIR, expiredVideo.id);
  const recentMedia = path.join(MEDIA_DIR, recent.id);
  makeDir(legacyMedia, 'old.mp4');
  makeDir(legacyTmp, 'old.wav');
  makeDir(expiredMedia, 'old.mp4');
  makeDir(expiredTmp, 'old.wav');
  makeDir(recentMedia, 'keep.mp4');

  const removed = repo.cleanupDemoAccounts(true);
  assert.equal(removed, 2);
  assert.equal(repo.findUserById(legacy.id), undefined);
  assert.equal(repo.findUserById(expired.id), undefined);
  assert.ok(repo.findUserById(recent.id));
  assert.equal(existsSync(legacyMedia), false);
  assert.equal(existsSync(legacyTmp), false);
  assert.equal(existsSync(expiredMedia), false);
  assert.equal(existsSync(expiredTmp), false);
  assert.equal(existsSync(recentMedia), true);
});

test('cleanup caps idle demo accounts at 100 and keeps the newest and active renders', () => {
  for (let i = 0; i < 102; i++) {
    const row = repo.insertUser({
      id: `user_cap_${i}`,
      name: 'Demo Explorer',
      email: `demo+cap${i}@legenddary.studio`,
      passwordHash: 'x',
      isDemo: true,
    });
    run('UPDATE users SET created_at = ? WHERE id = ?', new Date(Date.now() - i * 1000).toISOString(), row.id);
  }
  createVideoFor('user_cap_101', 'char_cap', 'Cap Active');

  const removed = repo.cleanupDemoAccounts();
  assert.equal(removed, 1);
  assert.equal(repo.findUserById('user_cap_100'), undefined);
  assert.ok(repo.findUserById('user_cap_101'), 'active render is kept even at the cap');
  assert.ok(repo.findUserById('user_cap_0'));
  const count = db.prepare('SELECT COUNT(*) AS c FROM users WHERE is_demo = 1').get() as { c: number };
  assert.equal(count.c, 101);
});

test('the demo endpoint never replaces a signed-in real account', async () => {
  const R = jar();
  const reg = await R.req('/api/auth/register', {
    method: 'POST',
    body: { name: 'Real User', email: 'real@example.com', password: 'Password123!' },
  });
  assert.equal(reg.status, 201);
  const realId = reg.data.user.id;

  const demo = await R.req('/api/auth/demo', { method: 'POST', body: {} });
  assert.equal(demo.status, 200);
  assert.equal(demo.data.demo, false);
  assert.equal(demo.data.user.id, realId);
  assert.equal(demo.data.user.isDemo, false);
  assert.equal((await R.req('/api/auth/me')).data.user.id, realId);
  assert.equal((await R.req('/api/characters')).data.characters.length, 2);
});
