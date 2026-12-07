/**
 * JSON-LD (schema.org) for the pages that render on the server — small on
 * purpose: what the page says anyway, in a form search engines and AI agents
 * read without guessing.
 *
 * - a session is an `Event` (date, time, place, the committee that meets);
 * - a decision or an agenda item is a `WebPage` that was `recordedAt` that
 *   event and `isBasedOn` the entry in the council information system;
 * - a topic is a `CollectionPage` (all decisions about one thing).
 *
 * No invented types and no claims the data does not make: no event status
 * (we do not know about cancellations), no `Legislation` for things that were
 * merely noted.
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
};

export function sessionEvent(s: SessionLike): Json {
  const location = (s.location ?? "").trim();
  return {
    "@type": "Event",
    name: `${s.committee} – Sitzung`,
    startDate: startDate(s.session_date, s.session_time),
    eventAttendanceMode: "https://schema.org/OfflineEventAttendanceMode",
    location: {
      "@type": "Place",
      ...(location ? { name: location } : {}),
      address: { "@type": "PostalAddress", addressLocality: "Oldenburg (Oldb)", addressCountry: "DE" },
    },
    organizer: { "@type": "GovernmentOrganization", name: s.committee },
    url: SITE + sitzungHref(s.ksinr),
  };
}

export function sessionJsonLd(s: SessionLike & { url?: string | null }): Json {
  return {
    "@context": "https://schema.org",
    ...sessionEvent(s),
    ...(s.url ? { sameAs: s.url } : {}),
  };
}

export function decisionJsonLd(d: {
  decision: { id: number; title?: string | null; ksinr?: number | null; committee?: string | null;
    session_date?: string | null; template_number?: string | null };
  ratsinfo_url?: string | null;
}): Json {
  const x = d.decision;
  const session = x.ksinr && x.committee && x.session_date
    ? sessionEvent({ ksinr: x.ksinr, committee: x.committee, session_date: x.session_date }) : null;
  return {
    "@context": "https://schema.org",
    "@type": "WebPage",
    name: x.title ?? "Beschluss",
    url: SITE + decisionHref(x.id),
    inLanguage: "de",
    isPartOf: WEBSITE,
    ...(d.ratsinfo_url ? { isBasedOn: d.ratsinfo_url } : {}),
    ...(x.template_number ? { identifier: x.template_number } : {}),
    ...(session ? { recordedAt: session } : {}),
  };
}

export function itemJsonLd(p: {
  ksinr: number; committee: string; session_date: string; session_time?: string | null;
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
    recordedAt: sessionEvent(p),
  };
}

export function topicJsonLd(e: { entity: { slug: string; name: string } }): Json {
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name: e.entity.name,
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
    breadcrumb: {
      "@type": "BreadcrumbList",
      itemListElement: [{ name: "Ratsarchiv", url: archivHref() }, ...trail].map((t, i) => ({
        "@type": "ListItem", position: i + 1, name: t.name, item: SITE + t.url,
      })),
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

/** A person in a public function: a council member (`memberOf` the council,
 *  `affiliation` the party or group) or an office in the administration
 *  (`jobTitle`). Nothing beyond what the page shows. */
export function personJsonLd(p: { slug: string; name: string; party?: string | null; role?: string | null }): Json {
  return {
    "@context": "https://schema.org",
    "@type": "Person",
    name: p.name,
    url: SITE + personHref(p.slug),
    ...(p.role ? { jobTitle: p.role, worksFor: { "@type": "GovernmentOrganization", name: "Stadt Oldenburg" } }
      : { memberOf: { "@type": "GovernmentOrganization", name: "Rat der Stadt Oldenburg" } }),
    ...(p.party ? { affiliation: { "@type": "Organization", name: p.party } } : {}),
  };
}

/** For `<script type="application/ld+json">`: `<` escaped, so a title can
 *  never close the script tag. */
export function jsonLdText(data: Json): string {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}
