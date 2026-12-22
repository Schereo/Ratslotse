"use client";

/* Who has the floor, and the way to correct it. The recorder reads the speaker
   from the words of the chair; a name nobody caught or a misheard one is set
   here. The panel opens in place, the list is the recorder's own directory. */

import { useId, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Pencil, Search, X } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { Speaker } from "@/components/fact-check/claim";
import { ErrorState, Input, Spinner, toast } from "@/components/ui";
import { api } from "@/lib/api";
import {
  FLOOR_TEXT, clock, matchPeople,
  type FactCheckFloor, type FactCheckPerson, type FactCheckSpeakers, type FactCheckView,
} from "@/lib/fact-check";
import { cn } from "@/lib/utils";

type Pick = { kind: FactCheckFloor["kind"]; person: FactCheckPerson | null };

export function Floor({ ksinr, floor }: { ksinr: number; floor: FactCheckFloor }) {
  const [open, setOpen] = useState(false);
  const panel = useId();
  const qc = useQueryClient();
  const key = ["fact-check", "session", ksinr];
  const set = useMutation({
    mutationFn: ({ kind, person }: Pick) =>
      api.post<FactCheckFloor>(`/admin/fact-check/${ksinr}/speaker`, { kind, name: person?.name ?? null }),
    onMutate: async ({ kind, person }) => {
      setOpen(false);
      await qc.cancelQueries({ queryKey: key });
      const before = qc.getQueryData<FactCheckView>(key);
      const now: FactCheckFloor = {
        kind, speaker: person?.name ?? null, party: person?.party ?? null, since: new Date().toISOString(), by_hand: true,
      };
      qc.setQueryData<FactCheckView>(key, (old) => old && { ...old, floor: now });
      return { before };
    },
    onError: (_error, _pick, context) => {
      qc.setQueryData(key, context?.before);
      toast.error("Die Änderung wurde nicht gespeichert.");
    },
    onSettled: () => void qc.invalidateQueries({ queryKey: ["fact-check"], refetchType: "active" }),
  });

  return (
    <div className="mt-2">
      <div className="flex items-center justify-between gap-3 sm:justify-start">
        <p className="min-w-0 text-sm" aria-live="polite">
          {floor.kind === "member"
            ? <Speaker name={floor.speaker} party={floor.party} />
            : <span className="font-semibold text-foreground">{FLOOR_TEXT[floor.kind]}</span>}
          <span className="block text-meta text-muted-foreground sm:ml-2 sm:inline">seit {clock(floor.since)}{floor.by_hand && ", von Hand"}</span>
        </p>
        <button type="button" aria-expanded={open} aria-controls={panel} onClick={() => setOpen(!open)}
          className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-lg px-2 text-sm font-medium text-primary transition-colors duration-tipp hover:bg-primary/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:min-h-9">
          {open ? <X className="h-3.5 w-3.5" aria-hidden /> : <Pencil className="h-3.5 w-3.5" aria-hidden />}
          {open ? "Schließen" : "Ändern"}
        </button>
      </div>
      <div id={panel}>
        <Aufklapp offen={open}>
          <Picker ksinr={ksinr} floor={floor} onPick={(pick) => set.mutate(pick)} />
        </Aufklapp>
      </div>
    </div>
  );
}

const CHIP = "inline-flex min-h-11 items-center gap-1.5 rounded-full border border-border bg-card px-3.5 dark:border-white/15 text-sm font-medium text-foreground transition-colors duration-tipp hover:bg-muted active:scale-[0.97] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:min-h-9";

function Picker({ ksinr, floor, onPick }: { ksinr: number; floor: FactCheckFloor; onPick: (pick: Pick) => void }) {
  const [query, setQuery] = useState("");
  const { data, isError, refetch, isFetching } = useQuery({
    queryKey: ["fact-check", "speakers", ksinr],
    queryFn: () => api.get<FactCheckSpeakers>(`/admin/fact-check/${ksinr}/speakers`),
    staleTime: 0,
  });
  if (isError && !data) return <ErrorState title="Die Namen konnten nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />;
  if (!data) return <Spinner />;
  const found = matchPeople(data.people, query);
  const pick = (person: FactCheckPerson) => onPick({ kind: "member", person });
  return (
    <div className="mt-2 rounded-xl border border-border bg-card p-3 sm:p-4">
      <p className="font-display text-base font-semibold text-foreground">Wer spricht gerade?</p>
      <div className="mt-2.5 flex flex-wrap gap-2" role="group" aria-label="Vorschläge">
        {data.suggested.map((p) => (
          <button key={p.name} type="button" onClick={() => pick(p)} className={CHIP}>
            {/* The dot is enough to look at; the faction is still read out. */}
            <Speaker name={p.name} party={p.party} className="[&_.font-semibold]:font-medium [&_.text-muted-foreground]:sr-only" />
          </button>
        ))}
        {(["chair", "guest", "unknown"] as const).filter((kind) => kind !== floor.kind).map((kind) => (
          <button key={kind} type="button" onClick={() => onPick({ kind, person: null })} className={cn(CHIP, "text-muted-foreground")}>
            {FLOOR_TEXT[kind]}
          </button>
        ))}
      </div>
      <form className="relative mt-3" role="search" onSubmit={(e) => { e.preventDefault(); if (query.trim() && found[0]) pick(found[0]); }}>
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
        <Input type="search" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Name suchen"
          placeholder="Name oder Fraktion" autoComplete="off" className="pl-9" enterKeyHint="done" />
      </form>
      <ul className="mt-2 grid max-h-64 grid-cols-1 overflow-y-auto overscroll-contain @xl:grid-cols-2 @4xl:grid-cols-3">
        {found.map((p) => {
          const current = floor.kind === "member" && floor.speaker === p.name;
          return (
            <li key={p.name}>
              <button type="button" aria-pressed={current} onClick={() => pick(p)}
                className="flex min-h-11 w-full items-center justify-between gap-2 rounded-lg px-2 text-left text-sm transition-colors duration-tipp hover:bg-primary/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring">
                <Speaker name={p.name} party={p.party} />
                {current && <Check className="h-4 w-4 shrink-0 text-primary" aria-hidden />}
              </button>
            </li>
          );
        })}
        {!found.length && <li className="px-2 py-3 text-sm text-muted-foreground">Niemand mit diesem Namen.</li>}
      </ul>
    </div>
  );
}
