// Zwei Haushaltsjahre Bereich für Bereich nebeneinander — für den Vergleich
// auf der Übersicht (components/haushalt/gegenbalken.tsx).
//
// Ein Bereich wird über seinen TEILHAUSHALT zugeordnet, nicht über den Namen:
// Teilhaushalt 12 hieß 2025 „Schule und Bildung" und heißt im Entwurf 2027
// „Schule, Bildung und Sport" — der Name allein fände kein Gegenstück, und der
// Vergleich zeigte zwei halbe Bereiche. Woher die Nummer kommt: aus dem
// Bereichs-Wörterbuch (`bereichKanon`) für die bekannten Namen, beim Entwurf
// aus dessen eigener Liste (`areas[].sub_budget_no`), die auch neue Namen
// kennt.

import { bereichKanon } from "@/lib/haushalt-bereiche";
import type { HaushaltZeile } from "@/lib/haushalt";

/** Name → Teilhaushalt, wo eine Quelle ihn mitbringt (der Entwurf). */
export type Teilhaushalte = Record<string, number>;

/** Der Schlüssel, über den ein Bereich in einem anderen Jahr wiedergefunden
 *  wird: der Teilhaushalt, sonst der Name selbst. */
export function bereichSchluessel(area: string, thh?: Teilhaushalte | null): string {
  const nr = thh?.[area] ?? bereichKanon(area).sub_budget;
  return nr != null ? `thh:${nr}` : `name:${area.trim()}`;
}

/** Das Gegenstück eines Bereichs im Vergleichsjahr — oder `null`, wenn es
 *  dort keinen Bereich mit diesem Teilhaushalt gab. */
export function gegenstueck(
  area: string, thh: Teilhaushalte | null | undefined,
  vorher: HaushaltZeile[], thhVorher: Teilhaushalte | null | undefined,
): HaushaltZeile | null {
  const k = bereichSchluessel(area, thh);
  return vorher.find((z) => z.is_total !== 1 && bereichSchluessel(z.area, thhVorher) === k) ?? null;
}

/** Die Segmente des Vergleichsjahres in der Reihenfolge des gezeigten: Wer
 *  den schmalen Balken unter den breiten legt, findet jeden Bereich an
 *  derselben Stelle der Reihe und in derselben Farbe (`index` = Platz im
 *  gezeigten Jahr). Bereiche, die es nur im Vergleichsjahr gab, stehen am
 *  Ende und tragen `index: null`. */
export function inReihenfolge<T extends { z: HaushaltZeile }>(
  jetzt: T[], thh: Teilhaushalte | null | undefined,
  vorher: T[], thhVorher: Teilhaushalte | null | undefined,
): { eintrag: T; index: number | null }[] {
  const platz = new Map(jetzt.map((e, i) => [bereichSchluessel(e.z.area, thh), i]));
  const mit = vorher.map((eintrag) => ({
    eintrag, index: platz.get(bereichSchluessel(eintrag.z.area, thhVorher)) ?? null,
  }));
  return [
    ...mit.filter((e) => e.index != null).sort((a, b) => (a.index ?? 0) - (b.index ?? 0)),
    ...mit.filter((e) => e.index == null),
  ];
}
