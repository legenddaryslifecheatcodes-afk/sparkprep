// Render worker: makes voices, music and the soundtrack, draws every frame with
// the shared cartoon engine, and encodes the final 1080p MP4 with FFmpeg.
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { existsSync, mkdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { parentPort, workerData } from 'node:worker_threads';
import { createCanvas, GlobalFonts } from '@napi-rs/canvas';
import type {
  AspectRatio,
  BackgroundId,
  Character,
  MusicId,
  StoryScript,
  VideoDuration,
} from '../../shared/types.js';
import { voicePitchFactor } from '../../shared/characterOptions.js';
import { buildTimeline } from '../../shared/timeline.js';
import { renderTimelineFrame } from '../../shared/render/frame.js';
import { FFMPEG_PATH, MEDIA_DIR, TMP_DIR } from '../config.js';
import { atempoChain, runFfmpeg } from '../audio/ffmpeg.js';
import { encodeWav, parseWavInfo, writeWavFile } from '../audio/wav.js';
import { MUSIC_SAMPLE_RATE, synthesizeMusic } from '../audio/music.js';
import { synthesizeVoiceWav } from '../audio/voice.js';

interface RenderWorkerData {
  videoId: string;
  userId: string;
  title: string;
  script: StoryScript;
  characters: Character[];
  aspect: AspectRatio;
  duration: VideoDuration;
  backgroundId: BackgroundId;
  musicId: MusicId;
  captions: boolean;
}

interface VoiceClip {
  path: string;
  duration: number;
  sampleRate: number;
  provider: 'deepgram' | 'builtin';
  pitch: number;
}

const port = parentPort;
if (!port || !workerData) {
  throw new Error('The render worker must be started by the server.');
}
const data = workerData as RenderWorkerData;

let lastSentProgress = -1;
function progress(value: number, stage: string): void {
  const p = Math.max(0, Math.min(99, Math.round(value)));
  if (p === lastSentProgress) return;
  lastSentProgress = p;
  port!.postMessage({ type: 'progress', progress: p, stage });
}

function registerFonts(): void {
  const base = path.resolve(process.cwd(), 'node_modules', '@fontsource');
  const fonts: [string, string, string, number][] = [
    ['fredoka', 'fredoka-latin-500-normal.woff2', 'Fredoka', 500],
    ['fredoka', 'fredoka-latin-600-normal.woff2', 'Fredoka', 600],
    ['fredoka', 'fredoka-latin-700-normal.woff2', 'Fredoka', 700],
    ['nunito', 'nunito-latin-400-normal.woff2', 'Nunito', 400],
    ['nunito', 'nunito-latin-600-normal.woff2', 'Nunito', 600],
    ['nunito', 'nunito-latin-700-normal.woff2', 'Nunito', 700],
    ['nunito', 'nunito-latin-800-normal.woff2', 'Nunito', 800],
  ];
  for (const [pkg, file, family, weight] of fonts) {
    const fontPath = path.join(base, pkg, 'files', file);
    if (existsSync(fontPath)) {
      GlobalFonts.registerFromPath(fontPath, family, { weight, style: 'normal' });
    }
  }
}

async function mixSoundtrack(
  timeline: ReturnType<typeof buildTimeline>,
  clips: Record<string, VoiceClip>,
  musicPath: string | null,
  outputPath: string,
): Promise<void> {
  const lines = timeline.scenes.flatMap((scene) => scene.lines);
  const args: string[] = ['-y', '-hide_banner', '-loglevel', 'error'];
  const filters: string[] = [];
  const mixLabels: string[] = [];
  const charactersById = new Map(data.characters.map((c) => [c.id, c]));

  lines.forEach((line, index) => {
    const clip = clips[line.id];
    if (!clip) return;
    args.push('-i', clip.path);
    const slot = Math.max(0.2, line.end - line.start);
    const speed = Math.max(0.5, Math.min(5, clip.duration / slot));
    const char = charactersById.get(line.speakerId) ?? data.characters[0];
    const pitch = clip.provider === 'deepgram' && char ? voicePitchFactor(char.voice) : 1;
    const chain: string[] = [];
    if (Math.abs(pitch - 1) > 0.01) {
      // asetrate changes pitch and speed together; atempo then sets the final speed.
      chain.push(`asetrate=${Math.round(clip.sampleRate * pitch)}`, atempoChain(speed / pitch));
    } else if (Math.abs(speed - 1) > 0.01) {
      chain.push(atempoChain(speed));
    }
    chain.push('aresample=48000', 'aformat=sample_fmts=fltp:channel_layouts=stereo', 'apad', `atrim=0:${slot.toFixed(3)}`);
    chain.push(`afade=t=out:st=${Math.max(0, slot - 0.035).toFixed(3)}:d=0.035`);
    const delayMs = Math.max(0, Math.round(line.start * 1000));
    chain.push(`adelay=${delayMs}|${delayMs}`);
    filters.push(`[${index}:a]${chain.join(',')}[v${index}]`);
    mixLabels.push(`[v${index}]`);
  });

  if (musicPath) {
    const musicIndex = lines.length;
    args.push('-i', musicPath);
    const fadeStart = Math.max(0, timeline.duration - 1.3);
    filters.push(
      `[${musicIndex}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume=0.26,atrim=0:${timeline.duration},afade=t=in:st=0:d=0.5,afade=t=out:st=${fadeStart.toFixed(2)}:d=1.3[m]`,
    );
    mixLabels.push('[m]');
  }

  filters.push(
    `${mixLabels.join('')}amix=inputs=${mixLabels.length}:normalize=0:duration=longest,alimiter=limit=0.95,apad,atrim=0:${timeline.duration}[mix]`,
  );
  args.push(
    '-filter_complex',
    filters.join(';'),
    '-map',
    '[mix]',
    '-c:a',
    'pcm_s16le',
    '-ar',
    '48000',
    '-ac',
    '2',
    outputPath,
  );
  const result = await runFfmpeg(args);
  if (result.code !== 0) {
    throw new Error(`Could not mix the soundtrack: ${result.stderr.slice(-500)}`);
  }
}

async function encodeVideo(
  timeline: ReturnType<typeof buildTimeline>,
  audioPath: string,
  outputPath: string,
): Promise<void> {
  const fps = timeline.fps;
  const args = [
    '-y',
    '-hide_banner',
    '-loglevel',
    'error',
    '-f',
    'rawvideo',
    '-pix_fmt',
    'rgba',
    '-s',
    `${timeline.width}x${timeline.height}`,
    '-r',
    String(fps),
    '-i',
    'pipe:0',
    '-i',
    audioPath,
    '-t',
    String(timeline.duration),
    '-c:v',
    'libx264',
    '-preset',
    'superfast',
    '-crf',
    '20',
    '-pix_fmt',
    'yuv420p',
    '-profile:v',
    'high',
    '-g',
    String(fps * 2),
    '-c:a',
    'aac',
    '-b:a',
    '160k',
    '-ar',
    '44100',
    '-ac',
    '2',
    '-movflags',
    '+faststart',
    outputPath,
  ];

  const child = spawn(FFMPEG_PATH, args, { stdio: ['pipe', 'ignore', 'pipe'] });
  let stderr = '';
  child.stderr.on('data', (chunk: Buffer) => {
    stderr += chunk.toString();
    if (stderr.length > 4000) stderr = stderr.slice(-4000);
  });
  let streamError: Error | null = null;
  child.stdin.on('error', (error: Error) => {
    streamError = error;
  });
  const exitPromise = new Promise<number>((resolve, reject) => {
    child.on('error', reject);
    child.on('close', (code) => resolve(code ?? 1));
  });

  const canvas = createCanvas(timeline.width, timeline.height);
  const ctx = canvas.getContext('2d') as unknown as CanvasRenderingContext2D;
  const totalFrames = Math.round(timeline.duration * fps);

  for (let frame = 0; frame < totalFrames; frame++) {
    if (streamError) break;
    renderTimelineFrame(ctx, timeline, frame / fps);
    const raw = canvas.data() as Buffer;
    if (!child.stdin.write(raw)) {
      await once(child.stdin, 'drain').catch(() => undefined);
    }
    const pct = 28 + Math.floor(((frame + 1) / totalFrames) * 67);
    progress(pct, 'Drawing and animating');
  }
  child.stdin.end();
  const code = await exitPromise;
  if (code !== 0) {
    throw new Error(`The video encoder stopped early: ${stderr.slice(-500) || `exit code ${code}`}`);
  }
  if (streamError) {
    throw new Error(`Could not send frames to the encoder: ${(streamError as Error).message}`);
  }
}

async function main(): Promise<void> {
  const started = Date.now();
  const tempDir = path.join(TMP_DIR, data.videoId);
  const outDir = path.join(MEDIA_DIR, data.userId);
  const outputPath = path.join(outDir, `${data.videoId}.mp4`);
  const relativePath = path.join(data.userId, `${data.videoId}.mp4`);
  mkdirSync(tempDir, { recursive: true });
  mkdirSync(outDir, { recursive: true });

  try {
    registerFonts();
    progress(2, 'Warming up the studio');

    if (!data.characters.length) throw new Error('This video has no characters.');
    const byId = new Map(data.characters.map((c) => [c.id, c]));

    // 1. Voices
    const entries = data.script.scenes.flatMap((scene) =>
      scene.lines.map((line) => ({ line, character: byId.get(line.speakerId) ?? data.characters[0] })),
    );
    if (!entries.length) throw new Error('This script has no lines to say.');

    const clips: Record<string, VoiceClip> = {};
    let voiceDone = 0;
    let voiceCursor = 0;
    const totalVoices = entries.length;

    const voiceWorker = async () => {
      while (true) {
        const index = voiceCursor;
        voiceCursor += 1;
        if (index >= entries.length) break;
        const entry = entries[index];
        const result = await synthesizeVoiceWav(entry.line.text, entry.character.voice);
        const info = parseWavInfo(result.buffer);
        const clipPath = path.join(tempDir, `voice_${String(index).padStart(3, '0')}.wav`);
        writeFileSync(clipPath, result.buffer);
        clips[entry.line.id] = {
          path: clipPath,
          duration: Math.max(0.35, info.duration),
          sampleRate: info.sampleRate,
          provider: result.provider,
          pitch: voicePitchFactor(entry.character.voice),
        };
        voiceDone += 1;
        progress(3 + Math.floor((voiceDone / totalVoices) * 15), voiceDone < totalVoices ? 'Recording voices' : 'Voices are ready');
      }
    };
    await Promise.all([voiceWorker(), voiceWorker()]);

    // 2. Music
    progress(20, 'Composing music');
    let musicPath: string | null = null;
    if (data.musicId !== 'none') {
      const music = synthesizeMusic(data.musicId, data.duration, MUSIC_SAMPLE_RATE);
      musicPath = path.join(tempDir, 'music.wav');
      writeWavFile(musicPath, music, MUSIC_SAMPLE_RATE);
    }

    // 3. Timeline from real voice lengths
    const lineDurations: Record<string, number> = {};
    for (const [id, clip] of Object.entries(clips)) lineDurations[id] = clip.duration;
    const timeline = buildTimeline({
      title: data.title,
      script: data.script,
      characters: data.characters,
      aspect: data.aspect,
      duration: data.duration,
      backgroundId: data.backgroundId,
      musicId: data.musicId,
      captions: data.captions,
      lineDurations,
    });

    // 4. Soundtrack
    progress(23, 'Mixing voices and music');
    const audioPath = path.join(tempDir, 'soundtrack.wav');
    await mixSoundtrack(timeline, clips, musicPath, audioPath);

    // 5. Draw frames and encode the MP4
    progress(28, 'Setting the stage');
    await encodeVideo(timeline, audioPath, outputPath);

    progress(98, 'Finishing the video');
    const bytes = statSync(outputPath).size;
    if (bytes < 10_000) throw new Error('The finished video file was unexpectedly small.');
    console.log(`[worker] video ${data.videoId} ready in ${((Date.now() - started) / 1000).toFixed(1)}s (${bytes} bytes)`);
    port!.postMessage({ type: 'done', filePath: relativePath, bytes });
  } finally {
    try {
      rmSync(tempDir, { recursive: true, force: true });
    } catch {
      // Temporary files can be cleaned up on the next run.
    }
  }
}

main().catch((error: unknown) => {
  const message = error instanceof Error ? error.message : String(error);
  port!.postMessage({ type: 'error', message });
});
