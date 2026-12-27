import type { ReactNode } from "react";
import { AnalysisHead } from "@/components/analysis-head";
import { ZeitleisteLegende } from "@/components/ideen/zeitleiste";

/** What the page and its skeleton have in common: headings and grids. */
export const PAGE = "space-y-6";
export const CARD = "grid content-start gap-2.5 rounded-[14px] border border-border bg-card p-4 shadow-sm";
export const KICKER = "font-mono text-[11.5px] font-medium uppercase tracking-[0.07em] text-muted-foreground";
export const CARDS = "grid gap-3 md:grid-cols-2 xl:grid-cols-3";
export const FIELDS = "grid gap-3 sm:grid-cols-2 lg:grid-cols-3";
export const CHIPS = "-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1 [mask-image:linear-gradient(90deg,#000_92%,transparent)] [scrollbar-width:thin]";
export const SINGLE = "grid scroll-mt-20 gap-3 border-t border-border pt-6";

const TITLE = "font-display text-[19px] font-bold text-foreground";

export function PageHead({ cities, children }: { cities: ReactNode; children: ReactNode }) {
  return (
    <>
      <div><AnalysisHead active="staedte" className="mt-4" /></div>
      <div className="max-w-3xl">
        <h2 className="font-display text-[24px] font-bold leading-tight text-foreground sm:text-[28px]">
          Ideen aus anderen Städten
        </h2>
        <p className="mt-2 text-lese text-foreground/90">
          {/* Die Städte kommen aus den DATEN, nicht aus diesem Satz. Fest
              aufgezählt stand hier bis zum 13.09.2026 „Osnabrück,
              Braunschweig, Münster, Potsdam und Magdeburg" — und das war
              falsch, sobald Hannover, Wolfsburg und Hildesheim dazukamen. */}
          Was Räte in {cities} beantragt oder beschlossen haben — und ob
          Oldenburg dasselbe schon hat. Nicht alles davon wurde dort auch
          beschlossen; das Ergebnis steht bei jeder Vorlage.
        </p>
        <p className="mt-2 text-hinweis text-muted-foreground">
          Den Stand in Oldenburg prüft ein Sprachmodell an Oldenburger
          Beschlüssen; sie stehen auf jeder Ideen-Seite. Ob sich ein Antrag
          lohnt, sagt hier bewusst niemand: Das hängt an Mehrheiten und
          Haushaltslage.
        </p>
        {children}
      </div>
    </>
  );
}

/** „Gerade in Bewegung": die großen — ab fünf Städten, Oldenburg noch offen,
 *  die zuletzt bewegten zuerst. Nach „meiste Städte" sortiert zeigte sie
 *  dieselben drei Karten, mit denen die Liste darunter beginnt.
 *
 *  Anzeigetafel, hell getönt, nie eine dunkle Karte im Hellmodus (Tims Regel). */
export function Board({ children }: { children: ReactNode }) {
  return (
    <section aria-labelledby="tafel-titel" className="hh-tafel grid gap-3.5 rounded-[18px] p-4 sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="tafel-titel" className={TITLE}>Gerade in Bewegung</h2>
        <span className="text-sm text-muted-foreground">
          Zuletzt beraten: Ideen aus fünf und mehr Räten, die Oldenburg nicht oder nur halb hat
        </span>
      </div>
      <div className="grid gap-3 md:grid-cols-3">{children}</div>
      <ZeitleisteLegende />
    </section>
  );
}

export function ListSection({ count, children }: { count: ReactNode; children: ReactNode }) {
  return (
    <section aria-labelledby="bewegungen-titel" className="grid gap-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="bewegungen-titel" className={TITLE}>Ideen, die mehrere Räte hatten</h2>
        {count && <span className="font-mono text-meta text-muted-foreground">{count}</span>}
      </div>
      {children}
    </section>
  );
}

export function SingleHead() {
  return (
    <div>
      <h2 id="einzeln-titel" className={TITLE}>Einzelne Ideen</h2>
      <p className="mt-1 max-w-prose text-sm text-muted-foreground">
        Jede Vorlage für sich — auch, was bisher nur ein anderer Rat hatte.
      </p>
    </div>
  );
}
