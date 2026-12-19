/**
 * The deep-research report as blocks (`council/report_plan.py`, Recherche Plus).
 *
 * The server sends the blocks as data (stream frame `blocks`, stored under
 * `sources.bausteine`) next to the Markdown version of the same report. This
 * module turns the model's raw data into blocks that are safe to draw: known
 * types only, empty blocks dropped, titles and jump-mark anchors in the same
 * order as the `## ` headings of the Markdown version — so the jump marks and
 * the citation numbers (taken from the Markdown) stay valid.
 */
import type { DecisionOutcome } from "@/lib/types";

export const BAUSTEIN_TYPEN = [
  "answer", "verdict", "figures", "timeline", "agenda", "positions",
  "table", "section", "next_steps", "gap",
  // Filled by the server from the database (`council/report_facts.py`).
  "procedure", "vote",
] as const;
export type BausteinTyp = (typeof BAUSTEIN_TYPEN)[number];

/** What the server sends — model output, so nothing is guaranteed. */
export type BerichtBaustein = { typ?: unknown; titel?: unknown; daten?: unknown };

export type Daten = Record<string, unknown>;

export type SichtbarerBaustein = {
  typ: BausteinTyp;
  titel: string;
  daten: Daten;
  /** Index of the heading among the report's headings (0-based), `null` without one. */
  anker: number | null;
};

/** The two blocks that answer the question come without a heading. */
const OHNE_TITEL = new Set<BausteinTyp>(["answer", "verdict"]);
/** Same defaults as the server's Markdown version (`report_plan._md_*`). */
const STANDARD_TITEL: Partial<Record<BausteinTyp, string>> = {
  next_steps: "Wie es weitergeht",
  procedure: "Verfahrensstand",
  vote: "Abstimmung",
};

export function text(wert: unknown): string {
  if (wert == null) return "";
  if (Array.isArray(wert)) return wert.map(text).filter(Boolean).join(" ");
  return String(wert).replace(/\s+/g, " ").trim();
}

export function zeilen(daten: Daten, feld: string): Daten[] {
  const roh = daten[feld];
  return Array.isArray(roh)
    ? roh.filter((z): z is Daten => typeof z === "object" && z !== null && !Array.isArray(z))
    : [];
}

function hatInhalt(typ: BausteinTyp, d: Daten): boolean {
  switch (typ) {
    case "answer": case "section": case "gap": return Boolean(text(d.text));
    case "verdict": return Boolean(text(d.text) || text(d.urteil));
    case "figures": return zeilen(d, "zahlen").length > 0;
    case "timeline": return zeilen(d, "stationen").length > 0;
    case "agenda": case "next_steps": return zeilen(d, "punkte").length > 0;
    case "positions": return zeilen(d, "positionen").length > 0;
    case "table":
      return Array.isArray(d.spalten) && d.spalten.length > 0
        && Array.isArray(d.zeilen) && d.zeilen.some(Array.isArray);
    case "procedure": return zeilen(d, "stationen").length > 0;
    case "vote": return Boolean(text(d.titel)) && outcome(d.ergebnis) !== null;
  }
}

const OUTCOMES = new Set<DecisionOutcome>(["accepted", "rejected", "postponed", "noted", "no_decision", "settled"]);

/** An outcome code from the database (`council_decisions.outcome`), or `null`. */
export function outcome(wert: unknown): DecisionOutcome | null {
  return OUTCOMES.has(wert as DecisionOutcome) ? (wert as DecisionOutcome) : null;
}

/** ISO date → „21.08.2025“; anything else stays as it is. */
export function datumDe(wert: unknown): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(text(wert));
  return m ? `${m[3]}.${m[2]}.${m[1]}` : text(wert);
}

export type Station = {
  schritt: string;
  gremium: string;
  datum: string;
  status: "erledigt" | "laeuft" | "geplant" | "aussteht" | "protokoll_aus" | "ohne_ergebnis";
  ergebnis: DecisionOutcome | null;
  abstimmung: string;
  beschluss: number | null;
  art: string;
  oeffentlich: boolean | null;
  fensterVon: string;
  fensterBis: string;
};

const STATUS = new Set(["erledigt", "laeuft", "geplant", "aussteht", "protokoll_aus", "ohne_ergebnis"]);

/**
 * The stations of a Verfahrensstand, plus which one is current: the first
 * that is running or still ahead. `aktuell` is `-1` when everything is done.
 */
export function stationen(d: Daten): { liste: Station[]; aktuell: number } {
  const liste = zeilen(d, "stationen").map((z): Station => ({
    schritt: text(z.schritt),
    gremium: text(z.gremium),
    datum: text(z.datum),
    status: (STATUS.has(text(z.status)) ? text(z.status) : "aussteht") as Station["status"],
    ergebnis: outcome(z.ergebnis),
    abstimmung: text(z.abstimmung),
    beschluss: typeof z.beschluss === "number" ? z.beschluss : null,
    art: text(z.art),
    oeffentlich: typeof z.oeffentlich === "boolean" ? z.oeffentlich : null,
    fensterVon: text(z.fenster_von),
    fensterBis: text(z.fenster_bis),
  }));
  const aktuell = liste.findIndex((s) => s.status === "laeuft" || s.status === "geplant" || s.status === "aussteht");
  return { liste, aktuell };
}

/** The blocks worth drawing, with their headings and anchors. */
export function sichtbareBausteine(roh: unknown): SichtbarerBaustein[] {
  if (!Array.isArray(roh)) return [];
  const aus: SichtbarerBaustein[] = [];
  let anker = -1;
  for (const b of roh as BerichtBaustein[]) {
    if (!b || typeof b !== "object") continue;
    const typ = b.typ as BausteinTyp;
    if (!BAUSTEIN_TYPEN.includes(typ)) continue;
    const daten = (b.daten && typeof b.daten === "object" && !Array.isArray(b.daten)) ? b.daten as Daten : {};
    if (!hatInhalt(typ, daten)) continue;
    const titel = OHNE_TITEL.has(typ) ? "" : (text(b.titel) || STANDARD_TITEL[typ] || "");
    aus.push({ typ, titel, daten, anker: titel ? ++anker : null });
  }
  return aus;
}

/** The headings, for the jump marks above the report. */
export function abschnitteAusBausteinen(bausteine: SichtbarerBaustein[]): string[] {
  return bausteine.filter((b) => b.anker !== null).map((b) => b.titel);
}

export type Ton = "pos" | "neg" | "mix" | "neutral";

/** Stance of a party or person → tint (DESIGNSPRACHE § 2, semantic tints). */
export function haltungTon(haltung: unknown): Ton {
  const haltungText = text(haltung).toLowerCase();
  if (!haltungText) return "neutral";
  if (haltungText.startsWith("dafür") || haltungText === "ja") return "pos";
  if (haltungText.startsWith("dagegen") || haltungText === "nein") return "neg";
  if (["gespalten", "uneinheitlich", "gewandelt"].some((w) => haltungText.includes(w))) return "mix";
  return "neutral";
}

/** Verdict of a yes/no block → label and tint. */
export function urteil(wert: unknown): { label: string; ton: Ton } | null {
  switch (text(wert).toLowerCase()) {
    case "ja": return { label: "Ja", ton: "pos" };
    case "nein": return { label: "Nein", ton: "neg" };
    case "teilweise": return { label: "Teilweise", ton: "mix" };
    case "offen": return { label: "Noch offen", ton: "neutral" };
    default: return null;
  }
}

/** Outcome of an agenda item in words → the outcome badge of the decision pages. */
export function ergebnisOutcome(wert: unknown): DecisionOutcome | null {
  const e = text(wert).toLowerCase();
  if (!e) return null;
  if (e.includes("abgelehnt")) return "rejected";
  if (e.includes("vertagt") || e.includes("zurückgestellt") || e.includes("verwiesen")) return "postponed";
  if (e.includes("kenntnis")) return "noted";
  if (e.includes("beschlossen") || e.includes("angenommen") || e.includes("zugestimmt")) return "accepted";
  return null;
}

/**
 * A row's text with its source appended — `[id]` as a citation chip, otherwise
 * the source in brackets — unless the text already names it (same rule as the
 * server's Markdown, `report_plan._beleg`). Rendered as ONE text, so the chip
 * stays on the line of the sentence it belongs to.
 */
export function mitBeleg(zeile: string, beleg: unknown): string {
  let b = text(beleg);
  if (!b) return zeile;
  if (/^\d{2,7}$/.test(b)) b = `[${b}]`;
  const ids = b.match(/\[(?:\d+|A\d+)\]/g);
  if (ids) {
    const fehlen = ids.filter((id) => !zeile.includes(id));
    return fehlen.length ? `${zeile} ${fehlen.join(" ")}`.trim() : zeile;
  }
  if (zeile.toLowerCase().includes("laut ")) return zeile;
  return `${zeile} (${b})`.trim();
}

/** „21.12.2026“ or „2026-12-21“ → a local date at midnight, or `null`. */
function tag(wert: unknown): Date | null {
  const t = text(wert);
  let m = /^(\d{4})-(\d{2})-(\d{2})/.exec(t);
  if (m) return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  m = /^(\d{1,2})\.(\d{1,2})\.(\d{4})/.exec(t);
  if (m) return new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1]));
  return null;
}

/**
 * How far ahead a date lies, in words: „heute“, „morgen“, „in 6 Tagen“,
 * „in 3 Wochen“, „in 2 Monaten“ — empty for the past or anything that is no
 * date. Computed in the browser, not stored: a report reopened a week later
 * must say „in 10 Tagen“, not what it said when it was written.
 */
export function abstandText(wert: unknown, heute: Date = new Date()): string {
  const d = tag(wert);
  if (!d) return "";
  const h = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate());
  const tage = Math.round((d.getTime() - h.getTime()) / 86_400_000);
  if (tage < 0) return "";
  if (tage === 0) return "heute";
  if (tage === 1) return "morgen";
  if (tage < 14) return `in ${tage} Tagen`;
  if (tage < 60) return `in ${Math.round(tage / 7)} Wochen`;
  return `in ${Math.round(tage / 30)} Monaten`;
}

export type ZahlTeile = { vor: string; wert: number; nachkomma: number; gruppiert: boolean; nach: string };

/**
 * The first number in a key figure, for counting it up: „rund 3,3 ha“ →
 * vor „rund “, 3.3, nach „ ha“. `null` for a figure without a number — and for
 * a bare year, which counting from 0 to 2027 would only make look silly.
 */
export function zahlTeile(wert: unknown): ZahlTeile | null {
  const t = text(wert);
  const m = /(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?/.exec(t);
  if (!m) return null;
  if (!m[2] && /^(19|20)\d{2}$/.test(m[1]) && t.trim() === m[0]) return null;
  const ganz = Number(m[1].replace(/\./g, ""));
  const nachkomma = m[2]?.length ?? 0;
  return {
    vor: t.slice(0, m.index),
    wert: ganz + (nachkomma ? Number(m[2]) / 10 ** nachkomma : 0),
    nachkomma,
    gruppiert: m[1].includes("."),
    nach: t.slice(m.index + m[0].length),
  };
}

// „154,9 Millionen Euro“ und „445 Prozent“ schreibt das Antwort-Modell aus (Tabellen in der Antwort).
const ZAHL_ZELLE = /^[+−-]?\s*[\d.,]+\s*(%|€|Euro|Prozent|Mio\.?|Mrd\.?|Millionen|Milliarden|Tsd\.?|ha|m²|m)?(\s*(€|Euro|Mio\.? €|Mrd\.? €))?$/;

/** Which table columns hold numbers — those are set right-aligned, so digits line up. */
export function zahlenSpalten(spalten: number, reihen: unknown[][]): boolean[] {
  return Array.from({ length: spalten }, (_, j) => {
    const zellen = reihen.map((r) => text(r[j])).filter(Boolean);
    return zellen.length > 0 && zellen.filter((z) => ZAHL_ZELLE.test(z)).length / zellen.length >= 0.6;
  });
}

/**
 * How long ago a date was: „heute“, „gestern“, „vor 5 Tagen“, „vor 3 Wochen“,
 * „vor 7 Monaten“, „vor 2 Jahren“ — empty for the future or no date. Says how
 * fresh the last station of a timeline is.
 */
export function seitText(wert: unknown, heute: Date = new Date()): string {
  const d = tag(wert);
  if (!d) return "";
  const h = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate());
  const tage = Math.round((h.getTime() - d.getTime()) / 86_400_000);
  if (tage < 0) return "";
  if (tage === 0) return "heute";
  if (tage === 1) return "gestern";
  if (tage < 14) return `vor ${tage} Tagen`;
  if (tage < 60) return `vor ${Math.round(tage / 7)} Wochen`;
  if (tage < 345) return `vor ${Math.round(tage / 30)} Monaten`;
  const jahre = Math.round(tage / 365);
  return jahre === 1 ? "vor einem Jahr" : `vor ${jahre} Jahren`;
}

const MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];

/** A date as a calendar leaf: day, short month, year — `null` for anything that is no full date. */
export function kalenderblatt(wert: unknown): { tag: number; monat: string; jahr: number } | null {
  const d = tag(wert);
  return d ? { tag: d.getDate(), monat: MONATE[d.getMonth()], jahr: d.getFullYear() } : null;
}

export type Zeitpunkt = {
  /** „27.02.“ */
  kurz: string;
  jahr: number;
  /** First station of its year — the year is set stronger there. */
  neuesJahr: boolean;
  /** Distance to the NEXT station in four steps: under 2 months, under 8, under 20, more. */
  abstand: 0 | 1 | 2 | 3;
};

/**
 * A timeline's dates for drawing: short date, year, and how far the next
 * station is — the rail between two stations is longer when more time passed.
 * `null` unless every station carries a full date (the model also writes
 * „2025“ or „Sommer 2024“); then the timeline is drawn plainly.
 */
export function zeitachse(daten: unknown[]): Zeitpunkt[] | null {
  const tage = daten.map(tag);
  if (tage.length === 0 || tage.some((d) => d === null)) return null;
  const ds = tage as Date[];
  return ds.map((d, i) => {
    const monate = i < ds.length - 1 ? Math.abs(ds[i + 1].getTime() - d.getTime()) / (30.44 * 86_400_000) : 0;
    return {
      kurz: `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.`,
      jahr: d.getFullYear(),
      neuesJahr: i === 0 || ds[i - 1].getFullYear() !== d.getFullYear(),
      abstand: monate < 2 ? 0 : monate < 8 ? 1 : monate < 20 ? 2 : 3,
    };
  });
}

/** Where today lies inside a window, 0–1 — `null` outside of it or without both dates. */
export function fensterLage(von: unknown, bis: unknown, heute: Date = new Date()): number | null {
  const a = tag(von), b = tag(bis);
  if (!a || !b || b.getTime() <= a.getTime()) return null;
  const h = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate()).getTime();
  if (h < a.getTime() || h > b.getTime()) return null;
  return (h - a.getTime()) / (b.getTime() - a.getTime());
}

export type Veraenderung = { text: string; richtung: -1 | 0 | 1 };

export type TabellenAuswertung = {
  /** Per row: how far it lies from the row above („+4 Jahre“), empty without a time column. */
  abstand: string[];
  /** Per column: the rows with its lowest and highest value and the change to each row — `null` for a column without numbers. */
  spalten: ({ min: Set<number>; max: Set<number>; delta: (Veraenderung | null)[] } | null)[];
  /** Is there anything to show between the rows? */
  zwischen: boolean;
  /** Is any lowest or highest value marked? */
  marken: boolean;
};

/**
 * The reading aids of a table as the server worked them out
 * (`council/report_table.py`, stored under `daten.auswertung`). Nothing is
 * calculated here — the iOS app shows the same strings. `null` for an older
 * report without the field, or one that does not fit the table any more.
 */
export function tabellenAuswertung(d: Daten, zeilenZahl: number, spaltenZahl: number): TabellenAuswertung | null {
  const a = d.auswertung;
  if (!a || typeof a !== "object" || Array.isArray(a)) return null;
  const roh = a as Daten;
  if (!Array.isArray(roh.abstand) || !Array.isArray(roh.spalten)) return null;
  if (roh.abstand.length !== zeilenZahl || roh.spalten.length !== spaltenZahl) return null;
  const index = (w: unknown) => new Set((Array.isArray(w) ? w : [])
    .filter((i): i is number => Number.isInteger(i) && (i as number) >= 0 && (i as number) < zeilenZahl));
  const abstand = roh.abstand.map(text);
  const spalten = roh.spalten.map((s) => {
    if (!s || typeof s !== "object" || Array.isArray(s)) return null;
    const sp = s as Daten;
    const delta = (Array.isArray(sp.delta) ? sp.delta : []).map((x): Veraenderung | null => {
      if (!x || typeof x !== "object" || !text((x as Daten).text)) return null;
      const r = (x as Daten).richtung;
      return { text: text((x as Daten).text), richtung: r === 1 || r === -1 ? r : 0 };
    });
    while (delta.length < zeilenZahl) delta.push(null);
    return { min: index(sp.min), max: index(sp.max), delta: delta.slice(0, zeilenZahl) };
  });
  return {
    abstand, spalten,
    zwischen: abstand.some(Boolean) || spalten.some((s) => s?.delta.some(Boolean)),
    marken: spalten.some((s) => s && (s.min.size > 0 || s.max.size > 0)),
  };
}
