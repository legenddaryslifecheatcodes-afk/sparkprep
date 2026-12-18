import { Link } from 'react-router-dom';
import { ArrowLeft, Film } from 'lucide-react';
import { Brand } from '../components/Brand.js';

export function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center px-4 text-center">
      <Brand size="lg" />
      <div className="card mt-6 max-w-lg px-6 py-10 sm:px-10">
        <span className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl border-2 border-ink bg-violet-soft text-violet shadow-pop-sm">
          <Film size={30} />
        </span>
        <p className="mt-4 text-sm font-extrabold uppercase tracking-[0.2em] text-violet">404</p>
        <h1 className="mt-1 font-display text-3xl font-bold">This page took a wrong turn.</h1>
        <p className="mt-3 font-semibold text-ink/60">The page you were looking for is not here. Head back home and keep making cartoons.</p>
        <Link to="/" className="btn btn-primary mt-6">
          <ArrowLeft size={17} /> Back to home
        </Link>
      </div>
    </div>
  );
}
