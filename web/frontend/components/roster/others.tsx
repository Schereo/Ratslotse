"use client";

import { useState } from "react";
import Link from "next/link";
import { Search } from "lucide-react";
import { Input, Segmented } from "@/components/ui";
import { findPeople, KIND, type Hit, type Roster, type RosterOther } from "@/lib/roster";
import { personHref } from "@/lib/routes";

/** Rows at first; all 363 advisory members made the page 24,000 px long on a phone. */
const FIRST = 12;

const WHAT: Record<RosterOther["kind"], string> = {
  former: "Ratsmitglieder seit 2006, die heute keinen Sitz mehr haben.",
  advisory: "Verbände, Beiräte und Fachleute: Sie reden in Ausschüssen mit, gehören dem Rat aber nicht an.",
  administration: "Leitung der Stadtverwaltung, mit Amt laut Anwesenheitslisten.",
};

function People({ people, tagged }: { people: Hit[]; tagged?: boolean }) {
  const [all, setAll] = useState(false);
  const shown = all ? people : people.slice(0, FIRST);
  return (
    <>
      <ul className="mt-3 grid gap-x-8 @xl:grid-cols-2">
        {shown.map((p) => (
          <li key={p.slug} className="border-b border-border">
            <Link href={personHref(p.slug)} prefetch={false} className="group flex min-h-11 items-center justify-between gap-3 py-1.5">
              <span className="min-w-0">
                <span className="block text-sm font-medium leading-snug text-foreground group-hover:text-primary">{p.name}</span>
                {p.note && <span className="block text-xs leading-snug text-muted-foreground">{p.note}</span>}
              </span>
              {tagged && <span className="shrink-0 text-xs text-muted-foreground">{p.kind}</span>}
            </Link>
          </li>
        ))}
      </ul>
      {shown.length < people.length && (
        <button type="button" onClick={() => setAll(true)}
          className="mt-3 min-h-11 w-full rounded-[10px] border border-border bg-card text-sm font-medium transition-colors hover:bg-muted">
          Alle {people.length} anzeigen
        </button>
      )}
    </>
  );
}

/** Everybody else with a page, and the search through all of them. */
export function Others({ roster }: { roster: Roster }) {
  const kinds = (Object.keys(KIND) as RosterOther["kind"][]).filter((k) => roster.others.some((o) => o.kind === k));
  const [kind, setKind] = useState<RosterOther["kind"]>(kinds[0] ?? "former");
  const [q, setQ] = useState("");
  if (kinds.length === 0) return null;
  const hits = findPeople(roster, q);
  const people = roster.others.filter((o) => o.kind === kind).map((o) => ({ ...o, kind: KIND[o.kind] }));
  return (
    <section aria-labelledby="weitere-personen" className="pt-4 @container">
      <h2 id="weitere-personen" className="font-display text-lg font-bold text-foreground">Weitere Personen</h2>
      <div className="relative mt-3">
        <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <Input data-search className="pl-9" aria-label="Person suchen" placeholder="Name, Partei oder Verband" value={q}
          onChange={(e) => setQ(e.target.value)} />
      </div>
      {q.trim() ? (
        <div aria-live="polite">
          {hits.length > 0
            ? <People key={q} people={hits} tagged />
            : <p className="mt-4 text-sm text-muted-foreground">Zu „{q.trim()}“ habe ich niemanden gefunden.</p>}
        </div>
      ) : (
        <>
          <Segmented className="mt-3 w-full sm:w-fit" value={kind} onChange={setKind}
            options={kinds.map((k) => ({ value: k, label: KIND[k] }))} />
          <p className="mt-2 text-sm text-muted-foreground">{WHAT[kind]}</p>
          <People key={kind} people={people} />
        </>
      )}
    </section>
  );
}
