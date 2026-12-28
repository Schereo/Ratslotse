"use client";

/* „Meine Notiz" an einem Tagesordnungspunkt oder Beschluss (Schalter
   `notizen`, Plan `docs/plan-notizen-verschluesselt.md`, Bild
   `docs/entwurf-sitzungsseite/bilder/punkt-desktop-2.png` rechts unten).

   Mit dem Schalter `notizen-teilen` steht über dem Feld ein Umschalter:
   die eigene Notiz („Nur ich“), die gemeinsamen Notizen zu diesem Ziel und
   „Gemeinsam“ zum Anlegen. Die gemeinsame Ansicht (`shared-note.tsx`, Yjs,
   Live-Verbindung) lädt erst, wenn jemand sie öffnet. */

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { Check, Loader2, TriangleAlert } from "lucide-react";
import { Karte, LINK, NotizSchloss, SchlossZeichen, type Offen } from "@/components/notiz/notiz-schloss";
import type { SharedNote } from "@/components/notiz/shared-note";
import { Segmented } from "@/components/ui/segmented";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { newNoteKey, wrapForMe } from "@/lib/shared-note-crypto";
import type { Invitation } from "@/lib/shared-note-invite";
import { Anlegen, EinladungHier } from "@/components/notiz/gemeinsam-teile";
import type { ApiAntwort } from "@/lib/vertrag";
import { NoteField } from "@/components/notiz/note-field";
import { NoteView } from "@/components/notiz/note-view";
import type { NoteDocument } from "@/lib/doc-ref";
import { statusZeile, useVerschluesselt } from "@/components/notiz/use-verschluesselt";
import { titleQuery, type NoteDoc, type TargetKind } from "@/lib/notizen";

const leer: NoteDoc = { text: "" };
const istLeer = (d: NoteDoc) => !d.text.trim();

/** `rows`: Höhe des Felds — in der Seitenspalte knapp, als eigener Reiter
 *  der Punkt-Seite (neben dem Chat) mit Platz zum Schreiben. */
export function MeineNotiz({ targetKind, targetKey, title, wofuer = "Punkt", rows = 5, documents }: {
  targetKind: TargetKind; targetKey: string; wofuer?: "Punkt" | "Beschluss"; rows?: number;
  /** Der Titel des Punkts, wie das Ratsinfo ihn führt: Rückt die Nummer
   *  weiter, während die Seite offen ist, gehört die Notiz trotzdem zu ihm. */
  title?: string;
  /** Unterlagen, auf deren Seiten die Notiz verweisen kann (`doc-ref.tsx`). */
  documents?: NoteDocument[];
}) {
  return (
    <NotizSchloss titel="Meine Notiz" id="meine-notiz"
      angebot={`Notiere dir, was du zu diesem ${wofuer} wissen oder nachfragen willst. Nur du kannst es lesen.`}>
      {(o) => <Editor key={`${targetKind}|${targetKey}|${title ?? ""}`} o={o} targetKind={targetKind} targetKey={targetKey} title={title} wofuer={wofuer}
        rows={rows} documents={documents} />}
    </NotizSchloss>
  );
}

const SharedNoteView = dynamic(() => import("@/components/notiz/shared-note"), {
  ssr: false,
  loading: () => <p className="min-h-11 text-sm text-muted-foreground" role="status">Öffnet …</p>,
});

/** Nach dem Beitreten über eine Einladung: diese Notiz gleich öffnen. */
export const OFFEN_KEY = "ratslotse:geteilte-notiz-offen";

function Editor({ o, targetKind, targetKey, title, wofuer, rows, documents }: {
  o: Offen; targetKind: TargetKind; targetKey: string; title?: string; wofuer: string; rows: number; documents?: NoteDocument[];
}) {
  const v = useVerschluesselt<NoteDoc>(o, targetKind, targetKey, "note", leer, istLeer, title);
  const teilen = useFeature("notizen-teilen");
  const { user } = useAuth();
  const [geteilt, setGeteilt] = useState<SharedNote[] | null>(null);
  const [listeFehlt, setListeFehlt] = useState(false);
  const [einladungen, setEinladungen] = useState<Invitation[]>([]);
  const ansichtKey = `ratslotse:notiz-ansicht:${targetKind}|${targetKey}`;
  // Gleich beim Anlegen: nach dem Beitreten die neue Notiz, sonst die zuletzt
  // gewählte Ansicht dieses Punkts (auch nach dem Neuladen). Geprüft wird,
  // sobald die Liste da ist.
  const [ansicht, setAnsicht] = useState<string>(() => {
    try { return sessionStorage.getItem(OFFEN_KEY) || sessionStorage.getItem(ansichtKey) || "private"; } catch { return "private"; }
  });
  const [seed, setSeed] = useState<{ id: string; text: string } | null>(null);
  useEffect(() => {
    // Erst merken, wenn die Liste da ist — sonst überschriebe der erste
    // Stand („privat“) die gemerkte Notiz, bevor sie geprüft ist.
    if (geteilt === null || ansicht === "new") return;
    try { sessionStorage.setItem(ansichtKey, ansicht); } catch { /* privat */ }
  }, [ansicht, ansichtKey, geteilt]);

  const laden = useCallback(async () => {
    if (!teilen) return;
    try {
      const r = await api.get<ApiAntwort<"/shared-notes">>(
        `/shared-notes?target_kind=${targetKind}&target_key=${encodeURIComponent(targetKey)}${titleQuery(title)}`);
      setGeteilt(r.notes);
      setListeFehlt(false);
      setEinladungen(r.invitations.filter((i) => !i.already_member));
      try { sessionStorage.removeItem(OFFEN_KEY); } catch { /* privat */ }
      setAnsicht((a) => (a === "private" || a === "new" || r.notes.some((n) => n.id === a) ? a : "private"));
    } catch {
      // Die offene Notiz bleibt offen: Sie hat ihre eigene Verbindung, und
      // hinter einem Abruf, der gerade nicht ankam, ging sonst das Feld zu.
      setListeFehlt(true);
    }
  }, [teilen, targetKind, targetKey, title]);
  useEffect(() => { void laden(); }, [laden]);

  const wechseln = (neu: string) => {
    if (ansicht === "private") void v.jetztSpeichern();
    setAnsicht(neu);
  };
  const liste = geteilt ?? [];
  const aktiv = liste.find((n) => n.id === ansicht) ?? null;
  // Eine gemerkte gemeinsame Notiz, solange die Liste noch lädt: nicht kurz die eigene zeigen.
  const wartet = teilen && geteilt === null && ansicht !== "private" && ansicht !== "new";
  const name = (n: SharedNote) => {
    const andere = n.members.filter((m) => m.user_id !== o.owner).map((m) => m.display_name);
    if (!andere.length) return "Gemeinsam";
    return `Mit ${andere.slice(0, 2).join(", ")}${andere.length > 2 ? ` +${andere.length - 2}` : ""}`;
  };

  return (
    <Karte titel="Meine Notiz" id="meine-notiz" rechts={null}>
      {teilen && einladungen.map((i) => (
        <EinladungHier key={i.id} inv={i} o={o} onChanged={() => void laden()}
          onJoined={(id) => { setAnsicht(id); void laden(); }} />
      ))}
      {teilen && (
        <Segmented className="mb-3 flex-wrap" value={ansicht} onChange={wechseln} options={[
          { value: "private", label: "Nur ich" },
          ...liste.map((n) => ({ value: n.id, label: name(n) })),
          { value: "new", label: "+ Gemeinsam" },
        ]} />
      )}
      {ansicht === "new" ? (
        <Anlegen eigenerText={v.doc.text} onAnlegen={async (mitText) => {
          const nk = await newNoteKey();
          const w = await wrapForMe(o.dk, nk);
          const n = await api.post<ApiAntwort<"/shared-notes", "post">>("/shared-notes", { target_kind: targetKind, target_key: targetKey, title,
            key_iv: w.iv, key_ct: w.ct, key_version: o.keyVersion });
          if (mitText && v.doc.text.trim()) setSeed({ id: n.id, text: v.doc.text });
          setGeteilt((g) => [n, ...(g ?? [])]);
          setAnsicht(n.id);
        }} />
      ) : wartet ? (
        <p className="min-h-11 text-sm text-muted-foreground" role="status">
          {listeFehlt ? <>Die gemeinsame Notiz ist gerade nicht erreichbar. <button type="button" className="textlink" onClick={() => void laden()}>Nochmal laden</button></> : "Öffnet …"}
        </p>
      ) : aktiv ? (
        <SharedNoteView note={aktiv} dk={o.dk} keyVersion={o.keyVersion} meId={o.owner} meName={user?.display_name || "Ich"} rows={rows}
          documents={documents} seed={seed?.id === aktiv.id ? seed.text : undefined} onChanged={() => void laden()}
          corner={<SchlossZeichen text="Nur die Mitglieder können diese Notiz lesen. Sie wird auf euren Geräten verschlüsselt, Ratslotse sieht nur den verschlüsselten Text." />} />
      ) : (
        <PrivatesFeld v={v} wofuer={wofuer} rows={rows} documents={documents} />
      )}
    </Karte>
  );
}

function PrivatesFeld({ v, wofuer, rows, documents }: {
  v: ReturnType<typeof useVerschluesselt<NoteDoc>>; wofuer: string; rows: number; documents?: NoteDocument[];
}) {
  return (
    <>
      {v.unlesbar && (
        <p className="mb-2 text-hinweis text-amber-700 dark:text-amber-300">
          Diese Notiz lässt sich mit dem jetzigen Schlüssel nicht lesen. Was du schreibst, ersetzt sie.
        </p>
      )}
      <NoteField id="notiz-text" label={`Meine Notiz zu diesem ${wofuer}`} value={v.doc.text}
        disabled={v.zu} rows={rows} documents={documents}
        onChange={(text) => v.setDoc({ text })} onBlur={() => { void v.jetztSpeichern(); }}
        placeholder={`Was willst du dir zu diesem ${wofuer} merken?`} />
      {v.stand === "konflikt" && (
        <Konflikt text={v.konflikt?.doc?.text ?? ""} onUebernehmen={v.uebernehmen} onBehalten={v.behalten} was="Notiz" />
      )}
      <Speicherstand v={v} was="Deine Notiz"
        schloss="Nur du kannst diese Notiz lesen. Sie wird auf deinem Gerät verschlüsselt, Ratslotse sieht nur den verschlüsselten Text." />
    </>
  );
}

/** Die Zeile unter dem Feld: links, ob der Text von jetzt gespeichert ist —
 *  oder nicht geladen, dann mit dem Knopf, der es noch einmal versucht —,
 *  rechts das Schloss mit seiner Erklärung (`schloss`). */
export function Speicherstand({ v, was, schloss }: {
  v: Pick<ReturnType<typeof useVerschluesselt>, "stand" | "version" | "um" | "unlesbar" | "nochmalLaden">; was: string; schloss?: string;
}) {
  // Eine Notiz, die sich nicht lesen lässt, steht nicht da — das Feld ist leer.
  const z = v.unlesbar && v.stand === "bereit" ? null : statusZeile(v.stand, v.version, v.um);
  return (
    <div className="mt-1.5 flex items-start justify-between gap-2">
      <p className="flex min-h-6 min-w-0 items-start gap-1.5 py-0.5 text-meta text-muted-foreground" aria-live="polite">
        {v.stand === "ladefehler" ? (
          <span>{was} ist gerade nicht erreichbar. <button type="button" className="textlink" onClick={v.nochmalLaden}>Nochmal laden</button></span>
        ) : z && (
          <>
            {z.art === "laeuft" && <Loader2 className="mt-0.5 h-3.5 w-3.5 flex-none animate-spin motion-reduce:animate-none" aria-hidden />}
            {z.art === "gut" && <Check className="mt-0.5 h-3.5 w-3.5 flex-none text-emerald-600 dark:text-emerald-400" strokeWidth={2.5} aria-hidden />}
            {z.art === "warnung" && <TriangleAlert className="mt-0.5 h-3.5 w-3.5 flex-none text-amber-700 dark:text-amber-300" aria-hidden />}
            <span className={z.art === "warnung" ? "text-amber-700 dark:text-amber-300" : undefined}>
              {z.text}{z.zeit && <span className="whitespace-nowrap"> · {z.zeit}</span>}
            </span>
          </>
        )}
      </p>
      {schloss && <SchlossZeichen text={schloss} />}
    </div>
  );
}

/** `ergebnis`: beim Mitschrieb die Einschätzung, die dort steht — zwei
 *  Fassungen können sich nur darin unterscheiden. */
export function Konflikt({ text, ergebnis, onUebernehmen, onBehalten, was }: {
  text: string; ergebnis?: string; onUebernehmen: () => void; onBehalten: () => void; was: "Notiz" | "Mitschrieb";
}) {
  return (
    <div className="mt-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
      <p>Auf einem anderen Gerät wurde {was === "Notiz" ? "diese Notiz" : "dieser Mitschrieb"} inzwischen geändert.</p>
      {ergebnis && <p className="mt-1 font-medium">{ergebnis}</p>}
      {text.trim() ? <NoteView text={text} className="mt-1 text-sm" /> : !ergebnis && <p className="mt-1 italic">(leer)</p>}
      <div className="mt-2 flex flex-wrap gap-3">
        <button type="button" className={LINK} onClick={onUebernehmen}>Diese Fassung übernehmen</button>
        <button type="button" className={LINK} onClick={onBehalten}>Meine behalten</button>
      </div>
    </div>
  );
}
