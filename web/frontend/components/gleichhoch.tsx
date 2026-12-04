"use client";

// Ein Block, der beim Umschalten nicht springt.
//
// Alle Varianten stehen in DERSELBEN Rasterzelle, sichtbar ist nur die aktive.
// Die Zelle ist damit so hoch wie die höchste Variante — bei jeder
// Fensterbreite, ohne dass irgendwo gemessen wird. Anlass: Auf der
// Haushaltsübersicht sprangen die Balken beim Durchklicken der Jahre auf und
// ab, weil der Satz über ihnen mal zwei, mal drei Zeilen hatte (Tim,
// 04.12.2026: „dadurch kann man die Balken schwer vergleichen").
//
// Die unsichtbaren Varianten sind `inert` und `aria-hidden`: Sie halten nur
// Platz, man erreicht sie weder mit Tab noch mit dem Screenreader, und
// `innerText` lässt sie aus (`visibility: hidden`). Die aktive steht im DOM
// zuerst, damit ein `querySelector` sie findet und nicht einen Zwilling.

import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Gleichhoch<K extends string | number>({ aktiv, varianten, className }: {
  aktiv: K;
  /** Je Variante ein Schlüssel und ihr Inhalt. Ohne aktive Variante bleibt
   *  der Block leer, hält aber seine Höhe. */
  varianten: { key: K; inhalt: ReactNode }[];
  className?: string;
}) {
  const geordnet = [
    ...varianten.filter((v) => v.key === aktiv),
    ...varianten.filter((v) => v.key !== aktiv),
  ];
  return (
    <div className={cn("grid", className)}>
      {geordnet.map(({ key, inhalt }) => {
        const verborgen = key !== aktiv;
        return (
          <div key={key} aria-hidden={verborgen || undefined} inert={verborgen || undefined}
            className={cn("col-start-1 row-start-1 min-w-0", verborgen && "invisible")}>
            {inhalt}
          </div>
        );
      })}
    </div>
  );
}
