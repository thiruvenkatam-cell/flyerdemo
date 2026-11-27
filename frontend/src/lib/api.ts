/**
 * API client. Auth uses httpOnly cookies set by the backend; this client never sees tokens.
 * - Echoes the readable fw_csrf cookie in X-CSRF-Token for state-changing requests.
 * - On 401, tries one silent refresh (staff or portal) and retries.
 */
export type ApiErrorDetail = { field?: string; message?: string };

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    if (Array.isArray(this.details)) {
      for (const d of this.details as ApiErrorDetail[]) if (d.field && d.message) out[d.field] = d.message;
    }
    return out;
  }
}

function csrf(): string | null {
  if (typeof document === "undefined") return null;
  const m = document.cookie.match(/(?:^|;\s*)fw_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : null;
}

const refreshing: Record<string, Promise<boolean> | null> = { staff: null, portal: null };

async function refresh(audience: "staff" | "portal"): Promise<boolean> {
  if (!refreshing[audience]) {
    const url = audience === "portal" ? "/api/v1/portal/auth/refresh" : "/api/v1/auth/refresh";
    refreshing[audience] = fetch(url, { method: "POST", credentials: "same-origin" })
      .then((r) => r.ok)
      .catch(() => false)
      .finally(() => setTimeout(() => (refreshing[audience] = null), 0));
  }
  return refreshing[audience]!;
}

type Opts = { method?: string; body?: unknown; form?: FormData; headers?: Record<string, string>; noRetry?: boolean };

export async function api<T = unknown>(path: string, opts: Opts = {}): Promise<T> {
  const method = (opts.method || (opts.body || opts.form ? "POST" : "GET")).toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json", ...(opts.headers || {}) };
  if (method !== "GET") {
    const t = csrf();
    if (t) headers["X-CSRF-Token"] = t;
  }
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const url = path.startsWith("/api/") ? path : `/api/v1${path}`;
  const res = await fetch(url, { method, headers, body, credentials: "same-origin", cache: "no-store" });
  if (res.status === 401 && !opts.noRetry && !url.includes("/auth/")) {
    const audience = url.includes("/portal/") ? "portal" : "staff";
    if (await refresh(audience)) return api<T>(path, { ...opts, noRetry: true });
  }
  if (!res.ok) {
    let payload: { error?: { code?: string; message?: string; details?: unknown } } = {};
    try {
      payload = await res.json();
    } catch {
      /* non-JSON error */
    }
    const e = payload.error || {};
    throw new ApiError(res.status, e.code || "http_error", e.message || `Request failed (${res.status})`, e.details);
  }
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("application/json") ? res.json() : (res.blob() as unknown)) as Promise<T>;
}

export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const u = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") u.set(k, String(v));
  const s = u.toString();
  return s ? `?${s}` : "";
}

/** Trigger a browser download for an authenticated file endpoint (cookies are sent automatically). */
export function downloadUrl(path: string): string {
  return path.startsWith("/api/") ? path : `/api/v1${path}`;
}

export function newIdempotencyKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
}

export type Page<T> = { items: T[]; total: number; page: number; page_size: number };
