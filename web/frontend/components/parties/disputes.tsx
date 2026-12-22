"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronDown, ExternalLink } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { Card } from "@/components/ui";
import { useFeature } from "@/lib/features";
import { punktHref, sitzungHref } from "@/lib/routes";
import { reportUiEvent } from "@/lib/ui-events";
import { cn, formatDate } from "@/lib/utils";
import { PartyDot } from "./seat-arc";
import type { Overview } from "./view";

type Dispute = Overview["disputes"][number];

const STANCES = [["for", "dafür"], ["partly", "teils"], ["against", "dagegen"]] as const;
const FIRST = 3;

function Decision({ d }: { d: NonNullable<Dispute["decision"]> }) {
  const itemPage = useFeature("punkt-seite");
  return (
    <p className="mb-3 text-sm leading-relaxed text-muted-foreground">
      <Link href={itemPage ? punktHref(d.ksinr, d.item_number) : sitzungHref(d.ksinr, [d.item_number])} prefetch={false} className="text-primary hover:underline">
        Beschlossen am {formatDate(d.date)}
      </Link>: {d.text}
    </p>
  );
}

function Quotes({ d }: { d: Dispute }) {
  return (
    <div className="pb-4 pt-1">
      {d.decision && <Decision d={d.decision} />}
      <ul className="space-y-3">
        {d.positions.map((p) => {
          const where = p.page ? `Seite ${p.page}` : "zum Programm";
          return (
            <li key={p.key} className="text-sm leading-relaxed">
              <span className="mr-2 inline-flex items-center gap-1.5 font-semibold text-foreground">
                <PartyDot color={p.color} colorDark={p.color_dark} />{p.short}
              </span>
              <span className="text-foreground">„{p.quote}“</span>{" "}
              {p.url ? (
                <a href={p.url} target="_blank" rel="noopener noreferrer" aria-label={`Wahlprogramm ${p.short}, ${where}`}
                  className="inline-flex items-center gap-1 whitespace-nowrap text-meta text-primary hover:underline">
                  {where}<ExternalLink className="h-3 w-3" aria-hidden />
                </a>
              ) : <span className="text-meta text-muted-foreground">{where}</span>}
            </li>
          );
        })}
      </ul>
      {d.silent.length > 0 && (
        <p className="mt-3 text-meta text-muted-foreground">Keine klare Aussage gefunden: {d.silent.join(", ")}</p>
      )}
    </div>
  );
}

/** What the election programmes contradict each other on. Every position is
 *  backed by the literal passage; the questions are read by hand
 *  (`kommunalwahl/streitfragen.json`). No colours for or against. */
export function Disputes({ disputes }: { disputes: Dispute[] }) {
  const [all, setAll] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const toggle = (key: string) => {
    if (open !== key) reportUiEvent("programme_dispute_opened");
    setOpen(open === key ? null : key);
  };
  return (
    <Card className="p-4 sm:p-5">
      <h3 className="font-display text-base font-semibold text-foreground">Wo die Programme auseinandergehen</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">
        Aus den Wahlprogrammen 2026, beim BSW aus dem Rahmenprogramm für Niedersachsen. Zukunft Oldenburg hat kein gemeinsames Programm.
      </p>
      <ul className="mt-2 divide-y divide-border/60">
        {(all ? disputes : disputes.slice(0, FIRST)).map((d) => {
          const isOpen = open === d.key;
          return (
            <li key={d.key}>
              <button type="button" aria-expanded={isOpen} onClick={() => toggle(d.key)} className="group w-full py-3 text-left">
                <span className="flex items-start justify-between gap-3">
                  <span className="text-sm font-semibold text-foreground group-hover:text-primary">{d.question}</span>
                  <ChevronDown aria-hidden className={cn("mt-0.5 h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-fluss", isOpen && "rotate-180")} />
                </span>
                <span className="mt-2 grid grid-cols-3 gap-3">
                  {STANCES.map(([stance, word]) => {
                    const who = d.positions.filter((p) => p.stance === stance);
                    return (
                      <span key={stance} className="block">
                        <span className="block text-xs text-muted-foreground">{word}</span>
                        <span className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-sm text-foreground">
                          {who.length === 0 && <span className="text-muted-foreground">–</span>}
                          {who.map((p) => (
                            <span key={p.key} className="inline-flex items-center gap-1.5">
                              <PartyDot color={p.color} colorDark={p.color_dark} />{p.short}
                            </span>
                          ))}
                        </span>
                      </span>
                    );
                  })}
                </span>
              </button>
              <Aufklapp offen={isOpen}><Quotes d={d} /></Aufklapp>
            </li>
          );
        })}
      </ul>
      {!all && disputes.length > FIRST && (
        <button type="button" onClick={() => setAll(true)} className="mt-2 text-sm font-medium text-primary hover:underline">
          Alle {disputes.length} Streitfragen
        </button>
      )}
    </Card>
  );
}
