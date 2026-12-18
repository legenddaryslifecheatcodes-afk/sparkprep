import { useCallback, useEffect, useRef, useState } from 'react';
import { Film, Pause, Play } from 'lucide-react';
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
}

/** Silent live preview. It uses the same renderer as the exported MP4. */
export function PreviewPlayer({
  timeline,
  aspect = '16:9',
  autoPlay = false,
  className = '',
  placeholderTitle = 'Your preview will appear here',
  placeholderText = 'Pick characters and write a story to see your cartoon come to life.',
}: PreviewPlayerProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const timelineRef = useRef(timeline);
  timelineRef.current = timeline;
  const timeRef = useRef(0);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [fontsReady, setFontsReady] = useState(false);

  const portrait = (timeline?.aspect ?? aspect) === '9:16';
  const width = portrait ? 540 : 960;
  const height = portrait ? 960 : 540;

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
      return;
    }
    const clamped = Math.min(timeRef.current, Math.max(0, timeline.duration - 0.02));
    timeRef.current = clamped;
    setTime(clamped);
    drawAt(clamped);
  }, [timeline, fontsReady, width, height, drawAt]);

  // Autoplay once for landing pages.
  useEffect(() => {
    if (autoPlay && timeline) setPlaying(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoPlay, Boolean(timeline)]);

  // Stop playing if there is no timeline.
  useEffect(() => {
    if (!timeline) setPlaying(false);
  }, [timeline]);

  // Playback loop.
  useEffect(() => {
    if (!playing || !timeline) return;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const tl = timelineRef.current;
      if (!tl) return;
      const dt = Math.min(0.1, Math.max(0, (now - last) / 1000));
      last = now;
      let next = timeRef.current + dt;
      if (next >= tl.duration) next = 0;
      timeRef.current = next;
      drawAt(next);
      setTime(next);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, Boolean(timeline), drawAt]);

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
            onClick={() => setPlaying(true)}
            className="absolute inset-0 m-auto flex h-16 w-16 items-center justify-center rounded-full border-[3px] border-ink bg-sunny text-ink shadow-pop transition hover:scale-105 sm:h-20 sm:w-20"
            aria-label="Play preview"
          >
            <Play size={30} fill="currentColor" className="ml-1" />
          </button>
        )}
        <div className="absolute inset-x-0 bottom-0 flex items-center gap-2.5 bg-gradient-to-t from-ink/90 via-ink/50 to-transparent px-3 pb-3 pt-10">
          <button
            type="button"
            onClick={() => setPlaying((value) => !value)}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border-2 border-ink bg-white text-ink transition hover:bg-sunny"
            aria-label={playing ? 'Pause preview' : 'Play preview'}
          >
            {playing ? <Pause size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" className="ml-0.5" />}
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
            }}
            className="h-1.5 w-full cursor-pointer accent-sunny"
            aria-label="Preview time"
          />
          <span className="w-9 shrink-0 text-right text-[11px] font-extrabold text-white">{formatClock(time)}</span>
        </div>
      </div>
    </div>
  );
}
