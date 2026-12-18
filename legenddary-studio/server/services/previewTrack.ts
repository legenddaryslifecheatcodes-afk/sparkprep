// Builds a short soundtrack for the live Studio preview: each line gets its
// real character voice and the chosen music plays under it. The mix uses the
// same estimated timeline as the preview canvas, so sound and picture line up.
import type { Character, MusicId, StoryScript, VideoDuration, VoiceProfile } from '../../shared/types.js';
import { buildEstimatedTimeline } from '../../shared/timeline.js';
import { MUSIC_SAMPLE_RATE, synthesizeMusic } from '../audio/music.js';
import { synthesizeVoiceWav } from '../audio/voice.js';
import { encodeWav, parseWavInfo } from '../audio/wav.js';

const SAMPLE_RATE = 24000;
const VOICE_CACHE_LIMIT = 300;
const voiceCache = new Map<string, Buffer>();

function voiceKey(text: string, voice: VoiceProfile): string {
  return `${voice.age}|${voice.gender}|${voice.accent}|${voice.tone}|${text}`;
}

async function getVoiceClip(text: string, voice: VoiceProfile): Promise<Buffer> {
  const key = voiceKey(text, voice);
  const cached = voiceCache.get(key);
  if (cached) return cached;
  const result = await synthesizeVoiceWav(text, voice);
  if (voiceCache.size >= VOICE_CACHE_LIMIT) {
    const first = voiceCache.keys().next().value;
    if (first !== undefined) voiceCache.delete(first);
  }
  voiceCache.set(key, result.buffer);
  return result.buffer;
}

/** Decodes 16-bit PCM WAV audio into mono float samples. */
function decodeWavSamples(buffer: Buffer): { sampleRate: number; samples: Float32Array } {
  const info = parseWavInfo(buffer);
  if (info.bitsPerSample !== 16) throw new Error('Unsupported preview WAV format.');
  const frameSize = 2 * info.channels;
  const frames = Math.floor(info.dataLength / frameSize);
  const samples = new Float32Array(frames);
  const data = buffer.subarray(info.dataOffset, info.dataOffset + info.dataLength);
  for (let i = 0; i < frames; i++) {
    let sum = 0;
    for (let c = 0; c < info.channels; c++) sum += data.readInt16LE(i * frameSize + c * 2);
    samples[i] = sum / info.channels / 32768;
  }
  return { sampleRate: info.sampleRate, samples };
}

export interface PreviewTrackInput {
  script: StoryScript;
  characters: Character[];
  duration: VideoDuration;
  musicId: MusicId;
}

/** Makes a mono 24 kHz WAV soundtrack for the Studio preview. */
export async function buildPreviewTrack(input: PreviewTrackInput): Promise<Buffer> {
  if (!input.characters.length) throw new Error('Pick at least one character first.');
  const timeline = buildEstimatedTimeline({
    title: input.script.title || 'My Cartoon Story',
    script: input.script,
    characters: input.characters,
    aspect: '16:9',
    duration: input.duration,
    backgroundId: 'city',
    musicId: input.musicId,
    captions: false,
  });
  const total = Math.max(1, Math.round(timeline.duration * SAMPLE_RATE));
  const mix = new Float32Array(total);

  if (input.musicId !== 'none') {
    const music = synthesizeMusic(input.musicId, timeline.duration, MUSIC_SAMPLE_RATE);
    const count = Math.min(total, music.length);
    for (let i = 0; i < count; i++) mix[i] += music[i] * 0.26;
  }

  const byId = new Map(input.characters.map((c) => [c.id, c]));
  const lines = timeline.scenes.flatMap((scene) => scene.lines);
  const clips: ({ line: (typeof lines)[number]; clip: { sampleRate: number; samples: Float32Array } | null })[] = new Array(lines.length);
  let cursor = 0;
  const worker = async () => {
    for (;;) {
      const index = cursor;
      cursor += 1;
      if (index >= lines.length) return;
      const line = lines[index];
      const character = byId.get(line.speakerId) ?? input.characters[0];
      try {
        const buffer = await getVoiceClip(line.text, character.voice);
        clips[index] = { line, clip: decodeWavSamples(buffer) };
      } catch (error) {
        console.warn(`[preview-track] Voice failed, skipping line: ${(error as Error).message}`);
        clips[index] = { line, clip: null };
      }
    }
  };
  await Promise.all([worker(), worker(), worker(), worker()]);

  for (const entry of clips) {
    if (!entry || !entry.clip) continue;
    const { line, clip } = entry;
    const slot = Math.max(0.2, line.end - line.start);
    const clipDuration = clip.samples.length / clip.sampleRate;
    const speed = Math.min(5, Math.max(0.5, clipDuration / slot));
    const startIndex = Math.round(line.start * SAMPLE_RATE);
    const slotSamples = Math.min(total - startIndex, Math.round(slot * SAMPLE_RATE));
    if (slotSamples <= 0) continue;
    const fade = Math.min(Math.round(0.035 * SAMPLE_RATE), Math.floor(slotSamples / 4));
    for (let n = 0; n < slotSamples; n++) {
      const src = n * speed * (clip.sampleRate / SAMPLE_RATE);
      const i0 = Math.floor(src);
      if (i0 >= clip.samples.length - 1) break;
      const frac = src - i0;
      const sample = clip.samples[i0] * (1 - frac) + clip.samples[i0 + 1] * frac;
      let env = 1;
      if (n < fade) env = n / fade;
      else if (n > slotSamples - fade) env = Math.max(0, (slotSamples - n) / fade);
      mix[startIndex + n] += sample * 0.9 * env;
    }
  }

  let peak = 0;
  for (let i = 0; i < total; i++) peak = Math.max(peak, Math.abs(mix[i]));
  if (peak > 0.95) {
    const scale = 0.95 / peak;
    for (let i = 0; i < total; i++) mix[i] *= scale;
  }
  return encodeWav(mix, SAMPLE_RATE);
}
