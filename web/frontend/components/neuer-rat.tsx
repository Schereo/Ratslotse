"use client";

/**
 * Der gewählte Rat, bevor er in den Protokollen steht.
 *
 * Das Personenverzeichnis entsteht aus Anwesenheitslisten. Wer neu gewählt
 * ist, hätte bis zur ersten Sitzung keine Seite, bei der Ratswahl 2026 also
 * die Hälfte des neuen Rats. Die Daten kommen aus `/council/elected`
 * (Wahlergebnis + Kandidatenregister, `app/election/elected.py`).
 *
 * Die Personen-Seite (`app/(app)/council/person/view.tsx`) nimmt von hier
 * den Abruf und die abweichende Zugehörigkeit; `NeuerRatTeaser` ist der
 * Einstieg über dem Personenverzeichnis.
 */
import Link from "next/link";
import { ChevronRight, Vote } from "lucide-react";

import { Card } from "@/components/ui";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { featureAktiv, useAppConfig } from "@/lib/features";
import type { ApiAntwort } from "@/lib/vertrag";

export type GewaehlterRat = ApiAntwort<"/council/elected">;
export type Gewaehlt = ApiAntwort<"/council/elected/{slug}">;

export const NEUER_RAT_HREF = "/council/neuer-rat";

/**
 * Den gewählten Rat (ohne `slug`) oder eine Person daraus abrufen — nur bei
 * angeschaltetem Schalter.
 *
 * `laedt` deckt BEIDE Wartezeiten ab: die auf die App-Konfiguration und die
 * auf die Antwort. Mit `useFetch` gab es dazwischen einen Takt, in dem der
 * Schalter schon an, der Abruf aber noch nicht gestartet war — die Seite hielt
 * das für „nichts da" und zeigte auf dem Handy „Diesen Inhalt finde ich
 * nicht" (gemessen 23.09.2026).
 */
export function useGewaehlt<T extends GewaehlterRat | Gewaehlt>(slug?: string | null) {
  const { data: config, isLoading: configLaedt } = useAppConfig();
  const an = featureAktiv(config, "neuer-rat") && slug !== null;
  const pfad = slug ? `/council/elected/${encodeURIComponent(slug)}` : "/council/elected";
  const q = useQuery({
    queryKey: ["gewaehlt", slug ?? ""],
    queryFn: () => api.get<T>(pfad),
    enabled: an,
    staleTime: 60 * 60 * 1000,
    // Ein 404 ist hier die häufige, richtige Antwort (die Person ist nicht
    // gewählt) — drei Wiederholungen hielten jede Personen-Seite auf.
    retry: false,
  });
  return { an, data: q.data ?? null, laedt: configLaedt || (an && q.isPending) };
}

/** „1. November 2026" aus einem ISO-Datum. */
export function langesDatum(iso: string): string {
  const [j, m, t] = iso.slice(0, 10).split("-").map(Number);
  return new Date(j, m - 1, t).toLocaleDateString("de-DE", { day: "numeric", month: "long", year: "numeric" });
}

/** Wie der Sitz zustande kam — in den Worten des NKWG, ohne „Direktmandat":
 *  Das gibt es bei einer Ratswahl in Niedersachsen nicht. */
export const MANDAT: Record<Gewaehlt["mandate"], string> = {
  direct: "über Personenstimmen",
  list: "über den Listenplatz",
  transfer: "aus einem anderen Wahlbereich",
  successor: "nachgerückt",
  unknown: "",
};

/** Die Wahlperiode, die mit der Wahl endet (2021 bei der Ratswahl 2026). */
export const letztePeriode = (termStart: string) => Number(termStart.slice(0, 4)) - 5;

/** Beruf und Jahrgang, soweit bekannt: „Studienrätin · Jg. 1960". */
export function steckbrief(g: Pick<Gewaehlt, "occupation" | "born">): string {
  return [g.occupation, g.born ? `Jg. ${g.born}` : null].filter(Boolean).join(" · ");
}

function StandHinweis({ status, compact = false }: { status: GewaehlterRat["status"]; compact?: boolean }) {
  if (status === "amtlich") {
    // Im Profilkopf ist „amtlich" der Normalfall und keine Zeile wert —
    // nur das Vorläufige verdient eine Markierung.
    return compact ? null : <span className="text-meta text-muted-foreground">Amtliches Endergebnis</span>;
  }
  return (
    <span className="inline-flex items-center rounded-full border border-[#fde68a] bg-[#fffbeb] px-2.5 py-0.5 text-xs font-medium text-[#92400e] dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-300">
      {compact ? "vorläufig" : "Vorläufiges Ergebnis"}
    </span>
  );
}

/** „Tritt im neuen Rat fraktionslos (OBM) an — nach der Wahl aus … (Quelle)". */
export function AbweichendeZugehoerigkeit({ a, mitQuelle = true }: { a: NonNullable<Gewaehlt["affiliation"]>; mitQuelle?: boolean }) {
  return (
    <>
      Tritt im neuen Rat <strong className="font-semibold">{a.label}</strong> an
      {a.note && <> — {a.note}</>}
      {mitQuelle && a.source && (
        <>
          {" "}(<a href={a.source} target="_blank" rel="noreferrer" className="text-primary underline-offset-2 hover:underline">Quelle</a>)
        </>
      )}.
    </>
  );
}

/** Der Einstieg über dem Personenverzeichnis. */
export function NeuerRatTeaser() {
  const { an, data } = useGewaehlt<GewaehlterRat>();
  if (!an || !data) return null;
  const neu = data.members.filter((m) => m.council_status === "new").length;
  return (
    <Link href={NEUER_RAT_HREF} className="block">
      <Card className="card-interactive flex items-center gap-3 p-4">
        <Vote className="h-5 w-5 shrink-0 text-primary" aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-foreground">
            Der neue Rat ab {langesDatum(data.term_start)}
          </p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {data.members.length} Gewählte, davon {neu} neu im Rat
            {data.status === "vorlaeufig" && " · vorläufiges Ergebnis"}
          </p>
        </div>
        <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
      </Card>
    </Link>
  );
}

export { StandHinweis };
