import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { KiStern } from "@/components/ki-stern";
import { AskCTA } from "@/components/landing-cta";
import { Mascot } from "@/components/mascot";
import { punktHref } from "@/lib/routes";

/* Von Hand gesetzt, jede Zahl am 26.12.2026 gegen den Bestand geprüft:
 *
 * Rat 01.06.2026 (ksinr 4692), TOP Ö 6.1, Vorlage 26/0396, „Stadion Oldenburg
 * GmbH & Co. KG: Stadionneubau Maastrichter Straße", mit Mehrheit angenommen
 * (council_decisions.id 20947). Beschlusstext: „… Pauschalpreis von 57,339 Mio.
 * Euro netto zzgl. Baunebenkosten 2,36 Mio. Euro netto". Dieselben Beträge
 * stehen im Beschluss des Ausschusses für Finanzen und Beteiligungen vom
 * 27.05.2026 (id 21138) ausgeschrieben: 57.339.000 € und 2.360.000 €.
 *
 * Beide Beträge sind netto — das Wort bleibt an beiden stehen. */
const FRAGE = "Was kostet das neue Stadion?";
const QUELLE = { ksinr: 4692, top: "Ö 6.1", title: "Stadionneubau Maastrichter Straße", line: "Rat 01.06.2026 · Vorlage 26/0396" };

/** Eine echte Antwort mit Zahl und Quelle. Sie steht fertig im HTML; die
 *  bisherige Vorführung (`landing-qa-demo.tsx`) beschrieb nur, wie eine Antwort
 *  aussieht. */
export function ExampleAnswer() {
  return (
    <section aria-labelledby="so-antwortet" className="border-y border-border bg-muted/30">
      <div className="mx-auto grid max-w-6xl items-center gap-x-12 gap-y-5 px-5 py-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:py-16">
        <div className="flex items-start gap-4 lg:flex-col lg:gap-0">
          <Mascot regung="zeigt-rechts" decorative className="hidden h-24 w-24 flex-none sm:block lg:-ml-3 lg:mb-3 lg:h-36 lg:w-36" />
          <div className="min-w-0">
            <h2 id="so-antwortet" className="font-display text-xl font-bold tracking-tight text-foreground sm:text-2xl lg:text-[32px] lg:leading-[1.15]">
              So antwortet Ratslotse
            </h2>
            <p className="mt-1.5 max-w-prose text-muted-foreground lg:mt-3 lg:text-lg">
              Frag in eigenen Worten. Jede Antwort nennt ihre Quellen.
            </p>
            <AskCTA className="mt-1 lg:mt-3" />
          </div>
        </div>

        <figure aria-label="Beispiel für eine Frage und ihre Antwort"
          className="rounded-3xl border border-border bg-card p-4 shadow-lifted sm:p-6 lg:p-7">
          <p className="ml-auto w-fit max-w-[88%] rounded-2xl rounded-br-md border border-primary/20 bg-primary/10 px-4 py-2.5 font-medium text-foreground lg:text-lg">
            {FRAGE}
          </p>
          <p className="mt-4 text-lese text-foreground lg:text-xl lg:leading-[1.55]">
            Der Bau kostet pauschal <strong className="whitespace-nowrap font-bold">57,339 Mio. €</strong> netto, dazu kommen{" "}
            <strong className="whitespace-nowrap font-bold">2,36 Mio. €</strong> netto Nebenkosten.{" "}
            <Ziffer /><KiStern text="Automatisch erstellte Antwort, hier gekürzt. Verbindlich ist der Beschluss im Ratsinfo." />
          </p>
          <Link href={punktHref(QUELLE.ksinr, QUELLE.top)} prefetch={false}
            className="card-interactive mt-4 flex items-center gap-3 rounded-xl border border-border bg-background px-3.5 py-3 lg:mt-5">
            <Ziffer />
            <span className="min-w-0 flex-1">
              <span className="block font-semibold leading-snug text-foreground">{QUELLE.title}</span>
              <span className="mt-0.5 block text-meta text-muted-foreground">{QUELLE.line}</span>
            </span>
            <ChevronRight className="h-4 w-4 flex-none text-muted-foreground" aria-hidden />
          </Link>
        </figure>
      </div>
    </section>
  );
}

function Ziffer() {
  return (
    <span className="inline-flex h-5 min-w-5 flex-none items-center justify-center rounded-md bg-primary/10 px-1 align-[0.1em] font-sans text-xs font-bold tabular-nums text-primary">
      <span className="sr-only">Quelle </span>1
    </span>
  );
}
