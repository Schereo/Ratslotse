/**
 * Erkennt ganze Fragen in Suchfeldern (Beschluss-Suche und ⌘K-Palette),
 * damit ein direkter 1-Klick-Einstieg zu „Frag den Rat“ angeboten wird, statt
 * eine fertige Frage ungelenk in „Was wurde zu ‚…‘ entschieden?“ einzupacken.
 */
const QUESTION_START =
  /^\s*(?:was|wer|wen|wem|wie|wann|wo|woher|wohin|warum|wieso|weshalb|welch\w*|gibt\s+es|gab\s+es|hast\s+du|habt\s+ihr|hat\s+(?:der|die|das)|kann|können|darf|wurde|wurden|wird|werden|ist\s+|sind\s+)\b/i;

export function isQuestion(raw: string): boolean {
  const q = raw.trim().replace(/\s+/g, " ");
  if (!q) return false;
  const words = q.split(" ");
  if (q.endsWith("?")) return words.length >= 2;
  return words.length >= 3 && QUESTION_START.test(q);
}

const QUESTION_FILLERS = new Set([
  "was", "wer", "wen", "wem", "wie", "wann", "wo", "woher", "wohin", "warum",
  "wieso", "weshalb", "welche", "welcher", "welches", "welchen", "gibt", "gab",
  "es", "hat", "haben", "hatte", "hast", "habt", "du", "ihr", "ist", "sind",
  "war", "waren", "wird", "werden", "wurde", "wurden", "kann", "können", "darf",
  "der", "die", "das", "des", "dem", "den", "ein", "eine", "einer", "eines",
  "einem", "einen", "und", "oder", "in", "im", "am", "an", "auf", "aus", "bei",
  "mit", "nach", "von", "vom", "zu", "zum", "zur", "für", "über", "unter",
  "vor", "gegen", "schon", "noch", "passiert", "neue", "neuen", "alten", "alte",
]);

/** Zieht bei einer erkannten Frage nur die inhaltlichen Wörter fürs
 *  Hervorheben im Treffertext heraus — verhindert, dass „es“ mitten in
 *  „Landesregierung“ gelb markiert wird. */
export function highlightQueryFor(raw: string, corrected?: string | null): string {
  if (corrected) return corrected;
  if (!isQuestion(raw)) return raw;
  const kept = raw
    .replace(/[?!.,;:„“"()]/g, " ")
    .split(/\s+/)
    .filter((w) => w.length >= 3 && !QUESTION_FILLERS.has(w.toLowerCase()));
  return kept.join(" ");
}

/** Beginnt wie eine Frage, ist aber noch keine („Was kostet"). Eine Suche beim
 *  Tippen wartet dann auf das nächste Wort: Bis dahin stehen nur Füllwörter da,
 *  und „nichts gefunden" wäre die Antwort auf einen halben Satz. */
export function beginntWieFrage(raw: string): boolean {
  return QUESTION_START.test(raw) && !isQuestion(raw);
}
