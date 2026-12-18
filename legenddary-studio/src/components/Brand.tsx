import { useId } from 'react';
import { Link } from 'react-router-dom';

export function BrandMark({ className = 'h-9 w-9' }: { className?: string }) {
  const rawId = useId();
  const id = `ldg${rawId.replace(/[^a-zA-Z0-9]/g, '')}`;
  return (
    <svg viewBox="0 0 64 64" className={className} role="img" aria-label="Legenddary Studio logo">
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#7B5CFF" />
          <stop offset="55%" stopColor="#5B3DF5" />
          <stop offset="100%" stopColor="#FF6B4A" />
        </linearGradient>
      </defs>
      <rect x="3" y="3" width="58" height="58" rx="17" fill={`url(#${id})`} stroke="#1B1740" strokeWidth="3.5" />
      <path d="M19 18.5 H31.5 V38.5 H44 V48 H19 Z" fill="#FFFDF8" stroke="#1B1740" strokeWidth="3" strokeLinejoin="round" />
      <path
        d="M40.5 11.5 L43.6 18.4 L50.5 21.5 L43.6 24.6 L40.5 31.5 L37.4 24.6 L30.5 21.5 L37.4 18.4 Z"
        fill="#FFC83D"
        stroke="#1B1740"
        strokeWidth="2.4"
        strokeLinejoin="round"
        transform="translate(2 2)"
      />
    </svg>
  );
}

interface BrandProps {
  to?: string;
  tone?: 'dark' | 'light';
  size?: 'sm' | 'md' | 'lg';
  showWord?: boolean;
}

export function Brand({ to = '/', tone = 'dark', size = 'md', showWord = true }: BrandProps) {
  const mark = size === 'lg' ? 'h-12 w-12' : size === 'sm' ? 'h-8 w-8' : 'h-10 w-10';
  const text = size === 'lg' ? 'text-2xl sm:text-3xl' : size === 'sm' ? 'text-lg' : 'text-xl sm:text-2xl';
  return (
    <Link to={to} className="inline-flex shrink-0 items-center gap-2.5" aria-label="Legenddary Studio home">
      <BrandMark className={mark} />
      {showWord && (
        <span className={`font-display font-bold leading-none tracking-tight ${text} ${tone === 'light' ? 'text-white' : 'text-ink'}`}>
          Legenddary <span className={tone === 'light' ? 'text-sunny' : 'text-violet'}>Studio</span>
        </span>
      )}
    </Link>
  );
}
