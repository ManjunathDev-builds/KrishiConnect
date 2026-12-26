const DEFAULT_PRODUCTION_API_URL = "https://krishiconnect-api-cgks.onrender.com/api/v1";

function normalizeApiBaseUrl(rawUrl: string): string {
  const trimmed = rawUrl.trim().replace(/\/+$/, "");
  if (trimmed.endsWith("/api/v1")) {
    return trimmed;
  }
  return `${trimmed}/api/v1`;
}

export function resolveApiBaseUrl(overrides?: {
  appEnv?: string;
  apiUrl?: string;
  stagingApiUrl?: string;
}): string {
  const appEnv = (overrides?.appEnv ?? process.env.EXPO_PUBLIC_APP_ENV ?? "").trim().toLowerCase();
  const stagingUrl = overrides?.stagingApiUrl ?? process.env.EXPO_PUBLIC_STAGING_API_URL;
  const envUrl = overrides?.apiUrl ?? process.env.EXPO_PUBLIC_API_URL;

  if (appEnv === "staging") {
    const candidate = (stagingUrl && stagingUrl.trim().length > 0 ? stagingUrl : envUrl) || "";
    if (!candidate.trim()) {
      throw new Error(
        "Staging API URL is required when EXPO_PUBLIC_APP_ENV=staging and must not fall back to production."
      );
    }
    const normalized = normalizeApiBaseUrl(candidate);
    if (normalized === DEFAULT_PRODUCTION_API_URL) {
      throw new Error(
        "Refusing to use production API URL while EXPO_PUBLIC_APP_ENV=staging."
      );
    }
    return normalized;
  }

  if (envUrl && envUrl.trim().length > 0) {
    return normalizeApiBaseUrl(envUrl);
  }
  return DEFAULT_PRODUCTION_API_URL;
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
  options: RequestInit & { token?: string | null; _retried?: boolean; _networkRetries?: number } = {}
): Promise<T> {
  const { token, headers, _retried, _networkRetries = 0, ...rest } = options;
  const method = (rest.method || "GET").toUpperCase();
  const normalizedPath = path.replace(/^\/?api\/v1(?=\/|$)/, "");
  const finalPath = normalizedPath.replace(/^\/+/, "/");
  const urlPath = finalPath.startsWith("/") ? finalPath : `/${finalPath}`;

  const controller = typeof AbortController !== "undefined" ? new AbortController() : undefined;
  const timer = controller ? setTimeout(() => controller.abort(), 15000) : undefined;

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${urlPath}`, {
      ...rest,
      signal: rest.signal ?? controller?.signal,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(headers || {}),
      },
    });
  } catch (err) {
    if (timer) clearTimeout(timer);
    if (method === "GET" && _networkRetries < 1) {
      await new Promise((r) => setTimeout(r, 350));
      return apiRequest<T>(path, { ...options, _networkRetries: _networkRetries + 1 });
    }
    throw err;
  } finally {
    if (timer) clearTimeout(timer);
  }

  if (method === "GET" && [502, 503, 504].includes(response.status) && _networkRetries < 1) {
    await new Promise((r) => setTimeout(r, 350));
    return apiRequest<T>(path, { ...options, _networkRetries: _networkRetries + 1 });
  }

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
