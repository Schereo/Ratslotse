import type { ApiAntwort } from "@/lib/vertrag";

/** The live fact check of a council session (`routers/fact_check.py`). */
export type FactCheckView = ApiAntwort<"/admin/fact-check/{ksinr}">;
export type FactCheckSessions = ApiAntwort<"/admin/fact-check/sessions">;
export type FactCheckDocuments = ApiAntwort<"/admin/fact-check/{ksinr}/documents">;
export type FactCheckSpeakers = ApiAntwort<"/admin/fact-check/{ksinr}/speakers">;
export type FactCheckPerson = FactCheckSpeakers["people"][number];
export type FactCheckFloor = NonNullable<FactCheckView["floor"]>;
export type FactCheckSessionRow = FactCheckSessions["sessions"][number];
export type FactCheckClaim = FactCheckView["claims"][number];
export type FactCheckItem = FactCheckDocuments["items"][number];
export type Verdict = FactCheckClaim["verdict"];

/** While the session runs, a correction is worth seconds. */
export const RUNNING_REFRESH_MS = 3_000;
export const WAITING_REFRESH_MS = 30_000;

/** Order of the counters: what one has to act on comes first. `one` stands at
 *  the claim, `many` below the number. */
export const VERDICTS: { key: Verdict; one: string; many: string }[] = [
  { key: "differs", one: "Widerspruch", many: "Widersprüche" },
  { key: "partly", one: "Hinweis", many: "Hinweise" },
  { key: "matches", one: "Bestätigt", many: "Bestätigt" },
  { key: "not_found", one: "Nichts gefunden", many: "Ohne Fund" },
];

/** Why a finding is only a note — the rules of `council/claim_check.py`. */
const GUARD_TEXT: Record<string, string> = {
  numbers_agree: "Die Zahl stimmt, der Zusammenhang nicht ganz.",
  no_figure: "Ohne Zahl lässt sich das nicht eindeutig entscheiden.",
  not_same_fact: "Vielleicht ist etwas anderes gemeint, zum Beispiel ein anderes Jahr.",
  speaker_disputes: "Hier weist jemand eine Zahl aus der Debatte zurück.",
  legal_limit: "In den Unterlagen steht, was erlaubt ist, nicht wie viele es sind.",
  confirm_failed: "Die zweite Prüfung kam nicht durch.",
  no_documents: "Zu diesem Punkt liegen keine Unterlagen bereit.",
};
export const guardText = (guard: string | null) => (guard && GUARD_TEXT[guard]) || null;

/** Who has the floor when it is nobody from the directory. */
export const FLOOR_TEXT: Record<FactCheckFloor["kind"], string> = {
  member: "Ratsmitglied", chair: "Sitzungsleitung", guest: "Gast", unknown: "Kein Name erkannt",
};

const plain = (text: string) => text.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/ß/g, "ss");

/** Every word of the search begins a word of the name or the faction. */
export function matchPeople(people: FactCheckPerson[], query: string): FactCheckPerson[] {
  const words = plain(query).split(/\s+/).filter(Boolean);
  if (!words.length) return people;
  return people.filter((p) => {
    const own = plain(`${p.name} ${p.party ?? ""}`).split(/[\s\-/.]+/);
    return words.every((w) => own.some((o) => o.startsWith(w)));
  });
}

/** What the stream shows without a filter: everything with a passage to read. */
export const visibleClaims = (claims: FactCheckClaim[], filter: Verdict | null) =>
  claims.filter((c) => (filter ? c.verdict === filter : c.verdict !== "not_found"));

/** A correction somebody still has to judge. It stays on top until then. */
export const isOpen = (c: FactCheckClaim) => c.verdict === "differs" && !c.review;

/** Neighbours with the same agenda item form one block, in the order of the stream. */
export function byItem(claims: FactCheckClaim[]): { item: string | null; claims: FactCheckClaim[] }[] {
  const out: { item: string | null; claims: FactCheckClaim[] }[] = [];
  for (const claim of claims) {
    const last = out.at(-1);
    if (last && last.item === claim.item_number) last.claims.push(claim);
    else out.push({ item: claim.item_number, claims: [claim] });
  }
  return out;
}

/** Cuts a text at the marked places: `[text, marked]` pairs, for `<mark>`. */
export function pieces(text: string, marks: number[][]): [string, boolean][] {
  const out: [string, boolean][] = [];
  let at = 0;
  for (const [start, end] of [...marks].sort((a, b) => a[0] - b[0])) {
    if (start < at || end > text.length) continue;
    if (start > at) out.push([text.slice(at, start), false]);
    out.push([text.slice(start, end), true]);
    at = end;
  }
  if (at < text.length) out.push([text.slice(at), false]);
  return out;
}

export const clock = (iso: string) =>
  new Date(iso).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });

export const dayText = (iso: string) =>
  new Date(`${iso.slice(0, 10)}T12:00`).toLocaleDateString("de-DE",
    { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric" });
