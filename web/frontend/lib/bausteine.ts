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
  "quotes", "table", "section", "next_steps", "gap",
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
/** Same default as the server's Markdown version (`report_plan._md_steps`). */
const STANDARD_TITEL: Partial<Record<BausteinTyp, string>> = { next_steps: "Wie es weitergeht" };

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
    case "quotes": return zeilen(d, "zitate").length > 0;
    case "table":
      return Array.isArray(d.spalten) && d.spalten.length > 0
        && Array.isArray(d.zeilen) && d.zeilen.some(Array.isArray);
  }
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
