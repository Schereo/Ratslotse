/**
 * The Atom feed of new decisions (`/feed.xml`, `?gremium=…` for one
 * committee) — for feed readers, newsrooms and agents that watch the council
 * instead of searching it again and again. What it lists is public anyway:
 * the decision pages the sitemap names, newest session first
 * (`GET /api/council/feed`, council/store_sitemap.py).
 */
import type { ApiAntwort } from "./vertrag";
import { archivHref, decisionHref } from "./routes";
import { SITE } from "./sitemap";

export type DecisionFeed = ApiAntwort<"/council/feed">;
type Entry = DecisionFeed["entries"][number];

/** Feed readers poll; a quarter of an hour is fresh enough for a council. */
export const FEED_MAX_AGE = 900;

export const feedHref = (gremium?: string | null) =>
  gremium ? `/feed.xml?gremium=${encodeURIComponent(gremium)}` : "/feed.xml";

const ESCAPES: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;" };

/** Escaped for XML — and without the control characters XML 1.0 forbids:
 *  one of them in a summary and a reader rejects the whole feed. */
export function xmlText(s: string): string {
  // eslint-disable-next-line no-control-regex
  return s.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F￾￿]/g, "").replace(/[&<>"']/g, (c) => ESCAPES[c]);
}

/** `YYYY-MM-DD` or `YYYY-MM-DDTHH:MM:SS`, both UTC without a zone in the
 *  database → an Atom date (RFC 3339 needs the zone). */
export function atomTime(t: string): string {
  return `${t.length === 10 ? `${t}T00:00:00` : t.slice(0, 19)}Z`;
}

const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
  "September", "Oktober", "November", "Dezember"];
const datum = (iso: string) => `${Number(iso.slice(8, 10))}. ${MONATE[Number(iso.slice(5, 7)) - 1]} ${iso.slice(0, 4)}`;

/** An agenda snapshot can predate the session; `updated` never comes
 *  before `published`. */
const geaendert = (e: Entry) => (e.changed_at > e.session_date ? e.changed_at : e.session_date);

function entryXml(e: Entry): string {
  const url = SITE + decisionHref(e.id);
  const updated = geaendert(e);
  const ergebnis = e.outcome_label ? `${e.outcome_label[0].toUpperCase()}${e.outcome_label.slice(1)} · ` : "";
  const summary = `${ergebnis}${e.committee}, ${datum(e.session_date)}.${e.summary ? ` ${e.summary}` : ""}`;
  return [
    "<entry>",
    `<title>${xmlText(e.title || "Beschluss")}</title>`,
    `<link rel="alternate" type="text/html" href="${xmlText(url)}"/>`,
    `<id>${xmlText(url)}</id>`,
    `<published>${atomTime(e.session_date)}</published>`,
    `<updated>${atomTime(updated)}</updated>`,
    `<category term="${xmlText(e.committee)}"/>`,
    `<summary type="text">${xmlText(summary)}</summary>`,
    "</entry>",
  ].join("");
}

export function feedTitle(gremium: string | null): string {
  return gremium ? `Beschlüsse: ${gremium} der Stadt Oldenburg` : "Beschlüsse aus Rat und Ausschüssen der Stadt Oldenburg";
}

export function atomXml(feed: DecisionFeed, now: Date = new Date()): string {
  const self = SITE + feedHref(feed.committee);
  const newest = feed.entries.reduce((m, e) => (geaendert(e) > m ? geaendert(e) : m), "");
  const updated = newest ? atomTime(newest) : `${now.toISOString().slice(0, 19)}Z`;
  return [
    '<?xml version="1.0" encoding="utf-8"?>',
    '<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="de">',
    `<title>${xmlText(feedTitle(feed.committee))}</title>`,
    "<subtitle>Die neuesten Beschlüsse, je mit Ergebnis und Kurzfassung — Vorlage, Abstimmung und Protokoll auf der Seite des Beschlusses.</subtitle>",
    `<link rel="self" type="application/atom+xml" href="${xmlText(self)}"/>`,
    `<link rel="alternate" type="text/html" href="${xmlText(SITE + archivHref({ gremium: feed.committee }))}"/>`,
    `<id>${xmlText(self)}</id>`,
    `<updated>${updated}</updated>`,
    `<author><name>Ratslotse</name><uri>${SITE}</uri></author>`,
    `<icon>${SITE}/icon.png</icon>`,
    ...feed.entries.map(entryXml),
    "</feed>",
  ].join("\n");
}
