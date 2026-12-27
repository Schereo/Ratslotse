import { AnalysisHead } from "@/components/analysis-head";
import { Line, Shape } from "@/components/skeleton-form";
import { PageHeader } from "@/components/ui/page-header";
import { cn } from "@/lib/utils";

/** What the page and its skeleton have in common: headings, rows, the source. */
export const PAGE = "mx-auto w-full max-w-3xl pb-6";
export const KICKER = "font-mono text-[10px] font-medium uppercase tracking-[0.11em] text-muted-foreground";
export const ROWS = "mt-2 flex flex-col gap-2.5";
export const ROW = "flex items-center gap-4 rounded-2xl border border-border bg-card px-4 py-3.5 shadow-[0_1px_2px_rgba(0,0,0,0.04)]";

/** Angemeldet ist „Wahlen“ ein Reiter der Analyse — dieselbe Kopfzeile und
 *  Leiste wie dort, sonst verschwand sie beim Wechsel hierher (Tims Befund
 *  09.11.2026). Ohne Konto gibt es die Analyse nicht; dann bleibt die Seite
 *  für sich. */
export function PageHead({ account }: { account: boolean }) {
  if (!account) return <PageHeader title="Wahlen" description="Die nächste Wahl in Oldenburg und die gelaufenen mit ihrem Ergebnis." />;
  return (
    <>
      <AnalysisHead active="wahlen" className="mt-4" />
      <h2 className="mt-6 font-display text-[22px] font-bold tracking-tight">Wahlen in Oldenburg</h2>
      <p className="mt-1 text-hinweis text-muted-foreground">Die gelaufenen Wahlen mit ihrem Ergebnis, die nächste, sobald sie ansteht.</p>
    </>
  );
}

export function Source() {
  return (
    <footer className="mt-10 border-t border-border pt-4 text-[12.5px] leading-relaxed text-muted-foreground">
      <p className="max-w-[76ch]">
        <strong className="font-semibold text-foreground">Quelle:</strong> Die Zahlen stammen aus den
        Open-Data-Dateien und der Ergebnisdarstellung des Votemanagers der Stadt Oldenburg. Gelaufene Wahlen
        liegen bei uns eingefroren — sie brauchen keinen Abruf mehr. „Amtlich“ steht dort, wo wir den Stand nach
        der Feststellung durch den Wahlausschuss eingefroren haben; „vorläufig“ ist der Stand vom Wahlabend.
      </p>
    </footer>
  );
}

/** Per year the elections, each with the width of its results in pixels. */
const YEARS = [[[140, 122], [62, 58, 50, 50, 46], [132, 124, 118, 100, 126]], [[66, 58, 52, 86, 50]]];

export function RowsSkeleton() {
  return (
    <section aria-busy="true" data-skelett="wahlen">
      {YEARS.map((rows, year) => (
        <div key={year} className={cn(year > 0 && "mt-4")}>
          <p className={cn(KICKER, "animate-pulse")}><Line n={4} /></p>
          <ol className={ROWS}>
            {rows.map((parts, i) => (
              <li key={i} className={ROW}>
                <div className="min-w-0 flex-1 animate-pulse">
                  <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
                    <p className="font-display text-[16px] font-bold tracking-tight"><Line n={i ? 17 : 21} /></p>
                    <p className="text-[12.5px]"><Line n={28} /></p>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5 text-[13px]">
                    {parts.map((w, k) => <Shape key={k} w={w} h="1.5em" className="rounded-[4px]" />)}
                  </div>
                </div>
                <span className="w-4" />
              </li>
            ))}
          </ol>
        </div>
      ))}
    </section>
  );
}

/** `/wahlen` while it is not clear yet who is there. */
export function ElectionsSkeleton() {
  return (
    <div className={PAGE}>
      <PageHead account />
      <div className="mt-6">
        <RowsSkeleton />
        <Source />
      </div>
    </div>
  );
}
