import type { ApiAntwort } from "@/lib/vertrag";
import { committeeRank, shortCommittee } from "@/lib/committees";

export type Roster = ApiAntwort<"/council/roster">;
export type RosterMember = Roster["members"][number];
export type RosterOther = Roster["others"][number];
export type RosterTopic = ApiAntwort<"/council/roster/topic/{key}">;
export type RosterSaying = RosterTopic["sayings"][number];

/** What the plates are sorted by. `at` is the topic, the committee or the
 *  constituency that was tapped on the map. */
export type Order = { mode: Mode; at: string | null };
export type Mode = "since" | "topic" | "area" | "faction" | "born" | "committee";

/** The order in the address (`?nach=`), so that the way back from a person's
 *  page leads to the same picture. */
const IN_ADDRESS: Record<Mode, string> = {
  since: "dauer", topic: "themen", area: "wahlbereiche", faction: "fraktionen", born: "jahrgaenge", committee: "ausschuesse",
};

export function orderFromAddress(sp: URLSearchParams, roster: Pick<Roster, "committees" | "topics" | "views">): Order | null {
  const word = sp.get("nach");
  const mode = (Object.keys(IN_ADDRESS) as Mode[]).find((m) => IN_ADDRESS[m] === word);
  if (!mode) return null;
  const at = sp.get("wahl");
  if (mode === "topic") return { mode, at: roster.topics.some((t) => t.key === at) ? at : roster.topics[0]?.key ?? null };
  if (mode === "committee") return { mode, at: roster.committees.some((c) => c.name === at) ? at : inOrder(roster.committees)[0]?.name ?? null };
  const areas = roster.views.find((v) => v.key === "area")?.groups ?? [];
  return { mode, at: mode === "area" && areas.some((g) => g.key === at) ? at : null };
}

export function orderToAddress(sp: URLSearchParams, order: Order): string {
  const next = new URLSearchParams(sp);
  next.set("nach", IN_ADDRESS[order.mode]);
  if (order.at) next.set("wahl", order.at);
  else next.delete("wahl");
  return next.toString();
}

/** The committees, those many people have an opinion on first. */
export function inOrder(committees: Roster["committees"]): Roster["committees"] {
  return [...committees].sort((a, b) => committeeRank(a.name) - committeeRank(b.name));
}

/** The parties with their colour and people, in the order of "Fraktion". */
export function partiesOf(roster: Roster) {
  const members = new Map(roster.members.map((m) => [m.slug, m]));
  return (roster.views.find((v) => v.key === "faction")?.groups ?? []).flatMap((g) => {
    const one = members.get(g.slugs[0]);
    return one ? [{ key: g.key, label: g.label, slugs: g.slugs, color: one.color, color_dark: one.color_dark }] : [];
  });
}

export type Row = {
  key: string;
  label: string;
  note: string | null;
  slugs: string[];
  /** Not in the group in question. */
  quiet?: boolean;
  /** What these people said about the topic, the newest first. */
  sayings?: RosterSaying[];
};

export type District = { id: string; name: string };

const listed = (names: string[]) =>
  names.length > 1 ? `${names.slice(0, -1).join(", ")} und ${names[names.length - 1]}` : names[0] ?? "";

/** The space before the dot does not break: no line starts with a dot. */
const note = (...parts: (string | number | null)[]) => parts.filter((p) => p !== null && p !== "").join("\u00a0· ");

/** The constituencies: the one tapped on the map, then those of the saved
 *  districts, then the others. */
function areaRows(groups: Roster["views"][number]["groups"], districts: District[], at: string | null): Row[] {
  const own = (g: (typeof groups)[number]) => districts.filter((d) => g.place_ids.includes(d.id));
  // Six districts lie in two constituencies; the vote counts in one of them.
  const split = (d: District) => groups.filter((g) => g.place_ids.includes(d.id)).length > 1;
  const rows = groups.map((g) => {
    const here = own(g);
    const names = here.map((d) => (split(d) ? `ein Teil von ${d.name}` : d.name));
    return {
      key: g.key, label: g.label, slugs: g.slugs, mine: here.length > 0,
      note: note(g.slugs.length, g.note, here.length ? `hier ${here.length > 1 ? "liegen" : "liegt"} ${listed(names)}` : null),
    };
  });
  const place = (r: (typeof rows)[number]) => (r.key === at ? 0 : r.mine ? 1 : 2);
  return rows.sort((a, b) => place(a) - place(b));
}

/** Everything the page draws for one order: the sentence and the rows. */
export function arrange(roster: Roster, order: Order, topic: RosterTopic | null,
  districts: District[]): { sentence: string; rows: Row[] } {
  const everybody = roster.members.map((m) => m.slug);
  if (order.mode === "committee") {
    const c = roster.committees.find((x) => x.name === order.at);
    if (!c) return { sentence: "", rows: [] };
    return {
      sentence: `${roster.committees.length} Ausschüsse, ein Punkt je Ratsmitglied.`,
      rows: [
        { key: "voting", label: "Stimmt ab", note: note(c.voting.length), slugs: c.voting },
        { key: "advisory", label: "Berät mit", note: note(c.advisory.length, "ohne Stimme"), slugs: c.advisory },
      ].filter((r) => r.slugs.length > 0),
    };
  }
  if (order.mode === "topic") {
    if (!topic) return { sentence: "", rows: [] };
    const spoke = new Set(topic.sayings.map((s) => s.slug));
    const silent = everybody.filter((s) => !spoke.has(s));
    // Every party in the order it has under "Fraktion", with all who spoke: a
    // selection of three quotes put the other fourteen people second.
    const parties = (roster.views.find((v) => v.key === "faction")?.groups ?? []).map((g): Row => {
      const sayings = topic.sayings.filter((s) => g.slugs.includes(s.slug));
      return { key: g.key, label: g.label, note: note(sayings.length), slugs: sayings.map((s) => s.slug), sayings };
    });
    const fresh = roster.views.find((v) => v.key === "since")?.groups.find((g) => g.key === roster.term_start?.slice(0, 4));
    const isNew = silent.filter((s) => fresh?.slugs.includes(s)).length;
    return {
      sentence: topic.sentence,
      rows: [
        ...parties,
        { key: "silent", label: "Übrige", note: note(silent.length, isNew ? `davon ${isNew} neu im Rat` : null), slugs: silent, quiet: true },
      ].filter((r) => r.slugs.length > 0),
    };
  }
  const view = roster.views.find((v) => v.key === order.mode);
  if (!view) return { sentence: "", rows: [] };
  return {
    sentence: view.sentence,
    rows: order.mode === "area" ? areaRows(view.groups, districts, order.at)
      : view.groups.map((g) => ({ key: g.key, label: g.label, note: note(g.slugs.length, g.note), slugs: g.slugs })),
  };
}

export const KIND: Record<RosterOther["kind"], string> = {
  former: "Früher im Rat", advisory: "Beratend", administration: "Verwaltung",
};

export type Hit = { slug: string; name: string; note: string | null; kind: string };

/** Everybody the search finds: by name — also in an earlier spelling —, by
 *  party, organisation, office or committee. Today's council comes first. */
export function findPeople(roster: Roster, q: string): Hit[] {
  const needle = q.trim().toLowerCase();
  if (!needle) return [];
  const has = (...texts: (string | null)[]) => texts.some((t) => t?.toLowerCase().includes(needle));
  return [
    ...roster.members
      .filter((m) => has(m.name, m.faction, m.list, ...m.seats.map((s) => shortCommittee(s.committee))))
      .map((m) => ({ slug: m.slug, name: m.name, note: m.faction, kind: "Im Rat" })),
    ...roster.others
      .filter((o) => has(o.name, o.note, ...o.forms))
      .map((o) => ({ slug: o.slug, name: o.name, note: o.note, kind: KIND[o.kind] })),
  ];
}
