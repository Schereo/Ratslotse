"use client";

/* The agenda of a session as cards or as a list (flag `tagesordnung-liste`).

   On a phone the 46 cards of a council session are about sixteen screens;
   the list is the default there (Tim, 26.12.2026). From tablet width on the
   cards stay the default. Whoever switches keeps the choice, on this device
   and for every session. */

import { useSyncExternalStore } from "react";
import type { CourseStage } from "@/lib/course";

export type AgendaView = "cards" | "list";

const KEY = "ratslotse.agenda-view";
/** Same width as `mobil` in tailwind.config.ts. */
const PHONE = "(max-width: 743.98px)";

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

/** What can be searched on an item. Only `detail` fields are quoted back:
 *  the title is on the row anyway. */
export interface Searchable {
  /** Title, number, template, applicant — visible on the row or its page. */
  plain: (string | null | undefined)[];
  /** Summaries, in the order they are shown. */
  texts: (string | null | undefined)[];
  /** Titles of the attachments. */
  documents: (string | null | undefined)[];
}

export interface AgendaHit {
  /** Title of the attachment that contains what the row does not show. */
  document: string | null;
  /** Passage around the hit in a summary. */
  passage: string | null;
}

const norm = (s: string) => s.toLocaleLowerCase("de");

export const searchWords = (query: string) => norm(query).split(/\s+/).filter(Boolean);

/** Every word has to occur, anywhere in the item (so „bad sport“ finds the
 *  pool prices in the sports committee). Null: no hit. */
export function agendaHit(item: Searchable, query: string): AgendaHit | null {
  const words = searchWords(query);
  if (!words.length) return null;
  const has = (s: string | null | undefined, w: string) => !!s && norm(s).includes(w);
  const inAny = (list: (string | null | undefined)[], w: string) => list.some((s) => has(s, w));
  if (!words.every((w) => inAny(item.plain, w) || inAny(item.texts, w) || inAny(item.documents, w))) return null;
  // Explain the hit only where the row itself does not.
  const hidden = words.filter((w) => !inAny(item.plain, w));
  if (!hidden.length) return { document: null, passage: null };
  const text = item.texts.find((s) => hidden.some((w) => has(s, w)));
  if (text) return { document: null, passage: passageAround(text, hidden) };
  return { document: item.documents.find((s) => hidden.some((w) => has(s, w))) ?? null, passage: null };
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
