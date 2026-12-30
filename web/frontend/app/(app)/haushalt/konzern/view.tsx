"use client";

// /haushalt/konzern — die ganze Stadt: Summe, Gesellschaften, Pläne, Gebühren.
//
// Fünfte und letzte Zusammenlegung (Tims Weg A, 21.08.2026; 19 → 11). VIER
// Seiten beantworteten dieselbe Frage — „Ist der Haushalt die ganze Stadt?" —
// und zwar in einer Kette, die man nur ganz versteht:
//
//   1. die SUMME       (Gesamtabschluss: Kernverwaltung plus alle Betriebe)
//   2. die BETEILIGTEN (jede Gesellschaft mit Auftrag und Aufsicht)
//   3. ihre PLÄNE      (was die Eigenbetriebe sich fürs Jahr vornehmen)
//   4. die FOLGE       (was davon als Gebühr bei den Leuten ankommt)
//
// Wer bei 4 anfängt, liest eine Zahl ohne Herkunft; wer bei 1 aufhört, weiß
// nicht, wer dahintersteckt. Als vier Schritte im Wegweiser standen sie
// nebeneinander wie vier Angebote.
//
// EIN DATENAUFRUF FÜR ZWEI ABSCHNITTE. Betriebe und Gebühren brauchen beide
// `provenance`, und `useFetch` hat keinen Zwischenspeicher — zwei Abschnitte mit
// eigenem Aufruf wären zwei Requests auf fast dieselbe Adresse. Die Seite holt
// deshalb `business_plans`, `fees`, `fee_rates` und `provenance`
// zusammen und reicht
// sie durch. Sie braucht die Wirtschaftsplan-Zeilen ohnehin selbst: Aus ihnen
// entsteht `jeDokument`, die Nummerierung der einzelnen Pläne.

import { useMemo } from "react";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { useFetch } from "@/lib/use-fetch";
import { HaushaltAuswahl, haushaltUrl, herkunftVon } from "@/lib/haushalt";
import type { QuellenSchluessel } from "@/lib/haushalt-quellen";
import { Quellenkontext, Quellenverzeichnis } from "@/components/haushalt/source";
import { Abschnitte, ANKER_KLASSE } from "@/components/haushalt/abschnitte";
import { SchrittKicker, SchrittWeiter } from "@/components/haushalt/schritt-weiter";
import { SchrittPfad } from "@/components/haushalt/schritt-pfad";
import { Seitenbuehne, SeitenbuehneLaedt, ZaehlZahl } from "@/components/haushalt/seitenbuehne";
import { KONZERN_URL, KonzernAbschnitt, konzernBestand } from "@/components/haushalt/section-konzern";
import {
  BETEILIGUNGEN_URL, GesellschaftenAbschnitt, gesellschaftenBestand,
} from "@/components/haushalt/section-gesellschaften";
import type { KonzernDaten } from "@/lib/haushalt-konzern";
import type { BeteiligungsDaten } from "@/lib/haushalt-beteiligungen";
import { BetriebeAbschnitt } from "@/components/haushalt/section-betriebe";
import { GebuehrenAbschnitt } from "@/components/haushalt/section-fees";

const FELDER = ["business_plans", "enterprise_accounts", "fees", "fee_rates", "provenance"] as const;

/** Ausgeschrieben, nicht zusammengesetzt: `tests/test_quellen_dokumente.py`
 *  liest die Literale dieser Liste. Reihenfolge = Nummerierung der Chips, also
 *  die Reihenfolge der Abschnitte. */
const QUELLEN: QuellenSchluessel[] = [
  "gesamtabschluss", "beteiligungsbericht", "company_accounts", "wirtschaftsplan",
  "enterprise_accounts", "fees",
];

const MARKEN = [
  { id: "summe", title: "Die ganze Stadt" },
  { id: "gesellschaften", title: "Wer dahintersteckt" },
  { id: "betriebe", title: "Was sie planen" },
  { id: "fees", title: "Was du zahlst" },
];

function KonzernSeiteInner() {
  const { data, loading, error, refetch } = useFetch<HaushaltAuswahl<typeof FELDER[number]>>(
    haushaltUrl(FELDER));
  // Die Zahlen der Bühne rechnet die Seite mit den Funktionen der Abschnitte
  // aus denselben Antworten, die unten Anteilsbalken und Gesellschafts-Liste
  // tragen (geteilt: kein zweiter Abruf, keine zweite Wahrheit). So steht die
  // Bühne schon im Server-HTML.
  // `undefined` = lädt, `null` = entschieden nichts — dann keine Bühne.
  const konzern = useFetch<KonzernDaten>(KONZERN_URL, { shared: true });
  const beteiligungen = useFetch<BeteiligungsDaten>(BETEILIGUNGEN_URL, { shared: true });
  const kern = konzern.loading ? undefined : konzernBestand(konzern.data);
  const bericht = beteiligungen.loading ? undefined : gesellschaftenBestand(beteiligungen.data);

  // Die Adressen der Pläne, die die Betriebs-Karten zeigen — aus den KARTEN,
  // nicht aus dem Jahrgang: Den Stadthafen gibt es seit 2020 nicht mehr, die
  // Stadion-Planung endete 2024. Ihre Papiere stehen in keiner Jahrgangsliste
  // von 2026, ihre Karten aber sehr wohl auf der Seite.
  const jeDokument = useMemo(() => {
    const zeilen = data?.business_plans ?? [];
    const jeBetrieb = new Map<string, typeof zeilen>();
    for (const z of zeilen) jeBetrieb.set(z.enterprise, [...(jeBetrieb.get(z.enterprise) ?? []), z]);
    const gruppen = [...jeBetrieb.values()]
      .sort((a, b) => Math.abs(b.at(-1)?.result ?? 0) - Math.abs(a.at(-1)?.result ?? 0));
    const urls = gruppen
      .map((g) => [...g].sort((a, b) => a.year - b.year).at(-1))
      .map((z) => (z ? herkunftVon(data, z.herkunft_id)?.url : undefined))
      .filter((u): u is string => !!u);
    return urls.length ? { wirtschaftsplan: urls } : {};
  }, [data]);

  return (
    <Quellenkontext keys={QUELLEN} jeDokument={jeDokument}>
      <div className="flex flex-col gap-4">
        <div className="flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
          <Link href="/haushalt" className="hover:text-foreground">Haushalt</Link>
          <ChevronRight className="h-3 w-3" />
          <span className="font-semibold text-foreground">Städtische Unternehmen</span>
        </div>

        <div className="flex items-start justify-between gap-5">
          <div className="min-w-0 flex-1">
            <SchrittKicker href="/haushalt/konzern" />
            <h1 className="mt-1 font-display text-2xl font-bold tracking-tight sm:text-[27px]">
              Städtische Unternehmen
            </h1>
          </div>
          <SchrittPfad href="/haushalt/konzern" />
        </div>

        {/* Die Bühne (H5-02/H5-09). Minibild: der Anteilsbalken Kernhaushalt
            gegen den Rest des Konzerns — klickt zur gemeinsamen Rechnung. */}
        {kern ? (
          <Seitenbuehne
            kicker={`Gesamtabschluss · Konzern Oldenburg · ${kern.year}`}
            zahl={<>Der Kernhaushalt ist <span className="whitespace-nowrap"><ZaehlZahl value={kern.anteil * 100} />&#8239;%</span> der Stadt</>}
            sub={bericht
              ? `${bericht.gesellschaften} Betriebe und Gesellschaften · ${bericht.indicators} Kennzahlen aus den Jahren ${bericht.von}–${bericht.bis}`
              : "gemessen an den Erträgen des jüngsten Gesamtabschlusses"}
            minibild={{
              href: "#summe",
              label: "Anteilsbalken: Kernhaushalt und Rest — klickt zur Summe",
              skizze: (() => {
                const percent = Math.round(kern.anteil * 100);
                return (
                  <>
                    <span className="flex h-[22px] overflow-hidden rounded-[6px]">
                      <span style={{ width: `${percent}%`, background: "var(--sb-voll)" }} />
                      <span className="flex-1" style={{ background: "var(--sb-blass)" }} />
                    </span>
                    <span className="flex justify-between text-[9.5px] text-muted-foreground">
                      <span>Kernhaushalt {percent}&#8239;%</span>
                      <span>daneben {100 - percent}&#8239;%</span>
                    </span>
                  </>
                );
              })(),
            }}
          />
        ) : kern === undefined ? (
          <SeitenbuehneLaedt kicker="Gesamtabschluss · Konzern Oldenburg" />
        ) : null}

        {/* Einstiegstext unter der Bühne, kleiner (Tim, 26.08.). */}
        <p className="max-w-[76ch] text-[13px] leading-relaxed text-foreground/85">
          Der Kernhaushalt bildet vor allem die Stadtverwaltung ab. Klinikum,
          Busse, Bäder und die städtische Gebäudewirtschaft führen eigene Bücher. Diese
          Seite zeigt zunächst den zusammengefassten Konzernabschluss, anschließend die
          einzelnen Betriebe und Gesellschaften, ihre Wirtschaftspläne und die daraus
          berechneten Gebühren.
        </p>

        <Abschnitte marken={MARKEN} />

        <section id="summe" className={ANKER_KLASSE}>
          <KonzernAbschnitt />
        </section>

        <section id="gesellschaften" className={`${ANKER_KLASSE} border-t border-border pt-4`}>
          <GesellschaftenAbschnitt />
        </section>

        <section id="betriebe" className={`${ANKER_KLASSE} border-t border-border pt-4`}>
          <BetriebeAbschnitt data={data} loading={loading} error={error} refetch={refetch} />
        </section>

        <section id="fees" className={`${ANKER_KLASSE} border-t border-border pt-4`}>
          <GebuehrenAbschnitt data={data} loading={loading} error={error} refetch={refetch} />
        </section>

        <SchrittWeiter href="/haushalt/konzern" />

        <Quellenverzeichnis keys={QUELLEN} />
      </div>
    </Quellenkontext>
  );
}

/** Without a Suspense boundary since 12/2026: the page renders on the
 *  server for guests (components/haushalt/server-seite.tsx), and a boundary
 *  this size reaches a crawler as a hidden block (components/page-frame.tsx).
 *  `useSearchParams` needs none here — the route is dynamic (the server page
 *  reads the session cookie), so nothing is prerendered. */
export default function KonzernSeite() {
  return <KonzernSeiteInner />;
}
