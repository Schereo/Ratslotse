"use client";

// „Was machen die eigentlich?" — der ZWEITE Abschnitt von /haushalt/konzern.
//
// Bis zum 21.08.2026 die eigene Seite /haushalt/beteiligungen. Vier Seiten
// beantworteten die Frage „Ist das die ganze Stadt?": die Summe, die
// Gesellschaften einzeln, ihre Wirtschaftspläne und die Gebühren, die daraus
// folgen. Sie stehen jetzt als Abschnitte beieinander.

// /haushalt/beteiligungen — „Was machen die eigentlich?" (H3-02 / H4-11)
//
// Schritt 12: Die Stadt ist mehr als das Rathaus. Der Gesamtabschluss
// (/haushalt/konzern, Schritt 11) sagt, wie viel Klinikum, Busse und Bäder
// bewegen — hier steht, WER das ist und was jede*r Einzelne tut. Die
// Arbeitsteilung der beiden Seiten ist Absicht und steht als Verweis-Karte
// am Seitenende (H4-10-Review: „hier das Ganze, dort die Gesellschaften
// einzeln").
//
// DIE FORM SAGT, WIE NAH EINE EINHEIT DER STADT STEHT: Konzernkarte und
// Karten tragen die Formen-Sprache aus `components/haushalt/konzernkarte.tsx`
// (■ Eigenbetrieb · ◆ AöR · ● GmbH/Co. KG), hergeleitet aus der Gliederung
// des Berichts selbst — deterministisch, kein Force-Layout (GB-15).
//
// BREAKPOINTS (H4-11): Ab 744 px steht die Konzernkarte voll im Seitenfluss,
// darunter die Gesellschafts-Karten im 2er-Raster. Mobil wandert die
// Konzernkarte hinter den Auslöser „Wer gehört zu wem?" (weglassen heißt
// hinter einen Auslöser, nie ersatzlos), gefiltert wird über Formen-Chips,
// die Karten stapeln einspaltig. Die Sparkline behält ihre
// Endpunkt-Beschriftung auf jedem Gerät.
//
// KEINE BEWERTUNGSFARBEN, wie im ganzen Bereich (components/haushalt/
// hantel.tsx): Kein Rot für ein negatives Jahresergebnis, keine Pfeile. Ein
// Verkehrsbetrieb, der Verlust macht, erfüllt seinen Auftrag — deshalb ist
// die EINORDNUNG Pflichtteil jeder Karte (GB-00 <Einordnung>): „−27,1 Mio."
// steht nie allein.
//
// DETAILANSICHT ÜBER QUERY-PARAMETER (`?g=vwg`), nicht über ein
// Route-Segment — dieselbe Konvention wie bei /haushalt/produkte (`?nr=`) und
// /haushalt/bereich.
//
// DER STECKBRIEF SELBST steht in `components/haushalt/beteiligung-steckbrief.tsx`
// — er ist kein Textausguss mehr, sondern Zahlenkopf, Anteilsstreifen und
// Personenliste, und trägt seine Begründungen im eigenen Kopfkommentar. Diese
// Datei bleibt die Liste: Karten, Konzernkarte, Filter.
//
// KEINE BEWERTUNGSFARBEN, wie im ganzen Bereich
// (components/grafik/hantel.tsx): Kein Rot für ein negatives
// Jahresergebnis, keine Pfeile, kein Ampel-Punkt. Ein Verkehrsbetrieb, der
// Verlust macht, erfüllt seinen Auftrag — die Stadt hält ihn dafür. Wer das
// rot einfärbt, behauptet ein Versagen und meint eine Aufgabe.
//
// UND KEINE SELBSTVERGEWISSERUNG (DESIGNSPRACHE.md § 7): Die Seite zeigt
// Fundstellen, nicht unsere Rechenproben. Eine Ausnahme, begründet: Wo eine
// Zahl FEHLT, sagt die Seite es — das ist eine Auskunft über die Quelle.

import { AbschnittFehler, AbschnittLaedt, gescheitert } from "@/components/haushalt/abschnitt-laedt";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowRight, Building2, FileText } from "lucide-react";
import { useFetch } from "@/lib/use-fetch";
import {
  BeteiligungsDaten, Gesellschaft, Handbuch, Kennzahl, RECHTSFORM_TITEL, Rechtsform,
  auftragSatz, einordnungFuer, eur, handbuchSeite, herkunftVon, rechtsform, reihen,
  sortiert, istMinderheit, stadtAnteil, wertText,
} from "@/lib/haushalt-beteiligungen";
import { decisionHref } from "@/lib/routes";
import { GlossaryText } from "@/components/glossary-text";
import type { JahrPunkt } from "@/components/grafik/daten";
import { deZahl } from "@/components/grafik/format";
import { ZeitreiheMini } from "@/components/grafik/zeitreihe";
import { Einordnung } from "@/components/grafik/einordnung";
import { FormZeichen, Konzernkarte } from "@/components/haushalt/konzernkarte";
import { Beleg } from "@/components/haushalt/source";
import { Steckbrief } from "@/components/haushalt/beteiligung-steckbrief";
import { LottiErklaert } from "@/components/haushalt/lotti-erklaert";
import { cn } from "@/lib/utils";
import { schrittNummer } from "@/components/haushalt/schritt-weiter";
import { ScrollZeile } from "@/components/ui/scroll-zeile";


/** Die Jahresergebnis-Reihe als Daten-Vertrag des Baukastens: Werte in
 *  Mio. €, ohne erfundene Zwischenjahre — was der Bericht nicht nennt,
 *  bleibt Lücke (die Sparkline bricht dort, `defined()`). */
function ergebnisReihe(ergebnisse: Kennzahl[]): JahrPunkt[] {
  return ergebnisse.map((k) => ({ year: k.year, value: k.value / 1_000_000 }));
}

/** Eine Gesellschafts-Karte (H3-02): Form, Auftrag in einem Satz, eine
 *  Kennzahl groß, Verlauf als Sparkline, Einordnung — Pflichtteil. */
function Karte({ daten, g, onOeffnen }: {
  daten: BeteiligungsDaten; g: Gesellschaft; onOeffnen: () => void;
}) {
  const form = rechtsform(g);
  const ergebnisse = useMemo(
    () => reihen(daten, g.company).get("jahresergebnis") ?? [],
    [daten, g.company]);
  const juengstes = ergebnisse[ergebnisse.length - 1] ?? null;
  const satz = auftragSatz(daten, g);
  const einordnung = einordnungFuer(daten, g, ergebnisse);
  const series = ergebnisReihe(ergebnisse);
  const von = ergebnisse[0]?.year, bis = juengstes?.year;
  const anteil = stadtAnteil(daten, g.company);

  // Aufbau als Artikel mit aufgespanntem Öffnen-Knopf (kein Block- und kein
  // interaktiver Inhalt IN einem <button> — der Beleg-Chip ist selbst einer).
  // Die Fundstellen-Zeile liegt über dem Knopf, damit ihr Chip klickbar bleibt.
  return (
    <article className="group relative flex flex-col gap-2 rounded-2xl border border-border bg-card p-4 shadow-sm transition-colors hover:border-primary/40">
      <button type="button" onClick={onOeffnen}
        aria-label={`${g.name} — Steckbrief öffnen`}
        className="absolute inset-0 rounded-2xl focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary" />

      <div className="flex items-center justify-between gap-3">
        <span className="inline-flex items-center gap-1.5 font-mono text-[9.5px] font-medium uppercase tracking-[0.11em] text-muted-foreground">
          {form && <FormZeichen form={form} minderheit={istMinderheit(anteil)} className="h-3 w-3" />}
          {form ? RECHTSFORM_TITEL[form] : "Städtische Einheit"}
          {/* Die Quote steht nur, wo der Bericht sie nennt — keine „0 %“
              für Einheiten, deren Gesellschaftertabelle er nicht führt. */}
          {anteil !== null && (
            <span className="tabular-nums">· Stadt {deZahl(anteil, Number.isInteger(anteil) ? 0 : 2)} %</span>
          )}
        </span>
        <span className="font-mono text-[9.5px] uppercase tracking-[0.1em] text-muted-foreground">
          Bericht {g.report_year}
        </span>
      </div>

      <h3 className="font-display text-[16px] font-bold leading-snug tracking-tight">
        {g.name}
      </h3>

      {satz && (
        <p className="line-clamp-2 text-[12.5px] leading-relaxed text-muted-foreground">
          {satz}
        </p>
      )}

      {juengstes ? (
        <div className="flex items-end justify-between gap-4">
          <div className="min-w-0">
            <p className="font-mono text-[9.5px] uppercase tracking-[0.1em] text-muted-foreground">
              Ergebnis {juengstes.year}
            </p>
            <p className="font-display text-[22px] font-bold leading-tight tracking-tight tabular-nums">
              {wertText(juengstes)}
            </p>
            {juengstes.source === "annual_accounts" && (
              <p className="relative z-10 text-[11px] text-muted-foreground">
                laut Jahresabschluss<Beleg q="company_accounts" />
              </p>
            )}
          </div>
          {series.length >= 2 && (
            <div className="w-[128px] flex-none pb-0.5">
              <ZeitreiheMini
                series={series}
                format={(v) => eur(v * 1_000_000)}
                ariaLabel={`Jahresergebnis ${von} bis ${bis} in Mio. Euro: ${ergebnisse
                  .map((k) => `${k.year} ${eur(k.value)}`).join(", ")}.`}
              />
            </div>
          )}
        </div>
      ) : (
        /* Wo die Zahl fehlt, sagt es die Karte — eine stumme Karte sähe nach
           Fehler aus, dabei ist es eine Auskunft über die Quelle. */
        <p className="text-[12px] leading-relaxed text-muted-foreground">
          Für diese Einheit nennt der Bericht kein Jahresergebnis, das eine
          Rechenprobe deckt — die Karte bleibt ohne Kennzahl.
        </p>
      )}

      <Einordnung satz={einordnung} className="mt-0.5" />

      <div className="relative z-10 flex items-center justify-between gap-3 border-t border-dashed border-border pt-2 text-[11px] text-muted-foreground">
        <span>
          Beteiligungsbericht {g.report_year} · Abschnitt {g.classification}
          <Beleg q="beteiligungsbericht" />
        </span>
        <ArrowRight size={13} strokeWidth={2}
          className="flex-none transition-transform group-hover:translate-x-0.5" />
      </div>
    </article>
  );
}


/** „Wie die Stadt ihre Gesellschaften steuert" — vier Regeln aus dem Handbuch
 *  Beteiligungen, jede mit ihrer Seite im Original.
 *
 *  Die Zahlen der Karten sagen, was eine Gesellschaft erwirtschaftet; dieser
 *  Block sagt, wer bei ihr bestimmt. Die Kurzfassungen stehen im Backend
 *  (`shareholding_handbook.PAGE_RULES`), dieselben Regeln beantworten in der
 *  KI-Frage und bei Lotti die Fragen danach. Es sind Vorgaben, kein Befund
 *  darüber, ob eine Gesellschaft sie einhält — deshalb kein Häkchen, keine
 *  Ampel. */
function Steuerung({ h }: { h: Handbuch }) {
  const beschlossen = new Date(`${h.adopted_date}T12:00:00`).toLocaleDateString(
    "de-DE", { day: "numeric", month: "long", year: "numeric" });
  return (
    <section className="@container rounded-2xl border border-border bg-card p-4 shadow-sm">
      <p className="font-mono text-[10px] font-medium uppercase tracking-[0.11em] text-muted-foreground">
        Wie die Stadt ihre Gesellschaften steuert
      </p>
      <dl className="mt-2.5 grid grid-cols-1 gap-x-8 gap-y-3 @3xl:grid-cols-2">
        {h.rules.map((r) => {
          const seite = Number(/\d+/.exec(r.pages)?.[0] ?? 1);
          return (
            <div key={r.key} className="min-w-0">
              <dt className="text-[13px] font-semibold leading-snug">{r.title}</dt>
              <dd className="mt-0.5 text-[13px] leading-relaxed text-foreground/90">
                <GlossaryText text={r.summary} />{" "}
                <a href={handbuchSeite(h, seite)} target="_blank" rel="noopener noreferrer"
                  className="whitespace-nowrap font-mono text-[11px] text-primary hover:underline">
                  {r.pages}
                </a>
              </dd>
            </div>
          );
        })}
      </dl>
      <p className="mt-3 border-t border-border pt-2.5 text-[12px] leading-relaxed text-muted-foreground">
        Aus dem{" "}
        <a href={h.url} target="_blank" rel="noopener noreferrer"
          className="font-semibold text-primary hover:underline">
          {h.title}
        </a>{" "}
        der Stadt, vom Rat am{" "}
        <Link href={decisionHref(h.adopted_decision_id)} prefetch={false}
          className="font-semibold text-primary hover:underline">
          {beschlossen}
        </Link>{" "}
        beschlossen (Stand {h.version}). Es gilt für Unternehmen, an denen die
        Stadt mit mehr als der Hälfte beteiligt ist; für die übrigen soll es sinngemäß
        gelten. Was das für eine Gesellschaft heißt, steht in ihrem Steckbrief.
      </p>
    </section>
  );
}


/** Formen-Filter + Suche über den Karten (H3-02 „Suche + Filter nach Form";
 *  mobil sind die Chips der Ersatz für die Konzernkarte im Fluss, H4-11). */
function Filterleiste({ liste, form, setForm, suche, setSuche }: {
  liste: Gesellschaft[];
  form: Rechtsform | null;
  setForm: (f: Rechtsform | null) => void;
  suche: string;
  setSuche: (s: string) => void;
}) {
  const zaehl = (f: Rechtsform) => liste.filter((g) => rechtsform(g) === f).length;
  const chip = (aktiv: boolean) => cn(
    "inline-flex min-h-[36px] flex-none items-center gap-1.5 rounded-full border px-3 py-1 text-[12.5px] transition-colors",
    aktiv ? "border-primary bg-primary font-semibold text-primary-foreground"
      : "border-border bg-card text-foreground/80 hover:bg-accent",
  );
  return (
    <div className="flex flex-col gap-2">
      <ScrollZeile className="-mx-1 flex items-center gap-1.5 px-1 py-0.5">
        <button type="button" onClick={() => setForm(null)} aria-pressed={form === null}
          className={chip(form === null)}>
          alle {liste.length}
        </button>
        {(Object.keys(RECHTSFORM_TITEL) as Rechtsform[]).map((f) => (
          zaehl(f) > 0 && (
            <button key={f} type="button" onClick={() => setForm(form === f ? null : f)}
              aria-pressed={form === f} className={chip(form === f)}>
              <FormZeichen form={f} ton={form === f ? "currentColor" : undefined} />
              {RECHTSFORM_TITEL[f]} · {zaehl(f)}
            </button>
          )
        ))}
      </ScrollZeile>
      <input
        type="search" value={suche} onChange={(e) => setSuche(e.target.value)}
        placeholder="Gesellschaft suchen — Klinikum, Bäder, Wohnen …"
        aria-label="Gesellschaft suchen"
        className="h-10 w-full rounded-xl border border-border bg-card px-3.5 text-base shadow-sm outline-none maus:text-[13.5px] placeholder:text-muted-foreground focus:border-primary/50"
      />
    </div>
  );
}

export const BETEILIGUNGEN_URL = "/council/budget/shareholdings";

/** The holdings of the shareholdings report — for the stage's subline
 *  (H5-02): how many companies, how many figures, from which years. A pure
 *  function for the same reason as `konzernBestand`. */
export function gesellschaftenBestand(data: BeteiligungsDaten | null):
  { gesellschaften: number; indicators: number; von: number; bis: number } | null {
  const liste = sortiert(data);
  if (!data || !liste.length || !data.years.length) return null;
  return {
    gesellschaften: liste.length,
    indicators: data.indicators.length,
    von: Math.min(...data.years),
    bis: Math.max(...data.years),
  };
}

export function GesellschaftenAbschnitt() {
  const params = useSearchParams();
  const router = useRouter();
  const gewaehlt = params.get("g");
  const { data, loading, error, refetch } = useFetch<BeteiligungsDaten>(BETEILIGUNGEN_URL, { shared: true });
  const [form, setForm] = useState<Rechtsform | null>(null);
  const [suche, setSuche] = useState("");
  // Mobil steht die Konzernkarte hinter dem Auslöser „Wer gehört zu wem?" —
  // hinter einem Auslöser, nie ersatzlos (H4-A).
  const [karteOffen, setKarteOffen] = useState(false);

  const liste = useMemo(() => sortiert(data), [data]);

  const aktiv = liste.find((g) => g.company === gewaehlt) ?? null;
  const bericht = data?.report_years?.[data.report_years.length - 1] ?? null;
  const years = data?.years ?? [];
  const quelleUrl = herkunftVon(data, liste[0]?.herkunft_id)?.url ?? null;

  const gefiltert = useMemo(() => {
    const q = suche.trim().toLowerCase();
    return liste.filter((g) =>
      (form === null || rechtsform(g) === form)
      && (!q || g.name.toLowerCase().includes(q)));
  }, [liste, form, suche]);

  if (gescheitert(data, error)) return <AbschnittFehler onRetry={refetch} />;
  if (loading) {
    return (
      <AbschnittLaedt>
        Gesellschaften werden geladen …
      </AbschnittLaedt>
    );
  }
  if (!data || !liste.length) {
    return (
      <div className="flex flex-col items-center gap-3 py-16 text-center">
        <Building2 className="h-7 w-7 text-muted-foreground" strokeWidth={1.75} />
        <p className="max-w-[46ch] text-sm leading-relaxed text-muted-foreground">
          Für den Beteiligungsbericht liegen hier noch keine Daten. Sobald der Bericht
          eingelesen ist, stehen die Gesellschaften an dieser Stelle.
        </p>
        <Link href="/haushalt" className="text-[13px] font-semibold text-primary">
          Zurück zur Übersicht
        </Link>
      </div>
    );
  }

  const oeffne = (key: string) =>
    router.push(`/haushalt/konzern?g=${encodeURIComponent(key)}#gesellschaften`);

  // Der Anteil der Stadt je Gesellschaft — aus der Gesellschaftertabelle des
  // Berichts, die nur mit bestandener Probe im Bestand landet.
  const quote = (g: string) => stadtAnteil(data, g);

  return (
      /* MIT `?g=` ersetzt der Steckbrief nur DIESEN Abschnitt, nicht die Seite.
         Vorher war er eine Seitenübernahme — auf der gemeinsamen Seite hätte er
         die drei anderen Abschnitte verschluckt, und der Weg zurück wäre der
         Browser-Zurück gewesen. */
      aktiv ? (
        <div className="flex flex-col gap-4">
          <Steckbrief daten={data} g={aktiv}
            zurueck={() => router.push("/haushalt/konzern#gesellschaften")} />
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="flex items-end justify-between gap-5">
            <div className="min-w-0">
              <h2 className="font-display text-xl font-bold tracking-tight sm:text-[22px]">
                Was machen die eigentlich?
              </h2>
              <p className="mt-1.5 max-w-[64ch] text-sm leading-relaxed text-muted-foreground">
                Städtische Aufgaben liegen nicht nur in der Verwaltung: {liste.length}
                Betriebe und Gesellschaften übernehmen Leistungen vom Klinikum bis zur
                Volkshochschule. Die Rechtsform bestimmt, wie die Einheit rechtlich und
                organisatorisch zur Stadt gehört; die Zahlen
                reichen {years.length ? `von ${years[0]} bis ${years.at(-1)}` : "mehrere Jahre"} zurück.
              </p>
            </div>
            {quelleUrl && (
              <a href={quelleUrl} target="_blank" rel="noopener noreferrer"
                className="hidden flex-none items-center gap-2 rounded-xl border border-border bg-card px-3 py-2 text-[12.5px] font-semibold text-primary shadow-sm desk:inline-flex">
                <FileText className="h-3.5 w-3.5" /> Quelle öffnen
              </a>
            )}
          </div>

          {/* Die Formen-Sprache — einmal erklärt, dann tragen Karte und
              Karten sie wortlos. Die vierte Zeile ist bewusst KEINE vierte
              Form, sondern ein zweites Zeichen: Die Rechtsform sagt, wie eine
              Einheit verfasst ist, der Ring sagt, wie viel davon der Stadt
              gehört. Eine GmbH bleibt eine GmbH, auch bei 34,5 %. */}
          <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
            <p className="font-mono text-[10px] font-medium uppercase tracking-[0.11em] text-muted-foreground">
              Was die Rechtsform bedeutet
            </p>
            <dl className="mt-2 flex flex-col gap-1.5">
              <div className="flex items-baseline gap-2.5">
                <dt className="flex flex-none items-center gap-1.5">
                  <FormZeichen form="eigenbetrieb" />
                  <span className="text-[12.5px] font-semibold">Eigenbetrieb</span>
                </dt>
                <dd className="text-[12.5px] leading-relaxed text-muted-foreground">
                  Teil der Stadt, eigenes Rechnungswesen
                </dd>
              </div>
              <div className="flex items-baseline gap-2.5">
                <dt className="flex flex-none items-center gap-1.5">
                  <FormZeichen form="aoer" />
                  <span className="text-[12.5px] font-semibold">Anstalt öffentlichen Rechts</span>
                </dt>
                <dd className="text-[12.5px] leading-relaxed text-muted-foreground">
                  eigenständig, öffentlich
                </dd>
              </div>
              <div className="flex items-baseline gap-2.5">
                <dt className="flex flex-none items-center gap-1.5">
                  <FormZeichen form="company" />
                  <span className="text-[12.5px] font-semibold">GmbH / Co. KG</span>
                </dt>
                <dd className="text-[12.5px] leading-relaxed text-muted-foreground">
                  privatrechtlich, die Stadt ist Eigentümerin
                </dd>
              </div>
              <div className="flex items-baseline gap-2.5 border-t border-dashed border-border pt-1.5">
                <dt className="flex flex-none items-center gap-1.5">
                  <FormZeichen form="company" minderheit />
                  <span className="text-[12.5px] font-semibold">Minderheitsanteil</span>
                </dt>
                <dd className="text-[12.5px] leading-relaxed text-muted-foreground">
                  die Stadt hält weniger als die Hälfte
                  <Beleg q="beteiligungsbericht" />
                </dd>
              </div>
            </dl>
          </div>

          {/* Konzernkarte: ab 744 px im Seitenfluss (H4-11); mobil hinter dem
              Auslöser — hinter einem Auslöser, nie ersatzlos (H4-A). */}
          <div className="mobil:hidden">
            <Konzernkarte gesellschaften={liste} aufGesellschaft={oeffne} anteil={quote} />
          </div>
          <div className="ab-tablet:hidden">
            <button type="button" onClick={() => setKarteOffen(!karteOffen)}
              aria-expanded={karteOffen}
              className="flex min-h-[44px] w-full items-center justify-between rounded-2xl border border-border bg-card px-4 py-2.5 text-left shadow-sm">
              <span className="text-[13.5px] font-semibold">Wer gehört zu wem?</span>
              <span className="text-[12px] text-muted-foreground">
                {karteOffen ? "Karte ausblenden" : "Konzernkarte zeigen"}
              </span>
            </button>
            {karteOffen && (
              <Konzernkarte className="mt-2" gesellschaften={liste} aufGesellschaft={oeffne}
                anteil={quote} />
            )}
          </div>

          <LottiErklaert
            title="Warum hat eine Stadt Gesellschaften?"
            text={"Für Aufgaben wie ein Krankenhaus oder einen Verkehrsbetrieb nutzt die "
              + "Stadt rechtlich oder organisatorisch eigenständige Einheiten mit eigenen "
              + "Verträgen, Beschäftigten und Büchern. Je nach Rechtsform bleibt die Stadt "
              + "Trägerin oder Eigentümerin und wirkt in den Aufsichtsgremien mit. Der "
              + "Beteiligungsbericht informiert regelmäßig über diese Einheiten."}
          />

          <section className="flex flex-col gap-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-mono text-[10px] font-medium uppercase tracking-[0.11em] text-muted-foreground">
                Die Gesellschaften
              </p>
              <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-muted-foreground">
                {gefiltert.length} von {liste.length} · Bericht {bericht}
              </p>
            </div>
            {/* Einmal für alle Karten — bis 02.09.2026 stand der Satz auf zehn
                Karten hintereinander. Unter der Zahl jeder Karte steht jetzt
                ihre eigene Entwicklung. */}
            <p className="max-w-[74ch] text-[12.5px] leading-relaxed text-muted-foreground">
              Gewinn oder Verlust ist hier keine Note — welchen Auftrag eine Gesellschaft
              damit erfüllt, steht in ihrem Steckbrief. Unter jeder Zahl steht, wie sie
              sich seit dem ersten Bericht entwickelt hat.
            </p>
            <Filterleiste liste={liste} form={form} setForm={setForm}
              suche={suche} setSuche={setSuche} />
            {gefiltert.length ? (
              <div className="grid gap-2.5 ab-tablet:grid-cols-2">
                {gefiltert.map((g) => (
                  <Karte key={g.company} daten={data} g={g}
                    onOeffnen={() => oeffne(g.company)} />
                ))}
              </div>
            ) : (
              <p className="rounded-xl border border-dashed border-border px-4 py-6 text-center text-[13px] text-muted-foreground">
                Zu „{suche}" findet sich keine Gesellschaft. Die Namen sind die amtlichen —
                das Klinikum heißt „Klinikum Oldenburg AöR", die Busse „Verkehr und Wasser
                GmbH".
              </p>
            )}
          </section>

          {data.handbook && <Steuerung h={data.handbook} />}

          {/* Die Grenzen — eigener Block, nicht Kleingedrucktes. Dieselbe
              Entscheidung wie auf /haushalt/konzern: Wer hier eine Zahl
              herausschreibt, soll wissen, was sie nicht ist. */}
          <section className="@container rounded-2xl border border-border border-l-[3px] border-l-signal bg-card p-4 shadow-sm">
            <p className="font-mono text-[10px] font-medium uppercase tracking-[0.11em] text-signal-ink">
              Was dieser Bericht nicht hergibt
            </p>
            <ul className="mt-2 grid list-disc grid-cols-1 gap-x-8 gap-y-1.5 pl-4 text-[13px] leading-relaxed text-foreground/90 @3xl:grid-cols-2">
              <li>
                <strong>Er kommt spät.</strong> Der Bericht zum Geschäftsjahr erscheint
                rund zwei Jahre später. Für einzelne Gesellschaften stehen sogar noch
                ältere Zahlen darin — dann lag deren Abschluss zum Redaktionsschluss nicht
                vor.
              </li>
              <li>
                <strong>Ein Jahresergebnis von 0 € heißt nicht „nichts verdient".</strong>{" "}
                Mehrere Betriebe führen ihr Ergebnis an die Stadt ab oder bekommen es
                ausgeglichen; in ihren Büchern bleibt dann eine Null stehen. Was sie
                erwirtschaftet haben, zeigt der{" "}
                <Link href="/haushalt/konzern#summe" className="font-semibold text-primary">
                  Gesamtabschluss
                </Link>.
              </li>
              <li>
                <strong>Die Jahrgänge vor 2022 fehlen.</strong> Die Stadt hat den Bericht
                mit dem Berichtsjahr 2022 umgestellt; davor steht die Bilanz zweispaltig
                und ohne Kennzahlen-Tabelle. Die Zahlen reichen trotzdem bis {years[0] ?? 2017} zurück,
                weil jeder Bericht mehrere Jahre nebeneinander führt.
              </li>
              <li>
                <strong>Die beschreibenden Abschnitte sind Text der Verwaltung.</strong>{" "}
                Sie stehen hier im Wortlaut, ungekürzt und ungeprüft — gegen sie lässt
                sich nichts rechnen.
              </li>
              <li>
                <strong>Kein Stimmverhalten, keine Vergütungen.</strong>{" "}
                Gesellschafterversammlung und Aufsichtsrat tagen nicht öffentlich, und der
                Bericht nennt weder Abstimmungen noch Bezüge. Die Aufwandsentschädigungen
                der Gremienmitglieder sollen die Gesellschaften selbst nennen, im Bericht
                zur Unternehmensführung beim Jahresabschluss
                {data.handbook && (
                  <> (<a href={handbuchSeite(data.handbook, 27)} target="_blank"
                    rel="noopener noreferrer" className="font-semibold text-primary hover:underline">
                    Handbuch Beteiligungen, S. 27–28</a>)</>
                )}.
              </li>
            </ul>
          </section>

          {/* Arbeitsteilung mit Schritt 11 (H4-10-Review): hier die
              Gesellschaften einzeln, dort das Ganze. */}
          <Link href="/haushalt/konzern"
            className="group flex items-center justify-between gap-4 rounded-2xl border border-border bg-card p-4 shadow-sm transition-colors hover:border-primary/40">
            <span className="min-w-0">
              <span className="block font-mono text-[9.5px] font-medium uppercase tracking-[0.11em] text-muted-foreground">
                Schritt {schrittNummer("/haushalt/konzern")} · Städtische Unternehmen
              </span>
              <span className="mt-0.5 block text-[13.5px] font-semibold leading-snug">
                Wie groß der Konzern Stadt insgesamt ist — Kernverwaltung und alle
                Einheiten zusammen — zeigt der Gesamtabschluss.
              </span>
            </span>
            <ArrowRight size={16} strokeWidth={2}
              className="flex-none text-primary transition-transform group-hover:translate-x-0.5" />
          </Link>

        </div>
      )
  );
}
