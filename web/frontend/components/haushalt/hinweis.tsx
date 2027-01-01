"use client";

// Ein Hinweis, der nur auf Wunsch aufgeht: ⓘ neben dem, was er erklärt, und
// ein Fähnchen mit dem Text — derselbe Mechanismus wie beim Beleg-Chip
// (`useFaehnchen`: am Fenster ausgerichtet, schließt bei Klick daneben und
// mit Escape). Kein Modal, kein Hover-only: Auf dem Handy öffnet ein Tipp.
//
// Anlass (Tim, 05.12.2026): Erklärsätze wie „Der größte Abschnitt ist keine
// einzelne Einnahmequelle …" standen dauerhaft als Absatz zwischen den
// Balken — wer sie einmal gelesen hat, braucht sie nicht jedes Mal.

import { Info } from "lucide-react";
import type { ReactNode } from "react";
import { useFaehnchen } from "@/components/haushalt/source";
import { cn } from "@/lib/utils";

export function Hinweis({ titel, children, className }: {
  /** Wofür der Hinweis steht — für den Screenreader („Hinweis: …"). */
  titel: string;
  children: ReactNode;
  className?: string;
}) {
  const { offen, setOffen, knopf, faehnchen, lage } = useFaehnchen();
  return (
    <span className={cn("relative inline-block align-middle", className)}>
      <button
        ref={knopf}
        type="button"
        onClick={() => setOffen((o) => !o)}
        aria-label={`Hinweis: ${titel}`}
        aria-expanded={offen}
        // 24 px Tippfläche, optisch so klein wie das Zeichen.
        className={cn(
          "-my-1 inline-flex h-6 w-6 items-center justify-center rounded-full text-muted-foreground transition-colors hover:text-foreground",
          offen && "text-primary",
        )}
      >
        <Info className="h-3.5 w-3.5" aria-hidden />
      </button>
      {offen && (
        <span
          ref={faehnchen}
          style={lage}
          role="note"
          // `whitespace-normal`: the ⓘ often sits in a span that must not break
          // (it stays with the last word), and the text would inherit that —
          // one line, cut off at the edge.
          className="fixed z-30 block max-h-[70vh] overflow-y-auto overscroll-contain rounded-xl border border-border bg-card p-3 text-left whitespace-normal text-[12px] font-normal leading-relaxed text-foreground/85 shadow-[0_12px_32px_-10px_rgba(2,32,71,0.28)]"
        >
          {children}
        </span>
      )}
    </span>
  );
}
