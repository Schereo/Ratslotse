"use client";

// <ResearchOffer> — unter der Antwort zu einem langen Vorgang die Gründliche
// Recherche anbieten (Plan „Akte“, Idee vom 03.10.2026).
//
// WARUM: Am Gold-Set nennt die Recherche bei denselben Vorgangsfragen deutlich
// mehr Pflichtfakten als die kurze Antwort (63,7 % gegen rund 51–56 %); sie
// schreibt aus, was die kurze Antwort im Kontext hat und weglässt. Der Abstand
// ist am größten, wo viel Stoff liegt.
//
// WANN, entscheidet das Backend (council/akte_suche.py, research_offer): ab
// sechs Stationen im Verlauf, nicht bei einer engen Zahlfrage. Hier wird nur
// dargestellt. Ob jemand annimmt, zählt die Nutzungsstatistik
// (research_offer_shown / research_offer_taken).
//
// Bis 12/2026 war das eine eigene Karte mit drei Zeilen Text: in 60 Tagen
// 23-mal gezeigt, einmal angenommen. Jetzt ist das Angebot die letzte Zeile
// in „Mehr dazu“ (`answer-blocks.tsx`).

import { ArrowRight, FlaskConical } from "lucide-react";

import { ROW_CLASS } from "@/components/answer-blocks";
import { cn } from "@/lib/utils";

export type ResearchOfferData = { stations: number; span: string };

export function ResearchOffer({ offer, frei, onStart }: {
  offer: ResearchOfferData; frei?: number | null; onStart: () => void;
}) {
  return (
    // Nicht „Gründlich recherchieren": So heißt der Umschalter im Eingabefeld,
    // der erst die NÄCHSTE Frage betrifft. Dieser Knopf legt sofort los.
    <button type="button" onClick={onStart}
      title={`${offer.stations} Stationen${offer.span ? ` über ${offer.span}` : ""}: Die Gründliche Recherche liest sie alle${frei != null ? ` · noch ${frei} heute` : ""}`}
      className={cn(ROW_CLASS, "text-primary")}>
      <FlaskConical className="h-4 w-4 shrink-0" aria-hidden />
      <span className="font-medium">Bericht recherchieren</span>
      <span className="min-w-0 flex-1 text-right text-[12px] text-muted-foreground">~1 Min</span>
      <ArrowRight className="h-4 w-4 shrink-0" aria-hidden />
    </button>
  );
}
