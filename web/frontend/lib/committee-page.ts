/** The page of one committee (`/council/archiv?gremium=…`): the sentences and
 *  the seats as plain functions, so the page, its description for search
 *  engines and the tests say the same. */
import { aufzaehlung } from "./werkzeuge";
import type { CommitteeProfile } from "./page-data";

export type CommitteeGroup = CommitteeProfile["groups"][number];
export type CommitteePerson = CommitteeGroup["members"][number];

/** The heading: the council has its city in the name, a committee does not
 *  need it. */
export const committeeTitle = (name: string) => (name === "Rat" ? "Rat der Stadt Oldenburg" : name);

/** In full, for whoever does not see the page around it. */
export const committeeFullName = (name: string) => `${name} der Stadt Oldenburg`;

/** Everybody else at the table: parents, teachers, staff. Never a colour
 *  that could be read as a party. */
export const EXTERNAL = { key: "external", name: "Ohne Ratsmandat", color: "#8A9AAA", color_dark: "#6B7B8C" };

export type Office = CommitteePerson & { group: string };

/** Who holds the chair, who stands in for them. */
export function offices(c: CommitteeProfile, role: "chair" | "deputy"): Office[] {
  return c.groups.flatMap((g) => g.members.filter((m) => m.role === role)
    .map((m) => ({ ...m, group: g.name })));
}

/** "Im Verkehrsausschuss der Stadt Oldenburg sitzen 11 Ratsmitglieder." In
 *  full, because whoever quotes the sentence does not know the page. `null`
 *  for a committee of the past. */
export function seatSentence(c: CommitteeProfile): string | null {
  if (!c.groups.length) return null;
  const others = c.others.reduce((n, o) => n + o.seats, 0);
  const rest = [
    c.groups.some((g) => g.key === "mayor") ? "der Oberbürgermeister" : null,
    others ? `${others} weitere Stimmberechtigte` : null,
  ].filter((x): x is string => x !== null);
  return `Im ${committeeFullName(c.name)} sitzen ${aufzaehlung([`${c.council_seats} Ratsmitglieder`, ...rest])}.`;
}

const withGroup = (o: Office) => `${o.name} (${o.group})`;

/** For search engines: who sits there, then who leads it, then the names —
 *  as many as fit. */
export function committeeDescription(c: CommitteeProfile, limit = 300): string | null {
  const seats = seatSentence(c);
  if (!seats) return null;
  const chair = offices(c, "chair");
  const deputy = offices(c, "deputy");
  let text = [seats, chair.length ? `Vorsitz: ${chair.map(withGroup).join(", ")}.` : null,
    deputy.length ? `Stellvertretung: ${deputy.map(withGroup).join(", ")}.` : null].filter(Boolean).join(" ");
  const names = c.groups.flatMap((g) => g.members.filter((m) => !m.role).map((m) => withGroup({ ...m, group: g.name })));
  // The council has 52 members: a cut-off list of names says nothing.
  const all = names.length ? ` Außerdem: ${names.join(", ")}.` : "";
  if (text.length + all.length <= limit) text += all;
  return text;
}

export type Seat = { color: string; colorDark: string; chair: boolean };

/** One seat per vote, from left to right in the order of the groups. */
export function seats(c: CommitteeProfile): Seat[] {
  return [
    ...c.groups.flatMap((g) => Array.from({ length: g.seats }, (_, i) => (
      { color: g.color, colorDark: g.color_dark, chair: g.members[i]?.role === "chair" }))),
    ...c.others.flatMap((o) => Array.from({ length: o.seats }, () => (
      { color: EXTERNAL.color, colorDark: EXTERNAL.color_dark, chair: false }))),
  ];
}
