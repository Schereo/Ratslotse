/**
 * Weihnachtszeit: ob gerade Saison ist und ob die Deko auf diesem Gerät an ist.
 *
 * **Wann:** genau dann, wenn `getMascotTheme()` Weihnachten meldet
 * (1.–26.12.) — dieselbe Regel, nach der Lotti ihre Weihnachtsmütze trägt.
 *
 * **Der Schalter** (Konto → Erscheinungsbild, ⌘K) nimmt Schnee und Eiszapfen
 * weg, nicht Lottis Mütze: Die ist ihr Outfit wie Schal und Sonnenbrille in
 * den anderen Jahreszeiten, und sie bewegt sich nicht über den Inhalt.
 * **Im Browser, nicht im Konto** — aus demselben Grund wie Erscheinungsbild
 * und Lotti-Knopf (lib/lotti-sichtbar.ts): Was am Telefon stört, ist am großen
 * Schirm vielleicht willkommen.
 */
import { getMascotTheme } from "@/lib/mascot-theme";

const SCHLUESSEL = "ratslotse:weihnachtsdeko-aus";

/** Wechselt die Einstellung — alle Hörer dieses Tabs ziehen nach. */
export const DEKO_EVENT = "ratslotse:weihnachtsdeko";

export function istWeihnachtszeit(datum: Date = new Date()): boolean {
  return getMascotTheme(datum).holiday === "christmas";
}

export function dekoAus(): boolean {
  try {
    return localStorage.getItem(SCHLUESSEL) === "1";
  } catch {
    // Privater Modus oder gesperrter Speicher: Dann eben an. Bei reduzierter
    // Bewegung schneit es ohnehin nicht.
    return false;
  }
}

export function setzeDekoAus(aus: boolean): void {
  try {
    if (aus) localStorage.setItem(SCHLUESSEL, "1");
    else localStorage.removeItem(SCHLUESSEL);
  } catch {
    /* egal — die Anzeige folgt trotzdem dem Ereignis */
  }
  window.dispatchEvent(new Event(DEKO_EVENT));
}
