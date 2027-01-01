/**
 * JSON-LD (schema.org) for the pages that render on the server — small on
 * purpose: what the page says anyway, in a form search engines and AI agents
 * read without guessing.
 *
 * - a session is an `Event` (date, time, place, the committee that meets),
 *   on the session page only — Google checks every `Event` it finds against
 *   its event rich result;
 * - a decision or an agenda item is a `WebPage` that was `recordedAt` that
 *   event — a reference by `@id`, not a second, thinner copy of it — and
 *   `isBasedOn` the entry in the council information system;
 * - a topic is a `CollectionPage` (all decisions about one thing);
 * - a person is a `ProfilePage`, their offices with the dates;
 * - session, decision and agenda item carry their way down the archive as a
 *   `BreadcrumbList` (Ratsarchiv › committee › year › session › …), which
 *   Google shows in place of the bare address with its `?id=`.
 *
 * No invented types and no claims the data does not make: no `Legislation`
 * for things that were merely noted, free entry (`offers` at 0 €) only for a
 * session with a public part. `eventStatus` is always `EventScheduled`: a
 * cancelled session drops out of the council calendar, and it is also what
 * Google assumes without the field. A session without a place to go to (a
 * video conference, or none at all) is a `WebPage`, not an `Event`.
 */
import { archivHref, decisionHref, personHref, punktHref, ratsmitgliederHref, sitzungHref, themaHref } from "./routes";
import { SITE } from "./sitemap";

type Json = Record<string, unknown>;

const WEBSITE = { "@type": "WebSite", name: "Ratslotse", url: SITE };

/** UTC offset of Europe/Berlin on that day, e.g. "+02:00". */
function berlinOffset(isoDate: string): string {
  const at = new Date(`${isoDate}T12:00:00Z`);
  if (!Number.isFinite(at.getTime())) return "";
  const name = new Intl.DateTimeFormat("en-US", { timeZone: "Europe/Berlin", timeZoneName: "longOffset" })
    .formatToParts(at).find((p) => p.type === "timeZoneName")?.value ?? "";
  const m = /GMT([+-]\d{2}:\d{2})/.exec(name);
  return m ? m[1] : "";
}

/** "2026-06-01" + "17:00:00" → "2026-06-01T17:00:00+02:00"; without a time
 *  just the date. */
export function startDate(date: string, time?: string | null): string {
  const d = date.slice(0, 10);
  const t = (time ?? "").trim();
  if (!/^\d{1,2}:\d{2}/.test(t)) return d;
  const [h, min] = t.split(":");
  return `${d}T${h.padStart(2, "0")}:${min}:00${berlinOffset(d)}`;
}

type SessionLike = {
  ksinr: number; committee: string; session_date: string;
  session_time?: string | null; location?: string | null;
  /** Public items as the page counts them, without headings. */
  n_items?: number | null;
  agenda_items?: { is_public?: number | boolean | null }[] | null;
};

/** The id the session's `Event` goes by, so other pages can point at it. */
export function sessionEventId(ksinr: number): string {
  return `${SITE}${sitzungHref(ksinr)}#sitzung`;
}

type Crumb = { name: string; url: string };

function breadcrumbList(trail: Crumb[]): Json {
  return {
    "@type": "BreadcrumbList",
    itemListElement: trail.map((t, i) => ({
      "@type": "ListItem", position: i + 1, name: t.name, item: SITE + t.url,
    })),
  };
}

/** Ratsarchiv › committee › year › session: the archive pages that lead to a
 *  session (every committee and year with a session has one). */
function sessionTrail(s: { ksinr: number; committee: string; session_date: string }): Crumb[] {
  const jahr = Number(s.session_date.slice(0, 4));
  return [
    { name: "Ratsarchiv", url: archivHref() },
    { name: s.committee, url: archivHref({ gremium: s.committee }) },
    { name: String(jahr), url: archivHref({ gremium: s.committee, jahr }) },
    { name: `Sitzung am ${germanDate(s.session_date)}`, url: sitzungHref(s.ksinr) },
  ];
}

/** Not a place one can go to: "Videokonferenz" (11 sessions in 2020/21) or
 *  no place at all — the Rat of 21.12.2020 decided in writing (§ 182 NKomVG),
 *  and the council information system names no room for it. */
const NO_PLACE = /videokonferenz/i;

function physicalPlace(location?: string | null): string | null {
  const l = (location ?? "").trim();
  return l && !NO_PLACE.test(l) ? l : null;
}

function publicItemCount(s: SessionLike): number {
  return s.n_items ?? (s.agenda_items ?? []).filter((i) => Boolean(i.is_public)).length;
}

function germanDate(isoDate: string): string {
  const [y, m, d] = isoDate.slice(0, 10).split("-");
  return `${d}.${m}.${y}`;
}

/** "Rat, Sitzung am 26.09.2011 um 17:00 Uhr in Oldenburg – 12 öffentliche
 *  Tagesordnungspunkte." — only what the session page shows. */
function sessionDescription(s: SessionLike, publicItems: number): string {
  const time = /^(\d{1,2}):(\d{2})/.exec((s.session_time ?? "").trim());
  const at = time ? ` um ${time[1].padStart(2, "0")}:${time[2]} Uhr` : "";
  return `${s.committee}, Sitzung am ${germanDate(s.session_date)}${at} in Oldenburg${itemsNote(publicItems)}.`;
}

function itemsNote(publicItems: number): string {
  if (!publicItems) return "";
  return publicItems === 1 ? " – 1 öffentlicher Tagesordnungspunkt"
    : ` – ${publicItems} öffentliche Tagesordnungspunkte`;
}

export function sessionEvent(s: SessionLike): Json {
  const location = physicalPlace(s.location);
  const url = SITE + sitzungHref(s.ksinr);
  const body = { "@type": "GovernmentOrganization", name: s.committee };
  const publicItems = publicItemCount(s);
  return {
    "@type": "Event",
    "@id": sessionEventId(s.ksinr),
    name: `${s.committee} – Sitzung`,
    description: sessionDescription(s, publicItems),
    startDate: startDate(s.session_date, s.session_time),
    eventStatus: "https://schema.org/EventScheduled",
    eventAttendanceMode: "https://schema.org/OfflineEventAttendanceMode",
    location: {
      "@type": "Place",
      ...(location ? { name: location } : {}),
      address: { "@type": "PostalAddress", addressLocality: "Oldenburg (Oldb)", addressCountry: "DE" },
    },
    organizer: body,
    performer: body,
    ...(publicItems ? {
      isAccessibleForFree: true,
      offers: {
        "@type": "Offer", price: 0, priceCurrency: "EUR",
        availability: "https://schema.org/InStock", url,
      },
    } : {}),
    url,
  };
}

export function sessionJsonLd(s: SessionLike & { url?: string | null }): Json {
  const sameAs = s.url ? { sameAs: s.url } : {};
  const main = physicalPlace(s.location) ? { ...sessionEvent(s), ...sameAs } : {
    "@type": "WebPage",
    name: `${s.committee} – ${germanDate(s.session_date)}`,
    description: `${s.committee}, ${germanDate(s.session_date)}${itemsNote(publicItemCount(s))}.`,
    url: SITE + sitzungHref(s.ksinr),
    inLanguage: "de",
    isPartOf: WEBSITE,
    ...sameAs,
  };
  // An `Event` has no `breadcrumb` of its own: both stand side by side.
  return { "@context": "https://schema.org", "@graph": [main, breadcrumbList(sessionTrail(s))] };
}

export function decisionJsonLd(d: {
  decision: { id: number; title?: string | null; ksinr?: number | null; committee?: string | null;
    session_date?: string | null; template_number?: string | null };
  ratsinfo_url?: string | null;
}): Json {
  const x = d.decision;
  const name = x.title ?? "Beschluss";
  const trail = x.ksinr && x.committee && x.session_date
    ? [...sessionTrail({ ksinr: x.ksinr, committee: x.committee, session_date: x.session_date }),
      { name, url: decisionHref(x.id) }]
    : null;
  return {
    "@context": "https://schema.org",
    "@type": "WebPage",
    name,
    url: SITE + decisionHref(x.id),
    inLanguage: "de",
    isPartOf: WEBSITE,
    ...(d.ratsinfo_url ? { isBasedOn: d.ratsinfo_url } : {}),
    ...(x.template_number ? { identifier: x.template_number } : {}),
    ...(x.ksinr ? { recordedAt: { "@id": sessionEventId(x.ksinr) } } : {}),
    ...(trail ? { breadcrumb: breadcrumbList(trail) } : {}),
  };
}

export function itemJsonLd(p: {
  ksinr: number; committee: string; session_date: string;
  item: { item_number: string; title: string; template_number?: string | null };
}, title: string): Json {
  return {
    "@context": "https://schema.org",
    "@type": "WebPage",
    name: title,
    url: SITE + punktHref(p.ksinr, p.item.item_number),
    inLanguage: "de",
    isPartOf: WEBSITE,
    ...(p.item.template_number ? { identifier: p.item.template_number } : {}),
    recordedAt: { "@id": sessionEventId(p.ksinr) },
    breadcrumb: breadcrumbList([
      ...sessionTrail(p), { name: title, url: punktHref(p.ksinr, p.item.item_number) },
    ]),
  };
}

export function topicJsonLd(
  e: { entity: { slug: string; name: string } },
  dossier?: { title: string; description: string; stand?: string | null } | null,
): Json {
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name: dossier ? dossier.title : e.entity.name,
    ...(dossier?.description ? { description: dossier.description } : {}),
    ...(dossier?.stand ? { dateModified: dossier.stand } : {}),
    url: SITE + themaHref(e.entity.slug),
    inLanguage: "de",
    isPartOf: WEBSITE,
  };
}

/** The site with its search: `potentialAction` is how schema.org says "fill
 *  in a word here" — the address template an agent needs to search without
 *  reading a form. On the start page and the search page. */
export function websiteJsonLd(): Json {
  return {
    "@context": "https://schema.org",
    ...WEBSITE,
    inLanguage: "de",
    description: "Beschlüsse, Sitzungen, Tagesordnungen und Protokolle des Rats der Stadt Oldenburg und seiner Ausschüsse, seit 2006.",
    potentialAction: {
      "@type": "SearchAction",
      target: { "@type": "EntryPoint", urlTemplate: `${SITE}/suche?q={search_term_string}` },
      "query-input": "required name=search_term_string",
    },
  };
}

/** A page of the council archive: a `CollectionPage` with its place in the
 *  archive as a breadcrumb trail. */
export function archiveJsonLd(name: string, url: string, trail: { name: string; url: string }[]): Json {
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name,
    url: SITE + url,
    inLanguage: "de",
    isPartOf: WEBSITE,
    breadcrumb: breadcrumbList([{ name: "Ratsarchiv", url: archivHref() }, ...trail]),
  };
}

/** The page of one committee: the body itself with everybody who votes in
 *  it, the chair as a role — the answer to "who sits in the traffic
 *  committee?" without reading the page. */
export function committeeJsonLd(c: {
  name: string; source_url: string | null;
  groups: { key: string; name: string; members: { slug: string; name: string; role: "chair" | "deputy" | null }[] }[];
}): Json {
  const url = archivHref({ gremium: c.name });
  const role = { chair: "Vorsitz", deputy: "Stellvertretender Vorsitz" };
  const members = c.groups.flatMap((g) => g.members.map((m) => ({
    "@type": "OrganizationRole",
    roleName: m.role ? role[m.role] : g.key === "mayor" ? g.name : "Mitglied",
    member: {
      "@type": "Person", name: m.name, url: SITE + personHref(m.slug),
      ...(g.key === "mayor" ? {} : { affiliation: { "@type": "Organization", name: g.name } }),
    },
  })));
  return {
    ...archiveJsonLd(`${c.name} der Stadt Oldenburg`, url, [{ name: c.name, url }]),
    mainEntity: {
      "@type": "GovernmentOrganization",
      name: `${c.name} der Stadt Oldenburg`,
      url: SITE + url,
      parentOrganization: { "@type": "GovernmentOrganization", name: "Stadt Oldenburg" },
      ...(members.length ? { member: members } : {}),
      ...(c.source_url ? { sameAs: c.source_url } : {}),
    },
  };
}

/** The member directory: a `CollectionPage` whose main entity lists the
 *  current council — name, page and list, nothing more. */
export function memberDirectoryJsonLd(name: string, members: { slug: string; name: string; party: string | null }[]): Json {
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name,
    url: SITE + ratsmitgliederHref,
    inLanguage: "de",
    isPartOf: WEBSITE,
    about: { "@type": "GovernmentOrganization", name: "Rat der Stadt Oldenburg" },
    mainEntity: {
      "@type": "ItemList",
      numberOfItems: members.length,
      itemListElement: members.map((m, i) => ({
        "@type": "ListItem",
        position: i + 1,
        item: {
          "@type": "Person", name: m.name, url: SITE + personHref(m.slug),
          ...(m.party ? { affiliation: { "@type": "Organization", name: m.party } } : {}),
        },
      })),
    },
  };
}

type Office = { committee: string; role: string | null; valid_from: string | null; valid_until: string | null };

/** One office with its time: schema.org puts a `Role` between the person and
 *  the body, and only there can it say from when to when. */
function officeRole(m: Office): Json {
  return {
    "@type": "OrganizationRole",
    roleName: m.role ?? "Mitglied",
    ...(m.valid_from ? { startDate: m.valid_from } : {}),
    ...(m.valid_until ? { endDate: m.valid_until } : {}),
    memberOf: {
      "@type": "GovernmentOrganization",
      name: m.committee === "Rat" ? "Rat der Stadt Oldenburg" : `${m.committee} der Stadt Oldenburg`,
    },
  };
}

/** The page of a person in a public function: a `ProfilePage` about somebody
 *  in the council (`memberOf`, each office with its dates) or with an office
 *  in the administration (`jobTitle`, only while they hold it). `sameAs` is
 *  their entry in the council information system, so two people of one name
 *  stay two. Nothing beyond what the page shows: no occupation, no age. */
export function personJsonLd(p: {
  slug: string; name: string;
  /** Sits in the council now. */
  inCouncil: boolean;
  /** The list or party — `null` for whoever left theirs or left the council. */
  party?: string | null;
  /** Office in the administration they hold now. */
  role?: string | null;
  offices?: Office[];
  /** First and last council session attended, for whom the council
   *  information system no longer lists. */
  attended?: { first: string; last: string } | null;
  source?: string | null;
}): Json {
  const url = SITE + personHref(p.slug);
  const offices = p.offices?.length ? p.offices
    // The protocols start in 2006: whoever sat in the council then may have
    // been there before.
    : p.attended ? [{ committee: "Rat", role: "Ratsmitglied",
      valid_from: p.attended.first.startsWith("2006") ? null : p.attended.first,
      valid_until: p.inCouncil ? null : p.attended.last }]
    : p.inCouncil ? [{ committee: "Rat", role: "Ratsmitglied", valid_from: null, valid_until: null }] : [];
  const jobTitle = p.role ?? (p.inCouncil ? "Ratsmitglied" : null);
  return {
    "@context": "https://schema.org",
    "@type": "ProfilePage",
    name: p.name,
    url,
    inLanguage: "de",
    isPartOf: WEBSITE,
    breadcrumb: breadcrumbList([
      { name: "Ratsmitglieder", url: ratsmitgliederHref }, { name: p.name, url: personHref(p.slug) },
    ]),
    mainEntity: {
      "@type": "Person",
      "@id": `${url}#person`,
      name: p.name,
      url,
      ...(jobTitle ? { jobTitle } : {}),
      ...(p.role ? { worksFor: { "@type": "GovernmentOrganization", name: "Stadt Oldenburg" } } : {}),
      ...(p.party ? { affiliation: { "@type": "Organization", name: p.party } } : {}),
      ...(offices.length ? { memberOf: offices.map(officeRole) } : {}),
      ...(p.source ? { sameAs: p.source } : {}),
    },
  };
}

/** For `<script type="application/ld+json">`: `<` escaped, so a title can
 *  never close the script tag. */
export function jsonLdText(data: Json): string {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}
