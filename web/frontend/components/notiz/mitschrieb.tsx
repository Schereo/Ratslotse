"use client";

/* „Mein Mitschrieb" beim Mitlesen (Schalter `mitschrieb`, Plan
   `docs/plan-sitzungsseite-kurs.md` 3.17 und `docs/plan-notizen-verschluesselt.md`
   § 1, Bild `docs/entwurf-sitzungsseite/bilder/mitlesen-desktop-zustand-mitschrieb.png`).

   Je Punkt: was passiert ist (eigene Einschätzung) und ein Text. Verschlüsselt
   wie die Notizen, Art `transcript`. Das eigene Ergebnis färbt die Boje nur
   im EIGENEN Kurs — nie die öffentliche Seite, und das amtliche Ergebnis aus
   dem Protokoll geht immer vor. */

import { OUTCOME_DOT_CLS } from "@/components/decision-ui";
import { Konflikt, Speicherstand } from "@/components/notiz/meine-notiz";
import { Karte, NotizSchloss, type Offen } from "@/components/notiz/notiz-schloss";
import { NoteField } from "@/components/notiz/note-field";
import { NotizBeimMitlesen } from "@/components/notiz/notiz-beim-mitlesen";
import type { NoteDocument } from "@/lib/doc-ref";
import { useVerschluesselt } from "@/components/notiz/use-verschluesselt";
import { OUTCOME_LABEL, type TranscriptDoc } from "@/lib/notizen";
import { cn } from "@/lib/utils";

const NICHT_AMTLICH = "Nicht das amtliche Ergebnis: Das steht hier, sobald das Protokoll vorliegt.";
const FUSS = `${NICHT_AMTLICH} `
  + "Dein Mitschrieb wird auf deinem Gerät verschlüsselt, bevor er gespeichert wird.";
const leer: TranscriptDoc = { text: "", outcome: null };
const istLeer = (d: TranscriptDoc) => !d.text.trim() && !d.outcome;
const WAHL = ["accepted", "rejected", "postponed", "noted"] as const;

export function Mitschrieb({ ksinr, itemNumber, title, label, onOutcome, documents }: {
  ksinr: number; itemNumber: string; label: string;
  /** Der Titel des Punkts im Ratsinfo (s. `MeineNotiz`). */
  title?: string;
  onOutcome?: (itemNumber: string, outcome: TranscriptDoc["outcome"]) => void;
  /** Unterlagen des Punkts, auf deren Seiten der Mitschrieb verweisen kann. */
  documents?: NoteDocument[];
}) {
  const titel = `Mein Mitschrieb zu ${label}`;
  return (
    <NotizSchloss titel={titel} id="mein-mitschrieb" fuss={FUSS}
      angebot="Halte fest, was bei diesem Punkt passiert ist. Nur du kannst es lesen.">
      {(o) => (
        <>
          <NotizBeimMitlesen key={`notiz|${itemNumber}|${title ?? ""}`} o={o} ksinr={ksinr} itemNumber={itemNumber} title={title} label={label} documents={documents} />
          <Editor key={`${itemNumber}|${title ?? ""}`} o={o} ksinr={ksinr} itemNumber={itemNumber} title={title} titel={titel} onOutcome={onOutcome} documents={documents} />
        </>
      )}
    </NotizSchloss>
  );
}

function Editor({ o, ksinr, itemNumber, title, titel, onOutcome, documents }: {
  o: Offen; ksinr: number; itemNumber: string; title?: string; titel: string;
  onOutcome?: (itemNumber: string, outcome: TranscriptDoc["outcome"]) => void;
  documents?: NoteDocument[];
}) {
  const v = useVerschluesselt<TranscriptDoc>(o, "agenda_item", `${ksinr}|${itemNumber}`, "transcript", leer, istLeer, title);
  const setze = (neu: TranscriptDoc) => {
    v.setDoc(neu);
    if (neu.outcome !== v.doc.outcome) onOutcome?.(itemNumber, neu.outcome);
  };
  return (
    <Karte titel={titel} id="mein-mitschrieb" rechts={null}>
      <fieldset disabled={v.zu}>
        <legend className="text-sm text-muted-foreground">Was ist passiert?</legend>
        <div className="mt-2 flex flex-wrap gap-2">
          {WAHL.map((w) => {
            const an = v.doc.outcome === w;
            return (
              <button key={w} type="button" aria-pressed={an}
                onClick={() => setze({ ...v.doc, outcome: an ? null : w })}
                className={cn("inline-flex min-h-11 items-center gap-2 rounded-xl border px-3 text-sm font-medium transition-colors",
                  an ? "border-primary bg-primary/[0.08] text-foreground ring-2 ring-primary/25" : "border-border bg-card text-foreground hover:bg-accent")}>
                <span className={cn("h-2.5 w-2.5 rounded-full", OUTCOME_DOT_CLS[w])} aria-hidden /> {OUTCOME_LABEL[w]}
              </button>
            );
          })}
        </div>
      </fieldset>
      <NoteField id="mitschrieb-text" label="Mein Mitschrieb" value={v.doc.text} disabled={v.zu} rows={4}
        onChange={(text) => setze({ ...v.doc, text })} onBlur={() => { void v.jetztSpeichern(); }}
        placeholder="Was wurde gesagt, was ist offen?" className="mt-3" documents={documents} />
      {v.stand === "konflikt" && (
        <Konflikt text={v.konflikt?.doc?.text ?? ""} was="Mitschrieb"
          ergebnis={v.konflikt?.doc?.outcome ? OUTCOME_LABEL[v.konflikt.doc.outcome] : undefined}
          onUebernehmen={() => { v.uebernehmen(); onOutcome?.(itemNumber, v.konflikt?.doc?.outcome ?? null); }}
          onBehalten={v.behalten} />
      )}
      <Speicherstand v={v} was="Dein Mitschrieb"
        schloss="Nur du kannst deinen Mitschrieb lesen. Er wird auf deinem Gerät verschlüsselt, Ratslotse sieht nur den verschlüsselten Text." />
      <p className="mt-1 text-hinweis text-muted-foreground">{NICHT_AMTLICH}</p>
    </Karte>
  );
}
