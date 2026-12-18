import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { TokenSource } from '../api/client';
import type { AuthClient } from './authClient';

export type AuthStatus = 'initializing' | 'authenticated' | 'expired' | 'error';

export interface AuthContextValue {
  status: AuthStatus;
  tokens: TokenSource;
  login(): void;
  logout(): void;
  markExpired(): void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Owns the login state. Identity and roles are NOT kept here: they come from GET /api/v1/me, so the backend
 * stays the authority (see useCurrentUser).
 */
export function AuthProvider({ client, children }: { client: AuthClient; children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('initializing');
  const statusRef = useRef(status);
  statusRef.current = status;

  const markExpired = useCallback(() => {
    if (statusRef.current === 'authenticated') setStatus('expired');
  }, []);

  useEffect(() => {
    let cancelled = false;
    client.onSessionLost(markExpired);
    client.init().then(
      (ok) => { if (!cancelled) setStatus(ok ? 'authenticated' : 'expired'); },
      () => { if (!cancelled) setStatus('error'); },
    );
    return () => { cancelled = true; };
  }, [client, markExpired]);

  const tokens = useMemo<TokenSource>(() => ({
    getToken: () => client.getToken(30),
    refreshToken: () => client.refresh(),
    onSessionExpired: markExpired,
  }), [client, markExpired]);

  const value = useMemo<AuthContextValue>(() => ({
    status,
    tokens,
    login: () => { void client.login(); },
    logout: () => { void client.logout(); },
    markExpired,
  }), [status, tokens, client, markExpired]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}
