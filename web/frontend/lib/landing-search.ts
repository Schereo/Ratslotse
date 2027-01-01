/** Rechnung hinter dem Suchfeld der Startseite (`components/landing/search-field.tsx`),
 *  ohne React: was die Vorschau zeigt, wenn die Antwort der offenen Suche da ist. */
import { ohneRisErgebnis } from "@/lib/ris-titel";
import type { ApiAntwort } from "@/lib/vertrag";

export type SearchAnswer = ApiAntwort<"/council/public-search">;
type Decision = SearchAnswer["decisions"][number];

const falten = (s: string) => s.toLowerCase().replace(/ß/g, "ss").replace(/\s+/g, " ").trim();

/** Derselbe Titel, oder einer setzt den anderen fort. Kurze zählen nur ganz:
 *  „Haushalt" ist nicht dasselbe wie „Haushaltssatzung 2026". */
const derselbe = (a: string, b: string) =>
  a === b || (Math.min(a.length, b.length) >= 20 && (a.startsWith(b) || b.startsWith(a)));

/** Ein Vorgang steht im Ausschuss und im Rat, oft mehrfach und mit längerem
 *  Titel („… – Satzungsbeschluss"): In einer Vorschau mit drei Zeilen zählt er
 *  einmal, mit der Station, die zuerst kommt. */
export function verschiedeneBeschluesse(decisions: readonly Decision[], n: number): (Decision & { title: string })[] {
  const gesehen: string[] = [];
  const out: (Decision & { title: string })[] = [];
  for (const d of decisions) {
    const title = ohneRisErgebnis(d.title ?? "").replace(/\s{2,}/g, " ");
    const schluessel = falten(title).replace(/[^\p{L}\p{N}]/gu, "");
    if (!schluessel || gesehen.some((g) => derselbe(g, schluessel))) continue;
    gesehen.push(schluessel);
    out.push({ ...d, title });
    if (out.length === n) break;
  }
  return out;
}

/** Ob die Antwort auf `vorher` noch stehen darf, während die auf `jetzt` lädt:
 *  nur, wenn eines das andere fortsetzt („Stadion" → „Stadion Kosten"). Unter
 *  „Grundsteuer" standen sonst die Beschlüsse zum Stadion. */
export function setztFort(vorher: string, jetzt: string): boolean {
  const a = falten(vorher), b = falten(jetzt);
  return a.startsWith(b) || b.startsWith(a);
}
