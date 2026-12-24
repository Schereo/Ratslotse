/** Welche Bremse hat eine Frage an „Frag den Rat“ gestoppt?
 *
 *  Zwei Bremsen antworten mit 429: das Fenster (10 Fragen in 10 Minuten,
 *  `app.ratelimit.qa_limiter`) und seit 10/2026 das Tageskontingent
 *  (`council.qa.TAGES_KONTINGENT`). Unterscheiden lassen sie sich nur am
 *  Satz, den der Server schickt: Das Kontingent beginnt mit „Für heute“
 *  (`qa.KONTINGENT_TEXT`). Ein Kopf wie `Retry-After` taugt dafür nicht —
 *  das Web liest die API über Origin-Grenzen, und dort sieht es ihn nicht.
 *
 *  Beim Fenster lohnt „Nochmal versuchen“ in ein paar Minuten, beim
 *  Kontingent erst morgen — deshalb zwei Karten.
 */
export function limitArt(detail: unknown): "tag" | "limit" {
  return typeof detail === "string" && detail.trimStart().startsWith("Für heute") ? "tag" : "limit";
}

/** So lang darf eine Frage sein — an Lotti (`council.assistant.QUESTION_MAX`)
 *  und an „Frag den Rat“ (`QA_FRAGE_MAX`, dort still gekappt).
 *
 *  **Hier gespiegelt, weil der Server sonst still ablehnt.** Bis 03.10.2026
 *  kannte das Eingabefeld keine Grenze: Eine längere Frage kam als 422
 *  zurück, das Fenster schrieb „Dazu kann ich gerade nichts sagen.“, und die
 *  Frage war weg. Das Feld schneidet jetzt bei derselben Zahl ab, und der
 *  Zähler erscheint, bevor es so weit ist. */
export const FRAGE_MAX = 300;

/** Ab so vielen Zeichen zeigt das Feld den Zähler — vorher wäre er Rauschen. */
export const FRAGE_ZAEHLER_AB = 240;

/** „262/300“ nahe der Grenze, sonst `null`. Gezählt in Zeichen, nicht in
 *  UTF-16-Einheiten — wie Pydantic auf dem Server: Ein Emoji ist EIN Zeichen. */
export function frageZaehler(frage: string): string | null {
  const n = [...frage].length;
  return n >= FRAGE_ZAEHLER_AB ? `${n}/${FRAGE_MAX}` : null;
}
