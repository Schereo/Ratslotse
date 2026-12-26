"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { NOTICE, ReportsOff } from "@/components/bescheid/notify-choice";
import { followsQuery, useSwitch, useSwitchState, type MatterFollow } from "@/components/bescheid/state";
import { OutcomeDot } from "@/components/decision-ui";
import { Button, Card, CardListSkeleton, EmptyState, ErrorState, formatDate, Switch } from "@/components/ui";
import { shortCommittee } from "@/lib/committees";
import { decisionHref, punktHref, sitzungHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

type Stop = NonNullable<MatterFollow["letzte"]>;
type Page = MatterFollow["last_page"];

/** The followed matters stood at the end of "Meine Themen" before the flag. */
export function ToTopics() {
  const router = useRouter();
  useEffect(() => { router.replace("/topics"); }, [router]);
  return <CardListSkeleton rows={3} />;
}

/** "Vorgänge" in "Was du verfolgst": templates on their way through the
 *  committees, each with the last and the next station. */
export function MattersTab() {
  const follows = useQuery(followsQuery);
  const state = useSwitchState({ matter: true });
  const flip = useSwitch();
  // What gets switched off stays until one leaves: the switch that did it is
  // also the way back.
  const [kept, setKept] = useState<MatterFollow[]>([]);
  const fresh = (follows.data ?? []).filter((f) => !kept.includes(f));
  if (fresh.length > 0) {
    const same = (a: MatterFollow) => (b: MatterFollow) => a.kvonr === b.kvonr;
    setKept([...kept.map((k) => fresh.find(same(k)) ?? k), ...fresh.filter((f) => !kept.some(same(f)))]);
  }

  if (follows.isPending) return <CardListSkeleton rows={3} />;
  if (follows.isError) {
    return (
      <ErrorState title="Vorgänge konnten nicht geladen werden"
        onRetry={() => void follows.refetch()} busy={follows.isFetching} />
    );
  }
  if (kept.length === 0) {
    return (
      <EmptyState mascot="search" title="Noch keine Vorgänge"
        hint="Schalte an einem Beschluss oder Tagesordnungspunkt unter „Bescheid“ den Vorgang ein — dann steht hier, wie es damit weitergeht."
        action={<Button asChild><Link href="/council">Beschlüsse durchsuchen</Link></Button>} />
    );
  }
  const isOn = (f: MatterFollow) => state.isOn({ kind: "matter", kvonr: f.kvonr });
  return (
    <div className="@container">
      {kept.some(isOn) && <ReportsOff kind="matter" className={NOTICE} />}
      <Card className="overflow-hidden p-0">
        <div aria-hidden className={cn(COLUMNS, "hidden border-b border-border bg-muted/40 py-2 text-xs font-medium text-muted-foreground @3xl:grid")}>
          <span>Vorgang</span><span>Zuletzt</span><span>Als Nächstes</span><span className="text-right">Bescheid</span>
        </div>
        <ul className="divide-y divide-border">
          {kept.map((f) => (
            <MatterRow key={f.kvonr} follow={f} on={isOn(f)}
              onChange={(on) => flip({ kind: "matter", kvonr: f.kvonr, on })} />
          ))}
        </ul>
      </Card>
    </div>
  );
}

const COLUMNS = "gap-x-5 px-4 sm:px-5 @3xl:grid-cols-[minmax(0,1fr)_11.5rem_11.5rem_3.5rem]";

function MatterRow({ follow: f, on, onChange }: { follow: MatterFollow; on: boolean; onChange: (on: boolean) => void }) {
  const title = f.matter_title || f.title || f.template_number || "Vorlage";
  const page = stationHref(f.last_page) ?? stationHref(f.next_page);
  return (
    <li className={cn(COLUMNS, "grid grid-cols-[minmax(0,1fr)_auto] items-start gap-y-2.5 py-3.5")}>
      <div className={cn("min-w-0 transition-opacity", !on && "opacity-60")}>
        {page ? (
          <Link href={page} title={title} className="line-clamp-3 text-pretty text-sm font-semibold leading-snug text-foreground [overflow-wrap:anywhere] hover:text-primary hover:underline">{title}</Link>
        ) : <p title={title} className="line-clamp-3 text-pretty text-sm font-semibold leading-snug text-foreground [overflow-wrap:anywhere]">{title}</p>}
        <a href={f.url} target="_blank" rel="noreferrer"
          className="relative mt-1 flex w-fit items-center gap-1 text-xs text-muted-foreground after:absolute after:-inset-y-2 after:inset-x-0 after:content-[''] hover:text-primary hover:underline">
          Vorlage {f.template_number} im Ratsinfo <ExternalLink className="h-3 w-3" aria-hidden />
        </a>
      </div>
      <label className="-my-1.5 flex min-h-11 cursor-pointer items-center @3xl:col-start-4 @3xl:row-start-1 @3xl:justify-self-end">
        <Switch checked={on} onCheckedChange={onChange} aria-label={`Bescheid zu: ${title}`} />
      </label>
      <dl className={cn("col-span-2 grid gap-x-5 gap-y-2.5 transition-opacity @xs:grid-cols-2 @3xl:col-start-2 @3xl:row-start-1 @3xl:grid-cols-subgrid", !on && "opacity-60")}>
        <Station label="Zuletzt" stop={f.letzte} page={f.last_page} none="noch nicht beraten" past />
        <Station label="Als Nächstes" stop={f.naechste} page={f.next_page} none="kein Termin veröffentlicht" />
      </dl>
    </li>
  );
}

function Station({ label, stop, page, none, past = false }: { label: string; stop: Stop | null; page: Page; none: string; past?: boolean }) {
  const href = stationHref(page);
  const waits = past && page && !page.has_protocol;
  const where = stop && [stop.date && formatDate(stop.date), shortCommittee(stop.committee)].filter(Boolean).join(" · ");
  return (
    <div className="min-w-0 text-meta leading-snug">
      <dt className="text-xs text-muted-foreground @3xl:sr-only">{label}</dt>
      <dd className="mt-0.5 text-foreground @3xl:mt-0">
        {!stop ? <span className="text-muted-foreground">{none}</span> : (
          <>
            {href
              ? <Link href={href} className="relative text-pretty after:absolute after:-inset-y-2 after:inset-x-0 after:content-[''] hover:text-primary hover:underline">{where}</Link>
              : <span className="text-pretty">{where}</span>}
            {page?.outcome
              ? <span className="mt-1 block"><OutcomeDot outcome={page.outcome} /></span>
              : (waits || stop.result) && <span className="mt-0.5 block text-xs text-muted-foreground">{waits ? "Ergebnis folgt" : stop.result}</span>}
          </>
        )}
      </dd>
    </div>
  );
}

/** Where a station stands on Ratslotse. */
function stationHref(page: Page): string | null {
  if (!page) return null;
  if (page.decision_id) return decisionHref(page.decision_id);
  return page.item_number ? punktHref(page.ksinr, page.item_number) : sitzungHref(page.ksinr);
}
