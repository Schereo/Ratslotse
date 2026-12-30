"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { FACTIONS_URL } from "@/lib/analysis-urls";
import { AbrufFehler } from "@/components/abruf-fehler";
import { Card, EmptyState, Segmented } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { darfWerkzeuge } from "@/lib/rechte";
import { useFetch } from "@/lib/use-fetch";
import type { ApiAntwort } from "@/lib/vertrag";
import { Disputes } from "./disputes";
import { FactionList } from "./faction-list";
import { PAGE, PageHead, PAIR, STAGE, StageTitle } from "./frame";
import { MotionResults } from "./motion-results";
import { Amendments, PreviousTerm } from "./previous-term";
import { SeatArc } from "./seat-arc";
import { PartiesSkeleton } from "./skeleton";

export type Overview = ApiAntwort<"/council/factions">;

/** Analyse → Parteien: who sits in the council, who moved what, where the
 *  programmes disagree. Everything counted comes from `app/faction_overview.py`. */
export function PartiesView() {
  const { user } = useAuth();
  const { data, loading, error, refetch } = useFetch<Overview>(FACTIONS_URL, { shared: true });
  // In the address, so that coming back from a motion finds the same term.
  const address = useSearchParams();
  const [term, setShown] = useState<"now" | "previous">(address.get("zeit") === "vorher" ? "previous" : "now");
  const setTerm = (next: "now" | "previous") => {
    setShown(next);
    const here = new URL(window.location.href);
    if (next === "previous") here.searchParams.set("zeit", "vorher"); else here.searchParams.delete("zeit");
    window.history.replaceState(null, "", here);
  };
  const [active, setActive] = useState<string | null>(null);
  if (loading) return <PartiesSkeleton />;
  if (!data) return <AbrufFehler error={error} onRetry={refetch} was="Diese Übersicht" />;
  if (data.factions.length === 0) {
    return <EmptyState mascot="sleep" title="Noch keine Fraktionen" hint="Die Besetzung des Rats ist noch nicht abgerufen." />;
  }
  return (
    <div className={PAGE}>
      <PageHead line={term === "now"
        ? `${data.faction_count} Fraktionen und Gruppen, ${data.votes} Stimmen, Mehrheit ab ${data.majority}.`
        : "Wer in der vorigen Wahlperiode was beantragt hat."}>
        <Segmented value={term} onChange={setTerm} options={[
          { value: "now", label: "Neuer Rat" },
          { value: "previous", label: `${data.previous.from_year}–${data.previous.to_year}` },
        ]} />
      </PageHead>
      {term === "now" ? (
        <>
          <Card className={STAGE}>
            <SeatArc seats={data.seats} votes={data.votes} active={active} />
            <div className="max-w-prose">
              <StageTitle />
              {data.summary && <p className="mt-1 text-sm leading-relaxed text-foreground">{data.summary}</p>}
              {darfWerkzeuge(user) && (
                <Link href="/werkzeuge/mehrheiten" className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
                  Mehrheiten durchrechnen<ArrowRight className="h-3.5 w-3.5" aria-hidden />
                </Link>
              )}
            </div>
          </Card>
          <FactionList factions={data.factions} onPoint={setActive} />
          <div className={PAIR}>
            <Disputes disputes={data.disputes} />
            <Amendments previous={data.previous} />
          </div>
        </>
      ) : (
        <>
          <PreviousTerm previous={data.previous} />
          <div className={PAIR}>
            <MotionResults previous={data.previous} />
            <Amendments previous={data.previous} />
          </div>
        </>
      )}
    </div>
  );
}
