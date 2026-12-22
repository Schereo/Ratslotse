"use client";

import { Fragment } from "react";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { POLICY_FIELD_LABELS } from "@/components/decision-ui";
import { Card } from "@/components/ui";
import { cn } from "@/lib/utils";
import { PartyDot } from "./seat-arc";
import type { Overview } from "./view";

type Previous = Overview["previous"];

const COLUMNS = "grid grid-cols-[minmax(0,1fr)_3.5rem_1rem] items-center gap-x-3 @2xl:grid-cols-[9rem_3.5rem_minmax(0,1.5fr)_minmax(0,1fr)_1rem]";

const partners = (f: Previous["factions"][number]) => f.partners.map((p) => `${p.short} ${p.count}`).join(" · ");

/** Whose amendments the council accepted. The bar is the share of those decided. */
export function Amendments({ previous }: { previous: Previous }) {
  const rows = previous.factions
    .filter((f) => f.amendments_decided > 0)
    .sort((a, b) => b.amendments_accepted / b.amendments_decided - a.amendments_accepted / a.amendments_decided
      || b.amendments_decided - a.amendments_decided);
  return (
    <Card className="self-start p-4 sm:p-5">
      <h3 className="font-display text-base font-semibold text-foreground">Wessen Änderungen der Rat übernahm</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">
        Angenommene Änderungsanträge im Rat, {previous.from_year}–{previous.to_year}. Gemeinsame zählen für jede
        beteiligte Fraktion, Listen zum Haushalt einmal im Jahr.
      </p>
      <ul className="mt-4 space-y-2.5">
        {rows.map((f) => (
          <li key={f.key} className="grid grid-cols-[7.5rem_minmax(0,1fr)_4.5rem] items-center gap-3 text-sm">
            <span className="flex items-center gap-2 font-medium text-foreground">
              <PartyDot color={f.color} colorDark={f.color_dark} />{f.short}
            </span>
            <span aria-hidden className="h-2 overflow-hidden rounded-full bg-muted">
              <span className="block h-full rounded-full bg-primary"
                style={{ width: `${(100 * f.amendments_accepted) / f.amendments_decided}%` }} />
            </span>
            <span className="whitespace-nowrap text-right tabular-nums">{f.amendments_accepted} von {f.amendments_decided}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function PreviousRow({ f, previous }: { f: Previous["factions"][number]; previous: Previous }) {
  const linked = f.decision_count > 0;
  const cells = (
    <>
      <span className={cn("flex items-center gap-2 font-semibold text-foreground", linked && "group-hover:text-primary")}>
        <PartyDot color={f.color} colorDark={f.color_dark} />{f.short}
      </span>
      <span className="text-right tabular-nums"><span className="sr-only">Anträge: </span>{f.motions}</span>
      <span className="order-last col-span-3 mt-0.5 pl-4 text-meta text-muted-foreground @2xl:order-none @2xl:col-span-1 @2xl:mt-0 @2xl:pl-3">
        {f.topics.map((t, i) => (
          <Fragment key={t.field}>
            {i > 0 && " · "}
            <span className="whitespace-nowrap">{POLICY_FIELD_LABELS[t.field] ?? t.label} {t.count}</span>
          </Fragment>
        ))}
        {f.partners.length > 0 && <span className="block @2xl:hidden">gemeinsam mit {partners(f)}</span>}
      </span>
      <span className="hidden text-meta text-muted-foreground @2xl:block">{partners(f) || "–"}</span>
      {linked ? <ChevronRight aria-hidden className="h-4 w-4 text-muted-foreground" /> : <span />}
    </>
  );
  const shape = cn(COLUMNS, "min-h-11 py-2.5 text-sm");
  if (!linked) return <div className={shape}>{cells}</div>;
  const params = new URLSearchParams({ tab: "decisions", party: f.party, date_from: previous.from_date, date_to: previous.to_date });
  return <Link href={`/council?${params}`} prefetch={false} className={cn(shape, "group")}>{cells}</Link>;
}

export function PreviousTerm({ previous }: { previous: Previous }) {
  return (
    <Card className="px-4 py-1.5 sm:px-5">
      <div aria-hidden className={cn(COLUMNS, "border-b border-border/60 py-2 text-xs text-muted-foreground")}>
        <span>Partei oder Gruppe</span>
        <span className="text-right">Anträge</span>
        <span className="hidden @2xl:block @2xl:pl-3">Häufigste Themen</span>
        <span className="hidden @2xl:block">Oft gemeinsam mit</span>
        <span />
      </div>
      <ul className="divide-y divide-border/60">
        {previous.factions.map((f) => <li key={f.key}><PreviousRow f={f} previous={previous} /></li>)}
      </ul>
    </Card>
  );
}
