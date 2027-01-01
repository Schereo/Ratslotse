"use client";

/* The note somebody prepared for an item, next to it while it is being
   debated: read-only, above „Mein Mitschrieb". Until 23.12.2026 the
   follow-along view knew only the transcript, and whoever wanted to look up
   the questions from the day before had to leave the session for the item
   page.

   Drawn inside the lock of the transcript (`mitschrieb.tsx`), so there is one
   place to unlock and nothing at all for people without a note. „Bearbeiten"
   puts the real note card in its place; the two never run side by side,
   because each keeps its own version of the same text. */

import { useEffect, useRef, useState } from "react";
import { MeineNotiz, Speicherstand } from "@/components/notiz/meine-notiz";
import { Karte, type Offen } from "@/components/notiz/notiz-schloss";
import { NoteView } from "@/components/notiz/note-view";
import { useVerschluesselt } from "@/components/notiz/use-verschluesselt";
import type { NoteDocument } from "@/lib/doc-ref";
import type { NoteDoc } from "@/lib/notizen";

const leer: NoteDoc = { text: "" };
const istLeer = (d: NoteDoc) => !d.text.trim();

interface Ziel { ksinr: number; itemNumber: string; title?: string; label: string }

/** Mit `key` je Punkt: Der nächste Punkt beginnt wieder beim Lesen. */
export function NotizBeimMitlesen({ o, documents, ...ziel }: Ziel & { o: Offen; documents?: NoteDocument[] }) {
  const [bearbeiten, setBearbeiten] = useState(false);
  const feld = useRef<HTMLDivElement>(null);
  // Der gedrückte Knopf ist weg — der Fokus geht mit in die Karte.
  useEffect(() => { if (bearbeiten) feld.current?.focus(); }, [bearbeiten]);
  if (!bearbeiten) return <Gelesen o={o} {...ziel} onBearbeiten={() => setBearbeiten(true)} />;
  return (
    <div ref={feld} tabIndex={-1} className="outline-none">
      <MeineNotiz targetKind="agenda_item" targetKey={`${ziel.ksinr}|${ziel.itemNumber}`} title={ziel.title} documents={documents} />
    </div>
  );
}

function Gelesen({ o, ksinr, itemNumber, title, label, onBearbeiten }: Ziel & { o: Offen; onBearbeiten: () => void }) {
  // With the title: after a renumbered agenda the number alone names another item.
  const v = useVerschluesselt<NoteDoc>(o, "agenda_item", `${ksinr}|${itemNumber}`, "note", leer, istLeer, title);
  const fehlt = v.stand === "ladefehler";
  if (istLeer(v.doc) && !fehlt) return null;
  return (
    <Karte titel={`Meine Notiz zu ${label}`} id="notiz-beim-mitlesen" rechts={fehlt ? <span /> : (
      <button type="button" onClick={onBearbeiten} className="inline-flex min-h-11 items-center text-meta font-medium text-primary hover:underline">
        Bearbeiten
      </button>
    )}>
      {fehlt ? <Speicherstand v={v} was="Deine Notiz" /> : <NoteView text={v.doc.text} className="text-lese text-foreground" />}
    </Karte>
  );
}
