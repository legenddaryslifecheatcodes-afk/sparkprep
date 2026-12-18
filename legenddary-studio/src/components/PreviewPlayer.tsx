import { useCallback, useEffect, useRef, useState } from 'react';
import { Film, Loader2, Pause, Play } from 'lucide-react';
import type { AspectRatio, Timeline } from '../../shared/types.js';
import { renderTimelineFrame } from '../../shared/render/frame.js';
import { formatClock } from '../lib/format.js';

interface PreviewPlayerProps {
  timeline: Timeline | null;
  aspect?: AspectRatio;
  autoPlay?: boolean;
  className?: string;
  placeholderTitle?: string;
  placeholderText?: string;
  /** Makes the preview soundtrack on demand (Studio passes this). */
  loadAudio?: () => Promise<Blob>;
}

/** Live preview. It uses the same renderer as the exported MP4. With loadAudio it also plays the voices and music. */
export function PreviewPlayer({
  timeline,
  aspect = '16:9',
  autoPlay = false,
  className = '',
  placeholderTitle = 'Your preview will appear here',
  placeholderText = 'Pick characters and write a story to see your cartoon come to life.',
  loadAudio,
}: PreviewPlayerProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const timelineRef = useRef(timeline);
  timelineRef.current = timeline;
  const loadAudioRef = useRef(loadAudio);
  loadAudioRef.current = loadAudio;
  const timeRef = useRef(0);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const audioReqRef = useRef(0);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [fontsReady, setFontsReady] = useState(false);
  const [audioLoading, setAudioLoading] = useState(false);
  const [audioError, setAudioError] = useState<string | null>(null);

  const portrait = (timeline?.aspect ?? aspect) === '9:16';
  const width = portrait ? 540 : 960;
  const height = portrait ? 960 : 540;

  const clearAudio = useCallback(() => {
    audioReqRef.current += 1;
    const audio = audioRef.current;
    if (audio) {
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    setAudioLoading(false);
  }, []);

  useEffect(() => () => clearAudio(), [clearAudio]);

  useEffect(() => {
    let alive = true;
    document.fonts?.ready.then(() => {
      if (alive) setFontsReady(true);
    });
    const onDone = () => {
      if (alive) setFontsReady(true);
    };
    document.fonts?.addEventListener?.('loadingdone', onDone);
    return () => {
      alive = false;
      document.fonts?.removeEventListener?.('loadingdone', onDone);
    };
  }, []);

  const drawAt = useCallback((t: number) => {
    const canvas = canvasRef.current;
    const tl = timelineRef.current;
    if (!canvas || !tl) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const safe = Math.min(Math.max(0, t), Math.max(0, tl.duration - 0.001));
    // Draw at the canvas resolution so the preview is sharp and fast, while keeping
    // the same layout proportions as the 1080p export.
    const framed: Timeline = tl.width === canvas.width && tl.height === canvas.height ? tl : { ...tl, width: canvas.width, height: canvas.height };
    try {
      renderTimelineFrame(ctx as unknown as CanvasRenderingContext2D, framed, safe);
    } catch (error) {
      console.warn('Preview could not draw this frame:', error);
    }
  }, []);

  // Redraw when the timeline, aspect, fonts, or canvas size changes.
  useEffect(() => {
    if (!timeline) {
      setPlaying(false);
      timeRef.current = 0;
      setTime(0);
      clearAudio();
      setAudioError(null);
      return;
    }
    // The old soundtrack no longer matches the edited story, so stop it.
    if (audioRef.current || audioUrlRef.current) {
      clearAudio();
      setPlaying(false);
    }
    setAudioError(null);
    const clamped = Math.min(timeRef.current, Math.max(0, timeline.duration - 0.02));
    timeRef.current = clamped;
    setTime(clamped);
    drawAt(clamped);
  }, [timeline, fontsReady, width, height, drawAt, clearAudio]);

  // Autoplay once for landing pages.
  useEffect(() => {
    if (autoPlay && timeline) setPlaying(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoPlay, Boolean(timeline)]);

  // Stop playing if there is no timeline.
  useEffect(() => {
    if (!timeline) setPlaying(false);
  }, [timeline]);

  // Playback loop. When audio is playing it sets the clock, so sound and picture stay locked.
  useEffect(() => {
    if (!playing || !timeline) return;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const tl = timelineRef.current;
      if (!tl) return;
      const dt = Math.min(0.1, Math.max(0, (now - last) / 1000));
      last = now;
      const audio = audioRef.current;
      let next: number;
      if (audio && !audio.paused && audio.readyState >= 2) {
        if (audio.currentTime >= tl.duration - 0.03) {
          next = 0;
          try {
            audio.currentTime = 0;
          } catch {
            // Keep going even if the browser rejects the seek.
          }
        } else {
          next = audio.currentTime;
        }
      } else {
        next = timeRef.current + dt;
        if (next >= tl.duration) {
          next = 0;
          if (audio) {
            try {
              audio.currentTime = 0;
            } catch {
              // Keep going even if the browser rejects the seek.
            }
          }
        }
      }
      timeRef.current = next;
      drawAt(next);
      setTime(next);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, Boolean(timeline), drawAt]);

  const beginPlayback = useCallback(async () => {
    const tl = timelineRef.current;
    if (!tl) return;
    setAudioError(null);
    const loader = loadAudioRef.current;
    if (loader && !audioRef.current) {
      const req = ++audioReqRef.current;
      setAudioLoading(true);
      try {
        const blob = await loader();
        if (req !== audioReqRef.current || !timelineRef.current) return;
        const url = URL.createObjectURL(blob);
        audioUrlRef.current = url;
        const audio = new Audio(url);
        audio.preload = 'auto';
        audioRef.current = audio;
      } catch (error) {
        if (req !== audioReqRef.current) return;
        setAudioLoading(false);
        setAudioError(error instanceof Error ? error.message : 'I could not make the preview sound. Please try again.');
        return;
      }
      if (req !== audioReqRef.current) return;
      setAudioLoading(false);
    }
    const audio = audioRef.current;
    if (audio) {
      const startAt = Math.min(timeRef.current, Math.max(0, tl.duration - 0.02));
      try {
        audio.currentTime = startAt;
      } catch {
        // The audio may not be seekable yet.
      }
      try {
        await audio.play();
      } catch {
        setAudioError('Tap Play once more to let the sound start.');
      }
      if (!audioRef.current || audioRef.current !== audio) return;
    }
    setPlaying(true);
  }, []);

  const pausePlayback = useCallback(() => {
    audioRef.current?.pause();
    setPlaying(false);
  }, []);

  const togglePlayback = () => {
    if (playing) pausePlayback();
    else void beginPlayback();
  };

  if (!timeline) {
    return (
      <div
        className={`card flex flex-col items-center justify-center gap-3 border-dashed bg-gradient-to-br from-violet-soft/70 via-white to-bubble/70 px-6 py-10 text-center ${
          portrait ? 'mx-auto aspect-[9/16] w-full max-w-[300px]' : 'aspect-video w-full'
        } ${className}`}
      >
        <span className="flex h-14 w-14 items-center justify-center rounded-2xl border-2 border-ink/10 bg-white text-violet shadow-soft">
          <Film size={26} />
        </span>
        <div>
          <p className="font-display text-lg font-semibold">{placeholderTitle}</p>
          <p className="mx-auto mt-1 max-w-xs text-sm font-semibold text-ink/55">{placeholderText}</p>
        </div>
      </div>
    );
  }

  return (
    <div className={className}>
      <div
        className={`relative w-full overflow-hidden rounded-3xl border-2 border-ink/15 bg-ink shadow-card ${
          portrait ? 'mx-auto max-w-[300px]' : ''
        }`}
      >
        <canvas
          ref={canvasRef}
          width={width}
          height={height}
          className="block h-auto w-full"
          role="img"
          aria-label={`Cartoon preview: ${timeline.title}`}
        />
        {!playing && (
          <button
            type="button"
            onClick={() => void beginPlayback()}
            disabled={audioLoading}
            className="absolute inset-0 m-auto flex h-16 w-16 items-center justify-center rounded-full border-[3px] border-ink bg-sunny text-ink shadow-pop transition hover:scale-105 disabled:opacity-80 sm:h-20 sm:w-20"
            aria-label={audioLoading ? 'Getting voices ready' : 'Play preview'}
          >
            {audioLoading ? <Loader2 size={28} className="animate-spin" /> : <Play size={30} fill="currentColor" className="ml-1" />}
          </button>
        )}
        <div className="absolute inset-x-0 bottom-0 flex items-center gap-2.5 bg-gradient-to-t from-ink/90 via-ink/50 to-transparent px-3 pb-3 pt-10">
          <button
            type="button"
            onClick={togglePlayback}
            disabled={audioLoading}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border-2 border-ink bg-white text-ink transition hover:bg-sunny disabled:opacity-70"
            aria-label={playing ? 'Pause preview' : audioLoading ? 'Getting voices ready' : 'Play preview'}
          >
            {audioLoading ? (
              <Loader2 size={16} className="animate-spin" />
            ) : playing ? (
              <Pause size={16} fill="currentColor" />
            ) : (
              <Play size={16} fill="currentColor" className="ml-0.5" />
            )}
          </button>
          <input
            type="range"
            min={0}
            max={timeline.duration}
            step={0.05}
            value={Math.min(time, timeline.duration)}
            onChange={(event) => {
              const next = Number(event.target.value);
              timeRef.current = next;
              setTime(next);
              drawAt(next);
              const audio = audioRef.current;
              if (audio) {
                try {
                  audio.currentTime = Math.min(next, timeline.duration);
                } catch {
                  // The audio may not be seekable yet.
                }
              }
            }}
            className="h-1.5 w-full cursor-pointer accent-sunny"
            aria-label="Preview time"
          />
          <span className="w-9 shrink-0 text-right text-[11px] font-extrabold text-white">{formatClock(time)}</span>
        </div>
      </div>
      {audioLoading && (
        <p className="mt-2 px-1 text-xs font-semibold leading-snug text-ink/55" aria-live="polite">
          Getting the voices ready. This takes a few seconds.
        </p>
      )}
      {audioError && (
        <p className="mt-2 px-1 text-xs font-bold leading-snug text-[#A3331B]" role="alert">
          {audioError}
        </p>
      )}
    </div>
  );
}
