"use client";

import Link from "next/link";
import { Pencil, Trash2 } from "lucide-react";
import { OutcomeDot } from "@/components/decision-ui";
import { DeleteQuestion, NewHits, NoHits, StehtAn, topicBalance, TopicPicture } from "@/components/themen-karte";
import { STAFFEL, staffelStil } from "@/components/staffel";
import { formatDate } from "@/components/ui";
import { shortCommittee } from "@/lib/committees";
import { decisionHref } from "@/lib/routes";
import type { Topic } from "@/lib/types";
import { cn } from "@/lib/utils";
import { aufzaehlung } from "@/lib/werkzeuge";

type Matter = Topic["recent_matters"][number];

/** This many matters on a card — more only while they are new. */
const SHOWN = 3;

const ICON = "flex h-11 w-9 items-center justify-center rounded-lg text-muted-foreground transition-colors";

/** One topic in "Was du verfolgst": what it is, what comes up, what was
 *  decided last. A matter that went through a committee and the council is one
 *  row — the title in full, two lines at most. */
export function TopicCard({
  topic, onEdit, onDelete, asksDelete, onAskDelete, onAllSeen, onSeen, rank,
}: {
  topic: Topic;
  onEdit: () => void;
  onDelete: () => void;
  asksDelete: boolean;
  onAskDelete: (open: boolean) => void;
  onAllSeen: () => void;
  onSeen: (decisionId: number) => void;
  /** Place in the list, for the staggered entry. */
  rank: number;
}) {
  const matters = topic.recent_matters ?? [];
  const lastNew = matters.reduce((last, m, i) => (m.new_ids.length ? i + 1 : last), 0);
  const total = `${topic.decision_count}${topic.decision_count_capped ? "+" : ""}`;
  return (
    <article className={cn("@container rounded-2xl border border-border bg-card shadow-[0_1px_2px_rgba(0,0,0,0.04)]", STAFFEL)} style={staffelStil(rank)}>
      <div className="flex items-start gap-3 px-4 pt-4 sm:px-5">
        <TopicPicture topic={topic} />
        <div className="min-w-0 flex-1">
          <div className="flex min-h-6 flex-wrap items-center gap-x-2 gap-y-1">
            <h3 className="min-w-0 font-display text-base font-semibold leading-snug text-foreground [hyphens:auto] [overflow-wrap:anywhere]" lang="de">{topic.name}</h3>
            <NewHits topic={topic} onSeen={onAllSeen} className="relative text-xs after:absolute after:-inset-y-3 after:inset-x-0 after:content-['']" />
          </div>
          <p title={topic.description} className="mt-0.5 line-clamp-2 text-meta text-muted-foreground">{topic.description}</p>
        </div>
        <div className="-mr-2.5 -mt-2.5 flex shrink-0">
          <button type="button" onClick={onEdit} title="Bearbeiten" aria-label={`${topic.name} bearbeiten`}
            className={cn(ICON, "hover:bg-muted hover:text-foreground")}>
            <Pencil className="h-4 w-4" aria-hidden />
          </button>
          <button type="button" onClick={() => onAskDelete(true)} title="Löschen" aria-label={`${topic.name} löschen`}
            className={cn(ICON, "hover:bg-red-50 hover:text-red-700 dark:hover:bg-red-950/40 dark:hover:text-red-300")}>
            <Trash2 className="h-4 w-4" aria-hidden />
          </button>
        </div>
      </div>

      <div className="px-4 sm:px-5">
        {asksDelete && <DeleteQuestion onDelete={onDelete} onKeep={() => onAskDelete(false)} />}
        {(topic.upcoming ?? []).length > 0 && <StehtAn plain punkte={topic.upcoming ?? []} />}
      </div>

      {matters.length > 0 ? (
        <ul className="mt-3 border-t border-border/70">
          {matters.slice(0, Math.max(SHOWN, lastNew)).map((m) => (
            <li key={m.id} className="border-b border-border/70"><MatterRow matter={m} onSeen={onSeen} /></li>
          ))}
        </ul>
      ) : <div className="pb-3"><NoHits topic={topic} /></div>}

      {topic.decision_count > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-x-4 px-4 sm:px-5">
          <Link href={`/council?tab=decisions&cat=all&topic=${topic.id}`} onClick={onAllSeen}
            className="inline-flex min-h-11 items-center text-sm font-medium text-primary hover:underline">
            Alle {total} Beschlüsse
          </Link>
          <span className="text-xs tabular-nums text-muted-foreground">{topic.hits_6m ?? 0} in 6 Monaten</span>
        </div>
      )}
      {matters.length === 0 && topic.decision_count === 0 && topic.matched && (
        <p className="pb-4 text-center text-xs text-muted-foreground">{topicBalance(topic)}</p>
      )}
    </article>
  );
}

function MatterRow({ matter, onSeen }: { matter: Matter; onSeen: (decisionId: number) => void }) {
  const isNew = matter.new_ids.length > 0;
  return (
    <Link href={decisionHref(matter.id)} onClick={() => matter.new_ids.forEach(onSeen)}
      className="group grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 gap-y-1 px-4 py-2.5 transition-colors hover:bg-muted/50 sm:px-5">
      <span lang="de" className={cn("col-span-2 line-clamp-2 text-pretty text-sm leading-snug text-foreground [overflow-wrap:anywhere] group-hover:text-primary @md:col-span-1", isNew ? "font-semibold" : "font-medium")}>
        {isNew && <span role="img" aria-label="neu" className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-signal align-middle" />}
        {matter.title.trim() || "Beschluss ohne Titel"}
      </span>
      <span className="text-xs tabular-nums text-muted-foreground @md:col-start-1 @md:row-start-2">
        {formatDate(matter.session_date)} · {aufzaehlung(matter.committees.map(shortCommittee))}
      </span>
      <span className="justify-self-end @md:col-start-2 @md:row-start-1">
        <OutcomeDot outcome={matter.outcome ?? null} />
      </span>
    </Link>
  );
}
