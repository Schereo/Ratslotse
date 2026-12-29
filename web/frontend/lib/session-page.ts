/* Die neue Sitzungsseite (Plan `docs/plan-sitzungsseite-kurs.md`, Schritt 3):
   was rechnet, steht hier und ist getestet; die Komponenten in
   `components/session/` zeichnen nur. */

import { isLiveNow, localTodayISO, timeOnDay, type LiveSession } from "@/lib/live";
import type { DecisionOutcome } from "@/lib/types";

/** Vier Zustände derselben Sitzung (Plan § 4.3). `protocol`: Hier kommt
 *  nichts mehr — das Protokoll ist da oder seit über einem Jahr ausgeblieben. */
export type SessionPhase = "before" | "live" | "past" | "protocol";

/** 189 sessions of 2006 to 2025 never got minutes in the council information
 *  system; their pages promised them for later. Same number:
 *  `MINUTES_WAIT_DAYS` in `council/course.py`. */
const MINUTES_WAIT_DAYS = 365;

export function sessionPhase(
  s: { session_date: string; has_protocol?: boolean } & LiveSession,
  now: Date = new Date(),
): SessionPhase {
  if (s.has_protocol) return "protocol";
  if (isLiveNow(s, now)) return "live";
  const tag = String(s.session_date).slice(0, 10);
  const heute = localTodayISO(now);
  if (tag > heute) return "before";
  if (tag < heute) {
    const age = (new Date(`${heute}T12:00:00`).getTime() - new Date(`${tag}T12:00:00`).getTime()) / 86_400_000;
    return age > MINUTES_WAIT_DAYS ? "protocol" : "past";
  }
  // Heute und nicht live: vor dem Beginn oder nach dem Ende. Bis 23.12.2026
  // stand nach einer Sitzung bis Mitternacht wieder „Kalender“ und „Mitlesen“ da.
  const beginn = timeOnDay(s.session_time, now);
  return beginn && now >= beginn ? "past" : "before";
}

/** „Heute", „Morgen" oder der Wochentag — der Anfang des Kickers. */
export function dayWord(sessionDate: string, now: Date = new Date()): string {
  const heute = localTodayISO(now);
  const morgen = localTodayISO(new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 12));
  const tag = String(sessionDate).slice(0, 10);
  if (tag === heute) return "Heute";
  if (tag === morgen) return "Morgen";
  return new Date(`${tag}T12:00:00`).toLocaleDateString("de-DE", { weekday: "long" });
}

/** „Montag · 21.09.2026 · 17:00 Uhr": der Kicker in einer Zeile. Der Ort steht
 *  in der Zeile unter dem Namen — im Kicker schob er die Aktionen in eine
 *  eigene Reihe (23.12.2026). */
export function sessionKicker(
  s: { session_date: string; session_time?: string | null },
  now: Date = new Date(),
): string {
  const tag = String(s.session_date).slice(0, 10);
  const [j, m, d] = tag.split("-");
  const teile = [dayWord(tag, now), `${d}.${m}.${j}`];
  if (s.session_time) teile.push(`${s.session_time.slice(0, 5)} Uhr`);
  return teile.join(" · ");
}

export const OUTCOME_ORDER: DecisionOutcome[] = ["accepted", "noted", "postponed", "rejected", "settled", "no_decision"];

/** Zählung der Ergebnisse unter dem Kurs („7 Angenommen · 4 Zur Kenntnis …")
 *  — Ergebnisse von PUNKTEN, keine Abstimmungsgrafik (Plan 3.13). Null
 *  entfällt; `withResult` ist die Zahl der Punkte mit einem Ergebnis. */
export function outcomeCounts(
  itemNumbers: string[], outcomeByItem: Record<string, DecisionOutcome | null>,
): { counts: [DecisionOutcome, number][]; withResult: number } {
  const zahl = new Map<DecisionOutcome, number>();
  let mit = 0;
  for (const nr of itemNumbers) {
    const o = outcomeByItem[nr.replace(/^\p{L}+\s+/u, "").trim()];
    if (!o) continue;
    mit += 1;
    zahl.set(o, (zahl.get(o) ?? 0) + 1);
  }
  return { counts: OUTCOME_ORDER.filter((o) => zahl.get(o)).map((o) => [o, zahl.get(o)!]), withResult: mit };
}

/** Aufeinanderfolgende Formalakte (Widmung, Einziehung, Umstufung) teilen
 *  sich eine Karte (Plan § 4.2). Gibt Gruppen von Nummern zurück — eine
 *  Gruppe mit einem Punkt ist eine gewöhnliche Karte. */
export function groupFormalActs(items: string[], isFormalAct: (nr: string) => boolean): string[][] {
  const out: string[][] = [];
  for (const nr of items) {
    const last = out[out.length - 1];
    if (last && isFormalAct(nr) && isFormalAct(last[last.length - 1])) last.push(nr);
    else out.push([nr]);
  }
  return out;
}

const ZAHLWORT = ["Null", "Ein", "Zwei", "Drei", "Vier", "Fünf", "Sechs", "Sieben", "Acht", "Neun", "Zehn", "Elf", "Zwölf"];

/** „Drei Widmungen" — der Titel einer Formalakt-Karte. */
export function formalActTitle(titles: string[]): string {
  const n = titles.length;
  const zahl = n < ZAHLWORT.length ? ZAHLWORT[n] : String(n);
  const alle = (re: RegExp) => titles.every((t) => re.test(t));
  const art = alle(/widmung/i) && !titles.some((t) => /einziehung/i.test(t)) ? "Widmungen"
    : alle(/einziehung/i) ? "Einziehungen"
    : alle(/umstufung/i) ? "Umstufungen"
    : "straßenrechtliche Formalakte";
  return `${zahl} ${art}`;
}

/** „Ö 11.1" → „11.1" für die große Nummer; das „Ö" steht davor in Muted. */
export function splitNumber(nr: string): { prefix: string; rest: string } {
  const m = nr.match(/^(\p{L}+)\s+(.*)$/u);
  return m ? { prefix: m[1], rest: m[2] } : { prefix: "", rest: nr };
}

/** The title for a row of the agenda list: without what is the same on every
 *  item („der Stadt Oldenburg (Oldb)“) and, where the applicant stands beside
 *  it, without „Antrag … vom 12.11.2026:“. Extra budget grants start with the
 *  amount instead of six words that they all share. The pages keep the full
 *  title. */
export function listTitle(title: string, withApplicant: boolean): string {
  // Not where the sentence needs it („… in der Stadt Oldenburg“, „der Stadt
  // Oldenburg und der Stiftungen“) and not where it is about the name itself.
  let t = /\bNamens\b/.test(title) ? title : title
    .replace(/(\p{L}+)\s+der Stadt Oldenburg \(Oldb\)(?!\s*(?:,|und der|und des|sowie))/gu, (all, before: string) =>
      /^(?:in|von|mit|bei|an|aus|zu|zwischen|gegenüber)$/i.test(before) ? all : before)
    .replace(/\s*\(Oldb\)/g, "");
  if (withApplicant) t = t.replace(/^(?:Gemeinsamer\s+)?Antrag\s.{2,80}?\bvom \d{1,2}\.\d{1,2}\.\d{2,4}\s*[:–-]\s*/u, "");
  t = t.replace(/^(Über|Außer)planmäßige Bewilligung von Mehr(?:aufwendungen|auszahlungen|ausgaben)(?: und Mehr\p{L}+)? in Höhe von (?:rund )?([\d.,]+) (?:Euro|€) /u,
    (_, art: string, betrag: string) => `${betrag} € ${art.toLowerCase()}planmäßig `);
  return t.replace(/"([^"]+)"/g, "„$1“").trim() || title;
}

/** Die Stationen vor dieser Sitzung. Der Weg kommt nach Tag und Uhrzeit
 *  geordnet: Der Ausschuss um 16 Uhr zählt für den Rat um 18 Uhr mit. */
export function priorStations<T extends { ksinr: number; session_date: string }>(journey: T[], ksinr: number, date: string): T[] {
  const hier = journey.findIndex((s) => s.ksinr === ksinr);
  return hier < 0 ? journey.filter((s) => s.session_date < date) : journey.slice(0, hier);
}

/** „14.12.“ — with the year where it is not the one of `ref`. */
export function shortDay(iso: string, ref: string): string {
  const tag = `${iso.slice(8, 10)}.${iso.slice(5, 7)}.`;
  return iso.slice(0, 4) === ref.slice(0, 4) ? tag : `${tag}${iso.slice(0, 4)}`;
}

/** The stops a card names after „danach“: the next public one and, where it is
 *  another, the council that decides. Without a public one the administrative
 *  committee, which meets behind closed doors. `ahead`: only what is still to
 *  come — once the minutes are there, the past stops stand in the history. */
export function onwardStops<T extends { committee: string; session_date: string; public: boolean }>(
  stops: T[] | undefined, ahead: boolean, now: Date = new Date(),
): T[] {
  const heute = localTodayISO(now);
  const folge = (stops ?? []).filter((s) => !ahead || s.session_date.slice(0, 10) >= heute);
  const offen = folge.filter((s) => s.public);
  if (!offen.length) return folge.slice(0, 1);
  const rat = offen.find((s) => /^rat\b/i.test(s.committee.trim()));
  return rat && rat !== offen[0] ? [offen[0], rat] : [offen[0]];
}

/** Wie weit ein erwartetes Datum entfernt ist, grob: „in den nächsten
 *  Tagen", „in etwa einer Woche", „in etwa 5 Wochen" — eine Schätzung
 *  soll nicht genauer klingen, als sie ist. `null`, wenn es schon vorbei ist. */
export function roughlyIn(isoDate: string, now: Date = new Date()): string | null {
  const ziel = new Date(`${isoDate.slice(0, 10)}T12:00:00`);
  const heute = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 12);
  const tage = Math.round((ziel.getTime() - heute.getTime()) / 86_400_000);
  if (tage < 0) return null;
  if (tage <= 4) return "in den nächsten Tagen";
  const wochen = Math.round(tage / 7);
  return wochen <= 1 ? "in etwa einer Woche" : `in etwa ${wochen} Wochen`;
}

const KEIN_SATZENDE = /(?:^|[\s(„"])(?:\p{L}|\d{1,2}|Nr|Abs|Art|Str|St|Dr|Prof|ca|rd|bzw|inkl|zzgl|gem|lfd|ggf|evtl|Mio|Mrd|Tsd|vgl|sog|max|min)\.$/u;

/** Der erste Satz eines Textes. „Ab 1. März …“ und „z. B.“ enden nicht am
 *  ersten Punkt — auf der Karte stand sonst nur „Ab 1.“. */
export function firstSentence(text: string | null | undefined): string | null {
  const t = text?.trim();
  if (!t) return null;
  for (const m of t.matchAll(/[.!?](?=\s|$)/g)) {
    const satz = t.slice(0, m.index + 1);
    const danach = t.slice(m.index + 1).trimStart();
    if (!danach) return satz;
    if (!KEIN_SATZENDE.test(satz) && !/^\p{Ll}/u.test(danach)) return satz;
  }
  return t;
}

/** „steht/stand am 21.09.2026 wieder auf der Tagesordnung" — die spätere
 *  Sitzung kann inzwischen selbst vorbei sein. */
export function againOnAgenda(next: { session_date: string; item_number: string }, datum: string, now: Date = new Date()): string {
  const verb = String(next.session_date).slice(0, 10) >= localTodayISO(now) ? "steht" : "stand";
  return `${verb} am ${datum} wieder auf der Tagesordnung (${next.item_number})`;
}
