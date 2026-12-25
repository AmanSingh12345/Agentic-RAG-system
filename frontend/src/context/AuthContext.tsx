import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { authApi, getAccessToken, setAccessToken } from "../services/api";

interface JwtPayload {
  sub: string;
  role: "admin" | "reviewer" | "user";
  exp: number;
}

interface AuthUser {
  id: string;
  role: JwtPayload["role"];
}

interface AuthContextValue {
  user: AuthUser | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function decodeJwt(token: string): JwtPayload {
  const payload = token.split(".")[1];
  const normalized = payload.replace(/-/g, "+").replace(/_/g, "/");
  return JSON.parse(atob(normalized));
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    // On a fresh page load the access token is gone (it only ever lived in
    // memory, per §12.1), so try the refresh cookie before giving up.
    authApi
      .refresh()
      .then((ok) => {
        if (ok) {
          const token = getAccessToken();
          if (token) {
            const payload = decodeJwt(token);
            setUser({ id: payload.sub, role: payload.role });
          }
        }
      })
      .finally(() => setIsLoading(false));
  }, []);

  async function login(email: string, password: string): Promise<void> {
    const data = await authApi.login(email, password);
    setAccessToken(data.access_token);
    const payload = decodeJwt(data.access_token);
    setUser({ id: payload.sub, role: payload.role });
  }

  async function logout(): Promise<void> {
    await authApi.logout();
    setAccessToken(null);
    setUser(null);
  }

  return (
    <AuthContext.Provider value={{ user, isLoading, login, logout }}>{children}</AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
