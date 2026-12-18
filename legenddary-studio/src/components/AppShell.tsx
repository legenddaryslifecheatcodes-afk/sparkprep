import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { Clapperboard, Film, LogOut, Users } from 'lucide-react';
import { Brand } from './Brand.js';
import { useAuth } from '../context/AuthContext.js';

const links = [
  { to: '/studio', label: 'Studio', icon: Clapperboard },
  { to: '/characters', label: 'Characters', icon: Users },
  { to: '/videos', label: 'My videos', icon: Film },
];

export function AppShell() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();

  const handleSignOut = async () => {
    await signOut();
    navigate('/');
  };

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b-2 border-ink/5 bg-cream/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3">
          <Brand to="/studio" size="sm" />
          <nav className="ml-2 hidden items-center gap-1 sm:flex" aria-label="Main">
            {links.map((link) => {
              const Icon = link.icon;
              return (
                <NavLink
                  key={link.to}
                  to={link.to}
                  className={({ isActive }) =>
                    `inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 font-display text-sm font-semibold transition ${
                      isActive ? 'bg-violet text-white shadow-pop-sm' : 'text-ink/65 hover:bg-white hover:text-ink'
                    }`
                  }
                >
                  <Icon size={16} />
                  {link.label}
                </NavLink>
              );
            })}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            {user && (
              <span className="hidden max-w-[150px] truncate text-sm font-bold text-ink/60 md:block" title={user.name}>
                Hi, {user.name.split(' ')[0]}!
              </span>
            )}
            <button type="button" onClick={handleSignOut} className="btn btn-ghost btn-sm" title="Sign out">
              <LogOut size={16} />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </div>
        <nav className="flex items-center gap-1 overflow-x-auto border-t border-ink/5 px-4 py-2 sm:hidden" aria-label="Main mobile">
          {links.map((link) => {
            const Icon = link.icon;
            return (
              <NavLink
                key={link.to}
                to={link.to}
                className={({ isActive }) =>
                  `inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-bold transition ${
                    isActive ? 'bg-violet text-white' : 'text-ink/65'
                  }`
                }
              >
                <Icon size={15} />
                {link.label}
              </NavLink>
            );
          })}
        </nav>
      </header>
      <main className="flex-1">
        <Outlet />
      </main>
      <footer className="mx-auto w-full max-w-7xl px-4 py-6 text-center text-xs font-bold text-ink/40">
        Legenddary Studio · Turn your idea into a cartoon
      </footer>
    </div>
  );
}
