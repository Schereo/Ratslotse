/**
 * Was die Gründliche Recherche gerade tut — die Schritte des Nachfassens.
 *
 * Der Server schickt je Schritt zwei Rahmen (`type: "step"`): `text` öffnet
 * einen Eintrag („Mir fehlt noch der Stand von 2026 …“), `detail` ohne `text`
 * ist das Ergebnis des zuletzt geöffneten („2 weitere Beschlüsse“). Derselbe
 * Rahmen wie beim Suchweg von „Frag den Rat“ — die Texte baut der Server, ein
 * neuer Schritt braucht also kein Client-Release.
 */
export type RechercheSchritt = { text: string; detail?: string };

export function schritteWeiter(
  liste: RechercheSchritt[], msg: Record<string, unknown>,
): RechercheSchritt[] {
  const text = typeof msg.text === "string" ? msg.text.trim() : "";
  const detail = typeof msg.detail === "string" ? msg.detail.trim() : "";
  if (text) return [...liste, detail ? { text, detail } : { text }];
  if (!detail || liste.length === 0) return liste;
  // Ein Ergebnis gehört zum zuletzt geöffneten Eintrag — auch wenn der schon
  // eines hat (der Server korrigiert sich dann).
  return [...liste.slice(0, -1), { ...liste[liste.length - 1], detail }];
}

/** Läuft der letzte Schritt noch (geöffnet, ohne Ergebnis)? */
export function schrittLaeuft(liste: RechercheSchritt[]): boolean {
  return liste.length > 0 && liste[liste.length - 1].detail == null;
}

/** Soviel darf das Gesprächsende unter dem Fensterrand liegen, damit die Ansicht
 *  einem neuen Schritt noch folgt (px). */
export const FOLGE_ABSTAND = 320;

/**
 * Soll die Ansicht dem neuen Schritt folgen? Nur, wer das Ende noch im Blick
 * hat: Wer hochgescrollt hat, liest gerade etwas anderes und wird nicht
 * weggezogen. `endeOben` ist die Oberkante der Endmarke im Fenster.
 */
export function folgtDemEnde(endeOben: number, fensterHoehe: number): boolean {
  return endeOben - fensterHoehe < FOLGE_ABSTAND;
}
