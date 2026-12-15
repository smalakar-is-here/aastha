"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type Context,
} from "react";
import { fetchCurrentUser, loginUser, registerUser } from "@/lib/api";
import type {
  AuthResponse,
  LoginPayload,
  RegisterPayload,
  Role,
  User,
} from "@/types/auth";

const TOKEN_STORAGE_KEY = "aastha_access_token";

interface AuthContextValue {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  login: (payload: LoginPayload) => Promise<AuthResponse>;
  register: (payload: RegisterPayload) => Promise<AuthResponse>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const globalForAuth = globalThis as typeof globalThis & {
  __aasthaAuthContext?: Context<AuthContextValue | undefined>;
};

const AuthContext =
  globalForAuth.__aasthaAuthContext ??
  createContext<AuthContextValue | undefined>(undefined);

if (process.env.NODE_ENV !== "production") {
  globalForAuth.__aasthaAuthContext = AuthContext;
}

export function getDashboardPath(role: Role): string {
  switch (role) {
    case "DONOR":
      return "/dashboard/donor";
    case "FUNDRAISER":
      return "/dashboard/fundraiser";
    case "VERIFIER":
      return "/dashboard/verifier";
    case "AUDITOR":
      return "/dashboard/auditor";
  }
}

export function getRoleLabel(role: Role): string {
  switch (role) {
    case "DONOR":
      return "Donor";
    case "FUNDRAISER":
      return "Fundraiser";
    case "VERIFIER":
      return "Medical & Relief Verifier";
    case "AUDITOR":
      return "Independent Auditor";
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const clearSession = useCallback(() => {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    const storedToken = window.localStorage.getItem(TOKEN_STORAGE_KEY);
    if (!storedToken) {
      setToken(null);
      setUser(null);
      setIsLoading(false);
      return;
    }

    try {
      const currentUser = await fetchCurrentUser(storedToken);
      setToken(storedToken);
      setUser(currentUser);
    } catch {
      clearSession();
    } finally {
      setIsLoading(false);
    }
  }, [clearSession]);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const login = useCallback(async (payload: LoginPayload) => {
    const auth = await loginUser(payload);
    window.localStorage.setItem(TOKEN_STORAGE_KEY, auth.accessToken);
    setToken(auth.accessToken);
    setUser(auth.user);
    return auth;
  }, []);

  // Registers the user in PostgreSQL without auto-logging in so they sign in explicitly
  const register = useCallback(async (payload: RegisterPayload) => {
    return registerUser(payload);
  }, []);

  const logout = useCallback(() => {
    clearSession();
  }, [clearSession]);

  const value = useMemo(
    () => ({
      user,
      token,
      isLoading,
      login,
      register,
      logout,
      refreshUser,
    }),
    [user, token, isLoading, login, register, logout, refreshUser]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider");
  }
  return ctx;
}