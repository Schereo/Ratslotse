/**
 * Festtage: ob gerade Saison ist und ob die Deko auf diesem Gerät an ist.
 *
 * **Wann:** Weihnachten, wenn `getMascotTheme()` es meldet (1.–26.12.) —
 * dieselbe Regel, nach der Lotti ihre Weihnachtsmütze trägt: Schnee,
 * Eiszapfen, Girlande mit Kugeln. Chanukka nach dem jüdischen Kalender
 * (lib/chanukka.ts): der Leuchter in der Seitenleiste. Die beiden fallen oft
 * zusammen, aber nicht immer (2027 endet Chanukka am 1. Januar).
 *
 * **Der Schalter** (Konto → Erscheinungsbild, ⌘K) nimmt all das weg, nicht
 * Lottis Mütze: Die ist ihr Outfit wie Schal und Sonnenbrille in den anderen
 * Jahreszeiten, und sie bewegt sich nicht über den Inhalt.
 * **Im Browser, nicht im Konto** — aus demselben Grund wie Erscheinungsbild
 * und Lotti-Knopf (lib/lotti-sichtbar.ts): Was am Telefon stört, ist am großen
 * Schirm vielleicht willkommen.
 */
import { getMascotTheme } from "@/lib/mascot-theme";
import { chanukkaAbend } from "@/lib/chanukka";

const SCHLUESSEL = "ratslotse:weihnachtsdeko-aus";

/** Wechselt die Einstellung — alle Hörer dieses Tabs ziehen nach. */
export const DEKO_EVENT = "ratslotse:weihnachtsdeko";

export function istWeihnachtszeit(datum: Date = new Date()): boolean {
  return getMascotTheme(datum).holiday === "christmas";
}

/** Gibt es gerade überhaupt Festtagsdeko — und damit einen Schalter dafür? */
export function istFesttagszeit(datum: Date = new Date()): boolean {
  return istWeihnachtszeit(datum) || chanukkaAbend(datum) !== null;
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
