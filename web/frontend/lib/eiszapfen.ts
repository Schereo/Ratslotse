/**
 * Die Form einer Eiszapfen-Reihe — reine Geometrie, kein React.
 *
 * Bis 12/2026 (erste Fassung) hing an jeder Kante dieselbe 208-px-Kachel,
 * waagerecht wiederholt: Auf einer breiten Kopfleiste sah man das Muster,
 * und die Zapfen waren gleichschenklige Dreiecke (Tims Befund: „könnten
 * irgendwie noch ein wenig schöner aussehen“). Jetzt wird die Reihe je Fläche
 * gebaut:
 *
 * - **Eine Hüllkurve** aus zwei langsamen Sinuswellen bestimmt, wo die langen
 *   Zapfen hängen — sie wachsen in Gruppen, nicht gleichverteilt.
 * - **Schlank und hohl geschwungen**: oben breit, die Flanken laufen konkav
 *   zur Spitze, die Spitze neigt sich leicht. Breite wächst mit der Länge.
 * - **Eine Schneekante** darüber mit runden Enden und weichen Buckeln — sie
 *   verdeckt die Wurzeln, und die Reihe hängt an etwas.
 *
 * Gewürfelt wird mit einem festen Startwert je Fläche (`saat`): Dieselbe
 * Fläche trägt bei jedem Zeichnen dieselben Zapfen, und weil von links nach
 * rechts gebaut wird, ändert eine neue Breite nur das rechte Ende.
 */

export const KANTE = 4.5;
/** Längster Zapfen ohne Vorgabe — an einer Kopfleiste, unter der Platz ist. */
export const LAENGSTE = 26;

export interface Eiszapfenreihe {
  /** Die Schneekante als ein Pfad. */
  kante: string;
  /** Je Zapfen ein Pfad. */
  zapfen: string[];
  /** Ein Glanzstrich je längerem Zapfen. */
  glanz: string[];
}

/** mulberry32 über einem FNV-Hash des Startworts — klein, schnell, reproduzierbar. */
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

/** `laengste` kappt die Reihe für enge Stellen: Unter einer Kachel im Raster
 *  liegen nur 16 px bis zur nächsten, und was länger ist, verschwindet
 *  hinter ihr. Die Proportionen bleiben, die ganze Reihe wird kürzer. */
export function eiszapfenreihe(breite: number, saat: string, laengste = LAENGSTE): Eiszapfenreihe {
  const r = zufall(saat);
  const kurz = laengste < 13;
  const phase = [r() * 6.28, r() * 6.28];
  const huelle = (x: number) => 0.6 + 0.3 * Math.sin(x / 53 + phase[0]) + 0.2 * Math.sin(x / 21 + phase[1]);

  const reihe: { x: number; w: number; l: number; neigung: number }[] = [];
  let x = 5 + r() * 8;
  while (x < breite - 8) {
    const h = Math.max(0.15, Math.min(1, huelle(x)));
    const kuerzeste = Math.min(6, laengste * 0.45);
    const l = kuerzeste + Math.pow(r(), 1.1) * h * (laengste - kuerzeste);
    // Kurze Zapfen schlank gebaut sehen aus wie Wimpern — sie werden
    // gedrungener und stehen lockerer.
    const w = kurz ? Math.min(8, 3.4 + l * 0.42 + r() * 1.2) : Math.min(10, 3 + l * 0.24 + r() * 1.4);
    if (x + w > breite - 5) break;
    reihe.push({ x, w, l, neigung: (r() - 0.5) * l * 0.1 });
    x += w + (kurz ? 2.5 + r() * 9 : 1.2 + r() * 6);
  }

  // Schneekante: rechts herum, runde Enden, Unterkante in weichen Buckeln.
  const rund = Math.min(5, breite / 4);
  let kante = `M0 0H${breite}C${f(breite)} ${KANTE} ${f(breite - rund * 0.4)} ${KANTE + 1.2} ${f(breite - rund)} ${KANTE + 1.2}`;
  let cx = breite - rund;
  while (cx > rund) {
    const schritt = Math.min(cx - rund, 6 + r() * 10);
    if (schritt < 2) break;
    const tief = KANTE + 1.6 + r() * 2.4;
    kante += `Q${f(cx - schritt / 2)} ${f(tief)} ${f(cx - schritt)} ${f(KANTE + 0.6 + r() * 0.8)}`;
    cx -= schritt;
  }
  kante += `L${f(rund)} ${KANTE + 1.2}C${f(rund * 0.4)} ${KANTE + 1.2} 0 ${KANTE} 0 0Z`;

  const zapfen = reihe.map(({ x, w, l, neigung }) => {
    const y0 = KANTE, m = x + w / 2 + neigung, spitze = y0 + l;
    return `M${f(x)} ${y0}C${f(x + w * 0.08)} ${f(y0 + l * 0.3)} ${f(m - w * 0.1)} ${f(y0 + l * 0.66)} ${f(m)} ${f(spitze)}`
      + `C${f(m + w * 0.1)} ${f(y0 + l * 0.66)} ${f(x + w * 0.92)} ${f(y0 + l * 0.3)} ${f(x + w)} ${y0}Z`;
  });
  const glanz = reihe.filter((z) => z.l > 7.5).map(({ x, w, l, neigung }) => {
    const y0 = KANTE + 2;
    return `M${f(x + w * 0.3)} ${y0}Q${f(x + w * 0.34 + neigung * 0.3)} ${f(y0 + l * 0.35)} ${f(x + w * 0.47 + neigung * 0.75)} ${f(y0 + l * 0.62)}`;
  });
  return { kante, zapfen, glanz };
}
