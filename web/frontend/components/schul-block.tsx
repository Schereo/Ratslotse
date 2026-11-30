"use client";

// Schüler*innen und Klassen — der Block auf der Themen-Seite einer Schule.
//
// Quelle ist die Schulstatistik des Statistischen Jahrbuchs der Stadt (Kapitel
// 05). Jede Ausgabe führt je Schule nur das aktuelle Schuljahr, der Block
// zeigt deshalb Zahlen und keine Reihe. Die Reihe der Grundschulen zusammen
// (Tabelle 0504) steht bewusst NICHT hier: Unter dem Namen einer Schule läse
// man sie als deren Entwicklung.
//
// Die Zahlen kommen fertig vom Backend (`school` in `/council/entity/{slug}`);
// hier wird nur gezeigt. Schüler*innen und Klassen stehen in einer Tabelle des
// Jahrbuchs, die Ganztagszahl in einer anderen — jede trägt ihre Quelle.

import { ExternalLink } from "lucide-react";
import type { SchulProfil } from "@/lib/types";
import { deZahl } from "@/components/grafik/format";

type Quelle = NonNullable<SchulProfil["source"]>;

function Kennzahl({ wert, label }: { wert: number; label: string }) {
  return (
    <div className="rounded-lg bg-muted/40 px-3.5 py-2.5">
      <dd className="text-xl font-semibold tabular-nums text-foreground">{deZahl(wert)}</dd>
      <dt className="text-xs text-muted-foreground">{label}</dt>
    </div>
  );
}

function QuellenLink({ quelle }: { quelle: Quelle }) {
  if (!quelle.url) return <>{quelle.label}</>;
  return (
    <a href={quelle.url} target="_blank" rel="noopener noreferrer" className="textlink">
      {quelle.label}<ExternalLink className="ml-1 inline-block h-3 w-3 align-[-1px]" aria-hidden />
    </a>
  );
}

export function SchulBlock({ profil }: { profil: SchulProfil }) {
  const ganztag = profil.ganztag != null;
  const quellen = [profil.source, ganztag ? profil.ganztag_source : null]
    .filter((q): q is Quelle => q != null && !!q.label);
  return (
    <section aria-labelledby="schul-block-titel" className="mt-4 rounded-xl border border-border bg-card p-4" data-testid="schul-block">
      <h2 id="schul-block-titel" className="text-sm font-semibold text-muted-foreground">Schüler*innen und Klassen</h2>
      <p className="mt-0.5 text-xs text-muted-foreground">{profil.form_label} · Schuljahr {profil.school_year}</p>

      <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
        <Kennzahl wert={profil.pupils} label="Schüler*innen" />
        <Kennzahl wert={profil.classes} label="Klassen" />
        {profil.ganztag != null && <Kennzahl wert={profil.ganztag} label="im Ganztag" />}
      </dl>

      {quellen.length > 0 && (
        <p className="mt-3 break-words text-xs text-muted-foreground" data-testid="schul-block-quelle">
          Quelle:{" "}
          {quellen.map((q, i) => (
            <span key={q.url ?? q.label ?? i}>
              {i > 0 && " · "}
              <QuellenLink quelle={q} />
            </span>
          ))}
        </p>
      )}
    </section>
  );
}
