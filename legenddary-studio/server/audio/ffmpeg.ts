import { spawn } from 'node:child_process';
import { FFMPEG_PATH } from '../config.js';

export interface FfmpegResult {
  stdout: Buffer;
  stderr: string;
  code: number;
}

/** Runs ffmpeg and collects stdout/stderr. Rejects only on spawn errors. */
export function runFfmpeg(args: string[], stdin?: Buffer): Promise<FfmpegResult> {
  return new Promise((resolve, reject) => {
    const child = spawn(FFMPEG_PATH, args, { stdio: ['pipe', 'pipe', 'pipe'] });
    const out: Buffer[] = [];
    let stderr = '';
    child.stdout.on('data', (chunk: Buffer) => out.push(chunk));
    child.stderr.on('data', (chunk: Buffer) => {
      stderr += chunk.toString();
      if (stderr.length > 8000) stderr = stderr.slice(-8000);
    });
    child.on('error', reject);
    child.on('close', (code) => resolve({ stdout: Buffer.concat(out), stderr, code: code ?? 1 }));
    if (stdin) {
      child.stdin.on('error', () => undefined);
      child.stdin.end(stdin);
    } else {
      child.stdin.end();
    }
  });
}

/** Applies pitch shift (keeping duration) with ffmpeg. Returns audio in the requested format. */
export async function pitchShiftWav(input: Buffer, sampleRate: number, pitch: number): Promise<Buffer> {
  const p = Math.max(0.6, Math.min(1.6, pitch));
  if (Math.abs(p - 1) < 0.01) return input;
  const args = [
    '-hide_banner',
    '-loglevel',
    'error',
    '-i',
    'pipe:0',
    '-af',
    `asetrate=${Math.round(sampleRate * p)},aresample=${sampleRate},atempo=${(1 / p).toFixed(5)}`,
    '-ar',
    String(sampleRate),
    '-ac',
    '1',
    '-f',
    'wav',
    'pipe:1',
  ];
  const result = await runFfmpeg(args, input);
  if (result.code !== 0 || result.stdout.length < 44) {
    throw new Error(`ffmpeg pitch shift failed: ${result.stderr.slice(0, 300)}`);
  }
  return result.stdout;
}

/** Builds a chain of atempo filters for any positive speed (atempo accepts 0.5..2 per step). */
export function atempoChain(speed: number): string {
  let left = Math.max(0.25, Math.min(64, speed));
  const parts: string[] = [];
  let guard = 0;
  while (left > 2 && guard < 8) {
    parts.push('atempo=2');
    left /= 2;
    guard += 1;
  }
  while (left < 0.5 && guard < 16) {
    parts.push('atempo=0.5');
    left /= 0.5;
    guard += 1;
  }
  parts.push(`atempo=${left.toFixed(6)}`);
  return parts.join(',');
}
