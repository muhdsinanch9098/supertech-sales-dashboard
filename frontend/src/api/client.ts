import { toQueryString } from '../lib/filters';

let csrfToken: string | null = null;
/** Sets the token for subsequent non-GET requests; pass null when the session ends. */
export function setCsrfToken(t: string | null) { csrfToken = t; }

/** Retains the HTTP status and server detail for callers that handle specific failures. */
export class ApiError extends Error {
  status: number; detail: unknown;
  constructor(status: number, detail: unknown, message: string) {
    super(message); this.status = status; this.detail = detail;
  }
}

type Params = Record<string, string | number | boolean | null | undefined>;

/** Returns a query suffix including `?`, or an empty string when no values are present. */
export function buildQuery(params?: Params): string {
  const s = toQueryString(params ?? {});
  return s ? `?${s}` : '';
}

let onUnauthorized: (() => void) | null = null;
/** Registers the session-expiry callback; the session probe itself never triggers it. */
export function setUnauthorizedHandler(fn: (() => void) | null) { onUnauthorized = fn; }

/** Sends an API-relative request, returning undefined for 204 or throwing ApiError for HTTP failures. */
async function request<T>(method: string, path: string, opts: { params?: Params; body?: unknown; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.body); }
  if (method !== 'GET' && csrfToken) headers['X-CSRF-Token'] = csrfToken;
  const res = await fetch(`/api${path}${buildQuery(opts.params)}`, { method, headers, body, credentials: 'same-origin' });
  if (res.status === 204) return undefined as T;
  let data: unknown = null;
  const text = await res.text();
  if (text) { try { data = JSON.parse(text); } catch { data = text; } }
  if (!res.ok) {
    if (res.status === 401 && path !== '/auth/me') onUnauthorized?.();
    const detail = (data as { detail?: unknown } | null)?.detail ?? data;
    const msg = typeof detail === 'string' ? detail : `Request failed (${res.status})`;
    throw new ApiError(res.status, detail, msg);
  }
  return data as T;
}

export const api = {
  get: <T,>(path: string, params?: Params) => request<T>('GET', path, { params }),
  post: <T,>(path: string, body?: unknown) => request<T>('POST', path, { body }),
  upload: <T,>(path: string, form: FormData) => request<T>('POST', path, { form }),
};
