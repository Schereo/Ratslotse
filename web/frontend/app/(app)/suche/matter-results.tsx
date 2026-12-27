import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { zahl } from "@/components/archiv";
import { FragZeile, ThemenseiteKarte, TrefferZahl, WeitereThemen } from "@/components/council-search/head-parts";
import { MatterCard, type MatterHit } from "@/components/council-search/matter-card";
import { EmptyState } from "@/components/ui/card";
import type { PublicSearch } from "@/lib/page-data";
import { sucheHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

/** The hits of the search without an account, one card per matter — the same
 *  parts as the search in the app (flag `suche-vorgaenge`), rendered on the
 *  server. Sorting and pages are plain links, so all of it works without
 *  JavaScript. */
export function VorgangTreffer({ ergebnis, seite, letzte, wichtigste, angemeldet }: {
  ergebnis: PublicSearch; seite: number;
  /** How far the search without an account pages at all. */
  letzte: number;
  wichtigste: boolean; angemeldet: boolean;
}) {
  const { q, searched, total, limit, topics } = ergebnis;
  const matters = ergebnis.matters_total ?? 0;
  const hits = ergebnis.decisions as unknown as MatterHit[];
  const seiten = Math.ceil(matters / limit);
  const thema = ergebnis.topic_page;
  return (
    <div className="mt-5">
      <div className={cn(thema && "grid gap-2.5 breit:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]")}>
        {thema && <ThemenseiteKarte seite={thema} />}
        <FragZeile query={q} betont={matters === 0} />
      </div>
      <WeitereThemen topics={topics} query={searched} mitSeite={!!thema} className="mt-2" />
      {matters === 0 ? (
        <div className="mt-6">
          <EmptyState mascot="search" title={`Zu „${searched}“ habe ich nichts gefunden.`}
            hint="Ein anderes oder kürzeres Wort hilft oft weiter." />
        </div>
      ) : (
        <section aria-labelledby="treffer" className="mt-5">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            {/* A question loses its question words, the council and the city. */}
            <TrefferZahl id="treffer" vorgaenge={`${zahl(matters)} ${matters === 1 ? "Vorgang" : "Vorgänge"}`}
              beratungen={total > matters ? `${zahl(total)} Beratungen` : null}
              zusatz={searched !== q ? `Gesucht nach „${searched}“` : undefined} />
            {matters > 1 && (
              <nav aria-label="Reihenfolge" className="flex gap-1 rounded-md bg-muted p-1">
                <Reihenfolge href={sucheHref(q)} aktiv={!wichtigste}>Neueste</Reihenfolge>
                <Reihenfolge href={sucheHref(q, 1, true)} aktiv={wichtigste}>Wichtigste</Reihenfolge>
              </nav>
            )}
          </div>
          <div className="mt-3 space-y-2.5">
            {hits.map((d, i) => <MatterCard key={d.id} d={d} query={searched} rang={i} />)}
          </div>
        </section>
      )}
      {seiten > 1 && (
        <nav aria-label="Seiten" className="mt-5 flex flex-wrap items-center justify-between gap-3">
          {seite > 1 ? (
            <Blaettern href={sucheHref(q, seite - 1, wichtigste)}><ChevronLeft aria-hidden className="h-4 w-4" /> Zurück</Blaettern>
          ) : <span />}
          <span className="text-meta tabular-nums text-muted-foreground">Seite {seite} von {seiten}</span>
          {seite < Math.min(seiten, letzte) ? (
            <Blaettern href={sucheHref(q, seite + 1, wichtigste)}>Weiter <ChevronRight aria-hidden className="h-4 w-4" /></Blaettern>
          ) : <span />}
        </nav>
      )}
      {angemeldet && (
        <p className="mt-6 text-sm">
          <Link href={`/council?q=${encodeURIComponent(q)}`} className="text-primary hover:underline">
            Mit Filtern in der App suchen
          </Link>
        </p>
      )}
    </div>
  );
}

function Reihenfolge({ href, aktiv, children }: { href: string; aktiv: boolean; children: React.ReactNode }) {
  return (
    <Link href={href} prefetch={false} scroll={false} aria-current={aktiv ? "true" : undefined}
      className={cn("relative inline-flex min-h-8 items-center rounded-sm px-3 text-sm font-medium after:absolute after:inset-x-0 after:-inset-y-1.5",
        aktiv ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
      {children}
    </Link>
  );
}

function Blaettern({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link href={href} prefetch={false}
      className="inline-flex min-h-11 items-center gap-1 rounded-full border border-border bg-card px-4 text-sm text-foreground hover:bg-muted">
      {children}
    </Link>
  );
}
