"use client";

import { useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { cn } from "@/lib/utils";
import { DEKO_EVENT, dekoAus, istFesttagszeit, istWeihnachtszeit } from "@/lib/weihnachten";
import { chanukkaAbend } from "@/lib/chanukka";
import { eiszapfenreihe, KANTE, LAENGSTE } from "@/lib/eiszapfen";
import "./weihnachten.css";

/**
 * Weihnachtszeit auf der ganzen Seite: Schnee im Hintergrund und Eiszapfen an
 * einzelnen Flächen. Lotti trägt im selben Zeitraum ihre Weihnachtsmütze
 * (Sprite-Ordner `weihnachten`, components/lotti.tsx).
 *
 * Wann und ob, steht in lib/weihnachten.ts: 1.–26.12., abschaltbar je Gerät
 * (Konto → Erscheinungsbild, ⌘K). Bestimmt wird beides erst im Browser (wie
 * bei Lotti): Das vorgerenderte HTML trägt das Build-Datum, nicht das des
 * Besuchs, und kennt den Speicher des Browsers nicht.
 *
 * Dekoration im Sinn der Designsprache (§ 7): Sie erklärt nichts, also bleibt
 * sie leise — wenige, kleine, langsame Flocken HINTER dem Inhalt, nie über
 * einer Karte. Bei reduzierter Bewegung schneit es gar nicht; die Zapfen
 * stehen still und bleiben.
 */

function taktUndSchalter(onChange: () => void): () => void {
  // Aktuell halten — über Mitternacht und über 17 Uhr, wenn die nächste
  // Chanukka-Kerze dazukommt (lange Sitzungen, Kiosk-Schirme) —, und sofort,
  // wenn jemand den Schalter umlegt, auch in einem anderen Tab.
  const id = setInterval(onChange, 5 * 60 * 1000);
  window.addEventListener(DEKO_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    clearInterval(id);
    window.removeEventListener(DEKO_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

/** Gibt es gerade Festtagsdeko? Unabhängig vom Schalter — für den Schalter selbst. */
export function useFesttagszeit(): boolean {
  return useSyncExternalStore(taktUndSchalter, () => istFesttagszeit(), () => false);
}

/** Der wievielte Chanukka-Tag (1–8) — oder null. Unabhängig vom Schalter:
 *  Die Zeile auf „Heute“ ist eine Angabe zum Tag, keine Deko. */
export function useChanukkaTag(): number | null {
  return useSyncExternalStore(taktUndSchalter, () => chanukkaAbend(), () => null);
}

/** Soll Deko zu sehen sein? Weihnachtszeit UND nicht abgeschaltet. */
export function useWeihnachtsdeko(): boolean {
  return useSyncExternalStore(
    taktUndSchalter, () => istWeihnachtszeit() && !dekoAus(), () => false);
}

/**
 * Eiszapfen an der Unterkante des Elternelements. Das Elternelement braucht
 * `relative` und darf nicht `overflow-hidden` sein — die Zapfen hängen
 * unterhalb seiner Kante (`top-full`). Breite und Versatz über `className`.
 *
 * Die Reihe wird für die gemessene Breite gebaut (lib/eiszapfen.ts), mit
 * einem Startwert je Stelle — zwei Kacheln nebeneinander tragen
 * verschiedene Zapfen, dieselbe Kachel bei jedem Zeichnen dieselben.
 */
export function Eiszapfen({ className, laengste = LAENGSTE }: {
  className?: string;
  /** Längster Zapfen in px; kürzer, wo darunter gleich die nächste Fläche liegt. */
  laengste?: number;
}) {
  const an = useWeihnachtsdeko();
  const ref = useRef<HTMLDivElement>(null);
  const [breite, setBreite] = useState(0);
  // useId liefert „«r1»“ o. ä. — in url(#…) taugen nur Buchstaben und Ziffern.
  const id = "eis" + useId().replace(/[^a-zA-Z0-9]/g, "");

  useEffect(() => {
    const el = ref.current;
    if (!an || !el) return;
    // Only from the observer: it reports once at the next layout, while a
    // read here forced a layout of the whole page in the middle of hydration
    // (31 ms of the longest task on /haushalt, 12/2026).
    const messen = () => setBreite(Math.round(el.getBoundingClientRect().width));
    const beobachter = new ResizeObserver(messen);
    beobachter.observe(el);
    return () => beobachter.disconnect();
  }, [an]);

  const reihe = useMemo(() => (breite > 20 ? eiszapfenreihe(breite, id, laengste) : null), [breite, id, laengste]);
  const hoehe = Math.ceil(KANTE + laengste + 2);

  if (!an) return null;
  return (
    <div
      ref={ref}
      aria-hidden
      className={cn("pointer-events-none absolute inset-x-0 top-full print-hidden", className)}
      style={{ height: hoehe }}
    >
      {reihe && (
        <svg width={breite} height={hoehe} viewBox={`0 0 ${breite} ${hoehe}`} className="block overflow-visible">
          <defs>
            {/* Waagerecht über jeden Zapfen: Rand, Glanz, Kern, Schattenseite — rund statt flach. */}
            <linearGradient id={`${id}-eis`} x1="0" y1="0" x2="1" y2="0">
              <stop offset="0" className="eis-rand" />
              <stop offset="0.3" className="eis-licht" />
              <stop offset="0.58" className="eis-mitte" />
              <stop offset="1" className="eis-schatten" />
            </linearGradient>
            <linearGradient id={`${id}-schnee`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0.35" className="eis-schnee" />
              <stop offset="1" className="eis-schnee-schatten" />
            </linearGradient>
            {/* Die Spitzen werden durchscheinend. */}
            <linearGradient id={`${id}-blende`} x1="0" y1="0" x2="0" y2={hoehe} gradientUnits="userSpaceOnUse">
              <stop offset="0" stopColor="#fff" />
              <stop offset="0.5" stopColor="#fff" />
              <stop offset="1" stopColor="#fff" stopOpacity="0.5" />
            </linearGradient>
            <mask id={`${id}-maske`} maskUnits="userSpaceOnUse" x="0" y="0" width={breite} height={hoehe}>
              <rect width={breite} height={hoehe} fill={`url(#${id}-blende)`} />
            </mask>
          </defs>
          <g mask={`url(#${id}-maske)`}>
            {reihe.zapfen.map((d, i) => (
              <path key={i} d={d} fill={`url(#${id}-eis)`} className="eis-kontur" strokeWidth={0.5} strokeLinejoin="round" />
            ))}
            {reihe.glanz.map((d, i) => (
              <path key={i} d={d} fill="none" stroke="#fff" strokeOpacity={0.9} strokeWidth={0.9} strokeLinecap="round" />
            ))}
          </g>
          <path d={reihe.kante} fill={`url(#${id}-schnee)`} className="eis-kontur-leise" strokeWidth={0.5} />
        </svg>
      )}
    </div>
  );
}

/* ── Schnee ────────────────────────────────────────────────────────────────
 * Eine Ebene über das ganze Fenster, aber mit negativem z-index: Sie liegt
 * über dem Seitengrund und unter allem anderen — Karten, Leisten und Text
 * decken sie zu. Zu sehen ist der Schnee nur in den Lücken, also dort, wo er
 * niemanden beim Lesen stört.
 *
 * REINE CSS-ANIMATION, KEIN CANVAS. Bis zum ersten Push lief hier ein
 * `requestAnimationFrame`-Kreis, der je Bild alle Flocken zeichnete. Das
 * kostet auf jedem Bild den Hauptfaden — und unter einer vorgespulten
 * Testuhr (`page.clock.runFor(46_000)`) wurden daraus Tausende Bilder am
 * Stück: Zwei Browsertests, die mit der Uhr arbeiten, liefen in den Timeout
 * (22-lotti-anstupser, 15-wahlabend). Jede Flocke ist jetzt ein Element mit
 * zwei `transform`-Animationen (fallen, pendeln), die der Compositor allein
 * abspielt; zufällig ist nur, was beim Einhängen einmal gewürfelt wird. */

interface Flocke {
  /** Waagerecht in Prozent der Fensterbreite. */
  x: number;
  groesse: number;
  deckkraft: number;
  /** Sekunden für einmal von oben nach unten. */
  dauer: number;
  /** Negativ: Die Flocke steht beim Start schon mitten im Fall. */
  verzug: number;
  schwingen: number;
  schwingdauer: number;
}

/** Eine Flocke je ~15.000 px², höchstens 90 — auf dem Telefon rund 20. */
const DICHTE = 15000;
const HOECHSTENS = 90;

function wuerfeln(breite: number, hoehe: number): Flocke[] {
  const anzahl = Math.min(HOECHSTENS, Math.round((breite * hoehe) / DICHTE));
  return Array.from({ length: anzahl }, () => {
    /* 0 = weit hinten (klein, langsam, blass), 1 = vorn. */
    const tiefe = Math.random();
    const dauer = hoehe / (12 + tiefe * 30);   // 12–42 px/s
    return {
      x: Math.random() * 100,
      groesse: 2 + tiefe * 4.8,
      deckkraft: 0.45 + tiefe * 0.5,
      dauer,
      verzug: -Math.random() * dauer,
      schwingen: 5 + tiefe * 12,
      schwingdauer: 2.5 + Math.random() * 3,
    };
  });
}

export function Schneefall() {
  const aktiv = useWeihnachtsdeko();
  const [flocken, setFlocken] = useState<Flocke[] | null>(null);

  useEffect(() => {
    if (!aktiv) return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const pruefen = () =>
      setFlocken(mq.matches ? null : wuerfeln(window.innerWidth, window.innerHeight));
    pruefen();
    mq.addEventListener("change", pruefen);
    return () => mq.removeEventListener("change", pruefen);
  }, [aktiv]);

  if (!aktiv || !flocken) return null;
  return (
    <div aria-hidden className="schnee pointer-events-none fixed inset-0 -z-10 overflow-hidden print-hidden">
      {flocken.map((f, i) => (
        <span
          key={i}
          className="schnee-flocke"
          style={{
            left: `${f.x}%`,
            width: f.groesse,
            height: f.groesse,
            animationDuration: `${f.dauer}s`,
            animationDelay: `${f.verzug}s`,
          }}
        >
          <span
            style={{
              opacity: f.deckkraft,
              "--schnee-weite": `${f.schwingen}px`,
              animationDuration: `${f.schwingdauer}s`,
              animationDelay: `${f.verzug}s`,
            } as React.CSSProperties}
          />
        </span>
      ))}
    </div>
  );
}
