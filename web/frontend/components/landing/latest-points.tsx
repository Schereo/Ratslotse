import Link from "next/link";
import { ArrowRight, ChevronRight } from "lucide-react";
import { KiStern } from "@/components/ki-stern";
import type { LandingContent } from "@/lib/page-data";
import { archivHref, punktHref, sitzungHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

type Punkt = LandingContent["points"][number];

const STAND: Record<string, { wort: string; punkt: string }> = {
  accepted: { wort: "angenommen", punkt: "bg-[#22c55e]" },
  rejected: { wort: "abgelehnt", punkt: "bg-[#ef4444]" },
  postponed: { wort: "vertagt", punkt: "bg-[#f59e0b]" },
  noted: { wort: "zur Kenntnis genommen", punkt: "bg-blue-500" },
  no_decision: { wort: "ohne Beschluss", punkt: "bg-muted-foreground/50" },
  settled: { wort: "als behandelt erklärt", punkt: "bg-muted-foreground/50" },
};
const OFFEN = { wort: "Ergebnis folgt", punkt: "border-[1.5px] border-muted-foreground/60" };

const tagMonat = (iso: string) => `${iso.slice(8, 10)}.${iso.slice(5, 7)}.`;

/** „Zuletzt im Rat": die wichtigen Punkte der jüngsten Ratssitzungen mit ihrem
 *  Stand (`council/landing.py`). Schmal eine Karte mit Zeilen; ab `md` Karten
 *  nebeneinander, dann ist auch Platz für einen Satz, worum es geht. */
export function LatestPoints({ points, className }: { points: readonly Punkt[]; className?: string }) {
  if (!points.length) return null;
  return (
    <section aria-labelledby="zuletzt-im-rat" className={className}>
      <div className="flex items-center justify-between gap-4">
        <h2 id="zuletzt-im-rat" className="font-display text-xl font-bold tracking-tight text-foreground sm:text-2xl">
          Zuletzt im Rat<KiStern className="ml-0.5" text="Titel und Sätze sind automatisch aus den Unterlagen erstellt. Verbindlich sind die Unterlagen im Ratsinfo." />
        </h2>
        <Link href={archivHref()} prefetch={false}
          className="inline-flex min-h-11 items-center gap-1 whitespace-nowrap text-sm font-semibold text-primary hover:underline">
          Alle <span className="winzig:sr-only">Sitzungen</span> <ArrowRight className="h-4 w-4" aria-hidden />
        </Link>
      </div>
      <ul className={cn(
        "mt-2 divide-y divide-border rounded-2xl border border-border bg-card shadow-sm",
        "md:mt-3 md:grid md:gap-4 md:divide-y-0 md:rounded-none md:border-0 md:bg-transparent md:shadow-none",
        points.length === 1 ? "md:grid-cols-1" : points.length === 2 ? "md:grid-cols-2" : "md:grid-cols-3")}>
        {points.map((p) => <Zeile key={`${p.ksinr}-${p.item_number}`} p={p} />)}
      </ul>
    </section>
  );
}

function Zeile({ p }: { p: Punkt }) {
  const stand = (p.outcome && STAND[p.outcome]) || OFFEN;
  return (
    <li className="md:min-w-0">
      <Link prefetch={false} href={p.own_page ? punktHref(p.ksinr, p.item_number) : sitzungHref(p.ksinr, [p.item_number])}
        className={cn(
          "group/punkt flex h-full items-center gap-3 px-3.5 py-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          "md:card-interactive md:flex-col md:items-stretch md:gap-0 md:rounded-2xl md:border md:border-border md:bg-card md:p-5 md:shadow-sm")}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={p.image} alt="" width={56} height={56} loading="lazy" decoding="async"
          className="h-12 w-12 flex-none rounded-xl md:h-14 md:w-14" />
        <span className="flex min-w-0 flex-1 flex-col md:mt-3.5">
          <span lang="de" className="line-clamp-4 font-semibold leading-snug text-foreground [overflow-wrap:anywhere] hyphens-auto [hyphenate-limit-chars:14_5_5] lg:hyphens-manual md:font-display md:text-lg md:font-bold">
            {p.title}
          </span>
          {p.sentence && (
            <span lang="de" className="mt-1.5 hidden text-sm leading-relaxed text-muted-foreground md:line-clamp-4">{p.sentence}</span>
          )}
          {/* Kein „·" zwischen Tag und Stand: Den trennt schon der Punkt des
              Stands, und am Handy blieb es am Zeilenende allein stehen. */}
          <span className="mt-1 flex flex-wrap items-center gap-x-2.5 text-meta text-muted-foreground md:mt-auto md:pt-4">
            {p.committee} {tagMonat(p.session_date)}
            <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-medium text-foreground">
              <span aria-hidden className={cn("h-2 w-2 rounded-full", stand.punkt)} />
              {stand.wort}{p.preliminary && " (vorläufig)"}
            </span>
          </span>
        </span>
        <ChevronRight aria-hidden className="h-4 w-4 flex-none text-muted-foreground winzig:hidden md:hidden" />
      </Link>
    </li>
  );
}
