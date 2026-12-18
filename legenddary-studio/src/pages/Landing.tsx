import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Captions,
  Clapperboard,
  Film,
  Heart,
  Image as ImageIcon,
  Loader2,
  Mic,
  Music,
  Play,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Star,
  Users,
} from 'lucide-react';
import { Brand } from '../components/Brand.js';
import { PreviewPlayer } from '../components/PreviewPlayer.js';
import { useAuth } from '../context/AuthContext.js';
import { t } from '../lib/i18n.js';
import { starterCharacters } from '../../shared/characterOptions.js';
import { writeBuiltinScript } from '../../shared/story.js';
import { buildEstimatedTimeline } from '../../shared/timeline.js';

const steps = [
  {
    number: '1',
    title: 'Pick your characters',
    text: 'Choose from your library, mix traits and clothes, or tap Surprise me. Give each character a voice and hear a sample.',
    color: 'bg-lilac',
    emoji: '🧑‍🎨',
  },
  {
    number: '2',
    title: 'Write your story',
    text: 'Type one idea and let the Story Helper draft it, or paste your own story. Edit every line, emotion and gesture.',
    color: 'bg-sunny/40',
    emoji: '✍️',
  },
  {
    number: '3',
    title: 'Pick a scene and make your video',
    text: 'Choose city, kitchen, jungle, beach or school. Pick a length and music. We add voices, captions and your 1080p MP4.',
    color: 'bg-bubble',
    emoji: '🎬',
  },
];

const features = [
  { icon: ImageIcon, title: '5 ready-made scenes', text: 'City, kitchen, jungle, beach and school. Every scene moves, with camera motion and transitions.', color: 'bg-violet-soft text-violet' },
  { icon: Mic, title: 'Voices that fit', text: 'Each character gets a voice sample. Natural voices switch on when you add a Deepgram key; cartoon voices work without one.', color: 'bg-bubble text-[#C2336B]' },
  { icon: Captions, title: 'Auto captions', text: 'Big, easy-to-read captions show who is speaking, so your video works with the sound off too.', color: 'bg-[#DDF5F1] text-[#0F7F74]' },
  { icon: Smartphone, title: 'YouTube or Shorts', text: 'Download a 1080p MP4 in 16:9 for YouTube or 9:16 for Shorts, TikTok and Reels.', color: 'bg-[#FFF3D6] text-[#8A5A00]' },
  { icon: Music, title: 'Royalty-free music', text: 'Pick upbeat, playful, adventure or cozy lofi. Every tune is made in code, so there are no licence worries.', color: 'bg-lilac text-violet-dark' },
  { icon: Users, title: 'Your own library', text: 'Save up to 60 characters. Reuse them in every story, edit them any time, and find all your videos in one place.', color: 'bg-[#E4F1FF] text-[#1C62A8]' },
];

export function Landing() {
  const navigate = useNavigate();
  const { user, enterDemo } = useAuth();
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoError, setDemoError] = useState<string | null>(null);

  const sampleTimeline = useMemo(() => {
    const characters = starterCharacters();
    const script = writeBuiltinScript({
      idea: 'A talking dog opens a taco truck',
      characters,
      duration: 15,
      backgroundId: 'city',
    });
    return buildEstimatedTimeline({
      title: script.title,
      script,
      characters,
      aspect: '16:9',
      duration: 15,
      backgroundId: 'city',
      musicId: 'upbeat',
      captions: true,
    });
  }, []);

  const handleDemo = async () => {
    setDemoError(null);
    setDemoBusy(true);
    try {
      if (user && !user.isDemo) {
        navigate('/studio');
        return;
      }
      // Refresh a demo session, or start a fresh demo if the old one expired.
      await enterDemo();
      navigate('/studio');
    } catch (error) {
      setDemoError(error instanceof Error ? error.message : 'I could not open the demo right now. Please try again.');
    } finally {
      setDemoBusy(false);
    }
  };

  return (
    <div className="min-h-screen overflow-hidden">
      {/* Decorative background */}
      <div aria-hidden className="pointer-events-none fixed inset-0 -z-10">
        <div className="absolute -left-24 top-24 h-72 w-72 rounded-full bg-lilac/70 blur-3xl" />
        <div className="absolute -right-20 top-10 h-80 w-80 rounded-full bg-bubble/80 blur-3xl" />
        <div className="absolute bottom-10 left-1/3 h-72 w-72 rounded-full bg-sunny/20 blur-3xl" />
      </div>

      {/* Header */}
      <header className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-5 sm:px-6">
        <Brand />
        <nav className="flex items-center gap-2" aria-label="Account">
          {user ? (
            <Link to="/studio" className="btn btn-primary btn-sm">
              Open Studio <ArrowRight size={15} />
            </Link>
          ) : (
            <>
              <Link to="/login" className="btn btn-ghost btn-sm">
                {t('auth.signIn')}
              </Link>
              <Link to="/signup" className="btn btn-primary btn-sm">
                {t('auth.signUp')}
              </Link>
            </>
          )}
        </nav>
      </header>

      {/* Hero */}
      <section className="mx-auto grid max-w-7xl items-center gap-10 px-4 pb-14 pt-6 sm:px-6 lg:grid-cols-[1.02fr,1fr] lg:gap-12 lg:pb-20 lg:pt-10">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full border-2 border-ink/10 bg-white px-4 py-1.5 text-sm font-extrabold text-violet shadow-pop-sm">
            <Sparkles size={15} /> {t('landing.eyebrow')}
          </span>
          <h1 className="mt-5 text-balance text-4xl font-bold leading-[1.06] tracking-tight text-ink sm:text-5xl xl:text-[4.15rem]">
            Turn your idea into a{' '}
            <span className="relative inline-block whitespace-nowrap">
              <span className="relative z-10">cartoon</span>
              <span aria-hidden className="absolute inset-x-0 bottom-1.5 z-0 h-4 -rotate-1 rounded-full bg-sunny sm:h-5" />
            </span>{' '}
            in minutes.
          </h1>
          <p className="mt-5 max-w-xl text-lg font-semibold leading-relaxed text-ink/65">{t('landing.subtitle')}</p>

          <div className="mt-7 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
            <Link to={user ? '/studio' : '/signup'} className="btn btn-primary !px-6 !py-3.5 !text-lg">
              <Star size={19} fill="currentColor" /> {t('landing.cta.start')}
            </Link>
            <button type="button" onClick={handleDemo} disabled={demoBusy} className="btn btn-sunny !px-6 !py-3.5 !text-lg">
              {demoBusy ? <Loader2 size={19} className="animate-spin" /> : <Play size={19} fill="currentColor" />}
              {demoBusy ? 'Opening the demo...' : t('landing.cta.demo')}
            </button>
          </div>
          {demoError && (
            <div className="alert-error mt-4 max-w-xl" role="alert">
              {demoError}
            </div>
          )}
          <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm font-bold text-ink/55">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-mint" /> Free account
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-coral" /> 1080p MP4 download
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-sky" /> Works on phone and computer
            </span>
          </div>

          <div className="mt-8 flex flex-wrap gap-2.5">
            <Link to="/signup" className="chip !border-ink/15 !bg-white !px-4 !py-2 !text-[13px] hover:!border-violet">
              <Sparkles size={14} className="text-violet" /> Story Helper
            </Link>
            <span className="chip !border-ink/15 !bg-white !px-4 !py-2 !text-[13px]">
              <Clapperboard size={14} className="text-coral" /> 15s · 30s · 60s · 90s
            </span>
            <span className="chip !border-ink/15 !bg-white !px-4 !py-2 !text-[13px]">
              <Heart size={14} className="text-[#C2336B]" /> Characters for everyone
            </span>
          </div>
        </div>

        {/* Live sample cartoon */}
        <div className="relative">
          <div aria-hidden className="absolute -left-5 -top-5 z-20 hidden rotate-[-5deg] rounded-2xl border-2 border-ink/10 bg-white px-4 py-2.5 font-display text-sm font-semibold text-ink shadow-soft sm:block">
            No drawing skills needed ✨
          </div>
          <div aria-hidden className="absolute -bottom-5 -right-3 z-20 hidden rotate-[4deg] items-center gap-2 rounded-2xl border-2 border-ink bg-sunny px-4 py-2.5 font-display text-sm font-semibold text-ink shadow-pop sm:flex">
            <Film size={16} /> Ready in about a minute
          </div>
          <div aria-hidden className="absolute inset-0 -rotate-2 rounded-[34px] border-2 border-ink/10 bg-lilac" />
          <div className="relative rounded-[30px] border-2 border-ink/15 bg-paper p-3 shadow-card sm:p-4">
            <PreviewPlayer timeline={sampleTimeline} autoPlay aspect="16:9" />
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 px-1">
              <span className="inline-flex items-center gap-2 text-sm font-extrabold text-ink/70">
                <span className="relative flex h-2.5 w-2.5">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-mint opacity-60" />
                  <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-mint" />
                </span>
                Live sample: “Talking Dog Opens a Taco Truck”
              </span>
              <span className="rounded-full bg-violet-soft px-2.5 py-1 text-[11px] font-extrabold uppercase tracking-wide text-violet-dark">15s · 16:9</span>
            </div>
          </div>
        </div>
      </section>

      {/* Steps */}
      <section id="how" className="mx-auto max-w-7xl scroll-mt-6 px-4 py-12 sm:px-6 lg:py-16">
        <div className="mx-auto max-w-2xl text-center">
          <span className="text-sm font-extrabold uppercase tracking-[0.18em] text-violet">How it works</span>
          <h2 className="mt-2 section-title !text-3xl sm:!text-4xl">{t('landing.steps.title')}</h2>
          <p className="mt-3 text-lg font-semibold text-ink/60">No timeline, no keyframes, no software to learn. Just your idea and three simple steps.</p>
        </div>
        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {steps.map((step) => (
            <article key={step.number} className="card relative overflow-hidden p-6">
              <div aria-hidden className={`absolute -right-8 -top-8 h-28 w-28 rounded-full ${step.color}`} />
              <div className="relative flex items-center gap-3">
                <span className="flex h-11 w-11 items-center justify-center rounded-2xl border-2 border-ink bg-sunny font-display text-xl font-bold shadow-pop-sm">
                  {step.number}
                </span>
                <span className="text-3xl" aria-hidden>
                  {step.emoji}
                </span>
              </div>
              <h3 className="relative mt-4 font-display text-xl font-semibold">{step.title}</h3>
              <p className="relative mt-2 font-semibold leading-relaxed text-ink/60">{step.text}</p>
            </article>
          ))}
        </div>
      </section>

      {/* Features */}
      <section className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:py-16">
        <div className="mx-auto max-w-2xl text-center">
          <span className="text-sm font-extrabold uppercase tracking-[0.18em] text-violet">Made for easy videos</span>
          <h2 className="mt-2 section-title !text-3xl sm:!text-4xl">Everything you need for a great cartoon</h2>
          <p className="mt-3 text-lg font-semibold text-ink/60">Open the Studio, make a story and download a video you will be happy to share.</p>
        </div>
        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((feature) => {
            const Icon = feature.icon;
            return (
              <article key={feature.title} className="card flex gap-4 p-5">
                <span className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${feature.color}`}>
                  <Icon size={23} />
                </span>
                <div>
                  <h3 className="font-display text-lg font-semibold">{feature.title}</h3>
                  <p className="mt-1 text-sm font-semibold leading-relaxed text-ink/60">{feature.text}</p>
                </div>
              </article>
            );
          })}
        </div>
      </section>

      {/* Honest note + safety */}
      <section className="mx-auto max-w-7xl px-4 pb-16 sm:px-6">
        <div className="grid gap-5 lg:grid-cols-2">
          <div className="card bg-gradient-to-br from-violet-soft to-white p-6 sm:p-8">
            <span className="flex h-11 w-11 items-center justify-center rounded-2xl border-2 border-ink bg-violet text-white shadow-pop-sm">
              <Sparkles size={21} />
            </span>
            <h3 className="mt-4 section-title !text-2xl">Works right away, with or without API keys</h3>
            <p className="mt-2 font-semibold leading-relaxed text-ink/65">
              Every new account gets two starter characters, Maya and Taco. The built-in story writer and cartoon voices work with no setup.
              When you add a Google AI key and a Deepgram key, you also get AI-drafted scripts and natural voices.
            </p>
            <button type="button" onClick={handleDemo} disabled={demoBusy} className="btn btn-primary mt-5">
              {demoBusy ? <Loader2 size={17} className="animate-spin" /> : <Play size={17} fill="currentColor" />}
              Try the demo with Maya and Taco
            </button>
          </div>
          <div className="card bg-gradient-to-br from-[#FFF7DC] to-white p-6 sm:p-8">
            <span className="flex h-11 w-11 items-center justify-center rounded-2xl border-2 border-ink bg-sunny text-ink shadow-pop-sm">
              <ShieldCheck size={22} />
            </span>
            <h3 className="mt-4 section-title !text-2xl">Kind by design</h3>
            <p className="mt-2 font-semibold leading-relaxed text-ink/65">
              Every idea, pasted story and finished script is checked for unsafe content. We do not allow sexual content, hate, graphic violence,
              real-person impersonation or dangerous instructions.
            </p>
            <p className="mt-3 font-semibold leading-relaxed text-ink/65">
              Characters of every skin tone, heritage, body, age and ability can be heroes, chefs, scientists or anything else. Hair and clothes are
              never locked to a heritage, so everyone can make a character that feels like home.
            </p>
          </div>
        </div>
      </section>

      {/* Final CTA */}
      <section className="mx-auto max-w-7xl px-4 pb-16 sm:px-6">
        <div className="overflow-hidden rounded-[32px] border-2 border-ink bg-violet px-6 py-10 text-center text-white shadow-pop sm:px-10 sm:py-12">
          <div className="mx-auto max-w-2xl">
            <span className="inline-flex items-center gap-2 rounded-full border-2 border-ink bg-sunny px-4 py-1.5 text-sm font-extrabold text-ink">
              <Star size={15} fill="currentColor" /> Your first cartoon is minutes away
            </span>
            <h2 className="mt-4 text-balance font-display text-3xl font-bold sm:text-4xl">What will you and your characters make today?</h2>
            <p className="mt-3 text-lg font-semibold text-white/80">Start with a silly idea. Finish with a cartoon video you can share.</p>
            <div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row">
              <Link to={user ? '/studio' : '/signup'} className="btn btn-sunny !px-6 !py-3.5 !text-lg">
                {t('landing.cta.start')} <ArrowRight size={18} />
              </Link>
              <button type="button" onClick={handleDemo} disabled={demoBusy} className="btn border-white bg-white/10 !px-6 !py-3.5 !text-lg text-white hover:bg-white/20">
                {demoBusy ? <Loader2 size={18} className="animate-spin" /> : <Play size={18} fill="currentColor" />}
                {t('landing.cta.demo')}
              </button>
            </div>
          </div>
        </div>
      </section>

      <footer className="border-t-2 border-ink/5 bg-paper/70">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-4 py-7 sm:flex-row sm:px-6">
          <Brand size="sm" />
          <p className="text-sm font-bold text-ink/50">Turn your idea into a cartoon. Made for everyone.</p>
          <div className="flex items-center gap-4 text-sm font-extrabold text-ink/55">
            <Link to="/login" className="hover:text-violet">
              {t('auth.signIn')}
            </Link>
            <Link to="/signup" className="hover:text-violet">
              {t('auth.signUp')}
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
