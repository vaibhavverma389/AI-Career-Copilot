"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  apiFetch,
  clearStoredTokens,
  getStoredAccessToken,
  setStoredTokens,
} from "@/lib/api";
import type { AuthTokenResponse, UserProfile } from "@/lib/types";

interface AuthContextValue {
  user: UserProfile | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<AuthTokenResponse>;
  startDemoSession: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const router = useRouter();

  const refreshProfile = useCallback(async () => {
    const token = getStoredAccessToken();
    if (!token) {
      setUser(null);
      setIsLoading(false);
      return;
    }
    try {
      const profile = await apiFetch<UserProfile>("/v1/auth/me");
      setUser(profile);
    } catch {
      clearStoredTokens();
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshProfile();
  }, [refreshProfile]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await apiFetch<AuthTokenResponse>("/v1/auth/login", {
      method: "POST",
      skipAuth: true,
      retryOn401: false,
      body: JSON.stringify({ email, password }),
    });
    setStoredTokens(res.access_token, res.refresh_token);
    setUser(res.user);
  }, []);

  const register = useCallback(async (email: string, password: string, fullName: string) => {
    const res = await apiFetch<AuthTokenResponse>("/v1/auth/register", {
      method: "POST",
      skipAuth: true,
      retryOn401: false,
      body: JSON.stringify({ email, password, full_name: fullName }),
    });
    setStoredTokens(res.access_token, res.refresh_token);
    setUser(res.user);
    return res;
  }, []);

  const startDemoSession = useCallback(async () => {
    const res = await apiFetch<AuthTokenResponse>("/v1/auth/demo-session", {
      method: "POST",
      skipAuth: true,
      retryOn401: false,
    });
    setStoredTokens(res.access_token, res.refresh_token);
    setUser(res.user);
  }, []);

  const logout = useCallback(() => {
    clearStoredTokens();
    setUser(null);
    router.push("/login");
  }, [router]);

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        isAuthenticated: Boolean(user),
        login,
        register,
        startDemoSession,
        refreshProfile,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
