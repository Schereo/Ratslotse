"use client";

// /haushalt/produkte — vom Teilhaushalt zur einzelnen Aufgabe.
//
// Vierte von fünf Zusammenlegungen (Tims Weg A, 21.08.2026). „Was steckt
// hinter den Namen?" und „Was kostet eigentlich …?" waren zwei Schritte, gehen
// aber denselben Baum hinunter: erst die zehn Teilhaushalte im Klartext, dann
// die einzelnen Produkte darin. Wer den zweiten Schritt ohne den ersten liest,
// sucht Aufgaben in Bereichen, deren Namen ihm nichts sagen.
//
// DIE DRITTE EBENE BLEIBT EINE EIGENE SEITE: `/haushalt/bereich?name=…` ist der
// Steckbrief eines einzelnen Teilhaushalts. Er hat bewusst keinen Schritt im
// Wegweiser — man kommt dorthin aus der Liste, nicht der Reihe nach.

import Link from "next/link";
import { ChevronRight } from "lucide-react";
import type { QuellenSchluessel } from "@/lib/haushalt-quellen";
import { Quellenkontext, Quellenverzeichnis } from "@/components/haushalt/source";
import { Abschnitte, ANKER_KLASSE } from "@/components/haushalt/abschnitte";
import { SchrittKicker, SchrittWeiter } from "@/components/haushalt/schritt-weiter";
import { SchrittPfad } from "@/components/haushalt/schritt-pfad";
import { Seitenbuehne, SeitenbuehneLaedt, ZaehlZahl } from "@/components/haushalt/seitenbuehne";
import { AreaNames } from "@/components/haushalt/area-names";
import { BEREICHE_URL, BereicheAbschnitt, type BereicheDaten } from "@/components/haushalt/section-bereiche";
import { KLARTEXT, PRODUKTE_URL, ProdukteAbschnitt, produkteBestand } from "@/components/haushalt/section-produkte";
import { TaskSearch, TaskSearchLoading } from "@/components/haushalt/task-search";
import { jahreSortiert } from "@/lib/haushalt";
import { useKompakt } from "@/lib/haushalt-kompakt";
import { useFetch } from "@/lib/use-fetch";
import type { ProdukteAntwort } from "@/lib/haushalt";

/** Ausgeschrieben, nicht zusammengesetzt: `tests/test_quellen_dokumente.py`
 *  liest die Literale dieser Liste. Vereinigung beider Abschnitte, in
 *  Leserichtung — die Bereichs-Übersicht belegt sich mit `plan`, die
 *  Produktebene mit `teilhaushalt`. */
const QUELLEN: QuellenSchluessel[] = [
  "plan", "taxes", "tax_capacity", "teilhaushalt",
];

const MARKEN = [
  { id: "bereiche", title: "Was die Namen heißen" },
  { id: "produkte", title: "Was einzelne Aufgaben kosten" },
];

/** Search first, explanations after (switch `haushalt-kompakt`). */
function SearchFirst() {
  const areas = useFetch<BereicheDaten>(BEREICHE_URL, { shared: true, quiet: true });
  const decided = areas.data ? jahreSortiert(areas.data) : [];
  return (
    <>
      <TaskSearch decidedYear={decided[decided.length - 1] ?? null} />
      <AreaNames />
    </>
  );
}

/** Names first, tasks after — the page as it was until the switch is on. */
function NamesFirst() {
  // Die eine Zahl der Bühne: dieselbe Antwort, die unten den Satz „Hier
  // stehen N davon …" trägt, mit der Funktion des Abschnitts gerechnet —
  // geteilter Abruf, schon im Server-HTML. `undefined` = lädt (Platzhalter
  // hält die Höhe), `null` = entschieden nichts (keine Bühne).
  const produkte = useFetch<ProdukteAntwort>(PRODUKTE_URL, { shared: true });
  const balance = produkte.loading ? undefined : produkteBestand(produkte.data);
  return (
    <>
      {/* Die Bühne (H5-02/H5-09). Minibild: der Produktbaum — ein
          Teilhaushalt, darunter eingerückt seine Aufgaben — klickt zur
          Suche. Bis die Antwort des Abschnitts da ist, hält der
          Platzhalter die Höhe, damit die Seite nicht springt. */}
      {balance ? (
        <Seitenbuehne
          kicker={`Produktebene · Haushaltsjahr ${balance.year}`}
          zahl={<><ZaehlZahl value={balance.count} /> einzelne Aufgaben, vom Stadtarchiv
            bis zum Schwimmbad</>}
          sub="jede mit Kosten, zuständigem Amt und Auftragsgrundlage"
          minibild={{
            href: "#produkte",
            label: "die drei größten nach Zuschussbedarf — klickt zur Suche",
            skizze: (() => {
              // Echte Namen statt Baum-Skizze (Tim, 26.08.: „übersichtlicher
              // umbauen") — dieselben Zeilen, die die Trefferliste oben
              // trägt, verkleinert.
              const max = Math.max(...balance.beispiele.map((b) => b.value), 1);
              return balance.beispiele.map((b) => (
                <span key={b.name} className="flex flex-col gap-[3px]">
                  <span className="truncate text-[9.5px] leading-none text-muted-foreground">
                    {KLARTEXT[b.name] ?? b.name}
                  </span>
                  <span className="block h-3 rounded-[4px]" style={{
                    width: `${Math.max((b.value / max) * 100, 4)}%`,
                    background: "var(--sb-voll)",
                  }} />
                </span>
              ));
            })(),
          }}
        />
      ) : balance === undefined ? (
        <SeitenbuehneLaedt kicker="Produktebene" />
      ) : null}

      {/* BEWUSST kein Einstiegstext mehr zwischen Bühne und Abschnitten
          (Tim, 26.08.): Der Bereichs-Abschnitt beginnt mit fast demselben
          Satz („Der Haushalt ist in Teilhaushalte geteilt …") — der
          Kopf-Absatz war seine Dublette. */}
      <Abschnitte marken={MARKEN} />

      <section id="bereiche" className={ANKER_KLASSE}>
        <BereicheAbschnitt />
      </section>

      <section id="produkte" className={`${ANKER_KLASSE} border-t border-border pt-4`}>
        <ProdukteAbschnitt />
      </section>
    </>
  );
}

function ProdukteSeiteInner() {
  const kompakt = useKompakt();
  return (
    // KEIN gemeinsames `year`: Die Bereichs-Übersicht zeigt den jüngsten
    // Ansatz, die Produktebene den jüngsten Jahrgang MIT Produktdaten — und
    // die liegen auseinander, weil die Produktebene erst mit dem Abschluss
    // vorliegt. Ohne den Wert nimmt jeder Beleg das jüngste Dokument seiner
    // Quelle und schreibt den Jahrgang an.
    <Quellenkontext keys={QUELLEN}>
      <div className="flex flex-col gap-4">
        <div className="flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
          <Link href="/haushalt" className="hover:text-foreground">Haushalt</Link>
          <ChevronRight className="h-3 w-3" />
          <span className="font-semibold text-foreground">Kosten einzelner Aufgaben</span>
        </div>

        <div className="flex items-start justify-between gap-5">
          <div className="min-w-0 flex-1">
            <SchrittKicker href="/haushalt/produkte" />
            <h1 className="mt-1 font-display text-2xl font-bold tracking-tight sm:text-[27px]">
              Kosten einzelner Aufgaben
            </h1>
          </div>
          <SchrittPfad href="/haushalt/produkte" />
        </div>

        {kompakt === "on" ? <SearchFirst /> : kompakt === "off" ? <NamesFirst /> : <TaskSearchLoading />}

        <SchrittWeiter href="/haushalt/produkte" />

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
export default function ProdukteSeite() {
  return <ProdukteSeiteInner />;
}
