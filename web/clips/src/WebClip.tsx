// Ein Browser-Clip: Intro mit dem Weg, die Aufnahme im Fenster mit
// Adresszeile, Spotlight statt starkem Zoom, Hinweis am Ort des Geschehens, Outro.
//
// Warum so (Tims Befund 07.10.2026): Die alten Clips fingen mittendrin an
// und zoomten 1,6× auf den Klick — man sah weder, wie man hinkommt, noch den
// Zusammenhang. Hier zoomt die Kamera höchstens 1,25×; was gemeint ist, hebt
// ein Spotlight hervor, das den Rest nur abdunkelt.
import React from "react";
import {
  AbsoluteFill, Freeze, Img, OffthreadVideo, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig,
} from "remotion";
import { C, INTER } from "./theme";
import {
  Hintergrund, Intro, Outro, ease, huelle, openerExit, openerFocus, openerFrames, openerSeconds,
} from "./Bausteine";
import { Hinweis } from "./Hinweis";
import { Klicks } from "./Klick";
import { Zeiger } from "./Zeiger";
import { Raffer } from "./Raffer";
import type { Beat, Box, ClipProps, Ort } from "./typen";

export const INTRO = 2.2;   // Sekunden
export const OUTRO = 2.6;
const CHROME = 46;          // Höhe der Fensterleiste
const MAX_ZOOM = 0.25;      // 1 + 0,25

/** Die Aufnahme mit Kamera, Spotlight, Klick-Welle und Zeiger — in Pixeln der Aufnahme. */
function Aufnahme({ props, t }: { props: ClipProps; t: number }) {
  const { width: W, height: H, beats } = props.timeline;

  // Kamera: Bei einem Klick ändert sich die Seite gleich danach — der Zoom
  // geht deshalb früh zurück, damit die neue Seite im Ganzen zu sehen ist.
  // Ein Blick (`tap: false`) darf länger halten.
  // Eine Lupe zoomt NICHT — die Vergrößerung steht als Karte daneben.
  let gewicht = 0;
  let fokusBeat: Beat | null = null;
  for (const b of beats) {
    if (b.lupe) continue;
    const halt = b.halt ?? 0;
    const w = huelle(t, b.t - halt, 0.7, halt + (b.tap ? 0.5 : 1.8), 0.9);
    if (w > gewicht) { gewicht = w; fokusBeat = b; }
  }
  const fokus = fokusBeat ?? { x: W / 2, y: H / 2 };
  const zoom = 1 + MAX_ZOOM * gewicht;

  // Spotlight: bei einem Klick sofort aus (sonst stünde es auf der alten
  // Stelle der neuen Seite und träfe eine fremde Zeile), bei einer Lupe so
  // lange wie sie.
  let spot = 0;
  let aktiv: Beat | null = null;
  for (const b of beats) {
    if (!b.box) continue;
    const w = b.lupe ? huelle(t, b.t, 0.3, b.lupe - 0.2, 0.3)
      : b.tap ? huelle(t, b.t - (b.halt ?? 0), 0.6, (b.halt ?? 0) + 0.08, 0.22)
      : huelle(t, b.t - (b.halt ?? 0), 0.5, (b.halt ?? 0) + 1.6, 0.5);
    if (w > spot) { spot = w; aktiv = b; }
  }
  const box = aktiv?.box ?? null;
  const pad = 8;

  return (
    <div style={{ position: "absolute", inset: 0, overflow: "hidden" }}>
      <div style={{
        position: "absolute", width: W, height: H,
        transformOrigin: `${fokus.x}px ${fokus.y}px`, transform: `scale(${zoom})`,
      }}>
        <OffthreadVideo src={staticFile(props.video)} style={{ width: W, height: H }} muted />
        {box && spot > 0.01 && (
          <div style={{
            position: "absolute", left: box.x - pad, top: box.y - pad, width: box.w + 2 * pad, height: box.h + 2 * pad,
            borderRadius: 14, boxShadow: `0 0 0 4000px rgba(10, 28, 48, ${0.38 * spot})`,
            outline: `3px solid ${C.signal}`, opacity: spot,
          }} />
        )}
        <Klicks beats={beats} t={t} />
        <Zeiger timeline={props.timeline} t={t} />
      </div>
    </div>
  );
}

/** Where the magnified card stands in the picture (1600×900); null if it would hardly magnify. */
function lupenKarte(box: Box, W: number, fy: number, s: number): (Box & { f: number }) | null {
  const pad = 10;
  const bw = box.w + 2 * pad;
  const bh = box.h + 2 * pad;
  // So groß wie möglich, höchstens 2,4×, und es muss neben das Original passen.
  const f = Math.min(2.4, 780 / bw, 640 / bh);
  // Eine Lupe, die kaum vergrößert, ist nur eine zweite Kopie — dann
  // bleibt es beim Spotlight (das Drehbuch sollte enger zielen). Ab
  // 1,15× lohnt sie: Die Eckdaten von „Frag den Rat“ sind breit, und
  // schon 1,2× als hervortretende Karte machte sie lesbar.
  if (f < 1.15) return null;
  const w = bw * f, h = bh * f;
  const links = box.x + box.w / 2 > W / 2;   // Ziel rechts → Karte links und umgekehrt
  const mitteY = fy + (box.y + box.h / 2) * s;
  return { x: links ? 70 : 1600 - 70 - w, y: Math.max(40, Math.min(900 - 150 - h, mitteY - h / 2)), w, h, f };
}

/** Die Lupe: das Ziel vergrößert als Karte neben dem Original — in
 *  Koordinaten des ganzen Bildes (1600×900), damit sie über dem Fenster
 *  stehen darf. `fy/s` bilden die Aufnahme ins Bild ab. */
function Lupen({ props, t, fy, s }: { props: ClipProps; t: number; fy: number; s: number }) {
  const { width: W } = props.timeline;
  const { fps } = useVideoConfig();
  return (
    <>
      {/* Erst MIT dem Ereignis einblenden, nicht davor: Die Aufnahme läuft dem
          Geschehen ein paar Bilder hinterher — 0,3 s früher stand in der Lupe
          noch Lottis Begrüßung statt der Antwort (07.10.2026). */}
      {props.timeline.beats.filter((b) => b.lupe && b.box && t >= b.t && t < b.t + b.lupe + 0.3).map((b, i) => {
        const box = b.box!;
        const karte = lupenKarte(box, W, fy, s);
        if (!karte) return null;
        const pad = 10;
        const { x, y, w: kb, h: kh, f } = karte;
        const p = spring({ frame: Math.round((t - b.t) * fps), fps, config: { damping: 16, mass: 0.6 } });
        const weg = interpolate(t, [b.t + b.lupe! - 0.05, b.t + b.lupe! + 0.3], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
        const d = Math.min(p, weg);
        return (
          <div key={i} style={{
            position: "absolute", left: x, top: y, width: kb, height: kh, borderRadius: 18, overflow: "hidden",
            background: "#fff", opacity: d, transform: `scale(${0.92 + 0.08 * d})`,
            boxShadow: `0 30px 70px -20px rgba(2,32,64,.6), 0 0 0 3px ${C.signal}`,
          }}>
            <div style={{
              position: "absolute", left: -(box.x - pad) * f, top: -(box.y - pad) * f,
              width: props.timeline.width * f, height: props.timeline.height * f,
            }}>
              <OffthreadVideo src={staticFile(props.video)} muted
                style={{ width: props.timeline.width * f, height: props.timeline.height * f }} />
            </div>
          </div>
        );
      })}
    </>
  );
}

/** Fensterleiste mit der Adresse, die gerade offen ist. */
function Adresse({ props, t }: { props: ClipProps; t: number }) {
  const navs = props.timeline.navigations.filter((n) => n.t <= t);
  const url = (navs.length ? navs[navs.length - 1].url : props.timeline.startUrl)
    .replace(/^https?:\/\/[^/]+/, "ratslotse.de");
  const [host, ...rest] = url.split("/");
  return (
    <div style={{
      height: CHROME, display: "flex", alignItems: "center", gap: 14, padding: "0 18px",
      background: "#f3f6f9", borderBottom: `1px solid ${C.border}`,
    }}>
      <div style={{ display: "flex", gap: 8 }}>
        {["#ff5f57", "#febc2e", "#28c840"].map((c) => <div key={c} style={{ width: 13, height: 13, borderRadius: 7, background: c }} />)}
      </div>
      <div style={{
        flex: 1, maxWidth: 640, margin: "0 auto", height: 30, borderRadius: 9, background: "#fff",
        border: `1px solid ${C.border}`, display: "flex", alignItems: "center", padding: "0 14px",
        fontFamily: INTER, fontSize: 16, color: C.muted, whiteSpace: "nowrap", overflow: "hidden",
      }}>
        <span style={{ color: C.fg }}>{host}</span><span>/{rest.join("/")}</span>
      </div>
      <div style={{ width: 60 }} />
    </div>
  );
}

/** The browser window, sized to the height of the picture; the recording stands almost 1:1 in it. */
function Fenster({ props, t, stil, children }: {
  props: ClipProps; t: number; stil?: React.CSSProperties; children: React.ReactNode;
}) {
  const { width: W, height: H } = props.timeline;
  const { breite, hoehe, innen, s } = fenster(W, H);
  return (
    <div style={{
      position: "absolute", left: (1600 - breite) / 2, top: (900 - hoehe) / 2, width: breite, height: hoehe,
      borderRadius: 18, overflow: "hidden", background: C.card,
      boxShadow: "0 40px 90px -40px rgba(2,32,64,.55), 0 0 0 1px rgba(2,32,64,.08)", ...stil,
    }}>
      <Adresse props={props} t={t} />
      <div style={{ position: "relative", width: breite, height: innen }}>
        <div style={{ position: "absolute", left: 0, top: 0, width: W, height: H, transform: `scale(${s})`, transformOrigin: "0 0" }}>
          {children}
        </div>
      </div>
    </div>
  );
}

function fenster(W: number, H: number) {
  const innen = 900 - 2 * 26 - CHROME;
  const s = innen / H;
  return { innen, s, breite: W * s, hoehe: innen + CHROME };
}

/** The strongest picture of the clip for a good second, before the title: the
 *  first seconds decide whether somebody keeps watching, and until 27.12.2026
 *  they showed a line of text and then the start page. The window leaves to
 *  the right, as it does at the end. */
function Opener({ props }: { props: ClipProps }) {
  const { fps } = useVideoConfig();
  const t = useCurrentFrame() / fps;
  const { width: W, height: H, opener } = props.timeline;
  if (!opener) return null;
  const { weg } = openerExit(t);
  return (
    <Fenster props={props} t={opener.t} stil={{ transform: `translateX(${weg * 1500}px) scale(${1 - 0.12 * weg})` }}>
      <div style={{ position: "absolute", inset: 0, overflow: "hidden" }}>
        <div style={{
          position: "absolute", width: W, height: H, transformOrigin: openerFocus(props.timeline, 1.2),
          transform: `scale(${1.12 + 0.07 * t})`,
        }}>
          <OffthreadVideo src={staticFile(props.video)} trimBefore={Math.round(opener.t * fps)} style={{ width: W, height: H }} muted />
        </div>
      </div>
    </Fenster>
  );
}

export const WebClip: React.FC<ClipProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const { width: W, height: H, duration } = props.timeline;

  const { s, breite: fensterW, hoehe: fensterH } = fenster(W, H);
  const intro = INTRO + openerSeconds(props.timeline);
  const { dauer: openerDauer, titelAb } = openerFrames(fps);
  const mitOpener = Boolean(props.timeline.opener);

  const tv = t - intro;   // Zeit in der Aufnahme
  const ende = intro + duration;
  // Die Aufnahme läuft in ganzen Bildern, und das Schlussbild übernimmt im
  // ersten Bild danach. Bis 11/2026 kam es erst ab `t >= ende`: Bei krummer
  // Länge lag ein Bild dazwischen, in dem keins von beiden stand — ein
  // leeres Fenster, Tims „Flackern“ (08.11.2026).
  const aufnahmeVon = Math.round(intro * fps);
  const aufnahmeBilder = Math.round(duration * fps);
  const schlussbild = frame >= aufnahmeVon + aufnahmeBilder;
  const fx = (1600 - fensterW) / 2;
  const fy = (900 - fensterH) / 2 + CHROME;
  // The camera grows a target by up to MAX_ZOOM around its middle.
  const lage = (o: Ort): Box => {
    const karte = o.lupe ? lupenKarte(o.box, W, fy, s) : null;
    if (karte) return karte;
    const z = o.fest ? s : s * (1 + MAX_ZOOM);
    const { x, y, w, h } = o.box;
    return { x: fx + (x + w / 2) * s - (w * z) / 2, y: fy + (y + h / 2) * s - (h * z) / 2, w: w * z, h: h * z };
  };
  const opt = { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease } as const;
  const rein = interpolate(t, [intro - 0.55, intro + 0.1], [0, 1], opt);
  const raus = interpolate(t, [ende, ende + 0.6], [0, 1], opt);
  const introWeg = interpolate(t, [intro - 0.5, intro], [1, 0], opt) * (mitOpener ? openerExit(t).titel : 1);

  return (
    <AbsoluteFill style={{ fontFamily: INTER }}>
      <Hintergrund />
      {t < intro + 0.1 && (
        <Sequence from={mitOpener ? titelAb : 0} layout="none"><Intro meta={props} deckkraft={introWeg} /></Sequence>
      )}
      {mitOpener && <Sequence durationInFrames={openerDauer} layout="none"><Opener props={props} /></Sequence>}

      {t >= intro - 0.6 && (
        <Fenster props={props} t={Math.max(0, Math.min(tv, duration))} stil={{
          transform: `translateX(${raus * 380}px) scale(${0.94 + 0.06 * rein - 0.42 * raus})`, opacity: rein,
        }}>
          {/* Until it runs, its first frame: the window came in empty and white. */}
          {frame < aufnahmeVon && (
            <Freeze frame={0}><OffthreadVideo src={staticFile(props.video)} style={{ width: W, height: H }} muted /></Freeze>
          )}
          <Sequence from={aufnahmeVon} durationInFrames={aufnahmeBilder} layout="none">
            <Aufnahme props={props} t={tv} />
          </Sequence>
          {schlussbild && (
            <Img src={staticFile(props.letztesBild)} style={{ position: "absolute", inset: 0, width: W, height: H }} />
          )}
        </Fenster>
      )}

      {/* Lupen über allem außer dem Hinweis — in derselben Zeit wie die Aufnahme */}
      <Sequence from={aufnahmeVon} durationInFrames={aufnahmeBilder} layout="none">
        <Lupen props={props} t={tv} fy={fy} s={s} />
      </Sequence>
      {tv >= 0 && tv < duration && (
        <Raffer raffer={props.timeline.raffer} t={tv} breite={1600} schrift={19} rand={34} tief={-0.5} lage={(box) => lage({ box, fest: true })} />
      )}
      {tv >= 0 && tv < duration && (
        <Hinweis notizen={props.timeline.hinweise} t={tv} farbeName={props.farbe} lage={lage} ruhe={fy + 20}
          masse={{ breite: 1600, hoehe: 900, schrift: 29, zeile: 430, rand: 34 }} />
      )}
      {t >= ende && <Outro meta={props} ab={Math.round((ende + 0.3) * fps)} deckkraft={raus} />}
    </AbsoluteFill>
  );
};
