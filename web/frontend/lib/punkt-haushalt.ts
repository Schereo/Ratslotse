/* Der Kasten „Im Haushalt“ auf der Punkt-Seite: nur noch Anzeige. Welche
   Zahlenreihen zu einem Punkt gehören, entscheidet der Server
   (`council/punkt_haushalt.py`); die Werte kommen exakt, gerundet wird hier
   genau einmal. */

import type { ApiAntwort } from "@/lib/vertrag";
import { amount } from "@/lib/haushalt";

export type HaushaltKontext = NonNullable<ApiAntwort<"/council/session/{ksinr}/item">["budget_context"]>;
export type HaushaltBlock = HaushaltKontext["blocks"][number];

/** Ein Wert in seiner Einheit — hinter jedem Euro-Wert steht das €-Zeichen. */
export function wert(v: number | null | undefined, unit: string): string {
  if (v == null || !Number.isFinite(v)) return "—";
  if (unit === "percent") return `${v.toLocaleString("de-DE", { maximumFractionDigits: 1 })}\u00a0%`;
  if (unit === "EUR") {
    const a = amount(v);
    return `${a.value}\u00a0${a.unit.replace(" ", "\u00a0")}`;
  }
  return Math.round(v).toLocaleString("de-DE");
}

/** Ein Anteil, einmal gerundet. Unter einem Zehntelprozent stünde „0,0 %“ —
 *  eine Zahl, die nichts sagt, obwohl wir sie genau kennen. */
export function anteil(percent: number): string {
  if (percent > 0 && percent < 0.1) return "weniger als 0,1\u00a0%";
  return `${percent.toLocaleString("de-DE", { maximumFractionDigits: percent < 10 ? 1 : 0 })}\u00a0%`;
}

/** „481.300 € sind 0,8 % der geplanten Aufwendungen 2025 dieses Teilhaushalts.“ */
export function anteilSatz(share: NonNullable<HaushaltBlock["share"]>): string {
  const betrag = `${Math.round(share.amount).toLocaleString("de-DE")}\u00a0€`;
  return `${betrag} sind ${anteil(share.percent)} der geplanten Aufwendungen ${share.year} dieses Teilhaushalts.`;
}

export type HaushaltAusgang = NonNullable<HaushaltBlock["outcomes"]>[number];

/** „Aufwendungen 2026, Prognose“ — Aufwendungen, weil „Ergebnis“ im Haushalt
 *  Erträge minus Aufwendungen heißt. */
export function ausgangTitel(o: HaushaltAusgang): string {
  return `Aufwendungen ${o.year}, ${o.kind === "result" ? "tatsächlich" : "Prognose"}`;
}

/** „3,6 Mio. € über dem Plan, Stand 30.09.2026“ — die Abweichung nennt die
 *  Quelle selbst. Rechnet sie mit einem anderen Plan als dem in der Tabelle,
 *  steht er dabei, sonst widersprächen sich zwei Zahlen ohne Erklärung.
 *  Unter einem Tausendstel gilt „wie geplant“: „40,3 Mio. €, 6.781 € über dem
 *  Plan von 40,2 Mio. €“ liest sich gerundet wie ein Rechenfehler. */
export function ausgangSatz(o: HaushaltAusgang): string {
  const teile: string[] = [];
  if (o.deviation != null) {
    teile.push(Math.abs(o.deviation) < Math.abs(o.amount) / 1000
      ? (o.plan != null ? "wie zuletzt geplant" : "wie geplant")
      : `${wert(Math.abs(o.deviation), "EUR")} ${o.deviation > 0 ? "über" : "unter"} dem Plan${
        o.plan != null ? ` von zuletzt ${wert(o.plan, "EUR")}` : ""}`);
  }
  if (o.as_of) teile.push(`Stand ${o.as_of.slice(0, 10).split("-").reverse().join(".")}`);
  return teile.join(", ");
}

/** „Bis 2026 hieß dieser Teilhaushalt „Kultur, Museen, Sport“. Sport steht ab
 *  2027 im Teilhaushalt 12.“ — der Name allein erklärt den Sprung nicht. */
export function umbenanntSatz(r: NonNullable<HaushaltBlock["renamed_from"]>): string {
  const nr = (n: number) => `Teilhaushalt\u00a0${String(n).padStart(2, "0")}`;
  return [`Bis ${r.until} hieß dieser Teilhaushalt „${r.name}“.`,
    ...r.moved.map((m) => m.direction === "to"
      ? `${m.topic} steht ab ${r.until + 1} im ${nr(m.sub_budget)}.`
      : `${m.topic} stand bis dahin im ${nr(m.sub_budget)}.`)].join(" ");
}

/** Wohin der Kasten in den Haushalts-Bereich führt — nur für Konten mit dem
 *  Recht dazu (`lib/rechte.ts`); der Server nennt die Seite, nicht den Pfad. */
const SEITEN: Record<string, string> = {
  sub_budgets: "/haushalt/bereich", products: "/haushalt/produkte", enterprises: "/haushalt/konzern",
  taxes: "/haushalt/steuer", debt: "/haushalt/schulden", plan_actual: "/haushalt/plan-ist",
};
export function haushaltSeite(page: string | null | undefined): string | null {
  return page ? SEITEN[page] ?? null : null;
}

/** Die Jahresspalte: Ein Satz „gilt ab“ dem Jahr, eine Summe gehört zu ihm. */
export function jahrSpalte(basis: string): string {
  return basis === "rate" ? "Ab" : "Jahr";
}
