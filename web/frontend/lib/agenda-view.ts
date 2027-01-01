"use client";

/* The agenda of a session as cards or as a list (flag `tagesordnung-liste`).

   On a phone the 46 cards of a council session are about sixteen screens;
   the list is the default there (Tim, 26.12.2026). From tablet width on the
   cards stay the default. Whoever switches keeps the choice, on this device
   and for every session. */

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { CourseStage } from "@/lib/course";

export type AgendaView = "cards" | "list";

const KEY = "ratslotse.agenda-view";
/** Same width as `mobil` in tailwind.config.ts. `screen`: a printed A4 page is
 *  as narrow as a phone, but gets what the screen shows. */
const PHONE = "screen and (max-width: 743.98px)";

const listeners = new Set<() => void>();
/** Holds the choice for this visit where the browser keeps nothing. */
let chosen: AgendaView | null = null;

function stored(): AgendaView | null {
  try {
    const v = window.localStorage.getItem(KEY);
    return v === "cards" || v === "list" ? v : null;
  } catch {
    return null;
  }
}

const snapshot = (): AgendaView => chosen ?? stored() ?? (window.matchMedia(PHONE).matches ? "list" : "cards");

function subscribe(onChange: () => void): () => void {
  const mq = window.matchMedia(PHONE);
  mq.addEventListener("change", onChange);
  listeners.add(onChange);
  return () => { mq.removeEventListener("change", onChange); listeners.delete(onChange); };
}

/** The server renders the cards: they carry the text a crawler reads, and the
 *  agenda starts below the first screen, so the change on a phone goes unseen. */
export function useAgendaView(): [AgendaView, (v: AgendaView) => void] {
  const view = useSyncExternalStore(subscribe, snapshot, () => "cards" as const);
  return [view, (v) => {
    chosen = v;
    try { window.localStorage.setItem(KEY, v); } catch { /* private window: `chosen` holds it for this visit */ }
    listeners.forEach((l) => l());
  }];
}

// ---------------------------------------------------------------------------
// Searching the agenda

const QUERY = "suche";

/** The search word, kept in the address (`?suche=`): back from an item, the
 *  hits are there again. Read after mounting — the server does not know it. */
export function useAgendaQuery(): [string, (q: string) => void] {
  const [query, setQuery] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const pending = useRef<string | null>(null);
  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get(QUERY);
    if (q) setQuery(q);
    // Whoever types and taps a hit at once leaves before the timer fires.
    const flush = () => writeQuery(pending);
    window.addEventListener("click", flush, true);
    return () => { window.removeEventListener("click", flush, true); clearTimeout(timer.current); };
  }, []);
  return [query, (q) => {
    setQuery(q);
    pending.current = q.trim();
    clearTimeout(timer.current);
    // Safari allows 100 changes in 30 seconds, typing makes more.
    timer.current = setTimeout(() => writeQuery(pending), 400);
  }];
}

function writeQuery(pending: { current: string | null }) {
  const q = pending.current;
  if (q === null) return;
  pending.current = null;
  const url = new URL(window.location.href);
  if ((url.searchParams.get(QUERY) ?? "") === q) return;
  if (q) url.searchParams.set(QUERY, q); else url.searchParams.delete(QUERY);
  try { window.history.replaceState(null, "", url); } catch { /* too many: the next one catches up */ }
}

type Texts = (string | null | undefined)[];

/** What can be searched on an item. Whatever the list does not show anyway is
 *  quoted back as the reason for the hit. */
export interface Searchable {
  /** On the row or above it: title, number, applicant, name of the stage. */
  plain: Texts;
  /** The full title from the council information system. */
  official: Texts;
  /** Generated summaries, in the order they are shown. */
  generated: Texts;
  /** Titles of the attachments. */
  documents: Texts;
}

export interface AgendaHit {
  /** Title of the attachment that contains what the row does not show. */
  document: string | null;
  /** Passage around the hit in a summary. */
  passage: string | null;
  /** The passage is from a generated text (and gets the AI star). */
  generated: boolean;
}

const norm = (s: string) => s.toLocaleLowerCase("de");

export const searchWords = (query: string) => norm(query).split(/\s+/).filter(Boolean);

/** Every word has to occur, anywhere in the item (so „gebühren verkehr“ finds
 *  the parking fees in the traffic stage). Null: no hit. */
export function agendaHit(item: Searchable, query: string): AgendaHit | null {
  const words = searchWords(query);
  if (!words.length) return null;
  const has = (s: string | null | undefined, w: string) => !!s && norm(s).includes(w);
  const inAny = (list: Texts, w: string) => list.some((s) => has(s, w));
  const all = [item.plain, item.official, item.generated, item.documents];
  if (!words.every((w) => all.some((list) => inAny(list, w)))) return null;
  // Explain the hit only where the row itself does not.
  const hidden = words.filter((w) => !inAny(item.plain, w));
  const first = (list: Texts) => list.find((s) => hidden.some((w) => has(s, w))) ?? null;
  const official = first(item.official);
  const generated = official ? null : first(item.generated);
  const text = official ?? generated;
  return {
    document: text ? null : first(item.documents),
    passage: text ? passageAround(text, hidden) : null,
    generated: !!generated,
  };
}

/** About 90 characters around the first hit, cut at spaces. */
function passageAround(text: string, words: string[]): string {
  const low = norm(text);
  const at = Math.min(...words.map((w) => low.indexOf(w)).filter((i) => i >= 0));
  if (text.length <= 100) return text;
  let from = Math.max(0, at - 35);
  if (from > 0) from = text.indexOf(" ", from) + 1;
  let to = Math.min(text.length, from + 95);
  if (to < text.length) to = Math.max(text.lastIndexOf(" ", to), at + 1);
  return `${from > 0 ? "… " : ""}${text.slice(from, to)}${to < text.length ? " …" : ""}`;
}

/** The stages that still hold a hit, each with its index in the whole course
 *  (the jump targets keep it). Without `matches` all of them. */
export function visibleStages(stages: CourseStage[], matches: ReadonlySet<string> | null): { stage: CourseStage; index: number }[] {
  const all = stages.map((stage, index) => ({ stage, index }));
  if (!matches) return all;
  return all.flatMap(({ stage, index }) => {
    if (stage.kind === "closed") return [];
    const cells = stage.cells.flatMap((c) => {
      const items = c.items.filter((nr) => matches.has(nr));
      return items.length ? [{ ...c, items }] : [];
    });
    return cells.length ? [{ stage: { ...stage, cells }, index }] : [];
  });
}
