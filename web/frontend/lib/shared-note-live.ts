/* The live connection of a shared note: a Yjs document in the browser, kept
   in step with everyone else's through the server (`routers/shared_notes.py`).

   Everything that leaves the browser is sealed with the note key
   (`lib/shared-note-crypto.ts`): updates, snapshots, presence (cursor and
   name). The server numbers updates (`seq`), stores and relays them.

   - Typing is gathered for a moment (`flushMs`) and sent as ONE merged update.
   - After a gap the connection asks for everything since the last number it
     has (`sync`); what was sent but not confirmed goes again — Yjs applies an
     update twice without harm.
   - Every `compactAfter` updates a member sends a snapshot; the server then
     drops the updates it covers, so a note never becomes an endless log.
   - Messages are handled strictly in order (decrypting is asynchronous; two
     updates applied the other way round would still merge, but the sequence
     numbers would no longer tell what is missing).

   - What the server has not confirmed outlives this connection: closing the
     field waits for the last confirmation, and whatever is still open then
     lies sealed on the device (`lib/note-pending.ts`) and goes out with the
     next connection to this note (23.12.2026: switching to one's own note
     while offline used to throw it away).

   - A line can be dead without the browser noticing (Wi-Fi in a crowded
     council chamber): the socket stays open and nothing comes back. Whatever
     asks for an answer therefore waits only so long (`answerMs`), then the
     connection counts as gone and is built anew. Every `heartbeatMs` it asks
     by itself, so that somebody who only reads does not sit in front of an
     old text marked „Live" either (29.12.2026).

   The socket and the ticket are injected, so the tests run two clients and a
   relay in memory. */

import * as Y from "yjs";
import { Awareness, applyAwarenessUpdate, encodeAwarenessUpdate } from "y-protocols/awareness";
import { dropPending, parsePending, pendingEra, pendingKeys, rawPending, writePending } from "@/lib/note-pending";
import { openBlob, sealBlob, type NoteKey, type Sealed } from "@/lib/shared-note-crypto";

export type LiveStatus = "connecting" | "online" | "offline" | "removed" | "closed";

export interface SocketLike {
  send(data: string): void;
  close(code?: number): void;
  onopen: ((ev?: unknown) => void) | null;
  onmessage: ((ev: { data: string }) => void) | null;
  onclose: ((ev: { code: number }) => void) | null;
}

export class TicketRefused extends Error {}

export interface LiveOptions {
  noteId: string;
  /** Whose changes these are — another account on this device gets none of them. */
  owner: number;
  nk: NoteKey;
  doc: Y.Doc;
  awareness: Awareness;
  /** Eine Einmal-Kennung vom Server; `TicketRefused`, wenn man nicht mehr dabei ist. */
  ticket: () => Promise<string>;
  socket?: (url: string) => SocketLike;
  url?: (noteId: string, ticket: string) => string;
  onStatus?: (s: LiveStatus) => void;
  onPresence?: (online: number[]) => void;
  /** Jemand hat eine Einladung per Adresse angenommen und wartet auf den Schlüssel. */
  onPending?: () => void;
  compactAfter?: number;
  flushMs?: number;
  retryMs?: number[];
  /** Unconfirmed for this long: keep a copy on the device. */
  keepMs?: number;
  /** After closing the field, wait this long for the last confirmation. */
  lingerMs?: number;
  /** No answer for this long: the line is dead. Doubles with every miss in a
   *  row — on a slow line a large change simply takes its time. */
  answerMs?: number;
  /** Ask for news this often even when nothing is typed. */
  heartbeatMs?: number;
}

/** Herkunft entfernter Änderungen — sie gehen nicht noch einmal hinaus. */
export const REMOTE = Symbol("remote");

/** Without a connection the copy on the device follows this soon. */
const OFFLINE_KEEP_MS = 120;
/** Copies being sealed right now, by note: whoever reopens the field at once waits for them. */
const sealing = new Map<string, Promise<void>>();

function defaultSocket(url: string): SocketLike {
  return new WebSocket(url) as unknown as SocketLike;
}

function liveUrl(noteId: string, ticket: string): string {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}/api/shared-notes/${encodeURIComponent(noteId)}/live?ticket=${encodeURIComponent(ticket)}`;
}

export class SharedNoteLive {
  status: LiveStatus = "connecting";
  /** Die eigene Konto-Kennung, sobald der Server sie gesagt hat. */
  you: number | null = null;
  private ws: SocketLike | null = null;
  private lastSeq = 0;
  private snapshotSeq = 0;
  private got = new Set<number>();
  private synced = false;
  private pending: Uint8Array[] = [];
  private unacked = new Map<number, Uint8Array>();
  private counter = 0;
  private flushTimer: ReturnType<typeof setTimeout> | null = null;
  private awTimer: ReturnType<typeof setTimeout> | null = null;
  private awChanged = new Set<number>();
  private retry = 0;
  private stopped = false;
  private leaving: ReturnType<typeof setTimeout> | null = null;
  private keepTimer: ReturnType<typeof setTimeout> | null = null;
  private readonly keepPrefix: string;
  private readonly keepKey: string;
  /** Copies of earlier connections, taken over and not confirmed yet — as
   *  they were read: another window may still be writing to its own. */
  private inherited: { key: string; raw: string }[] = [];
  private readonly era = pendingEra();
  private kept = false;
  private compacting = false;
  private inbox: Promise<void> = Promise.resolve();
  private outbox: Promise<void> = Promise.resolve();
  private readonly compactAfter: number;
  private readonly flushMs: number;
  private readonly retryMs: number[];
  private readonly keepMs: number;
  private readonly lingerMs: number;
  private readonly answerMs: number;
  private readonly heartbeatMs: number;
  private answerTimer: ReturnType<typeof setTimeout> | null = null;
  private beatTimer: ReturnType<typeof setTimeout> | null = null;
  private misses = 0;

  constructor(private readonly o: LiveOptions) {
    this.compactAfter = o.compactAfter ?? 200;
    this.flushMs = o.flushMs ?? 60;
    this.retryMs = o.retryMs ?? [1000, 2000, 5000, 10000];
    this.keepMs = o.keepMs ?? 1000;
    this.lingerMs = o.lingerMs ?? 3000;
    this.answerMs = o.answerMs ?? 8000;
    this.heartbeatMs = o.heartbeatMs ?? 30_000;
    this.keepPrefix = `shared:${o.owner}:${o.noteId}:`;
    // One place per connection: a field that is still closing must not clear
    // the copy of the one just opened.
    this.keepKey = this.keepPrefix + Math.random().toString(36).slice(2, 10);
    o.doc.on("update", this.onDoc);
    o.awareness.on("update", this.onAwareness);
    if (typeof document !== "undefined") document.addEventListener("visibilitychange", this.onHidden);
    void this.takeOver().catch(() => {}).then(() => this.connect());
  }

  /** The tab goes to the back or closes: what is not confirmed goes into the copy now. */
  private onHidden = () => {
    if (document.visibilityState === "hidden") void this.keep().catch(() => {});
  };

  destroy(): void {
    if (this.stopped && this.status !== "removed") return;
    this.o.doc.off("update", this.onDoc);
    this.o.awareness.off("update", this.onAwareness);
    if (typeof document !== "undefined") document.removeEventListener("visibilitychange", this.onHidden);
    if (this.flushTimer) clearTimeout(this.flushTimer);
    if (this.awTimer) clearTimeout(this.awTimer);
    if (this.status !== "removed" && this.unsent().length) {
      // The document goes away with the field; what is typed is in the
      // updates. Send the rest, and keep a copy in case it does not arrive.
      this.flush();
      sealing.set(this.keepPrefix, this.keep().catch(() => {}));
      if (this.ws && this.synced) this.leaving = setTimeout(() => this.hangUp(), this.lingerMs);
    }
    this.stopped = true;
    if (!this.leaving) this.hangUp();
    this.setStatus("closed");
  }

  private hangUp() {
    if (this.leaving) clearTimeout(this.leaving);
    if (this.keepTimer) clearTimeout(this.keepTimer);
    this.leaving = null;
    this.quiet();
    this.ws?.close(1000);
    this.ws = null;
  }

  /** Something is on its way that the server answers. */
  private expectAnswer() {
    this.answerTimer ??= setTimeout(() => {
      this.answerTimer = null;
      this.misses += 1;
      this.lost();
    }, this.patience());
  }

  private quiet() {
    if (this.answerTimer) clearTimeout(this.answerTimer);
    if (this.beatTimer) clearTimeout(this.beatTimer);
    this.answerTimer = null;
    this.beatTimer = null;
  }

  private patience(): number {
    return Math.min(this.answerMs * 2 ** this.misses, 60_000);
  }

  /** A request on a dead line can hang for minutes; the next try must not wait for it. */
  private inTime<T>(p: Promise<T>): Promise<T> {
    let t: ReturnType<typeof setTimeout>;
    return Promise.race([p, new Promise<never>((_, no) => { t = setTimeout(() => no(new Error("no answer")), this.patience()); })])
      .finally(() => clearTimeout(t));
  }

  /** The server answered US (what others write does not count: it says
   *  nothing about our side). Start waiting anew for what is still open. */
  private answered() {
    this.quiet();
    if (this.stopped || !this.ws) return;
    if (this.unacked.size) this.expectAnswer();
    this.beatTimer = setTimeout(() => {
      this.beatTimer = null;
      if (!this.ws || !this.synced) return;
      this.send({ t: "sync", since: this.lastSeq });
      this.expectAnswer();
    }, this.heartbeatMs);
  }

  /** The socket still claims to be open, but nothing comes back. */
  private lost() {
    const ws = this.ws;
    if (!ws) return;
    this.ws = null;
    this.quiet();
    this.synced = false;
    this.compacting = false;
    ws.close(1000);
    if (this.leaving) { this.hangUp(); return; }
    if (this.stopped) return;
    this.setStatus("offline");
    this.later();
  }

  /** Changes the server has not confirmed, oldest first. */
  private unsent(): Uint8Array[] {
    return [...this.unacked.values(), ...this.pending];
  }

  /** Seal the unconfirmed changes into the device's storage. */
  private async keep(): Promise<void> {
    if (this.keepTimer) clearTimeout(this.keepTimer);
    this.keepTimer = null;
    const open = this.unsent();
    if (!open.length) return;
    this.kept = true;
    const s = await sealBlob(this.o.nk, this.o.noteId, "update", open.length === 1 ? open[0] : Y.mergeUpdates(open));
    if (this.unsent().length) writePending(this.keepKey, s, this.era);
  }

  /** Everything has arrived: clear the copies, and hang up if the field is gone. */
  private confirmed() {
    if (this.unsent().length) return;
    if (this.keepTimer) clearTimeout(this.keepTimer);
    this.keepTimer = null;
    if (this.kept) dropPending(this.keepKey);
    for (const { key, raw } of this.inherited) dropPending(key, raw);
    this.kept = false;
    this.inherited = [];
    if (this.leaving) this.hangUp();
  }

  /** What an earlier connection to this note could not deliver: into the
   *  document and in line for sending. Always the whole update — what the
   *  document can take in already is only part of it when an earlier change
   *  is missing here. Twice does no harm. */
  private async takeOver(): Promise<void> {
    await sealing.get(this.keepPrefix);
    for (const key of pendingKeys(this.keepPrefix)) {
      const raw = rawPending(key);
      const s = parsePending<Sealed>(raw);
      const u = s && await openBlob(this.o.nk, this.o.noteId, "update", s);
      if (this.stopped) return;
      if (!u || raw == null) { dropPending(key, raw ?? undefined); continue; }
      this.inherited.push({ key, raw });
      Y.applyUpdate(this.o.doc, u, REMOTE);
      this.pending.push(u);
    }
  }

  private setStatus(s: LiveStatus) {
    if (this.status === s) return;
    this.status = s;
    this.o.onStatus?.(s);
  }

  private async connect(): Promise<void> {
    if (this.stopped) return;
    this.setStatus(this.retry ? "offline" : "connecting");
    let ticket: string;
    try {
      ticket = await this.inTime(this.o.ticket());
    } catch (e) {
      if (e instanceof TicketRefused) {
        this.removed();
        return;
      }
      this.later();
      return;
    }
    if (this.stopped) return;
    const ws = (this.o.socket ?? defaultSocket)((this.o.url ?? liveUrl)(this.o.noteId, ticket));
    this.ws = ws;
    this.expectAnswer();
    ws.onopen = () => ws.send(JSON.stringify({ t: "sync", since: this.lastSeq }));
    ws.onmessage = (ev) => {
      this.inbox = this.inbox.then(() => this.handle(String(ev.data))).catch(() => {});
    };
    ws.onclose = (ev) => {
      if (this.ws !== ws) return;
      this.ws = null;
      this.quiet();
      this.synced = false;
      this.compacting = false;
      if (this.leaving) { this.hangUp(); return; }
      if (ev.code === 4403 || ev.code === 4404) {
        this.removed();
        return;
      }
      if (!this.stopped) {
        this.setStatus("offline");
        this.later();
      }
    };
  }

  /** Not a member any more: nothing of ours goes there again. */
  private removed() {
    this.stopped = true;
    this.pending = [];
    this.unacked.clear();
    this.kept = true;
    this.confirmed();
    this.setStatus("removed");
  }

  private later() {
    const wait = this.retryMs[Math.min(this.retry, this.retryMs.length - 1)];
    this.retry += 1;
    setTimeout(() => void this.connect(), wait);
  }

  private send(m: object) {
    this.ws?.send(JSON.stringify(m));
  }

  private mark(seq: number) {
    if (seq <= this.lastSeq) return;
    this.got.add(seq);
    while (this.got.delete(this.lastSeq + 1)) this.lastSeq += 1;
  }

  private async applyRemote(kind: "update" | "snapshot", s: Sealed): Promise<void> {
    const u = await openBlob(this.o.nk, this.o.noteId, kind, s);
    // Was sich nicht öffnen lässt, ist nicht von uns — liegen lassen statt abbrechen.
    if (u) Y.applyUpdate(this.o.doc, u, REMOTE);
  }

  private async handle(data: string): Promise<void> {
    let m: Record<string, unknown>;
    try {
      m = JSON.parse(data);
    } catch {
      return;
    }
    // The field is gone, only what gets the rest delivered still counts.
    if (this.stopped && m.t !== "ack" && m.t !== "snapshot") return;
    switch (m.t) {
      case "hello":
        this.you = typeof m.you === "number" ? m.you : null;
        break;
      case "sync": {
        const snap = m.snapshot as (Sealed & { seq: number }) | null;
        if (snap) {
          await this.applyRemote("snapshot", snap);
          this.snapshotSeq = snap.seq;
          if (snap.seq > this.lastSeq) {
            this.lastSeq = snap.seq;
            for (const g of this.got) if (g <= this.lastSeq) this.got.delete(g);
          }
        }
        for (const u of (m.updates as (Sealed & { seq: number })[]) ?? []) {
          await this.applyRemote("update", u);
          this.mark(u.seq);
        }
        this.synced = true;
        this.retry = 0;
        this.setStatus("online");
        // Unbestätigtes noch einmal — doppelt angewendet schadet nichts.
        if (this.unacked.size) {
          this.pending.unshift(...this.unacked.values());
          this.unacked.clear();
        }
        this.flush();
        // Only if nothing is open: a large change that never gets through in
        // time must be given longer, not start over after every sync.
        if (!this.unsent().length) this.misses = 0;
        this.answered();
        this.announce([...this.o.awareness.getStates().keys()].filter((c) => c === this.o.doc.clientID));
        this.maybeCompact();
        break;
      }
      case "update":
        await this.applyRemote("update", m as unknown as Sealed);
        this.mark(m.seq as number);
        this.maybeCompact();
        break;
      case "ack":
        this.unacked.delete(m.c as number);
        this.misses = 0;
        this.answered();
        this.mark(m.seq as number);
        this.confirmed();
        if (!this.stopped) this.maybeCompact();
        break;
      case "full": {
        // Die Liste beim Server ist voll: erst ein Stand, dann diese Änderung noch einmal.
        const u = this.unacked.get(m.c as number);
        if (u) {
          this.unacked.delete(m.c as number);
          this.pending.unshift(u);
        }
        this.maybeCompact(true);
        this.answered();
        break;
      }
      case "snapshot":
        this.compacting = false;
        if (m.ok) this.snapshotSeq = Math.max(this.snapshotSeq, m.upto as number);
        this.flush();
        this.answered();
        break;
      case "awareness": {
        const u = await openBlob(this.o.nk, this.o.noteId, "awareness", m as unknown as Sealed);
        if (u) applyAwarenessUpdate(this.o.awareness, u, REMOTE);
        break;
      }
      case "presence":
        this.o.onPresence?.((m.online as number[]) ?? []);
        break;
      case "pending":
        this.o.onPending?.();
        break;
    }
  }

  private onDoc = (update: Uint8Array, origin: unknown) => {
    if (origin === REMOTE) return;
    this.pending.push(update);
    // Without a line nothing but this copy holds what is typed: soon, then.
    const wait = this.ws && this.synced ? this.keepMs : Math.min(this.keepMs, OFFLINE_KEEP_MS);
    this.keepTimer ??= setTimeout(() => void this.keep(), wait);
    if (this.flushTimer) return;
    this.flushTimer = setTimeout(() => {
      this.flushTimer = null;
      this.flush();
    }, this.flushMs);
  };

  private flush() {
    if (!this.ws || !this.synced || this.compacting || !this.pending.length) return;
    const merged = this.pending.length === 1 ? this.pending[0] : Y.mergeUpdates(this.pending);
    this.pending = [];
    const c = ++this.counter;
    this.unacked.set(c, merged);
    this.outbox = this.outbox.then(async () => {
      const s = await sealBlob(this.o.nk, this.o.noteId, "update", merged);
      this.send({ t: "update", ...s, c });
      this.expectAnswer();
    }).catch(() => {});
  }

  private onAwareness = ({ added, updated, removed }: { added: number[]; updated: number[]; removed: number[] },
    origin: unknown) => {
    if (origin === REMOTE) return;
    for (const c of [...added, ...updated, ...removed]) this.awChanged.add(c);
    if (this.awTimer) return;
    this.awTimer = setTimeout(() => {
      this.awTimer = null;
      const clients = [...this.awChanged];
      this.awChanged.clear();
      this.announce(clients);
    }, 250);
  };

  private announce(clients: number[]) {
    if (!this.ws || !this.synced || !clients.length) return;
    const u = encodeAwarenessUpdate(this.o.awareness, clients);
    this.outbox = this.outbox.then(async () => {
      this.send({ t: "awareness", ...(await sealBlob(this.o.nk, this.o.noteId, "awareness", u)) });
    }).catch(() => {});
  }

  private maybeCompact(force = false) {
    if (!this.ws || !this.synced || this.compacting) return;
    if (!force && (this.pending.length || this.unacked.size)) return;
    if (!force && this.lastSeq - this.snapshotSeq < this.compactAfter) return;
    if (this.lastSeq <= this.snapshotSeq) return;
    this.compacting = true;
    const upto = this.lastSeq;
    const state = Y.encodeStateAsUpdate(this.o.doc);
    this.outbox = this.outbox.then(async () => {
      this.send({ t: "snapshot", upto, ...(await sealBlob(this.o.nk, this.o.noteId, "snapshot", state)) });
    }).catch(() => {});
  }
}
