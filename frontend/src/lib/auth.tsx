"use client";

/**
 * Session state for the portal.
 *
 * On first load the stored access token is validated against /auth/me; a 401
 * triggers exactly one refresh-and-retry before the session is dropped. The
 * portal layout gates on this state, so an expired token never renders the
 * protected shell.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import {
  ApiError,
  clearTokens,
  fetchMe,
  getAccessToken,
  loginUser,
  logoutUser,
  refreshTokens,
  registerUser,
  type User,
} from "@/lib/api";

export type AuthStatus = "loading" | "authenticated" | "anonymous";

interface AuthContextValue {
  user: User | null;
  status: AuthStatus;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

async function restoreSession(): Promise<User | null> {
  if (!getAccessToken()) {
    return null;
  }
  try {
    return await fetchMe();
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) {
      clearTokens();
      return null;
    }
  }
  try {
    const pair = await refreshTokens();
    return await fetchMe(pair.access_token);
  } catch {
    clearTokens();
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");

  useEffect(() => {
    let cancelled = false;
    void restoreSession().then((restored) => {
      if (cancelled) return;
      setUser(restored);
      setStatus(restored ? "authenticated" : "anonymous");
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const pair = await loginUser(email, password);
    const me = await fetchMe(pair.access_token);
    setUser(me);
    setStatus("authenticated");
  }, []);

  const register = useCallback(
    async (email: string, password: string) => {
      await registerUser(email, password);
      // Sign straight in: the common case right after registering is to land
      // on the dashboard, and the first account created becomes the admin.
      await login(email, password);
    },
    [login],
  );

  const logout = useCallback(async () => {
    await logoutUser();
    setUser(null);
    setStatus("anonymous");
  }, []);

  return (
    <AuthContext.Provider value={{ user, status, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("useAuth must be used inside <AuthProvider>.");
  }
  return value;
}
