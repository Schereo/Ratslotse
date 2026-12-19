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
 * - a topic is a `CollectionPage` (all decisions about one thing).
 *
 * No invented types and no claims the data does not make: no `Legislation`
 * for things that were merely noted, free entry (`offers` at 0 €) only for a
 * session with a public part. `eventStatus` is always `EventScheduled`: a
 * cancelled session drops out of the council calendar, and it is also what
 * Google assumes without the field.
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
  agenda_items?: { is_public?: number | boolean | null }[] | null;
};

/** The id the session's `Event` goes by, so other pages can point at it. */
export function sessionEventId(ksinr: number): string {
  return `${SITE}${sitzungHref(ksinr)}#sitzung`;
}

/** "Rat, Sitzung am 26.09.2011 um 17:00 Uhr in Oldenburg – 12 öffentliche
 *  Tagesordnungspunkte." — only what the session page shows. */
function sessionDescription(s: SessionLike, publicItems: number): string {
  const [y, m, d] = s.session_date.slice(0, 10).split("-");
  const time = /^(\d{1,2}):(\d{2})/.exec((s.session_time ?? "").trim());
  const at = time ? ` um ${time[1].padStart(2, "0")}:${time[2]} Uhr` : "";
  const items = publicItems === 1 ? "1 öffentlicher Tagesordnungspunkt"
    : `${publicItems} öffentliche Tagesordnungspunkte`;
  return `${s.committee}, Sitzung am ${d}.${m}.${y}${at} in Oldenburg${publicItems ? ` – ${items}` : ""}.`;
}

export function sessionEvent(s: SessionLike): Json {
  const location = (s.location ?? "").trim();
  const url = SITE + sitzungHref(s.ksinr);
  const body = { "@type": "GovernmentOrganization", name: s.committee };
  const publicItems = (s.agenda_items ?? []).filter((i) => Boolean(i.is_public)).length;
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
  return {
    "@context": "https://schema.org",
    ...sessionEvent(s),
    ...(s.url ? { sameAs: s.url } : {}),
  };
}

export function decisionJsonLd(d: {
  decision: { id: number; title?: string | null; ksinr?: number | null; template_number?: string | null };
  ratsinfo_url?: string | null;
}): Json {
  const x = d.decision;
  return {
    "@context": "https://schema.org",
    "@type": "WebPage",
    name: x.title ?? "Beschluss",
    url: SITE + decisionHref(x.id),
    inLanguage: "de",
    isPartOf: WEBSITE,
    ...(d.ratsinfo_url ? { isBasedOn: d.ratsinfo_url } : {}),
    ...(x.template_number ? { identifier: x.template_number } : {}),
    ...(x.ksinr ? { recordedAt: { "@id": sessionEventId(x.ksinr) } } : {}),
  };
}

export function itemJsonLd(p: {
  ksinr: number;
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
