/**
 * Was die Gründliche Recherche gerade tut — die Schritte des Nachfassens.
 *
 * Der Server schickt je Schritt zwei Rahmen (`type: "step"`): `text` öffnet
 * einen Eintrag („Ich lese die Ratsdebatte zur Finanzierung nach“), `detail`
 * ohne `text` ist das Ergebnis des zuletzt geöffneten („10 Wortbeiträge
 * gelesen“). Es ist derselbe Rahmen wie beim Suchweg von „Frag den Rat“ —
 * gelesen wird er deshalb mit `suchwegWeiter` aus `lib/qa-schritte.ts`,
 * angezeigt mit `SuchwegListe`. Hier steht nur, was die Recherche zusätzlich
 * braucht.
 */
/** Läuft der letzte Schritt noch (geöffnet, ohne Ergebnis)? */
export function schrittLaeuft(liste: { detail?: string }[]): boolean {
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
