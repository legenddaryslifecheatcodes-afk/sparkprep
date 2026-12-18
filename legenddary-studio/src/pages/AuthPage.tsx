import { useEffect, useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, Eye, EyeOff, Loader2, Play, Sparkles } from 'lucide-react';
import { Brand } from '../components/Brand.js';
import { CharacterCanvas } from '../components/CharacterCanvas.js';
import { useAuth } from '../context/AuthContext.js';
import { starterCharacters } from '../../shared/characterOptions.js';

interface AuthPageProps {
  mode: 'login' | 'signup';
}

const highlights = [
  'Start with two friendly starter characters',
  'Write a story or paste your own',
  'Download a 1080p cartoon video',
  'No drawing or editing skills needed',
];

export function AuthPage({ mode }: AuthPageProps) {
  const isSignup = mode === 'signup';
  const navigate = useNavigate();
  const location = useLocation();
  const { user, loading, signIn, signUp, enterDemo } = useAuth();
  const from = (location.state as { from?: string } | null)?.from || '/studio';

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [demoBusy, setDemoBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Starter characters for the decorative panel (computed once per mount).
  const [starters] = useState(() => starterCharacters());

  useEffect(() => {
    if (!loading && user) navigate(from, { replace: true });
  }, [loading, user, from, navigate]);

  useEffect(() => {
    setError(null);
  }, [mode]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    const cleanEmail = email.trim().toLowerCase();
    if (isSignup && !name.trim()) {
      setError('Add your name.');
      return;
    }
    if (!cleanEmail || !cleanEmail.includes('@') || cleanEmail.startsWith('@') || cleanEmail.endsWith('@')) {
      setError('Enter a valid email address.');
      return;
    }
    if (!isSignup && !password) {
      setError('Enter your password.');
      return;
    }
    if (isSignup && password.length < 8) {
      setError('Use at least 8 characters for your password.');
      return;
    }
    setBusy(true);
    try {
      if (isSignup) {
        await signUp({ name: name.trim(), email: cleanEmail, password });
      } else {
        await signIn({ email: cleanEmail, password });
      }
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const handleDemo = async () => {
    setError(null);
    setDemoBusy(true);
    try {
      await enterDemo();
      navigate('/studio', { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'I could not open the demo right now. Please try again.');
    } finally {
      setDemoBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr,1fr]">
      {/* Decorative side (desktop) */}
      <aside className="relative hidden overflow-hidden bg-violet p-10 text-white lg:flex lg:flex-col">
        <div aria-hidden className="pointer-events-none absolute inset-0">
          <div className="absolute -right-20 -top-16 h-72 w-72 rounded-full bg-coral/70 blur-2xl" />
          <div className="absolute -left-16 bottom-24 h-72 w-72 rounded-full bg-sky/50 blur-3xl" />
          <div className="absolute inset-0 opacity-[0.07]" style={{ backgroundImage: 'radial-gradient(#fff 1.5px, transparent 1.5px)', backgroundSize: '26px 26px' }} />
        </div>
        <div className="relative">
          <Brand tone="light" size="lg" />
        </div>
        <div className="relative my-auto max-w-lg py-10">
          <span className="inline-flex items-center gap-2 rounded-full border-2 border-white/25 bg-white/10 px-4 py-1.5 text-sm font-extrabold">
            <Sparkles size={15} className="text-sunny" /> Cartoon maker for everyone
          </span>
          <h1 className="mt-5 text-balance font-display text-4xl font-bold leading-[1.08] xl:text-5xl">
            Make cartoons without a single drawing lesson.
          </h1>
          <ul className="mt-7 space-y-3">
            {highlights.map((item) => (
              <li key={item} className="flex items-center gap-3 text-lg font-bold text-white/90">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 border-ink bg-sunny text-ink">
                  <ArrowRight size={15} />
                </span>
                {item}
              </li>
            ))}
          </ul>
          <div className="relative mt-10 flex items-end justify-center gap-2 rounded-[32px] border-2 border-ink/20 bg-cream/95 px-6 pt-5 shadow-card">
            <div aria-hidden className="absolute -top-4 left-6 rotate-[-4deg] rounded-xl border-2 border-ink bg-sunny px-3 py-1.5 font-display text-sm font-semibold text-ink shadow-pop-sm">
              Say hi to Maya and Taco!
            </div>
            <CharacterCanvas character={starters[0]} size={420} animate gesture="wave" className="h-auto w-[44%] max-w-[210px]" />
            <CharacterCanvas character={starters[1]} size={420} animate gesture="cheer" className="h-auto w-[44%] max-w-[210px]" />
          </div>
        </div>
        <p className="relative text-sm font-bold text-white/60">Legenddary Studio · Turn your idea into a cartoon</p>
      </aside>

      {/* Form side */}
      <div className="flex flex-col px-4 py-5 sm:px-8">
        <div className="flex items-center justify-between lg:justify-end">
          <span className="lg:hidden">
            <Brand size="sm" />
          </span>
          <Link to="/" className="btn btn-ghost btn-sm">
            Back to home
          </Link>
        </div>

        <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-8">
          <div className="card p-6 sm:p-8">
            <span className="text-sm font-extrabold uppercase tracking-[0.16em] text-violet">
              {isSignup ? 'Free account' : 'Welcome back'}
            </span>
            <h2 className="mt-1 font-display text-3xl font-bold text-ink">{isSignup ? 'Join Legenddary Studio' : 'Sign in to your studio'}</h2>
            <p className="mt-2 font-semibold text-ink/60">
              {isSignup ? 'Create your account and meet your starter characters.' : 'Pick up your characters, stories and videos.'}
            </p>

            <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
              {isSignup && (
                <div>
                  <label className="label" htmlFor="auth-name">
                    Your name
                  </label>
                  <input
                    id="auth-name"
                    className="input"
                    type="text"
                    autoComplete="name"
                    placeholder="e.g. Sam"
                    value={name}
                    maxLength={50}
                    onChange={(event) => setName(event.target.value)}
                  />
                </div>
              )}
              <div>
                <label className="label" htmlFor="auth-email">
                  Email
                </label>
                <input
                  id="auth-email"
                  className="input"
                  type="email"
                  autoComplete="email"
                  placeholder="you@example.com"
                  value={email}
                  maxLength={120}
                  onChange={(event) => setEmail(event.target.value)}
                />
              </div>
              <div>
                <label className="label" htmlFor="auth-password">
                  Password
                </label>
                <div className="relative">
                  <input
                    id="auth-password"
                    className="input pr-20"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete={isSignup ? 'new-password' : 'current-password'}
                    placeholder={isSignup ? 'At least 8 characters' : 'Your password'}
                    value={password}
                    maxLength={100}
                    onChange={(event) => setPassword(event.target.value)}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((value) => !value)}
                    className="absolute inset-y-0 right-2 my-auto inline-flex h-9 items-center gap-1 rounded-xl px-2.5 text-sm font-extrabold text-ink/55 hover:bg-ink/5 hover:text-ink"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                    {showPassword ? 'Hide' : 'Show'}
                  </button>
                </div>
                {isSignup && <p className="mt-1.5 text-xs font-semibold text-ink/45">Use 8 or more characters. Your password is stored scrambled, never as plain text.</p>}
              </div>

              {error && (
                <div className="alert-error" role="alert">
                  {error}
                </div>
              )}

              <button type="submit" disabled={busy} className="btn btn-primary w-full !py-3.5 !text-lg">
                {busy && <Loader2 size={18} className="animate-spin" />}
                {busy ? (isSignup ? 'Creating your account...' : 'Signing in...') : isSignup ? 'Create my free account' : 'Sign in'}
              </button>
            </form>

            <div className="my-5 flex items-center gap-3 text-xs font-extrabold uppercase tracking-wide text-ink/35">
              <span className="h-px flex-1 bg-ink/10" /> or <span className="h-px flex-1 bg-ink/10" />
            </div>

            <button type="button" onClick={handleDemo} disabled={demoBusy} className="btn btn-sunny w-full">
              {demoBusy ? <Loader2 size={17} className="animate-spin" /> : <Play size={17} fill="currentColor" />}
              {demoBusy ? 'Opening the demo...' : 'Try the demo — no sign-up needed'}
            </button>
            <p className="mt-2 text-center text-xs font-semibold text-ink/45">
              Each visitor gets a private demo with Maya and Taco. It is cleared after 24 hours.
            </p>

            <p className="mt-6 text-center text-sm font-bold text-ink/60">
              {isSignup ? 'Already have an account?' : 'New to Legenddary Studio?'}{' '}
              <Link to={isSignup ? '/login' : '/signup'} state={location.state} className="text-violet underline decoration-2 underline-offset-2 hover:text-violet-dark">
                {isSignup ? 'Sign in' : 'Create a free account'}
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
