/** Was nach dem Abmelden nicht im Browser liegen bleiben darf.
 *
 *  Der Tab überlebt das Abmelden — und mit ihm, was das Konto dort
 *  zwischengespeichert hat. Bis 10/2026 sah, wer sich danach im selben Tab
 *  anmeldete, Lottis letzten Verlauf des vorigen Kontos (zweite
 *  Sicherheitsprüfung, F8/F17).
 */

import { einladungenRaeumen } from "@/lib/einladung-merken";
import { clearPending } from "@/lib/note-pending";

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
  // Und gemerkte Einladungen zu gemeinsamen Notizen: Ihr Geheimnis öffnet
  // die Notiz für jedes Konto, das es hat.
  if (mitEntwurf) einladungenRaeumen();
}
