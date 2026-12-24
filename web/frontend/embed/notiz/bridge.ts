/* The app side of the embedded shared notes (iOS, `EmbeddedNotesView.swift`).

   Tim's decision 04.12.2026: the app shows shared notes with the SAME code as
   the web — TipTap, Yjs, the live connection and the crypto — bundled into
   one page (`npm run embed:notiz`) that the app loads into a web view with
   the server's address as its origin. That origin makes the page a secure
   context (WebCrypto) and lets the live socket reach the server as it does
   on the web.

   What the page cannot do on its own, the app does:
   - every HTTP request goes through `nativeFetch`: the app adds its bearer
     token and answers with status and body (the page has no session);
   - the data key comes in once, as raw bytes in the configuration, is
     imported as a NON-extractable key and wiped from the configuration;
   - sharing and copying a link go to the app's share sheet. */

import type { NoteDocument } from "@/lib/doc-ref";

export interface EmbedTarget {
  kind: "decision" | "agenda_item";
  key: string;
  /** The item's title in the council's system (`titleQuery`). */
  title?: string;
  documents?: NoteDocument[];
  /** The own private note, for „Mit meiner Notiz beginnen". */
  ownText?: string;
  /** Open this shared note first (after joining through an invite). */
  openNote?: string | null;
  /** Create a shared note right away: the app showed the empty state
   *  natively, and „Anlegen" was tapped there. */
  create?: { withOwnText: boolean } | null;
}

export interface EmbedConfig {
  mode: "panel" | "invite";
  me: { id: number; name: string };
  keyVersion: number;
  /** The data key, base64 — read once by `main.tsx`, then emptied. */
  dk: string;
  dark: boolean;
  rows?: number;
  target?: EmbedTarget;
  /** `mode: "invite"`: join, no surface — the app draws the invite. */
  invite?: { id?: string | null; secret?: string | null; address?: string | null };
}

export interface NativeReply {
  status: number;
  /** The body as text, or base64 for `binary`. */
  body: string;
  contentType?: string | null;
}

type Handler = { postMessage(message: unknown): Promise<unknown> | void };

declare global {
  interface Window {
    __RATSLOTSE__?: EmbedConfig;
    webkit?: { messageHandlers?: Record<string, Handler | undefined> };
    /** The app calls this when the appearance changes. */
    ratslotseTheme?: (dark: boolean) => void;
  }
}

export function embedConfig(): EmbedConfig {
  const c = window.__RATSLOTSE__;
  if (!c) throw new Error("Die App hat keine Angaben mitgegeben.");
  return c;
}

/** One request through the app. Never throws for an HTTP status — that is
 *  the caller's business; only for a missing bridge. */
export async function nativeFetch(method: string, path: string, body?: string | null,
  binary = false): Promise<NativeReply> {
  const handler = window.webkit?.messageHandlers?.ratslotse;
  if (!handler) throw new Error("Keine Verbindung zur App.");
  return (await handler.postMessage({ method, path, body: body ?? null, binary })) as NativeReply;
}

export type EmbedEvent =
  | { type: "ready" }
  | { type: "changed"; notes: number; invitations: number }
  | { type: "opened"; target_kind: string; target_key: string; note_id: string }
  /** An invite by address is accepted, but no member has handed the note over yet. */
  | { type: "accepted" }
  /** Joining did not work; `message` is a sentence for the app to show. */
  | { type: "failed"; message: string }
  | { type: "share"; url: string }
  | { type: "copy"; text: string };

export function emit(event: EmbedEvent): void {
  window.webkit?.messageHandlers?.ratslotseEvent?.postMessage(event);
}
