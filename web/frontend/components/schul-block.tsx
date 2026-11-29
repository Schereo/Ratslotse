"use client";

// Schüler*innen und Klassen — der Block auf der Themen-Seite einer Schule.
//
// Quelle ist die Schulstatistik des Statistischen Jahrbuchs der Stadt (Kapitel
// 05). **Jede Ausgabe führt je Schule nur das aktuelle Schuljahr:** Heute steht
// deshalb bei den meisten Schulen ein Schuljahr, und die Reihe wächst mit jeder
// neuen Ausgabe. Die einzige echte Reihe der Quelle sind die Grundschulen
// zusammen (zehn Schuljahre) — sie steht an deren Stelle, mit ihrem eigenen
// Titel, damit sie nicht für die einzelne Schule gelesen wird.
//
// Die Zahlen kommen fertig vom Backend (`school` in `/council/entity/{slug}`);
// hier wird nur gezeigt. Jede Zahl trägt ihre Quelle als Zeile darunter, mit
// Link auf die Tabelle des Jahrbuchs.

import { ExternalLink } from "lucide-react";
import type { SchulProfil } from "@/lib/types";
import { Zeitreihe } from "@/components/grafik/zeitreihe";
import { deZahl } from "@/components/grafik/format";

/** 2025 → „2025/26" — das Jahr der Reihe ist der Beginn des Schuljahrs. */
const schuljahr = (year: number) => `${year}/${String((year + 1) % 100).padStart(2, "0")}`;

function Kennzahl({ wert, label }: { wert: number; label: string }) {
  return (
    <div className="rounded-lg bg-muted/40 px-3.5 py-2.5">
      <dd className="text-xl font-semibold tabular-nums text-foreground">{deZahl(wert)}</dd>
      <dt className="text-xs text-muted-foreground">{label}</dt>
    </div>
  );
}

export function SchulBlock({ profil }: { profil: SchulProfil }) {
  const eigene = profil.series.length > 1;
  const reihe = eigene ? profil.series : profil.form_series;
  const titel = eigene ? profil.name : `Alle ${profil.form_plural} zusammen`;
  const quelle = profil.source;
  const von = reihe[0]?.year;
  const bis = reihe[reihe.length - 1]?.year;
  return (
    <section aria-labelledby="schul-block-titel" className="mt-4 rounded-xl border border-border bg-card p-4" data-testid="schul-block">
      <h2 id="schul-block-titel" className="text-sm font-semibold text-muted-foreground">Schüler*innen und Klassen</h2>
      <p className="mt-0.5 text-xs text-muted-foreground">{profil.form_label} · Schuljahr {profil.school_year}</p>

      <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
        <Kennzahl wert={profil.pupils} label="Schüler*innen" />
        <Kennzahl wert={profil.classes} label="Klassen" />
        {profil.ganztag != null && <Kennzahl wert={profil.ganztag} label="im Ganztag" />}
      </dl>

      {reihe.length > 1 ? (
        <div className="mt-4">
          <Zeitreihe
            series={reihe.map((r) => ({ year: r.year, value: r.pupils }))}
            unit="Schüler*innen"
            nachkomma={0}
            format={(v) => deZahl(v)}
            title={titel}
            ariaTitel={`${titel}: Schüler*innen von ${schuljahr(von)} bis ${schuljahr(bis)}.`}
          />
          <p className="mt-1 text-xs text-muted-foreground">Die Jahreszahl ist der Beginn des Schuljahrs (2025 = 2025/26).</p>
        </div>
      ) : (
        <p className="mt-3 text-sm text-muted-foreground">Das Jahrbuch führt je Schule nur das aktuelle Schuljahr.</p>
      )}

      {quelle && (
        <p className="mt-3 text-xs text-muted-foreground">
          Quelle:{" "}
          {quelle.url ? (
            <a href={quelle.url} target="_blank" rel="noopener noreferrer" className="textlink inline-flex items-center gap-1">
              {quelle.label}<ExternalLink className="h-3 w-3" aria-hidden />
            </a>
          ) : quelle.label}
        </p>
      )}
    </section>
  );
}
