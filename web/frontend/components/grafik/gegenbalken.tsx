"use client";

// <Gegenbalken> — ein oder zwei 100-%-Leisten auf EINER Basis (GB-04).
//
// Der Maßstabsfehler aus Runde 1 (zwei Balken, jeder für sich „100 %", und
// schon sah ein Defizit-Haushalt ausgeglichen aus) ist hier Typsystem:
// `basis` ist EIN Wert für alle Zeilen. Asymmetrische 100 % sind nicht
// konstruierbar — eine Zeile, deren Segmente die Basis nicht erreichen,
// endet sichtbar früher, und die Lücke bekommt mit `restLabel` einen Namen
// („aus dem Ersparten", Schraffur + Signal-Kante, Differenz-Konvention).
//
// BESCHRIFTUNG (GB-04 wörtlich): Ein Segment unter 10 % der Basis trägt
// seinen Text nie im Balken — er steht außerhalb, in der Legende. Die steht
// hier IMMER unter dem Balken (H4-A Mobil-Regel „komplette Legende unterm
// Balken", und auch am Desktop ist sie die Zeile, die vorgelesen wird).
// Text IM Balken ist Zusatz, kein Ersatz — und opt-in je Zeile
// (`imBalken`), weil er nur auf Segmenten trägt, deren Farbe gegen
// `--hh-seg-text` 4,5 : 1 hält (DESIGNSPRACHE § 4, Tafel-Regel). Gemessen
// wird er in der Schrift des Segments (`SegmentText`): nie verkleinert, nie
// abgeschnitten — eine gekappte 169,2 liest sich als 16.
//
// FARBEN: nur Rampen-Token. Ohne eigene Angabe verteilt die Zeile ihre
// Rampe (`--hh-ein-*` bzw. `--hh-aus-*`) über die Segmente, dunkel nach
// hell in der übergebenen Reihenfolge. Signal-Orange gibt es hier genau
// einmal: am Rest und an der Marke — Differenzen, keine Bewertungen.
//
// MATHE: pure Prozentrechnung. Keine d3-Abhängigkeit — die Form ist die
// redaktionelle Aussage, nicht die Geometrie (Entscheidungsregel GB-15).

import { useEffect, useRef, useState, type ReactNode } from "react";
import { deZahl } from "@/components/grafik/format";
import { cn } from "@/lib/utils";

export type GegenbalkenSegment = {
  label: string;
  /** In derselben Einheit wie `basis`. */
  value: number;
  /** Rampen-Token; ohne Angabe verteilt die Zeile ihre Rampe. */
  farbe?: string;
  /** Schraffiert statt gefüllt — „keine Angabe" (Lücken-Konvention). */
  offen?: boolean;
  /** Kurzform für den Balken, wenn der volle Name nicht passt. */
  kurz?: string;
};

export type GegenbalkenZeile = {
  /** „Wo das Geld eingeht" — steht über der Leiste, mit der Zeilensumme. */
  title: string;
  segmente: GegenbalkenSegment[];
  /** Welche Rampe die Vorgabefarben stellt. Vorgabe: `aus`. */
  rampe?: "ein" | "aus";
  /** Text im Balken (gemessen, ab 10 % der Basis). Nur einschalten, wenn
   *  die Segmentfarben gegen `--hh-seg-text` tragen (Tafel-Kontext). */
  imBalken?: boolean;
};

/** Letzte nutzbare Stufe je Rampe — dahinter ist die Rampe zu blass für
 *  freistehende Flächen (dieselben Grenzen wie im Haushalts-Gegenbalken). */
const LETZTE_STUFE = { ein: 6, aus: 9 } as const;

/** Unter diesem Anteil der Basis steht die Beschriftung außerhalb (GB-04). */
const MINDEST_ANTEIL = 0.1;

/** One canvas for every label. Until 12/2026 the text was measured in an
 *  invisible twin in the DOM: each candidate written into it and read back,
 *  which forced a layout of the whole page per candidate and segment — 471
 *  of them in one task while /haushalt hydrated, 47 of its 117 ms. The
 *  canvas measures with the same font and touches no layout. */
let leinwand: CanvasRenderingContext2D | null | undefined;

function textBreite(text: string, stil: CSSStyleDeclaration, groesse: string): number {
  if (leinwand === undefined) leinwand = document.createElement("canvas").getContext("2d");
  if (!leinwand) return Number.POSITIVE_INFINITY;
  leinwand.font = `${stil.fontStyle} ${stil.fontWeight} ${groesse} ${stil.fontFamily}`;
  leinwand.letterSpacing = stil.letterSpacing === "normal" ? "0px" : stil.letterSpacing;
  // Rounded up like `scrollWidth`, which the twin read.
  return Math.ceil(leinwand.measureText(text).width);
}

/** Beschriftungsregel wörtlich aus H-03: Ein Segment trägt seinen Text nur,
 *  wenn er WIRKLICH hineinpasst — gemessen in der Schrift des Segments, nicht
 *  geschätzt. Der Reihe nach probiert: „Name · Wert", „Kurzname · Wert",
 *  Kurzname, nichts. Nie verkleinern, nie abschneiden.
 *
 *  Der sichtbare Text bleibt während der Messung stehen, und der State wird
 *  nur gesetzt, wenn sich das Ergebnis ändert — sonst stößt jeder Wechsel
 *  den ResizeObserver erneut an (Dauerflackern, Tim 16.08.). Nach dem
 *  Font-Swap wird noch einmal gemessen: Die Elementbreite ändert sich dabei
 *  nicht, der Observer schlüge also nie an.
 *
 *  Gemessen wird nur LESEND und erst im ResizeObserver, also nach dem Layout
 *  des Browsers: Gemessen im Effekt erzwang jedes Segment ein Layout mitten
 *  in der Hydrierung, und seine Zustandsänderung zog ein synchrones
 *  Neu-Rendern der ganzen Seite nach sich. Der Text steht deshalb einen Frame
 *  später — der Server rendert ihn ohnehin leer. */
export function SegmentText({ stufen }: { stufen: string[] }) {
  const box = useRef<HTMLSpanElement>(null);
  const [text, setText] = useState("");
  /** Breite Segmente setzen ihren Text größer (die Regel der Kacheln:
   *  Schrift folgt der Fläche). Gemessen, nicht geraten — ab 180 px. */
  const [gross, setGross] = useState(false);
  // Zu EINEM String serialisiert, damit der Effekt eine stabile Abhängigkeit
  // hat — ein Array wäre bei jedem Render ein neues Objekt. JSON statt eines
  // Trennzeichens, weil die Kandidaten selbst Mittelpunkte und Kommata tragen.
  const key = JSON.stringify(stufen);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const kandidaten = JSON.parse(key) as string[];
    const entscheide = () => {
      // clientWidth SCHLIESST das Padding ein, gemessen wird nur der Text —
      // ohne Abzug hielten wir einen Namen für passend, obwohl die 16 px
      // Innenabstand fehlten und er doch überlief.
      const stil = getComputedStyle(el);
      const platz = el.clientWidth
        - parseFloat(stil.paddingLeft || "0") - parseFloat(stil.paddingRight || "0");
      const gr = platz >= 180;
      setGross((alt) => (alt === gr ? alt : gr));
      // Gemessen wird in der Schrift, die der Text DANACH trägt: Wuchs ein
      // Segment über 180 px, maß die Messung noch klein, der Text stand dann
      // groß da und lief über — und weil sich die Breite nicht mehr änderte,
      // maß niemand nach (gesehen beim Jahreswechsel auf /haushalt, 04.12.2026).
      const groesse = gr ? "12.5px" : getComputedStyle(el.parentElement ?? el).fontSize;
      const passend = kandidaten.find((k) => textBreite(k, stil, groesse) <= platz) ?? "";
      setText((alt) => (alt === passend ? alt : passend));
    };
    // Observing reports the size once at the next layout, so this is the
    // first measurement too.
    const ro = new ResizeObserver(entscheide);
    ro.observe(el);
    let lebt = true;
    // After the font swap, observe afresh: that reports once more.
    if (document.fonts && document.fonts.status !== "loaded") {
      document.fonts.ready.then(() => { if (lebt) { ro.unobserve(el); ro.observe(el); } });
    }
    return () => { lebt = false; ro.disconnect(); };
  }, [key]);

  return (
    <span ref={box} className={cn("relative block w-full overflow-hidden whitespace-nowrap px-2",
                                  gross && "text-[12.5px]")}>
      {text}
    </span>
  );
}

function farbeVon(s: GegenbalkenSegment, i: number, rampe: "ein" | "aus"): string {
  return s.farbe ?? `var(--hh-${rampe}-${Math.min(i, LETZTE_STUFE[rampe])})`;
}

function schraffur(farbe: string): string {
  return `repeating-linear-gradient(45deg, ${farbe} 0 3px, transparent 3px 6px)`;
}

function Leiste({ row, basis, nachkomma, restLabel, mark }: {
  row: GegenbalkenZeile; basis: number; nachkomma: number; restLabel?: string;
  mark?: { value: number; label: string };
}) {
  const rampe = row.rampe ?? "aus";
  const gezeigt = row.segmente.filter((s) => s.value > 0);
  // Segment und Legendeneintrag heben sich GEMEINSAM (gb-segment / gb-zeile),
  // in beide Richtungen: Zeigen auf das Segment findet den Namen, Zeigen auf
  // den Namen das Segment. Aus React, nicht aus `:hover`, damit der Fokus in
  // der Legende dasselbe bekommt.
  const [schwebt, setSchwebt] = useState<number | null>(null);
  const summe = gezeigt.reduce((n, s) => n + s.value, 0);
  // Die Lücke zur Basis. Unterhalb eines halben Anzeigeschritts ist sie
  // Rundungsrauschen, kein Rest.
  const epsilon = 0.5 / 10 ** nachkomma;
  const rest = basis - summe > epsilon ? basis - summe : null;

  const beschreibung = [
    ...gezeigt.map((s) => `${s.label} ${deZahl(s.value, nachkomma)}`),
    ...(rest != null && restLabel ? [`${restLabel} ${deZahl(rest, nachkomma)}`] : []),
  ].join(", ");

  // Die Zeilensumme steht nur an, wenn sie eine eigene Auskunft ist: Bei
  // einer vollen Zeile weicht sie von der Basis höchstens um Rundungsreste
  // der Segmente ab („883,8" unter einer Basis von 883,9) — zwei fast
  // gleiche Zahlen übereinander wären eine Frage, keine Antwort.
  const zeigeSumme = rest != null || summe - basis > epsilon;

  return (
    <div>
      <p className="mb-1.5 text-[12.5px] font-semibold">
        {row.title}
        {zeigeSumme && (
          <span className="font-normal text-muted-foreground"> — {deZahl(summe, nachkomma)}</span>
        )}
      </p>
      <div
        role="img"
        aria-label={`${row.title}: ${beschreibung}`}
        // `relative` trägt die Marke; sie sitzt über dem Balken und wird
        // deshalb nicht vom `overflow-hidden` des Innenkastens beschnitten.
        className="relative flex h-7 rounded-md bg-muted"
      >
        {mark && mark.value > 0 && (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 z-10 w-0.5 -translate-x-1/2 bg-signal"
            style={{ left: `${Math.min((mark.value / basis) * 100, 100)}%` }}
          />
        )}
        <div className="flex h-full gap-[1.5px] overflow-hidden rounded-md" style={{ width: `${Math.min((summe / basis) * 100, 100)}%` }}
          onMouseLeave={() => setSchwebt(null)}>
          {gezeigt.map((s, i) => {
            const farbe = farbeVon(s, i, rampe);
            return (
              <span
                key={`${s.label}-${i}`}
                data-schwebt={schwebt === i}
                data-gedimmt={schwebt != null && schwebt !== i}
                onMouseEnter={() => setSchwebt(i)}
                className="gb-segment gb-balken-auf flex min-w-0 items-center overflow-hidden text-[11px] font-semibold"
                // Breite relativ zur SUMME der Zeile, weil der äußere Kasten
                // schon den Anteil an der Basis trägt — so bleiben beide
                // Maßstäbe exakt, ohne Mindestbreiten. Beim Aufbau wachsen
                // die Segmente von links, eines nach dem anderen.
                style={{
                  width: `${(s.value / summe) * 100}%`,
                  background: s.offen ? schraffur(farbe) : farbe,
                  color: "var(--hh-seg-text)",
                  animationDelay: `${i * 70}ms`,
                }}
              >
                {row.imBalken && !s.offen && s.value / basis >= MINDEST_ANTEIL && (
                  <SegmentText stufen={[
                    `${s.label} · ${deZahl(s.value, nachkomma)}`,
                    ...(s.kurz ? [`${s.kurz} · ${deZahl(s.value, nachkomma)}`, s.kurz] : []),
                  ]} />
                )}
              </span>
            );
          })}
        </div>
        {rest != null && restLabel && (
          <span
            className="hh-schraffur ml-[1.5px] h-full rounded-r-md border border-dashed border-signal"
            style={{ width: `${(rest / basis) * 100}%` }}
          />
        )}
      </div>
      {/* Die Legende ist die verbindliche Beschriftung — Text im Balken ist
          Zusatz. Segmente unter 10 % stehen NUR hier (GB-04). */}
      <div className="mt-1.5 flex flex-wrap gap-x-2 gap-y-0.5" onMouseLeave={() => setSchwebt(null)}>
        {gezeigt.map((s, i) => {
          const farbe = farbeVon(s, i, rampe);
          return (
            /* Ein Knopf ohne Klick-Folge: Fokus und Zeiger heben das Segment
               hervor, mehr nicht — deshalb `cursor-default`. */
            <button
              key={`${s.label}-${i}`}
              type="button"
              data-schwebt={schwebt === i}
              data-gedimmt={schwebt != null && schwebt !== i}
              onMouseEnter={() => setSchwebt(i)}
              onFocus={() => setSchwebt(i)}
              onBlur={() => setSchwebt((v) => (v === i ? null : v))}
              className={cn(
                // min-h-6: 24 px target (WCAG 2.5.8) — with py-0.5 the rows
                // were 21 px high and 2 px apart.
                "gb-zeile inline-flex min-h-6 cursor-default items-center gap-1.5 rounded-md px-1.5 text-[11px] text-foreground/80",
                "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring",
                schwebt === i && "font-semibold text-foreground",
              )}
            >
              <span
                aria-hidden="true"
                className="h-2 w-2 rounded-[2px]"
                style={{ background: s.offen ? schraffur(farbe) : farbe }}
              />
              {s.label} <span className="tabular-nums">{deZahl(s.value, nachkomma)}</span>
            </button>
          );
        })}
        {rest != null && restLabel && (
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-signal-ink">
            <span aria-hidden="true" className="hh-schraffur h-2 w-2 rounded-[2px] border border-dashed border-signal" />
            {restLabel} <span className="tabular-nums">{deZahl(rest, nachkomma)}</span>
          </span>
        )}
      </div>
    </div>
  );
}

export function Gegenbalken({
  zeilen, basis, unit = "Mio. €", nachkomma = 1, restLabel, mark, beleg, className,
}: {
  /** Eine oder zwei Leisten — mehr wären keine Gegenüberstellung mehr. */
  zeilen: GegenbalkenZeile[];
  /** EIN Wert für alle Zeilen = 100 %. Üblicherweise die größere der beiden
   *  Summen — nie je Zeile die eigene. */
  basis: number;
  /** Steht als Mono-Zeile rechts über den Leisten. */
  unit?: string;
  /** Feste Nachkommastellen aller Beträge. */
  nachkomma?: number;
  /** Name der Lücke zwischen kürzerer Zeile und Basis („aus dem
   *  Ersparten") — ohne ihn bleibt die Lücke leere Spur. */
  restLabel?: string;
  /** Ein beschrifteter Signal-Strich quer über der ersten Leiste — „hier
   *  ist die Differenz", nie eine Bewertung. */
  mark?: { value: number; label: string };
  /** Beleg-Chip-Slot (GB-00). */
  beleg?: ReactNode;
  className?: string;
}) {
  const gezeigt = zeilen.filter((z) => z.segmente.some((s) => s.value > 0));
  if (!gezeigt.length || !(basis > 0)) return null;

  return (
    <div className={className}>
      <div className="mb-2.5 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="font-mono text-[9.5px] font-medium uppercase tracking-[0.09em] text-muted-foreground">
          {gezeigt.length > 1 ? "Eine Basis für beide Leisten: " : "Basis: "}
          {deZahl(basis, nachkomma)} {unit} = 100&nbsp;%{beleg}
        </span>
      </div>
      <div className="flex flex-col gap-3.5">
        {gezeigt.map((z, i) => (
          <Leiste key={z.title} row={z} basis={basis} nachkomma={nachkomma}
            restLabel={restLabel} mark={i === 0 ? mark : undefined} />
        ))}
      </div>
      {mark && mark.value > 0 && (
        <p className="mt-2 flex items-start gap-1.5 text-[11.5px] leading-snug text-signal-ink">
          <span aria-hidden="true" className="mt-[3px] h-3 w-0.5 flex-none bg-signal" />
          <span>{mark.label}</span>
        </p>
      )}
    </div>
  );
}
