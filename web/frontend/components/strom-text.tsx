"use client";

/**
 * Ein gestreamter Antworttext, gleichmäßig aufgedeckt — in „Frag den Rat"
 * (components/council-qa.tsx) und in Lottis Fenster
 * (components/assistentin/panel.tsx), damit beide gleich schreiben.
 *
 * Die Logik steht in `lib/glatter-text.ts`. Hier steht nur, was beide
 * Ansichten brauchen: die Schreibmarke und die Meldung, ob der Text noch
 * wächst — solange er das tut, halten beide zurück, was unter der Antwort
 * steht. Eine eigene Komponente, damit nur sie je Bild neu zeichnet und nicht
 * die ganze Runde mit Quellen und Bausteinen.
 */
import { useEffect, type ReactNode } from "react";
import { useGlatterText } from "@/lib/glatter-text";

/** Die Schreibmarke: in der Höhe der Schrift, damit sie in der Antwort (17 px)
 *  wie in Lottis Fenster (13,5 px) zur Zeile passt. */
const SCHREIBMARKE = (
  <span aria-hidden
    className="ml-0.5 inline-block h-[1em] w-[0.4em] animate-pulse rounded-[1px] bg-primary align-[-0.15em]" />
);

export function StromText({ text, live, laeuft, sofort, onSchreibt, onBelegt, children }: {
  text: string;
  /** Der Text entsteht gerade vor den Augen der Person (nur beim Einhängen gelesen). */
  live: boolean;
  /** Der Strom liefert noch. */
  laeuft: boolean;
  /** Alles sofort zeigen: Stopp, Fehler. */
  sofort: boolean;
  onSchreibt: (schreibt: boolean) => void;
  /** How far the visible text reaches, up to its last closed bracket — only
   *  called when another one shows, not on every frame. For evidence beside
   *  the text that appears together with its mark. */
  onBelegt?: (bis: number) => void;
  /** Bekommt den sichtbaren Text und die Schreibmarke — die gehört ans Ende
   *  der letzten Zeile (`AntwortText`, Feld `ende`), nicht in eine eigene. */
  children: (sichtbar: string, schreibmarke: ReactNode) => ReactNode;
}) {
  const { sichtbar, schreibt } = useGlatterText(text, { live, laeuft, sofort });
  useEffect(() => { onSchreibt(schreibt); }, [schreibt, onSchreibt]);
  const belegtBis = sichtbar.lastIndexOf("]") + 1;
  useEffect(() => { onBelegt?.(belegtBis); }, [belegtBis, onBelegt]);
  // Löst etwas anderes den Text ab (der Bericht als Bausteine, eine neue
  // Runde im selben Platz), verschwindet diese Komponente mitten im Schreiben
  // — ohne das stünde die Runde für immer auf „beschäftigt".
  useEffect(() => () => onSchreibt(false), [onSchreibt]);
  return <>{children(sichtbar, schreibt ? SCHREIBMARKE : null)}</>;
}
