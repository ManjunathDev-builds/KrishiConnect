import AsyncStorage from "@react-native-async-storage/async-storage";
import { useEffect, useState } from "react";
import { Platform } from "react-native";

const MARKETPLACE_CACHE_KEY = "kc_marketplace_cache_v1";

export function useOnlineStatus(): boolean {
  const [isOnline, setIsOnline] = useState<boolean>(() => {
    if (Platform.OS === "web" && typeof navigator !== "undefined" && typeof navigator.onLine === "boolean") {
      return navigator.onLine;
    }
    return true;
  });

  useEffect(() => {
    if (Platform.OS !== "web" || typeof window === "undefined") {
      return;
    }
    const handleOnline = () => setIsOnline(true);
    const handleOffline = () => setIsOnline(false);
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, []);

  return isOnline;
}

export async function cacheMarketplaceListings<T>(listings: T[]): Promise<void> {
  try {
    await AsyncStorage.setItem(
      MARKETPLACE_CACHE_KEY,
      JSON.stringify({ savedAt: new Date().toISOString(), listings })
    );
  } catch {
    // ignore storage quota errors
  }
}

export async function loadCachedMarketplaceListings<T>(): Promise<{
  listings: T[];
  savedAt: string | null;
}> {
  try {
    const raw = await AsyncStorage.getItem(MARKETPLACE_CACHE_KEY);
    if (!raw) return { listings: [], savedAt: null };
    const parsed = JSON.parse(raw) as { listings?: T[]; savedAt?: string };
    return {
      listings: Array.isArray(parsed.listings) ? parsed.listings : [],
      savedAt: parsed.savedAt || null,
    };
  } catch {
    return { listings: [], savedAt: null };
  }
}

export async function saveLocalDraft(key: string, data: unknown): Promise<void> {
  try {
    await AsyncStorage.setItem(key, JSON.stringify(data));
  } catch {
    // ignore
  }
}

export async function loadLocalDraft<T>(key: string): Promise<T | null> {
  try {
    const raw = await AsyncStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

export async function clearLocalDraft(key: string): Promise<void> {
  try {
    await AsyncStorage.removeItem(key);
  } catch {
    // ignore
  }
}
