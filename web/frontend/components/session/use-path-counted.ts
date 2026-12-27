"use client";

import { useEffect, type MouseEvent } from "react";
import type { Punkt } from "@/components/session/item-sections";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { reportUiEvent } from "@/lib/ui-events";

/** Zählt für die Messung `sitzung-vorbereitung`, ob jemand vom Punkt zu einer
 *  anderen Station, einer genannten Vorlage oder der Themenseite weitergeht:
 *  einmal je Seite „gezeigt“ — sobald davon wirklich etwas dasteht —, und je
 *  Tipp auf einen Link „geöffnet“. */
export function useWegGezaehlt(p: Punkt, sichtbar: boolean): (e: MouseEvent) => void {
  const { user } = useAuth();
  const an = useFeature("sitzung-vorbereitung") && !!user;
  const seite = `${p.ksinr}|${p.item.item_number}`;
  useEffect(() => { if (an && sichtbar) reportUiEvent("item_path_shown"); }, [an, sichtbar, seite]);
  return (e) => { if (an && (e.target as HTMLElement).closest("a")) reportUiEvent("item_path_opened"); };
}
