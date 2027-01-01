// Was scripts/release_clips.py an Remotion übergibt (`--props`).

export type Box = { x: number; y: number; w: number; h: number };

/** Ein Klick (`tap`) oder Blick des Drehbuchs — Zeit in Sekunden ab `begin()`,
 *  Ort in Pixeln der Aufnahme. `box` ist der Umriss des Ziels. */
export type Beat = {
  t: number; x: number; y: number; tap: boolean; box: Box | null;
  /** Lupe: so viele Sekunden steht das Ziel vergrößert daneben. */
  lupe?: number;
  /** The picture stood still for so many seconds before `t`, so that the note
   *  could be read: camera and spotlight have been there since then. */
  halt?: number;
};

export type Seite = "rechts" | "links" | "oben" | "unten";

/** A place where something happens: `box` in pixels of the recording. */
export type Ort = {
  box: Box; seite?: Seite;
  /** The place is the magnified card, not the original. */
  lupe?: boolean;
  /** `bei()`: the camera is not on it. */
  fest?: boolean;
};

/** The note of a step (`place_notes` in scripts/release_clips.py): from the
 *  arrival at its place until the click, never shorter than it takes to read. */
export type Notiz = {
  nr: number; text: string; von: number; bis: number;
  ort?: Ort;
  /** Other places of the same step on the same page: keep them free. */
  frei?: Ort[];
};

/** A wait that runs as a time lapse (`raffe()`); the badge stands at `box`. */
export type Raffung = { von: number; bis: number; box?: Box };

export type Zeitachse = {
  width: number;
  height: number;
  duration: number;
  beats: Beat[];
  /** `say()` des Drehbuchs: ab `t` steht dieser Schritt im Bild. */
  steps: { t: number; text: string }[];
  hinweise: Notiz[];
  raffer: Raffung[];
  navigations: { t: number; url: string }[];
  startUrl: string;
  /** The moment that also opens the clip, and what the camera looks at (`opener()`). */
  opener?: { t: number; box: Box | null } | null;
  /** Die Bahn des Zeigers: Stützpunkte, dazwischen die Kurve `ruck`
   *  (Zeiger.tsx). Fehlt in App-Clips — der Simulator hat keinen Zeiger. */
  pointer?: { t: number; x: number; y: number }[];
  /** Spannen mit gedrückter Taste (Klick, Markieren). */
  presses?: { a: number; b: number }[];
};

export type Meta = {
  kicker: string;
  titel: string;
  untertitel: string;
  /** Der Weg zum Feature im Browser, z. B. ["Seitenleiste", "Mein Viertel"]. */
  weg: string[];
  /** Derselbe Weg in der App. */
  app: string[];
  /** `Highlight.farbe` — signal | primary | gruen */
  farbe?: string;
  /** Lotti im Intro (Datei aus web/frontend/public/lotti/). */
  lotti?: string;
  /** Hochformat: Wo die Aufnahme spielt — „browser" (am Telefon) zeigt `weg`,
   *  „app" zeigt `app`. Vorgabe: app. */
  ort?: "browser" | "app";
};

export type ClipProps = Meta & {
  video: string;          // Rohaufnahme im public-Verzeichnis des Laufs
  letztesBild: string;    // ihr letztes Bild (steht im Outro)
  timeline: Zeitachse;
};

export type TitelbildProps = Meta & {
  bild: string;           // ein Bild aus der Aufnahme
  breite: number;         // seine Größe in Pixeln
  hoehe: number;
};
