/* The shared notes of one agenda item or decision, inside the app.

   The web shows them in the card „Meine Notiz" next to the private note
   (`components/notiz/meine-notiz.tsx`); in the app the private note stays
   native and this panel opens as a sheet beside it. Everything else is the
   web's code: invitations (`EinladungHier`), creating (`Anlegen`), the live
   note (`SharedNoteView`). */

import { useCallback, useEffect, useRef, useState } from "react";
import type { Offen } from "@/components/notiz/notiz-schloss";
import SharedNoteView, { type SharedNote } from "@/components/notiz/shared-note";
import { Anlegen, EinladungHier } from "@/components/notiz/gemeinsam-teile";
import { Segmented } from "@/components/ui/segmented";
import { api } from "@/lib/api";
import { newNoteKey, wrapForMe } from "@/lib/shared-note-crypto";
import type { Invitation } from "@/lib/shared-note-invite";
import type { ApiAntwort } from "@/lib/vertrag";
import { emit, type EmbedConfig, type EmbedTarget } from "./bridge";

const NEU = "new";

export function Panel({ o, cfg, target }: { o: Offen; cfg: EmbedConfig; target: EmbedTarget }) {
  const [notes, setNotes] = useState<SharedNote[] | null>(null);
  const [einladungen, setEinladungen] = useState<Invitation[]>([]);
  const [ansicht, setAnsicht] = useState<string>(target.openNote ?? "");
  const [seed, setSeed] = useState<{ id: string; text: string } | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);

  const laden = useCallback(async () => {
    try {
      const r = await api.get<ApiAntwort<"/shared-notes">>(
        `/shared-notes?target_kind=${target.kind}&target_key=${encodeURIComponent(target.key)}${target.title ? `&title=${encodeURIComponent(target.title)}` : ""}`);
      const offen = r.invitations.filter((i) => !i.already_member);
      setNotes(r.notes);
      setEinladungen(offen);
      setFehler(null);
      // Eine gewählte Notiz bleibt; sonst die erste, ohne Notiz das Anlegen.
      setAnsicht((a) => (a === NEU || r.notes.some((n) => n.id === a) ? a : r.notes[0]?.id ?? NEU));
      emit({ type: "changed", notes: r.notes.length, invitations: offen.length });
    } catch (e) {
      setNotes((n) => n ?? []);
      setFehler(e instanceof Error ? e.message : "Das hat nicht geklappt.");
    }
  }, [target.kind, target.key, target.title]);
  useEffect(() => { void laden(); }, [laden]);

  const anlegen = useCallback(async (mitText: boolean) => {
    const nk = await newNoteKey();
    const w = await wrapForMe(o.dk, nk);
    const n = await api.post<ApiAntwort<"/shared-notes", "post">>("/shared-notes", {
      target_kind: target.kind, target_key: target.key, title: target.title,
      key_iv: w.iv, key_ct: w.ct, key_version: o.keyVersion,
    });
    if (mitText && target.ownText?.trim()) setSeed({ id: n.id, text: target.ownText });
    setNotes((g) => [n, ...(g ?? [])]);
    setAnsicht(n.id);
    void laden();
  }, [o, target, laden]);

  // Die App zeigt den leeren Zustand selbst und öffnet die Seite erst mit
  // „Anlegen" (`create`) — dann legt sie hier gleich an, einmal.
  const angelegt = useRef(false);
  useEffect(() => {
    if (!target.create || notes === null || angelegt.current) return;
    angelegt.current = true;
    anlegen(target.create.withOwnText).catch((e) =>
      setFehler(e instanceof Error ? e.message : "Das hat nicht geklappt."));
  }, [target.create, notes, anlegen]);

  const liste = notes ?? [];
  const aktiv = liste.find((n) => n.id === ansicht) ?? null;
  const name = (n: SharedNote) => {
    const andere = n.members.filter((m) => m.user_id !== o.owner).map((m) => m.display_name);
    if (!andere.length) return "Gemeinsam";
    return `Mit ${andere.slice(0, 2).join(", ")}${andere.length > 2 ? ` +${andere.length - 2}` : ""}`;
  };

  return (
    <div className="space-y-3">
      {einladungen.map((i) => (
        <EinladungHier key={i.id} inv={i} o={o} onChanged={() => void laden()}
          onJoined={(id) => { setAnsicht(id); void laden(); }} />
      ))}
      {notes === null ? (
        <p className="min-h-11 text-sm text-muted-foreground" role="status">Lädt …</p>
      ) : (
        <>
          {liste.length > 0 && (
            <Segmented className="flex-wrap" value={aktiv ? aktiv.id : NEU} onChange={setAnsicht} options={[
              ...liste.map((n) => ({ value: n.id, label: name(n) })),
              { value: NEU, label: "+ Neu" },
            ]} />
          )}
          {aktiv ? (
            <SharedNoteView note={aktiv} dk={o.dk} keyVersion={o.keyVersion} meId={o.owner} meName={cfg.me.name}
              rows={cfg.rows ?? 8} documents={target.documents}
              seed={seed?.id === aktiv.id ? seed.text : undefined} onChanged={() => void laden()} />
          ) : target.create && !fehler ? (
            <p className="min-h-11 text-sm text-muted-foreground" role="status">Legt an …</p>
          ) : (
            <Anlegen eigenerText={target.ownText ?? ""} onAnlegen={anlegen} />
          )}
        </>
      )}
      {fehler && <p className="text-sm text-destructive" role="alert">{fehler}</p>}
    </div>
  );
}
