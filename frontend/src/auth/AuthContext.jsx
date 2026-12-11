/* eslint-disable react-refresh/only-export-components */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import * as api from '../api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const clear = useCallback(() => {
    api.setAccessToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function bootstrap() {
      const hash = window.location.hash || '';
      const callback = hash.match(/code=([^&]+)/);
      if (hash.startsWith('#/auth/callback') && callback) {
        try {
          const data = await api.exchangeOAuthCode(decodeURIComponent(callback[1]));
          if (!cancelled) setUser(data.user);
          window.location.hash = '#/dashboard';
        } catch (err) {
          if (!cancelled) setError(err.message);
        }
      } else {
        try {
          const data = await api.refreshSession();
          if (!cancelled) setUser(data.user);
        } catch {
          // No refresh cookie: the visitor is simply signed out.
        }
      }
      if (!cancelled) setLoading(false);
    }
    bootstrap();
    const onUnauthorized = () => clear();
    window.addEventListener('laycall:unauthorized', onUnauthorized);
    return () => {
      cancelled = true;
      window.removeEventListener('laycall:unauthorized', onUnauthorized);
    };
  }, [clear]);

  const login = useCallback(async (email, password) => {
    const data = await api.login(email, password);
    setUser(data.user);
    setError(null);
    return data;
  }, []);

  const register = useCallback(async (email, password, displayName) => {
    const data = await api.register(email, password, displayName);
    setUser(data.user);
    setError(null);
    return data;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      clear();
      window.location.hash = '#/interviews';
    }
  }, [clear]);

  const value = useMemo(
    () => ({ user, loading, error, setError, login, register, logout, refresh: api.getMe, setUser }),
    [user, loading, error, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}