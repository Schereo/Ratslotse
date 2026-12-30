"use client";

/**
 * What an account gets reports about, and the one way to switch it.
 *
 * Four things can report: the result of one agenda item (a bookmark with
 * `notify_result`), a template on its way through the committees, a topic of
 * one's own, and a whole committee. Each has had its own query and endpoint
 * for a long time; they stay. This file puts one switch in front of them, so
 * that the bell on a page (`notify-button.tsx`), the button at the path of a
 * template (`matter-button.tsx`) and "Was du verfolgst"
 * (`components/following/`) never show two different states.
 *
 * **Optimistic without a copy.** A switch that is under way is read from
 * TanStack's own mutation cache (`usePending`) and laid over what the queries
 * say. When it fails, the overlay is gone and the old state is back — there is
 * nothing to roll back by hand. The mutation only counts as done once the
 * query has been fetched again, so nothing flickers in between.
 */

import {
  useMutation, useMutationState, useQuery, useQueryClient, type QueryClient,
} from "@tanstack/react-query";
import { toast } from "@/components/ui";
import type { FollowTarget } from "@/components/follow-by-mail";
import { bookmarkMatches } from "@/components/bookmark-button";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { BookmarkEntry, Topic } from "@/lib/types";
import { reportUiEvent } from "@/lib/ui-events";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";

export type MatterFollow = ApiAntwort<"/council/follows">["follows"][number];
export type NotifyPrefs = ApiAntwort<"/account/notifications">;

/* ------------------------------- the queries ------------------------------- */

// The keys and shapes the older pages use as well: one fetch for all of them.
export const topicsQuery = { queryKey: ["topics"], queryFn: () => api.get<Topic[]>("/topics") };
export const subscriptionsQuery = {
  queryKey: ["subscriptions"], queryFn: () => vertrag.get("/subscriptions").then((d) => d.subscriptions),
};
export const followsQuery = {
  queryKey: ["vorlage-follows"], queryFn: () => vertrag.get("/council/follows").then((d) => d.follows),
};
export const bookmarksQuery = {
  queryKey: ["bookmarks"],
  queryFn: () => api.get<{ bookmarks: BookmarkEntry[] }>("/bookmarks").then((d) => d.bookmarks),
};
export const prefsQuery = {
  queryKey: ["notify-prefs"], queryFn: () => vertrag.get("/account/notifications"),
};
export const committeesQuery = {
  queryKey: ["committees"], queryFn: () => vertrag.get("/council/committees"), staleTime: 60 * 60_000,
};

/* ------------------------------- the switch -------------------------------- */

/** One thing to switch. `bell`: from the button on a page. Only that counts for
 *  the measurement `bescheid`, and only that also turns on the kind of report
 *  where the account has it off — whoever taps "Bescheid" wants to hear. */
export type SwitchIntent = { on: boolean; bell?: boolean } & (
  | { kind: "result"; ksinr: number; item_number: string }
  | { kind: "matter"; kvonr: number }
  | { kind: "topic"; name: string; aliases?: string[] }
  | { kind: "committee"; name: string }
);
type Target = SwitchIntent extends infer T ? T extends unknown ? Omit<T, "on" | "bell"> : never : never;

const fold = (s: string) => s.trim().toLocaleLowerCase("de");

function keyOf(t: Target): string {
  switch (t.kind) {
    case "result": return `result:${t.ksinr}:${t.item_number}`;
    case "matter": return `matter:${t.kvonr}`;
    case "topic": return `topic:${fold(t.name)}`;
    case "committee": return `committee:${t.name}`;
  }
}

/** The kind of report behind each switch (`kern/notify.py`). An account can
 *  have it turned off altogether — then the switch alone brings nothing. */
export const REPORT_KIND: Record<SwitchIntent["kind"], string> = {
  result: "n3_result", matter: "n4_vorgang", topic: "n2_thema", committee: "n1_tagesordnung",
};

export const findTopic = (topics: Topic[] | undefined, names: string[]): Topic | undefined => {
  const wanted = names.map(fold);
  return Array.isArray(topics) ? topics.find((t) => wanted.includes(fold(t.name))) : undefined;
};

/** Turn a kind of report on or off; `false`: it was like that already. The
 *  endpoint stores the whole set, so the rest goes along as it stands. */
export async function setReports(qc: QueryClient, key: string, enabled = true): Promise<boolean> {
  const now = await qc.fetchQuery({ ...prefsQuery, staleTime: 0 });
  if (now.kinds.find((k) => k.key === key)?.enabled === enabled) return false;
  const prefs = Object.fromEntries(now.kinds.map((k) => [k.key, k.key === key ? enabled : k.enabled]));
  qc.setQueryData(prefsQuery.queryKey, await api.put<NotifyPrefs>("/account/notifications", { prefs }));
  return true;
}

/** Bookmarks this browser tab made with the bell. Switching the bell off again
 *  takes them back; a bookmark that was there before stays. */
const madeByBell = new Set<number>();

const CACHES: Record<SwitchIntent["kind"], string[]> = {
  result: ["bookmarks"], matter: ["vorlage-follows"], committee: ["subscriptions"],
  topic: ["topics", "topics-unread", "topic-suggestions"],
};
const refresh = (qc: QueryClient, keys: string[]) =>
  Promise.all(keys.map((k) => qc.invalidateQueries({ queryKey: [k] })));

async function apply(qc: QueryClient, i: SwitchIntent): Promise<void> {
  try {
    await write(qc, i);
    await alsoReport(qc, i);
  } finally {
    // Also after a failure: the first half may have gone through.
    await refresh(qc, CACHES[i.kind]);
  }
}

/** Does switching this on turn on its kind of report as well? Agendas are off
 *  by default (`kern/notify.py`), and any kind can be turned off for the whole
 *  account. Whoever taps the bell gets it on; so does whoever picks the first
 *  committee in the list. Another one in the list does not: `ReportsOff` above
 *  it asks. */
const takesKind = (i: SwitchIntent, subscribed: string[] = []): boolean =>
  i.on && (!!i.bell || (i.kind === "committee" && subscribed.every((n) => n === i.name)));

const OTHERS: Record<SwitchIntent["kind"], [one: string, many: string, what: string]> = {
  committee: ["dein anderes Gremium meldet", "deine # anderen Gremien melden", "neue Tagesordnungen"],
  matter: ["dein anderer Vorgang meldet", "deine # anderen Vorgänge melden", "neue Beratungen"],
  topic: ["dein anderes Thema meldet", "deine # anderen Themen melden", "neue Treffer"],
  result: ["dein anderer Punkt meldet", "deine # anderen Punkte melden", "das Ergebnis"],
};

/** How many others of the same kind the account has switched on. */
async function othersOf(qc: QueryClient, i: SwitchIntent, subscribed: string[]): Promise<number> {
  switch (i.kind) {
    case "committee": return subscribed.filter((n) => n !== i.name).length;
    case "matter": return (await qc.ensureQueryData(followsQuery)).filter((f) => f.kvonr !== i.kvonr).length;
    case "topic": {
      const own = [i.name, ...(i.aliases ?? [])].map(fold);
      return (await qc.ensureQueryData(topicsQuery)).filter((t) => !own.includes(fold(t.name))).length;
    }
    case "result": return (await qc.ensureQueryData(bookmarksQuery)).filter((b) => b.notify_result && !b.decision
      && !bookmarkMatches(b, { kind: "agenda_item", ksinr: i.ksinr, item_number: i.item_number })).length;
  }
}

async function alsoReport(qc: QueryClient, i: SwitchIntent): Promise<void> {
  const subscribed = i.kind === "committee" ? await qc.ensureQueryData(subscriptionsQuery) : [];
  if (!takesKind(i, subscribed)) return;
  const kind = REPORT_KIND[i.kind];
  if (!(await setReports(qc, kind))) return;
  // The setting is the account's: whatever was picked earlier reports now too.
  const others = await othersOf(qc, i, subscribed);
  if (others === 0) return;
  const [one, many, what] = OTHERS[i.kind];
  toast(`Auch ${others === 1 ? one : many.replace("#", String(others))} jetzt ${what}.`, {
    action: { label: "Rückgängig", onClick: () => {
      setReports(qc, kind, false).catch(() => toast.error("Das ließ sich gerade nicht ausschalten."));
    } },
  });
}

async function write(qc: QueryClient, i: SwitchIntent): Promise<void> {
  if (i.kind === "matter") {
    const path = `/council/template/${i.kvonr}/follow`;
    await (i.on ? api.post(path, {}) : api.del(path));
    return;
  }

  if (i.kind === "committee") {
    await (i.on ? api.post("/subscriptions", { committee_name: i.name })
      : api.del("/subscriptions", { committee_name: i.name }));
    return;
  }

  if (i.kind === "result") {
    const target = { kind: "agenda_item" as const, ksinr: i.ksinr, item_number: i.item_number };
    const entry = (await qc.ensureQueryData(bookmarksQuery)).find((e) => bookmarkMatches(e, target));
    if (i.on) {
      const made = await api.post<BookmarkEntry>("/bookmarks", { ...target, notify_result: true });
      if (!entry) madeByBell.add(made.id);
    } else if (entry && i.bell && madeByBell.delete(entry.id)) {
      await api.del(`/bookmarks/${entry.id}`);
    } else if (entry) {
      await api.put(`/bookmarks/${entry.id}/notification`, { notify_result: false });
    }
    return;
  }

  // Also under another name: the account must not end up with it twice.
  const topics = await qc.ensureQueryData(topicsQuery), names = [i.name, ...(i.aliases ?? [])];
  const topic = findTopic(topics, names);
  if (i.on) {
    if (!topic) await api.post("/topics", { name: i.name, describe: true });
  } else if (topic) {
    // Older accounts may have the same topic twice; off means both.
    for (const t of topics.filter((t) => names.some((n) => fold(n) === fold(t.name)))) await api.del(`/topics/${t.id}`);
    // The description may be the account's own words, and it is gone with the topic.
    toast(`Thema „${topic.name}“ entfernt.`, { action: { label: "Rückgängig", onClick: () => {
      api.post("/topics", { name: topic.name, description: topic.description })
        .then(() => refresh(qc, ["topics", "topics-unread"]))
        .catch(() => toast.error("Das Thema ließ sich nicht zurückholen."));
    } } });
  }
}

/** Things this browser tab has already reported as switched on at the bell:
 *  on, off and on again is one decision (the server takes its own count back,
 *  `take_back_activity`). */
const reported = new Set<string>();
function reportOn(i: SwitchIntent): void {
  if (!i.on || !i.bell || reported.has(keyOf(i))) return;
  reported.add(keyOf(i));
  reportUiEvent("bescheid_on");
}

const SWITCH = ["bescheid-switch"];

/** Switches one thing on or off. In sequence (`scope`): on and off in quick
 *  succession must not overtake each other on the way. */
export function useSwitch(): (intent: SwitchIntent) => void {
  const qc = useQueryClient();
  const { mutate } = useMutation({
    mutationKey: SWITCH,
    scope: { id: SWITCH[0] },
    mutationFn: (intent: SwitchIntent) => apply(qc, intent),
    onSuccess: (_d, intent) => reportOn(intent),
    onError: (e) => {
      // 401: the app goes to the login by itself and says why.
      if (e instanceof ApiError && e.status === 401) return;
      toast.error(e instanceof ApiError ? e.message : "Das hat nicht geklappt. Versuch es bitte noch einmal.");
    },
  });
  return mutate;
}

/** Switches under way, in the order they were used. */
function usePending(): SwitchIntent[] {
  return useMutationState({
    filters: { mutationKey: SWITCH, status: "pending" },
    select: (m) => m.state.variables as SwitchIntent | undefined,
  }).filter((i): i is SwitchIntent => i !== undefined);
}

/* -------------------------------- one state -------------------------------- */

export type SwitchState = {
  /** The answers are there — before that nobody knows what is on. */
  ready: boolean;
  isOn: (t: Target) => boolean;
  /** On, and the account lets this kind of report through as well. */
  reports: (t: Target) => boolean;
};

/** The state of everything named in `need`, with what is under way laid over it. */
export function useSwitchState(need: { result?: boolean; matter?: boolean; topic?: boolean; committee?: boolean }): SwitchState {
  const { user } = useAuth();
  const on = (wanted?: boolean) => ({ enabled: !!user && !!wanted, staleTime: 30_000 });
  const bookmarks = useQuery({ ...bookmarksQuery, ...on(need.result) });
  const follows = useQuery({ ...followsQuery, ...on(need.matter) });
  const topics = useQuery({ ...topicsQuery, ...on(need.topic) });
  const subscriptions = useQuery({ ...subscriptionsQuery, ...on(need.committee) });
  const any = !!(need.result || need.matter || need.topic || need.committee);
  const prefs = useQuery({ ...prefsQuery, ...on(any) });
  const pending = usePending();
  const waits = (q: { isPending: boolean }, wanted?: boolean) => !!wanted && q.isPending;
  const isOn = (t: Target) => pending.findLast((i) => keyOf(i) === keyOf(t))?.on ?? (
    t.kind === "result" ? !!bookmarks.data?.some((e) => e.notify_result && !e.decision
      && bookmarkMatches(e, { kind: "agenda_item", ksinr: t.ksinr, item_number: t.item_number }))
    : t.kind === "matter" ? !!follows.data?.some((f) => f.kvonr === t.kvonr)
    : t.kind === "topic" ? !!findTopic(topics.data, [t.name, ...(t.aliases ?? [])])
    : !!subscriptions.data?.includes(t.name)
  );
  return {
    ready: !!user && !waits(bookmarks, need.result) && !waits(follows, need.matter)
      && !waits(topics, need.topic) && !waits(subscriptions, need.committee) && !waits(prefs, any),
    isOn,
    reports: (t) => isOn(t) && (kindOn(prefs.data, t.kind)
      || pending.some((i) => i.kind === t.kind && takesKind(i, subscriptions.data))),
  };
}

/** Does the account want this kind of report at all? Without an answer: yes. */
export const kindOn = (prefs: NotifyPrefs | undefined, kind: SwitchIntent["kind"]): boolean =>
  prefs?.kinds.find((k) => k.key === REPORT_KIND[kind])?.enabled !== false;

/* ------------------------------ the bell's rows ----------------------------- */

/** What a page can offer reports about. Only name what is there: an item
 *  without a result, a matter with a template, a topic with a name of its own
 *  (a curated page or a recognised entity, never a common noun). */
export type NotifyTargets = {
  /** An agenda item that has no decision yet. */
  item?: { ksinr: number; item_number: string } | null;
  matter?: { kvonr: number; title: string; note?: string } | null;
  topic?: {
    name: string;
    /** Other names the same thing is followed under. */
    aliases?: string[];
    /** Where guests can follow with nothing but an address (`folgen-per-mail`). */
    mail?: FollowTarget;
  } | null;
  /** Official name of the committee. */
  committee?: string | null;
};

export type NotifyRow = { target: Target; title: string; note: string };

/** The rows for a page, the obvious one first: it is the one the first tap
 *  switches on. */
export function notifyRows(t: NotifyTargets): NotifyRow[] {
  const rows: NotifyRow[] = [];
  if (t.item) rows.push({ target: { kind: "result", ...t.item }, title: "Ergebnis dieses Punkts", note: "sobald das Protokoll da ist" });
  if (t.matter) rows.push({ target: { kind: "matter", kvonr: t.matter.kvonr }, title: t.matter.title, note: t.matter.note ?? "jede weitere Beratung" });
  if (t.topic) rows.push({ target: { kind: "topic", name: t.topic.name, aliases: t.topic.aliases }, title: `Thema ${t.topic.name}`, note: "alles, was dazu auf eine Tagesordnung kommt" });
  if (t.committee) rows.push({ target: { kind: "committee", name: t.committee }, title: t.committee, note: "jede neue Tagesordnung" });
  return rows;
}
