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
import { Beleg } from "@/components/haushalt/source";
import { type Abschluss, HaushaltZeile, abschlussSatz, deMio, mio, summe } from "@/lib/haushalt";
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
        "text-[11.5px] leading-none",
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

export function Tafel({ zeilen, year, aktuell, entwurf = false, ist = null, aktion, children }: {
  zeilen: HaushaltZeile[];
  year: number;
  /** Ist das das jüngste Haushaltsjahr? Steuert nur die Zeitform. */
  aktuell: boolean;
  /** Der Entwurf der Verwaltung, für den es noch keinen beschlossenen Plan
   *  gibt (`council/budget_draft.py`). Dann plant nicht „Oldenburg", sondern
   *  die Verwaltung — und der Satz über die Rücklage entfällt: Wie das Minus
   *  gedeckt wird, beschließt erst der Rat. Gesagt wird das EINMAL, hier. */
  entwurf?: boolean;
  /** Was laut Jahresabschluss tatsächlich herauskam (`abschluss()` in
   *  lib/haushalt.ts) — dann führt das Ist, der Plan steht daneben. */
  ist?: Abschluss | null;
  /** Umschalter o. Ä., sitzt im Fuß der Tafel. */
  aktion?: ReactNode;
  /** Das Kern-Visual (Gegenbalken bzw. 100-Euro-Ansicht). */
  children?: ReactNode;
}) {
  const anker = useErklaerAnker("tafel", "Die Anzeigetafel");
  const gesamt = summe(zeilen);
  const einMio = mio(gesamt?.revenues);
  const ausMio = mio(gesamt?.expenses);
  // Saldo aus den Rohwerten runden: 812,9 − 883,9 ergäbe −71,0, tatsächlich
  // sind es −71,1 (dieselbe Falle wie in `gegenbalken.tsx`).
  const balance = gesamt?.revenues != null && gesamt?.expenses != null
    ? mio(gesamt.revenues - gesamt.expenses)
    : null;
  // Ohne Zahl keine Tafel — aber die Seite behält ihre Hauptüberschrift,
  // sonst fehlt ihr das h1 (axe-Wächter gegen die leere Datenbank, 11/2026).
  if (ausMio == null) return <h1 className="sr-only">Haushalt der Stadt Oldenburg</h1>;

  const fehlt = balance != null && balance < 0 ? -balance : null;
  const ueber = balance != null && balance > 0 ? balance : null;
  // Nur für ein abgeschlossenes Planjahr — für den Entwurf gibt es keins.
  const abgeschlossen = !entwurf && ist != null && balance != null ? ist : null;
  // Wechselt das Vorzeichen, trägt der Plan seins mit: „Plus 34,6, geplant −34,2".
  const planSaldo = abgeschlossen && balance != null
    ? (Math.sign(balance) !== Math.sign(abgeschlossen.result) && balance !== 0
      ? (balance < 0 ? "−" : "+") : "") + deMio(Math.abs(balance))
    : undefined;

  return (
    <div {...anker} className="hh-tafel rounded-2xl p-4 sm:p-6">
      <div className="flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between sm:gap-8">
        <div className="min-w-0">
          <p className="font-mono text-[10px] font-medium uppercase tracking-[0.12em] text-primary sm:text-[10.5px]">
            {entwurf
              ? <>Haushaltsentwurf {year} · noch nicht beschlossen</>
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
          <h1 className="mt-2.5 max-w-[30ch] text-balance font-display text-[23px] font-bold leading-[1.15] tracking-tight sm:text-[32px]">
            {entwurf
              ? <>Für {year} plant die Verwaltung Ausgaben von {deMio(ausMio)} Millionen&nbsp;Euro.</>
              : abgeschlossen
              ? <>{year} gab Oldenburg {deMio(abgeschlossen.expenses)} Millionen&nbsp;Euro aus.</>
              : aktuell
              ? <>Oldenburg plant Ausgaben von {deMio(ausMio)} Millionen&nbsp;Euro.</>
              : <>Für {year} plante Oldenburg Ausgaben von {deMio(ausMio)} Millionen&nbsp;Euro.</>}
          </h1>
          {abgeschlossen && balance != null && (
            <p className="mt-3 max-w-[52ch] text-[13.5px] leading-relaxed text-muted-foreground sm:text-[15px]">
              {abschlussSatz(balance, abgeschlossen.result)}
            </p>
          )}
          {!abgeschlossen && fehlt != null && (
            <p className="mt-3 max-w-[52ch] text-[13.5px] leading-relaxed text-muted-foreground sm:text-[15px]">
              Den geplanten Einnahmen fehlen {deMio(fehlt)} Millionen Euro, um diese
              Ausgaben vollständig zu decken.{" "}
              {entwurf
                ? "Der Rat berät den Entwurf und kann ihn noch ändern."
                : "Im Haushaltsplan wird dieses Minus durch die Rücklage ausgeglichen."}
            </p>
          )}
          {!abgeschlossen && ueber != null && (
            <p className="mt-3 max-w-[52ch] text-[13.5px] leading-relaxed text-muted-foreground sm:text-[15px]">
              {aktuell ? "Geplant sind" : "Geplant waren"} {deMio(ueber)} Millionen Euro mehr
              Einnahmen als Ausgaben. Was am Jahresende wirklich herauskam, steht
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
          liest, hält das sonst für das ganze Budget der Stadt. */}
      <p className="mt-3.5 max-w-[86ch] text-[11.5px] leading-relaxed text-muted-foreground">
        Gezeigt wird der{" "}
        <strong className="font-semibold text-foreground/90">Ergebnishaushalt</strong>
        <Beleg q={entwurf ? "income_budget" : "plan"} />
        {abgeschlossen && <>, tatsächlich laut Jahresabschluss<Beleg q="jahresabschluss" /></>}
        : die laufenden Erträge und Aufwendungen eines Jahres,
        einschließlich Abschreibungen. Investitionen wie Neubauten, Fahrzeuge oder
        Grundstücke stehen im Finanzhaushalt und damit{" "}
        <Link href="/haushalt/investitionen" className="textlink">
          auf einer eigenen Seite
        </Link>
        . Die Zahl oben bildet deshalb nicht den gesamten Haushalt ab.
      </p>

      {children && <div className="mt-5">{children}</div>}

      {aktion && (
        <div className="mt-5 flex justify-end border-t border-border pt-4">{aktion}</div>
      )}
    </div>
  );
}
