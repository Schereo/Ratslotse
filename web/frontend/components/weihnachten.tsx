"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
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
 * Ein Canvas über das ganze Fenster, aber mit negativem z-index: Er liegt über
 * dem Seitengrund und unter allem anderen — Karten, Leisten und Text decken
 * ihn zu. Zu sehen ist der Schnee nur in den Lücken, also dort, wo er
 * niemanden beim Lesen stört.
 *
 * Canvas statt CSS-Ebenen, weil gekachelte Flocken als Raster auffallen.
 * Gezeichnet wird ein Kreis je Flocke und Bild; bei ~100 Flocken kostet das
 * weniger als ein Layout. Der Browser hält `requestAnimationFrame` in einem
 * verborgenen Tab selbst an. */

interface Flocke {
  x: number;
  y: number;
  /** 0 = weit hinten (klein, langsam, blass), 1 = vorn. */
  tiefe: number;
  phase: number;
  schwingen: number;
}

/** Eine Flocke je ~15.000 px², höchstens 110 — auf dem Telefon rund 20. */
const DICHTE = 15000;
const HOECHSTENS = 110;

function neueFlocke(breite: number, hoehe: number, irgendwo: boolean): Flocke {
  return {
    x: Math.random() * breite,
    // Beim Start über die ganze Höhe verteilt, danach oben herein.
    y: irgendwo ? Math.random() * hoehe : -6 - Math.random() * 40,
    tiefe: Math.random(),
    phase: Math.random() * Math.PI * 2,
    schwingen: 0.35 + Math.random() * 0.5,
  };
}

function reduziert(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function Schneefall() {
  const aktiv = useWeihnachtszeit();
  const ref = useRef<HTMLCanvasElement>(null);
  const [ruhe, setRuhe] = useState(true);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const pruefen = () => setRuhe(reduziert());
    pruefen();
    mq.addEventListener("change", pruefen);
    return () => mq.removeEventListener("change", pruefen);
  }, []);

  useEffect(() => {
    if (!aktiv || ruhe) return;
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    let breite = 0;
    let hoehe = 0;
    const flocken: Flocke[] = [];
    const vermessen = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      breite = window.innerWidth;
      hoehe = window.innerHeight;
      canvas.width = Math.round(breite * dpr);
      canvas.height = Math.round(hoehe * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const ziel = Math.min(HOECHSTENS, Math.round((breite * hoehe) / DICHTE));
      while (flocken.length < ziel) flocken.push(neueFlocke(breite, hoehe, true));
      flocken.length = ziel;
    };
    vermessen();
    window.addEventListener("resize", vermessen);

    // Die Farbe hängt am Farbschema (--schnee in weihnachten.css). Ein Wechsel
    // hell ↔ dunkel setzt die Klasse am <html>; nachgelesen wird nur dann.
    const farbeLesen = () =>
      `hsl(${getComputedStyle(document.documentElement).getPropertyValue("--schnee").trim() || "207 55% 68%"})`;
    let farbe = farbeLesen();
    const schema = new MutationObserver(() => { farbe = farbeLesen(); });
    schema.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });

    let zuletzt = performance.now();
    let bild = 0;
    const zeichnen = (jetzt: number) => {
      // Nach einem verborgenen Tab kein Sprung über die halbe Seite.
      const dt = Math.min(0.05, (jetzt - zuletzt) / 1000);
      zuletzt = jetzt;
      ctx.clearRect(0, 0, breite, hoehe);
      ctx.fillStyle = farbe;
      for (const f of flocken) {
        const tempo = 12 + f.tiefe * 30;            // px/s
        f.y += tempo * dt;
        f.phase += f.schwingen * dt;
        const r = 1 + f.tiefe * 2.4;
        if (f.y - r > hoehe) Object.assign(f, neueFlocke(breite, hoehe, false));
        const x = f.x + Math.sin(f.phase) * (5 + f.tiefe * 12);
        ctx.globalAlpha = 0.45 + f.tiefe * 0.5;
        ctx.beginPath();
        ctx.arc(x, f.y, r, 0, Math.PI * 2);
        ctx.fill();
      }
      bild = requestAnimationFrame(zeichnen);
    };
    bild = requestAnimationFrame(zeichnen);

    return () => {
      cancelAnimationFrame(bild);
      window.removeEventListener("resize", vermessen);
      schema.disconnect();
      ctx.clearRect(0, 0, breite, hoehe);
    };
  }, [aktiv, ruhe]);

  if (!aktiv || ruhe) return null;
  return (
    <canvas
      ref={ref}
      aria-hidden
      className="pointer-events-none fixed inset-0 -z-10 h-full w-full print-hidden"
    />
  );
}
