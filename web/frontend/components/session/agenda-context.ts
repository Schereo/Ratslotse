/* What the two views of an agenda share — the cards on the line
   (`session-page.tsx`) and the compact list (`agenda-list.tsx`). */

import { kurzfassung, topKey } from "@/components/tagesordnung";
import { shortCommittee } from "@/lib/committees";
import type { SessionCourse } from "@/lib/course";
import { decisionHref, punktHref } from "@/lib/routes";
import { onwardStops, shortDay, type SessionPhase } from "@/lib/session-page";
import type { AgendaItem, DecisionOutcome, SessionDetail, VideoResult } from "@/lib/types";

export type SessionWithCourse = SessionDetail & { course: SessionCourse; live_until?: string | null };

export const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";

/** Feste Texte (Plan § 4.6). */
export const TEXT = {
  // Am KI-Stern statt als Zeile über der Tagesordnung (Tim, 12.11.2026).
  kiVorher: "Automatisch aus Vorlage und Antrag erstellt. Verbindlich sind die Unterlagen im Ratsinfo.",
  kiNachher: "Automatisch erstellt. Verbindlich ist das Protokoll.",
  kiBericht: "Automatisch aus der Live-Übertragung der Sitzung geschrieben. Verbindlich ist das Protokoll.",
  kiWichtig: "Automatisch eingeschätzt: welche Punkte die meisten Menschen in Oldenburg betreffen.",
  anfragen: "Fragen der Mitglieder an die Verwaltung. Ein Beschluss kommt dabei nicht heraus.",
  einwohnerfragen: "Hier können Einwohner*innen dem Ausschuss Fragen stellen.",
  widmung: "Mit einer Widmung wird eine Straße oder ein Weg offiziell zur öffentlichen Straße.",
  formalakt: "Widmung, Einziehung und Umstufung machen einen Zustand amtlich, den es meist schon gibt.",
  gesperrt: "Das Ratsinfo sperrt hier auch die Überschriften. Mehr als die Zahl der Punkte ist nicht öffentlich.",
  nichtoeffentlich: "Nichtöffentlich wird beraten, wenn das öffentliche Wohl oder berechtigte Interessen Einzelner es verlangen, zum Beispiel bei Grundstücken, Personal oder Verträgen.",
};

export interface Ctx {
  data: SessionWithCourse;
  ksinr: number;
  phase: SessionPhase;
  itemsByNr: Map<string, AgendaItem>;
  course: SessionCourse;
  outcomeByItem: Record<string, DecisionOutcome | null>;
  decisionByItem: Record<string, number>;
  videoByItem: Record<string, VideoResult>;
  voteByItem: Record<string, string | null>;
  /** Nach dem Protokoll: was beschlossen wurde, in einfachen Worten — vor dem
   *  Kartentext, der die Sitzung noch ankündigt („Der Ausschuss berät …"). */
  decisionTextByItem: Record<string, string | null>;
  flashTop: string | null;
  /** Schalter `punkt-seite`: Karten ohne Beschluss führen auf die Seite des Punkts. */
  punktSeite: boolean;
  antraege: boolean;
  ausDenUnterlagen: boolean;
  /** Flag `sitzung-vorbereitung`: next stops and the date from the calendar. */
  vorbereitung: boolean;
  /** Schalter `mitlesen`: der Einstieg im Kopf (während der Sitzung als Primäraktion). */
  mitlesen: boolean;
  now: Date;
  /** Punkte mit eigener Notiz (nur dass es eine gibt, `lib/own-notes.ts`). */
  notizen: ReadonlySet<string>;
  /** Die Punkte aus dem Link (`?top=`): Karten, die sie einklappen, gehen auf. */
  tops: string[];
}

/** Wohin ein Punkt führt — nur, wo es etwas zu sehen gibt (Tims Wunsch
 *  11.11.2026): zum Beschluss, sonst zur Seite des Punkts, wenn das Backend
 *  eine verspricht (`own_page`: nicht Formalien, Fragestunde, Anfragen,
 *  Mitteilungen). */
export function zielVon(ctx: Ctx, nr: string): string | null {
  const decisionId = ctx.decisionByItem[topKey(nr)];
  if (decisionId != null) return decisionHref(decisionId);
  return ctx.punktSeite && ctx.course.items[nr]?.own_page ? punktHref(ctx.ksinr, nr) : null;
}

/** Unter die Kopfzeile und die Etappen-Leiste, nicht dahinter. */
export const SPRUNGZIEL = "scroll-mt-32 breit:scroll-mt-20";

/** „danach Finanzen & Beteiligungen 03.02., Rat 22.02.“ — where the item goes
 *  next. The minutes phase names only what is still ahead. */
export function danachText(ctx: Ctx, nr: string): string | null {
  const stopps = onwardStops(ctx.course.items[nr]?.next_stops, ctx.phase === "protocol", ctx.now);
  if (!stopps.length) return null;
  return `danach\u00a0${stopps.map((s) =>
    // Gremium und Tag gehören zusammen in eine Zeile.
    `${shortCommittee(s.committee)}\u00a0${shortDay(s.session_date, ctx.data.session_date)}${s.public ? "" : ", nichtöffentlich"}`).join(", ")}`;
}

export const satzanfang = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);

/** What to say about an item, best source first: after the session the report
 *  of the evening or the decision, before it the summary of the template —
 *  „frame“ items (questions, announcements) get a fixed sentence. */
export function itemText(ctx: Ctx, nr: string): { text: string | null; report: boolean; frame: boolean } {
  const item = ctx.course.items[nr];
  const agenda = ctx.itemsByNr.get(nr);
  const key = topKey(nr);
  const frame = item?.type === "question_time" || item?.type === "inquiries" || item?.type === "announcement";
  // Neben „Angenommen“ stand der Vorschlag der Vorlage: 80 statt 70 Cent fürs
  // Parken, beschlossen waren 75 (Rat 21.12.2026).
  const report = ctx.outcomeByItem[key] ? null : agenda?.report_text ?? null;
  if (report) return { text: report, report: true, frame };
  const summary = agenda ? kurzfassung(agenda) : null;
  if (!frame) return { text: ctx.decisionTextByItem[key] ?? summary, report: false, frame };
  const gremium = /^rat\b/i.test(ctx.data.committee.trim()) ? "dem Rat" : "dem Ausschuss";
  return {
    text: item.type === "question_time" ? TEXT.einwohnerfragen.replace("dem Ausschuss", gremium)
      : item.type === "inquiries" ? TEXT.anfragen : summary,
    report: false, frame,
  };
}

/** What the formalities are about, from their titles. */
export function formalitiesLabel(titles: string[]): string {
  const parts: string[] = [];
  if (titles.some((t) => /beschlussf/i.test(t))) parts.push("Beschlussfähigkeit");
  if (titles.some((t) => /tagesordnung/i.test(t))) parts.push("Tagesordnung");
  const minutes = titles.filter((t) => /protokoll/i.test(t) && /Nr\./.test(t)).length;
  if (minutes || titles.some((t) => /protokoll/i.test(t))) parts.push(minutes > 1 ? "Protokolle" : "Protokoll");
  return parts.join(", ");
}
