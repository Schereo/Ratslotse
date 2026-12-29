import { beforeEach, describe, expect, it, vi } from "vitest";
import { speicherStub } from "./__testhilfen/speicher";
import * as Y from "yjs";
import { Awareness } from "y-protocols/awareness";
import { newNoteKey, type NoteKey } from "./shared-note-crypto";
import { clearPending } from "./note-pending";
import { SharedNoteLive, TicketRefused, type SocketLike } from "./shared-note-live";

/** Ein Relais im Speicher, das sich verhält wie `routers/shared_notes.py`:
 *  nummeriert, speichert, verteilt, ersetzt Änderungen durch einen Stand. */
class Relais {
  updates: { seq: number; iv: string; ct: string }[] = [];
  snapshot: { seq: number; iv: string; ct: string } | null = null;
  next = 1;
  clients = new Set<FakeSocket>();
  gesendet = 0;
  /** A dead line: sockets stay open, nothing gets through in either direction. */
  tot = false;

  socket = () => {
    const s = new FakeSocket(this);
    this.clients.add(s);
    queueMicrotask(() => { if (!this.tot) s.onopen?.(); });
    return s;
  };

  empfangen(von: FakeSocket, m: Record<string, unknown>) {
    if (this.tot) return;
    const an = (s: FakeSocket, x: object) => queueMicrotask(() => s.offen && s.onmessage?.({ data: JSON.stringify(x) }));
    if (m.t === "sync") {
      const since = m.since as number;
      const snap = this.snapshot && since < this.snapshot.seq ? this.snapshot : null;
      const ab = snap ? snap.seq : since;
      an(von, { t: "sync", snapshot: snap, updates: this.updates.filter((u) => u.seq > ab), next_seq: this.next });
    } else if (m.t === "update") {
      this.gesendet += 1;
      const u = { seq: this.next++, iv: m.iv as string, ct: m.ct as string };
      this.updates.push(u);
      an(von, { t: "ack", c: m.c, seq: u.seq });
      for (const s of this.clients) if (s !== von) an(s, { t: "update", ...u, from: 1 });
    } else if (m.t === "snapshot") {
      const upto = m.upto as number;
      const ok = upto > (this.snapshot?.seq ?? 0) && upto < this.next;
      if (ok) {
        this.snapshot = { seq: upto, iv: m.iv as string, ct: m.ct as string };
        this.updates = this.updates.filter((u) => u.seq > upto);
      }
      an(von, { t: "snapshot", ok, upto });
    } else if (m.t === "awareness") {
      for (const s of this.clients) if (s !== von) an(s, { ...m, from: 1 });
    }
  }
}

class FakeSocket implements SocketLike {
  offen = true;
  onopen: ((ev?: unknown) => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onclose: ((ev: { code: number }) => void) | null = null;
  constructor(private relais: Relais) {}
  send(data: string) { if (this.offen) this.relais.empfangen(this, JSON.parse(data)); }
  close(code = 1000) { this.trennen(code); }
  trennen(code: number) {
    if (!this.offen) return;
    this.offen = false;
    this.relais.clients.delete(this);
    queueMicrotask(() => this.onclose?.({ code }));
  }
}

/** Wait for what should happen, not for a fixed time: sealing and opening are
 *  asynchronous, and on a busy CI machine 30 ms were not enough (23.12.2026). */
const bis = (pruefung: () => void) => vi.waitFor(pruefung, { timeout: 4000, interval: 5 });

/** A short pause — only where something must NOT happen. */
const ruhe = (ms = 30) => new Promise((r) => setTimeout(r, ms));

const online = (...clients: { live: SharedNoteLive }[]) =>
  bis(() => { for (const c of clients) expect(c.live.status).toBe("online"); });
const offline = (c: { live: SharedNoteLive }) => bis(() => expect(c.live.status).toBe("offline"));

function client(relais: Relais, nk: NoteKey, extra: Partial<ConstructorParameters<typeof SharedNoteLive>[0]> = {}) {
  const doc = new Y.Doc();
  const awareness = new Awareness(doc);
  const live = new SharedNoteLive({
    noteId: "n1", owner: 1, nk, doc, awareness, ticket: async () => "t", socket: relais.socket, url: () => "test://",
    flushMs: 0, retryMs: [5], ...extra,
  });
  return { doc, awareness, live, text: () => doc.getText("t").toString() };
}

let lager: ReturnType<typeof speicherStub>;
beforeEach(() => {
  lager = speicherStub();
  vi.stubGlobal("localStorage", lager);
});

describe("Live-Verbindung einer gemeinsamen Notiz", () => {
  it("zwei schreiben gleichzeitig, beide sehen dasselbe", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    const anna = client(relais, nk);
    const ben = client(relais, nk);
    await online(anna, ben);
    anna.doc.getText("t").insert(0, "Hallo ");
    ben.doc.getText("t").insert(0, "Rat");
    await bis(() => {
      expect(anna.text()).toContain("Hallo ");
      expect(anna.text()).toContain("Rat");
      expect(anna.text()).toBe(ben.text());
    });
    // Beim Relais liegt nichts im Klartext.
    expect(JSON.stringify(relais.updates)).not.toContain("Hallo");
  });

  it("schnelles Tippen geht als eine zusammengefasste Änderung hinaus", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    const anna = client(relais, nk, { flushMs: 20 });
    await online(anna);
    for (const z of "Kosten") anna.doc.getText("t").insert(anna.doc.getText("t").length, z);
    await bis(() => expect(relais.gesendet).toBeGreaterThan(0));
    await ruhe(60);
    expect(relais.gesendet).toBe(1);
  });

  it("wer später kommt oder getrennt war, holt alles nach — Offline-Geschriebenes geht danach hinaus", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    let netz = true;
    const anna = client(relais, nk, { ticket: async () => { if (!netz) throw new Error("offline"); return "t"; } });
    await online(anna);
    anna.doc.getText("t").insert(0, "eins ");
    await bis(() => expect(relais.updates.length).toBe(1));
    netz = false;
    for (const s of [...relais.clients]) s.trennen(1006);
    await offline(anna);
    anna.doc.getText("t").insert(anna.doc.getText("t").length, "zwei");   // offline geschrieben
    await ruhe();
    expect(relais.updates.length).toBe(1);
    netz = true;
    await online(anna);
    const ben = client(relais, nk);
    await bis(() => expect(ben.text()).toBe("eins zwei"));
  });

  it("Feld zu, bevor es hinausging: der letzte Satz kommt trotzdem an", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    // lingerMs außer Reichweite: aufgelegt wird nur wegen der Bestätigung.
    const anna = client(relais, nk, { flushMs: 60, lingerMs: 60_000 });
    await online(anna);
    anna.doc.getText("t").insert(0, "letzter Satz");
    anna.live.destroy();
    await bis(() => expect(relais.clients.size).toBe(0));
    const ben = client(relais, nk);
    await bis(() => expect(ben.text()).toBe("letzter Satz"));
    await bis(() => expect(lager.length).toBe(0));
  });

  it("offline geschrieben, Feld zu: die nächste Verbindung liefert es nach — nur beim selben Konto", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    const anna = client(relais, nk, { retryMs: [10_000] });
    await online(anna);
    for (const s of [...relais.clients]) s.trennen(1006);
    await offline(anna);
    anna.doc.getText("t").insert(0, "offline");
    anna.live.destroy();
    await bis(() => expect(lager.length).toBe(1));
    expect(lager.getItem(lager.key(0)!)).not.toContain("offline");

    const fremd = client(relais, nk, { owner: 2 });
    await online(fremd);
    await ruhe();
    expect(fremd.text()).toBe("");
    const wieder = client(relais, nk);
    await bis(() => {
      expect(wieder.text()).toBe("offline");
      expect(fremd.text()).toBe("offline");
      expect(lager.length).toBe(0);
    });
  });

  it("offline auf einem Stand weitergeschrieben, den das neue Feld noch nicht kennt: alles kommt an", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    const ben = client(relais, nk);
    await online(ben);
    ben.doc.getText("t").insert(0, "Basis ");
    const anna = client(relais, nk, { retryMs: [10_000] });
    await bis(() => expect(anna.text()).toBe("Basis "));
    for (const s of [...relais.clients]) s.trennen(1006);
    await offline(anna);
    anna.doc.getText("frei").insert(0, "geht ohne Basis");
    anna.doc.getText("t").insert(6, "braucht sie");
    anna.live.destroy();
    await bis(() => expect(lager.length).toBe(1));
    const wieder = client(relais, nk);
    await bis(() => expect(wieder.text()).toBe("Basis braucht sie"));
    const neu = client(relais, nk);
    await bis(() => {
      expect(neu.text()).toBe("Basis braucht sie");
      expect(neu.doc.getText("frei").toString()).toBe("geht ohne Basis");
    });
  });

  it("zwei Fenster offline: Das zweite räumt nicht weg, was im ersten inzwischen dazukam", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    const eins = client(relais, nk, { ticket: async () => { throw new Error("offline"); }, retryMs: [10_000], keepMs: 1 });
    eins.doc.getText("t").insert(0, "eins ");
    await bis(() => expect(lager.length).toBe(1));
    const kopie = () => lager.getItem(lager.key(0)!);
    const vorher = kopie();
    let netz = false;
    const zwei = client(relais, nk, { ticket: async () => { if (!netz) throw new Error("offline"); return "t"; }, retryMs: [40] });
    await bis(() => expect(zwei.text()).toBe("eins "));
    eins.doc.getText("t").insert(5, "zwei");
    eins.live.destroy();
    await bis(() => expect(kopie()).not.toBe(vorher));
    netz = true;
    await online(zwei);
    await bis(() => expect(relais.updates.length).toBe(1));
    await ruhe();   // die Bestätigung, nach der `zwei` aufräumt
    expect(zwei.text()).toBe("eins ");
    const wieder = client(relais, nk);
    await bis(() => expect(wieder.text()).toBe("eins zwei"));
  });

  it("abgemeldet, während das Feld noch offen ist: Es legt nichts mehr ab", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    const anna = client(relais, nk, { ticket: async () => { throw new Error("offline"); }, retryMs: [10_000], keepMs: 1 });
    anna.doc.getText("t").insert(0, "offen");
    await bis(() => expect(lager.length).toBe(1));
    clearPending();
    anna.live.destroy();
    await ruhe();
    expect(lager.length).toBe(0);
  });

  it("nach vielen Änderungen ersetzt ein Stand die Liste — Neue lesen ihn", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    const anna = client(relais, nk, { compactAfter: 3 });
    await online(anna);
    for (let i = 0; i < 5; i++) {
      anna.doc.getText("t").insert(anna.doc.getText("t").length, `${i}`);
      await bis(() => expect(relais.gesendet).toBe(i + 1));
    }
    await bis(() => {
      expect(relais.snapshot).not.toBeNull();
      expect(relais.updates.length).toBeLessThan(3);
    });
    const ben = client(relais, nk);
    await bis(() => expect(ben.text()).toBe("01234"));
  });

  it("mit fremdem Schlüssel kommt nichts an, und nichts bricht", async () => {
    const relais = new Relais();
    const anna = client(relais, await newNoteKey());
    const fremd = client(relais, await newNoteKey());
    await online(anna, fremd);
    anna.doc.getText("t").insert(0, "geheim");
    await bis(() => expect(relais.updates.length).toBe(1));
    await ruhe();
    expect(fremd.text()).toBe("");
    expect(fremd.live.status).toBe("online");
  });

  it("tote Leitung: nicht mehr „Live“, und danach kommt alles an — auch bei dem, der nur liest", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    const anna = client(relais, nk, { answerMs: 60 });
    const ben = client(relais, nk, { answerMs: 60, heartbeatMs: 20 });
    await online(anna, ben);
    relais.tot = true;
    anna.doc.getText("t").insert(0, "ohne Antwort");
    await offline(anna);
    await offline(ben);
    relais.tot = false;
    await online(anna, ben);
    await bis(() => expect(ben.text()).toBe("ohne Antwort"));
    expect(anna.text()).toBe("ohne Antwort");
    anna.live.destroy();
    ben.live.destroy();
  });

  it("entfernt: keine neue Verbindung mehr", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    let erlaubt = true;
    const anna = client(relais, nk, { ticket: async () => { if (!erlaubt) throw new TicketRefused(); return "t"; } });
    await online(anna);
    for (const s of [...relais.clients]) s.trennen(4403);
    await bis(() => expect(anna.live.status).toBe("removed"));
    erlaubt = false;
    await ruhe();
    expect(relais.clients.size).toBe(0);
  });

  it("die Anwesenheit (Name, Cursor) kommt verschlüsselt beim anderen an", async () => {
    const relais = new Relais();
    const nk = await newNoteKey();
    const anna = client(relais, nk);
    const ben = client(relais, nk);
    await online(anna, ben);
    anna.awareness.setLocalStateField("user", { name: "Anna", color: "#0a6" });
    await bis(() => {
      const states = [...ben.awareness.getStates().values()].map((s) => (s as { user?: { name: string } }).user?.name);
      expect(states).toContain("Anna");
    });
  });
});
