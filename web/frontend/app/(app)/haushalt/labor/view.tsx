"use client";

// /haushalt/labor — das Haushalts-Labor (Design H-19). Zum Ausprobieren,
// nicht zum Beschließen.
//
// Vom 21. bis 24.08.2026 war das Labor der dritte Abschnitt von
// /haushalt/mitreden (#698). Es ist wieder eine eigene Seite — Tims
// Entscheidung vom 24.08.: Das Labor soll deutlich mehr Stellschrauben
// bekommen, und ein wachsendes Werkzeug braucht eine eigene Adresse statt
// eines Abschnitts am Fuß einer langen Seite. Der Befund hinter #698 —
// niemand außer dem Wegweiser verlinkte hierher — ist dabei nicht zurück:
// Die Mitreden-Seite, der Steuer-Steckbrief und die Weiter-Navigation
// führen jetzt alle hierher.
//
// Diese Datei holt nur die Daten; die Regeln, nach denen das Labor rechnet
// und was es bewusst NICHT rechnet, stehen bei der Komponente
// (components/haushalt/labor.tsx). Vier Aufrufe, drei davon unkritisch:
// Der Haushalt trägt die Rechnung — Städtevergleich (Städte-Leiter und die
// belegte Grundsteuer-Aufteilung), Investitionsprogramm und Schuldenreihe
// sind Zugaben, ohne die das Labor mit weniger Bausteinen weiterläuft.

import { AbrufFehler } from "@/components/abruf-fehler";
import { AbschnittLaedt, gescheitert } from "@/components/haushalt/abschnitt-laedt";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { useFetch } from "@/lib/use-fetch";
import { HaushaltAuswahl, haushaltUrl, ProdukteAntwort, jahreSortiert } from "@/lib/haushalt";
import type { QuellenSchluessel } from "@/lib/haushalt-quellen";
import type { VergleichDaten } from "@/lib/haushalt-vergleich";
import type { ProgrammDaten } from "@/lib/haushalt-investitionsprogramm";
import { planjahrErgebnisse } from "@/lib/haushalt-labor";
import type { SchuldenDaten } from "@/lib/haushalt-schulden";
import { Quellenkontext, Quellenverzeichnis } from "@/components/haushalt/source";
import { SchrittKicker, SchrittWeiter } from "@/components/haushalt/schritt-weiter";
import { SchrittPfad } from "@/components/haushalt/schritt-pfad";
import { LottiErklaert } from "@/components/haushalt/lotti-erklaert";
import { Labor } from "@/components/haushalt/labor";
import { VerfahrensWegKarte } from "@/components/haushalt/verfahrens-weg";
import type { AenderungslistenDaten } from "@/lib/haushalt-aenderungslisten";

/** Was diese Seite rendert — und damit alles, was sie holt.
 *  Feldliste und Typ kommen aus derselben Zeile: Ein Zugriff auf ein
 *  nicht angefordertes Feld ist ein Fehler beim Bauen, kein leerer Block. */
// `tax_rates` und `reserves` kommen aus echten Reihen statt Konstanten;
// `income_budget`, `fees` und `budget_bylaw` seit dem
// Werkbank-Umbau (Labor 2.0): Rücklagen-Pfad,
// gesperrte Gebühren-Schraube und der Kredit-Kasten der dritten Werkbank.
const FELDER = ["years", "product_years", "taxes", "tax_capacity", "population",
                "income_statement", "tax_rates", "income_budget",
                "fees", "budget_bylaw", "reserves"] as const;

/** Reihenfolge = Nummerierung der Beleg-Chips, deshalb nach Leserichtung:
 *  Plan (die Zahl, gegen die gerechnet wird), die Regler der ersten Werkbank
 *  (Steuern, Hebesätze, LSN-Aufteilung, Gebühren), die Ausgaben-Werkbank
 *  (Teilhaushalt), die dritte Werkbank (Programm, Satzung, Schulden), dann
 *  die Ergebnis-Spalte (Steuerkraft-Spanne, Rücklage, Planjahre) und der
 *  Anker unten (Jahresabschluss). */
const QUELLEN: QuellenSchluessel[] = [
  "plan", "taxes", "tax_rates", "lsn_realsteuern", "fees",
  "teilhaushalt", "investitionsprogramm", "budget_bylaw", "schulden",
  "tax_capacity", "reserves", "income_budget", "jahresabschluss",
  // Zuletzt, weil zuunterst: die Änderungslisten unter dem Labor — der
  // Maßstab aus dem echten Verfahren (VerfahrensWegKarte).
  "aenderungsliste",
];

export default function LaborPage() {
  // Das Labor rechnet ausschließlich mit der Kernverwaltung; die
  // Teilhaushalts-Ebene der Ergebnisrechnung braucht es nicht.
  const { data, loading, error, refetch } = useFetch<HaushaltAuswahl<typeof FELDER[number]>>(haushaltUrl(FELDER, "keine"));
  // Die Produktebene liegt nur für abgeschlossene Jahre vor — wir nehmen das
  // jüngste. Fehlt sie ganz, läuft das Labor ohne Vergleichsgrößen weiter.
  // Ohne `year` liefert der Endpunkt genau dieses Jahr, der Abruf wartet also
  // nicht auf die Übersicht (s. /haushalt/pflicht).
  const produktJahr = data?.product_years?.at(-1) ?? null;
  const { data: latestProducts } = useFetch<ProdukteAntwort>("/council/budget/products");
  const produkte = latestProducts && latestProducts.year === produktJahr ? latestProducts : null;
  // Die drei Zugaben — jede Komponente kommt mit `null` zurecht und lässt
  // ihren Baustein dann weg, statt mit halben Daten zu rechnen.
  const { data: vergleich } = useFetch<VergleichDaten>("/council/budget/comparison");
  // Nur der jüngste Jahrgang des Programms: Die Invest-Werkbank zeigt und
  // rechnet allein mit ihm (`programm.years.at(-1)`), alle acht wären 1.057
  // statt 161 KB.
  const { data: programm } = useFetch<ProgrammDaten>(
    "/council/budget/investment-programme?year=latest");
  const { data: schulden } = useFetch<SchuldenDaten>("/council/budget/debt");
  // Der Maßstab unter dem Labor: was das echte Verfahren bewegt hat.
  // Vierte Zugabe — fehlt sie, entfällt die Karte, das Labor rechnet weiter.
  // Nur die Summen — `verfahrensWeg` liest keine Positionszeilen (56 statt 554 KB).
  const { data: listen } = useFetch<AenderungslistenDaten>(
    "/council/budget/amendment-lists?fields=totals");

  if (gescheitert(data, error)) return <AbrufFehler error={error} onRetry={refetch} />;
  if (loading || !data) {
    return <AbschnittLaedt>Labor wird geladen …</AbschnittLaedt>;
  }

  return (
    // The draft's figures are a year ahead of the plan the lab calculates with.
    <Quellenkontext keys={QUELLEN} year={jahreSortiert(data).at(-1) ?? null}
      ausgaben={{
        teilhaushalt: produktJahr,
        investitionsprogramm: programm?.years.at(-1),
        income_budget: planjahrErgebnisse(data.income_budget)?.planJahrgang,
      }}>
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
        <Link href="/haushalt" className="hover:text-foreground">Haushalt</Link>
        <ChevronRight className="h-3 w-3" />
        <span className="font-semibold text-foreground">Haushalt selbst durchrechnen</span>
      </div>

      <div className="flex items-start justify-between gap-5">
        <div className="min-w-0 flex-1">
          <SchrittKicker href="/haushalt/labor" />
          <h1 className="mt-1 font-display text-2xl font-bold tracking-tight sm:text-[25px]">Haushalt selbst durchrechnen</h1>
          <p className="mt-2 max-w-[68ch] text-sm leading-relaxed text-foreground/90">
            Was würde sich ändern, wenn der Rat Einnahmen, freiwillige Ausgaben oder
            Investitionen anpasst? Drei Werkbänke rechnen mögliche Auswirkungen vor.
            Die Ergebnisse dienen zum Verstehen: Sie sind weder eine Prognose noch ein
            politischer Vorschlag oder Beschluss.
          </p>
        </div>
        {/* Bewusst OHNE Bühne (H5-09): Das Labor ist Werkzeug, keine
              Lektüre — sein Kopf ist der eigene Regler-Stand. Eine
              Lese-Kennzahl würde hier etwas behaupten, das man gleich selbst
              verändert. Der Schritt-Pfad bleibt: Das Labor ist der letzte
              Schritt des Wegs. */}
          <SchrittPfad href="/haushalt/labor" />
      </div>

      <Labor
        daten={data}
        produkte={produkte?.products ?? []} produktJahr={produktJahr}
        vergleich={vergleich ?? null}
        programm={programm ?? null}
        schulden={schulden ?? null}
      />

      {/* Der Maßstab steht VOR dem Lotti-Kasten: erst die Größenordnung aus
          dem echten Verfahren, dann der Hinweis, dass das Labor keine
          Beschlüsse fasst. Zusammen beantworten sie „wie ernst ist das
          hier?" von beiden Seiten. */}
      <VerfahrensWegKarte daten={listen ?? null} budget_year={jahreSortiert(data).at(-1) ?? null} />

      <LottiErklaert
        title="Warum das kein Sparvorschlag ist"
        text="Dieses Labor rechnet mit ganzen Bereichen und vereinfachten Annahmen. Der echte Haushalt wird dagegen Position für Position geplant, in den Ausschüssen beraten und vom Rat beschlossen. Die Ergebnisse des Labors zeigen Größenordnungen; sie sind keine Prognose und kein Haushaltsentwurf."
      />

      <SchrittWeiter href="/haushalt/labor" />

      <Quellenverzeichnis keys={QUELLEN} />
    </div>
    </Quellenkontext>
  );
}
