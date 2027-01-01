"use client";

// /haushalt/pruefung — „Die Gegenprobe" in ihrer zweiten Hälfte: geprüft und
// zusammengefasst.
//
// Zweite von fünf Zusammenlegungen (Tims Weg A, 21.08.2026). Bis dahin waren
// das zwei Schritte: „Die Prüfung" (was das Rechnungsprüfungsamt fand) und
// „Die dreizehn Zahlen" (womit die Stadt ihren eigenen Abschluss zusammenfasst).
// Sie beantworten dieselbe Frage aus zwei Richtungen — von außen geprüft, von
// innen zusammengefasst —, und nebeneinander sind sie mehr wert als
// hintereinander: Die Kennzahlen sagen, wie die Stadt dasteht, die
// Feststellungen, wie verlässlich diese Auskunft ist.
//
// Der Rahmen liegt hier, der Inhalt in den beiden `section-*.tsx` (die
// Begründung steht im Kopf von `section-termine.tsx`).

import Link from "next/link";
import { ChevronRight } from "lucide-react";
import type { QuellenSchluessel } from "@/lib/haushalt-quellen";
import { Quellenkontext, Quellenverzeichnis } from "@/components/haushalt/source";
import { Abschnitte, ANKER_KLASSE } from "@/components/haushalt/abschnitte";
import { SchrittKicker, SchrittWeiter } from "@/components/haushalt/schritt-weiter";
import { SchrittPfad } from "@/components/haushalt/schritt-pfad";
import { Seitenbuehne, SeitenbuehneLaedt, ZaehlZahl } from "@/components/haushalt/seitenbuehne";
import { PRUEFBERICHT_URL, PruefungAbschnitt, pruefungBestand } from "@/components/haushalt/section-pruefung";
import { useFetch } from "@/lib/use-fetch";
import type { PruefberichtDaten } from "@/lib/haushalt-pruefung";
import { KennzahlenAbschnitt } from "@/components/haushalt/section-indicators";

/** Ausgeschrieben, nicht zusammengesetzt: `tests/test_quellen_dokumente.py`
 *  liest die Literale dieser Liste, um stumme Beleg-Chips zu finden. */
const QUELLEN: QuellenSchluessel[] = ["pruefbericht", "indicators", "bilanz"];

const MARKEN = [
  { id: "feststellungen", title: "Was geprüft wurde" },
  { id: "indicators", title: "Die dreizehn Zahlen" },
];

function PruefungInner() {
  // Die Zahlen der Bühne: dieselbe Antwort, die unten die KettenMatrix trägt,
  // mit der Funktion des Abschnitts gerechnet — so schon im Server-HTML.
  const bericht = useFetch<PruefberichtDaten>(PRUEFBERICHT_URL, { shared: true });
  const balance = bericht.loading ? undefined : pruefungBestand(bericht.data);
  return (
    // KEIN `year` am Kontext. Die beiden Abschnitte führen verschiedene
    // Jahrgänge — der Prüfbericht den gewählten (`?year=`), die Kennzahlen den
    // jüngsten Rechenschaftsbericht. Ein gemeinsamer Wert wäre für einen von
    // beiden der falsche; ohne ihn nimmt jeder Beleg das jüngste Dokument
    // seiner Quelle und schreibt den Jahrgang an.
    <Quellenkontext keys={QUELLEN}>
      <div className="flex flex-col gap-4">
        <div className="flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
          <Link href="/haushalt" className="hover:text-foreground">Haushalt</Link>
          <ChevronRight className="h-3 w-3" />
          <span className="font-semibold text-foreground">Rechnungsprüfung und Kennzahlen</span>
        </div>

        <div className="flex items-start justify-between gap-5">
          <div className="min-w-0 flex-1">
            <SchrittKicker href="/haushalt/pruefung" />
            <h1 className="mt-1 font-display text-2xl font-bold tracking-tight sm:text-[27px]">
              Rechnungsprüfung und Kennzahlen
            </h1>
          </div>
          <SchrittPfad href="/haushalt/pruefung" />
        </div>

        {/* Die Bühne (H5-02/H5-09). Die fehlenden Jahrgänge stehen im Kopf,
            nicht in der Fußnote: als Signal-Zeile und als gestrichelter
            Leerplatz im Minibild (LückenFeld-Regel). */}
        {balance ? (
          <Seitenbuehne
            kicker={`Rechnungsprüfung ${Math.min(...balance.jeJahr.map((j) => j.year))}–${Math.max(...balance.jeJahr.map((j) => j.year))}`}
            zahl={<><ZaehlZahl value={balance.gesamt} /> Feststellungen
              aus {balance.jeJahr.length} Jahren</>}
            sub={balance.ohneBericht.length > 0 ? (
              <span className="font-semibold text-[color:hsl(var(--signal))]">
                {balance.ohneBericht.join(" und ")} {balance.ohneBericht.length > 1 ? "fehlen" : "fehlt"} ersatzlos —
                geprüft wurde, der Schlussbericht ist nicht lesbar veröffentlicht
              </span>
            ) : "erstmalige und wiederholte Beanstandungen, Hinweise und Klarstellungen"}
            minibild={{
              href: "#feststellungen",
              label: "Feststellungen je Jahrgang · gestrichelt = Bericht fehlt — klickt zur Matrix",
              skizze: (() => {
                const max = Math.max(...balance.jeJahr.map((j) => j.count), 1);
                const saeulen = [
                  ...balance.jeJahr.map((j) => ({ year: j.year, count: j.count as number | null })),
                  ...balance.ohneBericht.map((j) => ({ year: j, count: null })),
                ].sort((a, b) => a.year - b.year);
                return (
                  <span className="flex items-end gap-1" style={{ height: 44 }}>
                    {saeulen.map((sl) => sl.count != null ? (
                      <span key={sl.year} className="w-5 rounded-[3px]" style={{
                        height: `${Math.max((sl.count / max) * 100, 8)}%`,
                        background: "var(--sb-voll)",
                      }} />
                    ) : (
                      <span key={sl.year} className="w-5 rounded-[3px]" style={{
                        height: "68%",
                        border: "1.5px dashed hsl(var(--signal))",
                      }} />
                    ))}
                  </span>
                );
              })(),
            }}
          />
        ) : balance === undefined ? (
          <SeitenbuehneLaedt kicker="Rechnungsprüfung" />
        ) : null}

        {/* Einstiegstext unter der Bühne, kleiner (Tim, 26.08.). */}
        <p className="max-w-[76ch] text-[13px] leading-relaxed text-foreground/85">
          Das Rechnungsprüfungsamt prüft jeden Jahresabschluss unabhängig von der
          Verwaltungsspitze und berichtet dem Rat. Zusätzlich fasst die Stadt ihren
          Abschluss in dreizehn Kennzahlen zusammen. Die Kennzahlen beschreiben die
          finanzielle Lage; die Prüfberichte zeigen, wie belastbar die zugrunde liegenden
          Angaben sind.
        </p>

        <Abschnitte marken={MARKEN} />

        <section id="feststellungen" className={ANKER_KLASSE}>
          <PruefungAbschnitt />
        </section>

        <section id="indicators" className={`${ANKER_KLASSE} border-t border-border pt-4`}>
          <KennzahlenAbschnitt />
        </section>

        <SchrittWeiter href="/haushalt/pruefung" />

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
export default function PruefungPage() {
  return <PruefungInner />;
}
