// The note of the step that is on: right next to where something happens.
//
// Until 28.12.2026 it stood at the bottom edge, white on a nearly white page.
// Whoever follows the pointer does not read down there, and the white pill
// was hard to make out (Tim). Now it stands beside the place of the click, the
// field or the magnified card, dark, with a tip that points at it. The places
// come from the recorder (`orte` in web/frontend/scripts/release-clip.mjs).
//
// The size is worked out here, not measured in the browser: every frame is
// rendered on its own, and one that measured before the font was there would
// flash.
import React from "react";
import { interpolate, spring, useVideoConfig } from "remotion";
import { BRICOLAGE, C, INTER, farbe } from "./theme";
import { ease } from "./Bausteine";
import type { Box, Ort, Seite, Zeitachse } from "./typen";

type Masse = {
  /** The whole picture. */
  breite: number; hoehe: number;
  schrift: number;
  /** Longest line of text. */
  zeile: number;
  /** Free strip along the edges. */
  rand: number;
};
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
export function platz(ziel: Box, w: number, h: number, frei: Box[], m: Masse, wunsch?: Seite, vorher?: Platz): Platz {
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
      + rang * m.schrift * 40 + (vorher ? Math.hypot(vorher.x - x, vorher.y - y) * m.schrift * 0.25 : 0)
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

/** Where the note stands from `von` on. `neu`: it pops up there instead of gliding over. */
type Station = { von: number; p: Platz; neu: boolean; erster: Ort; letzter: Ort };

const FAHRT = 0.45;
const opt = { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease } as const;

/** `lage` maps a place of the recording into the picture. Without any place
 *  (scrolling through the app) the note stands at `ruhe` from the top. */
export function Hinweis({ timeline, t, farbeName, masse, lage, ruhe }: {
  timeline: Zeitachse; t: number; farbeName?: string; masse: Masse; lage: (o: Ort) => Box; ruhe: number;
}) {
  const { fps } = useVideoConfig();
  const { steps, orte = [] } = timeline;
  const i = steps.reduce((acc, s, k) => (s.t <= t + 0.02 ? k : acc), -1);
  if (i < 0) return null;
  const { schrift } = masse;
  const kreis = schrift * 1.5;
  const zeilen = umbruch(steps[i].text, schrift, masse.zeile);
  const hoch = zeilen.length * schrift * 1.24;
  const w = schrift * 0.62 + kreis + schrift * 0.55 + Math.max(...zeilen.map((z) => textbreite(z, schrift))) + schrift * 0.95;
  const h = Math.max(hoch, kreis) + schrift * 1.05;

  const ab = steps[i].t, bis = steps[i + 1]?.t ?? timeline.duration + 1;
  const meine = orte.filter((o) => o.t >= ab - 0.05 && o.t < bis);
  const boxen = meine.map(lage);
  const tipp = (o: Ort) => timeline.beats.some((x) => x.tap && Math.abs(x.t - o.t) < 0.02);
  // Two places are only in each other's way while the same page stands.
  const seitenwechsel = (p: Ort, q: Ort) => timeline.navigations.some((n) => n.t > Math.min(p.t, q.t) && n.t < Math.max(p.t, q.t));
  const stationen: Station[] = [];
  meine.forEach((o, k) => {
    const vorher = stationen[stationen.length - 1];
    const frei = boxen.filter((_, j) => j !== k && !seitenwechsel(o, meine[j]));
    const p = platz(boxen[k], w, h, frei, masse, o.seite, vorher?.p);
    const weit = vorher ? Math.hypot(vorher.p.x - p.x, vorher.p.y - p.y) / schrift : 0;
    const neu = weit > 2 && Boolean(o.fest) && tipp(meine[k - 1]);   // the old one left with the click
    if (vorher && !neu) {
      // Near enough and in nobody's way: a note that hops about is harder to read.
      const nah = weit < 9;
      if (nah && !o.seite && flaeche(vorher.p, boxen[k]) === 0) { vorher.letzter = o; return; }
    }
    stationen.push({ von: k === 0 ? ab : o.fest ? o.t : Math.max(ab, meine[k - 1].bis), p, neu, erster: o, letzter: o });
  });

  const nr = stationen.reduce((acc, x, k) => (x.von <= t ? k : acc), 0);
  const jetzt = stationen[nr];
  const danach = stationen[nr + 1];
  const ziel: Platz = jetzt?.p ?? { x: (masse.breite - w) / 2, y: ruhe, w, h, seite: null, spitze: 0 };
  const von = jetzt?.von ?? ab;
  const faehrt = nr > 0 && !jetzt.neu;
  const alt = faehrt ? stationen[nr - 1].p : ziel;
  const f = faehrt ? interpolate(t, [von, von + FAHRT], [0, 1], opt) : 1;
  const x = alt.x + (ziel.x - alt.x) * f, y = alt.y + (ziel.y - alt.y) * f;
  // The tip comes when the target is in its place (the page may still scroll
  // when the step begins) and goes with the click: the page behind it changes.
  let spitze = 0;
  if (jetzt) {
    const { erster: o } = jetzt;
    const da = Math.max(von + (faehrt ? FAHRT : 0), o.fest ? o.t : o.lupe ? o.t - 0.1 : o.t - 1.2);
    spitze = Math.min(interpolate(t, [da, da + 0.15], [0, 1], opt), tipp(o) ? interpolate(t, [o.bis, o.bis + 0.12], [1, 0], opt) : 1);
  }
  const auf = spring({ frame: Math.round((t - (faehrt ? ab : von)) * fps), fps, config: { damping: 15, mass: 0.55 } });
  // After its last click the note has said what it had to say, and what the
  // click brought must be seen — but nobody is cut off in mid-sentence.
  let ende = bis - 0.12;
  if (jetzt && tipp(jetzt.letzter) && (!danach || danach.neu)) {
    ende = Math.min(danach ? danach.von - 0.15 : ende, Math.max(jetzt.letzter.bis + 0.1, von + 0.9 + steps[i].text.length * 0.045));
  }
  const weg = interpolate(t, [ende, ende + 0.15], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  if (weg === 0) return null;
  const grund = "hsl(209 74% 17%)";
  const k = schrift * 0.62;   // edge of the rotated square that is the tip
  const s = ziel.seite;
  const quer = s === "oben" || s === "unten";
  const ursprung = !s ? "50% 50%" : quer ? `${ziel.spitze}px ${s === "oben" ? h : 0}px` : `${s === "links" ? w : 0}px ${ziel.spitze}px`;
  return (
    <div style={{
      position: "absolute", left: x, top: y, width: w, height: h, opacity: Math.min(1, auf * 1.4) * weg,
      transform: `scale(${0.7 + 0.3 * auf})`, transformOrigin: ursprung,
      filter: "drop-shadow(0 14px 26px rgba(2,24,48,.38))",
    }}>
      {s && (
        <div style={{
          position: "absolute", width: k, height: k, background: grund, borderRadius: 4,
          left: quer ? ziel.spitze - k / 2 : s === "rechts" ? -k / 2 : w - k / 2,
          top: quer ? (s === "unten" ? -k / 2 : h - k / 2) : ziel.spitze - k / 2,
          transform: `rotate(45deg) scale(${spitze})`,
        }} />
      )}
      <div style={{
        position: "absolute", inset: 0, borderRadius: schrift * 0.72, background: grund, boxSizing: "border-box",
        display: "flex", alignItems: "center", gap: schrift * 0.55, paddingLeft: schrift * 0.62,
      }}>
        <div style={{
          width: kreis, height: kreis, borderRadius: 999, background: farbe(farbeName), color: "#fff", flexShrink: 0,
          display: "grid", placeItems: "center", fontFamily: BRICOLAGE, fontWeight: 800, fontSize: schrift * 0.86,
        }}>{i + 1}</div>
        <div style={{ fontFamily: INTER, fontWeight: 600, fontSize: schrift, lineHeight: 1.24, color: "#fff" }}>
          {zeilen.map((z, n) => <div key={n} style={{ whiteSpace: "nowrap" }}>{z}</div>)}
        </div>
      </div>
    </div>
  );
}
