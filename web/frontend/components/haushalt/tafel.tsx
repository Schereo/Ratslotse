"use client";

// Anzeigetafel des Haushalts-Einstiegs (Entwurf H2-01 Desktop, H2-11 mobil,
// H2-12 dunkel): eine abgesetzte Fläche, auf der die Kernzahl des Jahres
// steht, daneben die drei Summen und darunter das Kern-Visual.
//
// Warum „Tafel" und nicht „Bühne": In `DESIGNSPRACHE.md` heißt die
// Tonfläche hsl(205 42% 96,5%) bereits Bühne. Zwei Flächen unter einem Namen
// löst später niemand mehr auf, deshalb trägt diese hier einen eigenen —
// die Farb- und Rampenbindung dazu steht als `.hh-tafel` in `app/globals.css`.
// Dort steht auch, warum die Fläche seit 16.08. dem Theme folgt, statt in
// beiden dunkel zu sein: Im Hellmodus war ein schwarzblaues Feld über die
// halbe Seite schlicht zu viel.
//
// Drei Dinge sind an den Texten wichtig, weil sie sonst still falsch werden:
//
//  1. **Jahresabhängige Sätze werden gerechnet.** Für 2020–2022 plante die
//     Stadt einen Überschuss, ab 2023 ein Minus; ein fester Satz „71,1 Mio.
//     fehlen" wäre beim Umschalten auf 2021 schlicht gelogen.
//  2. **„plant" ist Pflicht — bis der Jahresabschluss da ist.** `council_budget`
//     trägt Planwerte, und die Ist-Jahre widersprechen ihnen regelmäßig (2023
//     geplant −9,8, tatsächlich +50,0). Liegt der Abschluss vor (`ist`), steht
//     seit 11/2026 SEINE Zahl in der Überschrift und in den drei Summen, der
//     Plan klein darunter (Tim: „den tatsächlichen Haushalt in der Überschrift
//     anzeigen"). „Geplant" bleibt dabei der beschlossene Plan, den auch der
//     Gegenbalken zeigt — nicht die Plan-Spalte des Abschlusses: Die führt
//     2020 den Nachtrag (−18,2 statt +6,3) und wiche damit von der Zahl ab,
//     die eine Zeile tiefer steht.
//  3. **Die Summe ist nicht das Budget.** 883,9 Mio. sind der
//     Ergebnishaushalt; die Investitionen des Finanzhaushalts fehlen darin.
//     Der Hinweis steht auf der Tafel neben der Zahl, nicht als Fußnote
//     irgendwo unten — wer nur die große Zahl liest, soll ihn mitlesen. Seit
//     08/2026 verweist er auf `/haushalt/investitionen`: Bis dahin nannte der
//     Bereich diese Zahl nirgends, der Satz endete also in einer Sackgasse.

import Link from "next/link";
import type { ReactNode } from "react";
import { Gleichhoch } from "@/components/gleichhoch";
import { Hinweis } from "@/components/haushalt/hinweis";
import { Beleg, BelegPlatz } from "@/components/haushalt/source";
import { deDatum } from "@/lib/haushalt-jahr";
import { type Abschluss, HaushaltZeile, abschlussSatz, deMio, mio, summe } from "@/lib/haushalt";
import type { Teilhaushalte } from "@/lib/haushalt-jahresvergleich";
import { cn } from "@/lib/utils";
import { useErklaerAnker } from "@/lib/erklaer-anker";

/** Eine Kopfsumme der Tafel. Exportiert, weil auch der Bereichs-Steckbrief
 *  seine drei Zahlen in dieser Type setzt (bis 24.08. standen sie dort in
 *  einer kleinen Eckkarte — „komisch klein in der Ecke", Tim). Der Ton `ein`
 *  bindet die Zahl an das Einnahmen-Segment des Gegenbalkens darunter, so wie
 *  `signal` an die Schraffur-Lücke. Die Einheit hängt an JEDER Zahl statt
 *  einmal am Ende der Reihe: Umbrechen die drei, stünde sie sonst allein in
 *  einer vierten Zeile und gehörte sichtbar zu nichts mehr. */
export function Summe({ label, value, ton, beleg, plan }: {
  label: string; value: number | null; ton?: "signal" | "ein"; beleg?: ReactNode;
  /** Der geplante Wert, klein unter dem tatsächlichen (abgeschlossene Jahre). */
  plan?: string;
}) {
  return (
    <div className="min-w-0">
      <p className={cn(
        "text-[11.5px] leading-tight",
        ton === "signal" ? "text-signal-ink" : "text-muted-foreground",
      )}>
        {label}{beleg}
      </p>
      <p className={cn(
        "mt-1.5 font-display text-[21px] font-bold leading-none tracking-tight tabular-nums sm:text-[27px]",
        ton === "signal" ? "text-signal-ink"
          : ton === "ein" ? "text-[color:var(--hh-ein-0)]"
          : "text-foreground",
      )}>
        {deMio(value)}
        {/* Unter sm steht die Einheit UNTER der Zahl: Drei Summen nebeneinander
            plus je „Mio. €" sind auf 375 px breiter als die Tafel — inline
            gesetzt kippte die Zeile aus der Karte. */}
        <span className={cn(
          "mt-1 block text-[11px] font-semibold leading-none sm:mt-0 sm:ml-1 sm:inline",
          ton === "signal" ? "text-signal-ink" : "text-muted-foreground",
        )}>
          Mio.&nbsp;€
        </span>
      </p>
      {plan && (
        <p className="mt-1.5 whitespace-nowrap text-[11.5px] leading-none text-muted-foreground tabular-nums">
          geplant {plan}
        </p>
      )}
    </div>
  );
}

/** Ein Jahr der Tafel — die Seite reicht ALLE Jahre herein, damit der Kopf
 *  so hoch ist wie der höchste (`Gleichhoch`). */
export type TafelJahr = {
  year: number;
  zeilen: HaushaltZeile[];
  /** Ist das das jüngste beschlossene Haushaltsjahr? Steuert nur die Zeitform. */
  aktuell: boolean;
  /** Der Entwurf der Verwaltung, für den es noch keinen beschlossenen Plan
   *  gibt (`council/budget_draft.py`). Dann plant nicht „Oldenburg", sondern
   *  die Verwaltung — und der Satz über die Rücklage entfällt: Wie das Minus
   *  gedeckt wird, beschließt erst der Rat. Gesagt wird das EINMAL, hier. */
  entwurf: boolean;
  /** Der Tag, an dem der Rat den Haushalt beschlossen hat, solange der
   *  beschlossene Plan noch nicht veröffentlicht ist (ISO). Die Zahlen sind
   *  dann weiter die des Entwurfs, „noch nicht beschlossen" stimmt nicht mehr. */
  beschlossenAm?: string | null;
  /** Was laut Jahresabschluss tatsächlich herauskam (`abschluss()` in
   *  lib/haushalt.ts) — dann führt das Ist, der Plan steht daneben. */
  ist: Abschluss | null;
  /** Name → Teilhaushalt, wo die Quelle ihn mitbringt (der Entwurf mit
   *  seinen neuen Namen) — der Gegenbalken ordnet darüber Bereiche im
   *  Jahresvergleich zu (`lib/haushalt-jahresvergleich.ts`). */
  thh?: Teilhaushalte | null;
};

export function Tafel({ jahre, year, kurz = false, children }: {
  jahre: TafelJahr[];
  /** Das gezeigte Jahr. */
  year: number;
  /** On a phone only what the numbers do not say already — the board then
   *  leaves room for the ways below it on the first screen
   *  (`overview-top.tsx`). From 640 px on nothing changes. */
  kurz?: boolean;
  /** Das Kern-Visual samt Umschalter (`board-chart.tsx`). */
  children?: ReactNode;
}) {
  const anker = useErklaerAnker("tafel", "Die Anzeigetafel");
  const gezeigt = jahre.find((j) => j.year === year);
  // Ohne Zahl keine Tafel — aber die Seite behält ihre Hauptüberschrift,
  // sonst fehlt ihr das h1 (axe-Wächter gegen die leere Datenbank, 11/2026).
  if (!gezeigt || mio(summe(gezeigt.zeilen)?.expenses) == null) {
    return <h1 className="sr-only">Haushalt der Stadt Oldenburg</h1>;
  }
  // Der Kopf hält die Höhe des höchsten Jahres: Sonst stünde das Kern-Visual
  // darunter in jedem Jahr woanders, und wer die Jahre durchklickt, um die
  // Balken zu vergleichen, sähe sie springen (Tim, 04.12.2026).
  return (
    <div {...anker} className="hh-tafel rounded-2xl p-4 sm:p-6">
      <Gleichhoch aktiv={year} varianten={jahre
        .filter((j) => mio(summe(j.zeilen)?.expenses) != null)
        .map((j) => ({ key: j.year, inhalt: <TafelKopf j={j} geist={j.year !== year} kurz={kurz} /> }))} />

      {children && <div className="mt-5">{children}</div>}
    </div>
  );
}

/** Kopf und Fußnote der Tafel für ein Jahr. `geist`: unsichtbarer Zwilling,
 *  der nur Höhe hält — statt Beleg-Chips stehen dort Platzhalter derselben
 *  Größe (`BelegPlatz`). */
function TafelKopf({ j, geist, kurz }: { j: TafelJahr; geist: boolean; kurz: boolean }) {
  const { year, zeilen, aktuell, entwurf, beschlossenAm, ist } = j;
  const gesamt = summe(zeilen);
  const einMio = mio(gesamt?.revenues);
  const ausMio = mio(gesamt?.expenses);
  // Saldo aus den Rohwerten runden: 812,9 − 883,9 ergäbe −71,0, tatsächlich
  // sind es −71,1 (dieselbe Falle wie in `gegenbalken.tsx`).
  const balance = gesamt?.revenues != null && gesamt?.expenses != null
    ? mio(gesamt.revenues - gesamt.expenses)
    : null;
  const fehlt = balance != null && balance < 0 ? -balance : null;
  const ueber = balance != null && balance > 0 ? balance : null;
  // Nur für ein abgeschlossenes Planjahr — für den Entwurf gibt es keins.
  const abgeschlossen = !entwurf && ist != null && balance != null ? ist : null;
  // Wechselt das Vorzeichen, trägt der Plan seins mit: „Plus 34,6, geplant −34,2".
  const planSaldo = abgeschlossen && balance != null
    ? (Math.sign(balance) !== Math.sign(abgeschlossen.result) && balance !== 0
      ? (balance < 0 ? "−" : "+") : "") + deMio(Math.abs(balance))
    : undefined;
  const beleg = (q: "plan" | "income_budget" | "jahresabschluss") =>
    geist ? <BelegPlatz /> : <Beleg q={q} />;
  // Nur der sichtbare Kopf ist die Überschrift der Seite. Der Zwilling trägt
  // dieselbe Trennregel wie h1 in globals.css — sonst umbräche er anders und
  // hielte eine falsche Höhe (gemessen: 6 px auf dem Handy).
  const Titel = geist ? "p" : "h1";
  // Steht schon in den Summen darunter: am Handy weg, wenn die Tafel kurz ist.
  const doppelt = kurz ? "hidden sm:inline" : undefined;
  const trennen = geist ? " [hyphens:auto] [hyphenate-limit-chars:14_6_5]" : "";

  return (
    <>
      {/* Neben die Überschrift passen die drei Summen erst ab rund 900 px
          Tafel: Auf dem Tablet wurde sie sonst zu einer Säule aus fünf Zeilen
          mit einem Loch daneben. */}
      <div className={kurz
        ? "flex flex-col gap-5 [@media(min-width:1200px)]:flex-row [@media(min-width:1200px)]:items-start [@media(min-width:1200px)]:justify-between [@media(min-width:1200px)]:gap-8"
        : "flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between sm:gap-8"}>
        <div className="min-w-0">
          <p className="font-mono text-[10px] font-medium uppercase tracking-[0.12em] text-primary sm:text-[10.5px]">
            {entwurf
              ? <>Haushaltsentwurf {year} · {beschlossenAm ? "Zahlen vor dem Ratsbeschluss" : "noch nicht beschlossen"}</>
              : abgeschlossen
              ? <>Stadthaushalt {year} · Jahresabschluss</>
              : <>Stadthaushalt Oldenburg {year}</>}
          </p>
          {/* 19ch war zu eng: Der Satz passt in zwei Zeilen, die Begrenzung erzwang
              aber eine dritte — und weil `hyphens: auto` auf allen Überschriften
              steht (globals.css, für Komposita auf schmalen Screens), trennte der
              Browser mitten in „Millionen", während rechts 400 px frei blieben.
              `text-balance` verteilt die Zeilen gleichmäßig, statt die letzte
              mit einem Wort stehen zu lassen. */}
          <Titel className={"mt-2.5 max-w-[30ch] text-balance font-display text-[23px] font-bold leading-[1.15] tracking-tight sm:text-[32px]" + trennen}>
            {entwurf
              ? <>Für {year} plant die Verwaltung Ausgaben von {deMio(ausMio)} Millionen&nbsp;Euro.</>
              : abgeschlossen
              ? <>{year} gab Oldenburg {deMio(abgeschlossen.expenses)} Millionen&nbsp;Euro aus.</>
              : aktuell
              ? <>Oldenburg plant Ausgaben von {deMio(ausMio)} Millionen&nbsp;Euro.</>
              : <>Für {year} plante Oldenburg Ausgaben von {deMio(ausMio)} Millionen&nbsp;Euro.</>}
          </Titel>
          {abgeschlossen && balance != null && (
            <p className="mt-3 max-w-[52ch] text-[13.5px] leading-relaxed text-muted-foreground sm:text-[15px]">
              {abschlussSatz(balance, abgeschlossen.result)}
            </p>
          )}
          {!abgeschlossen && fehlt != null && (
            <p className="mt-3 max-w-[52ch] text-[13.5px] leading-relaxed text-muted-foreground sm:text-[15px]">
              <span className={doppelt}>
                Den geplanten Einnahmen fehlen {deMio(fehlt)} Millionen Euro, um diese
                Ausgaben vollständig zu decken.{" "}
              </span>
              {entwurf
                ? beschlossenAm
                  ? `Der Rat hat den Haushalt am ${deDatum(beschlossenAm)} beschlossen. Hier stehen noch die Zahlen des Entwurfs.`
                  : "Der Rat berät den Entwurf und kann ihn noch ändern."
                : "Im Haushaltsplan wird dieses Minus durch die Rücklage ausgeglichen."}
            </p>
          )}
          {!abgeschlossen && ueber != null && (
            <p className="mt-3 max-w-[52ch] text-[13.5px] leading-relaxed text-muted-foreground sm:text-[15px]">
              <span className={doppelt}>
                {aktuell ? "Geplant sind" : "Geplant waren"} {deMio(ueber)} Millionen Euro mehr
                Einnahmen als Ausgaben.{" "}
              </span>
              Was am Jahresende wirklich herauskam, steht
              erst im Jahresabschluss.
            </p>
          )}
        </div>

        {abgeschlossen ? (
          <div className="flex flex-none gap-6 sm:gap-7 sm:pt-1">
            <Summe label="Einnahmen" value={abgeschlossen.revenues} plan={deMio(einMio)} />
            <Summe label="Ausgaben" value={abgeschlossen.expenses} plan={deMio(ausMio)} />
            <Summe label={abgeschlossen.result < 0 ? "Minus" : "Plus"}
              value={Math.abs(abgeschlossen.result)}
              ton={abgeschlossen.result < 0 ? "signal" : undefined} plan={planSaldo} />
          </div>
        ) : (
        <div className="flex flex-none gap-6 sm:gap-7 sm:pt-1">
          <Summe label="geplante Einnahmen" value={einMio} />
          <Summe label="geplante Ausgaben" value={ausMio} />
          {fehlt != null
            ? <Summe label="geplantes Minus" value={fehlt} ton="signal" />
            : ueber != null
              ? <Summe label="geplantes Plus" value={ueber} />
              : null}
        </div>
        )}
      </div>

      {/* Steht bei der Zahl, nicht in einer Fußnote: Wer „883,9 Millionen"
          liest, hält das sonst für das ganze Budget der Stadt. Sichtbar bleibt
          seit 12/2026 nur der Kern („ohne Investitionen"); die Erklärung
          steht hinter dem ⓘ (Tim: Hinweise „hinter Tooltips verstecken, damit
          sie nicht dauerhaft so viel Platz einnehmen"). */}
      <p className="mt-3.5 max-w-[86ch] text-[11.5px] leading-relaxed text-muted-foreground">
        <span className={doppelt}>Gezeigt wird der{" "}</span>
        <strong className="font-semibold text-foreground/90">Ergebnishaushalt</strong>
        {beleg(entwurf ? "income_budget" : "plan")}
        {abgeschlossen && <>, tatsächlich laut Jahresabschluss{beleg("jahresabschluss")}</>}
        ,{" "}
        {/* Das ⓘ bleibt am letzten Wort, statt allein in die nächste Zeile zu rutschen. */}
        <span className="whitespace-nowrap">
        ohne Investitionen.
        <Hinweis titel="Was der Ergebnishaushalt zeigt">
          Der Ergebnishaushalt umfasst die laufenden Erträge und Aufwendungen eines
          Jahres, einschließlich Abschreibungen. Investitionen wie Neubauten, Fahrzeuge
          oder Grundstücke stehen im Finanzhaushalt und damit{" "}
          <Link href="/haushalt/investitionen" className="textlink">auf einer eigenen Seite</Link>.
          Die Zahl oben bildet deshalb nicht den gesamten Haushalt ab.
        </Hinweis>
        </span>
      </p>

    </>
  );
}
