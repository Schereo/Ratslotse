/* Ergebnisse je Tagesordnungspunkt: aus dem Protokoll und, solange es fehlt,
   vorläufig aus der Übertragung. Reine Rechnung — die Tagesordnung, die
   Sitzungsseite, die Sitzungsliste und „Mitlesen" zeichnen nur, was hier
   herauskommt (vorher stand das in `components/tagesordnung.tsx`). */

import type { DecisionOutcome, SessionDetail, VideoResult } from "@/lib/types";

/* TOP-Nummern zusammenführen. Die Tagesordnung führt sie mit Sichtbarkeits-
   Präfix („Ö 6.1", „N 12"), das Protokoll ohne („6.1") — ein direkter Vergleich
   trifft deshalb NIE. Der Ergebnis-Punkt an der TOP-Zeile war damit von Anfang
   an tot, und der Beschluss-Link aus 28a/S1 hätte dasselbe Schicksal geteilt.
   Nichtöffentliche Punkte bleiben außen vor: „N 5" und „Ö 5" fielen sonst auf
   denselben Schlüssel, und der öffentliche Beschluss landete an der falschen
   Zeile. */
export const topKey = (n: string | null | undefined) => (n ?? "").replace(/^\p{L}+\s+/u, "").trim();
/* Schlüssel für Video-Ergebnisse: wie `topKey`, aber es fallen NUR die
   amtlichen Ö/N-Marker weg. Dringlichkeitsanträge zählen eigenständig —
   „DZT 1" ist nicht „Ö 1". `topKey` verkürzte beide auf „1" und hängte das
   Ergebnis des Antrags an „Feststellung der Beschlussfähigkeit" (02.09.2026);
   spiegelt `videos.strip_prefix` im Backend. */
export const videoKey = (n: string | null | undefined) => (n ?? "").replace(/^[ÖN]\s+/iu, "").trim();

/** Ergebnis-Punkt und Beschluss-Link je TOP, aus den Protokoll-Beschlüssen der
 *  Sitzung — und die vorläufigen Video-Ergebnisse für die TOPs, die noch
 *  keinen haben. Eine Schleife, drei Karten: Alle Ansichten der Tagesordnung
 *  brauchen exakt diese drei.
 *
 *  **Mit Protokoll gibt es nichts Vorläufiges mehr.** Bis 12/2026 galt die
 *  Regel je Punkt, und dann blieb nach dem Protokoll übrig, was es nie
 *  abdeckt: die Formalien („Genehmigung der Tagesordnung"), ein im Protokoll
 *  umnummerierter Dringlichkeitsantrag („DZT 1" steht dort als 10.5) und ein
 *  abgesetzter Punkt. Die Seite trug deshalb Wochen nach dem Protokoll noch
 *  „Vorläufig · aus der Videoaufzeichnung", während „Heute" das Protokoll
 *  meldete (Rat 26.10.2026, ksinr 4708). Das Backend schickt die
 *  Video-Ergebnisse weiter immer mit; ob sie zählen, ist eine Anzeigefrage. */
export function ergebnisseJeTop(detail: SessionDetail | undefined) {
  const outcomeByItem: Record<string, DecisionOutcome | null> = {};
  const decisionByItem: Record<string, number> = {};
  const joint: [string, NonNullable<SessionDetail["decisions"]>[number]][] = [];
  for (const dec of detail?.decisions ?? []) {
    if (dec.kind === "decision" && dec.item_number) {
      if (dec.item_number.includes("/")) {
        for (const nr of dec.item_number.split("/")) joint.push([topKey(nr), dec]);
        continue;
      }
      const key = topKey(dec.item_number);
      outcomeByItem[key] = dec.outcome;
      decisionByItem[key] ??= dec.id;
    }
  }
  // "7.6/7.8": one vote on two items. An item's own decision comes first, as
  // on the item page (`decision_of_item`).
  for (const [key, dec] of joint) {
    if (decisionByItem[key] !== undefined) continue;
    outcomeByItem[key] = dec.outcome;
    decisionByItem[key] = dec.id;
  }
  const videoByItem: Record<string, VideoResult> = {};
  if (!detail?.has_protocol) {
    for (const v of detail?.video_results ?? []) {
      const key = videoKey(v.item_number);
      if (!(key in outcomeByItem)) videoByItem[key] ??= v;
    }
  }
  return { outcomeByItem, decisionByItem, videoByItem };
}
