"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Card, ChartSkeleton, EmptyState, Segmented } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { darfWerkzeuge } from "@/lib/rechte";
import { useFetch } from "@/lib/use-fetch";
import type { ApiAntwort } from "@/lib/vertrag";
import { Disputes } from "./disputes";
import { FactionList } from "./faction-list";
import { Amendments, PreviousTerm } from "./previous-term";
import { SeatArc } from "./seat-arc";

export type Overview = ApiAntwort<"/council/factions">;

/** Analyse → Parteien: who sits in the council, who moved what, where the
 *  programmes disagree. Everything counted comes from `app/faction_overview.py`. */
export function PartiesView() {
  const { user } = useAuth();
  const { data, loading } = useFetch<Overview>("/council/factions");
  const [term, setTerm] = useState<"now" | "previous">("now");
  const [active, setActive] = useState<string[] | null>(null);
  if (loading) return <div className="py-4"><ChartSkeleton bars={8} /></div>;
  if (!data || data.factions.length === 0) {
    return <EmptyState mascot="sleep" title="Noch keine Fraktionen" hint="Die Besetzung des Rats ist noch nicht abgerufen." />;
  }
  // The shared row of those without a faction stands for several blocks of the arc.
  const named = new Set(data.factions.filter((f) => !f.independent).map((f) => f.key));
  const alone = data.seats.filter((s) => !named.has(s.key)).map((s) => s.key);
  return (
    <div className="space-y-4 @container">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-bold tracking-tight text-foreground">Parteien</h2>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {term === "now"
              ? `${data.faction_count} Fraktionen und Gruppen, ${data.votes} Stimmen, Mehrheit ab ${data.majority}.`
              : "Wer in der vorigen Wahlperiode was beantragt hat."}
          </p>
        </div>
        <Segmented value={term} onChange={setTerm} options={[
          { value: "now", label: "Neuer Rat" },
          { value: "previous", label: `${data.previous.from_year}–${data.previous.to_year}` },
        ]} />
      </div>
      {term === "now" ? (
        <>
          <Card className="grid items-center gap-x-8 gap-y-4 p-4 sm:p-5 @2xl:grid-cols-[270px_minmax(0,1fr)]">
            <SeatArc seats={data.seats} votes={data.votes} active={active} />
            <div className="max-w-prose">
              <h3 className="font-display text-base font-semibold text-foreground">Was gerade von wem kommt</h3>
              {data.summary && <p className="mt-1 text-sm leading-relaxed text-foreground">{data.summary}</p>}
              {darfWerkzeuge(user) && (
                <Link href="/werkzeuge/mehrheiten" className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
                  Mehrheiten durchrechnen<ArrowRight className="h-3.5 w-3.5" aria-hidden />
                </Link>
              )}
            </div>
          </Card>
          <FactionList factions={data.factions} onPoint={(f) => setActive(f && (f.independent ? alone : [f.key]))} />
          <div className="grid gap-4 @4xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
            <Disputes disputes={data.disputes} />
            <Amendments previous={data.previous} />
          </div>
        </>
      ) : (
        <>
          <PreviousTerm previous={data.previous} />
          <Amendments previous={data.previous} />
        </>
      )}
    </div>
  );
}
