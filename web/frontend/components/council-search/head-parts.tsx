"use client";

import Link from "next/link";
import { ArrowRight, ChevronRight, Sparkles } from "lucide-react";
import { useState } from "react";
import { frageLink } from "@/components/frage-chips";
import { TopicHitCard, type TopicHit } from "@/components/council-search/topic-hits";
import type { SearchTopicPage } from "@/components/council-search/use-decision-search";
import { KiStern } from "@/components/ki-stern";
import { ScrollZeile } from "@/components/ui/scroll-zeile";
import { chipMerken } from "@/lib/chip-frage";
import { isQuestion } from "@/lib/frage-erkennung";
import { themaHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

/** The one way from the search to „Frag den Rat": a line with the question it
 *  asks. A whole question typed into the field goes along word for word.
 *
 *  `betont`: the line is the best way on — a question was typed, or the search
 *  found nothing. */
export function FragZeile({ query, betont = false, onFrage, className }: {
  query: string;
  betont?: boolean;
  onFrage?: () => void;
  className?: string;
}) {
  const frage = !query ? "Was hat der Rat zuletzt beschlossen?"
    : isQuestion(query) ? query : `Was wurde zu „${query}“ entschieden?`;
  return (
    <Link
      href={frageLink(frage)}
      prefetch={false}
      onClick={() => { chipMerken(frage); onFrage?.(); }}
      className={cn(
        "group flex min-h-12 items-center gap-2.5 rounded-xl border px-3.5 py-2.5 text-hinweis leading-snug text-foreground transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary",
        betont ? "border-primary/30 bg-primary/[0.05] hover:bg-primary/[0.09]" : "border-border bg-card hover:border-primary/35",
        className,
      )}
    >
      <Sparkles className="h-[18px] w-[18px] shrink-0 text-signal-ink" aria-hidden />
      <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">
        Frag den Rat: <span className="font-semibold">{frage}</span>
      </span>
      <ArrowRight className="h-4 w-4 shrink-0 text-primary transition-transform group-hover:translate-x-0.5" aria-hidden />
    </Link>
  );
}

/** The curated topic page a search means, before all single decisions. */
export function ThemenseiteKarte({ seite, onOpen, className }: {
  seite: SearchTopicPage; onOpen?: () => void; className?: string;
}) {
  const [kaputt, setKaputt] = useState(false);
  return (
    <Link href={themaHref(seite.slug)} prefetch={false} onClick={onOpen}
      className={cn("card-interactive group flex items-stretch gap-3.5 overflow-hidden rounded-xl border border-primary/25 bg-primary/[0.04] pr-3.5", className)}>
      {seite.image && !kaputt && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={seite.image.url} alt="" onError={() => setKaputt(true)}
          className="min-h-24 w-24 flex-none self-stretch object-cover sm:w-44" />
      )}
      <span className={cn("min-w-0 flex-1 self-center py-3", (!seite.image || kaputt) && "pl-3.5")}>
        <span className="block text-meta text-muted-foreground">Themenseite</span>
        <span className="block font-display text-base font-semibold leading-snug text-foreground [overflow-wrap:anywhere] sm:text-lg">{seite.name}</span>
        <span className="mt-0.5 line-clamp-4 text-meta text-muted-foreground sm:text-hinweis">{seite.lead}</span>
      </span>
      <ChevronRight className="h-4 w-4 flex-none self-center text-muted-foreground group-hover:text-primary" aria-hidden />
    </Link>
  );
}

const KI_TEXT = "Die kurzen Texte zu den Treffern sind automatisch aus den Unterlagen erstellt. Verbindlich sind die Unterlagen im Ratsinfo.";

/** „136 Vorgänge · 189 Beratungen" — on the phone in two lines, so the switch
 *  for the order fits beside it. The star stands for the short texts of all
 *  cards below. */
export function TrefferZahl({ vorgaenge, beratungen, zusatz, id }: {
  vorgaenge: string;
  /** Only where some matter was decided more than once. */
  beratungen?: string | null;
  zusatz?: string;
  id?: string;
}) {
  return (
    <p id={id} className="min-w-0 text-hinweis text-muted-foreground">
      <strong className="font-semibold text-foreground">{vorgaenge}</strong>
      {beratungen && <span className="hidden sm:inline"> · {beratungen}</span>}
      <KiStern text={KI_TEXT} className="ml-0.5" />
      {beratungen && <span className="block text-meta sm:hidden">{beratungen}</span>}
      {zusatz && <span className="block text-meta">{zusatz}</span>}
    </p>
  );
}

/** Topics named like the search, after the curated page. One that is called
 *  exactly that is a hit of its own and gets a card; all others share a line. */
export function WeitereThemen({ topics, query, mitSeite, onOpen, className }: {
  topics: TopicHit[]; query: string; mitSeite: boolean; onOpen?: () => void; className?: string;
}) {
  if (!topics.length) return null;
  const genau = !mitSeite && topics[0].name.toLocaleLowerCase("de") === query.trim().toLocaleLowerCase("de") ? topics[0] : null;
  const rest = genau ? topics.slice(1) : topics;
  return (
    <div className={className}>
      {genau && <TopicHitCard hit={genau} onOpen={onOpen} />}
      {rest.length > 0 && (
        <ScrollZeile className="flex items-center gap-x-4 whitespace-nowrap text-meta text-muted-foreground sm:flex-wrap" tabIndex={-1}>
          {mitSeite || genau ? "Auch:" : rest.length === 1 ? "Thema:" : "Themen:"}
          {rest.map((t) => (
            <Link key={t.slug} href={themaHref(t.slug)} prefetch={false} onClick={onOpen}
              className="group inline-flex min-h-11 flex-none items-center gap-1.5 maus:min-h-8">
              <span className="font-medium text-primary group-hover:underline">{t.name}</span>
              <span className="tabular-nums">{t.n.toLocaleString("de-DE")}</span>
            </Link>
          ))}
        </ScrollZeile>
      )}
    </div>
  );
}
