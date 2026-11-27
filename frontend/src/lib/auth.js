// Auth context: who is signed in (`me`), loaded from /api/auth/me. The token lives in an
// HttpOnly cookie, so the browser never sees it; we only keep { username, role, case }.
import { createContext, createElement, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, UNAUTHORIZED_EVENT } from '../api.js';

const AuthContext = createContext(null);

export const HOME = { admin: '/admin', applicant: '/verify' };
export const LOGIN = { admin: '/admin/login', applicant: '/login' };

export function AuthProvider({ children }) {
  // status: loading | ready | error (server unreachable)
  const [state, setState] = useState({ status: 'loading', me: null, error: null });

  const refresh = useCallback(async () => {
    try {
      const me = await api.me();
      setState({ status: 'ready', me, error: null });
      return me;
    } catch (error) {
      if (error?.status === 401) {
        setState({ status: 'ready', me: null, error: null });
        return null;
      }
      setState((s) => ({ status: s.me ? 'ready' : 'error', me: s.me, error }));
      return null;
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    const onUnauthorized = () => setState({ status: 'ready', me: null, error: null });
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

  const login = useCallback(async (username, password) => {
    const me = await api.login(username, password);
    setState({ status: 'ready', me, error: null });
    return me;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // Signing out locally is still correct if the server is unreachable.
    }
    setState({ status: 'ready', me: null, error: null });
  }, []);

  const setCase = useCallback((c) => setState((s) => (s.me ? { ...s, me: { ...s.me, case: c } } : s)), []);

  const value = useMemo(
    () => ({ ...state, refresh, login, logout, setCase }),
    [state, refresh, login, logout, setCase],
  );
  return createElement(AuthContext.Provider, { value }, children);
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}
