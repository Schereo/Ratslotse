"use client";

// The ways into the budget section, right below the board of /haushalt (switch
// `haushalt-kompakt`).
//
// Until 12/2026 the overview named its chapters once, in the "Weg durch den
// Haushalt" further down: on a phone the sixth of sixteen screens. Six targets
// now follow the headline — the six questions people come with, not the twelve
// steps. The way with all twelve is one tap below them, unchanged, and so is
// the explanation of the word.
//
// Icons come from the steps themselves (`SCHRITTE`), so a chapter wears the
// same sign here, on the way and at the foot of each page.

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ChevronDown, CircleHelp, Route } from "lucide-react";
import { LottiErklaert } from "@/components/haushalt/lotti-erklaert";
import { SCHRITTE, Wegweiser } from "@/components/haushalt/wegweiser";
import { cn } from "@/lib/utils";

const CHAPTERS: { href: string; label: string; sub: string }[] = [
  { href: "/haushalt/einnahmen", label: "Einnahmen", sub: "Steuern und Zuweisungen" },
  { href: "/haushalt/produkte", label: "Was kostet was?", sub: "Einzelne Aufgaben" },
  { href: "/haushalt/investitionen", label: "Investitionen", sub: "Bauen und anschaffen" },
  { href: "/haushalt/schulden", label: "Schulden", sub: "Stand seit 1995" },
  { href: "/haushalt/mitreden", label: "Termine", sub: "Wann der Rat entscheidet" },
  { href: "/haushalt/labor", label: "Selbst rechnen", sub: "Steuern und Ausgaben" },
];

function ChapterTiles() {
  return (
    <nav aria-label="Kapitel des Haushalts" className="@container/tiles">
      <ul className="grid auto-rows-fr grid-cols-3 gap-2 @4xl/tiles:grid-cols-6 @4xl/tiles:gap-2.5">
        {CHAPTERS.map((c) => {
          const Icon = SCHRITTE.find((s) => s.href === c.href)?.zeichen ?? Route;
          return (
            <li key={c.href}>
              <Link href={c.href}
                className="group flex h-full min-h-[68px] flex-col items-center justify-center gap-1.5 rounded-xl border border-border bg-card px-1 py-2.5 text-center shadow-sm transition-[border-color,box-shadow] hover:border-primary/40 hover:shadow-md @2xl/tiles:min-h-[72px] @2xl/tiles:flex-row @2xl/tiles:justify-start @2xl/tiles:gap-3 @2xl/tiles:px-3.5 @2xl/tiles:text-left @4xl/tiles:flex-col @4xl/tiles:items-start @4xl/tiles:gap-2 @4xl/tiles:py-3">
                <Icon aria-hidden className="h-[18px] w-[18px] flex-none text-primary" strokeWidth={2} />
                <span className="min-w-0">
                  <span className="block text-[13px] font-semibold leading-tight group-hover:text-primary @2xl/tiles:text-[14px]">{c.label}</span>
                  <span className="mt-0.5 hidden text-[12px] leading-snug text-muted-foreground @2xl/tiles:block">{c.sub}</span>
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export function OverviewWays() {
  const [open, setOpen] = useState<"way" | "word" | null>(null);
  // `/haushalt#wegweiser` is where "Zur Übersicht" on every step page leads:
  // whoever arrives there wants the way, so it is open.
  const way = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const byHash = () => {
      if (window.location.hash !== "#wegweiser") return;
      setOpen("way");
      requestAnimationFrame(() => way.current?.scrollIntoView({ block: "start" }));
    };
    byHash();
    window.addEventListener("hashchange", byHash);
    return () => window.removeEventListener("hashchange", byHash);
  }, []);

  const toggle = (what: "way" | "word") => setOpen((o) => (o === what ? null : what));
  const button = "inline-flex min-h-11 items-center gap-1.5 whitespace-nowrap rounded-xl px-1 text-[13px] font-semibold transition-colors hover:text-primary sm:gap-2 sm:px-2 sm:text-[14px]";
  const chevron = (on: boolean) => (
    <ChevronDown aria-hidden className={cn("h-4 w-4 text-muted-foreground transition-transform motion-reduce:transition-none", on && "rotate-180")} />
  );

  return (
    <div className="flex flex-col gap-1">
      <ChapterTiles />
      <div id="wegweiser" ref={way} className="flex scroll-mt-20 flex-wrap items-center justify-between gap-x-1 sm:justify-start sm:gap-x-4">
        <button type="button" onClick={() => toggle("way")} aria-expanded={open === "way"} aria-controls="alle-schritte"
          className={cn(button, "text-primary")}>
          <Route aria-hidden className="h-4 w-4" />
          Alle {SCHRITTE.length} Schritte
          {chevron(open === "way")}
        </button>
        <button type="button" onClick={() => toggle("word")} aria-expanded={open === "word"} aria-controls="was-ist-der-haushalt"
          className={button}>
          <CircleHelp aria-hidden className="hidden h-4 w-4 text-muted-foreground sm:block" />
          Was ist der Haushalt?
          {chevron(open === "word")}
        </button>
      </div>
      {/* Closed, both stay in the page: the way is the list of links a search
          engine follows into the section. */}
      <div id="alle-schritte" hidden={open !== "way"} className="pb-2">
        <Wegweiser />
      </div>
      <div id="was-ist-der-haushalt" hidden={open !== "word"} className="pb-2">
        <HaushaltErklaert />
      </div>
    </div>
  );
}

/** What the word means — the plan, not the result. Shown on both versions of
 *  the overview. */
export function HaushaltErklaert() {
  return (
    <LottiErklaert
      title="Was ist der Haushalt?"
      text="Der Haushalt ist der Geldplan der Stadt für ein Jahr. Darin schätzt Oldenburg, wie viel Geld hereinkommt, und plant, wie viel für Kitas, Straßen, Feuerwehr und andere Aufgaben zur Verfügung steht. Der Rat beschließt diesen finanziellen Rahmen. Wichtig: Geplant ist noch nicht ausgegeben — was tatsächlich eingenommen und ausgegeben wurde, zeigt später der Jahresabschluss."
    />
  );
}
