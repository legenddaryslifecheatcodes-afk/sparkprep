import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Download,
  ExternalLink,
  Info,
  Loader2,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import type { VideoRecord } from '../../shared/types.js';
import { api } from '../lib/api.js';
import { formatBytes } from '../lib/format.js';

interface GenerationPanelProps {
  initial: VideoRecord;
  onEdit: () => void;
  onNew: () => void;
}

export function GenerationPanel({ initial, onEdit, onNew }: GenerationPanelProps) {
  const [video, setVideo] = useState<VideoRecord>(initial);
  const [retrying, setRetrying] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    setVideo(initial);
  }, [initial]);

  const active = video.status === 'queued' || video.status === 'processing';

  // Poll the server while the video is being made.
  useEffect(() => {
    if (!active) return;
    let alive = true;
    const videoId = video.id;
    const tick = async () => {
      try {
        const result = await api.getVideo(videoId);
        if (alive) setVideo(result.video);
      } catch {
        // A temporary network hiccup: try again on the next tick.
      }
    };
    const timer = window.setInterval(tick, 1500);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [active, video.id]);

  const handleRetry = async () => {
    setRetrying(true);
    setActionError(null);
    try {
      const result = await api.retryVideo(video.id);
      if (result.video) setVideo(result.video);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'I could not try again right now. Please try later.');
    } finally {
      setRetrying(false);
    }
  };

  if (active) {
    const progress = Math.max(3, Math.min(99, video.progress || 0));
    return (
      <section className="card overflow-hidden border-violet/25" aria-live="polite">
        <div className="bg-gradient-to-r from-violet to-[#7C5CFF] px-5 py-4 text-white sm:px-6">
          <p className="text-xs font-extrabold uppercase tracking-[0.16em] text-white/70">Making your cartoon</p>
          <h2 className="mt-1 font-display text-2xl font-semibold">{video.title}</h2>
        </div>
        <div className="p-5 sm:p-6">
          <div className="flex items-center justify-between gap-3">
            <span className="font-display text-lg font-semibold text-ink">{video.stage || 'Working on it...'}</span>
            <span className="font-display text-3xl font-bold text-violet">{video.progress}%</span>
          </div>
          <div
            className="mt-3 h-5 overflow-hidden rounded-full border-2 border-ink/10 bg-ink/[0.06]"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={video.progress}
            aria-label="Video progress"
          >
            <div
              className="h-full animate-bar-stripes rounded-full bg-[linear-gradient(135deg,#5B3DF5_25%,#8B72FF_25%,#8B72FF_50%,#5B3DF5_50%,#5B3DF5_75%,#8B72FF_75%)] bg-[length:28px_28px] transition-all duration-700"
              style={{ width: `${progress}%` }}
            />
          </div>
          <div className="mt-4 flex items-start gap-2.5 rounded-2xl bg-violet-soft px-4 py-3 text-sm font-semibold text-ink/70">
            <Info size={17} className="mt-0.5 shrink-0 text-violet" />
            <span>
              You can leave this page. Rendering keeps going, and your finished video will be waiting in My videos. Most videos take about a
              minute.
            </span>
          </div>
        </div>
      </section>
    );
  }

  if (video.status === 'failed') {
    return (
      <section className="card overflow-hidden border-coral/40" role="alert">
        <div className="bg-[#FFF0EB] px-5 py-4 sm:px-6">
          <p className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-[0.16em] text-[#A3331B]">
            <AlertCircle size={15} /> The video did not finish
          </p>
          <h2 className="mt-1 font-display text-2xl font-semibold text-ink">{video.title}</h2>
        </div>
        <div className="p-5 sm:p-6">
          <p className="font-semibold leading-relaxed text-ink/70">
            {video.error || 'Something went wrong while making your video. Your story is safe. Try again, or change the settings and make a new one.'}
          </p>
          {actionError && (
            <div className="alert-error mt-3" role="alert">
              {actionError}
            </div>
          )}
          <div className="mt-4 flex flex-wrap gap-2.5">
            <button type="button" onClick={handleRetry} disabled={retrying} className="btn btn-primary btn-sm">
              {retrying ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
              {retrying ? 'Trying again...' : 'Try again'}
            </button>
            <button type="button" onClick={onEdit} className="btn btn-outline btn-sm">
              <ArrowLeft size={15} /> Back to settings
            </button>
          </div>
        </div>
      </section>
    );
  }

  const portrait = video.aspect === '9:16';
  return (
    <section className="card overflow-hidden border-mint/50">
      <div className="flex flex-wrap items-center gap-2 bg-[#E7F8F4] px-5 py-4 sm:px-6">
        <CheckCircle2 size={22} className="text-[#0F7F74]" />
        <div>
          <p className="text-xs font-extrabold uppercase tracking-[0.16em] text-[#0F7F74]">Your cartoon is ready</p>
          <h2 className="font-display text-2xl font-semibold text-ink">{video.title}</h2>
        </div>
        <span className="ml-auto inline-flex items-center gap-1 rounded-full border-2 border-ink/10 bg-white px-3 py-1 text-xs font-extrabold text-ink/60">
          <Sparkles size={13} className="text-violet" /> Saved to My videos
        </span>
      </div>
      <div className="space-y-4 p-5 sm:p-6">
        <video
          key={video.id}
          controls
          playsInline
          preload="metadata"
          src={api.videoFileUrl(video.id)}
          className={`mx-auto w-full rounded-2xl border-2 border-ink/15 bg-ink shadow-soft ${portrait ? 'max-h-[70vh] max-w-[330px]' : 'max-h-[70vh]'}`}
        >
          Your browser cannot play this video. Use the download button below.
        </video>
        <div className="flex flex-wrap items-center gap-2">
          <span className="chip !cursor-default !bg-white !px-3 !py-1 !text-xs">1080p</span>
          <span className="chip !cursor-default !bg-white !px-3 !py-1 !text-xs">{video.aspect === '16:9' ? 'YouTube · 16:9' : 'Shorts · 9:16'}</span>
          <span className="chip !cursor-default !bg-white !px-3 !py-1 !text-xs">{video.duration} seconds</span>
          <span className="chip !cursor-default !bg-white !px-3 !py-1 !text-xs">{video.backgroundId}</span>
          {video.captions && <span className="chip !cursor-default !bg-white !px-3 !py-1 !text-xs">Captions on</span>}
          {video.fileBytes ? <span className="chip !cursor-default !bg-white !px-3 !py-1 !text-xs">{formatBytes(video.fileBytes)}</span> : null}
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <a href={api.videoFileUrl(video.id, true)} download className="btn btn-primary">
            <Download size={18} /> Download MP4
          </a>
          <a href={api.videoFileUrl(video.id)} target="_blank" rel="noreferrer" className="btn btn-outline">
            <ExternalLink size={16} /> Open in new tab
          </a>
        </div>
        <div className="flex flex-wrap items-center gap-2 border-t-2 border-ink/5 pt-4">
          <Link to="/videos" className="btn btn-outline btn-sm">
            Go to My videos
          </Link>
          <button type="button" onClick={onNew} className="btn btn-outline btn-sm">
            <Sparkles size={15} /> Make another cartoon
          </button>
          <button type="button" onClick={onEdit} className="btn btn-ghost btn-sm">
            Change settings
          </button>
        </div>
      </div>
    </section>
  );
}
