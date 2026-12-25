import Constants from "expo-constants";
import { Platform } from "react-native";

function resolveApiBaseUrl(): string {
  const envUrl = process.env.EXPO_PUBLIC_API_URL;
  if (envUrl && envUrl.trim().length > 0) {
    return envUrl.trim().replace(/\/+$/, "");
  }
  if (Platform.OS !== "web") {
    const hostUri = Constants.expoConfig?.hostUri;
    if (hostUri) {
      const host = hostUri.split(":")[0];
      if (host) {
        return `http://${host}:8000/api/v1`;
      }
    }
  }
  return "http://localhost:8000/api/v1";
}

export const API_BASE_URL = resolveApiBaseUrl();

export type UserRole = "farmer" | "consumer" | "business" | "logistics" | "owner";
export type LanguageCode = "en" | "kn" | "hi";

export interface UserPublic {
  id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  role: UserRole;
  status: string;
  preferred_language: LanguageCode;
  district: string | null;
  state: string;
  is_verified: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user: UserPublic;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function resolveMediaUrl(url: string): string {
  if (url.startsWith("http://") || url.startsWith("https://")) {
    return url;
  }
  const baseOrigin = API_BASE_URL.replace(/\/api\/v1\/?$/, "");
  return `${baseOrigin}${url.startsWith("/") ? "" : "/"}${url}`;
}

export async function uploadProductImage(
  uri: string,
  mimeType: string,
  fileName: string,
  token: string | null
): Promise<{ filename: string; url: string; size_bytes: number }> {
  const formData = new FormData();
  if (uri.startsWith("data:") || uri.startsWith("blob:")) {
    const blob = await (await fetch(uri)).blob();
    formData.append("file", blob, fileName);
  } else {
    formData.append("file", { uri, name: fileName, type: mimeType } as unknown as Blob);
  }

  const response = await fetch(`${API_BASE_URL}/uploads/product-image`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: formData,
  });

  if (!response.ok) {
    let detail = `Upload failed (${response.status})`;
    try {
      const err = await response.json();
      if (typeof err.detail === "string") detail = err.detail;
    } catch {
      // ignore
    }
    throw new ApiError(detail, response.status);
  }
  return response.json();
}

let refreshHandler: (() => Promise<string | null>) | null = null;

export function registerTokenRefreshHandler(handler: () => Promise<string | null>): void {
  refreshHandler = handler;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { token?: string | null; _retried?: boolean } = {}
): Promise<T> {
  const { token, headers, _retried, ...rest } = options;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(headers || {}),
    },
  });

  if (response.status === 401 && token && !_retried && refreshHandler && !path.startsWith("/auth/")) {
    const freshToken = await refreshHandler();
    if (freshToken) {
      return apiRequest<T>(path, { ...options, token: freshToken, _retried: true });
    }
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errData = await response.json();
      if (typeof errData.detail === "string") {
        detail = errData.detail;
      } else if (Array.isArray(errData.detail) && errData.detail[0]?.msg) {
        detail = errData.detail[0].msg;
      }
    } catch {
      // ignore JSON parse failure
    }
    throw new ApiError(detail, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}
