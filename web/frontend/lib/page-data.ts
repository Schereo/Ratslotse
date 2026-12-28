/**
 * Server side of the pages that render their content for crawlers and
 * guests (decision, session, agenda item, topic; see components/page-frame.tsx).
 *
 * Each loader is wrapped in React's `cache`: `generateMetadata`, the JSON-LD
 * and the page ask in the same request, the backend is asked once. Across
 * requests Next's data cache holds the answers (`revalidate`) — a crawler
 * walking all 10,000 decisions costs each one backend query per window, not
 * per visit.
 *
 * Only public endpoints, always without the cookie (lib/server-fetch.ts):
 * what is cached here is the same for everyone. Personal parts (`follow`)
 * only ever come from the browser's own fetch.
 */
import "server-only";
import { cookies, headers } from "next/headers";
import { cache } from "react";
import { SESSION_COOKIE } from "./landing-redirect";
import { BACKEND, BackendUnavailable, fetchPublic } from "./server-fetch";
import type { ApiAntwort } from "./vertrag";

export type AppConfig = ApiAntwort<"/app-config">;
export type DecisionData = ApiAntwort<"/council/decision/{decision_id}">;
export type SessionData = ApiAntwort<"/council/session/{ksinr}">;
export type ItemData = ApiAntwort<"/council/session/{ksinr}/item">;
export type TopicData = ApiAntwort<"/council/entity/{slug}">;
export type TopicDossierData = ApiAntwort<"/council/themenakte/{key}">;
export type PersonData = ApiAntwort<"/council/person/{slug}">;
export type ElectedData = ApiAntwort<"/council/elected/{slug}">;
export type StatementData = ApiAntwort<"/council/person/{slug}/statement">;
export type CommitteeProfile = ApiAntwort<"/council/committee">;
export type ArchiveIndex = ApiAntwort<"/council/archive">;
export type ArchiveSessions = ApiAntwort<"/council/archive/sessions">;
export type MemberDirectory = ApiAntwort<"/council/member-directory">;
export type LandingContent = ApiAntwort<"/council/landing">;
export type TopicPages = ApiAntwort<"/council/topic-pages">;
export type TrendWords = ApiAntwort<"/council/trends/words">;
export type TrendWord = ApiAntwort<"/council/trends/word">;
export type PublicSearch = ApiAntwort<"/council/public-search">;

/** Seconds an answer may come from the data cache. Sessions change while they
 *  run (agenda changes, live state), decisions and topics hardly ever. */
const FRESH = { decision: 600, session: 60, topic: 600, config: 300, archive: 600, statement: 0, landing: 300 } as const;

/** No session cookie → certainly nobody signed in. (A cookie may still be
 *  stale; then the browser finds out and the page behaves as before.) */
export const isAnonymous = cache(async (): Promise<boolean> => !(await cookies()).has(SESSION_COOKIE));

/** `undefined` = the backend did not answer (render without, the browser
 *  fetches as before); `null` = it does not exist (404). */
async function load<T>(path: string, revalidate: number): Promise<T | null | undefined> {
  try {
    return await fetchPublic<T>(path, { revalidate });
  } catch (e) {
    if (e instanceof BackendUnavailable) return undefined;
    throw e;
  }
}

export const loadDecision = cache((id: string) =>
  load<DecisionData>(`/council/decision/${id}`, FRESH.decision));

export const loadSession = cache((ksinr: number) =>
  load<SessionData>(`/council/session/${ksinr}`, FRESH.session));

export const loadItem = cache((ksinr: number, nr: string) =>
  load<ItemData>(`/council/session/${ksinr}/item?nr=${encodeURIComponent(nr)}`, FRESH.session));

export const loadTopic = cache((slug: string) =>
  load<TopicData>(`/council/entity/${encodeURIComponent(slug)}`, FRESH.topic));

/** The curated dossier behind a topic page (flag `themenseiten`). */
export const loadTopicDossier = cache((key: string) =>
  load<TopicDossierData>(`/council/themenakte/${encodeURIComponent(key)}`, FRESH.topic));

/** The flags, so the server renders what the browser will render
 *  (`useFeature` reads them from the same query). */
export const loadPerson = cache((slug: string) =>
  load<PersonData>(`/council/person/${encodeURIComponent(slug)}`, FRESH.topic));

/** What a person wrote for their own page. Never from the cache: it would hand
 *  out the old text once more after a withdrawal, however long ago that was. */
export const loadStatement = cache((slug: string) =>
  load<StatementData>(`/council/person/${encodeURIComponent(slug)}/statement`, FRESH.statement));

/** A person of the elected council (`null` = not elected, the usual case). */
export const loadElected = cache((slug: string) =>
  load<ElectedData>(`/council/elected/${encodeURIComponent(slug)}`, FRESH.topic));

export const loadAppConfig = cache(() => load<AppConfig>("/app-config", FRESH.config));

/** The names in an attendance list, blanked. The pages show only counts per
 *  party, but the answer travels with the page to the browser — in the HTML,
 *  where any crawler reads it. Guests of a session (experts, residents) are
 *  named there; they do not belong in a search index. */
export function withoutAttendeeNames<T extends { attendance?: { name: string | null }[] | null }>(d: T): T {
  return d.attendance ? { ...d, attendance: d.attendance.map((a) => ({ ...a, name: "" })) } : d;
}

export const loadArchive = cache(() => load<ArchiveIndex>("/council/archive", FRESH.archive));

/** People in a public function: council and administration (page
 *  `/council/person` without a slug). */
export const loadMemberDirectory = cache(() =>
  load<MemberDirectory>("/council/member-directory", FRESH.archive));

/** One committee: members, decisions, next session (page
 *  `/council/archiv?gremium=`). */
export const loadCommittee = cache((name: string) =>
  load<CommitteeProfile>(`/council/committee?name=${encodeURIComponent(name)}`, FRESH.archive));

export const loadArchiveSessions = cache((committee: string | null, year: number | null) => {
  const q = new URLSearchParams();
  if (committee) q.set("committee", committee);
  if (year) q.set("year", String(year));
  return load<ArchiveSessions>(`/council/archive/sessions?${q}`, FRESH.archive);
});

/** The latest matters of the council and the words to search for (start page,
 *  flag `startseite-suche`). */
export const loadLanding = cache(() => load<LandingContent>("/council/landing", FRESH.landing));

/** The word search as it opens (page `/analyse`). */
export const loadTrendWords = cache(() => load<TrendWords>("/council/trends/words", FRESH.archive));

/** One word over the years (page `/insta`; the browser asks for the others). */
export const loadTrendWord = cache((word: string) =>
  load<TrendWord>(`/council/trends/word?q=${encodeURIComponent(word)}`, FRESH.archive));

/** The curated topic pages with their title picture. */
export const loadTopicPages = cache(() => load<TopicPages>("/council/topic-pages", FRESH.archive));

/** The search answer, or `"busy"` when this reader searched too often.
 *
 *  Not through Next's data cache: the backend brakes per reader's address,
 *  so every search has to reach it — with the address this request came
 *  from. Without forwarding it, all guests would share the bucket of this
 *  server (the backend trusts X-Forwarded-For from localhost only, as it
 *  does for the /api rewrite). */
export const loadPublicSearch = cache(async (q: string, offset: number, byMatter = false, mostImportant = false):
    Promise<PublicSearch | "busy" | undefined> => {
  const forwarded = (await headers()).get("x-forwarded-for");
  try {
    const res = await fetch(
      `${BACKEND}/api/council/public-search?q=${encodeURIComponent(q)}&offset=${offset}`
        + (byMatter ? "&group=matter" : "") + (mostImportant ? "&sort=importance" : ""),
      { cache: "no-store", signal: AbortSignal.timeout(5000),
        headers: forwarded ? { "x-forwarded-for": forwarded } : {} },
    );
    if (res.status === 429) return "busy";
    if (!res.ok) return undefined;
    return (await res.json()) as PublicSearch;
  } catch {
    return undefined;
  }
});
