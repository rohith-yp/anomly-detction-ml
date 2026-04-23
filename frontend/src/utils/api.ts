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

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = buildAuthHeaders(init.headers);
  return fetch(apiUrl(path), {
    ...init,
    headers,
  });
}

export function withApiBase(path: string | undefined | null): string {
  if (!path) return '';
  if (/^https?:\/\//i.test(path)) return path;
  if (path.startsWith('/')) return apiUrl(path);
  return apiUrl(`/${path}`);
}
