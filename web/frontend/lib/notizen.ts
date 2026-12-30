/* Notizen: Schlüssel der Sitzung, Ablage auf Wunsch, Weg zum Server
   (`docs/plan-notizen-verschluesselt.md`). Verschlüsselt wird in
   `lib/notiz-krypto.ts`; hier geht nichts im Klartext hinaus.

   Der entsperrte Datenschlüssel ist ein NICHT exportierbarer `CryptoKey`.
   Er liegt für die Sitzung im Speicher (gilt seitenübergreifend, solange der
   Tab lebt) und — nur wenn man „auf diesem Gerät merken" wählt — in
   IndexedDB, das `CryptoKey`s als solche ablegt, ohne den Schlüssel je
   herauszugeben. Abmelden räumt beides (`lib/konto-raeumen.ts`). */

import { api, ApiError } from "@/lib/api";
import * as k from "@/lib/notiz-krypto";
import type { PasskeyVerpackung } from "@/lib/notiz-passkey";
import type { ApiAntwort } from "@/lib/vertrag";

export type NoteKeysState = ApiAntwort<"/notes/keys">;
export type NoteEntry = ApiAntwort<"/notes">["notes"][number];
export type TargetKind = NoteEntry["target_kind"];
export interface NoteDoc { text: string }

// ---- Schlüssel der Sitzung ------------------------------------------------

let sitzung: { owner: number; dk: CryptoKey; version: number } | null = null;
const hoerer = new Set<() => void>();

/** `version`: nur, wenn der Schlüssel zu dieser `key_version` gehört. Wer auf
 *  einem anderen Gerät neu angefangen hat, hat hier noch den alten — damit
 *  Geschriebenes ließe sich nie wieder öffnen. */
export function sessionKey(owner: number, version?: number): CryptoKey | null {
  if (sitzung?.owner !== owner || (version != null && sitzung.version !== version)) return null;
  return sitzung.dk;
}

export function onKeyChange(fn: () => void): () => void {
  hoerer.add(fn);
  return () => { hoerer.delete(fn); };
}

function melden() {
  for (const fn of hoerer) fn();
}

const DB = "ratslotse-notizen";
const STORE = "schluessel";

function idb<T>(fn: (s: IDBObjectStore) => IDBRequest<T>, modus: IDBTransactionMode): Promise<T | null> {
  return new Promise((resolve) => {
    try {
      const req = indexedDB.open(DB, 1);
      req.onupgradeneeded = () => req.result.createObjectStore(STORE);
      req.onerror = () => resolve(null);
      req.onsuccess = () => {
        try {
          const tx = req.result.transaction(STORE, modus);
          const r = fn(tx.objectStore(STORE));
          r.onsuccess = () => resolve(r.result ?? null);
          r.onerror = () => resolve(null);
          tx.oncomplete = () => req.result.close();
        } catch {
          resolve(null);
        }
      };
    } catch {
      // Privates Fenster, gesperrter Speicher: dann eben jedes Mal die Passphrase.
      resolve(null);
    }
  });
}

export async function setSessionKey(owner: number, dk: CryptoKey, merken: boolean, version: number): Promise<void> {
  sitzung = { owner, dk, version };
  if (merken) await idb((s) => s.put({ dk, version }, `konto:${owner}`), "readwrite");
  melden();
}

type Gemerkt = { dk: CryptoKey; version: number };

/** Ein gemerkter Schlüssel dieses Geräts, falls es einen gibt. Passt er nicht
 *  zur verlangten `version`, ist er von vor einem Neuanfang und fällt weg. */
export async function rememberedKey(owner: number, version?: number): Promise<CryptoKey | null> {
  const offen = sessionKey(owner, version);
  if (offen) return offen;
  const roh = await idb<Gemerkt | CryptoKey>((s) => s.get(`konto:${owner}`), "readonly");
  if (!roh) return null;
  // Bis 12/2026 lag dort der Schlüssel allein; damals gab es nur Version 1.
  const g: Gemerkt = "dk" in roh ? roh : { dk: roh, version: 1 };
  if (version != null && g.version !== version) {
    await idb((s) => s.delete(`konto:${owner}`), "readwrite");
    return null;
  }
  sitzung = { owner, ...g };
  melden();
  return g.dk;
}

// ---- Anmelde-Passkey dieser Sitzung (lib/passkey.ts) -------------------------
// Wer sich per Passkey anmeldet, hat dessen PRF-Geheimnis schon geliefert. War
// der Passkey noch keiner für die Notizen (oder die Adresse noch unbestätigt),
// bleibt hier der daraus abgeleitete, NICHT exportierbare Schlüssel liegen —
// nur im Speicher dieses Tabs. Beim nächsten Entsperren oder Einrichten kommt
// der Passkey dann ohne zweite Abfrage dazu. Gefährlicher als der Datenschlüssel
// selbst, der hier ebenso liegt, ist er nicht.

let anmeldung: { owner: number; credentialId: string; kek: CryptoKey } | null = null;

export function merkeAnmeldePasskey(owner: number, credentialId: string, kek: CryptoKey): void {
  anmeldung = { owner, credentialId, kek };
}

export function anmeldePasskey(owner: number): { credentialId: string; kek: CryptoKey } | null {
  return anmeldung?.owner === owner ? { credentialId: anmeldung.credentialId, kek: anmeldung.kek } : null;
}

export function vergissAnmeldePasskey(): void {
  anmeldung = null;
}

/** Sperren: Schlüssel aus Speicher und Gerät. Die Notizen bleiben beim Server. */
export async function lock(owner?: number): Promise<void> {
  sitzung = null;
  if (owner == null) anmeldung = null;
  if (owner != null) await idb((s) => s.delete(`konto:${owner}`), "readwrite");
  else await idb((s) => s.clear(), "readwrite");
  melden();
}

// ---- Server ---------------------------------------------------------------

export type NotePasskey = NoteKeysState["passkeys"][number];

export const fetchKeys = () => api.get<NoteKeysState>("/notes/keys");
export const createKeys = (keys: k.WrappedKeys) => api.put<NoteKeysState>("/notes/keys", keys);
/** Einrichten mit Passkey statt Passphrase (`lib/notiz-passkey.ts`). */
export const createKeysMitPasskey = (basis: Awaited<ReturnType<typeof k.neuerSchluessel>>["basis"], passkey: PasskeyVerpackung) =>
  api.put<NoteKeysState>("/notes/keys", { ...basis, passkey });
export const addPasskey = (keyVersion: number, passkey: PasskeyVerpackung) =>
  api.post<NoteKeysState>("/notes/passkeys", { ...passkey, key_version: keyVersion });
export const deletePasskey = (id: number) => api.del<NoteKeysState>(`/notes/passkeys/${id}`);
export const setRecovery = (keyVersion: number, wrappedRecovery: string) =>
  api.put<NoteKeysState>("/notes/keys/recovery", { key_version: keyVersion, wrapped_recovery: wrappedRecovery });
export const rewrapKeys = (keyVersion: number, neu: Awaited<ReturnType<typeof k.rewrap>>) =>
  api.put<NoteKeysState>("/notes/keys", { key_version: keyVersion, ...neu });
export const resetNotes = () => api.del<{ deleted: number }>("/notes/keys");

export type NoteArt = NoteEntry["kind"];

const pfad = (kind: TargetKind, key: string, art: NoteArt) =>
  `/notes/${kind}/${encodeURIComponent(key)}/${art}`;

/** The item's title beside its key: if the agenda was renumbered since the
 *  page was loaded, the server finds the item by it. */
export const titleQuery = (title?: string) => (title ? `&title=${encodeURIComponent(title)}` : "");

export interface Loaded<T> { doc: T | null; version: number; updatedAt: string; lesbar: boolean }

/** What a note is bound to when decrypting. `sealed_key` is the server's word
 *  and counts only within the same session: an item may move in its agenda, a
 *  note never to another session or decision — then it stays unreadable.
 *  Where the page knows what it asked for, it passes that, not the answer's. */
export const noteAad = (n: Pick<NoteEntry, "target_kind" | "target_key" | "sealed_key" | "kind">) =>
  k.aad(n.target_kind, n.sealed_key.split("|")[0] === n.target_key.split("|")[0] ? n.sealed_key : n.target_key, n.kind);

/** Eine Notiz (`note`) oder ein Mitschrieb (`transcript`) zu einem Ziel. */
export async function loadDoc<T>(dk: CryptoKey, kind: TargetKind, key: string, art: NoteArt, title?: string): Promise<Loaded<T> | null> {
  const r = await api.get<ApiAntwort<"/notes">>(`/notes?target_kind=${kind}&target_key=${encodeURIComponent(key)}${titleQuery(title)}`);
  const n = r.notes.find((x) => x.kind === art);
  if (!n) return null;
  const doc = await k.decryptNote<T>(dk, noteAad({ target_kind: kind, target_key: key, sealed_key: n.sealed_key, kind: art }), n.iv, n.ciphertext);
  return { doc, version: n.version, updatedAt: n.updated_at, lesbar: doc != null };
}

export type SaveResult<T> =
  | { ok: true; version: number; updatedAt: string | null }
  | { ok: false; conflict: Loaded<T> | null; neuerSchluessel?: boolean };

export type NoteBlob = Awaited<ReturnType<typeof k.encryptNote>>;

export const encryptDoc = <T>(dk: CryptoKey, kind: TargetKind, key: string, art: NoteArt, doc: T): Promise<NoteBlob> =>
  k.encryptNote(dk, k.aad(kind, key, art), doc);

/** `fertig`: derselbe Text, schon verschlüsselt (`encryptDoc`) — damit das
 *  Speichern beim Verlassen der Seite nicht auf WebCrypto warten muss.
 *  `title`: see `titleQuery`. */
export async function saveDoc<T>(dk: CryptoKey, keyVersion: number, kind: TargetKind, key: string, art: NoteArt,
  doc: T, baseVersion: number, fertig?: NoteBlob, title?: string): Promise<SaveResult<T>> {
  const blob = fertig ?? await encryptDoc(dk, kind, key, art, doc);
  try {
    const n = await api.put<NoteEntry>(pfad(kind, key, art), { ...blob, key_version: keyVersion, version: baseVersion, title },
      { keepalive: true });
    return { ok: true, version: n.version, updatedAt: n.updated_at };
  } catch (e) {
    return konfliktAus<T>(e, dk, keyVersion, kind, key, art);
  }
}

/** Ein 409 ist eine Frage, kein Fehler: der andere Stand, `null`, wenn die
 *  Notiz inzwischen weg ist — oder nur ein Satz, dann gilt der Schlüssel
 *  nicht mehr (auf einem anderen Gerät neu angefangen). */
async function konfliktAus<T>(e: unknown, dk: CryptoKey, keyVersion: number, kind: TargetKind, key: string, art: NoteArt): Promise<SaveResult<T>> {
  if (!(e instanceof ApiError) || e.status !== 409) throw e;
  let current: NoteEntry | null;
  try {
    current = (JSON.parse(e.message) as { current?: NoteEntry | null }).current ?? null;
  } catch {
    return { ok: false, conflict: null, neuerSchluessel: true };
  }
  if (!current) return { ok: false, conflict: null };
  // Under another key: not to be read here, and so nothing to choose between.
  if (current.key_version !== keyVersion) return { ok: false, conflict: null, neuerSchluessel: true };
  const alt = await k.decryptNote<T>(dk, noteAad({ target_kind: kind, target_key: key, sealed_key: current.sealed_key, kind: art }), current.iv, current.ciphertext);
  return { ok: false, conflict: { doc: alt, version: current.version, updatedAt: current.updated_at, lesbar: alt != null } };
}

/** Löschen heißt: genau die Fassung, auf der das leere Feld beruht. Hat ein
 *  anderes Gerät inzwischen weitergeschrieben, kommt dessen Stand zurück. */
export async function deleteDoc<T>(dk: CryptoKey, keyVersion: number, kind: TargetKind, key: string, art: NoteArt,
  baseVersion: number, title?: string): Promise<SaveResult<T>> {
  try {
    await api.del<void>(`${pfad(kind, key, art)}?version=${baseVersion}&key_version=${keyVersion}${titleQuery(title)}`, undefined, { keepalive: true });
    return { ok: true, version: 0, updatedAt: null };
  } catch (e) {
    return konfliktAus<T>(e, dk, keyVersion, kind, key, art);
  }
}

/** Alle Mitschriebe einer Sitzung: Punkt → eigenes Ergebnis. */
export async function sessionTranscripts(dk: CryptoKey, ksinr: number): Promise<Record<string, TranscriptDoc>> {
  const r = await api.get<ApiAntwort<"/notes">>("/notes?target_kind=agenda_item");
  const out: Record<string, TranscriptDoc> = {};
  for (const n of r.notes) {
    if (n.kind !== "transcript" || !n.target_key.startsWith(`${ksinr}|`)) continue;
    const doc = await k.decryptNote<TranscriptDoc>(dk, noteAad(n), n.iv, n.ciphertext);
    if (doc) out[n.target_key.slice(String(ksinr).length + 1)] = doc;
  }
  return out;
}

/** Was man beim Mitlesen festhält. `outcome` ist die EIGENE Einschätzung,
 *  nie das amtliche Ergebnis. */
export interface TranscriptDoc { text: string; outcome: "accepted" | "rejected" | "postponed" | "noted" | null }

export const OUTCOME_LABEL: Record<NonNullable<TranscriptDoc["outcome"]>, string> = {
  accepted: "Angenommen", rejected: "Abgelehnt", postponed: "Vertagt", noted: "Zur Kenntnis",
};

/** Mindestlänge der Passphrase: Sie schützt Notizen gegen jeden, der die
 *  Datenbank bekommt — und lässt sich, anders als ein Login, nicht bremsen. */
export const MIN_PASSPHRASE = 10;

/** Which note the field on a page opens with, for the next visit only: the
 *  shared one just joined or clicked in the list, or `private` for one's own.
 *  Without it the field shows whatever was open there last. */
export const OFFEN_KEY = "ratslotse:geteilte-notiz-offen";
export function openNoteNext(id: string): void {
  try { sessionStorage.setItem(OFFEN_KEY, id); } catch { /* private window */ }
}
