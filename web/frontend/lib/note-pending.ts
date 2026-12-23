/* What a note field has not got through to the server yet — sealed, on this
   device, until the server confirms it.

   Two kinds share the place: the latest state of a private note or transcript
   (`components/notiz/use-verschluesselt.ts`) and the unsent changes of a
   shared note (`lib/shared-note-live.ts`). Both are ciphertext under the key
   of the note; without that key the entry is worthless. Signing out clears
   them, an expired session does not: the same person signs in again, and the
   sentence typed just before is what they come back for.

   No imports on purpose — `lib/konto-raeumen.ts` loads on every page. */

const PREFIX = "ratslotse:notiz-offen:";

function store(): Storage | null {
  try { return localStorage; } catch { return null; }
}

/** Private window, full storage: then only the running tab holds the text. */
export function writePending(key: string, value: object): void {
  try { store()?.setItem(PREFIX + key, JSON.stringify(value)); } catch { /* as before: memory only */ }
}

export function readPending<T>(key: string): T | null {
  try {
    const raw = store()?.getItem(PREFIX + key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

export function dropPending(key: string): void {
  try { store()?.removeItem(PREFIX + key); } catch { /* nothing there then */ }
}

/** All keys under a prefix; `""` for every entry. */
export function pendingKeys(prefix: string): string[] {
  const s = store();
  const out: string[] = [];
  try {
    for (let i = 0; i < (s?.length ?? 0); i++) {
      const k = s?.key(i);
      if (k?.startsWith(PREFIX + prefix)) out.push(k.slice(PREFIX.length));
    }
  } catch { /* locked storage */ }
  return out;
}

export function clearPending(): void {
  for (const k of pendingKeys("")) dropPending(k);
}

let own: string | null = null;

/** This tab — survives a reload, differs in a second tab. */
export function tabId(): string {
  if (own) return own;
  try {
    own = sessionStorage.getItem("ratslotse:tab");
    if (!own) {
      own = Math.random().toString(36).slice(2, 10);
      sessionStorage.setItem("ratslotse:tab", own);
    }
  } catch {
    own ??= Math.random().toString(36).slice(2, 10);
  }
  return own;
}
