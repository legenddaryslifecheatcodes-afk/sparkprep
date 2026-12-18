import fs from 'node:fs';
import path from 'node:path';
import express, { type NextFunction, type Request, type Response } from 'express';
import { ensureDataDirs, getFeatures, PORT, ROOT_DIR } from './config.js';
import './db.js';
import { attachUser } from './services/auth.js';
import { cleanupDemoAccounts, recoverInterruptedJobs } from './repo.js';
import { kickQueue } from './services/renderQueue.js';
import authRoutes from './routes/auth.js';
import characterRoutes from './routes/characters.js';
import scriptRoutes from './routes/scripts.js';
import videoRoutes from './routes/videos.js';
import voiceRoutes from './routes/voice.js';

ensureDataDirs();

const app = express();
app.disable('x-powered-by');
app.set('trust proxy', 1);
app.use(express.json({ limit: '1mb' }));
app.use(attachUser);

app.get('/api/health', (_req, res) => {
  res.json({
    ok: true,
    name: 'Legenddary Studio',
    features: getFeatures(),
    time: new Date().toISOString(),
  });
});

app.use('/api/auth', authRoutes);
app.use('/api/characters', characterRoutes);
app.use('/api/scripts', scriptRoutes);
app.use('/api/videos', videoRoutes);
app.use('/api/voice', voiceRoutes);

app.use('/api', (_req, res) => {
  res.status(404).json({ error: 'That API route does not exist.' });
});

// Serve the built React app. The Vite dev server is only used for local UI work.
const clientDir = path.resolve(ROOT_DIR, 'dist', 'client');
if (fs.existsSync(clientDir)) {
  app.use(
    express.static(clientDir, {
      index: false,
      setHeaders: (res, filePath) => {
        if (/\.(woff2?|png|jpe?g|svg|ico|webp)$/i.test(filePath)) {
          res.setHeader('Cache-Control', 'public, max-age=86400');
        }
      },
    }),
  );
  app.get('*', (req, res, next) => {
    if (req.path.startsWith('/api/') || req.path.startsWith('/api')) return next();
    res.sendFile(path.join(clientDir, 'index.html'));
  });
} else {
  app.get('/', (_req, res) => {
    res
      .type('text/plain')
      .send('Legenddary Studio API is running. Run "npm run build" to build the web app, then open this page again.');
  });
}

app.use((err: unknown, _req: Request, res: Response, _next: NextFunction) => {
  if (res.headersSent) return;
  if (err instanceof SyntaxError && 'body' in err) {
    res.status(400).json({ error: 'The request body was not valid JSON.' });
    return;
  }
  console.error('[server] unhandled error:', err);
  res.status(500).json({ error: 'Something went wrong on our side. Please try again.' });
});

function removeOldDemos(includeActive = false): void {
  try {
    const removed = cleanupDemoAccounts(includeActive);
    if (removed > 0) {
      console.log(`[demo] Removed ${removed} old demo account${removed === 1 ? '' : 's'}`);
    }
  } catch (error) {
    console.warn('[demo] Cleanup failed:', error);
  }
}

// Remove old demo accounts (and the old shared demo account) before resuming renders.
removeOldDemos(true);

// Resume any render that was interrupted by a restart.
recoverInterruptedJobs();

// Sweep expired demo accounts while the server runs.
const demoCleanupTimer = setInterval(() => removeOldDemos(), 60 * 60 * 1000);
demoCleanupTimer.unref();

const server = app.listen(PORT, '0.0.0.0', () => {
  const features = getFeatures();
  console.log('');
  console.log('  Legenddary Studio is running');
  console.log(`  Local:   http://localhost:${PORT}`);
  console.log(`  AI story writer: ${features.aiScripts ? `on (${features.scriptModel})` : 'off — using the built-in story writer'}`);
  console.log(`  Voices:          ${features.naturalVoices ? 'on (Deepgram Flux)' : 'off — using built-in cartoon voices'}`);
  console.log('');
  kickQueue();
});

let shuttingDown = false;
function shutdown(signal: string): void {
  if (shuttingDown) return;
  shuttingDown = true;
  console.log(`\n[server] ${signal} received, shutting down...`);
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(0), 3000).unref();
}
process.on('SIGTERM', () => shutdown('SIGTERM'));
process.on('SIGINT', () => shutdown('SIGINT'));
