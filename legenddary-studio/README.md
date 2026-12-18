# Legenddary Studio

**Turn your idea into a cartoon.** Legenddary Studio is a no-skill-needed cartoon animation maker. Pick characters, write or paste a short story, choose a scene, and download a 1080p MP4 with voices, music, captions, a branded intro and a watermark.

The name is always spelled **Legenddary** (one G, two Ds).

---

## What it does

- **Character builder** – humans, animals and fantasy creatures with skin/fur/scale colours, hair, body type, height, build, age, 19 outfits (including cultural outfits), 12 headwear/accessory options and a voice profile (age, sound, accent, tone). Includes **Describe it** (plain-English parser), **Start from a photo** (upload a JPG, PNG or WebP; the app matches the main skin, hair and clothes colours to the cartoon palettes and fills the builder; the photo stays in the browser and is never uploaded or saved), **Surprise me**, a live animated preview and a **voice sample**.
- **Personal library** – each account owns its characters (up to 60). New accounts get two starter characters, **Maya** and **Taco**.
- **Story step** – type one idea and press **Write my story**, or paste a story/dialogue and press **Turn it into scenes**. Every line can be edited: speaker, text, emotion and gesture. Add or remove scenes and lines. Word counter shows if the story fits the chosen length.
- **Story Helper** – uses Google Gemini through the Vercel AI SDK when `GOOGLE_GENERATIVE_AI_API_KEY` is set. Without a key (or if the AI call fails or returns something unsafe), the built-in story writer takes over. It writes original filler stories shaped by your idea, characters and length.
- **Setting & video** – five animated scenes (city, kitchen, jungle, beach, school), lengths 15/30/60/90 seconds, 16:9 (1920×1080) or 9:16 (1080×1920), five music choices (upbeat, playful, adventure, lofi, none), auto captions on/off.
- **Live preview** – a silent canvas preview that uses the **same** cartoon renderer and timeline code as the final MP4. In step 3, **Hear your characters** has a **Hear voice** button for each chosen character that plays a short voice sample (Deepgram Flux when configured, built-in voice otherwise).
- **Render pipeline** – generates voice clips, builds the soundtrack (voices + music) with FFmpeg, draws every frame with the shared Canvas 2D engine, encodes H.264/AAC MP4 at 1080p. Progress is saved so you can leave the page.
- **My videos** – watch, download or delete finished videos; retry failed ones; progress refreshes by itself.
- **Accounts** – register, sign in, sign out, and a private demo account for each visitor. Each demo has its own characters, videos and media folder, and is removed after about 24 hours. Passwords are salted and hashed with scrypt; sessions use an httpOnly cookie.
- **Safety** – moderation runs on character names, ideas, pasted stories, generated drafts, final titles/scripts and voice preview text. Real-person impersonation, sexual content (especially involving minors), hate, self-harm, dangerous illegal instructions and graphic violence are refused with a clear message.
- **Respectful representation** – heritage is self-described and never locks hair, clothes, jobs or personality. Body types, ages and skin tones are varied and selectable by the user. Heritage defaults only pre-fill a skin tone.

### Works without API keys

The app is fully usable with no third-party keys. With keys, it gets better:

| Add-on | Environment variable | When missing |
| --- | --- | --- |
| AI story writer | `GOOGLE_GENERATIVE_AI_API_KEY` (or `GOOGLE_API_KEY`) | Built-in story writer |
| Natural voices | `DEEPGRAM_API_KEY` | Built-in cartoon voices (synthesized formant "babble") |

Both add-ons automatically fall back to the built-in option on any error, so a render never fails because of a missing or broken key.

---

## Quick start (local)

Requirements: **Node.js 22.5 or newer** (for the built-in `node:sqlite` module) and npm. FFmpeg is bundled through `ffmpeg-static`; you do not need a system FFmpeg.

```bash
npm install
npm run build
npm start        # serves the app and API on http://localhost:3001
```

For development with a rebuild on start:

```bash
npm run dev      # builds client + server, then starts on port 3001
```

Open `http://localhost:3001`, choose **Try the demo**, or create a free account.

### Run with extra keys

The server reads normal environment variables (it does not auto-load `.env`):

```bash
PORT=3001 DATA_DIR=./data COOKIE_SECURE=false \
DEEPGRAM_API_KEY=your_key \
GOOGLE_GENERATIVE_AI_API_KEY=your_key \
node dist-server/server/index.js
```

Or keep a local `.env` file and start with `node --env-file=.env dist-server/server/index.js`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `3001` | HTTP port (binds `0.0.0.0`). |
| `DATA_DIR` | `./data` | SQLite database, rendered MP4s (`data/media/`) and temporary render files (`data/tmp/`). |
| `COOKIE_SECURE` | `false` | Set to `true` when served over HTTPS so the session cookie is `Secure`. |
| `DEEPGRAM_API_KEY` | – | Enables Deepgram Flux TTS voices. |
| `GOOGLE_GENERATIVE_AI_API_KEY` | – | Enables Gemini story drafts. `GOOGLE_API_KEY` is accepted as an alias. |
| `GOOGLE_MODEL` | `gemini-2.5-flash` | Gemini model override. |

See `.env.example`.

---

## Project structure

```
├── index.html                 App shell, title, favicon
├── shared/                    Code used by browser, server and render worker
│   ├── types.ts               Domain + API types
│   ├── characterOptions.ts    Species, heritage, palettes, outfits, voices, starters, budgets
│   ├── describeCharacter.ts   "Describe it" plain-English → traits + voice
│   ├── moderation.ts          Prompt / script moderation rules and messages
│   ├── story.ts               Built-in writer, paste parser, budget trimming, sanitizer
│   ├── timeline.ts            Script + voice lengths → exact timed timeline; captions
│   └── render/                Canvas 2D cartoon engine
│       ├── draw.ts            Shapes, paths, colours, text helpers
│       ├── rig.ts             Character rig + animation options
│       ├── character.ts       Character entry point (back to front)
│       ├── characterHead.ts   Human + creature heads, hair, hats, hijab, accessories
│       ├── characterBody.ts   Torsos, legs, outfits, arms, tails, wings
│       ├── backgrounds.ts     5 animated backgrounds + registry
│       ├── brand.ts           Logo mark, wordmark, intro card, captions, watermark
│       └── frame.ts           Scene staging, camera, transitions, frame renderer
├── server/
│   ├── index.ts               Express app, API routes, static client, SPA fallback
│   ├── config.ts              Paths, env, feature flags
│   ├── db.ts                  node:sqlite connection + schema bootstrap
│   ├── db/schema.sql          Database schema
│   ├── repo.ts                All SQL queries
│   ├── routes/                auth, characters, scripts, videos, voice
│   ├── services/
│   │   ├── auth.ts            scrypt hashing, cookie sessions, requireAuth
│   │   ├── scriptAI.ts        Gemini story writer + safe fallback
│   │   ├── renderQueue.ts     SQLite-backed in-process queue
│   │   └── flags.ts
│   ├── render/worker.ts       Worker thread: voices → music → mix → frames → MP4
│   └── audio/
│       ├── voice.ts           Deepgram Flux TTS + fallback
│       ├── voiceSynth.ts      Built-in cartoon voice synthesizer
│       ├── music.ts           Procedural royalty-free music (4 styles)
│       ├── wav.ts             WAV encode/parse
│       └── ffmpeg.ts          ffmpeg runner, pitch shift, atempo helper
├── src/                       React 18 + Vite + Tailwind browser app
│   ├── main.tsx, App.tsx
│   ├── context/AuthContext.tsx
│   ├── lib/                   api.ts, i18n.ts, format.ts, clone.ts
│   ├── components/            Brand, AppShell, PreviewPlayer, CharacterCanvas,
│   │                          CharacterBuilder, StoryEditor, GenerationPanel
│   └── pages/                 Landing, AuthPage, Studio (3-step wizard),
│                              Characters, Videos, NotFound
├── tests/shared.test.ts       Unit tests (node:test via tsx)
├── scripts/copy-assets.mjs    Copies schema.sql into dist-server
├── Dockerfile, render.yaml, .env.example
```

---

## Database schema

SQLite file at `${DATA_DIR}/studio.db`, created from `server/db/schema.sql` on first start. Full DDL is in that file.

| Table | Key columns | Notes |
| --- | --- | --- |
| `users` | `id` PK, `name`, `email` UNIQUE, `password_hash`, `is_demo`, `created_at` | Email stored lowercase. Password hash format `scrypt$salt$hash`. `is_demo = 1` marks a temporary private demo account. |
| `sessions` | `token_hash` PK, `user_id` → users, `expires_at` | Cookie holds a random token; only its SHA-256 hash is stored. 30-day expiry, cleaned on lookup. |
| `characters` | `id` PK, `user_id` → users, `name`, `traits_json`, `voice_json`, timestamps | Per-user library, cascade delete with the user. |
| `videos` | `id` PK, `user_id`, `title`, `status` (`queued`/`processing`/`done`/`failed`), `progress`, `stage`, `error`, `aspect`, `duration`, `background_id`, `music_id`, `captions`, `script_json`, `characters_json`, `file_path`, `file_bytes`, timestamps | **`script_json` and `characters_json` are snapshots** taken at creation, so later character edits or deletes do not change a rendered video. `file_path` is relative to `${DATA_DIR}/media/`. |
| `jobs` | `id` PK, `video_id` UNIQUE → videos, `status`, `progress`, `stage`, `error`, `attempts`, timestamps | One render job per video. The queue is a table, so it survives restarts; jobs interrupted while `processing` are re-queued on boot. |

Indexes: characters by user/date, videos by user/date and status, jobs by status/date, sessions by user.

---

## API reference

All endpoints return JSON unless noted. Errors use `{ "error": "friendly message", "code"?, "category"? }`.

| Method & path | Auth | Description |
| --- | --- | --- |
| `GET /api/health` | – | Status + `features` (AI on/off, voice provider, model). |
| `POST /api/auth/register` | – | `{ name, email, password }` → creates user, seeds Maya + Taco, starts session. |
| `POST /api/auth/login` | – | `{ email, password }`. |
| `POST /api/auth/demo` | – | Starts a private demo account for this visitor with Maya and Taco. Reuses an active demo session, gives an expired demo a fresh account, and never replaces a signed-in real account. |
| `POST /api/auth/logout` | – | Ends the session. |
| `GET /api/auth/me` | – | Current user or `null`, plus feature flags. |
| `GET /api/characters` | yes | List your characters. |
| `POST /api/characters` | yes | Create `{ name, traits, voice }`. Validated against allowed options; name moderated. |
| `PUT /api/characters/:id` | yes | Update a character you own. |
| `DELETE /api/characters/:id` | yes | Delete a character you own. |
| `POST /api/scripts/generate` | yes | `{ idea, characterIds, duration, backgroundId }` → `{ script, engine: 'ai' \| 'builtin', note? }`. Moderates input and AI output. |
| `POST /api/scripts/parse` | yes | `{ text, characterIds, duration, backgroundId }` → `{ script, engine: 'paste', note?, trimmed? }`. |
| `POST /api/voice/preview` | yes | Voice profile (+ optional `name`, `text`) → `audio/wav` sample. Header `X-Voice-Provider: deepgram \| builtin`. |
| `GET /api/voice/status` | yes | `{ naturalVoices }`. |
| `GET /api/videos` | yes | Your videos, newest first. |
| `POST /api/videos` | yes | `{ title, script, characterIds, settings }` → validates, moderates, snapshots, queues render → `201 { video }`. Max 2 active renders per user. |
| `GET /api/videos/:id` | yes | Poll one video (ownership checked). |
| `GET /api/videos/:id/file` | yes | Streams the MP4 (supports Range). Add `?download=1` for a download with a filename. |
| `POST /api/videos/:id/retry` | yes | Re-queues a failed video. |
| `DELETE /api/videos/:id` | yes | Deletes a finished/failed video and its file. Refuses while rendering. |

Every resource query is scoped by `user_id`; a user cannot read another user's characters, videos or file.

---

## How rendering works

1. **Snapshot** – `POST /api/videos` loads your chosen characters from the database, sanitizes the script (every speaker must be one of your characters, emotions/gestures must be valid), trims words to the length budget, moderates the final script, stores the snapshot and creates a `jobs` row.
2. **Queue** – `renderQueue.ts` claims the oldest queued job and starts a `worker_threads` worker. Progress updates (throttled) are written to `videos` and `jobs`, which the browser polls.
3. **Voices** – Each line is sent to Deepgram Flux TTS (`/v2/speak`, WAV 24 kHz) when `DEEPGRAM_API_KEY` exists, otherwise to the built-in formant synthesizer. Voice profiles choose an accent/gender/tone voice; age/gender adjust pitch via `asetrate` + `atempo`. Two lines are synthesized at a time. Any Deepgram failure falls back to the built-in voice for that line.
4. **Timeline** – `buildTimeline` uses the real WAV durations, the intro length (1.5 s) and the selected total length. If speech is too long, speech tempo rises so it fits; if there are too many scenes for the gap lengths, gaps tighten as well. The final line always ends before the video ends.
5. **Music** – `synthesizeMusic` builds a mono 24 kHz track in code (pads, bass, arpeggio, light drums) for the chosen style and exact length with fades.
6. **Mix** – FFmpeg places each voice at its timeline start (with tempo/pitch filters, padding and tiny fades), sets the music at −11.6 dB relative level, mixes, pads/trims to the exact duration and limits peaks. Output: 48 kHz stereo WAV.
7. **Frames** – `@napi-rs/canvas` draws 1920×1080 or 1080×1920 frames at 30 fps with `renderTimelineFrame` (intro card → scenes → camera moves → character animation and lip-sync → cross-fade transitions → watermark → caption bar). Raw RGBA frames are piped straight into FFmpeg.
8. **Encode** – FFmpeg/libx264 (High, yuv420p, 30 fps, `superfast`, CRF 20, GOP 60) + AAC 160 kbps 44.1 kHz stereo, `+faststart`, exact `-t duration`. Output: `${DATA_DIR}/media/<userId>/<videoId>.mp4`.
9. **Finish** – Job and video are marked done with byte size; the temp folder is removed. On failure the worker reports a friendly error, the video is marked failed, and it can be retried.

Brand intro and watermark are drawn by `shared/render/brand.ts` and read `BRAND_NAME` (`Legenddary Studio`).

---

## Testing & checks

```bash
npm test           # 27 unit tests (node:test + tsx)
npm run typecheck  # client + server TypeScript
npm run build      # client bundle + server + assets
```

The tests cover brand spelling across key files, option/budget data, Describe it (including heritage not limiting hair/clothes), moderation allow/block categories, built-in story budgets for all four lengths, premise trimming, paste parsing (dialogue, stage directions, narration sharing, unknown names, trimming), exact trimming, timeline exactness for all lengths and both aspects, overlong voice speed-up, caption splitting, line duration estimates, built-in voice determinism/audibility, WAV round-trip, Deepgram voice mapping, music generation, atempo chains, and photo colour matching (nearest palette colours, dominant colour clusters, skin-tone detection).

Not covered by automated tests in this environment:

- Live Deepgram and Google Gemini calls (no API keys were available). Their request/parsing code is compiled, and their failure paths fall back to the built-in features.
- The Docker image was not built here (no Docker daemon in this environment); the Dockerfile follows the same `npm ci && npm run build && node dist-server/server/index.js` flow verified locally.

---

## Deployment

The app is a single Node server that serves the API and the built web app from `dist/client`, and listens on `0.0.0.0:$PORT`.

### Docker

```bash
docker build -t legenddary-studio .
docker run -p 3001:3001 \
  -e COOKIE_SECURE=false \
  -e DEEPGRAM_API_KEY=... \
  -e GOOGLE_GENERATIVE_AI_API_KEY=... \
  -v legenddary-data:/app/data \
  legenddary-studio
```

- Persist `/app/data` (database **and** rendered videos).
- Add a reverse proxy or platform TLS and set `COOKIE_SECURE=true` in production.
- `ffmpeg-static` downloads a Linux x64 FFmpeg during `npm ci`; build on a Linux x64 platform.

### Render (`render.yaml`)

`render.yaml` defines a Docker web service with a persistent disk mounted at `/app/data` and a health check at `/api/health`. Set `DEEPGRAM_API_KEY` and `GOOGLE_GENERATIVE_AI_API_KEY` as secret environment variables in the dashboard (or leave them unset for the built-in modes). Render injects `PORT` automatically; keep `DATA_DIR=/app/data`, `COOKIE_SECURE=true`. Persistent disks require a paid instance type.

### Scaling notes

- The render queue is in-process and SQLite-backed: run **one** app instance per database file. To scale out, move the queue consumer into a separate worker process (the `jobs` table and `renderQueue.ts` already separate claiming a job from handling it) and store media in object storage.
- A 15-second video takes roughly 25–45 seconds to render in the verified environment; 30/60/90-second videos take proportionally longer (the worker timeout is 14 minutes).
- Rendered files are on local disk through a tiny storage abstraction (`MEDIA_DIR` + relative `file_path`). Moving to S3/R2 means changing the upload step, the `/file` streaming route and adding signed URLs.

---

## Extending the app

The code is split so each planned feature has a clear home:

- **More backgrounds** – add a draw function to `shared/render/backgrounds.ts`, register it in `BACKGROUNDS`/`BACKGROUND_LIST`, add its id to `BackgroundId` in `shared/types.ts` and to `BACKGROUND_IDS` in `shared/characterOptions.ts` (plus the enum in `server/routes/videos.ts`/`scripts.ts`), and add a card to `SCENE_META` in `src/pages/Studio.tsx`.
- **Timeline editor** – `Timeline` already stores absolute scene/line timings in 30 fps seconds; `buildTimeline`/`getActiveCaption` are shared. Add an editor UI that mutates line start/end and pass fixed `lineDurations` (or a prebuilt timeline) to the renderer; the renderer and caption drawing need no changes.
- **YouTube upload** – a video is a finished MP4 at `${DATA_DIR}/media/<file_path>` with title/captions. Add an OAuth connection table, a `youtube_video_id` column and an upload step after `finishJob` (or a manual "Upload" action in My videos).
- **Payments / credits** – add `credit_ledger` and `plans` tables and a middleware/check at `POST /api/videos` (and optionally script generation) that reserves credits and refunds on failure. Render jobs already record attempts and status.
- **Community gallery** – add `is_public`/`published_at` to `videos`, a public read route that only exposes done videos with `is_public = 1` (stream via the same `/file` logic without ownership), and a gallery page. Moderation already runs before render; add report/removal tools before opening it up.
- **Voice recording / uploading** – `synthesizeVoiceWav(text, voice)` is the single voice seam. Extend the voice profile with a `kind: 'builtin' | 'flux' | 'upload'` and return your recorded clip (or per-character reference audio) from that function; the timeline and mixer already consume WAV files of any length.
- **Image upload** – character photos are already read in the browser (`src/lib/photoMatch.ts`, `shared/photoMatch.ts`) and never uploaded. To keep photos or use them as backgrounds, add a storage helper for `${DATA_DIR}/uploads`, an authenticated upload endpoint with type/size checks and moderation, and allow an `image` background variant that `drawBackground` renders behind characters. The storage layer is isolated to `MEDIA_DIR` currently, so add an `uploadsDir` alongside it.
- **Multi-language** – `src/lib/i18n.ts` holds a typed message dictionary and `t()`; add locale dictionaries and a locale switcher. For localized videos, add a `language` field to script/settings, tell the AI prompt which language to write in, add language-specific Flux voices in `server/audio/voice.ts`, and make sure caption fonts cover the script. `splitCaption` already fits text length rather than assuming English.

---

## Limitations of this first version

- **Demo accounts are temporary.** Each visitor gets a private demo with its own characters and videos, separate from every other visitor and from real accounts. Demo accounts are deleted after about 24 hours, and the oldest are removed when more than 100 exist. Signing out and entering the demo again starts a fresh demo.
- No email verification, password reset, OAuth sign-in or rate limiting yet. Add those before opening a public deployment to untrusted traffic.
- Built-in voices are procedural cartoon "babble" (not recognisable words). Set `DEEPGRAM_API_KEY` for natural speech.
- Moderation is rule-based and intentionally conservative; it is a first safety layer, not a replacement for a hosted moderation API.
- Preview is silent by design; voices and music are added during the final render. Use the **Hear voice** buttons in step 3 to hear each chosen character. Timing in the preview is estimated from voice profiles and is recalculated from real voice durations during render.
- Photo matching reads the main colours only. It does not copy facial features, hair style, glasses or clothes style; adjust those in the builder after uploading.
- One render worker per server process; heavy concurrent use will queue. Each user can have at most two active renders.
- Rendered video files and SQLite live on local disk; use a persistent disk (or swap in object storage) in production.
