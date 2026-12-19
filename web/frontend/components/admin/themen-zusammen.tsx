"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import { themaHref } from "@/lib/routes";
import type { EntityAlias } from "@/lib/types";
import { Button, Card, ErrorState, Input, Spinner, formatDate, toast } from "@/components/ui";
import { cn } from "@/lib/utils";

/**
 * Merged topic duplicates: look them through and split one again if needed.
 * Merging is reversible — the raw observations stay, the topics are derived
 * from them anew.
 *
 * One line per merged name, grouped under its topic (12/2026). Before, every
 * topic was a card of its own and three counters stood above: 98 cards made a
 * page of 14,600 px for something that is looked at rarely. Splitting asks at
 * the line itself instead of in a dialog.
 */

const SEITE = 40;
const kopf = "font-mono text-xs uppercase tracking-wide text-muted-foreground";

export function EntityAliasTab() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [alle, setAlle] = useState(false);
  const [fragt, setFragt] = useState<string | null>(null);
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "entity-aliases"],
    queryFn: () => api.get<{ aliases: EntityAlias[] }>("/admin/entity-aliases"),
  });
  const undo = useMutation({
    mutationFn: (slug: string) => api.del(`/admin/entity-aliases/${encodeURIComponent(slug)}`),
    onSuccess: () => {
      toast.success("Getrennt. Das Thema hat wieder eine eigene Seite.");
      setFragt(null);
      qc.invalidateQueries({ queryKey: ["admin", "entity-aliases"] });
      qc.invalidateQueries({ queryKey: ["admin", "content"] });
    },
    onError: () => toast.error("Die Zusammenführung konnte nicht aufgehoben werden."),
  });

  if (isPending) return <Spinner />;
  if (isError) return <ErrorState title="Die Zusammenführungen konnten nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />;

  const aliases = data?.aliases ?? [];
  const vonHand = aliases.filter((a) => a.source === "manuell").length;
  const suche = q.trim().toLocaleLowerCase("de");
  const passt = (a: EntityAlias) => [a.alias_name, a.slug, a.canonical_name, a.canonical_slug]
    .some((t) => t?.toLocaleLowerCase("de").includes(suche));

  // Grouped by target topic: "four names for the pool operator" belong together.
  const gruppen = new Map<string, EntityAlias[]>();
  for (const a of aliases) gruppen.set(a.canonical_slug, [...(gruppen.get(a.canonical_slug) ?? []), a]);
  const sortiert = [...gruppen.entries()].sort((a, b) => b[1].length - a[1].length);
  const gefiltert = suche ? sortiert.filter(([, liste]) => liste.some(passt)) : sortiert;
  const sichtbar = alle || suche ? gefiltert : gefiltert.slice(0, SEITE);

  return (
    <div className="space-y-5 [overflow-wrap:anywhere]">
      <div>
        <p className={kopf}>
          {gruppen.size} Themen · {aliases.length} Namen{vonHand > 0 && ` · ${vonHand} von Hand`}
        </p>
        <h2 className="mt-1 font-display text-2xl font-bold tracking-tight">Zusammengeführte Themen</h2>
      </div>

      {aliases.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          Noch keine Zusammenführungen. <code className="rounded bg-muted px-1.5 py-0.5 text-xs">scripts/merge_entity_aliases.py</code> sucht
          Dubletten und legt sie hier ab.
        </p>
      ) : (
        <Card className="min-w-0 p-4">
          <label className="block max-w-md text-xs font-medium text-muted-foreground">
            Thema oder Name
            <Input className="mt-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Thema suchen…"
              aria-label="Zusammengeführte Themen durchsuchen" />
          </label>
          <p role="status" aria-live="polite" className="mt-3 text-xs text-muted-foreground">
            {gefiltert.length === gruppen.size ? `${gruppen.size} Themen` : `${gefiltert.length} von ${gruppen.size} Themen`}
          </p>
          <div className={cn("mt-2 hidden gap-x-6 border-b border-border pb-2 md:grid md:grid-cols-[minmax(0,17rem)_minmax(0,1fr)]", kopf)} aria-hidden>
            <span>Thema</span><span>Darin aufgegangen</span>
          </div>
          <ul aria-label="Zusammengeführte Themen">
            {sichtbar.map(([slug, liste]) => (
              <li key={slug} className="grid gap-x-6 gap-y-1 border-b border-border py-2.5 last:border-b-0 md:grid-cols-[minmax(0,17rem)_minmax(0,1fr)]">
                <p className="text-sm">
                  <a href={themaHref(slug)} className="font-semibold text-foreground hover:text-primary hover:underline">
                    {liste[0].canonical_name ?? slug}
                  </a>
                  {liste[0].canonical_n != null && (
                    <span className="block text-xs tabular-nums text-muted-foreground">{liste[0].canonical_n} Beschlüsse</span>
                  )}
                </p>
                <ul className="min-w-0 space-y-1.5">
                  {liste.map((a) => (
                    <li key={a.slug} className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1">
                      <p className="min-w-0 flex-1 text-sm leading-snug">
                        <span className="text-foreground">{a.alias_name ?? a.slug}</span>
                        <span className="block text-xs text-muted-foreground">
                          {a.source === "manuell" ? "von Hand" : "per KI"}
                          {/* created_at is a full timestamp; formatDate expects YYYY-MM-DD. */}
                          {a.created_at ? ` · ${formatDate(a.created_at.slice(0, 10))}` : ""}
                          {a.reason ? ` · ${a.reason}` : ""}
                        </span>
                      </p>
                      {fragt === a.slug ? (
                        <span className="flex flex-wrap items-center gap-2 text-sm">
                          <span className="text-muted-foreground">Wieder eigene Themenseite?</span>
                          <Button variant="danger" size="sm" disabled={undo.isPending} onClick={() => undo.mutate(a.slug)}>Trennen</Button>
                          <Button variant="ghost" size="sm" disabled={undo.isPending} onClick={() => setFragt(null)}>Abbrechen</Button>
                        </span>
                      ) : (
                        <Button variant="ghost" size="sm" onClick={() => setFragt(a.slug)}
                          aria-label={`${a.alias_name ?? a.slug} trennen`}>Trennen</Button>
                      )}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
          {!gefiltert.length && <p className="px-4 py-6 text-center text-sm text-muted-foreground">Kein Thema mit diesem Namen.</p>}
          {gefiltert.length > SEITE && !alle && !suche && (
            <div className="mt-2 text-right">
              <Button variant="ghost" size="sm" onClick={() => setAlle(true)}>Alle {gefiltert.length} anzeigen</Button>
            </div>
          )}
          <p className="mt-3 text-xs text-muted-foreground">Beim Trennen bleiben alle Beschlüsse erhalten.</p>
        </Card>
      )}
    </div>
  );
}
