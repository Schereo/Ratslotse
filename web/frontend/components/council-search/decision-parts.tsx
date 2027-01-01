"use client";

import { Scale } from "lucide-react";
import type { CouncilDecision, DecisionOutcome } from "@/lib/types";
import { OUTCOME_META, formatEuro, voteLabel } from "@/components/decision-ui";

/** How the vote went, in words: „einstimmig", „2 Gegenstimmen", „1 Enth." */
export function voteParts(d: Pick<Partial<CouncilDecision>, "vote" | "no_votes" | "abstentions">): string[] {
  const parts: string[] = [];
  if (d.vote) parts.push(voteLabel(d.vote));
  if (d.no_votes) parts.push(d.no_votes === 1 ? "1 Gegenstimme" : `${d.no_votes} Gegenstimmen`);
  if (d.abstentions) parts.push(`${d.abstentions} Enth.`);
  return parts;
}

/** Fußzeile der Beschlusskarte (Design 22a, Zone 3): Abstimmung + Antrag links,
 *  Betrag als betonter rechter Anker mit „im Beschluss"-Mini-Label. Jeder Teil
 *  fällt bei fehlendem Wert weg; ist alles leer, rendert die Fußzeile nicht —
 *  so bleibt die Zonenstruktur stabil, statt dass Elemente nachrutschen. */
export function CardFooter({ d }: { d: CouncilDecision }) {
  // Defensiv: factions kann bei kaputten Daten ein String sein (Store json.dumps't
  // unbesehen) — nie die ganze Seite in die Error-Boundary reißen.
  const factions = Array.isArray(d.factions) ? d.factions : [];
  const parts = voteParts(d);
  const hasAmount = d.kind !== "subvote" && d.amount_eur != null;
  if (parts.length === 0 && factions.length === 0 && !hasAmount) return null;
  return (
    <div className="mt-3 flex items-end justify-between gap-3">
      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
        {parts.length > 0 && (
          <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
            <Scale className="h-3.5 w-3.5 shrink-0" /> {parts.join(" · ")}
          </span>
        )}
        {factions.length > 0 && (
          <span
            className="inline-flex flex-wrap items-center gap-1.5"
            title="Fraktion(en), die zu diesem Punkt einen Antrag oder eine Änderungsliste eingebracht haben"
          >
            <span className="text-xs text-muted-foreground">{applicantLabel(d)}:</span>
            {factions.map((f) => (
              <span key={f} className="rounded-md bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{f}</span>
            ))}
          </span>
        )}
      </div>
      {hasAmount && (
        <div className="shrink-0 text-right" title="Im Beschlusstext genannter Betrag">
          <div className="text-base font-bold leading-none tabular-nums text-foreground">{formatEuro(d.amount_eur!)}</div>
          <div className="mt-0.5 text-[10px] font-medium text-muted-foreground">im Beschluss</div>
        </div>
      )}
    </div>
  );
}

/** „Antrag" nur, wo der Titel die Fraktion selbst nennt (oder es eine
 *  Teilabstimmung ist) — sonst kann es eine Änderungsliste zu einer
 *  Verwaltungsvorlage sein. Die Entscheidung trifft das Backend
 *  (`applicants_named`, council/applicants.py). */
export function applicantLabel(d: Pick<Partial<CouncilDecision>, "kind" | "applicants_named">): string {
  return d.kind === "subvote" || d.applicants_named ? "Antrag" : "Anträge im TOP";
}

/** Text der Änderungsantrags-Unterzeile (Design 23a): „n Änderungsantrag ·
 *  Fraktion · Ergebnis". Das Ergebnis nur, wenn alle Anträge gleich ausgingen. */
export function subvoteLabel(s: NonNullable<CouncilDecision["subvote_summary"]>): string {
  const parts = [`${s.count} ${s.count === 1 ? "Änderungsantrag" : "Änderungsanträge"}`];
  if (s.factions.length > 0) parts.push(s.factions.join(", "));
  if (s.outcomes.length === 1) parts.push(OUTCOME_META[s.outcomes[0] as DecisionOutcome]?.label.toLowerCase() ?? s.outcomes[0]);
  return parts.join(" · ");
}
