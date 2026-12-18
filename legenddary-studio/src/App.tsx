import type { ReactNode } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AppShell } from './components/AppShell.js';
import { BrandMark } from './components/Brand.js';
import { useAuth } from './context/AuthContext.js';
import { AuthPage } from './pages/AuthPage.js';
import { CharactersPage } from './pages/Characters.js';
import { Landing } from './pages/Landing.js';
import { NotFound } from './pages/NotFound.js';
import { Studio } from './pages/Studio.js';
import { VideosPage } from './pages/Videos.js';

function FullLoader() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-3">
      <BrandMark className="h-14 w-14 animate-bounce" />
      <p className="font-display text-lg font-semibold text-ink/60">Opening your studio...</p>
    </div>
  );
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <FullLoader />;
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/signup" element={<AuthPage mode="signup" />} />
      <Route
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route path="/studio" element={<Studio />} />
        <Route path="/characters" element={<CharactersPage />} />
        <Route path="/videos" element={<VideosPage />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
