"use client";

/* „Was die Änderungsanträge wollen" (docs/plan-vorlagen-aufbereiten.md,
   § 6.1, Punkt 3): je Antrag Fraktion, Art, Stelle, alt gegen neu, Bedeutung
   und Begründung — gelesen von council/motions.py, jede Angabe belegt. Der
   KI-Stern sitzt einmal an der Überschrift; der Wortlaut alt/neu ist Zitat. */

import { useState } from "react";
import { ArrowLeftRight, ExternalLink, PenLine, Plus, Split, Strikethrough, type LucideIcon } from "lucide-react";
import { KiStern } from "@/components/ki-stern";
import { OUTCOME_DOT_CLS, OUTCOME_WORD, normalizeParty, partyBrand } from "@/components/decision-ui";
import type { ApiAntwort } from "@/lib/vertrag";
import type { DecisionOutcome } from "@/lib/types";
import { cn } from "@/lib/utils";
import { kurzerDiff } from "@/lib/unterlagen";
import { ErklaerBereich, Erklaert } from "@/components/session/begriffe";
import { ABSCHNITT, HINWEIS, INHALT, META, ZITAT } from "@/components/session/unterlagen-typo";

export type Antrag = NonNullable<ApiAntwort<"/council/session/{ksinr}/item">["amendments"]>[number];

export const MUSTER_WORT: Record<string, string> = {
  replace: "ersetzt", delete: "streicht", add: "ergänzt", rewrite: "fasst neu", counter: "Gegenvorschlag",
};

/** Was der Antrag mit dem Text macht, als Zeichen vor dem Wort — so sieht man
 *  die Art beim Überfliegen, ohne den Chip zu lesen (Tim, 13.11.2026). Bewusst
 *  neutral gefärbt: Grün und Rot stehen auf derselben Karte schon für
 *  angenommen und abgelehnt. */
const MUSTER_ZEICHEN: Record<string, LucideIcon> = {
  replace: ArrowLeftRight, delete: Strikethrough, add: Plus, rewrite: PenLine, counter: Split,
};

function MusterChip({ muster }: { muster: string }) {
  const Zeichen = MUSTER_ZEICHEN[muster];
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-primary/20 bg-primary/5 py-0.5 pl-1.5 pr-2 text-[11px] font-medium text-foreground">
      {Zeichen && <Zeichen className="h-3 w-3 text-primary" strokeWidth={2.25} aria-hidden />}
      {MUSTER_WORT[muster]}
    </span>
  );
}

export function Wortdiff({ diff }: { diff: string[][] }) {
  return (
    <p className={INHALT}>
      {kurzerDiff(diff).map(([op, text], i) => (
        <span key={i}>
          {i > 0 && " "}
          {op === "-" ? <del className="text-muted-foreground decoration-signal/70">{text}</del>
            : op === "+" ? <ins className="rounded-sm bg-signal/10 px-0.5 font-medium text-foreground no-underline">{text}</ins>
              : <span>{text}</span>}
        </span>
      ))}
    </p>
  );
}

function Zitat({ titel, text, alt }: { titel: string; text: string; alt?: boolean }) {
  return (
    <div>
      <p className={META}>{titel}</p>
      <blockquote className={cn(ZITAT, "mt-0.5 line-clamp-6", alt ? "text-muted-foreground" : "border-signal/60")}>„{text.trim()}“</blockquote>
    </div>
  );
}

/** The whole text the motion puts to the vote, one line per point (cut out by
 *  code, council/motions.py::wording). Until 12/2026 the card showed only one
 *  quoted sentence — of motions with several points the others were missing
 *  without a hint. Next to a comparison old/new it starts closed. */
function Wortlaut({ text, closed }: { text: string; closed: boolean }) {
  const [open, setOpen] = useState(false);
  const long = closed || text.length > 420 || text.split("\n").length > 6;
  return (
    <div>
      {(!closed || open) && (
        <>
          <p className={META}>Beschlussvorschlag im Wortlaut</p>
          <blockquote className={cn(ZITAT, "mt-0.5 whitespace-pre-line border-signal/60", long && !open && "line-clamp-6 print:line-clamp-none")}>
            {text}
          </blockquote>
        </>
      )}
      {long && (
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
          className="mt-1 inline-flex min-h-11 items-center text-sm font-medium text-primary hover:underline print:hidden">
          {open ? "Weniger zeigen" : "Ganzen Wortlaut zeigen"}
        </button>
      )}
    </div>
  );
}

export function AntragKarte({ a }: { a: Antrag }) {
  const partei = a.applicants[0] ? normalizeParty(a.applicants[0]) : null;
  const brand = partei ? partyBrand(partei) : null;
  const ergebnis = a.outcome as DecisionOutcome | null;
  // Ohne erkannten Absender trägt die Karte den Namen des Dokuments.
  const absender = a.applicants.join(", ");
  // Ein Antrag, der den Punkt erst auf die Tagesordnung brachte, ist kein Gegenvorschlag.
  const muster = a.pattern && MUSTER_WORT[a.pattern] && !(a.doc_type === "motion" && a.pattern === "counter") ? a.pattern : null;
  const vergleich = Boolean(a.before && a.after) || Boolean(a.diff?.some(([op]) => op !== "="));
  return (
    <li className="rounded-xl border border-border p-3.5">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span aria-hidden className="h-2 w-2 rounded-full" style={{ backgroundColor: brand?.bg ?? "hsl(var(--muted-foreground))" }} />
        <span className="text-sm font-semibold text-foreground">{absender || a.label}</span>
        {muster && <MusterChip muster={muster} />}
        {ergebnis && (
          <span className="inline-flex items-center gap-1.5 text-sm text-foreground">
            <span aria-hidden className={cn("h-2 w-2 rounded-full", OUTCOME_DOT_CLS[ergebnis])} /> {OUTCOME_WORD[ergebnis]}
          </span>
        )}
        <a href={a.url} target="_blank" rel="noreferrer" aria-label={`Antrag öffnen (Unterlage ${a.list_no})`}
          className="ml-auto inline-flex min-h-8 items-center gap-1 rounded-md px-1.5 font-mono text-[11px] text-muted-foreground hover:bg-muted hover:text-foreground">
          [{a.list_no}] <ExternalLink className="h-3 w-3" aria-hidden />
        </a>
      </div>
      {a.target && <p className={cn(META, "mt-1")}>{a.target}</p>}
      {a.read ? (
        <div className="mt-2 flex flex-col gap-2.5">
          {a.meaning && <ErklaerBereich><p className={cn(INHALT, "font-medium")}><Erklaert text={a.meaning.text} /></p></ErklaerBereich>}
          {a.diff && a.diff.some(([op]) => op !== "=") ? (
            <Wortdiff diff={a.diff} />
          ) : (
            <>
              {a.before && <Zitat titel="Bisher" text={a.before.quote} alt />}
              {a.after && (a.before || !a.wording) && <Zitat titel={a.doc_type === "motion" && !a.before ? "Im Wortlaut" : a.pattern === "add" ? "Ergänzung" : "Neu"} text={a.after.quote} />}
            </>
          )}
          {a.wording && <Wortlaut text={a.wording} closed={vergleich} />}
          {a.base_missing && <p className={META}>Die geltende Fassung liegt den Unterlagen nicht bei.</p>}
          {a.base_template && <p className={META}>Bezieht sich auf die Fassung {a.base_template}.</p>}
          {a.reason && <ErklaerBereich><p className={HINWEIS}><Erklaert text={a.reason.text} /></p></ErklaerBereich>}
        </div>
      ) : absender ? (
        <p className={cn(INHALT, "mt-1")}>{a.label}</p>
      ) : null}
    </li>
  );
}

/** Zwei Sorten, zwei Überschriften: die Änderungsanträge zur Vorlage und der
 *  Antrag, der den Punkt auf die Tagesordnung brachte. */
export function Aenderungsantraege({ antraege }: { antraege: Antrag[] }) {
  const eigene = antraege.filter((a) => a.doc_type === "motion");
  const aendernde = antraege.filter((a) => a.doc_type !== "motion");
  return (
    <>
      <Antragsliste id="antraege" antraege={aendernde}
        titel={aendernde.length === 1 ? "Was der Änderungsantrag will" : `Was die ${aendernde.length} Änderungsanträge wollen`} />
      <Antragsliste id={aendernde.length ? undefined : "antraege"} antraege={eigene}
        titel={eigene.length === 1 ? "Der Antrag dazu" : `${eigene.length} Anträge dazu`} />
    </>
  );
}

function Antragsliste({ id, titel, antraege }: { id?: string; titel: string; antraege: Antrag[] }) {
  if (!antraege.length) return null;
  return (
    <div id={id} className="scroll-mt-24 border-t border-border pt-4 first:border-t-0 first:pt-0">
      <h3 className={cn(ABSCHNITT, "flex items-center gap-1")}>
        {titel}
        {antraege.some((a) => a.read) && (
          <KiStern text="Automatisch aus den Anträgen gelesen. Alt und neu stehen im Wortlaut; verbindlich sind die Anträge im Ratsinfo." />
        )}
      </h3>
      <ul className="mt-2 flex flex-col gap-2">{antraege.map((a) => <AntragKarte key={a.document_id} a={a} />)}</ul>
    </div>
  );
}
