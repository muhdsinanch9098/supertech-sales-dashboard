import { createContext, useContext, useEffect, type ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { ApiError, api, setCsrfToken, setUnauthorizedHandler } from '../api/client';
import type { Me } from '../api/types';

interface AuthCtx { me: Me; logout: () => Promise<void> }
const Ctx = createContext<AuthCtx | null>(null);
/** Provides the authenticated user and logout action; throws outside an authenticated AuthGate. */
export const useAuth = () => {
  const c = useContext(Ctx);
  if (!c) throw new Error('useAuth outside provider');
  return c;
};

/** Renders fallback during the session check, onUnauth for a 401, and children only after authentication. */
export function AuthGate({ children, fallback, onUnauth }: { children: ReactNode; fallback: ReactNode; onUnauth: ReactNode }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ['me'], retry: false, staleTime: 5 * 60_000,
    queryFn: async () => { const m = await api.get<Me>('/auth/me'); setCsrfToken(m.csrf_token); return m; },
  });
  useEffect(() => {
    setUnauthorizedHandler(() => { qc.clear(); setCsrfToken(null); nav('/login', { replace: true }); });
    return () => setUnauthorizedHandler(null);
  }, [nav, qc]);

  if (q.isLoading) return <>{fallback}</>;
  if (q.isError) {
    if (q.error instanceof ApiError && q.error.status === 401) return <>{onUnauth}</>;
    return (
      <div className="p-8 text-center" role="alert">
        <p className="mb-3 text-ink">Could not reach the server.</p>
        <button className="btn" onClick={() => q.refetch()}>Retry</button>
      </div>
    );
  }
  /** Clears local session state and returns to login even if server logout fails. */
  const logout = async () => {
    try { await api.post('/auth/logout'); } finally { setCsrfToken(null); qc.clear(); nav('/login', { replace: true }); }
  };
  return <Ctx.Provider value={{ me: q.data!, logout }}>{children}</Ctx.Provider>;
}
