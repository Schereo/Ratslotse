// The badge of a time lapse: a wait that belongs to the story (an answer being
// written) runs faster than in life, and the picture says so.
//
// Until 28.12.2026 the clips jumped from the question to the finished answer,
// as if nobody ever had to wait (Tim). `raffe()` in the storyboard now keeps
// the wait, `cut_mapper` (scripts/release_clips.py) shortens it. No number on
// it: "9×" would read like praise for the product.
import React from "react";
import { interpolate } from "remotion";
import { C, INTER } from "./theme";
import type { Box, Raffung } from "./typen";

/** `lage` maps a box of the recording into the picture; the badge sits at the
 *  upper right corner of it, `tief` of its own height below the edge. */
export function Raffer({ raffer, t, lage, breite, schrift, rand, tief }: {
  raffer: Raffung[]; t: number; lage: (b: Box) => Box; breite: number; schrift: number; rand: number; tief: number;
}) {
  const r = raffer.find((x) => t >= x.von && t < x.bis + 0.2);
  if (!r) return null;
  const da = interpolate(t, [r.von, r.von + 0.15, r.bis, r.bis + 0.2], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const ort = r.box ? lage(r.box) : null;
  const h = schrift * 1.9;
  // The two arrows run: one after the other, twice a second.
  const hell = (i: number) => 0.45 + 0.55 * Math.max(0, Math.cos(2 * Math.PI * ((t - r.von) * 2 - i * 0.25)));
  return (
    <div style={{
      position: "absolute", height: h, opacity: da, display: "flex", alignItems: "center", gap: schrift * 0.45,
      right: Math.max(rand, ort ? breite - (ort.x + ort.w) + schrift * 0.7 : rand), top: Math.max(rand, ort ? ort.y + h * tief : rand),
      padding: `0 ${schrift * 0.8}px 0 ${schrift * 0.65}px`, borderRadius: h / 2, background: C.fg, color: "#fff",
      fontFamily: INTER, fontWeight: 650, fontSize: schrift, whiteSpace: "nowrap", boxShadow: "0 10px 24px -10px rgba(2,32,64,.5)",
    }}>
      <svg width={schrift * 1.25} height={schrift * 0.85} viewBox="0 0 25 17" fill="#fff">
        <path d="M1 1.5v14L12 8.5z" opacity={hell(0)} /><path d="M13 1.5v14L24 8.5z" opacity={hell(1)} />
      </svg>
      Vorgespult
    </div>
  );
}
