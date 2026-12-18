-- Legenddary Studio database schema (SQLite).
-- Designed as a simple starting point that can grow with more features.

CREATE TABLE IF NOT EXISTS users (
  id            TEXT PRIMARY KEY,
  name          TEXT NOT NULL,
  email         TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  is_demo       INTEGER NOT NULL DEFAULT 0,
  created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  token_hash  TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at  TEXT NOT NULL,
  expires_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS characters (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name        TEXT NOT NULL,
  traits_json TEXT NOT NULL,
  voice_json  TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_characters_user ON characters(user_id, created_at);

CREATE TABLE IF NOT EXISTS videos (
  id              TEXT PRIMARY KEY,
  user_id         TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title           TEXT NOT NULL,
  status          TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'processing', 'done', 'failed')),
  progress        INTEGER NOT NULL DEFAULT 0,
  stage           TEXT NOT NULL DEFAULT 'Waiting in line',
  error           TEXT,
  aspect          TEXT NOT NULL DEFAULT '16:9' CHECK (aspect IN ('16:9', '9:16')),
  duration        INTEGER NOT NULL CHECK (duration IN (15, 30, 60, 90)),
  background_id   TEXT NOT NULL,
  music_id        TEXT NOT NULL,
  captions        INTEGER NOT NULL DEFAULT 1,
  script_json     TEXT NOT NULL,
  characters_json TEXT NOT NULL,
  file_path       TEXT,
  file_bytes      INTEGER,
  created_at      TEXT NOT NULL,
  updated_at      TEXT NOT NULL,
  completed_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_videos_user ON videos(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_videos_status ON videos(status);

-- One render job per video. The in-process worker queue reads this table,
-- which keeps the door open for a separate worker process later.
CREATE TABLE IF NOT EXISTS jobs (
  id          TEXT PRIMARY KEY,
  video_id    TEXT NOT NULL UNIQUE REFERENCES videos(id) ON DELETE CASCADE,
  status      TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'processing', 'done', 'failed')),
  progress    INTEGER NOT NULL DEFAULT 0,
  stage       TEXT NOT NULL DEFAULT 'Waiting in line',
  error       TEXT,
  attempts    INTEGER NOT NULL DEFAULT 0,
  created_at  TEXT NOT NULL,
  started_at  TEXT,
  finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, created_at);
