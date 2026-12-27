// The mark of a click or tap — the same in all clips.
//
// Until 27.12.2026 the ring only started WITH the click, and because waiting
// times are cut out, the page changed right under it: The ring lay on the new
// page, over something nobody had clicked. Now the recorder lets every click
// be seen before it happens (`VORLAUF` in web/frontend/scripts/release-clip.mjs):
// The mark is through while the old page still stands.
import React from "react";
import { interpolate } from "remotion";
import { C } from "./theme";
import type { Beat } from "./typen";

/** From the press to the last trace of the ring, in seconds. */
export const WELLE = 0.4;
/** How long before the tap the fingertip shows up (phone and app). */
const FINGER_VOR = 0.34;

const opt = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

function Kreis({ x, y, r, style }: { x: number; y: number; r: number; style: React.CSSProperties }) {
  return (
    <div style={{
      position: "absolute", left: x - r, top: y - r, width: 2 * r, height: 2 * r, borderRadius: "50%",
      boxSizing: "border-box", ...style,
    }} />
  );
}

/** `k` scales everything to the pixels of the recording. `finger`: there is no
 *  mouse pointer, so a fingertip announces the tap. White around the orange
 *  keeps both visible on coloured buttons too. */
export function Klicks({ beats, t, k = 1, finger = false }: { beats: Beat[]; t: number; k?: number; finger?: boolean }) {
  return (
    <>
      {beats.filter((b) => b.tap && t > b.t - FINGER_VOR && t < b.t + WELLE).map((b, i) => {
        const p = interpolate(t, [b.t, b.t + WELLE], [0, 1], opt);
        const lauf = 1 - (1 - p) * (1 - p);
        const weg = interpolate(t, [b.t + WELLE * 0.55, b.t + WELLE], [1, 0], opt);
        const da = interpolate(t, [b.t - FINGER_VOR, b.t - FINGER_VOR + 0.18], [0, 1], opt);
        const druck = Math.min(
          interpolate(t, [b.t - 0.08, b.t], [0, 1], opt), interpolate(t, [b.t + 0.08, b.t + 0.2], [1, 0], opt),
        );
        const r = (20 + 34 * lauf) * k;
        const tupfer = 19 * k * (1.35 - 0.35 * da) * (1 - 0.24 * druck);
        return (
          <React.Fragment key={i}>
            {t >= b.t && (
              <Kreis x={b.x} y={b.y} r={r} style={{
                border: `${5 * k}px solid ${C.signal}`, opacity: weg,
                boxShadow: `0 0 0 ${2.5 * k}px rgba(255,255,255,.95), inset 0 0 0 ${2.5 * k}px rgba(255,255,255,.95)`,
              }} />
            )}
            {finger ? (
              <Kreis x={b.x} y={b.y} r={tupfer} style={{
                background: "hsl(19 92% 48% / .62)", border: `${2.5 * k}px solid #fff`, opacity: da * weg,
                boxShadow: `0 ${3 * k}px ${10 * k}px rgba(2,32,64,.45)`,
              }} />
            ) : t >= b.t && (
              <Kreis x={b.x} y={b.y} r={20 * k} style={{ background: "hsl(19 92% 48% / .45)", opacity: 1 - p }} />
            )}
          </React.Fragment>
        );
      })}
    </>
  );
}
