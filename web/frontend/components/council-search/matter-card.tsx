"use client";

import Link from "next/link";
import { ChevronDown, MapPin, Sparkles, Split } from "lucide-react";
import { useId, useState } from "react";
import { istVorschauKlick } from "@/components/beschluss-vorschau";
import { applicantLabel, subvoteLabel, voteParts } from "@/components/council-search/decision-parts";
import { ImportanceBadge, OUTCOME_DOT_CLS, OUTCOME_META, formatEuro } from "@/components/decision-ui";
import { Highlight } from "@/components/highlight";
import { STAFFEL, staffelStil } from "@/components/staffel";
import { Card, formatDate } from "@/components/ui";
import type { components } from "@/lib/api-schema";
import { shortCommittee } from "@/lib/committees";
import { decisionHref, fragenHref, ortHref } from "@/lib/routes";
import { ohneRisErgebnis } from "@/lib/ris-titel";
import { usePrefetchRoute } from "@/lib/route-prefetch";
import type { CouncilDecision, DecisionOutcome } from "@/lib/types";
import { cn } from "@/lib/utils";

export type Station = components["schemas"]["DecisionStation"];

/** A hit of the search by matter. The guests' search knows fewer fields; what
 *  is missing simply does not appear. */
export type MatterHit = Partial<Omit<CouncilDecision, "id">> & { id: number; stations: Station[] };

/** Enter on a link arrives as a click too. Chromium and Safari count no button
 *  press for it (`detail` 0); Firefox counts one but names no pointer. */
function fromKeyboard(e: React.MouseEvent): boolean {
  return e.detail === 0 || (e.nativeEvent as PointerEvent).pointerType === "";
}

/** How many other stations a card shows before "weitere". */
const OFFEN = 3;

/** One matter in the search: title, what it is about, and every committee that
 *  decided on it (flag `suche-vorgaenge`, DESIGNSPRACHE „Vorgangskarte").
 *
 *  The card leads to the decision that says how the matter stands (`d.id`),
 *  every other station to its own. No link inside a link: the title's link is
 *  stretched over the card, the stations lie above it.
 *
 *  From 42 rem of its own width on the stations stand in a column of their own
 *  on the right; below that they are lines under the text. */
export function MatterCard({ d, query = "", rang = 0, hrefFor = decisionHref, onOpen, onVorschau, gewaehlt = null, zuletzt = null, mitFrage = false }: {
  d: MatterHit;
  query?: string;
  rang?: number;
  /** The address of a decision, with the way back to this list if there is one. */
  hrefFor?: (id: number) => string;
  /** Called before the page of a decision opens. */
  onOpen?: (link: HTMLAnchorElement) => void;
  /** Wide screens: a plain click with the mouse shows the decision next to the
   *  list. Enter opens its page: for the keyboard the preview is far away, it
   *  comes after all cards. */
  onVorschau?: (id: number) => void;
  /** The decision the preview shows, if it is one of this matter. */
  gewaehlt?: number | null;
  /** The decision someone comes back from: its line must be there again. */
  zuletzt?: number | null;
  /** „Frag den Rat dazu" at the corner — only with an account. */
  mitFrage?: boolean;
}) {
  usePrefetchRoute(decisionHref(d.id));
  const isSub = d.kind === "subvote";
  // The result the RIS appends to a title stands in the stations already.
  const titel = d.title ? ohneRisErgebnis(d.title) : "Ohne Titel";
  const text = d.simple_summary || d.summary;
  const oeffnen = (id: number) => (e: React.MouseEvent<HTMLAnchorElement>) => {
    if (onVorschau && istVorschauKlick(e) && !fromKeyboard(e)) {
      e.preventDefault();
      onVorschau(id);
    } else {
      onOpen?.(e.currentTarget);
    }
  };
  return (
    <Card
      role="article"
      aria-labelledby={`titel-${d.id}`}
      className={cn("card-interactive group relative @container", STAFFEL, isSub && "bg-muted/30",
        gewaehlt != null && "border-primary ring-1 ring-primary hover:border-primary")}
      style={staffelStil(rang)}
    >
      <div className="p-4 @2xl:grid @2xl:grid-cols-[minmax(0,1fr)_15rem] @3xl:grid-cols-[minmax(0,1fr)_17rem] @2xl:gap-x-5">
        <div className="min-w-0">
          <h2 id={`titel-${d.id}`} className={cn("hyphens-auto text-wrap font-medium @md:hyphens-manual leading-snug text-foreground [overflow-wrap:anywhere]", mitFrage && "pr-9 @2xl:pr-0")} lang="de">
            <Link
              id={`beschluss-${d.id}`}
              href={hrefFor(d.id)}
              prefetch={false}
              onClick={oeffnen(d.id)}
              aria-current={gewaehlt === d.id || undefined}
              className="after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:after:outline focus-visible:after:outline-2 focus-visible:after:outline-primary"
            >
              <Highlight text={titel} query={query} />
            </Link>
          </h2>
          {text && (
            <p className="mt-1 line-clamp-3 text-sm leading-relaxed text-muted-foreground @2xl:line-clamp-2">
              <Highlight text={text} query={query} />
            </p>
          )}
          <Meta d={d} />
          <Ortsbezug d={d} />
        </div>
        <Stationen d={d} hrefFor={hrefFor} oeffnen={oeffnen} gewaehlt={gewaehlt} zuletzt={zuletzt} />
      </div>
      {mitFrage && (
        <Link
          href={fragenHref({ q: `Erzähl mir mehr zu „${titel}“.` })}
          prefetch={false}
          title="Frag den Rat dazu"
          aria-label={`Frag den Rat zu „${titel}“`}
          className="absolute right-0.5 top-0.5 z-[1] flex h-11 w-11 items-center justify-center rounded-lg text-muted-foreground transition-opacity hover:text-primary focus-visible:opacity-100 maus:opacity-0 maus:group-hover:opacity-100"
        >
          <Sparkles className="h-4 w-4" aria-hidden />
        </Link>
      )}
    </Card>
  );
}

/** Number, vote, motion, amount and amendments of the deciding station — one
 *  line of words, no boxes. */
function Meta({ d }: { d: MatterHit }) {
  const factions = Array.isArray(d.factions) ? d.factions : [];
  const teile: React.ReactNode[] = [];
  if (d.kind === "subvote") teile.push(<>Teilabstimmung · TOP {d.parent_item}</>);
  if (d.template_number) teile.push(<>Vorlage {d.template_number}</>);
  if (d.kind !== "subvote" && d.amount_eur != null) {
    teile.push(<><strong className="font-semibold tabular-nums text-foreground">{formatEuro(d.amount_eur)}</strong> im Beschluss</>);
  }
  const vote = voteParts(d);
  if (vote.length) teile.push(<>{vote.join(", ")}</>);
  if (factions.length) teile.push(<>{applicantLabel(d)}: {factions.join(", ")}</>);
  const wichtig = d.kind !== "subvote" && d.importance != null && d.importance >= 55;
  const sub = d.subvote_summary;
  if (!teile.length && !wichtig && !sub?.count) return null;
  return (
    <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-meta text-muted-foreground">
      {wichtig && <ImportanceBadge score={d.importance} />}
      {teile.map((t, i) => <span key={i}>{t}</span>)}
      {sub && sub.count > 0 && (
        <span className="inline-flex items-center gap-1.5">
          <Split className="h-3.5 w-3.5 shrink-0 -scale-x-100" aria-hidden /> {subvoteLabel(sub)}
        </span>
      )}
    </p>
  );
}

/** Where the matter lies — only with the filter for a place. */
function Ortsbezug({ d }: { d: MatterHit }) {
  const orte = d.location_matches ?? [];
  const erster = orte[0];
  if (!erster) return null;
  const profil = erster.place_id ?? erster.local_area_id;
  return (
    <div className="mt-2 flex items-start gap-2 text-meta">
      <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden />
      <div className="min-w-0">
        <p className="text-foreground">
          {orte.slice(0, 2).map((o) => o.name).join(", ")}{orte.length > 2 ? ` +${orte.length - 2}` : ""}
          <span className="text-muted-foreground"> · {erster.district}</span>
          {profil && (
            <Link href={ortHref(profil)} prefetch={false}
              className="relative z-[1] ml-1.5 font-medium text-primary after:absolute after:-inset-x-1 after:-inset-y-3 hover:underline">
              Ortsprofil
            </Link>
          )}
        </p>
        <p className="line-clamp-1 text-muted-foreground">Fundstelle: „{erster.evidence}“</p>
      </div>
    </div>
  );
}

function Stationen({ d, hrefFor, oeffnen, gewaehlt, zuletzt }: {
  d: MatterHit;
  hrefFor: (id: number) => string;
  oeffnen: (id: number) => (e: React.MouseEvent<HTMLAnchorElement>) => void;
  gewaehlt: number | null;
  zuletzt: number | null;
}) {
  const [erste, ...weitere] = d.stations;
  // One more station takes as much room as the button would.
  const kappbar = weitere.length > OFFEN + 1;
  const [alle, setAlle] = useState(() => kappbar && weitere.slice(OFFEN).some((s) => s.id === zuletzt));
  const listeId = useId();
  if (!erste) return null;
  const gekappt = kappbar && !alle;
  const sichtbar = gekappt ? weitere.slice(0, OFFEN) : weitere;
  return (
    <div className="mt-2.5 @2xl:mt-0 @2xl:border-l @2xl:border-border/60 @2xl:pl-4">
      <ul id={listeId} aria-label="Wer darüber beraten hat" className="@md:flex @md:flex-wrap @md:gap-x-4 @2xl:block">
        {/* The first one is where the card itself leads. */}
        <li className={cn("flex min-h-8 items-start gap-2 rounded-lg py-1.5 @2xl:min-h-0",
          gewaehlt === erste.id && weitere.length > 0 && "text-primary")}>
          <StationText s={erste} kraeftig />
        </li>
        {sichtbar.map((s) => (
          <li key={s.id}>
            <Link
              id={`beschluss-${s.id}`}
              href={hrefFor(s.id)}
              prefetch={false}
              onClick={oeffnen(s.id)}
              aria-current={gewaehlt === s.id || undefined}
              className={cn(
                "relative z-[1] -mx-2 flex min-h-11 items-center gap-2 rounded-lg px-2 py-1.5 transition-colors hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary maus:min-h-0",
                gewaehlt === s.id && "bg-primary/10 hover:bg-primary/10",
              )}
            >
              <StationText s={s} />
            </Link>
          </li>
        ))}
      </ul>
      {kappbar && (
        <button type="button" onClick={() => setAlle(!alle)} aria-expanded={alle} aria-controls={listeId}
          className="relative z-[1] -mx-2 inline-flex min-h-11 items-center gap-1 rounded-lg px-2 text-meta font-medium text-primary hover:underline maus:min-h-8">
          {alle ? "Weniger" : `${weitere.length - OFFEN} weitere Beratungen`}
          <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", alle && "rotate-180")} aria-hidden />
        </button>
      )}
    </div>
  );
}

/** Dot in the colour of the result, committee, then day and result. The dot
 *  sits on the first line, however many there are. */
function StationText({ s, kraeftig = false }: { s: Station; kraeftig?: boolean }) {
  const outcome = s.outcome as DecisionOutcome | null;
  const ergebnis = outcome && (OUTCOME_META[outcome] ?? OUTCOME_META.no_decision).label;
  const farbe = OUTCOME_DOT_CLS[outcome ?? "no_decision"] ?? OUTCOME_DOT_CLS.no_decision;
  return (
    <span className="flex min-w-0 flex-1 items-start gap-2">
      <span aria-hidden className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full",
        s.matched ? farbe : "border border-muted-foreground")} />
      <span className="flex min-w-0 flex-wrap gap-x-2 text-meta leading-5 text-muted-foreground @2xl:block">
        <span className="flex-wrap items-baseline gap-x-2 @2xl:flex">
          <span className={cn("text-foreground", kraeftig && "font-medium")} title={s.committee ?? undefined}>
            {shortCommittee(s.committee)}
          </span>
          {s.item_number && <span className="hidden whitespace-nowrap @2xl:inline">TOP {s.item_number}</span>}
        </span>
        <span className="@2xl:block">
          {[s.session_date && formatDate(s.session_date), ergebnis].filter(Boolean).join(" · ")}
          {s.item_number && <span className="@2xl:hidden"> · TOP {s.item_number}</span>}
          {!s.matched && <span className="@2xl:block"><span className="@2xl:hidden"> · </span>nicht im Filter</span>}
        </span>
      </span>
    </span>
  );
}
