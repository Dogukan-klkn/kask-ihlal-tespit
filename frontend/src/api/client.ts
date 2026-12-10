// Thin fetch wrapper: JSON in/out, bearer token, readable errors.
import type { AppConfig } from './config';

const TOKEN_KEY = 'kask.accessToken';

/** Per-tab session: the token is gone when the tab closes (JWT lifetime is JWT_EXPIRES_IN). */
export const tokenStore = {
  get: (): string | null => sessionStorage.getItem(TOKEN_KEY),
  set: (t: string) => sessionStorage.setItem(TOKEN_KEY, t),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

let config: AppConfig | null = null;
let onUnauthorized: () => void = () => {};

export function initApi(c: AppConfig, unauthorized: () => void): void {
  config = c;
  onUnauthorized = unauthorized;
}

/** Absolute URL for an API path; accepts both "/violations" and "/api/v1/violations" style paths. */
export function apiUrl(path: string): string {
  if (!config) throw new Error('API not initialised');
  if (/^https?:\/\//.test(path)) return path;
  const base = new URL(config.apiUrl);
  if (path.startsWith(base.pathname + '/')) return `${base.origin}${path}`;
  return `${config.apiUrl}${path.startsWith('/') ? path : `/${path}`}`;
}

async function errorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json();
    const m = body?.message;
    return Array.isArray(m) ? m.join(', ') : String(m ?? res.statusText);
  } catch {
    return res.statusText || `HTTP ${res.status}`;
  }
}

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = tokenStore.get();
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const res = await fetch(apiUrl(path), { ...init, headers });
  if (res.status === 401 && token) onUnauthorized();
  if (!res.ok) {
    if (res.status === 429) {
      const wait = res.headers.get('Retry-After');
      throw new ApiError(429, `Çok fazla deneme. ${wait ? `${wait} sn sonra` : 'Biraz sonra'} tekrar deneyin.`);
    }
    throw new ApiError(res.status, await errorMessage(res));
  }
  return res;
}

export async function api<T>(path: string, opts: { method?: string; body?: unknown; query?: Record<string, unknown> } = {}): Promise<T> {
  const qs = opts.query ? toQuery(opts.query) : '';
  const res = await apiFetch(path + qs, {
    method: opts.method ?? 'GET',
    headers: opts.body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  return (res.status === 204 ? undefined : await res.json()) as T;
}

/** Empty values are left out so they do not become filters. */
export function toQuery(q: Record<string, unknown>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) if (v !== undefined && v !== null && v !== '') p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : '';
}
