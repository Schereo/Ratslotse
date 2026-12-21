/**
 * Eine gestreamte Antwort gleichmäßig aufdecken statt in Schüben.
 *
 * **Warum.** Das Modell liefert nicht Wort für Wort, sondern in Schüben:
 * gemessen am 21.12.2026 (GPT-6 Luna über OpenRouter, 2.400 Zeichen) kamen
 * 50–260 Zeichen auf einmal, dann 100–350 ms nichts — im Mittel rund 600
 * Zeichen je Sekunde. Wer jeden Schub sofort anhängt, zeigt einen halben Satz,
 * eine Pause, wieder einen halben Satz: Die Antwort „stolpert herein" (Tim).
 * Dazu blitzten halbe Auszeichnungen auf — `**FDP` mit Sternchen, `[12` vor
 * dem Belegchip, eine halbe Tabellenzeile —, die einen Moment später zu etwas
 * anderem wurden.
 *
 * **Wie.** Der Text wird etwa mit dem Tempo aufgedeckt, mit dem er im Mittel
 * ankommt, und holt auf, wenn der Rückstand wächst (`tempo`). Gezeigt wird
 * nur bis zur letzten Wortgrenze, und eine Auszeichnung erst, wenn sie
 * vollständig ist (`sichererSchnitt`). Ist der Strom zu Ende, läuft der Rest
 * zügig aus (gut eine halbe Sekunde); der fertige Text steht immer ganz da.
 */
import { useEffect, useRef, useState } from "react";
import { offenesKursiv } from "@/lib/kursiv";

/** Langsamer wird nie aufgedeckt (Zeichen je Sekunde) — sonst kriecht der Anfang. */
const MIN_TEMPO = 80;
/** So weit darf die Anzeige hinter dem Empfangenen liegen, solange der Strom läuft. */
const NACHLAUF_S = 0.45;
/** Nach dem Ende: in dieser Zeit ist der Rest (fast) da. */
const AUSLAUF_S = 0.25;
/** Das mittlere Tempo wird frühestens über diese Spanne gerechnet — der erste Schub allein ergäbe „unendlich". */
const ANLAUF_S = 0.5;
/** Länger hält eine offene Auszeichnung den Text nicht auf — dann ist sie wohl keine. */
const HALTEN_MAX = 200;

/** Anteil des mittleren Zuflusses, mit dem mindestens aufgedeckt wird. */
const ZUFLUSS_ANTEIL = 0.85;

/**
 * Zeichen je Sekunde für den nächsten Schritt: knapp unter dem Tempo, mit dem
 * der Text im Mittel ankommt, und schnell genug, dass der Rückstand in
 * `NACHLAUF_S` (nach dem Ende: `AUSLAUF_S`) aufgeholt wäre.
 *
 * Das „knapp unter" ist Absicht. Wer genau im Mittel aufdeckt, holt den
 * Strom vor jeder längeren Pause des Modells ein und steht dann still
 * (simuliert an den Schüben vom 21.12.: bis 150 ms). Mit 85 % bleibt ein
 * Polster von gut einer Drittelsekunde, das die Pausen überbrückt — die
 * längste Lücke sank auf 50 ms, das Tempo schwankte noch um 15 % statt 21 %,
 * und der Rest stand knapp eine halbe Sekunde nach dem letzten Schub da.
 */
export function tempo(rueckstand: number, zufluss: number, laeuft: boolean): number {
  return Math.max(MIN_TEMPO, ZUFLUSS_ANTEIL * zufluss,
    rueckstand / (laeuft ? NACHLAUF_S : AUSLAUF_S));
}

/**
 * Der Teil von `text[0, bis)`, der jetzt gezeigt werden darf.
 *
 * Solange etwas aussteht (`fertig` falsch oder `bis` vor dem Ende), endet er
 * an einer Wortgrenze und vor jeder Auszeichnung, deren Ende noch fehlt:
 * `**fett`, `*kursiv`, ein Beleg `[12` oder `[A3`, eine Tabellenzeile ohne
 * Zeilenende und eine Zeile, die bisher nur aus `#`, `-` oder `|` besteht.
 * Ist alles da, kommt der Text unverändert zurück — es geht nie etwas verloren.
 */
export function sichererSchnitt(text: string, bis: number, fertig: boolean): string {
  if (bis >= text.length && fertig) return text;
  let ende = Math.max(0, Math.min(bis, text.length));
  // Wortgrenze: Ein Wort, hinter dem noch kein Leerraum steht, kann weitergehen.
  if (ende > 0 && !/\s/.test(text[ende] ?? "")) {
    const vor = text.slice(0, ende).search(/\s\S*$/);
    ende = vor === -1 ? 0 : vor;
  }
  const blockAnfang = (() => {
    const m = [...text.slice(0, ende).matchAll(/\n{2,}/g)].pop();
    return m ? (m.index ?? 0) + m[0].length : 0;
  })();
  const block = text.slice(blockAnfang, ende);

  // Fett: Eine ungerade Zahl von `**` im Absatz heißt, das letzte ist offen.
  const fett = block.split("**").length - 1;
  if (fett % 2 === 1) {
    const i = block.lastIndexOf("**");
    if (block.length - i <= HALTEN_MAX) ende = blockAnfang + i;
  }
  // Kursiv: nur in der letzten Zeile, wie der Renderer (lib/kursiv.ts).
  const zeileAnfang = text.lastIndexOf("\n", ende - 1) + 1;
  const kursiv = offenesKursiv(text.slice(zeileAnfang, ende));
  if (kursiv !== -1 && ende - (zeileAnfang + kursiv) <= HALTEN_MAX) ende = zeileAnfang + kursiv;
  // Beleg: `[` mit Ziffer oder `A` dahinter (oder noch nichts) und ohne `]`.
  const klammer = ende > 0 ? text.lastIndexOf("[", ende - 1) : -1;
  if (klammer !== -1 && klammer >= blockAnfang && ende - klammer <= HALTEN_MAX
      && !text.slice(klammer, ende).includes("]")
      && (klammer + 1 >= ende || /[\dA]/.test(text[klammer + 1]))) {
    ende = klammer;
  }
  // Zeilenanfang: eine Tabellenzeile erst mit ihrem Ende, ein Kopf, ein
  // Listenpunkt erst mit dem ersten Wort.
  const zeile = text.lastIndexOf("\n", ende - 1) + 1;
  const rest = text.slice(zeile, ende);
  const zeileZuEnde = text[ende] === "\n" || (fertig && ende >= text.length);
  if ((rest.trimStart().startsWith("|") && !zeileZuEnde) || /^\s*(#{1,6}|[-*]|\|)?\s*$/.test(rest)) {
    ende = zeile;
  }
  return text.slice(0, ende).trimEnd();
}

/**
 * Den Text einer laufenden Antwort gleichmäßig aufdecken.
 *
 * `live`: Der Text entsteht gerade vor den Augen der Person — dann beginnt
 * die Anzeige bei null. Ein geladenes Gespräch steht sofort ganz da.
 * `laeuft`: Der Strom liefert noch. `sofort`: alles zeigen (Stopp, Fehler).
 *
 * Wächst der Text, ohne dass je ein Strom lief (ein geladener Stand), oder ist
 * das Fenster verdeckt, steht er sofort ganz da — Aufdecken, das niemand
 * sieht, hielte nur die Bausteine darunter auf.
 */
export function useGlatterText(text: string, { live, laeuft, sofort = false }: {
  live: boolean; laeuft: boolean; sofort?: boolean;
}): { sichtbar: string; schreibt: boolean } {
  const [bis, setBis] = useState(() => (live ? 0 : text.length));
  const pos = useRef(bis);
  const liefJe = useRef(laeuft);
  const zufluss = useRef<{ t: number; laenge: number } | null>(null);
  const vorher = useRef(text);

  useEffect(() => {
    if (laeuft) liefJe.current = true;
    const alt = vorher.current;
    vorher.current = text;
    if (!text.startsWith(alt)) {
      // Neu angesetzt (`replace`): ab dem gemeinsamen Anfang weiter.
      let i = 0;
      while (i < alt.length && i < text.length && alt[i] === text[i]) i++;
      pos.current = Math.min(pos.current, i);
      zufluss.current = null;
    }
    if (text.length > alt.length && !zufluss.current) {
      zufluss.current = { t: performance.now(), laenge: alt.length };
    }
    const verdeckt = typeof document !== "undefined" && document.visibilityState === "hidden";
    if (sofort || verdeckt || (!liefJe.current && !laeuft)) {
      pos.current = text.length;
      setBis(text.length);
      return;
    }
    if (pos.current >= text.length) {
      setBis(text.length);
      return;
    }
    let frame = 0;
    let zuletzt = performance.now();
    const schritt = (jetzt: number) => {
      const dt = Math.min(jetzt - zuletzt, 100) / 1000;
      zuletzt = jetzt;
      const z = zufluss.current;
      const mittel = z ? (text.length - z.laenge) / Math.max((jetzt - z.t) / 1000, ANLAUF_S) : 0;
      const neu = Math.min(text.length,
        pos.current + tempo(text.length - pos.current, mittel, laeuft) * dt);
      const vorherSichtbar = sichererSchnitt(text, Math.floor(pos.current), !laeuft).length;
      pos.current = neu;
      if (sichererSchnitt(text, Math.floor(neu), !laeuft).length !== vorherSichtbar
          || neu >= text.length) {
        setBis(Math.floor(neu));
      }
      if (neu < text.length) frame = requestAnimationFrame(schritt);
    };
    frame = requestAnimationFrame(schritt);
    return () => cancelAnimationFrame(frame);
  }, [text, laeuft, sofort]);

  const fertig = !laeuft && bis >= text.length;
  return {
    sichtbar: sichererSchnitt(text, bis, !laeuft),
    schreibt: laeuft || !fertig,
  };
}
