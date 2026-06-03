export const API_BASE_URL = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');

export function apiUrl(path: string): string {
  if (!path) return API_BASE_URL || window.location.origin;
  if (/^https?:\/\//i.test(path)) return path;
  const normalized = path.startsWith('/') ? path : `/${path}`;
  return API_BASE_URL ? `${API_BASE_URL}${normalized}` : normalized;
}

export function socketBaseUrl(): string {
  return API_BASE_URL || window.location.origin;
}

export function getAuthToken(): string {
  return localStorage.getItem('authToken') || '';
}

export function buildAuthHeaders(headers: HeadersInit = {}): HeadersInit {
  const token = getAuthToken();
  const normalized = new Headers(headers);
  if (token) {
    normalized.set('Authorization', `Bearer ${token}`);
  }
  return normalized;
}

// Custom event the App listens for to force-logout when any authenticated
// request comes back 401. Components no longer need to detect token expiry
// individually — they just call apiFetch and react to the regular Response.
export const SESSION_EXPIRED_EVENT = 'vigil:session-expired';

let lastSessionExpiredFiredAt = 0;

function dispatchSessionExpired(): void {
  if (typeof window === 'undefined') return;
  const now = Date.now();
  // Avoid an event storm if a screenful of polls all 401 at once.
  if (now - lastSessionExpiredFiredAt < 2000) return;
  lastSessionExpiredFiredAt = now;
  window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
}

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = buildAuthHeaders(init.headers);
  const hadToken = Boolean(getAuthToken());
  const response = await fetch(apiUrl(path), {
    ...init,
    headers,
  });
  if (response.status === 401 && hadToken) {
    // Token was present but the server rejected it — assume expired/invalid
    // and tell the App to log out cleanly. We still return the Response so
    // callers can keep their existing 401-aware error handling.
    dispatchSessionExpired();
  }
  return response;
}

export function withApiBase(path: string | undefined | null): string {
  if (!path) return '';
  if (/^https?:\/\//i.test(path)) return path;
  if (path.startsWith('/')) return apiUrl(path);
  return apiUrl(`/${path}`);
}
