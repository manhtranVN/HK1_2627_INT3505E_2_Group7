import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { getStoredToken, setStoredToken } from '../api/http';
import { mnpApi } from '../api/mnpApi';
import type { AuthTokenResponse, User } from '../api/types';

interface AuthContextValue {
  user: User | null;
  token: string | null;
  isHydrating: boolean;
  login: (email: string, password: string) => Promise<AuthTokenResponse>;
  register: (email: string, password: string, displayName: string) => Promise<AuthTokenResponse>;
  logout: () => void;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => getStoredToken());
  const [user, setUser] = useState<User | null>(null);
  const [isHydrating, setIsHydrating] = useState<boolean>(() => Boolean(getStoredToken()));

  const refreshProfile = useCallback(async () => {
    const activeToken = getStoredToken();
    if (!activeToken) {
      setToken(null);
      setUser(null);
      setIsHydrating(false);
      return;
    }
    try {
      const profile = await mnpApi.getMe(activeToken);
      setToken(activeToken);
      setUser(profile);
    } catch {
      setStoredToken(null);
      setToken(null);
      setUser(null);
    } finally {
      setIsHydrating(false);
    }
  }, []);

  useEffect(() => {
    void refreshProfile();
  }, [refreshProfile]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await mnpApi.login({ email, password });
    setStoredToken(res.accessToken);
    setToken(res.accessToken);
    setUser(res.user);
    return res;
  }, []);

  const register = useCallback(async (email: string, password: string, displayName: string) => {
    const res = await mnpApi.register({ email, password, displayName });
    setStoredToken(res.accessToken);
    setToken(res.accessToken);
    setUser(res.user);
    return res;
  }, []);

  const logout = useCallback(() => {
    setStoredToken(null);
    setToken(null);
    setUser(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      isHydrating,
      login,
      register,
      logout,
      refreshProfile,
    }),
    [user, token, isHydrating, login, register, logout, refreshProfile],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
