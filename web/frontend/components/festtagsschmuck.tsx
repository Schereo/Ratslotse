"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useChanukkaAbend, useWeihnachtsdeko } from "@/components/weihnachten";

/**
 * Schmuck unten in der Seitenleiste: eine Tannengirlande mit roten Kugeln in
 * der Weihnachtszeit, und während Chanukka ein Leuchter (Chanukkia) mit so
 * vielen brennenden Kerzen, wie der Abend zählt (lib/chanukka.ts).
 *
 * **Wo.** Die Seitenleiste hat zwischen dem letzten Menüpunkt und dem
 * Kontobereich fast immer freie Fläche — auf Tims Schirm gut 300 px Weiß.
 * Der Schmuck steht auf der Linie über dem Kontobereich wie auf einer
 * Fensterbank; in einer Chanukkia im Fenster liegt auch der Sinn des
 * Brauchs. Reicht die Fläche nicht (kleines Fenster, aufgeklappte
 * Untermenüs), bleibt er weg, statt Menüpunkte zu überdecken.
 *
 * **Der Leuchter, richtig herum.** Acht Plätze, der Diener (Schamasch) in der
 * Mitte erhöht. Kerzen werden von rechts nach links aufgestellt: Am zweiten
 * Abend brennen die beiden rechten. Blau und Weiß, die üblichen Farben.
 *
 * Alles hängt am selben Schalter wie Schnee und Eiszapfen (lib/weihnachten.ts).
 * Die Kugeln pendeln langsam, die Flammen flackern — beides nur `transform`
 * und still bei reduzierter Bewegung (components/weihnachten.css).
 */

/** mulberry32 über einem FNV-Hash — dieselbe Girlande bei jedem Zeichnen. */
function zufall(saat: string): () => number {
  let h = 2166136261;
  for (let i = 0; i < saat.length; i++) {
    h ^= saat.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  let a = h >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const f = (n: number) => n.toFixed(1);

const GIRLANDE_HOEHE = 64;
const LEUCHTER_HOEHE = 50;
const LEUCHTER_BREITE = 76;
const GRUEN = ["#2E6B3B", "#3B8249", "#24572F", "#4A9656"];

/* ── Girlande ─────────────────────────────────────────────────────────────
 * Zwei Bögen zwischen drei Nägeln, je eine rote Schleife am Nagel. Die
 * Nadeln sind kurze Striche in vier Grüntönen rund um einen dunklen Kern. */
function girlande(breite: number) {
  const y0 = 7;
  const durchhang = 13;
  const naegel = [8, breite / 2, breite - 8];
  const boegen: [number, number][] = [[naegel[0], naegel[1]], [naegel[1], naegel[2]]];
  const yBei = (x: number) => {
    for (const [a, b] of boegen) {
      if (x >= a && x <= b) {
        const t = (x - a) / (b - a);
        return y0 + 4 * durchhang * t * (1 - t);
      }
    }
    return y0;
  };
  const kern = boegen.map(([a, b]) => `M${f(a)} ${y0}Q${f((a + b) / 2)} ${y0 + 2 * durchhang} ${f(b)} ${y0}`).join("");
  const r = zufall("girlande");
  const nadeln: { d: string; farbe: string }[] = [];
  for (const [a, b] of boegen) {
    const schritte = Math.round((b - a) / 1.5);
    for (let i = 0; i <= schritte; i++) {
      const t = i / schritte;
      const x = a + (b - a) * t;
      const y = y0 + 4 * durchhang * t * (1 - t);
      for (let k = 0; k < 3; k++) {
        const winkel = r() * Math.PI * 2;
        const laenge = 3 + r() * 3.2;
        const x1 = x + (r() - 0.5) * 3;
        const y1 = y + (r() - 0.5) * 3;
        nadeln.push({
          d: `M${f(x1)} ${f(y1)}L${f(x1 + Math.cos(winkel) * laenge)} ${f(y1 + Math.sin(winkel) * laenge)}`,
          farbe: GRUEN[Math.floor(r() * 4)],
        });
      }
    }
  }
  return { y0, naegel, yBei, kern, nadeln };
}

/** [Anteil der Breite, Fadenlänge, Radius] — rechts kürzer, wenn dort der Leuchter steht. */
const KUGELN_ALLEIN: [number, number, number][] = [
  [0.13, 10, 6.5], [0.27, 22, 8], [0.4, 12, 6], [0.62, 20, 7.5], [0.76, 9, 6], [0.88, 16, 7],
];
const KUGELN_MIT_LEUCHTER: [number, number, number][] = [
  [0.13, 10, 6.5], [0.27, 22, 8], [0.4, 12, 6], [0.58, 18, 7.5], [0.7, 8, 6],
];

function Girlande({ breite, id, mitLeuchter }: { breite: number; id: string; mitLeuchter: boolean }) {
  const g = useMemo(() => girlande(breite), [breite]);
  const kugeln = mitLeuchter ? KUGELN_MIT_LEUCHTER : KUGELN_ALLEIN;
  return (
    <g>
      <path d={g.kern} fill="none" stroke="#1F4D2B" strokeWidth={6} strokeLinecap="round" />
      {g.nadeln.map((n, i) => (
        <path key={i} d={n.d} stroke={n.farbe} strokeWidth={1.3} strokeLinecap="round" />
      ))}
      {g.naegel.map((x) => (
        <g key={x} transform={`translate(${f(x)} ${g.y0 - 1})`}>
          <path d="M0 0C-5 -5 -9 -2 -8 2C-7 5 -3 3 0 0ZM0 0C5 -5 9 -2 8 2C7 5 3 3 0 0Z" fill="#C8202F" />
          <path d="M0 0L-3 8M0 0L3 8" stroke="#C8202F" strokeWidth={2} strokeLinecap="round" />
          <circle r={1.8} fill="#A0182A" />
        </g>
      ))}
      {kugeln.map(([anteil, faden, radius], i) => {
        const x = breite * anteil;
        const y = g.yBei(x) + 2;
        const cy = y + faden + 2 + radius;
        const gx = x - radius * 0.35;
        const gy = cy - radius * 0.4;
        return (
          <g
            key={i}
            className="festschmuck-pendel"
            style={{
              transformOrigin: `${f(x)}px ${f(y)}px`,
              animationDuration: `${(4.5 + i * 0.7).toFixed(1)}s`,
              animationDelay: `-${(i * 1.3).toFixed(1)}s`,
            }}
          >
            <path d={`M${f(x)} ${f(y)}V${f(y + faden)}`} className="festschmuck-faden" strokeWidth={0.8} />
            <rect x={f(x - 2.2)} y={f(y + faden)} width={4.4} height={3.2} rx={0.8} fill={`url(#${id}-gold)`} />
            <circle cx={f(x)} cy={f(cy)} r={radius} fill={`url(#${id}-kugel)`} />
            <ellipse
              cx={f(gx)} cy={f(gy)} rx={f(radius * 0.28)} ry={f(radius * 0.18)}
              fill="#fff" opacity={0.75} transform={`rotate(-30 ${f(gx)} ${f(gy)})`}
            />
          </g>
        );
      })}
    </g>
  );
}

/* ── Leuchter ─────────────────────────────────────────────────────────────
 * 76 × 50. Vier Bögen tragen die acht Arme, der Schaft in der Mitte trägt den
 * Diener eine Stufe höher. */
const MITTE = 38;
const ARM = 24;
const PLAETZE = [5, 13, 21, 29, 47, 55, 63, 71];

function Kerze({ x, boden, brennt, nr, diener, id }: {
  x: number; boden: number; brennt: boolean; nr: number; diener: boolean; id: string;
}) {
  return (
    <g>
      <rect x={x - 2.8} y={boden - 2.2} width={5.6} height={2.4} rx={0.7} fill={`url(#${id}-gold)`} />
      {brennt && (
        <>
          <rect x={x - 1.3} y={boden - 11} width={2.6} height={8.8} rx={0.6}
            fill={`url(#${id}-${diener ? "kerze-hell" : "kerze"})`} />
          <circle cx={x} cy={boden - 14.5} r={4.6} fill={`url(#${id}-schein)`} />
          <path
            className="festschmuck-flamme"
            style={{ transformOrigin: `${x}px ${boden - 11}px`, animationDelay: `-${(nr * 0.37).toFixed(2)}s` }}
            d={`M${x} ${boden - 17.4}C${x + 2} ${boden - 14.4} ${x + 1.6} ${boden - 11.2} ${x} ${boden - 11.2}`
              + `C${x - 1.6} ${boden - 11.2} ${x - 2} ${boden - 14.4} ${x} ${boden - 17.4}Z`}
            fill={`url(#${id}-flamme)`}
          />
        </>
      )}
    </g>
  );
}

function Leuchter({ abend, id }: { abend: number; id: string }) {
  return (
    <g>
      {[0, 1, 2, 3].map((i) => {
        const links = PLAETZE[i];
        const rechts = PLAETZE[7 - i];
        const tief = ARM + 4 + (3 - i) * 0.5 + (MITTE - links) * 0.42;
        return (
          <path key={i} d={`M${links} ${ARM}C${links} ${f(tief)} ${rechts} ${f(tief)} ${rechts} ${ARM}`}
            fill="none" stroke={`url(#${id}-goldq)`} strokeWidth={1.9} />
        );
      })}
      <rect x={MITTE - 1.5} y={15} width={3} height={31} rx={1} fill={`url(#${id}-gold)`} />
      <path d={`M${MITTE - 11} 50h22l-4-4.5h-14z`} fill={`url(#${id}-gold)`} />
      {PLAETZE.map((x, i) => (
        <Kerze key={x} x={x} boden={ARM} brennt={i >= 8 - abend} nr={i} diener={false} id={id} />
      ))}
      <Kerze x={MITTE} boden={15} brennt nr={9} diener id={id} />
    </g>
  );
}

/** Farbverläufe für Kugeln, Gold, Kerzen und Flammen — je Bild eigene Kennungen. */
function Verlaeufe({ id }: { id: string }) {
  return (
    <defs>
      <radialGradient id={`${id}-kugel`} cx="0.38" cy="0.32" r="0.75">
        <stop offset="0" stopColor="#FF7A86" />
        <stop offset="0.45" stopColor="#D7263D" />
        <stop offset="1" stopColor="#8E1023" />
      </radialGradient>
      <linearGradient id={`${id}-gold`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#F7D774" />
        <stop offset="1" stopColor="#B8862B" />
      </linearGradient>
      <linearGradient id={`${id}-goldq`} x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#C9952F" />
        <stop offset="0.5" stopColor="#F7D774" />
        <stop offset="1" stopColor="#C9952F" />
      </linearGradient>
      <linearGradient id={`${id}-kerze`} x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#7FAAF0" />
        <stop offset="0.5" stopColor="#4C7FD6" />
        <stop offset="1" stopColor="#2F5FB3" />
      </linearGradient>
      <linearGradient id={`${id}-kerze-hell`} x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#FFFFFF" />
        <stop offset="1" stopColor="#C9D6E6" />
      </linearGradient>
      <radialGradient id={`${id}-flamme`} cx="0.5" cy="0.7" r="0.6">
        <stop offset="0" stopColor="#FFF6C8" />
        <stop offset="0.5" stopColor="#FFC53D" />
        <stop offset="1" stopColor="#F07B1D" />
      </radialGradient>
      <radialGradient id={`${id}-schein`}>
        <stop offset="0" stopColor="#FFD66B" stopOpacity="0.55" />
        <stop offset="1" stopColor="#FFD66B" stopOpacity="0" />
      </radialGradient>
    </defs>
  );
}

/**
 * In die Seitenleiste zwischen Menü und Kontobereich setzen. Selbst null
 * hoch; der Schmuck steht von hier aus nach oben in die freie Fläche.
 * Gemessen wird der Abstand zum Menü — dem `nav` im Element davor.
 */
export function SeitenleistenSchmuck() {
  const weihnachten = useWeihnachtsdeko();
  const abend = useChanukkaAbend();
  const anker = useRef<HTMLDivElement>(null);
  const [platz, setPlatz] = useState({ breite: 0, frei: 0 });
  const id = "fs" + useId().replace(/[^a-zA-Z0-9]/g, "");
  const an = weihnachten || abend !== null;

  useEffect(() => {
    const el = anker.current;
    if (!an || !el) return;
    const oben = el.previousElementSibling as HTMLElement | null;
    const menue = oben?.querySelector("nav") ?? null;
    const messen = () => {
      const unten = el.getBoundingClientRect();
      const frei = menue ? unten.top - menue.getBoundingClientRect().bottom : 0;
      setPlatz({ breite: Math.round(unten.width), frei: Math.round(frei) });
    };
    messen();
    const beobachter = new ResizeObserver(messen);
    beobachter.observe(el);
    if (oben) beobachter.observe(oben);
    if (menue) beobachter.observe(menue);
    return () => beobachter.disconnect();
  }, [an]);

  const hoehe = weihnachten ? GIRLANDE_HOEHE + (abend !== null ? 40 : 0) : LEUCHTER_HOEHE;
  const zeigen = an && platz.breite > 120 && platz.frei >= hoehe + 12;

  return (
    <div ref={anker} aria-hidden className="pointer-events-none relative mx-3 h-0 print-hidden">
      {zeigen && (
        <svg
          width={platz.breite} height={hoehe} viewBox={`0 0 ${platz.breite} ${hoehe}`}
          className="absolute bottom-0 left-0 block overflow-visible"
        >
          <Verlaeufe id={id} />
          {weihnachten && <Girlande breite={platz.breite} id={id} mitLeuchter={abend !== null} />}
          {abend !== null && (
            <g transform={`translate(${platz.breite - LEUCHTER_BREITE - 4} ${hoehe - LEUCHTER_HOEHE})`}>
              <Leuchter abend={abend} id={id} />
            </g>
          )}
        </svg>
      )}
    </div>
  );
}
