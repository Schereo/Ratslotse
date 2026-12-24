"use client";

// „Zum Weiterlesen“: one tile per chapter with its picture; a chosen one
// opens across the page, right below its row.

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";
import { bildSrc, extern, QuellenListe, TextMitZitaten, Titel, Verweis, Zitate, type Kapitel, type Themenakte } from "./bausteine";

/** The face of a tile: the picture of the chapter or, without one, its most
 *  telling figure. Only real pictures (a page of an attachment, a freely
 *  licensed photo); the opened chapter names and credits them. */
function Kachelbild({ akte, k, auf, breit }: { akte: Themenakte; k: Kapitel; auf: boolean; breit: boolean }) {
  const [kaputt, setKaputt] = useState(false);
  const form = cn("block aspect-[16/10.5] w-full overflow-hidden rounded-2xl transition-shadow group-focus-visible/fach:ring-2 group-focus-visible/fach:ring-primary group-focus-visible/fach:ring-offset-2 group-focus-visible/fach:ring-offset-background",
    auf ? "ring-2 ring-primary ring-offset-2 ring-offset-background" : "group-hover/fach:shadow-md");
  if (k.bild && !kaputt) {
    return (
      <span className={cn(form, "border border-border", k.bild.hell ? "bg-white" : "bg-muted")}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={bildSrc(akte, k.bild, breit ? 1280 : 640)} alt="" loading="lazy" onError={() => setKaputt(true)}
          className="h-full w-full object-cover transition-transform duration-300 group-hover/fach:scale-[1.03] motion-reduce:transition-none" />
      </span>
    );
  }
  return (
    <span className={cn(form, "hh-seitenbuehne flex flex-col justify-end p-3.5 winzig:p-2.5 @4xl/thema:p-5")}>
      {k.fakt && (
        <>
          <span className="font-display text-[1.375rem] font-bold leading-none tracking-tight text-primary winzig:text-lg winzig:leading-none @4xl/thema:text-[1.75rem] @6xl/thema:text-[2rem]">{k.fakt.value}</span>
          <span className="mt-1.5 text-pretty text-xs leading-snug text-foreground @4xl/thema:text-sm @4xl/thema:leading-snug">{k.fakt.label}</span>
        </>
      )}
    </span>
  );
}

/** The picture of a chapter, first in its text: a photo or a page of an
 *  attachment, below it what it shows and whose it is. */
function KapitelBild({ akte, bild }: { akte: Themenakte; bild: NonNullable<Kapitel["bild"]> }) {
  const [kaputt, setKaputt] = useState(false);
  if (kaputt) return null;
  const n = bild.nachweis;
  return (
    <figure className="mb-6 break-inside-avoid">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={bildSrc(akte, bild, 1280)}
        srcSet={`${bildSrc(akte, bild, 640)} 640w, ${bildSrc(akte, bild, 1280)} 1280w`}
        sizes="(min-width: 1280px) 520px, (min-width: 850px) 40vw, 100vw" alt={bild.alt} loading="lazy"
        onError={() => setKaputt(true)}
        // One column between phone and desktop: a flatter cut, or the picture fills the screen.
        className={cn("aspect-[3/2] w-full rounded-2xl border border-border @md/thema:aspect-[2/1] @4xl/thema:aspect-[3/2]",
          bild.hell ? "bg-white object-contain" : "bg-muted object-cover")} />
      <figcaption className="mt-2 text-pretty text-meta text-muted-foreground">
        <span aria-hidden>{bild.alt}. </span>
        {n && (n.href
          ? (
            <Verweis href={n.href} className="underline decoration-border underline-offset-2 hover:text-primary hover:decoration-primary">
              {n.text}{extern(n.href) && <span className="sr-only"> (öffnet in neuem Tab)</span>}
            </Verweis>
          ) : n.text)}
      </figcaption>
    </figure>
  );
}

/** No scrap of a paragraph at the top of a column. `widows` would say so, but
 *  Firefox does not know it and Chrome drops it when it balances columns:
 *  „rund 18 Mio. €.“ stood alone above the next heading (Tim, 22.12.2026;
 *  on the nine pages 40 paragraphs in Firefox, 11 in Chrome). A part whose paragraph
 *  would leave fewer than three lines on either side stays whole; the others
 *  may split, else the columns end far apart. */
function useGanzeAbsaetze() {
  const ref = useRef<HTMLDivElement | null>(null);
  useLayoutEffect(() => {
    const box = ref.current;
    if (!box) return;
    const ordnen = () => {
      const teile = [...box.querySelectorAll<HTMLElement>("[data-teil]")];
      for (const teil of teile) teil.style.breakInside = "";
      // Keeping one whole moves the others: look again until none is torn.
      for (let i = 0; i < teile.length; i++) {
        const gerissen = teile.find((teil) => {
          const p = teil.querySelector("p");
          const stuecke = p ? [...p.getClientRects()] : [];
          return p && stuecke.length > 1
            && Math.min(...stuecke.map((q) => q.height)) < 2.5 * parseFloat(getComputedStyle(p).lineHeight);
        });
        if (!gerissen) return;
        gerissen.style.breakInside = "avoid";
      }
    };
    ordnen();
    const beobachter = new ResizeObserver(ordnen);
    beobachter.observe(box);
    return () => beobachter.disconnect();
  }, []);
  return ref;
}

/** The text of a chapter — its parts with the source chips at each
 *  statement — and the folded list of its sources. */
function KapitelText({ akte, k }: { akte: Themenakte; k: Kapitel }) {
  const spalten = useGanzeAbsaetze();
  return (
    <>
      {/* Columns, not a grid: parts differ in length, and a grid would leave
          a hole next to every short one. */}
      <div ref={spalten} className={cn("gap-x-12", (k.teile.length > 1 || k.bild) && "@4xl/thema:columns-2")}>
        {k.bild && <KapitelBild akte={akte} bild={k.bild} />}
        {k.teile.map((t, i) => {
          // A table from one source names it once, below — not on every row.
          const zeilenZitate = t.zeilen.flatMap((z) => z.quellen ?? [])
            .filter((z, j, alle) => alle.findIndex((x) => x.nr === z.nr && x.seite === z.seite) === j);
          return (
            <div key={t.title ?? i} data-teil className={cn("mb-6 min-w-0 last:mb-0", t.zeilen.length > 0 && "break-inside-avoid")}>
              {t.title && <h4 className="break-after-avoid font-display text-lg font-bold leading-tight text-foreground">{t.title}</h4>}
              {t.stuecke.length > 0 && (
                <p className={cn("text-pretty text-lese text-foreground", t.title && "mt-1.5")}>
                  <TextMitZitaten stuecke={t.stuecke} quellen={k.quellen} />
                </p>
              )}
              {t.zeilen.length > 0 && (
                <>
                  <dl className="mt-3 divide-y divide-border rounded-xl border border-border bg-background/60">
                    {t.zeilen.map((z) => (
                      <div key={z.label} className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-0.5 px-3.5 py-2">
                        <dt className="min-w-0 text-sm text-foreground">{z.label}</dt>
                        <dd className="text-sm font-semibold tabular-nums text-foreground">{z.value}</dd>
                      </div>
                    ))}
                  </dl>
                  {zeilenZitate.length > 0 && (
                    <p className="mt-1.5 text-meta text-muted-foreground">Quelle <Zitate zitate={zeilenZitate} quellen={k.quellen} /></p>
                  )}
                </>
              )}
            </div>
          );
        })}
      </div>
      <QuellenListe id={`kapitel-${k.key}-quellen`} quellen={k.quellen} className="mt-5 border-t border-border pt-1.5" />
    </>
  );
}

/** Which tiles take two of the four columns, so that every row is full
 *  whatever their number. A wide tile needs a picture — a single figure in it
 *  looks like a hole —, so the pictures come first, among them the earliest;
 *  no wide tile may straddle the end of a row. */
export function breiteKacheln(mitBild: boolean[]): boolean[] {
  const anzahl = (4 - (mitBild.length % 4)) % 4;
  let beste: { wert: number; breit: boolean[] } | null = null;
  const suche = (i: number, spalte: number, rest: number, wert: number, breit: boolean[]) => {
    if (i === mitBild.length) {
      if (rest === 0 && (!beste || wert > beste.wert)) beste = { wert, breit };
      return;
    }
    if (rest > 0 && spalte <= 2) suche(i + 1, (spalte + 2) % 4, rest - 1, wert + (mitBild[i] ? 1 : 0), [...breit, true]);
    suche(i + 1, (spalte + 1) % 4, rest, wert, [...breit, false]);
  };
  suche(0, 0, anzahl, 0, []);
  return beste ? (beste as { breit: boolean[] }).breit : mitBild.map(() => false);
}

/** The depth below the overview: chapters, each with the question a reader
 *  brings. Written by hand from the documents named below each chapter
 *  (council/themenakten.py) — nothing generated. One is open at a time; all
 *  texts are in the document either way, a crawler reads them. */
export function Weiterlesen({ akte }: { akte: Themenakte }) {
  const kapitel = akte.kapitel ?? [];
  const [offen, setOffen] = useState<string | null>(null);
  const zeige = (key: string) => requestAnimationFrame(() =>
    document.getElementById(`kapitel-${key}-text`)?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  // A link to „#kapitel-bund“ opens that chapter — on arrival and when a
  // block of „Worum es geht“ points down to it.
  useEffect(() => {
    const oeffnen = () => {
      const key = window.location.hash.replace(/^#kapitel-/, "");
      if (key && kapitel.some((k) => k.key === key)) { setOffen(key); zeige(key); }
    };
    oeffnen();
    window.addEventListener("hashchange", oeffnen);
    return () => window.removeEventListener("hashchange", oeffnen);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  if (kapitel.length === 0) return null;
  const waehle = (key: string) => {
    const neu = offen === key ? null : key;
    setOffen(neu);
    if (neu) zeige(neu);
  };
  // Every row is full, whatever the number: on the wide page some tiles take
  // two columns, on a phone the first one does when the number is odd.
  const drei = kapitel.length === 3;
  const doppelt = drei ? [] : breiteKacheln(kapitel.map((k) => Boolean(k.bild)));
  const ungerade = kapitel.length % 2 === 1;
  return (
    <section id="kapitel" aria-labelledby="themenakte-kapitel" className="scroll-mt-20">
      <Titel id="themenakte-kapitel" angabe={akte.kapitel_stand_label && `Stand ${akte.kapitel_stand_label}`}>Zum Weiterlesen</Titel>
      {/* Tile and text are both cells of the grid (`contents`), the text
          across all columns; the dense flow lets the tiles after it close the
          row above, so the text stands right below the row of its tile. */}
      <ul className={cn("grid grid-flow-row-dense grid-cols-2 gap-x-3.5 gap-y-6 @4xl/thema:gap-x-5 @4xl/thema:gap-y-9",
        drei ? "@3xl/thema:grid-cols-3" : "@4xl/thema:grid-cols-4")}>
        {kapitel.map((k, i) => {
          const auf = offen === k.key;
          return (
            <li key={k.key} className="contents">
              <button type="button" id={`kapitel-${k.key}`} onClick={() => waehle(k.key)} aria-expanded={auf} aria-controls={`kapitel-${k.key}-text`}
                className={cn("group/fach flex min-w-0 scroll-mt-20 flex-col text-left outline-none",
                  ungerade && i === 0 && "col-span-2 [&>:first-child]:aspect-[16/6]",
                  drei && i === 0 && "@3xl/thema:col-span-1 @3xl/thema:[&>:first-child]:aspect-[16/10.5]",
                  // As high as a single tile next to it (two of them and the gap).
                  doppelt[i] && "@4xl/thema:col-span-2 @4xl/thema:[&>:first-child]:aspect-[16/5.04]")}>
                <Kachelbild akte={akte} k={k} auf={auf} breit={doppelt[i] || (ungerade && i === 0)} />
                <span className="mt-2.5 flex w-full items-start gap-1.5 @4xl/thema:mt-3.5">
                  <span className={cn("min-w-0 flex-1 text-pretty hyphens-auto [hyphenate-limit-chars:15_6_5] font-display text-base font-bold leading-tight group-hover/fach:text-primary @4xl/thema:text-[1.1875rem]", auf ? "text-primary" : "text-foreground")}>{k.title}</span>
                  <ChevronDown className={cn("mt-0.5 h-4 w-4 shrink-0 text-primary transition-transform", auf && "rotate-180")} aria-hidden />
                </span>
                {/* On a phone the question waits in the opened text: eight tiles stay two screens. */}
                <span className="mt-1 hidden text-pretty text-[0.9375rem] leading-normal text-muted-foreground @3xl/thema:block">{k.frage}</span>
              </button>
              <div id={`kapitel-${k.key}-text`} hidden={!auf}
                className="col-span-full min-w-0 scroll-mb-6 scroll-mt-20 rounded-[20px] border border-border bg-card px-4 pb-3 pt-5 shadow-sm @4xl/thema:rounded-3xl @4xl/thema:px-8 @4xl/thema:pb-4 @4xl/thema:pt-7">
                <h3 className="font-display text-xl font-bold leading-tight text-foreground @4xl/thema:text-2xl">{k.title}</h3>
                <p className="mb-5 mt-1 text-pretty text-[0.9375rem] text-muted-foreground">{k.frage}</p>
                <KapitelText akte={akte} k={k} />
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
