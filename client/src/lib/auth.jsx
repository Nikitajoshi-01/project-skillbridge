import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, onAuthLost, refresh, setToken } from './api.js';

const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    refresh().then((d) => setUser(d.user)).catch(() => {}).finally(() => setReady(true));
    return onAuthLost(() => { setToken(null); setUser(null); });
  }, []);

  const authenticate = useCallback(async (path, body) => {
    const d = await api(path, { method: 'POST', body });
    setToken(d.accessToken);
    setUser(d.user);
  }, []);

  const value = useMemo(() => ({
    user, ready,
    login: (email, password) => authenticate('/auth/login', { email, password }),
    register: (name, email, password) => authenticate('/auth/register', { name, email, password }),
    logout: async () => { await api('/auth/logout', { method: 'POST' }).catch(() => {}); setToken(null); setUser(null); },
  }), [user, ready, authenticate]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
