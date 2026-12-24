import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';
import { bridgeAdapter, type MatnBridgeAdapter } from '../api/bridge';
import type { AuthStatusResponse } from '../api/ceTypes';
import { getErrorMessage } from '../api/errors';

export type SessionPhase = 'checking' | 'needs_setup' | 'needs_login' | 'ready' | 'error';

interface SessionContextValue {
  phase: SessionPhase;
  status: AuthStatusResponse | null;
  error: string | null;
  refreshSession: () => Promise<void>;
  setupPasscode: (passcode: string) => Promise<void>;
  loginPasscode: (passcode: string) => Promise<void>;
  logout: () => Promise<void>;
}

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({
  adapter = bridgeAdapter,
  children,
}: {
  adapter?: MatnBridgeAdapter;
  children: ReactNode;
}) {
  const [phase, setPhase] = useState<SessionPhase>('checking');
  const [status, setStatus] = useState<AuthStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refreshSession = useCallback(async () => {
    setPhase('checking');
    setError(null);
    try {
      const next = await adapter.authStatus();
      setStatus(next);
      if (!next.required || next.authenticated || next.desktop) {
        setPhase('ready');
      } else if (next.needsSetup) {
        setPhase('needs_setup');
      } else {
        setPhase('needs_login');
      }
    } catch (err) {
      setError(getErrorMessage(err, 'تعذّر التحقق من حالة الجلسة'));
      setPhase('error');
    }
  }, [adapter]);

  useEffect(() => {
    adapter.setOnUnauthorized(() => {
      setPhase('needs_login');
    });
    void refreshSession();
    return () => {
      adapter.setOnUnauthorized(null);
    };
  }, [adapter, refreshSession]);

  const setupPasscode = useCallback(async (passcode: string) => {
    setError(null);
    await adapter.setupAuth(passcode);
    await refreshSession();
  }, [adapter, refreshSession]);

  const loginPasscode = useCallback(async (passcode: string) => {
    setError(null);
    await adapter.loginAuth(passcode);
    await refreshSession();
  }, [adapter, refreshSession]);

  const logout = useCallback(async () => {
    await adapter.logoutAuth();
    await refreshSession();
  }, [adapter, refreshSession]);

  return (
    <SessionContext.Provider
      value={{
        phase,
        status,
        error,
        refreshSession,
        setupPasscode,
        loginPasscode,
        logout,
      }}
    >
      {children}
    </SessionContext.Provider>
  );
}

export function useSession(): SessionContextValue {
  const ctx = useContext(SessionContext);
  if (!ctx) {
    throw new Error('useSession must be used inside SessionProvider');
  }
  return ctx;
}
