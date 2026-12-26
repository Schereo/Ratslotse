"use client";

// /haushalt/investitionen — was gebaut werden soll, und was daraus wurde.
//
// Dritte von fünf Zusammenlegungen (Tims Weg A, 21.08.2026). Plan und Ist
// derselben Sache standen bis dahin auf zwei Seiten in ZWEI VERSCHIEDENEN
// ETAPPEN — „Was wird gebaut?" unter „Die Zahlen", „Was wurde davon wirklich
// gebaut?" unter „Die Gegenprobe". Das war als Konzept gedacht, hieß aber für
// Leserinnen: Wer wissen will, was aus einem Vorhaben geworden ist, muss die
// Seite wechseln und die Etappe verlassen.
//
// Die Reihenfolge bleibt die alte — erst der Plan, dann das Ist —, weil die
// zweite Zahl ohne die erste nichts bedeutet. Sie ist jetzt nur die
// Reihenfolge der Abschnitte.
//
// Die Etappe „Die Gegenprobe" behält ihre Aussage: `plan-ist` ist die
// Gegenprobe des Ergebnishaushalts, die Prüfung die des ganzen Abschlusses.
// Die des Finanzhaushalts steht dort, wo ihr Plan steht.

import Link from "next/link";
import { ChevronRight } from "lucide-react";
import type { QuellenSchluessel } from "@/lib/haushalt-quellen";
import { Quellenkontext, Quellenverzeichnis } from "@/components/haushalt/source";
import { Abschnitte, ANKER_KLASSE } from "@/components/haushalt/abschnitte";
import { SchrittKicker, SchrittWeiter } from "@/components/haushalt/schritt-weiter";
import { SchrittPfad } from "@/components/haushalt/schritt-pfad";
import { Seitenbuehne, SeitenbuehneLaedt, ZaehlZahl } from "@/components/haushalt/seitenbuehne";
import { InvestitionsplanAbschnitt, planBestand } from "@/components/haushalt/section-investitionsplan";
import { INVESTMENTS_URL } from "@/components/haushalt/finanzhaushalt-plan";
import { ANLAGEN_URL, GebautAbschnitt, gebautBestand } from "@/components/haushalt/section-gebaut";
import { useFetch } from "@/lib/use-fetch";
import { startJahr, type InvestitionenDaten } from "@/lib/haushalt-investitionen";
import { useProgramm } from "@/lib/use-programm";
import type { GebautDaten } from "@/lib/haushalt-gebaut";
import { FinanzhaushaltPlan } from "@/components/haushalt/finanzhaushalt-plan";

/** Ausgeschrieben, nicht zusammengesetzt: `tests/test_quellen_dokumente.py`
 *  liest die Literale dieser Liste. Reihenfolge = Nummerierung der Chips,
 *  also nach Leserichtung: erst der Plan, dann das Ist. */
const QUELLEN: QuellenSchluessel[] = [
  "investitionen", "finance_budget", "investitionsprogramm", "gebaut", "jahresabschluss",
];

const MARKEN = [
  { id: "plan", title: "Was gebaut werden soll" },
  { id: "gebaut", title: "Was daraus wurde" },
];

function InvestitionenInner() {
  // Die Zahlen der Bühne: dieselben Antworten, die unten Vorhaben-Listen und
  // NahtSäulen tragen, mit den Funktionen der Abschnitte gerechnet —
  // geteilte Abrufe, schon im Server-HTML.
  // `undefined` = lädt, `null` = entschieden nichts — dann keine Bühne.
  const investitionen = useFetch<InvestitionenDaten>(INVESTMENTS_URL, { shared: true });
  const programm = useProgramm(startJahr(investitionen.data));
  const anlagen = useFetch<GebautDaten>(ANLAGEN_URL, { shared: true });
  const plan = investitionen.loading || programm.loading ? undefined : planBestand(programm.daten);
  const gebaut = anlagen.loading ? undefined : gebautBestand(anlagen.data);
  return (
    // KEIN gemeinsames `year`: Der Plan zeigt den gewählten Jahrgang (`?year=`),
    // das Ist den jüngsten abgeflossenen — die liegen naturgemäß auseinander,
    // das ist ja der Gegenstand dieser Seite. Ohne den Wert nimmt jeder Beleg
    // das jüngste Dokument SEINER Quelle und schreibt den Jahrgang an.
    <Quellenkontext keys={QUELLEN}>
      <div className="flex flex-col gap-4">
        <div className="flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
          <Link href="/haushalt" className="hover:text-foreground">Haushalt</Link>
          <ChevronRight className="h-3 w-3" />
          <span className="font-semibold text-foreground">Investitionen</span>
        </div>

        <div className="flex items-start justify-between gap-5">
          <div className="min-w-0 flex-1">
            <SchrittKicker href="/haushalt/investitionen" />
            <h1 className="mt-1 font-display text-2xl font-bold tracking-tight sm:text-[27px]">
              Investitionen: geplant und gebaut
            </h1>
          </div>
          <SchrittPfad href="/haushalt/investitionen" />
        </div>

        {/* Die Bühne (H5-02/H5-09). Minibild: die Kachelfläche des
            Vorhaben-Explorers, verkleinert — klickt zum Plan-Abschnitt. */}
        {plan ? (
          <Seitenbuehne
            kicker={`Investitionsprogramm · Pläne ${plan.von}–${plan.bis}`}
            zahl={<><ZaehlZahl value={plan.vorhaben} /> Vorhaben sind einzeln aufgeführt</>}
            sub={gebaut
              ? `dazu ${gebaut.jahrgaenge} Jahrgänge Gebautes${gebaut.luecken.length
                ? ` — mit sichtbarer Lücke ${gebaut.luecken.join(", ")}` : ""}`
              : "dazu, was am Jahresende tatsächlich abgeflossen ist"}
            minibild={{
              href: "#plan",
              label: "Kachelfläche der Vorhaben — klickt zum Plan",
              skizze: (
                <>
                  <span className="flex h-8 gap-[3px]">
                    <span className="flex-[3] rounded-[4px]" style={{ background: "var(--sb-voll)" }} />
                    <span className="flex-[2] rounded-[4px]" style={{ background: "var(--sb-mittel)" }} />
                  </span>
                  <span className="flex h-5 gap-[3px]">
                    <span className="flex-[2] rounded-[4px]" style={{ background: "var(--sb-mittel)" }} />
                    <span className="flex-[1.4] rounded-[4px]" style={{ background: "var(--sb-blass)" }} />
                    <span className="flex-1 rounded-[4px]" style={{ background: "var(--sb-blass)" }} />
                  </span>
                </>
              ),
            }}
          />
        ) : plan === undefined ? (
          <SeitenbuehneLaedt kicker="Investitionsprogramm" />
        ) : null}

        {/* BEWUSST kein Einstiegstext mehr zwischen Bühne und Abschnitten
            (Tim, 26.08.): Der Plan-Abschnitt beginnt mit fast demselben Satz
            („Alles, was du auf den anderen Seiten siehst …") — der
            Kopf-Absatz war seine Dublette. */}
        <Abschnitte marken={MARKEN} />

        <section id="plan" className={ANKER_KLASSE}>
          <InvestitionsplanAbschnitt />
          <div className="mt-4">
            <FinanzhaushaltPlan />
          </div>
        </section>

        <section id="gebaut" className={`${ANKER_KLASSE} border-t border-border pt-4`}>
          <GebautAbschnitt />
        </section>

        <SchrittWeiter href="/haushalt/investitionen" />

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
export default function InvestitionenSeite() {
  return <InvestitionenInner />;
}
