"use client";

/**
 * "Deine Gremien" on `/werkzeuge`: the committees one sits in, the next
 * session first, each with the way to its page and into the majority
 * calculator set to it. The council member an account belongs to is known by
 * name or set by an admin (`app/own_committees.py`); whoever is not
 * recognised chooses here, and faction staff choose whom they work for.
 */
import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, ChevronDown, ClipboardList, Gavel } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { datumMitTag } from "@/components/archiv";
import { CommitteePicture } from "@/components/committee-picture";
import { Card, ErrorState, Select, Skeleton, toast } from "@/components/ui";
import { api } from "@/lib/api";
import { shortCommittee } from "@/lib/committees";
import { useFeature } from "@/lib/features";
import { archivHref, preparationHref } from "@/lib/routes";
import { cn } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";
import { calculatorHref } from "@/lib/werkzeuge";

type ToolCommittees = ApiAntwort<"/tools/committees">;
type Committee = ToolCommittees["committees"][number];

const KEY = ["tool-committees"];
/** The preparation page (`preparation.tsx`) shows the sessions of the same person. */
export const PREPARATION_KEY = ["session-preparation"];

export function useToolCommittees() {
  return useQuery({
    queryKey: KEY,
    queryFn: () => api.get<ToolCommittees>("/tools/committees"),
    staleTime: 5 * 60 * 1000,
  });
}

export function OwnCommittees() {
  const { data, isPending, isError, refetch, isFetching } = useToolCommittees();
  const [open, setOpen] = useState(false);
  if (isPending) return <Skeleton className="h-40 rounded-xl" />;
  if (isError || !data) return <ErrorState onRetry={() => void refetch()} busy={isFetching} />;
  // The seats are fetched once a week; before the first time there is nothing to choose.
  if (!data.people.length) return null;

  const own = data.committees.filter((c) => c.own);
  const others = data.committees.filter((c) => !c.own);
  return (
    <section aria-labelledby="deine-gremien" className="@container">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div>
          <h2 id="deine-gremien" className="font-display text-lg font-bold text-foreground">Deine Gremien</h2>
          {!data.person && (
            <p className="mt-0.5 text-sm text-muted-foreground">
              Wähle dich aus oder das Ratsmitglied, für das du arbeitest.
            </p>
          )}
        </div>
        <PersonSelect person={data.person} people={data.people} />
      </div>
      {own.length > 0 && (
        <ul className="mt-3 grid gap-2.5 @3xl:grid-cols-2">
          {own.map((c) => <OwnCommittee key={c.key} c={c} />)}
        </ul>
      )}
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
        className="mt-1.5 inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary hover:underline">
        {own.length ? `${others.length} weitere Gremien` : `Alle ${others.length} Gremien`}
        <ChevronDown aria-hidden className={cn("h-4 w-4 transition-transform", open && "rotate-180")} />
      </button>
      <Aufklapp offen={open}>
        <Card className="px-4 py-1.5">
          <ul className="grid gap-x-10 @3xl:grid-cols-2">
            {others.map((c) => (
              <li key={c.key} className="flex min-h-11 items-center justify-between gap-4 border-b border-border/60 last:border-0 @3xl:[&:nth-last-child(2):nth-child(odd)]:border-0">
                <CommitteeName c={c} className="text-sm" />
                <CalculatorLink c={c} short />
              </li>
            ))}
          </ul>
        </Card>
      </Aufklapp>
    </section>
  );
}

/** Preselected where the account is linked, changed here as well. */
export function PersonSelect({ person, people }: { person: string | null; people: ToolCommittees["people"] }) {
  const client = useQueryClient();
  const choose = useMutation({
    mutationFn: (slug: string | null) => api.put<ToolCommittees>("/tools/person", { slug }),
    onSuccess: async (next) => {
      client.setQueryData(KEY, next);
      await client.invalidateQueries({ queryKey: PREPARATION_KEY });
    },
    onError: () => toast.error("Das hat nicht geklappt. Versuch es noch einmal."),
  });
  return (
    <CouncilPersonSelect
      className="h-11 w-full sm:w-72"
      people={people}
      value={choose.isPending ? choose.variables : person}
      empty={person ? "Keine Auswahl" : "Ratsmitglied wählen"}
      disabled={choose.isPending}
      onChange={(slug) => choose.mutate(slug)}
    />
  );
}

/** The council by faction — here and in the admin panel. */
export function CouncilPersonSelect({ people, value, empty, disabled, onChange, className }: {
  people: ToolCommittees["people"]; value: string | null; empty: string; disabled?: boolean;
  onChange: (slug: string | null) => void; className?: string;
}) {
  return (
    <Select aria-label="Ratsmitglied" className={className} value={value ?? ""} disabled={disabled}
      onChange={(e) => onChange(e.target.value || null)}>
      <option value="">{empty}</option>
      {people.map((g) => (
        <optgroup key={g.name} label={g.name}>
          {g.members.map((p) => <option key={p.slug} value={p.slug}>{p.name}</option>)}
        </optgroup>
      ))}
    </Select>
  );
}

function OwnCommittee({ c }: { c: Committee }) {
  const next = c.next_session;
  const preparation = useFeature("eigene-sitzungen");
  const role = c.office === "chair" ? "Vorsitz" : c.office === "deputy" ? "stellv. Vorsitz" : null;
  return (
    <li className="flex items-start gap-3.5 rounded-xl border border-border bg-card p-3 pb-1.5">
      <CommitteePicture committee={c.name} active={false} className="h-14 w-14" />
      <div className="min-w-0 flex-1">
        <h3 className="flex flex-wrap items-center gap-x-2.5">
          <CommitteeName c={c} className="text-quelle font-medium" />
          {role && (
            <span className="inline-flex items-center gap-1 whitespace-nowrap text-xs font-medium text-signal-ink">
              <Gavel aria-hidden className="h-3 w-3 shrink-0" />{role}
            </span>
          )}
          {!c.voting && <span className="text-xs text-muted-foreground">beratend</span>}
        </h3>
        {next && (
          <p className="mt-0.5 text-meta tabular-nums text-muted-foreground">
            Nächste Sitzung{" "}
            <span className="whitespace-nowrap">{datumMitTag(next.session_date)}{next.session_time && `, ${next.session_time} Uhr`}</span>
          </p>
        )}
        <div className="flex flex-wrap gap-x-5">
          {/* A session without a number is only a date — its agenda is not out yet. */}
          {preparation && next?.ksinr != null && (
            <Link href={preparationHref(next.ksinr)} prefetch={false} aria-label={`Sitzung vorbereiten, ${c.name}`}
              className="inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary hover:underline">
              <ClipboardList aria-hidden className="h-4 w-4" /> Vorbereiten
            </Link>
          )}
          <CalculatorLink c={c} />
        </div>
      </div>
    </li>
  );
}

function CommitteeName({ c, className }: { c: Committee; className?: string }) {
  return (
    <Link href={archivHref({ gremium: c.name })} prefetch={false} title={c.name}
      className={cn("hyphens-auto py-1 text-foreground underline-offset-4 [overflow-wrap:anywhere] hover:text-primary hover:underline", className)}>
      {shortCommittee(c.name)}
    </Link>
  );
}

function CalculatorLink({ c, short }: { c: Committee; short?: boolean }) {
  return (
    <Link href={calculatorHref(c.key)} prefetch={false}
      aria-label={short
        ? `Mehrheit ab ${c.majority} von ${c.votes} Stimmen, ${c.name}: zum Mehrheitsrechner`
        : `Mehrheiten rechnen ab ${c.majority} von ${c.votes} Stimmen, ${c.name}`}
      className="group inline-flex min-h-11 shrink-0 items-center gap-1.5 text-sm font-medium text-primary">
      {short
        ? <span className="whitespace-nowrap tabular-nums group-hover:underline"><span className="hidden @xs:inline">Mehrheit </span>ab {c.majority} von {c.votes}</span>
        : (
          <>
            <span className="whitespace-nowrap group-hover:underline">Mehrheiten rechnen</span>
            <span className="hidden whitespace-nowrap font-normal tabular-nums text-muted-foreground @md:inline">ab {c.majority} von {c.votes} Stimmen</span>
          </>
        )}
      <ArrowRight aria-hidden className="h-4 w-4 transition-transform duration-fluss group-hover:translate-x-0.5" />
    </Link>
  );
}
