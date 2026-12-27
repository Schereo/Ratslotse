"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronRight, ChevronDown, ChevronUp, Flame, Users } from "lucide-react";
import { CouncilDecision, DecisionOutcome, ImportanceBreakdown } from "@/lib/types";
import { Card, formatDate } from "@/components/ui";
import { decisionHref } from "@/lib/routes";
import { shortCommittee } from "@/lib/committees";
import { cn } from "@/lib/utils";
import { usePrefetchRoute } from "@/lib/route-prefetch";

/** Format a euro amount compactly: 563.000 € / 3,4 Mio. €. */
export function formatEuro(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toLocaleString("de-DE", { maximumFractionDigits: 1 })} Mio. €`;
  return `${Math.round(n).toLocaleString("de-DE")} €`;
}

/** Compact clickable card linking to a decision's detail page — shared by the
 *  Q&A sources, "Ähnliche Beschlüsse" and goal decision lists. */
export function DecisionLinkCard({ id, title, committee, session_date, field, leading, sub, score, amount }: {
  id: number;
  title?: string | null;
  // Fehlen dürfen: Ein Beschluss ohne Sitzung im Bestand trägt weder Gremium
  // noch Datum, und das Themenfeld ist erst nach der Klassifikation da. Die
  // Karte zeigt dann eben weniger — vorher stand hier `string`, und die
  // Antwort schickte trotzdem `null`.
  committee?: string | null;
  session_date?: string | null;
  field?: string | null;
  leading?: React.ReactNode;
  sub?: string | null;
  score?: number;
  amount?: number | null;
}) {
  // Listen dieser Karten (Thema, Ort, Ziele, Ähnliche) zählen bis zu ein
  // paar hundert Einträge: nicht jede einzeln vorladen, sondern die Route
  // einmal (lib/route-prefetch.ts).
  usePrefetchRoute(decisionHref(id));
  return (
    <Link href={decisionHref(id)} prefetch={false} className="block">
      <Card className="card-interactive group flex items-start gap-3 p-3">
        {leading}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {field !== undefined && <FieldBadge field={field} />}
            {/* Gremium und Datum können fehlen — ein Beschluss ohne Sitzung im
                Bestand hat beides nicht. Dann steht die Zeile eben leer, statt
                „undefined" zu zeigen. */}
            <span className="text-meta text-muted-foreground" title={committee ?? undefined}>
              {[committee && shortCommittee(committee), session_date && formatDate(session_date)]
                .filter(Boolean).join(" · ")}
            </span>
            {score !== undefined && (
              <span className="rounded bg-muted px-1.5 text-xs font-medium tabular-nums text-muted-foreground" title="Ähnlichkeit zur Frage">
                {Math.round(score * 100)}%
              </span>
            )}
            {amount != null && (
              <span className="rounded bg-emerald-500/10 px-1.5 text-xs font-semibold tabular-nums text-emerald-700 dark:text-emerald-400" title="Im Beschlusstext genannter Betrag">
                {formatEuro(amount)}
              </span>
            )}
          </div>
          <p className="mt-1 break-words text-quelle font-medium text-foreground">{title}</p>
          {sub && <p className="mt-0.5 line-clamp-2 text-hinweis text-muted-foreground">{sub}</p>}
        </div>
        <ChevronRight className="mt-0.5 h-4 w-4 shrink-0 self-center text-muted-foreground/40 group-hover:text-primary" />
      </Card>
    </Link>
  );
}

// Short labels for the policy-field badge (full labels come from /council/fields).
// Mirrors council.topics.POLICY_FIELDS.
export const POLICY_FIELD_LABELS: Record<string, string> = {
  verkehr: "Verkehr",
  klima_umwelt: "Klima & Umwelt",
  bauen_wohnen: "Bauen & Wohnen",
  soziales_gesundheit: "Soziales",
  bildung: "Bildung",
  finanzen: "Finanzen",
  kultur_sport: "Kultur & Sport",
  wirtschaft: "Wirtschaft",
  sicherheit_ordnung: "Sicherheit",
  verwaltung_digital: "Verwaltung",
  migration_integration: "Migration",
  sonstiges: "Sonstiges",
};

export function FieldBadge({ field, className }: { field: string | null; className?: string }) {
  const router = useRouter();
  if (!field) return null;
  return (
    <button
      type="button"
      title="Beschlüsse dieses Themenfelds"
      onClick={(e) => { e.preventDefault(); e.stopPropagation(); router.push(`/council?tab=decisions&field=${field}`); }}
      className={cn("inline-flex min-h-6 items-center rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground transition-colors hover:bg-secondary/70", className)}
    >
      {POLICY_FIELD_LABELS[field] ?? field}
    </button>
  );
}

export const IMPORTANCE_HINT =
  "Die Wichtigkeit wird aus mehreren Angaben geschätzt: Geldbetrag, Gegenstimmen, Verbindlichkeit und bisheriger Beratungsweg. Wo möglich, kommt eine automatische Einschätzung der Folgen hinzu.";

/** Kompakter „Wichtig"-Chip für Listen — nur ab einer Schwelle sichtbar, damit
 *  nur wirklich bedeutende Beschlüsse hervorstechen (statt jede Karte zu füllen). */
export function ImportanceBadge({ score, minShow = 55, className }: {
  score?: number | null; minShow?: number; className?: string;
}) {
  if (score == null || score < minShow) return null;
  const strong = score >= 70;
  return (
    <span
      title={`Wichtigkeit ${score}/100 — ${IMPORTANCE_HINT}`}
      className={cn(
        "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-semibold",
        // Die Abstufung trägt die Fläche, nicht die Schrift: Mit
        // `text-amber-700/80` stand der schwächere Chip bei 3,3 : 1 (axe, 11/2026).
        strong ? "bg-amber-500/20 text-amber-800 dark:text-amber-200"
               : "bg-amber-500/10 text-amber-800 dark:text-amber-300",
        className,
      )}
    >
      <Flame className="h-3 w-3" /> Wichtig
    </span>
  );
}

const IMPORTANCE_SIGNAL_LABEL: Record<keyof ImportanceBreakdown["signals"], string> = {
  geld: "Geldbetrag", umstritten: "Umstrittenheit",
  verbindlich: "Verbindlichkeit der Entscheidung", expense: "Beratungsaufwand",
};

/** The calculation behind the number: signals → heuristic, plus the estimated
 *  consequences, averaged. */
export function ImportanceDetails({ score, signals, contributions, baseScore, impact }: {
  score: number;
  signals?: ImportanceBreakdown["signals"];
  contributions?: ImportanceBreakdown["contributions"];
  baseScore?: number;
  impact?: number | null;
}) {
  const keys = Object.keys(IMPORTANCE_SIGNAL_LABEL) as (keyof ImportanceBreakdown["signals"])[];
  const hasMissing = !!signals && keys.some((k) => signals[k] == null);
  return (
    <>
      {signals && (
        <ul className="mt-3 space-y-1.5">
          {keys.map((k) => {
            const raw = signals[k];
            const pts = contributions?.[k];
            return (
              <li key={k} className="flex items-center gap-2 text-xs">
                <span className="min-w-0 flex-1 truncate text-muted-foreground">{IMPORTANCE_SIGNAL_LABEL[k]}</span>
                {raw == null ? (
                  <span className="shrink-0 italic text-muted-foreground">keine Daten</span>
                ) : (
                  <>
                    <span className="h-1.5 w-14 shrink-0 overflow-hidden rounded-full bg-muted sm:w-20">
                      <span className="block h-full rounded-full bg-amber-500/70" style={{ width: `${Math.round(raw * 100)}%` }} />
                    </span>
                    {/* Beitrag = Stärke × Gewicht; die Spalte summiert sich
                        sichtbar zum Heuristik-Wert darunter. */}
                    <span className="w-8 shrink-0 text-right tabular-nums text-foreground">
                      {pts != null ? `+${pts}` : `${Math.round(raw * 100)} %`}
                    </span>
                  </>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {/* Die eigentliche Rechnung: Signale → Heuristik, plus Tragweite,
          gemittelt zum angezeigten Wert. Ohne Tragweite entfällt sie. */}
      {baseScore != null && (
        <dl className="mt-2.5 space-y-1 border-t border-border pt-2 text-xs">
          <div className="flex items-center justify-between gap-2">
            <dt className="text-muted-foreground">Aus den Ratsdaten</dt>
            <dd className="tabular-nums text-foreground">{baseScore}</dd>
          </div>
          {impact != null && (
            <>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-muted-foreground">Geschätzte Folgen</dt>
                <dd className="tabular-nums text-foreground">{impact}</dd>
              </div>
              <div className="flex items-center justify-between gap-2 border-t border-border pt-1">
                <dt className="font-medium text-foreground">Wichtigkeit · Durchschnitt</dt>
                <dd className="font-semibold tabular-nums text-foreground">{score}</dd>
              </div>
            </>
          )}
        </dl>
      )}

      <p className="mt-2 text-[11px] leading-snug text-muted-foreground">
        Balken = Stärke des Signals, Zahl = sein Beitrag zum Wert.
        {hasMissing && " Fehlende Angaben senken den Wert nicht automatisch. Die vorhandenen Angaben werden entsprechend stärker gewichtet."}
        {impact != null && ' Der Satz „Warum wichtig“ begründet die Tragweite.'}
      </p>
      <p className="mt-1 text-[11px] leading-snug text-muted-foreground">{IMPORTANCE_HINT}</p>
    </>
  );
}

/** Ausführliche Wichtigkeits-Anzeige auf der Beschluss-Seite: Score + welche
 *  Signale ihn treiben — beantwortet transparent „woran macht man das fest?". */
export function ImportanceMeter({ score, signals, contributions, baseScore, impact, impactReason, className }: {
  score: number;
  signals?: ImportanceBreakdown["signals"];
  /** Gewichteter Punkte-Beitrag je Signal; Summe = `baseScore`. */
  contributions?: ImportanceBreakdown["contributions"];
  /** Heuristik allein — zusammen mit `impact` wird die Rechnung offengelegt. */
  baseScore?: number;
  /** RL-U16: KI-Tragweite 0–100. */
  impact?: number | null;
  /** RL-U16 (13a-B): 1-Satz-Begründung des Tragweite-Scores — fehlt sie
   *  (noch kein Backfill), sieht die Karte exakt aus wie zuvor. */
  impactReason?: string | null;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className={cn("rounded-lg border border-border p-3", className)}>
      {/* Kopf ist der Auslöser: Score + Balken immer sichtbar, die Signal-
          Aufschlüsselung klappt erst auf Klick aus. */}
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
        className="flex w-full items-center justify-between gap-2 text-left">
        <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-foreground">
          <Flame className="h-4 w-4 text-amber-500" /> Wichtigkeit
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="text-sm font-semibold tabular-nums text-foreground">
            {score}<span className="text-muted-foreground">/100</span>
          </span>
          {open ? <ChevronUp className="h-4 w-4 text-muted-foreground" /> : <ChevronDown className="h-4 w-4 text-muted-foreground" />}
        </span>
      </button>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted">
        <div className="h-full rounded-full bg-amber-500 transition-[width] duration-500" style={{ width: `${score}%` }} />
      </div>
      {impactReason && (
        <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
          <span className="font-semibold text-foreground">Warum wichtig:</span> {impactReason}
        </p>
      )}
      {open && (
        <ImportanceDetails score={score} signals={signals} contributions={contributions} baseScore={baseScore} impact={impact} />
      )}
    </div>
  );
}

export const OUTCOME_META: Record<DecisionOutcome, { label: string; cls: string }> = {
  accepted: { label: "Angenommen", cls: "bg-green-50 text-green-700 dark:bg-green-950/40 dark:text-green-300" },
  rejected: { label: "Abgelehnt", cls: "bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300" },
  postponed: { label: "Vertagt", cls: "bg-amber-50 text-amber-700 dark:bg-amber-950/40 dark:text-amber-300" },
  noted: { label: "Zur Kenntnis", cls: "bg-blue-50 text-blue-700 dark:bg-blue-950/40 dark:text-blue-300" },
  no_decision: { label: "Kein Beschluss", cls: "bg-muted text-muted-foreground" },
  settled: { label: "Gilt als behandelt", cls: "bg-muted text-muted-foreground" },
};

/** „einstimmig" bzw. „mehrheitlich" — der gespeicherte Wert ist englisch,
 *  freie Protokoll-Formulierungen („einstimmig bei einer Enthaltung") stehen
 *  so in der Quelle und kommen unverändert durch. */
export const VOTE_LABEL: Record<string, string> = {
  unanimous: "einstimmig", majority: "mehrheitlich",
};

export function voteLabel(vote: string | null | undefined): string {
  return vote ? (VOTE_LABEL[vote] ?? vote) : "";
}

export function OutcomeBadge({ outcome }: { outcome?: DecisionOutcome | null }) {
  if (!outcome) return null;
  const m = OUTCOME_META[outcome] ?? OUTCOME_META.no_decision;
  return (
    <span className={cn("shrink-0 whitespace-nowrap rounded-md px-2.5 py-0.5 text-xs font-medium", m.cls)}>
      {m.label}
    </span>
  );
}

// RL-103: Ergebnis in LISTEN als Punkt + Wort (Token-Spec 6a: „immer Punkt +
// Wort, nie Balken/Border") — das gefüllte Badge bleibt dem Detail-Kopf
// vorbehalten. Farben exakt aus der Spec.
const OUTCOME_DOT_CLS: Record<DecisionOutcome, string> = {
  accepted: "bg-[#22c55e]",
  rejected: "bg-[#ef4444]",
  postponed: "bg-[#f59e0b]",
  noted: "bg-blue-500",
  no_decision: "bg-muted-foreground/50",
  settled: "bg-muted-foreground/50",
};

/** Dieselbe Farbgrammatik für die Bojen im „Kurs der Sitzung"
 *  (`components/session/course.tsx`): Ring in der Punktfarbe, eine wichtige
 *  Boje in der dunklen Stufe gefüllt (weißes Zeichen darauf ≥ 4,5 : 1). */
export const OUTCOME_RING_CLS: Record<DecisionOutcome, string> = {
  accepted: "border-[#22c55e]",
  rejected: "border-[#ef4444]",
  postponed: "border-[#f59e0b]",
  noted: "border-blue-500",
  no_decision: "border-muted-foreground/50",
  settled: "border-muted-foreground/50",
};
export const OUTCOME_FILL_CLS: Record<DecisionOutcome, string> = {
  accepted: "bg-[#15803d] text-white",
  rejected: "bg-[#b91c1c] text-white",
  postponed: "bg-[#b45309] text-white",
  noted: "bg-[#1d4ed8] text-white",
  no_decision: "bg-muted-foreground text-card",
  settled: "bg-muted-foreground text-card",
};
export const OUTCOME_GLOW_CLS: Record<DecisionOutcome, string> = {
  accepted: "ring-[#22c55e]/25",
  rejected: "ring-[#ef4444]/25",
  postponed: "ring-[#f59e0b]/25",
  noted: "ring-blue-500/25",
  no_decision: "ring-muted-foreground/15",
  settled: "ring-muted-foreground/15",
};
export const OUTCOME_WORD: Record<DecisionOutcome, string> = Object.fromEntries(
  Object.entries(OUTCOME_META).map(([k, v]) => [k, v.label])) as Record<DecisionOutcome, string>;
export { OUTCOME_DOT_CLS };

export function OutcomeDot({ outcome }: { outcome: DecisionOutcome | null }) {
  if (!outcome) return null;
  const m = OUTCOME_META[outcome] ?? OUTCOME_META.no_decision;
  return (
    <span className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-xs font-medium text-foreground">
      <span className={cn("h-[7px] w-[7px] rounded-full", OUTCOME_DOT_CLS[outcome] ?? OUTCOME_DOT_CLS.no_decision)} aria-hidden />
      {m.label}
    </span>
  );
}

// Official party brand colours (bg + readable text) — a brand-accurate, logo-like
// chip for each faction. Not the trademarked logo artwork: just the party colour +
// its own short name, which keeps it legally clean and covers every faction. Local
// groups without an established brand colour fall back to the neutral badge.
// Jedes Paar trägt mindestens 4,5 : 1 (WCAG 1.4.3): Grün und Blau sind dafür
// eine Stufe dunkler als die Markenfarbe — Weiß auf #46962b stand bei 3,7 : 1,
// auf #009ee0 bei 3,0 : 1 —, Piraten-Orange trägt dunkle Schrift (axe, 11/2026).
const PARTY_BRAND: Record<string, { bg: string; fg: string }> = {
  "SPD": { bg: "#E3000F", fg: "#ffffff" },
  "CDU": { bg: "#16181d", fg: "#ffffff" },
  "Grüne": { bg: "#3a7f24", fg: "#ffffff" },
  "FDP": { bg: "#ffd400", fg: "#1a1a1a" },
  "AfD": { bg: "#0078ad", fg: "#ffffff" },
  "Volt": { bg: "#562883", fg: "#ffffff" },
  "Die Linke": { bg: "#be3075", fg: "#ffffff" },
  "BSW": { bg: "#7a1f2b", fg: "#ffffff" },
  "Piraten": { bg: "#ff7a00", fg: "#1a1a1a" },
};

// Map a raw or normalised faction name to the canonical short label (mirrors
// backend council.parties; WFO/LKR ist keine Partei und dort entfernt).
// Für Antragsteller-LISTEN liefert das Backend bereits Multi-Mapping
// („FDP/Volt" → beide) — dieses Single-Mapping dient Personen/Badges.
const PARTY_NORM: [string, string][] = [
  ["grün", "Grüne"], ["bsw", "BSW"], ["linke", "Die Linke"], ["piraten", "Piraten"],
  ["für oldenburg", "Für Oldenburg"], ["zukunft oldenburg", "Zukunft Oldenburg"],
  ["ibo", "IBO/LiVe"], ["spd", "SPD"], ["cdu", "CDU"], ["afd", "AfD"], ["fdp", "FDP"], ["volt", "Volt"],
];

export function normalizeParty(raw: string): string {
  const p = raw.toLowerCase();
  for (const [needle, label] of PARTY_NORM) if (p.includes(needle)) return label;
  return raw;
}

export function partyBrand(party: string): { bg: string; fg: string } | null {
  return PARTY_BRAND[normalizeParty(party)] ?? null;
}

export function PartyBadge({ party, className }: { party: string; className?: string }) {
  const router = useRouter();
  const brand = partyBrand(party);
  return (
    <button
      type="button"
      title={`Beschlüsse: ${party}`}
      onClick={(e) => { e.preventDefault(); e.stopPropagation(); router.push(`/council?tab=decisions&party=${encodeURIComponent(party)}`); }}
      style={brand ? { backgroundColor: brand.bg, color: brand.fg } : undefined}
      className={cn(
        // Beim Zeigen dunkler statt blasser: `hover:opacity-85` drückte Weiß
        // auf Grün unter 4,5 : 1 — ein dunkler Schleier hebt den Kontrast.
        "inline-flex items-center rounded-md px-2 py-0.5 text-xs font-semibold",
        brand && "transition-shadow hover:shadow-[inset_0_0_0_999px_rgb(0_0_0/0.12)]",
        !brand && "border border-border font-medium text-foreground transition-colors hover:bg-muted",
        className,
      )}
    >
      {party}
    </button>
  );
}

/** Zugehörigkeit einer Person: Partei (PartyBadge), Rats-GRUPPE (gestrichelte
 *  Pille „Gruppe … + Mitglieds-Parteien) oder parteilos. Hält Gruppen als
 *  Gruppen fest, statt sie auf eine Partei zu kollabieren. */
export function AffiliationBadge({
  label, kind, parties = [], className,
}: {
  label: string;
  kind: "party" | "group" | "independent";
  parties?: string[];
  className?: string;
}) {
  if (kind === "party") return <PartyBadge party={label} className={className} />;
  if (kind === "independent") {
    return (
      <span className={cn("inline-flex items-center rounded-md border border-border px-2 py-0.5 text-xs font-medium text-muted-foreground", className)}>
        parteilos
      </span>
    );
  }
  // Gruppe: gestrichelte Umrandung + „Gruppe"-Präfix + Mitglieds-Partei-Punkte.
  return (
    <span
      title={`Gruppe ${label}${parties.length ? ` — ${parties.join(", ")}` : ""}`}
      className={cn("inline-flex items-center gap-1.5 rounded-md border border-dashed border-input px-2 py-0.5 text-xs font-medium text-foreground", className)}
    >
      <Users className="h-3 w-3 shrink-0 text-muted-foreground" aria-hidden />
      <span>Gruppe {label}</span>
      {parties.length > 0 && (
        <span className="flex items-center gap-0.5">
          {parties.map((p) => {
            const b = partyBrand(p);
            return (
              <span key={p} title={p}
                className={cn("h-2 w-2 rounded-full", !b && "bg-muted-foreground/40")}
                style={b ? { backgroundColor: b.bg } : undefined} />
            );
          })}
        </span>
      )}
    </span>
  );
}

/** Non-interactive faction + count chip (attendance lists), brand-coloured. */
export function PartyAttendanceBadge({ party, n }: { party: string; n: number }) {
  const brand = partyBrand(party);
  return (
    <span
      style={brand ? { backgroundColor: brand.bg, color: brand.fg } : undefined}
      className={cn("rounded-md px-2 py-0.5 text-xs font-medium", !brand && "bg-muted text-muted-foreground")}
    >
      {party} {n}
    </span>
  );
}

/** Does the record say how the vote went? An agenda result ("geändert
 *  beschlossen") says that something was decided, not by whom. */
export function voteRecorded(d: Pick<CouncilDecision, "vote" | "no_votes" | "abstentions">): boolean {
  return !!d.vote || d.no_votes != null || d.abstentions != null;
}

/** Unanimous only if the record says so. Missing numbers are no evidence:
 *  "mehrheitlich" without a count used to be shown as "Einstimmig". */
export function isUnanimous(d: Pick<CouncilDecision, "vote" | "no_votes" | "abstentions">): boolean {
  return d.vote === "unanimous" || (!d.vote && d.no_votes === 0 && !d.abstentions);
}

/** Aggregate vote visualisation. The protocols record totals (Gegenstimmen /
 *  Enthaltungen), not per-party votes. Colours follow the outcome — green = für
 *  den Antrag, red = dagegen, grey = nothing was adopted or turned down.
 *
 *  `dissentSide` matters only for a rejected motion: there the minutes count
 *  sometimes the majority that voted it down ("mit 38 Gegenstimmen
 *  abgelehnt"), sometimes the minority that wanted it. The backend says which
 *  (`council/dissent.py`); left open, the number stands in the minutes' own word
 *  and without a bar, whose proportions would be a guess. */
export function VoteBar({ d, presentCount, dissentSide }: {
  d: CouncilDecision; presentCount?: number; dissentSide?: "for" | "against" | null;
}) {
  const gegen = d.no_votes ?? 0;
  const enth = d.abstentions ?? 0;
  const accepted = d.outcome === "accepted";
  const rejected = d.outcome === "rejected";
  const deferred = d.outcome === "postponed";
  // Settled, noted, no decision: a vote was taken, but nothing was adopted by
  // it — the bar stays neutral and says only how the vote went.
  const majColor = rejected ? "bg-red-500/80" : deferred ? "bg-amber-500/80"
    : accepted ? "bg-green-500/80" : "bg-muted-foreground/50";
  const dissentColor = rejected ? "bg-green-500/80" : "bg-red-500/80";

  if (isUnanimous(d)) {
    return (
      <div>
        <div className={cn("h-3 rounded-full", majColor)} />
        <p className="mt-1.5 text-xs text-muted-foreground">
          {rejected ? "Einstimmig abgelehnt" : deferred ? "Einstimmig vertagt"
            : accepted ? "Einstimmig angenommen" : "Einstimmig"}
        </p>
      </div>
    );
  }
  // No per-vote roll-call → approximate the majority block so the bar is readable.
  const uncounted = presentCount && presentCount > gegen + enth ? presentCount - gegen - enth : (gegen + enth) * 3;
  const countedIsMajority = rejected && dissentSide === "against";
  const open = rejected && gegen > 0 && !dissentSide;
  // The attendance list names more people than vote in a committee — the
  // outvoted side must not look like the bigger one.
  const [majSize, dissentSize] = countedIsMajority
    ? [gegen, Math.min(uncounted, gegen * 0.8)]
    : [Math.max(uncounted, 1), gegen];
  const countedLabel = gegen === 1 ? "1 Gegenstimme" : `${gegen} Gegenstimmen`;
  return (
    <div>
      {/* A majority without a count of the other side has no proportions to
          draw; a full bar would read as "everyone". */}
      {gegen > 0 && !open && (
        <div className="mb-1.5 flex h-3 overflow-hidden rounded-full">
          <div className={majColor} style={{ flexGrow: majSize }} />
          <div className={dissentColor} style={{ flexGrow: dissentSize }} />
          {enth > 0 && <div className="bg-amber-500/80" style={{ flexGrow: enth }} />}
        </div>
      )}
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <Dot cls={majColor} /> {countedIsMajority ? `${gegen} dagegen`
            : open ? "Mehrheitlich abgelehnt"
              : rejected ? "Mehrheit dagegen" : deferred ? "Mehrheit (vertagt)"
                : accepted ? "Mehrheit dafür" : "Mit Mehrheit"}
        </span>
        {gegen > 0 && (
          <span className="inline-flex items-center gap-1.5">
            {!open && <Dot cls={dissentColor} />}
            {countedIsMajority ? "Minderheit dafür" : open || !rejected ? countedLabel : `${gegen} dafür`}
          </span>
        )}
        {enth > 0 && <span className="inline-flex items-center gap-1.5"><Dot cls="bg-amber-500/80" /> {enth === 1 ? "1 Enthaltung" : `${enth} Enthaltungen`}</span>}
      </div>
    </div>
  );
}

function Dot({ cls }: { cls: string }) {
  return <span className={cn("inline-block h-2 w-2 rounded-sm", cls)} />;
}
