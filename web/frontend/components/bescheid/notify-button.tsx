"use client";

/**
 * "Bescheid" — the one button for "tell me how this goes on"
 * (flag `bescheid`; DESIGNSPRACHE.md, "Bescheid: ein Knopf für jede Meldung").
 *
 * ```tsx
 * <NotifyScope targets={{ matter: { kvonr, title: "Dieser Vorgang" }, committee }}>
 *   <div className="flex …"> … <NotifyButton /> <BookmarkButton … /> … </div>
 *   <NotifyPanel className="mt-3" />
 * </NotifyScope>
 * ```
 *
 * - `NotifyScope` holds what the page can report about and whether the choice
 *   is open. Without the flag, or with nothing to offer, button and panel draw
 *   nothing at all.
 * - `NotifyButton` is the pill (`compact`: the bell alone, `look="action"`: the
 *   caller's own button shape). From `sm` the choice hangs from it.
 * - `NotifyPanel` is where the choice opens on a phone: in the flow, full
 *   width, below the row the button stands in.
 *
 * **The first tap switches on the obvious thing** (the first row) and opens the
 * choice, so that one sees what was switched and can change it. After that the
 * button only opens and closes; off is at the switches. Guests get the same
 * button — the choice then says how they get there (`notify-choice.tsx`).
 */

import { createContext, useContext, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bell, BellRing } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { isUsable } from "@/lib/onboarding-state";
import { forgetTarget } from "@/lib/return-target";
import { reportUiEvent } from "@/lib/ui-events";
import { useTelefonBreite } from "@/lib/use-ultra";
import { cn } from "@/lib/utils";
import { NotifyChoice, RETURN_PARAM } from "./notify-choice";
import { committeesQuery, notifyRows, useSwitch, useSwitchState, type NotifyRow, type NotifyTargets, type SwitchState } from "./state";

type Scope = {
  rows: NotifyRow[];
  topic: NotifyTargets["topic"];
  state: SwitchState;
  /** Something on this page reports, and it gets through — the bell rings. */
  on: boolean;
  open: boolean;
  setOpen: (open: boolean) => void;
  phone: boolean;
  panelId: string;
};
const ScopeContext = createContext<Scope | null>(null);

export function NotifyScope({ targets, children }: { targets: NotifyTargets; children: ReactNode }) {
  const enabled = useFeature("bescheid");
  const { user, loading } = useAuth();
  const { item, matter, topic, committee } = targets;
  // A committee that never meets in public reports nothing (the list needs an
  // account; for a guest the question comes after signing up).
  const committees = useQuery({ ...committeesQuery, enabled: enabled && !!user && !!committee });
  const known = committees.data?.details;
  const reports = !known || known.some((d) => d.name === committee && d.subscribable !== false);
  const rows = enabled ? notifyRows({ item, matter, topic, committee: reports ? committee : null }) : [];
  const state = useSwitchState({
    result: enabled && !!item, matter: enabled && !!matter, topic: enabled && !!topic, committee: enabled && !!committee,
  });
  const flip = useSwitch();
  const phone = useTelefonBreite();
  const panelId = useId();

  // "Bescheid an" promises a message. A switch alone is none: the account may
  // have this kind of report turned off, or mail and push altogether.
  // A committee reports its agendas, not this matter: it only makes the bell
  // ring where it is the obvious thing itself (the page of a session).
  const usable = isUsable(user);
  const on = usable && user?.delivery_channel !== "off" && rows.some((r, i) =>
    (i === 0 || r.target.kind !== "committee") && state.reports(r.target));

  const [open, setOpen] = useState(false);
  // The first tap waits for the answer to "is something on already?".
  const [tapped, setTapped] = useState(false);
  // Only the first tap on this page switches on; from then on the bell opens and
  // closes. Whoever has switched off in the choice and looks again stays off.
  const decided = useRef("");
  const target = rows[0] ? JSON.stringify(rows[0].target) : "";
  useEffect(() => {
    if (!tapped || !state.ready || !usable) return;
    setTapped(false);
    if (decided.current === target) return;
    decided.current = target;
    if (!on && rows[0] && !state.reports(rows[0].target)) flip({ ...rows[0].target, on: true, bell: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the tap is the event, not the state behind it
  }, [tapped, state.ready]);
  const change = (next: boolean) => { setOpen(next); setTapped(next); };

  const offers = rows.length > 0;
  const seen = useRef(false);
  useEffect(() => {
    if (!offers || !user || seen.current) return;
    seen.current = true;
    reportUiEvent("bescheid_shown");
  }, [offers, user]);

  // Back from signing up (`notify-choice.tsx`): the choice stands open, nothing
  // is switched on by an address. Until the address is confirmed the parameter
  // stays: confirming draws the page anew, and the choice opens again.
  const returned = useRef(false);
  useEffect(() => {
    if (!offers || loading || !user) return;
    const url = new URL(window.location.href);
    if (!url.searchParams.has(RETURN_PARAM)) return;
    if (usable) {
      url.searchParams.delete(RETURN_PARAM);
      window.history.replaceState(null, "", url.pathname + url.search + url.hash);
      forgetTarget();
    }
    if (returned.current) return;
    returned.current = true;
    setOpen(true);
  }, [offers, loading, user, usable]);

  useEffect(() => {
    if (!open || !phone) return; // from `sm` the popover has its own Esc
    const close = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      document.getElementById(`${panelId}-button`)?.focus();
    };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [open, phone, panelId]);

  const scope = offers ? { rows, topic, state, on, open, setOpen: change, phone, panelId } : null;
  return <ScopeContext.Provider value={scope}>{children}</ScopeContext.Provider>;
}

const PILL = "h-9 rounded-full border px-3 text-sm font-semibold after:absolute after:inset-x-0 after:-inset-y-1 after:content-['']";

export function NotifyButton({ compact = false, look = "pill", label = "Bescheid", align = "end", className }: {
  /** The bell alone, for narrow heads; `winzig`: only below 360 px. */
  compact?: boolean | "winzig";
  /** `action`: shape and size come from `className` — a row of equal buttons. */
  look?: "pill" | "action";
  /** What stands on it while nothing is on. */
  label?: string;
  /** Which edge of the button the choice hangs from. */
  align?: "start" | "end";
  className?: string;
}) {
  const scope = useContext(ScopeContext);
  // The bell swings once when a tap has switched it on, not when the page
  // finds out that it has been on all along.
  const [swings, setSwings] = useState(false);
  const was = useRef(false);
  const on = scope?.on ?? false;
  const open = scope?.open ?? false;
  useEffect(() => {
    if (on && !was.current && open) setSwings(true);
    was.current = on;
  }, [on, open]);
  if (!scope) return null;

  const Icon = on ? BellRing : Bell;
  const text = on ? "Bescheid an" : label;
  return (
    <Popover open={open && !scope.phone} onOpenChange={(next) => scope.setOpen(scope.phone ? !open : next)}>
      <PopoverTrigger asChild>
        <button type="button" id={`${scope.panelId}-button`} aria-pressed={on} aria-expanded={open}
          aria-controls={scope.phone ? scope.panelId : undefined}
          aria-label={compact ? text : undefined} title={compact ? text : undefined}
          className={cn(
            "relative inline-flex flex-none items-center justify-center gap-1.5 whitespace-nowrap transition-colors print:hidden",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
            look === "pill" && cn(PILL, "border-border bg-card text-foreground hover:bg-accent"),
            compact === true && "w-9 px-0 after:-inset-x-1",
            compact === "winzig" && "winzig:w-9 winzig:px-0 winzig:after:-inset-x-1",
            className,
            on && "border-primary/35 bg-primary/10 text-primary hover:bg-primary/15",
          )}>
          <Icon className={cn("h-4 w-4 shrink-0", swings && "glocke-laeutet")} onAnimationEnd={() => setSwings(false)} aria-hidden />
          {compact !== true && <span className={compact ? "winzig:hidden" : undefined}>{text}</span>}
        </button>
      </PopoverTrigger>
      <PopoverContent align={align} sideOffset={8} collisionPadding={16} aria-label="Worüber du Bescheid bekommst"
        // A message about the switch just used is not "somewhere else".
        onInteractOutside={(e) => { if ((e.target as HTMLElement).closest?.("[data-sonner-toaster]")) e.preventDefault(); }}
        className="w-[22.5rem] max-w-[calc(100vw-2rem)] px-4 py-1">
        <NotifyChoice rows={scope.rows} state={scope.state} topic={scope.topic} />
      </PopoverContent>
    </Popover>
  );
}

/** The choice on a phone. Draws nothing from `sm` on. */
export function NotifyPanel({ className }: { className?: string }) {
  const scope = useContext(ScopeContext);
  if (!scope?.phone) return null;
  return (
    <Aufklapp offen={scope.open} className="print:hidden">
      <div id={scope.panelId} role="group" aria-label="Worüber du Bescheid bekommst"
        className={cn("rounded-xl border border-primary/25 bg-card px-4 py-1", className)}>
        <NotifyChoice rows={scope.rows} state={scope.state} topic={scope.topic} />
      </div>
    </Aufklapp>
  );
}
