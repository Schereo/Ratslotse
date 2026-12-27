"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ChevronDown } from "lucide-react";
import { ScrollZeile } from "@/components/ui/scroll-zeile";
import { useFeature } from "@/lib/features";
import { themaHref } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { vertrag } from "@/lib/vertrag";

/** Ein Thema für die Kacheln — die Form von `/council/topic-pages`. */
export type GrossesThema = {
  slug: string;
  name: string;
  image?: { url: string; alt?: string; small?: string | null; credit?: string | null; credit_url?: string | null } | null;
};

const KACHEL = "w-[10.5rem] flex-none snap-start sm:w-[11.75rem]";

/** Die gestalteten Themenseiten als Bilderreihe: in der leeren Suche (mit und
 *  ohne Konto) und über der Themenliste. Bis 4.0.0 fand sie nur, wer den Namen schon kannte
 *  (Schalter `themenseiten`). Den Bildnachweis nennt die Seite dahinter. */
export function GrosseThemen({ className }: { className?: string }) {
  const an = useFeature("themenseiten");
  const { data, isPending } = useQuery({
    queryKey: ["topic-pages"],
    queryFn: () => vertrag.get("/council/topic-pages"),
    enabled: an,
    staleTime: 60 * 60 * 1000,
  });
  if (!an || (!isPending && !data?.pages.length)) return null;
  return (
    <section aria-labelledby="grosse-themen" className={className}>
      <h2 id="grosse-themen" className="font-display text-base font-semibold text-foreground">Große Themen</h2>
      <ScrollZeile className="-mx-1 mt-2.5 flex snap-x scroll-px-1 gap-3 px-1 pb-2 pt-0.5" role="list" tabIndex={-1}>
        {isPending
          ? Array.from({ length: 6 }, (_, i) => <div key={i} aria-hidden className={cn(KACHEL, "h-[10.25rem] rounded-xl bg-muted/60")} />)
          : data?.pages.map((s) => <Kachel key={s.slug} thema={s} />)}
      </ScrollZeile>
    </section>
  );
}

function Kachel({ thema }: { thema: GrossesThema }) {
  const [kaputt, setKaputt] = useState(false);
  return (
    <div role="listitem" className={KACHEL}>
      <Link href={themaHref(thema.slug)} prefetch={false}
        className="card-interactive flex h-[10.25rem] flex-col overflow-hidden rounded-xl border border-border bg-card shadow-sm">
        <span className="block h-[6.5rem] flex-none bg-muted">
          {thema.image && !kaputt && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={thema.image.url} alt="" loading="lazy" onError={() => setKaputt(true)} className="h-full w-full object-cover" />
          )}
        </span>
        <span className="line-clamp-2 px-3 py-2 text-sm font-semibold leading-snug text-foreground [hyphens:auto]" lang="de">{thema.name}</span>
      </Link>
    </div>
  );
}

/** Wie viele Spalten das Raster bekommt, ohne dass eine Lücke bleibt: Bei
 *  ungerader Zahl nimmt das erste Thema zwei mal zwei Felder ein, der Rest
 *  steht in zwei Reihen daneben. `null`: zu viele für zwei Reihen, dann bleibt
 *  es bei der Reihe zum Wischen. */
function raster(n: number): { spalten: number; gross: boolean } | null {
  if (n < 5) return { spalten: Math.max(n, 3), gross: false };
  const gross = n % 2 === 1;
  const spalten = gross ? 2 + (n - 1) / 2 : n / 2;
  return spalten <= 6 ? { spalten, gross } : null;
}

/** Breite einer Kachel in der Wisch-Reihe. Am Kasten gemessen wie das Raster:
 *  Eine Breite nach Fenster (`sm:`) stünde im Stylesheet hinter dessen `w-auto`. */
const FOTO_KACHEL = "w-[10.5rem] flex-none snap-start @lg/themen:w-[11.75rem]";

/** Dieselben Themenseiten als großer Baustein für die Startseite und „Heute":
 *  schmal eine Reihe zum Wischen, breit ein Raster ohne Lücken. Ob es breit
 *  genug ist, entscheidet der Kasten, nicht das Fenster.
 *
 *  Die Themen kommen als Eigenschaft: Die Startseite hat sie schon vom Server
 *  (sie stehen im ausgelieferten HTML), „Heute" lässt weg, wem man folgt.
 *  Leere Liste → nichts. */
export function GrosseThemenKacheln({ themen, titel = "Große Themen", mehr, className, titelClassName }: {
  themen: readonly GrossesThema[];
  titel?: string;
  /** Link rechts neben der Überschrift. */
  mehr?: { href: string; label: string };
  className?: string;
  titelClassName?: string;
}) {
  if (!themen.length) return null;
  const form = raster(themen.length);
  // Ganze Klassennamen: Tailwind sieht nur, was so im Quelltext steht.
  const breit = !form ? "" : form.spalten <= 4
    ? "@3xl/themen:mx-0 @3xl/themen:grid @3xl/themen:auto-rows-fr @3xl/themen:gap-4 @3xl/themen:overflow-visible @3xl/themen:px-0"
    : "@5xl/themen:mx-0 @5xl/themen:grid @5xl/themen:auto-rows-fr @5xl/themen:gap-4 @5xl/themen:overflow-visible @5xl/themen:px-0";
  const imRaster = !form ? "" : form.spalten <= 4 ? "@3xl/themen:w-auto" : "@5xl/themen:w-auto";
  const nachweise = themen.filter((t) => t.image?.credit);
  return (
    <section aria-labelledby="grosse-themen" className={cn("@container/themen", className)}>
      <div className="flex items-baseline justify-between gap-4">
        <h2 id="grosse-themen" className={cn("font-display text-xl font-bold tracking-tight text-foreground", titelClassName)}>{titel}</h2>
        {mehr && (
          <Link href={mehr.href} prefetch={false} className="inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-primary hover:underline">
            {mehr.label} <ArrowRight aria-hidden className="h-4 w-4" />
          </Link>
        )}
      </div>
      <ScrollZeile role="list" tabIndex={-1}
        style={form ? { gridTemplateColumns: `repeat(${form.spalten}, minmax(0, 1fr))` } : undefined}
        className={cn("-mx-1 mt-3 flex snap-x scroll-px-1 gap-3 px-1 pb-2 pt-0.5", breit)}>
        {themen.map((t, i) => (
          <FotoKachel key={t.slug} thema={t} className={imRaster}
            gross={Boolean(form?.gross) && i === 0 ? (form!.spalten <= 4 ? "ab-3xl" : "ab-5xl") : null} />
        ))}
      </ScrollZeile>
      {nachweise.length > 0 && <Bildnachweise themen={nachweise} />}
    </section>
  );
}

function FotoKachel({ thema, gross, className }: {
  thema: GrossesThema;
  gross: "ab-3xl" | "ab-5xl" | null;
  className?: string;
}) {
  const [kaputt, setKaputt] = useState(false);
  const bild = useRef<HTMLImageElement>(null);
  // Vom Server geliefert, kann ein Bild scheitern, bevor React zuhört:
  // `onError` feuert dann nie — also nach dem Einhängen einmal nachsehen.
  useEffect(() => {
    const img = bild.current;
    if (img && img.complete && img.naturalWidth === 0) setKaputt(true);
  }, []);
  return (
    <div role="listitem" className={cn(FOTO_KACHEL, className,
      gross === "ab-3xl" && "@3xl/themen:col-span-2 @3xl/themen:row-span-2",
      gross === "ab-5xl" && "@5xl/themen:col-span-2 @5xl/themen:row-span-2")}>
      <Link href={themaHref(thema.slug)} prefetch={false}
        className="card-interactive group/kachel flex h-full flex-col overflow-hidden rounded-xl border border-border bg-card shadow-sm">
        {/* Das Bild misst die Kachel nicht aus, es füllt sie: Nur so bestimmen
            die kleinen Kacheln die Reihenhöhe und die große folgt ihnen. */}
        <span className="relative block min-h-[6.5rem] flex-1 overflow-hidden bg-muted">
          {thema.image && !kaputt && (
            // eslint-disable-next-line @next/next/no-img-element
            <img ref={bild} src={thema.image.url} alt="" loading="lazy" decoding="async"
              srcSet={thema.image.small ? `${thema.image.small} 400w, ${thema.image.url} 640w` : undefined}
              sizes={gross === "ab-3xl" ? "(min-width: 48rem) 30rem, 12rem" : gross === "ab-5xl" ? "(min-width: 64rem) 30rem, 12rem" : "12rem"}
              onError={() => setKaputt(true)}
              className="absolute inset-0 h-full w-full object-cover transition-transform duration-500 ease-out-strong motion-reduce:transition-none maus:group-hover/kachel:scale-[1.03]" />
          )}
        </span>
        <span lang="de" className={cn("flex min-h-[3.375rem] flex-none items-center px-3 py-2 text-sm font-semibold leading-snug text-foreground hyphens-auto [hyphenate-limit-chars:14_5_5]",
          gross === "ab-3xl" && "@3xl/themen:px-4 @3xl/themen:font-display @3xl/themen:text-lg @3xl/themen:font-bold",
          gross === "ab-5xl" && "@5xl/themen:px-4 @5xl/themen:font-display @5xl/themen:text-lg @5xl/themen:font-bold")}>
          <span className="line-clamp-2">{thema.name}</span>
        </span>
      </Link>
    </div>
  );
}

/** Wer die Bilder gemacht hat, zum Aufklappen unter der Reihe. Die Lizenzen der
 *  Fotos verlangen Name und Verweis; auf der Themenseite stehen sie am Bild,
 *  auf neun Kacheln wären es neun Zeilen Kleingedrucktes. */
function Bildnachweise({ themen }: { themen: readonly GrossesThema[] }) {
  return (
    <details className="group/nachweis">
      <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-1 text-meta text-muted-foreground hover:text-foreground [&::-webkit-details-marker]:hidden">
        Bildnachweise <ChevronDown aria-hidden className="h-3.5 w-3.5 transition-transform group-open/nachweis:rotate-180" />
      </summary>
      <ul className="grid gap-x-8 gap-y-1 pb-1 text-meta text-muted-foreground @3xl/themen:grid-cols-2 @5xl/themen:grid-cols-3">
        {themen.map((t) => (
          <li key={t.slug} className="min-w-0">
            <span className="font-medium text-foreground">{t.name}</span>{" · "}
            {t.image?.credit_url
              ? <a href={t.image.credit_url} target="_blank" rel="noreferrer" className="textlink">{t.image.credit}<span className="sr-only"> (öffnet in neuem Tab)</span></a>
              : t.image?.credit}
          </li>
        ))}
      </ul>
    </details>
  );
}
