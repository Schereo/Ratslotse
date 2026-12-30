/* Someone without an account taps the bell, signs up — and has to confirm the
   address first. The link in the mail opens a new tab, and that one led to
   "Heute": the page with the choice was gone. Until the address is confirmed,
   the way back to it lies here. */

import { EINRICHTUNG_SPAETER } from "@/lib/einladung-merken";
import { sicheresZiel } from "@/lib/public-routes";

const KEY = "ratslotse:return-target";
const MAX_AGE_MS = 2 * 86_400_000;

export function rememberTarget(path: string, now = Date.now()): void {
  try { localStorage.setItem(KEY, JSON.stringify({ path, at: now })); } catch { /* private mode */ }
}

export function forgetTarget(): void {
  try { localStorage.removeItem(KEY); } catch { /* private mode */ }
}

export function pendingTarget(now = Date.now()): string | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "null") as { path?: string; at?: number } | null;
    if (typeof v?.path === "string" && typeof v.at === "number" && now - v.at < MAX_AGE_MS) return sicheresZiel(v.path);
  } catch { /* private mode or broken */ }
  return null;
}

/* The setup assistant covers the page, so it waits: on the way to the page
   ("to:"), and while the reader is there ("at:"). It comes when they leave. */

const plain = (path: string) => path.split(/[?#]/)[0].replace(/(.)\/$/, "$1");
const mark = (value: string | null) => {
  try {
    if (value) sessionStorage.setItem(EINRICHTUNG_SPAETER, value);
    else sessionStorage.removeItem(EINRICHTUNG_SPAETER);
  } catch { /* private mode */ }
};

/** Used up: call right before going there. */
export function headFor(path: string): string {
  forgetTarget();
  mark(`to:${plain(path)}`);
  return path;
}

export function setupWaitsHere(path: string): void {
  mark(`at:${plain(path)}`);
}

export function setupWaits(pathname: string): boolean {
  let value: string | null = null;
  try { value = sessionStorage.getItem(EINRICHTUNG_SPAETER); } catch { /* private mode */ }
  if (!value) return false;
  if (value === "1") return true; // joined a shared note: until the next visit
  const here = value.slice(3) === plain(pathname);
  if (here) mark(`at:${plain(pathname)}`);
  else if (value.startsWith("at:")) { mark(null); return false; }
  return true;
}
