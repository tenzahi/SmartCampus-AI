"use client";
import { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { ApiError, getCurrentUser, logoutCurrentUser } from './api';

type AuthContextType = {
  token: string | null;
  user: { id?: number; email: string; role: string; full_name?: string | null } | null;
  role: string | null;
  isLoading: boolean;
  authError: string | null;
  loginUser: (token: string, user?: AuthContextType["user"]) => void;
  logout: () => Promise<void>;
  clearAuthError: () => void;
};

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<AuthContextType["user"]>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function restoreSession() {
      const savedToken = localStorage.getItem('jwt_token');
      if (!savedToken) {
        setToken(null);
        setUser(null);
        setIsLoading(false);
        return;
      }

      setToken(savedToken);
      try {
        const profile = await getCurrentUser(savedToken);
        if (cancelled) return;
        const resolved = profile?.user ?? profile;
        setUser(resolved);
        localStorage.setItem('auth_user', JSON.stringify(resolved));
        setAuthError(null);
      } catch (error) {
        if (cancelled) return;
        if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
          setToken(null);
          setUser(null);
          localStorage.removeItem('jwt_token');
          localStorage.removeItem('auth_user');
          setAuthError(null);
        } else {
          setAuthError(error instanceof Error ? error.message : "Impossible de vérifier la connexion.");
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }
    restoreSession();
    return () => { cancelled = true; };
  }, []);

  const loginUser = (newToken: string, newUser?: AuthContextType["user"]) => {
    setToken(newToken);
    localStorage.setItem('jwt_token', newToken);
    if (newUser) {
      setUser(newUser);
      localStorage.setItem('auth_user', JSON.stringify(newUser));
    }
  };

  const logout = async () => {
    const currentToken = token;
    setToken(null);
    setUser(null);
    localStorage.removeItem('jwt_token');
    localStorage.removeItem('auth_user');
    setAuthError(null);
    if (!currentToken) return;

    try {
      const result = await logoutCurrentUser(currentToken);
      if (!result.invalidated) {
        setAuthError("La session locale est fermée, mais le serveur n’a pas confirmé la révocation.");
      }
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) {
        setAuthError("La session est fermée sur cet appareil, mais le serveur n’a pas confirmé la révocation.");
      }
    }
  };

  const clearAuthError = () => setAuthError(null);

  return (
    <AuthContext.Provider value={{ token, user, role: user?.role ?? null, isLoading, authError, loginUser, logout, clearAuthError }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth doit être utilisé dans un AuthProvider");
  return context;
};