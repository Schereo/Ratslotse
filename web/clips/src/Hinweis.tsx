// The note of the step that is on: right next to where something happens.
//
// Until 28.12.2026 it stood at the bottom edge, white on a nearly white page.
// Whoever follows the pointer does not read down there, and the white pill
// was hard to make out (Tim). Now it stands beside the place of the click, the
// field or the magnified card, dark, with a tip that points at it. When it
// comes and goes is worked out in `place_notes` (scripts/release_clips.py).
//
// The size is worked out here, not measured in the browser: every frame is
// rendered on its own, and one that measured before the font was there would
// flash.
import React from "react";
import { interpolate, spring, useVideoConfig } from "remotion";
import { BRICOLAGE, C, INTER, farbe } from "./theme";
import type { Box, Notiz, Ort, Seite } from "./typen";

type Masse = {
  /** The whole picture. */
  breite: number; hoehe: number;
  schrift: number;
  /** Longest line of text. */
  zeile: number;
  /** Free strip along the edges. */
  rand: number;
};
/** The note fades after its last moment, while the old page still stands. */
const WEG = 0.15;
type Platz = { x: number; y: number; w: number; h: number; seite: Seite | null; spitze: number };

const SCHMAL = /[iljtfrI.,:;'’!|„“()\-\s]/;
const BREIT = /[mwMWÖ%&]/;
/** Rough width of Inter 600, a little on the generous side. */
export function textbreite(text: string, schrift: number) {
  let b = 0;
  for (const z of text) b += SCHMAL.test(z) ? 0.34 : BREIT.test(z) ? 0.88 : /[A-ZÄÜ0-9]/.test(z) ? 0.68 : 0.585;
  return b * schrift;
}

/** Lines of about the same length — one word alone in the last line looks lost. */
export function umbruch(text: string, schrift: number, zeile: number): string[] {
  const worte = text.split(" ");
  const lege = (breite: number) => {
    const zeilen: string[] = [];
    for (const w of worte) {
      const alt = zeilen[zeilen.length - 1];
      if (alt !== undefined && textbreite(`${alt} ${w}`, schrift) <= breite) zeilen[zeilen.length - 1] = `${alt} ${w}`;
      else zeilen.push(w);
    }
    return zeilen;
  };
  const anzahl = lege(zeile).length;
  let breite = zeile;
  while (breite > schrift * 4 && lege(breite - schrift * 0.5).length === anzahl) breite -= schrift * 0.5;
  return lege(breite);
}

const flaeche = (a: Box, b: Box) =>
  Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

/** Beside `ziel`, off everything in `frei`, inside the picture. */
export function platz(ziel: Box, w: number, h: number, frei: Box[], m: Masse, wunsch?: Seite): Platz {
  const luft = m.schrift * 0.95;
  const mx = ziel.x + ziel.w / 2, my = ziel.y + ziel.h / 2;
  const klemme = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
  const roh: Record<Seite, [number, number]> = {
    rechts: [ziel.x + ziel.w + luft, my - h / 2],
    links: [ziel.x - luft - w, my - h / 2],
    oben: [mx - w / 2, ziel.y - luft - h],
    unten: [mx - w / 2, ziel.y + ziel.h + luft],
  };
  let beste: { wert: number; p: Platz } | null = null;
  (["rechts", "unten", "oben", "links"] as Seite[]).forEach((seite, rang) => {
    const x = klemme(roh[seite][0], m.rand, m.breite - m.rand - w);
    const y = klemme(roh[seite][1], m.rand, m.hoehe - m.rand - h);
    const box = { x, y, w, h };
    const quer = seite === "oben" || seite === "unten";
    const p: Platz = { ...box, seite, spitze: quer ? klemme(mx - x, m.schrift * 1.6, w - m.schrift * 1.6) : klemme(my - y, m.schrift * 1.1, h - m.schrift * 1.1) };
    const wert = flaeche(box, ziel) * 100 + frei.reduce((s, f) => s + flaeche(box, f), 0) * 3
      + rang * m.schrift * 40
      - (seite === wunsch ? 1e9 : 0);
    if (!beste || wert < beste.wert) beste = { wert, p };
  });
  const { p } = beste!;
  // A target as big as the picture leaves no room beside it: lay the note on its lower edge.
  if (flaeche(p, ziel) > 0.02 * w * h) {
    return { x: klemme(mx - w / 2, m.rand, m.breite - m.rand - w), y: klemme(ziel.y + ziel.h - h - luft, m.rand, m.hoehe - m.rand - h), w, h, seite: null, spitze: 0 };
  }
  return p;
}

/** `lage` maps a place of the recording into the picture. Without any place
 *  (scrolling through the app) the note stands at `ruhe` from the top. */
export function Hinweis({ notizen, t, farbeName, masse, lage, ruhe }: {
  notizen: Notiz[]; t: number; farbeName?: string; masse: Masse; lage: (o: Ort) => Box; ruhe: number;
}) {
  const { fps } = useVideoConfig();
  const n = notizen.find((x) => t >= x.von && t < x.bis + WEG);
  if (!n) return null;
  const { schrift } = masse;
  const kreis = schrift * 1.5;
  const zeilen = umbruch(n.text, schrift, masse.zeile);
  const w = schrift * 0.62 + kreis + schrift * 0.55 + Math.max(...zeilen.map((z) => textbreite(z, schrift))) + schrift * 0.95;
  const h = Math.max(zeilen.length * schrift * 1.24, kreis) + schrift * 1.05;
  const ziel: Platz = n.ort
    ? platz(lage(n.ort), w, h, (n.frei ?? []).map(lage), masse, n.ort.seite)
    : { x: (masse.breite - w) / 2, y: ruhe, w, h, seite: null, spitze: 0 };
  // It pops up once, in its final place: a note that glides along while the
  // picture is still moving cannot be read (Tim, 28.12.2026).
  const auf = spring({ frame: Math.round((t - n.von) * fps), fps, config: { damping: 15, mass: 0.45 } });
  const weg = interpolate(t, [n.bis, n.bis + WEG], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const grund = "hsl(209 74% 17%)";
  const kante = schrift * 0.62;   // edge of the rotated square that is the tip
  const s = ziel.seite;
  const quer = s === "oben" || s === "unten";
  const ursprung = !s ? "50% 50%" : quer ? `${ziel.spitze}px ${s === "oben" ? h : 0}px` : `${s === "links" ? w : 0}px ${ziel.spitze}px`;
  return (
    <div style={{
      position: "absolute", left: ziel.x, top: ziel.y, width: w, height: h, opacity: Math.min(1, auf * 1.4) * weg,
      transform: `scale(${0.7 + 0.3 * auf})`, transformOrigin: ursprung,
      filter: "drop-shadow(0 14px 26px rgba(2,24,48,.38))",
    }}>
      {s && (
        <div style={{
          position: "absolute", width: kante, height: kante, background: grund, borderRadius: 4,
          left: quer ? ziel.spitze - kante / 2 : s === "rechts" ? -kante / 2 : w - kante / 2,
          top: quer ? (s === "unten" ? -kante / 2 : h - kante / 2) : ziel.spitze - kante / 2,
          transform: "rotate(45deg)",
        }} />
      )}
      <div style={{
        position: "absolute", inset: 0, borderRadius: schrift * 0.72, background: grund, boxSizing: "border-box",
        display: "flex", alignItems: "center", gap: schrift * 0.55, paddingLeft: schrift * 0.62,
      }}>
        <div style={{
          width: kreis, height: kreis, borderRadius: 999, background: farbe(farbeName), color: "#fff", flexShrink: 0,
          display: "grid", placeItems: "center", fontFamily: BRICOLAGE, fontWeight: 800, fontSize: schrift * 0.86,
        }}>{n.nr}</div>
        <div style={{ fontFamily: INTER, fontWeight: 600, fontSize: schrift, lineHeight: 1.24, color: "#fff" }}>
          {zeilen.map((z, k) => <div key={k} style={{ whiteSpace: "nowrap" }}>{z}</div>)}
        </div>
      </div>
    </div>
  );
}
