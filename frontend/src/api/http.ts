import type { ProblemDetails } from './types';

export const TOKEN_STORAGE_KEY = 'mnp.accessToken';

const RAW_API_ORIGIN = (import.meta.env.VITE_API_ORIGIN as string | undefined) ?? '';
const API_ORIGIN = RAW_API_ORIGIN.replace(/\/+$/, '');

export class ApiProblemError extends Error {
  readonly problem: ProblemDetails;

  constructor(problem: ProblemDetails) {
    super(problem.detail || problem.title || `HTTP ${problem.status}`);
    this.name = 'ApiProblemError';
    this.problem = problem;
  }
}

export function getStoredToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Storage access may be restricted in private frames.
  }
}

export function buildApiUrl(path: string, query?: Record<string, string | number | boolean | undefined>): string {
  const normalized = path.startsWith('/') ? path : `/${path}`;
  const base = `${API_ORIGIN}/api/v1${normalized}`;
  if (!query) {
    return base;
  }
  const params = new URLSearchParams();
  for (const [key, val] of Object.entries(query)) {
    if (val !== undefined && val !== '') {
      params.set(key, String(val));
    }
  }
  const qs = params.toString();
  return qs ? `${base}?${qs}` : base;
}

export function resolveMediaUrl(streamUrl?: string | null): string {
  if (!streamUrl) {
    return '';
  }
  try {
    const parsed = new URL(streamUrl, window.location.origin);
    if (parsed.pathname.startsWith('/media/')) {
      return API_ORIGIN ? `${API_ORIGIN}${parsed.pathname}` : parsed.pathname;
    }
    return parsed.toString();
  } catch {
    return streamUrl;
  }
}

export function resolvePosterUrl(posterUrl?: string | null): string | null {
  if (!posterUrl) {
    return null;
  }
  try {
    const parsed = new URL(posterUrl, window.location.origin);
    if (parsed.hostname === 'cdn.mnp.local' && parsed.pathname.startsWith('/posters/')) {
      const file = parsed.pathname.split('/').pop() ?? '';
      const stem = file.replace(/\.[^.]+$/, '');
      return stem ? `/posters/${stem}.webp` : null;
    }
    return parsed.hostname.endsWith('.local') ? null : posterUrl;
  } catch {
    return null;
  }
}

export function isReachablePosterUrl(posterUrl?: string | null): boolean {
  return Boolean(resolvePosterUrl(posterUrl));
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  query?: Record<string, string | number | boolean | undefined>;
  token?: string | null;
  signal?: AbortSignal;
}

export async function apiRequestWithStatus<T>(
  path: string,
  options: RequestOptions = {},
): Promise<{ data: T; status: number }> {
  const { method = 'GET', body, query, token, signal } = options;
  const authToken = token !== undefined ? token : getStoredToken();

  const headers: Record<string, string> = {
    Accept: 'application/json, application/problem+json',
  };
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }

  const response = await fetch(buildApiUrl(path, query), {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  });

  if (response.status === 401 && authToken && token === undefined) {
    setStoredToken(null);
    if (method === 'GET' && !path.startsWith('/auth/') && !path.startsWith('/me')) {
      return apiRequestWithStatus<T>(path, { ...options, token: null });
    }
  }

  if (response.status === 204) {
    return { data: undefined as T, status: 204 };
  }

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    if (parsed && typeof parsed === 'object' && 'title' in parsed) {
      const p = parsed as ProblemDetails;
      throw new ApiProblemError({
        type: p.type,
        title: p.title || `HTTP ${response.status}`,
        status: p.status ?? response.status,
        detail: p.detail || `Request failed with status ${response.status}.`,
        instance: p.instance,
        traceId: p.traceId,
        errorCode: p.errorCode,
        errors: Array.isArray(p.errors) ? p.errors : undefined,
      });
    }
    throw new ApiProblemError({
      title: response.statusText || 'Request failed',
      status: response.status,
      detail: text || `Request failed with status ${response.status}.`,
    });
  }

  return { data: parsed as T, status: response.status };
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const res = await apiRequestWithStatus<T>(path, options);
  return res.data;
}
