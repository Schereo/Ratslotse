/* Design 28a/R1: JEDES Wort der Eingabe, an JEDER Fundstelle markieren.
   Vorher wurde nur das erste, wörtliche Vorkommen der GANZEN Eingabe getroffen —
   bei „radwege innenstadt" also nie eines, weil die beiden Wörter nirgends
   zusammenhängend stehen. Die Karte war der Treffer, sah aber aus wie keiner,
   und genau daran entstand der Eindruck, die Suche funktioniere nicht.
   Ein-Zeichen-Wörter bleiben außen vor: Die markierten sonst halbe Sätze. */
function highlightRegex(query: string): RegExp | null {
  const words = query
    .trim()
    .split(/\s+/)
    .filter((w) => w.length >= 2)
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .sort((a, b) => b.length - a.length); // längere zuerst → keine Teiltreffer
  if (words.length === 0) return null;
  return new RegExp(`(${words.join("|")})`, "gi");
}

export function Highlight({ text, query }: { text: string; query: string }) {
  const re = query.trim() && text ? highlightRegex(query) : null;
  if (!re || !text) return <>{text}</>;
  const parts = text.split(re);
  if (parts.length === 1) return <>{text}</>;
  return (
    <>
      {parts.map((part, i) =>
        // split() mit Capture-Group liefert die Treffer an ungeraden Positionen.
        i % 2 === 1 ? (
          <mark key={i} className="rounded bg-amber-200 px-0.5 text-foreground dark:bg-amber-700/60">
            {part}
          </mark>
        ) : (
          part
        ),
      )}
    </>
  );
}
