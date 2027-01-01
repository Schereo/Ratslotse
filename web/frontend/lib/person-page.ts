/**
 * What the person page (`/council/person`) works out from its data: the way
 * through the committees, the seat in the council, the prepared mail.
 * Pure functions, no JSX — the components are in `components/person/`.
 */
import { shortCommittee } from "./committees";
import { KONTAKT_EMAIL } from "./kontakt";
import { ratsjahre } from "./ratsjahre";
import { personHref } from "./routes";
import { SITE } from "./sitemap";
import type { MemberDetail } from "./types";
import type { ApiAntwort } from "./vertrag";

export type MemberDirectory = ApiAntwort<"/council/member-directory">;
export type Statement = NonNullable<ApiAntwort<"/council/person/{slug}/statement">["statement"]>;
type Elected = ApiAntwort<"/council/elected/{slug}">;
export type Contact = ApiAntwort<"/council/person/{slug}/contact", "post">["contacts"][number];

/* ── The seat in the council ──────────────────────────────────────────────── */

export type CouncilSeat = {
  /** Seats in ballot order; `own` marks the person's list, `me` the person. */
  seats: { own: boolean; me: boolean }[];
  /** What stands in the middle: the list, or "fraktionslos" for somebody who
   *  left it after the election. */
  list: string;
  /** The list they were elected on. */
  electedOn: string;
  color: string;
  colorDark: string;
  /** Everyone else elected on the same list. */
  others: { slug: string; name: string }[];
};

/** Where this person sits, from the public directory — `null` for everyone
 *  who holds no seat in the council in office. */
export function councilSeat(d: MemberDirectory | null | undefined, slug: string): CouncilSeat | null {
  if (!d?.term_start) return null;
  const me = d.current.find((p) => p.slug === slug);
  if (!me?.party || !me.color) return null;
  const left = me.affiliation;
  return {
    // Whoever left a list no longer counts for it: neither on their own page
    // nor on the pages of the others.
    seats: d.current.map((p) => ({ own: left ? p.slug === slug : p.party === me.party && !p.affiliation, me: p.slug === slug })),
    list: left ? left.split(" (")[0] : me.party,
    electedOn: me.party,
    color: left ? "hsl(var(--foreground))" : me.color,
    colorDark: left ? "hsl(var(--foreground))" : me.color_dark ?? me.color,
    others: d.current.filter((p) => p.party === me.party && p.slug !== slug)
      .map((p) => ({ slug: p.slug, name: p.name })),
  };
}

/* ── The first sentence ───────────────────────────────────────────────────── */

/** In full once per page: whoever comes from a search, or quotes the sentence
 *  alone, does not know which council. */
const COUNCIL = "Rat der Stadt Oldenburg";

const und = (parts: readonly string[]) => new Intl.ListFormat("de", { type: "conjunction" }).format(parts);

/** Terms, area and votes of somebody in office: "Seit 2016 im Rat der Stadt
 *  Oldenburg. Zuletzt 2026 im Wahlbereich Nordwest gewählt, mit 1.172
 *  Personenstimmen." */
export function mandateSentence(g: Elected, term: number): string {
  const votes = g.votes != null ? `mit ${g.votes.toLocaleString("de-DE")} Personenstimmen` : null;
  const area = `im Wahlbereich ${g.area_name}`;
  const successor = g.mandate === "successor";
  const years = ratsjahre(g.council_years);
  if (!years.length) {
    return `Seit November ${term} im ${COUNCIL}, ${successor ? "nachgerückt" : "gewählt"} ${area}${votes ? ` ${votes}` : ""}.`;
  }
  // Back after a break: the time that runs now starts with the new term.
  if (g.council_years.at(-1)?.last !== null) years.push(`seit ${term}`);
  const inCouncil = years.length === 1 && years[0].startsWith("seit")
    ? `S${years[0].slice(1)} im ${COUNCIL}.` : `Im ${COUNCIL} ${und(years)}.`;
  return `${inCouncil} Zuletzt ${term} ${area} ${successor ? "nachgerückt" : "gewählt"}${votes ? `, ${votes}` : ""}.`;
}

/** Spans that follow on each other, as one: a term ends on 31 October, the
 *  next starts the day after. Oldest first; `to: null` runs on. */
function unbroken<T extends string | null>(spans: readonly { from: string; to: T }[]): { from: string; to: T }[] {
  const out: { from: string; to: T }[] = [];
  for (const s of spans) {
    const prev = out[out.length - 1];
    if (!prev || (prev.to !== null && day(s.from) - day(prev.to) >= 40)) out.push({ ...s });
    else if (prev.to !== null && (s.to === null || s.to > prev.to)) prev.to = s.to;
  }
  return out;
}

/** "seit 2005" or, with a break, "2005–2006" and "2011–2021". */
export function rowYears(row: Pick<PathRow, "spans">): string[] {
  return unbroken(row.spans).map(({ from, to }) => {
    const [a, b] = [year(from), to && year(to)];
    return !b ? `seit ${a}` : a === b ? a : `${a}–${b}`;
  });
}

/** "Von 2006 bis 2026 im Rat der Stadt Oldenburg." or, with a break, "Im Rat
 *  der Stadt Oldenburg 1996–2021 und 2022–2026." The protocols start in 2006: whoever sat in the council then
 *  may have been there before, so without terms of office only the end is
 *  given. */
export function pastSentence(data: MemberDetail | null): string {
  const attended = data?.committees.find((c) => c.committee === "Rat");
  if (!data || !attended) return "";
  const terms = (data.ris?.memberships ?? [])
    .filter((m) => m.committee === "Rat" && m.valid_from)
    .map((m) => ({ from: m.valid_from as string, to: m.valid_until ?? attended.last }))
    .sort((a, b) => a.from.localeCompare(b.from));
  if (!terms.length && year(attended.first) === "2006") {
    return `Bis ${year(attended.last)} im ${COUNCIL}. Die Protokolle beginnen 2006.`;
  }
  const spans = unbroken(terms.length ? terms : [{ from: attended.first, to: attended.last }]);
  const text = spans.map(({ from, to }) => (year(from) === year(to) ? year(from) : `${year(from)}–${year(to)}`));
  if (spans.length > 1) return `Im ${COUNCIL} ${und(text)}.`;
  const [{ from, to }] = spans;
  return year(from) === year(to) ? `${year(from)} im ${COUNCIL}.` : `Von ${year(from)} bis ${year(to)} im ${COUNCIL}.`;
}

/** "Vorsitz im Rat und im Ausschuss Kultur. Stellvertretender Vorsitz in den
 *  Ausschüssen Schule und Sport." — empty for everybody without one. */
export function chairSentence(ris: MemberDetail["ris"]): string {
  const open = (ris?.memberships ?? []).filter((m) => !m.valid_until);
  const of = (r: Role, title: string) => {
    const held = open.filter((m) => role(m.role) === r).map((m) => m.committee);
    const names = held.filter((c) => c !== "Rat").map(shortCommittee);
    const where = [
      held.includes("Rat") ? "im Rat" : null,
      names.length ? `${names.length > 1 ? "in den Ausschüssen" : "im Ausschuss"} ${und(names)}` : null,
    ].filter(Boolean);
    return where.length ? `${title} ${where.join(names.length > 1 ? " sowie " : " und ")}.` : "";
  };
  return [of("chair", "Vorsitz"), of("deputy", "Stellvertretender Vorsitz")].filter(Boolean).join(" ");
}

/* ── The way through the committees ───────────────────────────────────────── */

export type Role = "chair" | "deputy" | "member";
export type PathSpan = { from: string; to: string | null; role: Role };
export type PathRow = {
  committee: string;
  spans: PathSpan[];
  /** Still in office. */
  current: boolean;
  /** What to say about the role, `null` for an ordinary seat. */
  note: string | null;
  /** Sessions attended, `null` when no attendance list names the person. */
  sessions: number | null;
};

const role = (raw: string | null): Role =>
  !raw || !/vorsitz/i.test(raw) ? "member" : /stellv|stv\./i.test(raw) ? "deputy" : "chair";

/** The council information system's words, short. An ordinary member gets
 *  none — that is what being listed means. */
function roleNote(raw: string | null): string | null {
  const r = role(raw);
  if (r === "chair") return "Vorsitz";
  if (r === "deputy") return "stellv. Vorsitz";
  if (raw && /vertreter/i.test(raw)) return "Vertretung";
  // A small group without a seat of its own sends someone who may speak but
  // not vote (§ 71 (4) NKomVG).
  if (raw && /grundmandat/i.test(raw)) return "derzeit ohne Stimmrecht";
  return null;
}

const year = (iso: string) => iso.slice(0, 4);

/** The latest chair somebody held in a committee: "Vorsitz 2016–2021"; for
 *  somebody who was only ever a stand-in there, that. */
function pastNote(spans: (PathSpan & { raw: string | null })[]): string | null {
  const chair = [...spans].reverse().find((s) => s.role !== "member");
  if (!chair) return spans.every((s) => roleNote(s.raw) === "Vertretung") ? "Vertretung" : null;
  const from = year(chair.from), to = chair.to ? year(chair.to) : null;
  return `${roleNote(chair.raw)} ${to && to !== from ? `${from}–${to}` : from}`;
}

/** One row per committee, current ones first (the council, then chairs, then
 *  by length of service), then the earlier ones, latest first.
 *
 *  The terms of office come from the council information system. It has none
 *  for most earlier members; for them a row runs from the first to the last
 *  session attended (`official: false`). */
export function committeePath(data: Pick<MemberDetail, "ris" | "committees">): {
  rows: PathRow[]; official: boolean; elsewhere: { committee: string; n: number }[];
} {
  const attended = new Map(data.committees.map((c) => [c.committee, c.n]));
  const terms = (data.ris?.memberships ?? []).filter((m) => m.valid_from);
  if (!terms.length) {
    const rows = data.committees.map((c): PathRow => ({
      committee: c.committee, current: false, sessions: c.n, note: c.chair ? "zeitweise Vorsitz" : null,
      spans: [{ from: c.first, to: c.last, role: "member" }],
    }));
    return { rows: rows.sort((a, b) => Number(b.committee === "Rat") - Number(a.committee === "Rat") || (b.sessions ?? 0) - (a.sessions ?? 0)), official: false, elsewhere: [] };
  }
  const byCommittee = new Map<string, (PathSpan & { raw: string | null })[]>();
  for (const m of [...terms].sort((a, b) => (a.valid_from as string).localeCompare(b.valid_from as string))) {
    byCommittee.set(m.committee, [...(byCommittee.get(m.committee) ?? []),
      { from: m.valid_from as string, to: m.valid_until, role: role(m.role), raw: m.role }]);
  }
  const rows = [...byCommittee].map(([committee, spans]): PathRow => {
    const now = spans.find((s) => !s.to);
    return {
      committee, spans: spans.map(({ from, to, role: r }) => ({ from, to, role: r })),
      current: !!now, sessions: attended.get(committee) ?? null,
      note: (now ? roleNote(now.raw) : null) ?? pastNote(spans),
    };
  });
  const rank = (r: PathRow) => (r.committee === "Rat" ? 0 : r.spans.some((s) => !s.to && s.role !== "member") ? 1 : 2);
  const last = (r: PathRow) => r.spans[r.spans.length - 1];
  rows.sort((a, b) => Number(b.current) - Number(a.current)
    || (a.current
      ? rank(a) - rank(b) || a.spans[0].from.localeCompare(b.spans[0].from) || (b.sessions ?? 0) - (a.sessions ?? 0)
      : (last(b).to ?? "").localeCompare(last(a).to ?? "") || a.spans[0].from.localeCompare(b.spans[0].from)));
  // Sessions of committees without a term of office, usually as a stand-in.
  const known = new Set(rows.map((r) => shortCommittee(r.committee)));
  return {
    rows, official: true,
    elsewhere: data.committees.filter((c) => !known.has(shortCommittee(c.committee)))
      .map((c) => ({ committee: c.committee, n: c.n })),
  };
}

const day = (iso: string) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 864e5;

export type Scale = { from: string; to: string; pct: (iso: string) => number; terms: { year: number; pct: number }[] };

/** The shared time axis, from the first start to the last end (or today).
 *  Council terms start on 1 November, every five years (2001, 2006, …).
 *  Two decimals, so server and browser render the same string. */
export function pathScale(rows: readonly PathRow[], today: string): Scale | null {
  const spans = rows.flatMap((r) => r.spans);
  if (!spans.length) return null;
  const from = spans.map((s) => s.from).sort()[0];
  const to = spans.map((s) => s.to ?? today).sort().at(-1) as string;
  const width = Math.max(1, day(to) - day(from));
  const pct = (iso: string) => Math.round(Math.min(100, Math.max(0, ((day(iso) - day(from)) / width) * 100)) * 100) / 100;
  const terms: Scale["terms"] = [];
  for (let y = 1996; y <= +year(to); y += 5) {
    const start = `${y}-11-01`;
    if (start >= from && start <= to) terms.push({ year: y, pct: pct(start) });
  }
  return { from, to, pct, terms };
}

/* ── Speeches ─────────────────────────────────────────────────────────────── */

export type SpeechItem = NonNullable<MemberDetail["speeches"]>[number];

/** Consecutive speeches at the same item of the same session belong together:
 *  the title stands once, what was said below it. */
export function speechGroups(items: readonly SpeechItem[]): { key: string; items: SpeechItem[] }[] {
  const out: { key: string; items: SpeechItem[] }[] = [];
  for (const w of items) {
    const key = `${w.ksinr}|${w.title}`;
    const vorige = out[out.length - 1];
    if (vorige?.key === key) vorige.items.push(w);
    else out.push({ key, items: [w] });
  }
  return out;
}

/** What stands above the first speech from before somebody's first day in the
 *  council: where they sat then, and for whom. With a filter only that one. */
export function beforeCouncil(seats: MemberDetail["before_council"], committee: string): string[] {
  return (seats ?? []).filter((s) => !committee || s.committee === committee).slice(0, 3).map((s) => {
    const [a, b] = [year(s.first), year(s.last)];
    return `${shortCommittee(s.committee)} ${a === b ? a : `${a}–${b}`}${s.capacity ? ` · ${s.capacity}` : ""}`;
  });
}

/* ── A person's own words ─────────────────────────────────────────────────── */

/** An address without the parts nobody reads. */
export const webLabel = (url: string) => url.replace(/^https?:\/\/(www\.)?/i, "").replace(/\/$/, "");

/** Lists whose members the note at the end of the page does not address
 *  (Tim's decision, 21.12.2026). Everything else on their pages is the same. */
const WITHOUT_NOTE = new Set(["AfD"]);

export const showsOwnPageNote = (list: string | null | undefined) => !WITHOUT_NOTE.has(list ?? "");

/** The mail a person sends for their own page — subject and frame are there. */
export function statementMailto(name: string, slug: string): string {
  const text = [
    "Moin Tim,", "", `auf meiner Seite ${SITE}${personHref(slug)} soll stehen:`, "",
    "Mein Text:", "", "", "So bin ich erreichbar (wenn gewünscht):", "", "", "Viele Grüße", "",
  ].join("\r\n");
  return `mailto:${KONTAKT_EMAIL}?subject=${encodeURIComponent(`Personenseite ${name}`)}&body=${encodeURIComponent(text)}`;
}
