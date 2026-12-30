/** Was nach dem Abmelden nicht im Browser liegen bleiben darf.
 *
 *  Der Tab überlebt das Abmelden — und mit ihm, was das Konto dort
 *  zwischengespeichert hat. Bis 10/2026 sah, wer sich danach im selben Tab
 *  anmeldete, Lottis letzten Verlauf des vorigen Kontos (zweite
 *  Sicherheitsprüfung, F8/F17).
 */

import { einladungenRaeumen } from "@/lib/einladung-merken";
import { clearPending } from "@/lib/note-pending";
import { forgetTarget } from "@/lib/return-target";

/** Gespräche und ihre Zuordnung — gehören dem Konto, nicht dem Tab. */
const GESPRAECHE = [
  "ratslotse:lotti-verlauf",
  "ratslotse:lotti-gespraech",
  "ratslotse:qa-gespraech",
  "ratslotse:qa-hat-gespraeche",
];
/** Der gerettete Entwurf: beim Ablauf der Sitzung behalten (er soll nach der
 *  Anmeldung zurückkommen), beim Abmelden weg. */
const ENTWURF = "ratslotse:entwurf";
/** What the account searched for and opened. It goes with an explicit
 *  sign-out only: until 27.12.2026 the next person at the device found it in
 *  the search. When a session merely runs out, the same person comes back,
 *  and the way back to the last search should still be there. */
const VERLAUF_DAUERHAFT = [
  "ratslotse:recent-searches",
  "ratslotse:recent-decisions",
  // This one lies in localStorage (lib/qa-zuletzt.ts) — the removal from the
  // tab storage above never reached it.
  "ratslotse:qa-hat-gespraeche",
];
const VERLAUF_TAB = ["ratslotse:suche:adresse", "ratslotse:suche:positionen"];
/** Open sections, filters and half-typed fields per page (lib/use-merker.ts). */
const MERKER = "ratslotse:merker:";

function verlaufRaeumen(): void {
  try {
    for (const k of VERLAUF_DAUERHAFT) localStorage.removeItem(k);
  } catch { /* locked storage: nothing in there either */ }
  try {
    for (const k of VERLAUF_TAB) sessionStorage.removeItem(k);
    // Collect first, then delete: removing shifts the positions.
    const merker = Array.from({ length: sessionStorage.length }, (_, i) => sessionStorage.key(i))
      .filter((k): k is string => k != null && k.startsWith(MERKER));
    for (const k of merker) sessionStorage.removeItem(k);
  } catch { /* as above */ }
}

export function kontoDatenRaeumen({ mitEntwurf }: { mitEntwurf: boolean }): void {
  const sitzung = [...GESPRAECHE, ...(mitEntwurf ? [ENTWURF] : [])];
  try {
    for (const k of sitzung) sessionStorage.removeItem(k);
  } catch { /* gesperrter Speicher: dort liegt dann auch nichts */ }
  // Beim Abmelden auch den Notiz-Schlüssel: aus dem Speicher und, falls
  // gemerkt, vom Gerät. (Läuft die Sitzung nur ab, bleibt er — dieselbe
  // Person meldet sich gleich wieder an.)
  if (mitEntwurf) void import("@/lib/notizen").then((m) => m.lock()).catch(() => {});
  // Notizen, die der Server noch nicht hat: verschlüsselt, aber die des Kontos.
  if (mitEntwurf) clearPending();
  if (mitEntwurf) verlaufRaeumen();
  if (mitEntwurf) forgetTarget();
  // Und gemerkte Einladungen zu gemeinsamen Notizen: Ihr Geheimnis öffnet
  // die Notiz für jedes Konto, das es hat.
  if (mitEntwurf) einladungenRaeumen();
}
