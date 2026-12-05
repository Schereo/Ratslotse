"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { cn } from "@/lib/utils";
import { getMascotTheme } from "@/lib/mascot-theme";
import "./weihnachten.css";

/**
 * Weihnachtszeit auf der ganzen Seite: Schnee im Hintergrund und Eiszapfen an
 * einzelnen Flächen. Lotti trägt im selben Zeitraum ihre Weihnachtsmütze
 * (Sprite-Ordner `weihnachten`, components/lotti.tsx).
 *
 * Wann: genau dann, wenn `getMascotTheme()` Weihnachten meldet (1.–26.12.) —
 * eine Regel für Mütze, Schnee und Zapfen, sonst schneit es neben einer Lotti
 * ohne Mütze. Bestimmt wird das Datum erst im Browser (wie bei Lotti): Das
 * vorgerenderte HTML trägt das Build-Datum, nicht das des Besuchs.
 *
 * Dekoration im Sinn der Designsprache (§ 7): Sie erklärt nichts, also bleibt
 * sie leise — wenige, kleine, langsame Flocken HINTER dem Inhalt, nie über
 * einer Karte. Bei reduzierter Bewegung schneit es gar nicht; die Zapfen
 * stehen still und bleiben.
 */

function weihnachtszeit(): boolean {
  return getMascotTheme().holiday === "christmas";
}

function stuendlich(onChange: () => void): () => void {
  // Über Mitternacht hinweg aktuell halten (lange Sitzungen, Kiosk-Schirme).
  const id = setInterval(onChange, 60 * 60 * 1000);
  return () => clearInterval(id);
}

export function useWeihnachtszeit(): boolean {
  return useSyncExternalStore(stuendlich, weihnachtszeit, () => false);
}

/**
 * Eiszapfen an der Unterkante des Elternelements. Das Elternelement braucht
 * `relative` und darf nicht `overflow-hidden` sein — die Zapfen hängen
 * unterhalb seiner Kante (`top-full`). Breite und Versatz über `className`.
 */
export function Eiszapfen({ className }: { className?: string }) {
  if (!useWeihnachtszeit()) return null;
  return (
    <div
      aria-hidden
      className={cn("eiszapfen pointer-events-none absolute inset-x-0 top-full print-hidden", className)}
    />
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
  const aktiv = useWeihnachtszeit();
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
