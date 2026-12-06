"use client";

import { useChanukkaTag, useWeihnachtsdeko } from "@/components/weihnachten";

/**
 * Festtagsschmuck an der Navigation — im Strich der Menü-Icons, nicht als
 * Bild daneben.
 *
 * Die erste Fassung (12/2026) stellte eine Tannengirlande mit glänzenden
 * Kugeln und einen großen Leuchter in die freie Fläche unten in der
 * Seitenleiste. Tims Urteil: „echt hässlich … es soll stilvoll aussehen, nicht
 * kitschig“, und gemeint war ohnehin „an den Menüpunkten“. Daraus die Regeln:
 *
 * - **Am Bedienelement, nicht daneben.** Zwei kleine Kugeln hängen in der
 *   gleitenden Markierung des aktiven Menüpunkts und fahren mit ihr; eine
 *   feine Goldlinie mit drei Kugeln steht neben der Rubrik „Persönlich“.
 * - **Im Strich der Icons.** Kontur 1,5 px, Fläche nur als Hauch, Gold nur
 *   als Linie. Kein Glanzverlauf, kein Grün, keine Schleifen.
 * - **Bewegung nur als Antwort.** Die Kugeln an der Markierung schwingen
 *   kurz nach, wenn sie fährt (components/gleit-marker.tsx setzt dafür
 *   `data-schwung`), und hängen sonst still.
 * - **Chanukka als Information, nicht als Kulisse**: eine Zeile unter der
 *   Begrüßung auf „Heute“ mit einem Leuchter, der die Kerzen des Tages zeigt.
 *
 * Kugeln und Linie hängen am Schalter „Festtagsdeko“ (lib/weihnachten.ts),
 * die Chanukka-Zeile nicht — sie ist eine Angabe zum Tag wie das Datum davor.
 */

const ROT = "#C8202F";
const GOLD = "#C49A3A";

/** Eine Kugel im Strich der Icons: Faden, Kappe, Kontur mit Hauch Fläche. */
function Kugel({ x, faden, r, farbe }: { x: number; faden: number; r: number; farbe: string }) {
  const cy = faden + 2.6 + r;
  return (
    <>
      <path d={`M${x} 0V${faden}`} className="festkugel-faden" strokeWidth={0.75} />
      <rect x={x - 1.7} y={faden} width={3.4} height={2.6} rx={0.7} fill="none" stroke={GOLD} strokeWidth={1.1} />
      <circle cx={x} cy={cy} r={r} fill={farbe} fillOpacity={0.12} stroke={farbe} strokeWidth={1.5} />
      <path
        d={`M${x - r * 0.55} ${cy - r * 0.15}A${r * 0.6} ${r * 0.6} 0 0 1 ${x - r * 0.1} ${cy - r * 0.6}`}
        stroke={farbe} strokeWidth={1.1} fill="none" strokeLinecap="round" opacity={0.55}
      />
    </>
  );
}

/**
 * Zwei Kugeln für die gleitende Markierung der Seitenleiste — als Kind von
 * `<GleitMarker>`, also mit ihr unterwegs. Jede Kugel schwingt um ihren
 * eigenen Aufhängepunkt (darum je ein eigenes SVG).
 */
export function MarkerKugeln() {
  if (!useWeihnachtsdeko()) return null;
  return (
    <span className="festkugeln" aria-hidden>
      <svg className="festkugel" width={10} height={14} viewBox="-5 0 10 14" style={{ animationDelay: "60ms" }}>
        <Kugel x={0} faden={2} r={3.6} farbe={GOLD} />
      </svg>
      <svg className="festkugel" width={14} height={20} viewBox="-7 0 14 20">
        <Kugel x={0} faden={5} r={5} farbe={ROT} />
      </svg>
    </span>
  );
}

/**
 * Feine Goldlinie mit drei Kugeln, die den Rest einer Rubrik-Zeile füllt.
 * Bleibt in der Höhe der Zeile — die Kugeln reichen nicht in den Menüpunkt
 * darunter, wo rechts Zahlen-Abzeichen stehen. Die Linie dehnt sich mit der
 * Breite; die Kugeln sind eigene, nicht gedehnte Bilder auf ihr.
 */
const RUBRIK_KUGELN: [number, number, number, string][] = [
  // Anteil der Breite, Faden, Radius, Farbe
  [0.3, 1.5, 3.6, ROT], [0.56, 3.5, 3.2, GOLD], [0.82, 1, 3.6, ROT],
];

export function RubrikGirlande() {
  if (!useWeihnachtsdeko()) return null;
  // Die Linie: von y 6 an den Enden durch einen Bogen mit 1,75 Durchhang.
  const yLinie = (t: number) => 6 + 7 * t * (1 - t);
  return (
    <span aria-hidden className="pointer-events-none relative ml-2 h-4 min-w-0 flex-1">
      <svg className="absolute inset-0 h-full w-full overflow-visible" viewBox="0 0 100 16" preserveAspectRatio="none">
        <path d="M0 6Q50 9.5 100 6" fill="none" stroke={GOLD} strokeOpacity={0.75} strokeWidth={1} vectorEffect="non-scaling-stroke" />
      </svg>
      {RUBRIK_KUGELN.map(([t, faden, r, farbe]) => (
        <svg
          key={t} className="absolute overflow-visible" width={10} height={16} viewBox="-5 0 10 16"
          style={{ left: `calc(${t * 100}% - 5px)`, top: yLinie(t) - 0.5 }}
        >
          <Kugel x={0} faden={faden} r={r} farbe={farbe} />
        </svg>
      ))}
    </span>
  );
}

/**
 * Chanukka-Leuchter als Icon: acht Arme in vier Bögen, der Diener (Schamasch)
 * erhöht in der Mitte, Kerzen von rechts nach links aufgestellt — am Tag `n`
 * brennen die `n` rechten. Gold als Linie, die Flammen als Punkte.
 */
export function ChanukkaZeichen({ tag, className }: { tag: number; className?: string }) {
  const plaetze = [-21, -15, -9, -3, 3, 9, 15, 21];
  return (
    <svg aria-hidden className={className} viewBox="-25 -17 50 35" fill="none" strokeLinecap="round">
      <g stroke={GOLD} strokeWidth={1.6}>
        {[0, 1, 2, 3].map((i) => {
          const l = plaetze[i];
          const r = plaetze[7 - i];
          const tief = 6 + -l * 0.42;
          return <path key={i} d={`M${l} 0C${l} ${tief.toFixed(1)} ${r} ${tief.toFixed(1)} ${r} 0`} />;
        })}
        <path d="M0 -6V16M-6 16H6" />
      </g>
      {plaetze.map((x, i) => (i >= 8 - tag ? (
        <g key={x}>
          <path d={`M${x} -1V-5`} stroke="#4C7FD6" strokeWidth={1.6} />
          <circle cx={x} cy={-7.6} r={1.5} fill="#F0A81D" />
        </g>
      ) : null))}
      <path d="M0 -7V-11" stroke="#9FB3CC" strokeWidth={1.6} />
      <circle cx={0} cy={-13.6} r={1.5} fill="#F0A81D" />
    </svg>
  );
}

/** „· [Leuchter] Chanukka, 2. Tag“ — hinter dem Datum auf „Heute“, sonst nichts. */
export function ChanukkaZeile() {
  const tag = useChanukkaTag();
  if (tag === null) return null;
  // Zusammen bleiben nur Leuchter und Wort; davor und nach dem Komma darf
  // die Zeile umbrechen. Als Ganzes ungebrochen schob sie „Heute“ auf 320 px
  // um 3 px zu breit (14-layout).
  return (
    <>
      <span aria-hidden> · </span>
      <span className="whitespace-nowrap">
        <ChanukkaZeichen tag={tag} className="mb-0.5 mr-1 inline-block h-3.5 w-5 align-middle" />
        Chanukka,
      </span>{" "}
      {tag}. Tag
    </>
  );
}
