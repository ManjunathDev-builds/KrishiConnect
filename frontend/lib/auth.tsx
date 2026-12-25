import AsyncStorage from "@react-native-async-storage/async-storage";
import * as SecureStore from "expo-secure-store";
import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Platform } from "react-native";

import { apiRequest, registerTokenRefreshHandler, TokenResponse, UserPublic, UserRole } from "./api";
import i18n from "./i18n";

const ACCESS_KEY = "kc_access_token";
const REFRESH_KEY = "kc_refresh_token";
const USER_KEY = "kc_user_cache";

async function setItem(key: string, value: string): Promise<void> {
  if (Platform.OS === "web") {
    await AsyncStorage.setItem(key, value);
  } else {
    await SecureStore.setItemAsync(key, value);
  }
}

async function getItem(key: string): Promise<string | null> {
  if (Platform.OS === "web") {
    return AsyncStorage.getItem(key);
  }
  return SecureStore.getItemAsync(key);
}

async function deleteItem(key: string): Promise<void> {
  if (Platform.OS === "web") {
    await AsyncStorage.removeItem(key);
  } else {
    await SecureStore.deleteItemAsync(key);
  }
}

interface AuthContextValue {
  user: UserPublic | null;
  accessToken: string | null;
  isLoading: boolean;
  signIn: (identifier: string, password: string) => Promise<UserPublic>;
  signUp: (payload: {
    full_name: string;
    email?: string;
    phone?: string;
    password: string;
    role: Exclude<UserRole, "owner">;
    preferred_language: "en" | "kn" | "hi";
    district?: string;
  }) => Promise<UserPublic>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserPublic | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        const storedToken = await getItem(ACCESS_KEY);
        const cachedUser = await AsyncStorage.getItem(USER_KEY);
        if (storedToken && cachedUser) {
          setAccessToken(storedToken);
          const parsed = JSON.parse(cachedUser) as UserPublic;
          setUser(parsed);
          i18n.changeLanguage(parsed.preferred_language || "en");
          // Refresh user profile in background
          try {
            const fresh = await apiRequest<UserPublic>("/users/me", { token: storedToken });
            setUser(fresh);
            await AsyncStorage.setItem(USER_KEY, JSON.stringify(fresh));
          } catch {
            // Keep cached user if offline; token expiry handled on next authenticated action
          }
        }
      } finally {
        setIsLoading(false);
      }
    })();
  }, []);

  const persistSession = useCallback(async (res: TokenResponse) => {
    await setItem(ACCESS_KEY, res.access_token);
    await setItem(REFRESH_KEY, res.refresh_token);
    await AsyncStorage.setItem(USER_KEY, JSON.stringify(res.user));
    setAccessToken(res.access_token);
    setUser(res.user);
    i18n.changeLanguage(res.user.preferred_language || "en");
  }, []);

  const signIn = useCallback(
    async (identifier: string, password: string): Promise<UserPublic> => {
      const res = await apiRequest<TokenResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ identifier, password }),
      });
      await persistSession(res);
      return res.user;
    },
    [persistSession]
  );

  const signUp = useCallback(
    async (payload: {
      full_name: string;
      email?: string;
      phone?: string;
      password: string;
      role: Exclude<UserRole, "owner">;
      preferred_language: "en" | "kn" | "hi";
      district?: string;
    }): Promise<UserPublic> => {
      const res = await apiRequest<TokenResponse>("/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      await persistSession(res);
      return res.user;
    },
    [persistSession]
  );

  const signOut = useCallback(async () => {
    await deleteItem(ACCESS_KEY);
    await deleteItem(REFRESH_KEY);
    await AsyncStorage.removeItem(USER_KEY);
    setAccessToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    registerTokenRefreshHandler(async () => {
      const rt = await getItem(REFRESH_KEY);
      if (!rt) return null;
      try {
        const res = await apiRequest<TokenResponse>("/auth/refresh", {
          method: "POST",
          body: JSON.stringify({ refresh_token: rt }),
        });
        await persistSession(res);
        return res.access_token;
      } catch {
        await signOut();
        return null;
      }
    });
  }, [persistSession, signOut]);

  return (
    <AuthContext.Provider value={{ user, accessToken, isLoading, signIn, signUp, signOut }}>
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
