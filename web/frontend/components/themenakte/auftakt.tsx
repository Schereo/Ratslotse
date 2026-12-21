"use client";

// The opening of the topic page: title, state and picture on one surface,
// „Frag den Rat“ across its foot — and, right below, what is coming up.

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowDown, ArrowRight } from "lucide-react";
import { FragDenRatChat } from "@/components/frag-den-rat-chat";
import { KiStern } from "@/components/ki-stern";
import { DateTile } from "@/components/tagesordnung";
import { fragenHref } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { bildSrc, mal, Verweis, type Bild, type Themenakte } from "./bausteine";

type Punkt = Themenakte["anstehend"][number]["punkte"][number];

/** Where the project stands: one stroke per step, the reached ones filled —
 *  below it what has been reached and what is planned next. */
function Stand({ akte }: { akte: Themenakte }) {
  const phasen = akte.phasen ?? [];
  const erreicht = phasen.filter((p) => p.erreicht).length;
  const offen = phasen.filter((p) => !p.erreicht && p.date_label);
  const naechster = (akte.anstehend ?? [])[0];
  const jetzt = akte.stand_aktuell ?? akte.status_label;
  if (phasen.length === 0 && !jetzt && !naechster) return null;
  return (
    <div className="mt-auto pt-6 @4xl/thema:pt-8">
      {phasen.length > 1 && (
        <div role="img" aria-label={`${erreicht} von ${phasen.length} Schritten erreicht`} className="mb-3.5 flex gap-1.5">
          {phasen.map((p) => (
            <span key={p.label} className={cn("h-1.5 flex-1 rounded-full", p.erreicht ? "bg-primary" : "bg-primary/20")} />
          ))}
        </div>
      )}
      {jetzt && <p className="text-pretty text-[0.9375rem] font-semibold leading-relaxed text-primary">{jetzt}</p>}
      {offen.map((p) => (
        <p key={p.label} className="text-pretty text-[0.9375rem] leading-relaxed text-foreground">
          {p.label} <span className="text-muted-foreground">· {p.date_label}</span>
        </p>
      ))}
      {naechster && (
        <a href="#steht-an" className="mt-4 inline-flex min-h-9 items-center gap-2 rounded-full bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/90">
          Steht an · {naechster.when_label}
          <ArrowDown className="h-4 w-4" aria-hidden />
        </a>
      )}
    </div>
  );
}

/** The picture at the size of the surface, its credit at the top right and
 *  the other pictures as labelled small views on it. A tap changes the
 *  picture in place. */
function Buehnenbild({ akte, bilder, onKaputt }: { akte: Themenakte; bilder: Bild[]; onKaputt: (nr: number) => void }) {
  const [aktiv, setAktiv] = useState(akte.titelbild ?? bilder[0].nr);
  const bild = bilder.find((b) => b.nr === aktiv) ?? bilder[0];
  // A picture the server sent may have failed before React was there to hear
  // it: `onError` never fires then, so ask the element once after mount.
  const hauptbild = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const img = hauptbild.current;
    if (img && img.complete && img.naturalWidth === 0) onKaputt(bild.nr);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const mehrere = bilder.length > 1;
  // A photo from outside the documents names its own author and licence.
  const nachweis = bild.nachweis ?? akte.bildnachweis;
  return (
    <figure className={cn("relative h-[17rem] overflow-hidden rounded-t-[19px] @xl/thema:h-[21rem] @4xl/thema:h-auto @4xl/thema:min-h-[28rem] @4xl/thema:rounded-tl-none @4xl/thema:rounded-tr-[23px]",
      bild.hell ? "bg-white" : "bg-muted")}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img ref={hauptbild} key={bild.nr} src={bildSrc(akte, bild, 1280)}
        srcSet={`${bildSrc(akte, bild, 640)} 640w, ${bildSrc(akte, bild, 1280)} 1280w`}
        sizes="(min-width: 1280px) 750px, (min-width: 900px) 58vw, 100vw" alt={bild.alt} fetchPriority="high"
        onError={() => onKaputt(bild.nr)}
        className={cn("absolute inset-0 h-full w-full", !bild.hell ? "object-cover"
          // A drawing or map stands whole, clear of the small views.
          : mehrere ? "object-contain px-3 pb-24 pt-8 @4xl/thema:px-6 @4xl/thema:pb-32" : "object-contain px-3 pt-8")} />
      {nachweis && (
        <figcaption className="absolute right-0 top-0 max-w-[85%] rounded-bl-lg bg-[hsl(212_55%_11%/0.8)] text-[0.6875rem] leading-snug text-white">
          {!nachweis.href
            ? <span className="block px-3 py-1.5">{nachweis.text}</span>
            : (
              <Verweis href={nachweis.href} className="block min-h-6 px-3 py-1.5 hover:underline focus-visible:-outline-offset-2 focus-visible:outline-white">
                {nachweis.text}{nachweis.href.startsWith("http") && <span className="sr-only"> (öffnet in neuem Tab)</span>}
              </Verweis>
            )}
        </figcaption>
      )}
      {mehrere && (
        <ul className="absolute inset-x-2.5 bottom-2.5 flex gap-1.5 @4xl/thema:bottom-5 @4xl/thema:left-5 @4xl/thema:right-auto @4xl/thema:gap-2.5">
          {bilder.map((b) => (
            <li key={b.nr} className="min-w-0 max-w-[7.25rem] flex-1 @4xl/thema:w-[7.25rem] @4xl/thema:flex-none">
              <button type="button" onClick={() => setAktiv(b.nr)} aria-pressed={b.nr === bild.nr} aria-label={b.kurz ? `${b.kurz}: ${b.alt}` : b.alt}
                className={cn("block w-full overflow-hidden rounded-xl border-2 shadow-[0_6px_18px_hsl(212_60%_10%/0.28)] outline-none transition-colors focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2",
                  b.nr === bild.nr ? "cursor-default border-primary bg-primary text-primary-foreground" : "border-card bg-card text-foreground hover:border-primary/60")}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={bildSrc(akte, b, 640)} alt="" loading="lazy" onError={() => onKaputt(b.nr)} className="h-10 w-full bg-white object-cover @4xl/thema:h-[3.625rem]" />
                {b.kurz && <span className="block truncate px-1 py-0.5 text-center text-xs font-semibold @4xl/thema:py-1 @4xl/thema:text-[0.8125rem]">{b.kurz}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </figure>
  );
}

/** „Frag den Rat“ across the foot of the opening. The page travels along as
 *  `screen.refs.slug`; the server pins the whole dossier to the question
 *  (web/backend … `ask`), so „Was kostet der Bau?“ needs no project name. The
 *  suggestions show a few words and ask the full question. */
function Frage({ akte }: { akte: Themenakte }) {
  const kurz = akte.beispielfragen_kurz ?? [];
  return (
    <section aria-labelledby="frag-zum-thema"
      className="rounded-b-[19px] border-t border-border bg-card @4xl/thema:col-span-2 @4xl/thema:rounded-b-[23px]">
      <h2 id="frag-zum-thema" className="sr-only">Frag den Rat zu diesem Thema</h2>
      <FragDenRatChat gross rollen seite={{ route: "/council/thema", refs: { slug: akte.page_slug } }}
        vorschlaege={(akte.beispielfragen ?? []).map((frage, i) => ({ frage, label: kurz[i] || frage }))}
        platzhalter={akte.frage_zu ? `Frag den Rat ${akte.frage_zu}` : "Frag den Rat zu diesem Thema"}
        fallbackHref={(q) => `${fragenHref({ q })}&chip=1`}
        // The block answers from this dossier only; everything else has its own page.
        fuss={(
          <span className="flex shrink-0 items-center gap-1">
            <Link href={fragenHref()} prefetch={false}
              className="inline-flex min-h-9 items-center gap-1 whitespace-nowrap text-sm font-medium text-primary hover:underline">
              Anderes Thema fragen <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
            <KiStern text="Automatische Antwort aus dem Ratsarchiv. Kann unvollständig sein — Quellen prüfen."
              className="[&_[role=tooltip]]:left-auto [&_[role=tooltip]]:right-0 [&_[role=tooltip]]:translate-x-0" />
          </span>
        )} />
    </section>
  );
}

/** Title, lead and state have a surface of their own beside the picture: the
 *  text stays legible whichever picture is chosen. */
export function Auftakt({ akte }: { akte: Themenakte }) {
  // A picture that does not load drops out with its small view.
  const [kaputt, setKaputt] = useState<number[]>([]);
  const bilder = (akte.bilder ?? []).filter((b) => !kaputt.includes(b.nr));
  return (
    <div className={cn("hh-seitenbuehne mt-3 grid grid-cols-[minmax(0,1fr)] rounded-[20px] @4xl/thema:rounded-3xl",
      bilder.length > 0 && "@4xl/thema:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]")}>
      <header className={cn("flex min-w-0 flex-col px-5 pb-6 pt-5 @4xl/thema:p-9 @6xl/thema:p-11 @6xl/thema:pr-9", bilder.length === 0 && "@4xl/thema:col-span-2")}>
        <h1 className="text-balance hyphens-auto font-display text-[2.125rem] font-bold leading-[1.03] tracking-[-0.03em] text-foreground winzig:text-[1.75rem] @4xl/thema:text-[2.5rem] @5xl/thema:text-[3rem] @6xl/thema:text-[3.5rem]">
          {akte.title}
        </h1>
        {akte.leitsatz && <p className="mt-3 max-w-[46rem] text-pretty text-lese text-foreground @4xl/thema:mt-4 @4xl/thema:text-[1.1875rem] @4xl/thema:leading-[1.45]">{akte.leitsatz}</p>}
        <Stand akte={akte} />
      </header>
      {bilder.length > 0 && (
        <div className="row-start-1 grid min-w-0 @4xl/thema:col-start-2">
          <Buehnenbild akte={akte} bilder={bilder} onKaputt={(nr) => setKaputt((alt) => (alt.includes(nr) ? alt : [...alt, nr]))} />
        </div>
      )}
      <Frage akte={akte} />
    </div>
  );
}

function AnstehenderPunkt({ p }: { p: Punkt }) {
  const klein = [p.antragsteller, p.art].filter(Boolean).join(" · ");
  return (
    <li className="grid gap-x-8 gap-y-2 px-5 py-4 @4xl/thema:grid-cols-[minmax(0,1fr)_minmax(0,44%)] @4xl/thema:items-center @4xl/thema:px-7">
      <div className="min-w-0">
        <p className="text-pretty break-words text-quelle font-semibold text-foreground">{p.title}</p>
        {klein && <p className="mt-1 text-meta text-muted-foreground">{klein}</p>}
      </div>
      {/* The way through the day: one line per session on a small rail, the
          times in one column — across all points of the day. */}
      <ol className="min-w-0">
        {p.stationen.map((s, i) => {
          const inhalt = (
            <>
              <span className="shrink-0 font-semibold tabular-nums text-primary">{s.time}</span>
              <span className="min-w-0 flex-1 text-foreground group-hover/station:text-primary">{s.committee}</span>
              <span className="col-start-2 text-meta text-muted-foreground @xl/thema:col-auto">TOP {s.top}</span>
              {s.href && <ArrowRight className="col-start-3 row-start-1 h-4 w-4 translate-y-0.5 text-primary @xl/thema:col-auto @xl/thema:row-auto" aria-hidden />}
            </>
          );
          const cls = "group/station grid min-h-9 grid-cols-[auto_1fr_auto] items-baseline gap-x-3 py-1.5 text-sm leading-snug @xl/thema:grid-cols-[auto_1fr_auto_1rem]";
          return (
            <li key={s.ksinr} className="relative pl-5">
              {i < p.stationen.length - 1 && <span aria-hidden className="absolute -bottom-3 left-[3px] top-5 w-px bg-primary/35" />}
              <span aria-hidden className="absolute left-0 top-[13px] h-[7px] w-[7px] rounded-full bg-primary" />
              {s.href
                ? <Link href={s.href} prefetch={false} className={cls}>{inhalt}</Link>
                : <span className={cls}>{inhalt}</span>}
            </li>
          );
        })}
      </ol>
    </li>
  );
}

/** What is about to be discussed: one card per day — the date across its
 *  head, below it each point once, with the sessions that take it up beside
 *  it. A motion that passes a committee at 16:00 and the council at 18:00 is
 *  one point with two stops. */
export function StehtAn({ akte }: { akte: Themenakte }) {
  // `?? []` here and below: the server keeps an answer for ten minutes
  // (lib/page-data.ts), so right after a deploy one may still lack the field.
  const tage = (akte.anstehend ?? []).filter((t) => (t.punkte ?? []).length > 0);
  if (tage.length === 0) return null;
  return (
    <section id="steht-an" aria-label="Steht an" className="scroll-mt-20 space-y-3">
      {tage.map((t) => (
        <div key={t.date} className="overflow-hidden rounded-[20px] border border-primary/25 bg-card shadow-sm @4xl/thema:rounded-3xl">
          <div className="flex items-center gap-3.5 border-b border-primary/15 bg-primary/5 px-5 py-3.5 @4xl/thema:px-7">
            <DateTile iso={t.date} />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-primary">Steht an · {t.when_label}</p>
              <p className="font-display text-xl font-bold leading-tight text-foreground @4xl/thema:text-2xl">{t.date_label}</p>
            </div>
            <p className="hidden shrink-0 text-meta text-muted-foreground @2xl/thema:block">{mal(t.punkte.length, "Punkt", "Punkte")}</p>
          </div>
          <ul className="divide-y divide-border">
            {t.punkte.map((p) => <AnstehenderPunkt key={p.matter_key || p.title} p={p} />)}
          </ul>
        </div>
      ))}
    </section>
  );
}
