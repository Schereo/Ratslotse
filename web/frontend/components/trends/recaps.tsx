"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronDown, Plus } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { POLICY_FIELD_LABELS } from "@/components/decision-ui";
import { KiStern } from "@/components/ki-stern";
import { Card } from "@/components/ui";
import type { FieldRecap } from "@/lib/types";
import { useFetch } from "@/lib/use-fetch";
import { cn } from "@/lib/utils";
import { FieldIcon } from "./field-icon";

const FIRST = 4;
const BULLET = /^[-–•]\s+/;

/** A recap is one lead line and "- " points below it. */
function parse(summary: string): { lead: string; points: string[] } {
  const lines = summary.split("\n").map((l) => l.trim()).filter(Boolean);
  return {
    lead: lines.filter((l) => !BULLET.test(l)).join(" "),
    points: lines.filter((l) => BULLET.test(l)).map((l) => l.replace(BULLET, "")),
  };
}

/** The subject of a point as a name to follow — or nothing.
 *
 *  Points are sentences ("Der Oldenburger Wärmeplan wurde verabschiedet …").
 *  Only the noun phrase between article and verb will do, and only when it is
 *  short: a topic called "Mehrere Berichte zu Baumfällungen (u.a." would be
 *  worse than none. */
const SUBJECT = /^(?:Der|Die|Das|Ein|Eine|Dem|Den|Des)\s+(.+?)\s+(?:wurde|wurden|wird|werden|ist|sind|soll|sollen|hat|haben|bleibt|erhält|bekommt|geht)\b/u;
function subjectOf(point: string): string | null {
  const name = SUBJECT.exec(point)?.[1].replace(/[,:;(].*$/u, "").trim();
  if (!name || name.length < 6 || name.length > 60 || name.split(/\s+/).length > 5) return null;
  return /^[A-ZÄÖÜ]/u.test(name) ? name : null;
}

function Recap({ r, open, onToggle }: { r: FieldRecap; open: boolean; onToggle: () => void }) {
  const { lead, points } = parse(r.summary);
  const query = new URLSearchParams({ tab: "decisions", field: r.policy_field, cat: "all" });
  if (r.period_from) query.set("date_from", r.period_from);
  if (r.period_to) query.set("date_to", r.period_to);
  return (
    <li>
      <button type="button" aria-expanded={open} onClick={onToggle}
        className="group grid w-full grid-cols-[minmax(0,1fr)_1rem] items-center gap-x-4 gap-y-0.5 py-3 text-left text-sm @2xl:grid-cols-[13rem_minmax(0,1fr)_1rem]">
        <span className="flex items-center gap-3 font-semibold text-foreground group-hover:text-primary">
          <FieldIcon field={r.policy_field} />{POLICY_FIELD_LABELS[r.policy_field] ?? r.field_label}
        </span>
        <span className={cn("col-span-2 row-start-2 pl-10 leading-snug text-muted-foreground @2xl:col-span-1 @2xl:row-start-auto @2xl:pl-0", !open && "line-clamp-2")}>{lead}</span>
        <ChevronDown aria-hidden className={cn("col-start-2 row-start-1 h-4 w-4 text-muted-foreground transition-transform duration-fluss @2xl:col-start-3", open && "rotate-180")} />
      </button>
      <Aufklapp offen={open}>
        <div className="pb-4 pl-10 @2xl:pl-56">
          <ul className="space-y-2 text-sm leading-relaxed text-foreground">
            {points.map((p) => {
              const subject = subjectOf(p);
              return (
                <li key={p} className="flex gap-2.5">
                  <span aria-hidden className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />
                  <span>
                    {p}
                    {subject && (
                      <Link href={`/topics?neu=${encodeURIComponent(subject)}`} aria-label={`Thema „${subject}“ folgen`}
                        className="ml-2 inline-flex items-center gap-0.5 whitespace-nowrap font-medium text-primary hover:underline">
                        <Plus className="h-3.5 w-3.5" aria-hidden />folgen
                      </Link>
                    )}
                  </span>
                </li>
              );
            })}
          </ul>
          <Link href={`/council?${query}`} prefetch={false} className="mt-3 inline-block text-sm font-medium text-primary hover:underline">
            {r.n_decisions === 1 ? "Der Beschluss dahinter" : `Die ${r.n_decisions} Beschlüsse dahinter`}
          </Link>
        </div>
      </Aufklapp>
    </li>
  );
}

/** The recent decisions of each policy field in a few sentences. Written by a
 *  language model once a week — the only part of the page that is. */
export function Recaps() {
  const { data } = useFetch<{ recaps: FieldRecap[] }>("/council/field-recaps", { quiet: true });
  const [open, setOpen] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const recaps = data?.recaps ?? [];
  if (recaps.length === 0) return null;
  const shown = all ? recaps : recaps.slice(0, FIRST);
  return (
    <Card className="px-4 pb-1.5 pt-4 sm:px-6 sm:pt-6">
      <h3 className="flex items-center gap-1.5 font-display text-base font-semibold text-foreground">
        Zuletzt beschlossen, je Themenfeld <KiStern />
      </h3>
      <ul className="mt-2 divide-y divide-border/60">
        {shown.map((r) => (
          <Recap key={r.policy_field} r={r} open={open === r.policy_field}
            onToggle={() => setOpen(open === r.policy_field ? null : r.policy_field)} />
        ))}
      </ul>
      {shown.length < recaps.length && (
        <div className="border-t border-border/60">
          <button type="button" onClick={() => setAll(true)} className="py-3 text-sm font-medium text-primary hover:underline">
            Alle {recaps.length} Themenfelder
          </button>
        </div>
      )}
    </Card>
  );
}
