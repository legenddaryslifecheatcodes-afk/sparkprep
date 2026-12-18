// In-process render queue. Jobs live in SQLite, so a separate worker process or
// a hosted queue can replace this later without changing the API.
import { Worker } from 'node:worker_threads';
import type { AspectRatio, BackgroundId, Character, MusicId, StoryScript, VideoDuration } from '../../shared/types.js';
import * as repo from '../repo.js';

const WORKER_URL = new URL('../render/worker.js', import.meta.url);
const RENDER_TIMEOUT_MS = 14 * 60 * 1000;

let draining = false;

export function kickQueue(): void {
  if (draining) return;
  draining = true;
  void drain().finally(() => {
    draining = false;
  });
}

async function drain(): Promise<void> {
  for (;;) {
    const next = repo.claimNextJob();
    if (!next) return;
    await runJob(next.video);
  }
}

function runJob(video: repo.VideoRow): Promise<void> {
  return new Promise((resolve) => {
    let settled = false;
    let lastProgress = -1;
    let worker: Worker;

    const finish = (fn: () => void) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      fn();
      resolve();
    };

    const timer = setTimeout(() => {
      void worker?.terminate();
      finish(() => repo.failJob(video.id, 'The render took too long and was stopped. Please try again.'));
    }, RENDER_TIMEOUT_MS);

    try {
      const payload = {
        videoId: video.id,
        userId: video.user_id,
        title: video.title,
        script: JSON.parse(video.script_json) as StoryScript,
        characters: JSON.parse(video.characters_json) as Character[],
        aspect: video.aspect as AspectRatio,
        duration: video.duration as VideoDuration,
        backgroundId: video.background_id as BackgroundId,
        musicId: video.music_id as MusicId,
        captions: Boolean(video.captions),
      };
      worker = new Worker(WORKER_URL, { workerData: payload });
    } catch (error) {
      finish(() => repo.failJob(video.id, `Could not start the render worker: ${(error as Error).message}`));
      return;
    }

    worker.on('message', (message: { type?: string; progress?: number; stage?: string; filePath?: string; bytes?: number; message?: string }) => {
      if (message.type === 'progress') {
        const p = Math.round(message.progress ?? 0);
        if (p !== lastProgress) {
          lastProgress = p;
          repo.updateJobProgress(video.id, p, message.stage || 'Rendering');
        }
      } else if (message.type === 'done') {
        finish(() => {
          repo.finishJob(video.id, message.filePath || '', message.bytes || 0);
          console.log(`[queue] Finished video ${video.id}`);
        });
      } else if (message.type === 'error') {
        console.warn(`[queue] Render failed for ${video.id}: ${message.message}`);
        finish(() => repo.failJob(video.id, message.message || 'The render failed. Please try again.'));
      }
    });

    worker.on('error', (error) => {
      console.error(`[queue] Worker crashed for ${video.id}:`, error);
      finish(() => repo.failJob(video.id, 'The render worker stopped unexpectedly. Please try again.'));
    });

    worker.on('exit', (code) => {
      if (settled) return;
      finish(() => {
        if (code === 0) {
          repo.failJob(video.id, 'The render ended before the video was ready. Please try again.');
        } else {
          repo.failJob(video.id, 'The render worker stopped unexpectedly. Please try again.');
        }
      });
    });
  });
}
