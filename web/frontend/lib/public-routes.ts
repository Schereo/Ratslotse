// Welche Seiten sich ohne Konto lesen lassen.
//
// Teilen ist die Kernhandlung der App — aber wer einen weitergereichten Link
// öffnete, sah zuerst das Registrierungsformular, bevor er überhaupt wusste,
// worum es geht. Das schreckt genau die Leute ab, die man gewinnen will.
//
// Öffentlich sind deshalb die Detailseiten, für die es Teilen-Knöpfe und
// Link-Vorschauen gibt. Stöbern, Suche, Dashboard, eigene Themen und alles
// Persönliche bleiben hinter der Anmeldung — die Liste hier ist die
// Frontend-Hälfte einer Grenze, die das Backend eigenständig durchsetzt
// (`optional_user` in web/backend/app/deps.py). Ein Eintrag hier allein macht
// nichts sichtbar; ohne offenen Endpunkt bliebe die Seite leer.

import { useEffect, useState } from "react";

/** Pfade (ohne Query), die auch ohne Anmeldung eine Ansicht zeigen. */
export const OEFFENTLICHE_PFADE = [
  "/council/decision",
  "/council/sitzung",
  // Ein Punkt der Sitzung (Schalter `punkt-seite`) — geteilt wie die Sitzung.
  "/council/punkt",
  // Mitlesen (Schalter `mitlesen`) — eine laufende Sitzung zum Weiterreichen.
  "/council/sitzung/mitlesen",
  "/council/thema",
  "/council/person",
  // Die Wege dorthin (12/2026): das Ratsarchiv (Gremien → Sitzungen) und die
  // Stichwortsuche ohne Konto. Die Suche der App mit ihren Filtern bleibt
  // hinter der Anmeldung (`/api/council/decisions`); öffentlich ist nur
  // `/api/council/public-search`.
  "/council/archiv",
  "/suche",
  // The word search of the page "Trends" on its own (Tim, 28.12.2026): the
  // rest of the analysis stays behind the account. Open endpoints:
  // `/api/council/trends/word…`. Signed in, the proxy leads to the page itself.
  "/analyse",
  // Die Wahlen (seit 10/2026 in der App-Hülle, vorher eigene Vollbild-Seiten):
  // öffentliche Zahlen, ohne Konto lesbar wie vorher. Die Endpunkte dahinter
  // sind offen (`/api/wahlen`, `/api/wahlabend…`).
  "/wahlen",
  "/wahlabend",
  "/wahlabend/stichwahl",
  "/wahlabend/ob",
  // Der Haushalt (seit 12/2026, Tims Entscheidung 04.12.2026): öffentlich wie
  // Beschlüsse und Sitzungen — die Zahlen sind Veröffentlichungen der Stadt,
  // und die App verlinkt hierher, wo man im Browser meist nicht angemeldet
  // ist. Die Endpunkte dahinter (`/api/council/budget…`) sind offen. Jede
  // Seite einzeln, wie alles hier: kein Präfix-Vergleich.
  "/haushalt",
  "/haushalt/bereich",
  "/haushalt/einnahmen",
  "/haushalt/investitionen",
  "/haushalt/konzern",
  "/haushalt/labor",
  "/haushalt/mitreden",
  "/haushalt/personal",
  "/haushalt/pflicht",
  "/haushalt/plan-ist",
  "/haushalt/produkte",
  "/haushalt/pruefung",
  "/haushalt/schulden",
  "/haushalt/steuer",
  "/haushalt/vergleich",
  // „Mein Viertel" (/viertel, /karte) stand hier bis 09/2026. Seit dem Umzug
  // auf die vereinte Karte liegt es hinter der Anmeldung (Tims Entscheidung
  // 07.09.2026, STADTKARTE-PLAN.md): Ein geteilter Tafel-Link führt zur
  // Anmeldung und mit `?weiter=` zurück zur Karte.
] as const;

/** Ist dieser Pfad ohne Konto lesbar? */
export function istOeffentlich(pfad: string | null | undefined): boolean {
  if (!pfad) return false;
  // Mit und ohne Schluss-Schrägstrich — beide Schreibweisen müssen treffen
  // (s. `pfad` in lib/utils.ts).
  const p = pfad.length > 1 && pfad.endsWith("/") ? pfad.slice(0, -1) : pfad;
  return (OEFFENTLICHE_PFADE as readonly string[]).includes(p);
}

/** Ein Rücksprungziel, dem man folgen darf.
 *
 *  Nur seiteneigene Pfade: `//fremde.example` und `https://…` sind für den
 *  Browser Weiterleitungen nach außen, und ein Ziel aus der Adresszeile ist
 *  fremde Eingabe. Alles andere wird verworfen, nicht repariert.
 */
export function sicheresZiel(roh: string | null | undefined): string | null {
  if (!roh) return null;
  if (!roh.startsWith("/")) return null;
  // Steuerzeichen und Backslash gar nicht erst auflösen: Der URL-Parser des
  // Browsers wirft Tab und Zeilenumbruch weg, aus `/\t/evil.example` wird
  // so `//evil.example` — vorbei an der Prüfung auf `//` (10/2026).
  if (/[\u0000-\u001F\u007F\\]/.test(roh)) return null;
  if (roh.startsWith("//")) return null;
  // Zweite Linie: so auflösen, wie der Browser es täte, und nur dann folgen,
  // wenn das Ziel auf derselben Seite bleibt.
  const basis = "https://ratslotse.invalid";
  try {
    if (new URL(roh, basis).origin !== basis) return null;
  } catch {
    return null;
  }
  return roh;
}

/** Aktuellen Pfad samt Query als Rücksprungziel verpacken. */
export function mitRuecksprung(ziel: "/login" | "/register", weiter: string): string {
  return `${ziel}?weiter=${encodeURIComponent(weiter)}`;
}

/** Wohin nach erfolgreicher An- oder Abmeldung?
 *
 *  Wer sich von einem geteilten Beschluss aus anmeldet, will zurück zu diesem
 *  Beschluss und nicht aufs Dashboard. Bewusst erst beim Absenden aus der
 *  Adresszeile gelesen statt über `useSearchParams`: Der Hook zwingt die Seite
 *  in eine Suspense-Grenze.
 */
export function zielNachAnmeldung(): string {
  if (typeof window === "undefined") return "/dashboard";
  const weiter = new URLSearchParams(window.location.search).get("weiter");
  return sicheresZiel(weiter) ?? "/dashboard";
}

/** Das eigene `?weiter=` als anhängbares Suffix — für die Querverweise zwischen
 *  Anmelden und Registrieren.
 *
 *  Ohne das verliert man das Ziel beim ersten Klick: Wer von einem geteilten
 *  Beschluss auf „Anmelden" geht und dort merkt, dass er noch kein Konto hat,
 *  landet nach dem Umweg über „Registrieren" sonst wieder auf dem Dashboard.
 *  Nach dem Mounten gelesen, damit das Vorrendern nichts einbackt.
 */
export function useWeiterSuffix(): string {
  const [suffix, setSuffix] = useState("");
  useEffect(() => {
    const weiter = sicheresZiel(new URLSearchParams(window.location.search).get("weiter"));
    setSuffix(weiter ? `?weiter=${encodeURIComponent(weiter)}` : "");
  }, []);
  return suffix;
}
