/* `@/lib/api` inside the app's embedded notes (`embed/notiz/build.mjs` swaps
   it in): the same surface, but every request goes through the app, which
   holds the bearer token. The page itself has no session. */

import { nativeFetch } from "../bridge";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function setUnauthorizedHandler(_fn: (() => void) | null): void {
  // The app handles a lost session itself.
}

export const ANFRAGE_GRENZE_MS = 20_000;
export const FEHLER_OFFLINE = "Keine Verbindung zu Ratslotse. Prüfe dein Netz und versuch es gleich nochmal.";
export const FEHLER_ZEIT = "Ratslotse antwortet gerade nicht. Versuch es gleich nochmal.";
export const FEHLER_KURZ_WEG = "Ratslotse ist gerade kurz nicht erreichbar, vermutlich wegen eines Updates. Versuch es in einer Minute nochmal.";

export function istNichtGefunden(fehler: unknown): boolean {
  return fehler instanceof ApiError && fehler.status === 404;
}

export function lohntWiederholen(fehler: unknown): boolean {
  return fehler instanceof ApiError && (fehler.status === 0 || fehler.status >= 500);
}

/** The server's sentence, if it sent one; validation errors as one line. */
function meldung(status: number, text: string): string {
  try {
    const j = JSON.parse(text) as { detail?: unknown };
    if (typeof j.detail === "string") return j.detail;
    if (Array.isArray(j.detail)) return "Eingabe ungültig.";
  } catch { /* kein JSON */ }
  if (status === 0) return FEHLER_OFFLINE;
  if (status === 502 || status === 503) return FEHLER_KURZ_WEG;
  return "Das hat nicht geklappt.";
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let r;
  try {
    r = await nativeFetch(method, path, body === undefined ? null : JSON.stringify(body));
  } catch {
    throw new ApiError(0, FEHLER_OFFLINE);
  }
  if (r.status < 200 || r.status >= 300) throw new ApiError(r.status, meldung(r.status, r.body));
  if (r.status === 204 || !r.body) return undefined as T;
  try {
    return JSON.parse(r.body) as T;
  } catch {
    throw new ApiError(0, FEHLER_OFFLINE);
  }
}

export const api = {
  get: <T>(path: string, _opts: { signal?: AbortSignal } = {}) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body),
  del: <T>(path: string, body?: unknown) => request<T>("DELETE", path, body),
};

/** Only for code that fetches by itself; here that is nothing but the page
 *  images, and those have their own swap (`shims/page-image.ts`). */
export function apiUrl(path: string): string {
  return `/api${path}`;
}

export function qs(params: Record<string, string | number | undefined>): string {
  const parts = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== "")
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`);
  return parts.length ? `?${parts.join("&")}` : "";
}
