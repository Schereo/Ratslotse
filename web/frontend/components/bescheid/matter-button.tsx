"use client";

/** "Bescheid zu diesem Vorgang" at the path of a template: the same switch as
 *  "Dieser Vorgang" behind the bell, where one sees that it goes on. */

import { Switch } from "@/components/ui";
import { cn } from "@/lib/utils";
import { ReportsOff } from "./notify-choice";
import { useSwitch, useSwitchState } from "./state";

export function MatterButton({ kvonr, initial, className }: {
  kvonr: number;
  /** What the page already knows, until the shared state has arrived. */
  initial: boolean;
  className?: string;
}) {
  const state = useSwitchState({ matter: true });
  const flip = useSwitch();
  const target = { kind: "matter", kvonr } as const;
  const on = state.ready ? state.isOn(target) : initial;
  return (
    <div className={cn("mt-3 border-t border-border pt-1.5", className)}>
      <label className="flex min-h-11 cursor-pointer items-center justify-between gap-3 text-sm font-medium text-foreground">
        Bescheid zu diesem Vorgang
        <Switch checked={on} aria-label="Bescheid zu diesem Vorgang"
          onCheckedChange={(next) => flip({ ...target, on: next, bell: true })} />
      </label>
      {state.ready && on && !state.reports(target) && <ReportsOff kind="matter" />}
    </div>
  );
}
