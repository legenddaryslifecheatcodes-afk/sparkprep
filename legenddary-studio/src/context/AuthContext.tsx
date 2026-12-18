import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import type { FeatureFlags, User } from '../../shared/types.js';
import { api } from '../lib/api.js';

const DEFAULT_FEATURES: FeatureFlags = {
  aiScripts: false,
  naturalVoices: false,
  scriptModel: 'gemini-2.5-flash',
  voiceProvider: 'builtin-cartoon',
};

interface AuthContextValue {
  user: User | null;
  features: FeatureFlags;
  loading: boolean;
  signIn: (input: { email: string; password: string }) => Promise<void>;
  signUp: (input: { name: string; email: string; password: string }) => Promise<void>;
  enterDemo: () => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [features, setFeatures] = useState<FeatureFlags>(DEFAULT_FEATURES);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    api
      .me()
      .then((result) => {
        if (!alive) return;
        setUser(result.user);
        setFeatures(result.features);
      })
      .catch(() => {
        // Not signed in, or the server is not reachable yet. The pages explain what to do.
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  const signIn = useCallback(async (input: { email: string; password: string }) => {
    const result = await api.login(input);
    setUser(result.user);
    setFeatures(result.features);
  }, []);

  const signUp = useCallback(async (input: { name: string; email: string; password: string }) => {
    const result = await api.register(input);
    setUser(result.user);
    setFeatures(result.features);
  }, []);

  const enterDemo = useCallback(async () => {
    const result = await api.demo();
    setUser(result.user);
    setFeatures(result.features);
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // The local session is cleared even if the network call fails.
    }
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, features, loading, signIn, signUp, enterDemo, signOut }),
    [user, features, loading, signIn, signUp, enterDemo, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}
