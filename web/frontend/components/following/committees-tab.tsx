"use client";

import { Fragment, useState } from "react";
import { NOTICE, ReportsOff } from "@/components/bescheid/notify-choice";
import { useSwitch, useSwitchState } from "@/components/bescheid/state";
import { CommitteePicture } from "@/components/committee-picture";
import { KalenderAboKarte, meldungenText, MeldungsMenge, terminText, useCommitteeList } from "@/components/committee-subscriptions";
import { CardListSkeleton, ErrorState, Switch } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { committeeExplains, shortCommittee } from "@/lib/committees";
import type { CommitteeDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

/** "Gremien" in "Was du verfolgst": one switch per committee. */
export function CommitteesTab() {
  const { user } = useAuth();
  const { gremienQuery, subsQuery, sortiert, abos } = useCommitteeList();
  const state = useSwitchState({ committee: true });
  const flip = useSwitch();
  // The subscribed ones come first, as they were on arrival: a tile that jumps
  // away under the finger makes the next tap hit another one (28.08.2026).
  const [first, setFirst] = useState<string[] | null>(null);
  if (!first && subsQuery.isSuccess) setFirst(abos);

  const failed = gremienQuery.isError ? gremienQuery : subsQuery.isError ? subsQuery : null;
  if (failed) {
    return (
      <ErrorState title="Gremien konnten nicht geladen werden"
        onRetry={() => { void gremienQuery.refetch(); void subsQuery.refetch(); }} busy={failed.isFetching} />
    );
  }
  if (gremienQuery.isPending || !first) return <CardListSkeleton rows={4} />;

  const isOn = (d: CommitteeDetail) => state.isOn({ kind: "committee", name: d.name });
  const on = sortiert.filter(isOn);
  const off = on.some((d) => !state.reports({ kind: "committee", name: d.name }));
  const sessions = on.reduce((sum, d) => sum + (d.sessions_year ?? 0), 0);
  const list = [...sortiert.filter((d) => first.includes(d.name)), ...sortiert.filter((d) => !first.includes(d.name))];

  return (
    <div className="@container">
      {off && <ReportsOff kind="committee" className={NOTICE} />}
      {!off && user?.delivery_channel !== "off" && <MeldungsMenge anzahlAbos={on.length} sitzungenGesamt={sessions} className="mb-3 [&>p]:min-w-60" />}
      <div className="grid grid-cols-1 gap-2.5 @3xl:grid-cols-2 @[88rem]:grid-cols-3">
        {list.map((d) => (
          <CommitteeTile key={d.name} detail={d} on={isOn(d)}
            onChange={(next) => flip({ kind: "committee", name: d.name, on: next })} />
        ))}
      </div>
      <KalenderAboKarte anzahlAbos={on.length} zu />
    </div>
  );
}

function CommitteeTile({ detail: d, on, onChange }: { detail: CommitteeDetail; on: boolean; onChange: (on: boolean) => void }) {
  const next = terminText(d);
  const explains = committeeExplains(d.name);
  const facts = [
    d.sessions_year > 0 && meldungenText(d.sessions_year),
    d.decisions_year > 0 && `${d.decisions_year} ${d.decisions_year === 1 ? "Beschluss" : "Beschlüsse"} ${new Date().getFullYear()}`,
  ].filter(Boolean);
  return (
    <label className={cn("flex cursor-pointer items-center gap-3 rounded-xl border p-3 transition-colors sm:px-4",
      on ? "border-primary/40 bg-primary/5" : "border-border bg-card hover:bg-muted/40")}>
      <CommitteePicture committee={d.name} active={on} className="h-14 w-14 winzig:h-10 winzig:w-10" />
      <span lang="de" className="min-w-0 flex-1 [hyphens:auto]">
        <span className="block text-sm font-semibold leading-snug text-foreground" title={d.name}>{shortCommittee(d.name)}</span>
        {explains && <span className="mt-0.5 block text-meta leading-snug text-muted-foreground">{explains}</span>}
        {(next || facts.length > 0) && (
          <span className="mt-1 block text-xs tabular-nums text-muted-foreground">
            {next && <span className="block">Nächste Sitzung {next.kurz}</span>}
            {facts.map((f, i) => <Fragment key={i}>{i > 0 && "\u00a0· "}<span className="whitespace-nowrap winzig:whitespace-normal">{f}</span></Fragment>)}
          </span>
        )}
      </span>
      <Switch checked={on} onCheckedChange={onChange} aria-label={`Bescheid bei neuen Tagesordnungen: ${shortCommittee(d.name)}`} />
    </label>
  );
}
