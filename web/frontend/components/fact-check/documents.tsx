"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ExternalLink } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { ErrorState, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { type FactCheckDocuments, type FactCheckItem } from "@/lib/fact-check";
import { cn } from "@/lib/utils";

type Doc = FactCheckItem["documents"][number];

function DocLink({ doc }: { doc: Doc }) {
  const pages = doc.pages ? <span className="shrink-0 font-mono text-xs text-muted-foreground">{doc.pages} S.</span> : null;
  return (
    <li className="flex min-h-7 items-baseline justify-between gap-3 text-sm">
      {doc.url
        ? <a href={doc.url} target="_blank" rel="noopener noreferrer" className="min-w-0 py-0.5 text-primary [overflow-wrap:anywhere] hover:underline">
          {doc.label}<ExternalLink className="ml-1 inline h-3 w-3 align-[-0.05em]" aria-hidden /></a>
        : <span className="min-w-0 [overflow-wrap:anywhere]">{doc.label}</span>}
      {pages}
    </li>
  );
}

function Item({ item, open, onToggle }: { item: FactCheckItem; open: boolean; onToggle: () => void }) {
  const own = item.documents.filter((d) => d.own);
  const related = item.documents.filter((d) => !d.own);
  return (
    <li className="border-b border-border/70 last:border-b-0">
      <button type="button" aria-expanded={open} onClick={onToggle}
        className="grid w-full grid-cols-[2.5rem_minmax(0,1fr)_auto_1rem] items-baseline gap-x-2 rounded-lg px-1 py-2.5 text-left transition-colors duration-tipp hover:bg-primary/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <span className="font-mono text-meta text-muted-foreground">{item.number}</span>
        <span className="text-sm leading-snug text-foreground">{item.title}</span>
        <span className="font-mono text-xs tabular-nums text-muted-foreground">{item.documents.length}</span>
        <ChevronDown className={cn("h-4 w-4 self-center text-muted-foreground transition-transform duration-fluss", open && "rotate-180")} aria-hidden />
      </button>
      {item.missing.length > 0 && (
        <p className="pb-2.5 pl-[3.25rem] pr-1 text-xs text-amber-800 dark:text-amber-300">
          {item.missing.length === 1 ? "1 Anlage ohne lesbaren Text" : `${item.missing.length} Anlagen ohne lesbaren Text`}
        </p>
      )}
      <Aufklapp offen={open}>
        <div className="space-y-3 pb-3 pl-[3.25rem] pr-1">
          {own.length > 0 && <ul>{own.map((d) => <DocLink key={d.document_id} doc={d} />)}</ul>}
          {related.length > 0 && (
            <div>
              <p className="text-xs font-medium text-muted-foreground">Aus benachbarten und früheren Vorlagen</p>
              <ul className="mt-1">{related.map((d) => <DocLink key={d.document_id} doc={d} />)}</ul>
            </div>
          )}
        </div>
      </Aufklapp>
    </li>
  );
}

/** What lies ready per agenda item. The running item stands first and is open. */
export function Documents({ ksinr, current }: { ksinr: number; current: string | null }) {
  const [picked, setPicked] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["fact-check", "documents", ksinr],
    queryFn: () => api.get<FactCheckDocuments>(`/admin/fact-check/${ksinr}/documents`),
    // Collecting the texts takes a few seconds on the server, and papers rarely change during the evening.
    staleTime: 10 * 60_000,
  });
  if (isPending) return <div className="space-y-2" aria-busy="true"><Skeleton className="h-10" /><Skeleton className="h-10" /><Skeleton className="h-10" /></div>;
  if (isError) return <ErrorState title="Die Unterlagen konnten nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />;
  if (!data.items.length) return <p className="text-sm text-muted-foreground">Noch keine Unterlagen. Sie kommen mit der Tagesordnung.</p>;

  const running = data.items.find((i) => i.number === current);
  const items = running ? [running, ...data.items.filter((i) => i !== running)] : data.items;
  const shown = all ? items : items.slice(0, 8);
  const open = picked ?? running?.number ?? null;
  return (
    <>
      <ul>
        {shown.map((i) => (
          <Item key={i.number} item={i} open={open === i.number} onToggle={() => setPicked(open === i.number ? "" : i.number)} />
        ))}
      </ul>
      {items.length > shown.length && (
        <button type="button" onClick={() => setAll(true)} className="mt-2 min-h-9 text-sm font-medium text-primary hover:underline">
          Alle {items.length} Punkte anzeigen
        </button>
      )}
    </>
  );
}
