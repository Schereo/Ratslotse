"use client";

// Kern-Visual der Haushalts-Übersicht (Design H-03, Empfehlung aus dem
// Variantenvergleich H-02…H-04): zwei gestapelte Leisten „Woher"/„Wohin" auf
// GEMEINSAMER Achse — 100 % = die größte Summe über ALLE Jahre der Seite
// (seit 12/2026, davor die größere des gezeigten Jahres). Endet die
// Einnahmen-Leiste früher, ist der Überhang das Minus: Er wird als
// schraffierter Rücklagen-Kasten gezeigt (die eine Stärke des verworfenen
// Sankeys, hierher übernommen). Kein Sankey: Der Plan kennt keine
// Euro-zu-Zweck-Flüsse, jede Verbindungslinie wäre erfunden.

import { useState } from "react";
import { useRouter } from "next/navigation";
import { X } from "lucide-react";
import { Gleichhoch } from "@/components/gleichhoch";
import { Hinweis } from "@/components/haushalt/hinweis";
import { SegmentText } from "@/components/grafik/gegenbalken";
import { bereichKanon } from "@/lib/haushalt-bereiche";
import { mitVorzeichen } from "@/components/grafik/format";
import { HaushaltZeile, bereichSlug, deMio, mio } from "@/lib/haushalt";
import {
  type Teilhaushalte, bereichSchluessel, gegenstueck, inReihenfolge,
} from "@/lib/haushalt-jahresvergleich";
import { cn } from "@/lib/utils";

type Seite = "ein" | "aus";

// Die Beschriftungsregel (H-03) — „Name · Wert", „Kurzname · Wert", Kurzname,
// nichts, gemessen im unsichtbaren Zwilling — wohnt seit dem Baukasten in
// `components/grafik/gegenbalken.tsx` (`SegmentText`): eine Implementierung,
// beide Gegenbalken. Die Lehren aus dem Dauerflackern (Tim, 16.08.) und dem
// Font-Swap stehen dort.

/** Up to this share of the full width a section carries no text in the bar;
 *  the legend below names it instead. 8 and not 7: on a laptop (1280 px)
 *  "Sicherheit", 7.4 % in 2027, fitted neither here nor was it in the legend —
 *  69 million euros without a name (12/2026). */
const LEGENDE_BIS_PROZENT = 8;

function Leiste({
  page, zeilen, skala, gesamt, onHover, onPin, aktiv,
}: {
  page: Seite;
  zeilen: { z: HaushaltZeile; value: number }[];
  skala: number;
  /** The scale of the whole chart — what the legend measures against. */
  gesamt: number;
  onHover: (name: string) => void;
  onPin: (name: string) => void;
  aktiv: string | null;
}) {
  return (
    <div className="flex h-8 gap-[1.5px] overflow-hidden rounded-md">
      {zeilen.map(({ z, value }, i) => {
        const breite = (value / skala) * 100;
        const gewaehlt = aktiv === z.area;
        // Kurzname aus dem Wörterbuch (`lib/haushalt-bereiche.ts`), nicht am
        // Trennzeichen abgeschnitten: „Klima/Umwelt/Mobilität/Bau/Grün/Friedh."
        // wurde so zu „Klima", „Personal/Organisation/Digitalisierung/IT" zu
        // „Personal" — beides sagt weniger, als der Bereich enthält, und beim
        // nächsten Namenswechsel wäre es wieder etwas anderes.
        const kanon = bereichKanon(z.area);
        // A section the legend names has its control there, at least 24 px
        // high (WCAG 2.5.8, "equivalent"). In the bar it stays for the mouse
        // only: as a button, every narrow stripe was a tap target of a few
        // pixels right next to the following one — Lighthouse's only finding
        // on /haushalt (12/2026).
        const inLegende = (value / gesamt) * 100 <= LEGENDE_BIS_PROZENT;
        const Element = inLegende ? "span" : "button";
        return (
          <Element
            key={z.area}
            {...(inLegende ? { "aria-hidden": true } : {
              type: "button" as const,
              // Breite = Betrag: ein kleiner Bereich IST schmal (a11y-ausnahmen.json).
              "data-a11y-ausnahme": "target-size",
              "aria-label": `${kanon.name}: ${deMio(value)} Mio. Euro`,
              onFocus: () => onHover(z.area),
            })}
            onClick={() => onPin(z.area)}
            onMouseEnter={() => onHover(z.area)}
            className={cn(
              // KEIN Padding am Button: Es zählt zur Elementbreite und macht
              // die Leiste auf schmalen Bildschirmen unmaßstäblich — bei 13
              // Segmenten fraßen 13×16 px Innenabstand so viel Platz, dass der
              // größte Balken statt 65 % nur noch 23 % einnahm (Tim, 16.08.).
              // Der Innenabstand sitzt jetzt im Text-Span, wo er die Breite
              // des Balkens nicht verändert.
              "flex min-w-0 items-center overflow-hidden text-[11px] font-semibold transition-opacity",
              aktiv && !gewaehlt && "opacity-35",
              gewaehlt && "z-[2] rounded ring-2 ring-signal",
            )}
            style={{ width: `${breite}%`, background: `var(--hh-${page}-${Math.min(i, page === "ein" ? 6 : 9)})`, color: "var(--hh-seg-text)" }}
          >
            <SegmentText stufen={[
              `${kanon.name} · ${deMio(value)} Mio. €`,
              `${kanon.name} · ${deMio(value)}`,
              `${kanon.kurz} · ${deMio(value)}`,
              kanon.kurz,
            ]} />
          </Element>
        );
      })}
    </div>
  );
}

/** Detail zum gewählten Bereich (H-03): Ausgaben, eigene Einnahmen, Netto,
 *  Sprung ins Dossier. Sitzt direkt unter „seiner" Leiste und bleibt nach
 *  einem Klick offen (gepinnt) — inklusive Schließen-Knopf, weil sie dann
 *  nicht mehr von selbst verschwindet. */
function Detail({ z, gepinnt, onClose, onOpen, year, vergleich }: {
  z: HaushaltZeile | null | undefined;
  gepinnt: boolean;
  onClose: () => void;
  onOpen: (area: string) => void;
  year: number;
  /** Derselbe Teilhaushalt im Vergleichsjahr (`zeile: null`, wenn es ihn
   *  dort nicht gab) — dann zeigt die Box beide Jahre nebeneinander. */
  vergleich?: { year: number; zeile: HaushaltZeile | null } | null;
}) {
  if (!z) return null;
  const v = vergleich?.zeile ?? null;
  const umbenannt = v && bereichKanon(v.area).name !== bereichKanon(z.area).name;
  return (
    <div className="mt-2.5 inline-block rounded-xl border border-border bg-card px-3 py-2.5 shadow-[0_12px_32px_-10px_rgba(2,32,71,0.28)]">
      <div className="flex items-start gap-3">
        <p className="text-[12.5px] font-bold">{bereichKanon(z.area).name}</p>
        {gepinnt && (
          <button type="button" onClick={onClose} aria-label="Schließen"
            className="-mr-1 -mt-0.5 rounded p-0.5 text-muted-foreground hover:text-foreground">
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
      {vergleich ? (
        <>
          <table className="mt-1.5 text-[11.5px] tabular-nums">
            <thead>
              <tr className="text-muted-foreground">
                <th className="pr-3 text-left font-normal" />
                <th className="px-2 text-right font-normal">{vergleich.year}</th>
                <th className="px-2 text-right font-semibold text-foreground">{year}</th>
                <th className="pl-2 text-right font-normal">Veränderung</th>
              </tr>
            </thead>
            <tbody className="text-foreground/85">
              {([["Ausgaben", "expenses"], ["Erträge", "revenues"], ["Ergebnis", "result"]] as const).map(([titel, k]) => {
                const jetzt = z[k];
                const vorher = v?.[k] ?? null;
                return (
                  <tr key={k}>
                    <th className="pr-3 text-left font-normal text-muted-foreground">{titel}</th>
                    <td className="px-2 text-right">{vorher == null ? "—" : `${deMio(mio(vorher))}\u202fMio.\u00a0€`}</td>
                    <td className="px-2 text-right font-semibold text-foreground">{deMio(mio(jetzt))}&#8239;Mio.&nbsp;€</td>
                    <td className="pl-2 text-right">
                      {vorher == null || jetzt == null ? "—" : `${mitVorzeichen(mio(jetzt - vorher))}\u202fMio.\u00a0€`}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {umbenannt && (
            <p className="mt-1 max-w-[46ch] text-[11px] leading-snug text-muted-foreground">
              {vergleich.year} hieß der Bereich „{bereichKanon(v.area).name}“ – der Zuschnitt kann sich geändert haben.
            </p>
          )}
        </>
      ) : (
        <p className="mt-1 text-[11.5px] leading-relaxed text-foreground/80">
          {deMio(mio(z.expenses))}&#8239;Mio.&nbsp;€ geplante Ausgaben · {deMio(mio(z.revenues))}&#8239;Mio.&nbsp;€ Erträge des Bereichs
          <br />
          <strong className="text-foreground">{deMio(mio(z.result))}&#8239;Mio.&nbsp;€</strong>{" "}
          {(z.result ?? 0) < 0 ? "Zuschussbedarf" : "Überschuss"}
        </p>
      )}
      <button type="button" className="mt-1.5 text-[11.5px] font-semibold text-primary"
        onClick={() => onOpen(z.area)}>
        Bereich öffnen →
      </button>
    </div>
  );
}

type Reihe = { z: HaushaltZeile; value: number }[];

/** Ein Jahr, aufbereitet für die beiden Leisten — `null` ohne Summenzeile. */
function aufbereiten(year: number, zeilen: HaushaltZeile[], thh: Teilhaushalte | null) {
  const parts = zeilen.filter((z) => z.is_total !== 1);
  const gesamt = zeilen.find((z) => z.is_total === 1);
  if (!gesamt || !parts.length) return null;
  const sortiert = (key: "revenues" | "expenses"): Reihe =>
    parts
      .map((z) => ({ z, value: mio(z[key]) ?? 0 }))
      .filter((x) => x.value > 0)
      .sort((a, b) => b.value - a.value);
  return {
    year, parts, thh,
    einSumme: mio(gesamt.revenues) ?? 0,
    ausSumme: mio(gesamt.expenses) ?? 0,
    // Roh, für die Differenz zum Vergleichsjahr — einmal gerundet.
    einRoh: gesamt.revenues ?? 0,
    ausRoh: gesamt.expenses ?? 0,
    // Saldo aus den Rohwerten runden — 812,9 − 883,9 ergäbe −71,0, tatsächlich −71,1.
    balance: mio((gesamt.revenues ?? 0) - (gesamt.expenses ?? 0)) ?? 0,
    ein: sortiert("revenues"),
    aus: sortiert("expenses"),
  };
}

const GLEITEN = "duration-300 ease-out motion-reduce:transition-none";

/** Why one area books most of the income — next to the heading of the income
 *  side, in the bars and in the ranking (`area-ranking.tsx`). */
export function WarumSoGross({ area }: { area: string }) {
  return (
    <Hinweis titel="Warum ein Bereich so groß ist">
      Der größte Abschnitt ist keine einzelne Einnahmequelle. Im Bereich
      „{bereichKanon(area).name}“ verbucht die Stadt Steuern und allgemeine
      Zuweisungen zentral. Die tatsächlichen Einnahmearten zeigt weiter unten der
      Abschnitt <em>Woher kommt das Geld?</em>
    </Hinweis>
  );
}

/** Das Vergleichsjahr als schmaler Balken direkt UNTER der Leiste: gleicher
 *  Maßstab, dieselbe Reihenfolge und dieselben Farben wie oben (Bereiche über
 *  den Teilhaushalt zugeordnet, `lib/haushalt-jahresvergleich.ts`). So liegt
 *  jeder Bereich unter seinem Gegenstück, und wer über einen fährt, sieht
 *  beide hervorgehoben (Tim, 05.12.2026: „genauer pro Bereich vergleichen").
 *  Die Zeile ist IMMER da, ohne Vergleich leer — sonst sprängen die Leisten
 *  darunter beim ersten Vergleich. */
function Spur({ page, eintraege, summe, skala, aktivKey, schluessel, onHover }: {
  page: Seite;
  eintraege: { eintrag: { z: HaushaltZeile; value: number }; index: number | null }[] | null;
  summe: number;
  skala: number;
  aktivKey: string | null;
  schluessel: (area: string) => string;
  onHover: (area: string) => void;
}) {
  const letzte = page === "ein" ? 6 : 9;
  return (
    <div className="mt-1 h-2.5" aria-hidden>
      {eintraege && (
        <div className={cn("flex h-full gap-[1.5px] overflow-hidden rounded-[3px] transition-[width]", GLEITEN)}
          style={{ width: `${(summe / skala) * 100}%` }}>
          {eintraege.map(({ eintrag: { z, value }, index }) => {
            const gewaehlt = aktivKey != null && schluessel(z.area) === aktivKey;
            return (
              <div key={z.area} onMouseEnter={() => onHover(z.area)}
                className={cn("h-full transition-opacity", aktivKey && !gewaehlt && "opacity-30")}
                style={{
                  width: `${(value / summe) * 100}%`,
                  background: index == null
                    ? "var(--muted-foreground)"
                    : `var(--hh-${page}-${Math.min(index, letzte)})`,
                }} />
            );
          })}
        </div>
      )}
    </div>
  );
}

/** „+45,3 Mio. € gegenüber 2025" rechts neben dem Leisten-Titel. Ohne
 *  Vergleich steht dort ein unsichtbarer Platzhalter gleicher Breite — sonst
 *  bräche der Titel auf dem Handy beim ersten Vergleich in zwei Zeilen um,
 *  und die Leiste spränge doch. */
function VergleichsNotiz({ differenz, jahr }: { differenz: number | null; jahr: number }) {
  return (
    <span aria-hidden={differenz == null || undefined}
      className={cn("inline-flex items-center gap-1.5 whitespace-nowrap text-[11.5px] font-normal text-muted-foreground",
        differenz == null && "invisible")}>
      {/* Das Zeichen für den schmalen Balken darunter. */}
      <span className="inline-flex h-1.5 w-4 gap-px overflow-hidden rounded-[2px]">
        <span className="w-2/3 bg-foreground/45" /><span className="w-1/3 bg-foreground/25" />
      </span>
      {mitVorzeichen(differenz ?? -888.8)}&#8239;Mio.&nbsp;€ gegenüber {jahr}
    </span>
  );
}

export function Gegenbalken({ jahre, year, vergleich = null, entwurf = false }: {
  /** ALLE Jahre der Seite, nicht nur das gezeigte: Sie geben den gemeinsamen
   *  Maßstab vor, und die Legenden halten die Höhe des höchsten Jahres — so
   *  stehen die Leisten beim Durchklicken an derselben Stelle und sind
   *  gleich skaliert (Tim, 04.12.2026: „dadurch kann man die Balken schwer
   *  vergleichen"). */
  /** `thh`: Name → Teilhaushalt, wo die Quelle ihn mitbringt (der Entwurf
   *  mit seinen neuen Namen) — für die Zuordnung im Vergleich. */
  jahre: { year: number; zeilen: HaushaltZeile[]; thh?: Teilhaushalte | null }[];
  year: number;
  /** Das Jahr, mit dem verglichen wird — es liegt als schmaler Balken unter
   *  jeder Leiste. Die Seite setzt es auf das zuvor gezeigte Jahr. */
  vergleich?: number | null;
  /** Entwurf der Verwaltung: Wie das Minus gedeckt wird, steht erst mit dem
   *  Beschluss fest — die Schraffur bleibt, der Zusatz „aus der Rücklage"
   *  entfällt. */
  entwurf?: boolean;
}) {
  const router = useRouter();
  // Zwei Zustände statt einem: `hover` ist flüchtig, `gepinnt` überlebt das
  // Verlassen des Segments. Vorher schloss das onMouseLeave des Segments die
  // Detail-Box genau in dem Moment, in dem man sie anklicken wollte
  // (Tim, 16.08.) — jetzt hält der Container den Hover, und ein Klick pinnt.
  type Wahl = { page: Seite; area: string };
  const [hover, setHover] = useState<Wahl | null>(null);
  const [gepinnt, setGepinnt] = useState<Wahl | null>(null);
  const wahl = gepinnt ?? hover;
  const aktiv = wahl?.area ?? null;
  const pinnen = (w: Wahl) =>
    setGepinnt((g) => (g?.area === w.area && g.page === w.page ? null : w));

  const alle = jahre
    .map((j) => aufbereiten(j.year, j.zeilen, j.thh ?? null))
    .filter((j): j is NonNullable<typeof j> => j !== null);
  const dieses = alle.find((j) => j.year === year);
  if (!dieses) return null;
  const { parts, einSumme, ausSumme, balance, ein, aus } = dieses;
  const anderes = vergleich != null && vergleich !== year
    ? alle.find((j) => j.year === vergleich) ?? null : null;

  // EIN Maßstab für alle Jahre: 100 % = die größte Summe, die irgendein Jahr
  // hat. Bis 12/2026 war es die größere Summe des gezeigten Jahres — jede
  // Leiste füllte die Breite, und 588 Mio. € (2020) sahen aus wie 939 (2027).
  const skala = Math.max(...alle.map((j) => Math.max(j.einSumme, j.ausSumme)));
  const einEnde = (einSumme / skala) * 100;
  const ausEnde = (ausSumme / skala) * 100;
  const differenz = (jetzt: number, vorher: number) => (anderes ? mio(jetzt - vorher) : null);
  // Bereiche über den Teilhaushalt — derselbe Schlüssel in beiden Jahren.
  const schluesselJetzt = (area: string) => bereichSchluessel(area, dieses.thh);
  const schluesselVorher = (area: string) => bereichSchluessel(area, anderes?.thh);
  const aktivKey = aktiv ? schluesselJetzt(aktiv) : null;
  // Fährt man über den schmalen Balken, gilt das für den Bereich oben.
  const ausVorjahr = (page: Seite, area: string) => {
    const k = schluesselVorher(area);
    const treffer = parts.find((z) => schluesselJetzt(z.area) === k);
    if (treffer) setHover({ page, area: treffer.area });
  };
  const vergleichZu = (z: HaushaltZeile | null | undefined) => (anderes && z
    ? { year: anderes.year, zeile: gegenstueck(z.area, dieses.thh, anderes.parts, anderes.thh) }
    : null);
  // Der Überhang ist schmal, wenn das Label nicht hineinpasst — dann steht es
  // darunter, und die Achse braucht in JEDEM Jahr diese Höhe, sobald es in
  // einem so ist (sonst spränge die Ausgaben-Leiste).
  const schmal = (j: { einSumme: number; ausSumme: number }) =>
    ((j.ausSumme - j.einSumme) / skala) * 100 < 20;
  const achseHoch = alle.some((j) => j.balance < 0 && schmal(j));

  const gewaehlte = aktiv ? parts.find((z) => z.area === aktiv) : null;
  const oeffnen = (area: string) => router.push(`/haushalt/bereich?name=${bereichSlug(area)}`);

  // Legende: alles, was in der Leiste kein Label mehr trägt, steht hier als Text.
  // Die Legende nennt JEDEN Bereich, der in der Leiste keinen eigenen Text
  // trägt — bis 12/2026 die ersten vier und dann „7 weitere 14,7 Mio. €":
  // Welche sieben das waren, erfuhr man nur, wenn man die schmalen Streifen
  // einzeln anfuhr (Tim, 05.12.2026). Reihenfolge wie in der Leiste; jeder
  // Eintrag hebt seinen Streifen hervor und öffnet auf Klick die Box.
  const legende = (page: Seite, rows: Reihe) => {
    const letzte = page === "ein" ? 6 : 9;
    const klein = rows
      .map((r, i) => ({ ...r, i }))
      .filter(({ value }) => (value / skala) * 100 <= LEGENDE_BIS_PROZENT);
    return (
      <div className="mt-1.5 flex flex-wrap gap-x-3.5 gap-y-0.5">
        {klein.map(({ z, value, i }) => (
          <button key={z.area} type="button"
            onMouseEnter={() => setHover({ page, area: z.area })}
            onFocus={() => setHover({ page, area: z.area })}
            onClick={() => pinnen({ page, area: z.area })}
            className={cn(
              // Innenabstand mit gleich großem Gegenrand: Der Rahmen bekommt
              // Luft, ohne dass die Legende auch nur einen Pixel wandert.
              // min-h-6: 24 px Tippfläche (WCAG 2.5.8) — für die schmalen
              // Abschnitte ist das hier der Knopf, nicht der Streifen.
              "-mx-1.5 inline-flex min-h-6 items-center gap-1.5 rounded-md px-1.5 text-[11px] text-foreground/80 transition-[opacity,box-shadow] hover:text-foreground",
              aktiv && aktiv !== z.area && "opacity-45",
              // Leuchtender Rahmen in der Farbe des Segment-Rings (Tim,
              // 05.12.2026: „damit es offensichtlicher ist").
              wahl?.page === page && aktiv === z.area
                && "text-foreground ring-1 ring-signal shadow-[0_0_0_3px_hsl(var(--signal)/0.16),0_0_12px_hsl(var(--signal)/0.4)]",
            )}>
            <span className="h-2 w-2 rounded-[2px]" style={{ background: `var(--hh-${page}-${Math.min(i, letzte)})` }} />
            {/* Auf dem Handy der Kurzname: Mit vollen Namen stand dort jeder
                Bereich in einer eigenen Zeile, elf Zeilen je Leiste. */}
            {/* EIN Kind für Name und Betrag: Der Knopf ist ein Flex-Container,
                und jedes weitere Kind bekäme den Abstand des Farbpunkts. */}
            <span>
              <span className="sm:hidden">{bereichKanon(z.area).kurz}</span>
              <span className="hidden sm:inline">{bereichKanon(z.area).name}</span>
              {" "}{deMio(value)}&#8239;Mio.&nbsp;€
            </span>
          </button>
        ))}
      </div>
    );
  };
  // Die Legenden stehen zwischen bzw. unter den Leisten — sie halten die Höhe
  // des Jahres mit der längsten Legende (`Gleichhoch`).
  const legendeEin = (rows: Reihe) => legende("ein", rows);
  const legendeAus = (rows: Reihe) => legende("aus", rows);
  // Die Breite gleitet beim Jahreswechsel: So sieht man, was größer wird.
  const gleiten = "transition-[width] duration-300 ease-out motion-reduce:transition-none";

  return (
    <div>
      {/* Umbricht statt zu spalten: Auf 375 px zerriss `justify-between` beide
          Kicker in je zwei Zeilen, die dann ineinander verzahnt standen. */}
      <div className="mb-3.5 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <p className="font-mono text-[10px] font-medium uppercase tracking-[0.11em] text-muted-foreground">
          Einnahmen und Ausgaben · {year}
        </p>
        <span className="font-mono text-[10px] uppercase text-muted-foreground">
          {parts.length} Teilhaushalte · Mio. Euro
        </span>
      </div>

      {/* Ein Block = eine Hover-Fläche: Leiste, Legende UND Detail-Box liegen
          im selben Container, damit der Weg von der Leiste zur Box den Hover
          nicht abreißen lässt (Tim, 16.08.). */}
      <div onMouseLeave={() => setHover(null)}>
      {/* Diese Leiste hieß bis 16.08. „Woher das Geld kommt". Das ist sie
          nicht: Sie zeigt, WELCHER BEREICH eine Einnahme verbucht — und weil
          Steuern und Zuweisungen zentral in der Kämmerei auflaufen, liegen
          dort rund zwei Drittel. Wer die Überschrift wörtlich nahm, las
          heraus, das meiste Geld komme aus der Verwaltung selbst. Woher es
          wirklich stammt, beantwortet die Seite „Einnahmen der Stadt"
          und das Flussbild darunter. */}
      <p className="mb-1.5 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 text-[12.5px] font-semibold">
        <span>
          Wo Einnahmen verbucht werden <span className="font-normal text-muted-foreground">— {deMio(einSumme)}&#8239;Mio.&nbsp;€</span>
          {ein[0] && (
            <WarumSoGross area={ein[0].z.area} />
          )}
        </span>
        <VergleichsNotiz differenz={differenz(dieses.einRoh, anderes?.einRoh ?? 0)} jahr={anderes?.year ?? year} />
      </p>
      <div className={gleiten} style={{ width: `${einEnde}%` }}>
        <Leiste page="ein" zeilen={ein} skala={einSumme} gesamt={skala} aktiv={aktiv}
          onHover={(b) => setHover({ page: "ein", area: b })}
          onPin={(b) => pinnen({ page: "ein", area: b })} />
      </div>
      <Spur page="ein" skala={skala} summe={anderes?.einSumme ?? 0} aktivKey={aktivKey}
        schluessel={schluesselVorher} onHover={(a) => ausVorjahr("ein", a)}
        eintraege={anderes ? inReihenfolge(ein, dieses.thh, anderes.ein, anderes.thh) : null} />
      <Gleichhoch aktiv={year} varianten={alle.map((j) => ({ key: j.year, inhalt: legendeEin(j.ein) }))} />
      {wahl?.page === "ein" && <Detail z={gewaehlte} year={year} vergleich={vergleichZu(gewaehlte)} gepinnt={!!gepinnt} onClose={() => { setGepinnt(null); setHover(null); }} onOpen={oeffnen} />}
      </div>

      {/* Achse mit Überhang: Bei Minus ein schraffierter Rücklagen-Kasten,
          bei Plus ein grüner Überschuss-Vermerk — nie interpoliert. Bei
          schmalem Überhang steht das Label rechtsbündig UNTER dem Kasten
          (wie H-03 mobil), sonst liefe es aus der Karte. */}
      <div className={cn("relative my-3.5", achseHoch ? "h-10" : "h-6")}>
        <div className="absolute inset-x-0 top-3 border-t border-border/60" />
        {balance < 0 && (
          <>
            <div className="absolute -top-1.5 h-9 border-l border-dashed border-signal" style={{ left: `${einEnde}%` }} />
            <div
              className="absolute top-1 flex h-4 items-center justify-center rounded border border-signal/55 hh-schraffur"
              style={{ left: `${einEnde}%`, right: `${100 - ausEnde}%` }}
            >
              {!schmal(dieses) && (
                <span className="whitespace-nowrap font-mono text-[9.5px] font-bold uppercase text-signal-ink">
                  {/* Schraffur = aus der Rücklage gedeckt; das stand nirgends
                      dabei, und der Kasten hing frei zwischen den Balken
                      (Durchsicht 02.09.2026). */}
                  {deMio(-balance)}&#8239;Mio.&nbsp;€ geplantes Minus{!entwurf && " · aus der Rücklage"}
                </span>
              )}
            </div>
            {schmal(dieses) && (
              <p className="absolute top-6 whitespace-nowrap font-mono text-[9.5px] font-bold uppercase text-signal-ink"
                style={{ right: `${100 - ausEnde}%` }}>
                {deMio(-balance)}&#8239;Mio.&nbsp;€ geplantes Minus{!entwurf && " · aus der Rücklage"}
              </p>
            )}
          </>
        )}
        {/* Kein Grün. Ein geplanter Überschuss ist keine gute Note und ein
            geplantes Minus keine schlechte — dieselbe Regel, die für die
            Hantel gilt (components/grafik/hantel.tsx). Der Überschuss trug
            bis 16.08. den Erfolgs-Tint aus der Beschluss-Semantik und stand
            damit als Gegenstück zum orangefarbenen Minus da: gut gegen
            schlecht, ohne dass irgendwer das behaupten wollte. */}
        {balance > 0 && (
          <span style={{ right: `${100 - Math.max(einEnde, ausEnde)}%` }}
            className="absolute top-0 whitespace-nowrap rounded-full border border-border bg-muted px-2 py-0.5 text-[10.5px] font-semibold text-foreground/80">
            +{deMio(balance)}&#8239;Mio.&nbsp;€ Überschuss geplant
          </span>
        )}
      </div>

      <div onMouseLeave={() => setHover(null)}>
      <p className="mb-1.5 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 text-[12.5px] font-semibold">
        <span>Wo Ausgaben verbucht werden <span className="font-normal text-muted-foreground">— {deMio(ausSumme)}&#8239;Mio.&nbsp;€</span></span>
        <VergleichsNotiz differenz={differenz(dieses.ausRoh, anderes?.ausRoh ?? 0)} jahr={anderes?.year ?? year} />
      </p>
      <div className={gleiten} style={{ width: `${ausEnde}%` }}>
        <Leiste page="aus" zeilen={aus} skala={ausSumme} gesamt={skala} aktiv={aktiv}
          onHover={(b) => setHover({ page: "aus", area: b })}
          onPin={(b) => pinnen({ page: "aus", area: b })} />
      </div>
      <Spur page="aus" skala={skala} summe={anderes?.ausSumme ?? 0} aktivKey={aktivKey}
        schluessel={schluesselVorher} onHover={(a) => ausVorjahr("aus", a)}
        eintraege={anderes ? inReihenfolge(aus, dieses.thh, anderes.aus, anderes.thh) : null} />
      <Gleichhoch aktiv={year} varianten={alle.map((j) => ({ key: j.year, inhalt: legendeAus(j.aus) }))} />
      {wahl?.page === "aus" && <Detail z={gewaehlte} year={year} vergleich={vergleichZu(gewaehlte)} gepinnt={!!gepinnt} onClose={() => { setGepinnt(null); setHover(null); }} onOpen={oeffnen} />}
      </div>

    </div>
  );
}
