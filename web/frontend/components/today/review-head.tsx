"use client";

import { ChevronDown } from "lucide-react";
import type { ReactNode } from "react";
import styles from "@/components/seit-besuch-widget.module.css";
import { cn } from "@/lib/utils";

/** How many entries a wide card shows of a section that is closed. */
export const PREVIEW = 2;

/** The head of one section of the review: count, name, a line below.
 *
 *  Without `toggle` it is plain text. A section whose entries all stand in the
 *  preview has nothing to open, and the chevron only led to the same two rows
 *  again (Tim, 27.12.2026). */
export function ReviewHead({ count, title, meta, signal = false, toggle }: {
  count: number; title: string; meta: ReactNode;
  /** The orange of the number in the menu, for the hits to the own topics. */
  signal?: boolean;
  toggle?: { open: boolean; controls: string; onToggle: () => void };
}) {
  const content = <>
    <span className={cn("shrink-0 font-display text-2xl font-bold tabular-nums", signal ? "text-signal-ink" : "text-primary")} aria-hidden>{count}</span>
    <span className="min-w-0 flex-1">
      <span className="block text-quelle font-semibold"><span className="sr-only">{count} </span>{title}</span>
      <span className="mt-1 block text-meta text-muted-foreground">{meta}</span>
    </span>
  </>;
  if (!toggle) return <div className="flex min-w-0 flex-1 items-center gap-2.5 py-2">{content}</div>;
  return <button type="button" aria-expanded={toggle.open} aria-controls={toggle.controls} onClick={toggle.onToggle}
    className={`-ml-2 flex min-w-0 flex-1 items-center gap-2.5 rounded-lg px-2 py-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary ${styles.row}`}>
    {content}
    <ChevronDown className={`h-4 w-4 shrink-0 text-muted-foreground ${styles.chevron} ${toggle.open ? styles.expanded : ""}`} aria-hidden />
  </button>;
}
