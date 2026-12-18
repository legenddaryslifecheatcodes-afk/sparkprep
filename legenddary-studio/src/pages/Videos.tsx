import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Download,
  ExternalLink,
  Film,
  Loader2,
  Plus,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import type { BackgroundId, VideoRecord } from '../../shared/types.js';
import { api } from '../lib/api.js';
import { formatBytes, formatDate } from '../lib/format.js';

const BACKGROUND_LABELS: Record<BackgroundId, string> = {
  city: 'City',
  kitchen: 'Kitchen',
  jungle: 'Jungle',
  beach: 'Beach',
  school: 'School',
};

export function VideosPage() {
  const [videos, setVideos] = useState<VideoRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const result = await api.listVideos();
      setVideos(result.videos);
      if (!silent) setError(null);
    } catch (err) {
      if (!silent) setError(err instanceof Error ? err.message : 'I could not load your videos. Please try again.');
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const anyActive = videos.some((video) => video.status === 'queued' || video.status === 'processing');

  // Refresh while a video is being made in the background.
  useEffect(() => {
    if (!anyActive) return;
    const timer = window.setInterval(() => {
      void load(true);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [anyActive, load]);

  const handleRetry = async (video: VideoRecord) => {
    setBusyId(video.id);
    setActionError(null);
    try {
      await api.retryVideo(video.id);
      await load(true);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'I could not try again right now. Please try later.');
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (video: VideoRecord) => {
    if (!window.confirm(`Delete “${video.title}”? The video file will be removed and this cannot be undone.`)) return;
    setBusyId(video.id);
    setActionError(null);
    try {
      await api.deleteVideo(video.id);
      setVideos((list) => list.filter((item) => item.id !== video.id));
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'I could not delete this video. Please try again.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 pb-16 pt-6 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-extrabold uppercase tracking-[0.18em] text-violet">Your videos</p>
          <h1 className="mt-1 font-display text-3xl font-bold tracking-tight text-ink sm:text-4xl">My videos</h1>
          <p className="mt-2 max-w-2xl text-base font-semibold text-ink/55">
            Every cartoon you make in the Studio is saved here. Watch it, download the MP4, or delete videos you no longer need.
          </p>
        </div>
        <Link to="/studio" className="btn btn-primary">
          <Plus size={19} /> New cartoon
        </Link>
      </div>

      {error && (
        <div className="alert-error mt-5" role="alert">
          <span className="flex-1">{error}</span>
          <button type="button" onClick={() => void load()} className="shrink-0 underline">
            Try again
          </button>
        </div>
      )}
      {actionError && (
        <div className="alert-error mt-4" role="alert">
          <span className="flex-1">{actionError}</span>
          <button type="button" onClick={() => setActionError(null)} className="shrink-0 underline">
            Dismiss
          </button>
        </div>
      )}

      {loading ? (
        <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3" aria-label="Loading videos">
          {[0, 1, 2].map((item) => (
            <div key={item} className="card animate-pulse p-3">
              <div className="aspect-video rounded-2xl bg-violet-soft/60" />
              <div className="mt-3 h-5 w-2/3 rounded-full bg-ink/10" />
              <div className="mt-2 h-3 w-1/2 rounded-full bg-ink/5" />
              <div className="mt-4 h-9 rounded-xl bg-ink/5" />
            </div>
          ))}
        </div>
      ) : videos.length === 0 && !error ? (
        <div className="card mt-6 flex flex-col items-center justify-center px-6 py-14 text-center">
          <span className="flex h-16 w-16 items-center justify-center rounded-2xl border-2 border-ink bg-violet-soft text-violet shadow-pop-sm">
            <Film size={30} />
          </span>
          <h2 className="mt-4 font-display text-2xl font-semibold">No cartoons yet</h2>
          <p className="mx-auto mt-2 max-w-md font-semibold text-ink/55">
            Pick your characters, write a short story and make your first 1080p cartoon. It will show up here when it is ready.
          </p>
          <Link to="/studio" className="btn btn-primary mt-5">
            <Plus size={18} /> Make your first cartoon
          </Link>
        </div>
      ) : (
        <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {videos.map((video) => {
            const active = video.status === 'queued' || video.status === 'processing';
            const busy = busyId === video.id;
            return (
              <article key={video.id} className="card flex flex-col p-3">
                <div className="relative flex aspect-video items-center justify-center overflow-hidden rounded-2xl border-2 border-ink/10 bg-ink">
                  {video.status === 'done' && video.hasFile ? (
                    <video
                      src={api.videoFileUrl(video.id)}
                      controls
                      playsInline
                      preload="metadata"
                      className={`h-full w-full ${video.aspect === '9:16' ? 'object-contain' : 'object-cover'}`}
                    >
                      Your browser cannot play this video.
                    </video>
                  ) : active ? (
                    <div className="flex h-full w-full flex-col items-center justify-center gap-2 bg-gradient-to-br from-violet to-[#7C5CFF] px-5 text-center text-white">
                      <Loader2 size={26} className="animate-spin" />
                      <p className="font-display text-lg font-semibold">{video.stage || 'Making your cartoon'}</p>
                      <div className="h-2.5 w-full max-w-[220px] overflow-hidden rounded-full bg-white/25">
                        <div className="h-full rounded-full bg-sunny transition-all duration-700" style={{ width: `${Math.max(4, video.progress)}%` }} />
                      </div>
                      <p className="text-xs font-extrabold text-white/80">{video.progress}% · This page updates by itself</p>
                    </div>
                  ) : (
                    <div className="flex h-full w-full flex-col items-center justify-center gap-2 bg-[#FFF0EB] px-5 text-center text-[#A3331B]">
                      <AlertCircle size={28} />
                      <p className="font-display text-lg font-semibold">This video did not finish</p>
                      <p className="line-clamp-2 text-xs font-bold text-[#A3331B]/75">{video.error || 'Something went wrong while making it.'}</p>
                    </div>
                  )}
                  {video.status === 'done' && (
                    <span className="absolute left-2 top-2 rounded-full border-2 border-ink bg-mint px-2.5 py-0.5 text-[11px] font-extrabold text-white shadow-pop-sm">
                      Ready
                    </span>
                  )}
                </div>

                <div className="flex flex-1 flex-col px-1 pt-3">
                  <h2 className="truncate font-display text-xl font-semibold text-ink" title={video.title}>
                    {video.title}
                  </h2>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px] font-extrabold text-ink/55">
                    <span className="rounded-full border-2 border-ink/10 bg-cream px-2.5 py-0.5">{video.duration}s</span>
                    <span className="rounded-full border-2 border-ink/10 bg-cream px-2.5 py-0.5">
                      {video.aspect === '16:9' ? 'YouTube 16:9' : 'Shorts 9:16'}
                    </span>
                    <span className="rounded-full border-2 border-ink/10 bg-cream px-2.5 py-0.5">{BACKGROUND_LABELS[video.backgroundId] ?? video.backgroundId}</span>
                    {video.fileBytes ? (
                      <span className="rounded-full border-2 border-ink/10 bg-cream px-2.5 py-0.5">{formatBytes(video.fileBytes)}</span>
                    ) : null}
                  </div>
                  <p className="mt-2 text-xs font-bold text-ink/40">Made on {formatDate(video.createdAt)}</p>

                  <div className="mt-auto flex flex-wrap items-center gap-2 pt-4">
                    {video.status === 'done' && video.hasFile && (
                      <>
                        <a href={api.videoFileUrl(video.id, true)} download className="btn btn-primary btn-sm">
                          <Download size={15} /> Download
                        </a>
                        <a href={api.videoFileUrl(video.id)} target="_blank" rel="noreferrer" className="btn btn-outline btn-sm">
                          <ExternalLink size={14} /> Open
                        </a>
                      </>
                    )}
                    {video.status === 'failed' && (
                      <button type="button" onClick={() => void handleRetry(video)} disabled={busy} className="btn btn-primary btn-sm">
                        {busy ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
                        {busy ? 'Trying again...' : 'Try again'}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => void handleDelete(video)}
                      disabled={active || busy}
                      className="btn btn-ghost btn-sm !text-ink/55 hover:!text-[#A3331B] disabled:!text-ink/25"
                      title={active ? 'Wait until the video finishes, then delete it.' : 'Delete this video'}
                    >
                      {busy && video.status !== 'failed' ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />}
                      Delete
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
