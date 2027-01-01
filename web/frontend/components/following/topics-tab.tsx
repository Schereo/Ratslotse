"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { NOTICE, ReportsOff } from "@/components/bescheid/notify-choice";
import { findTopic } from "@/components/bescheid/state";
import { GrosseThemen } from "@/components/grosse-themen";
import { TopicFormCard, useTopicForm } from "@/components/topic-form";
import { TopicSheet } from "@/components/topic-sheet";
import { Button, CardListSkeleton, EmptyState, ErrorState, toast } from "@/components/ui";
import type { Topic } from "@/lib/types";
import { useTopicList } from "@/lib/use-topic-list";
import { TopicCard } from "./topic-card";

/** "Themen" in "Was du verfolgst": one's own first, then what others follow. */
export function TopicsTab() {
  const qc = useQueryClient();
  const router = useRouter();
  const params = useSearchParams();
  const [editing, setEditing] = useState<Topic | null>(null);
  const form = useTopicForm();
  const { topicsQuery, suggestionsQuery, deleteMutation, loeschFrage, setLoeschFrage, gelesenMelden, alleGelesen } = useTopicList();
  const openForm = () => { form.setFormOffen(true); form.focusName(); };

  /* `?neu=` opens the form, with a name in it when there is one: the button in
     the head, the question without an answer. Taken out of the address at
     once, so that the button works a second time. */
  const wanted = params.get("neu");
  useEffect(() => {
    if (wanted === null) return;
    if (wanted) form.setName((prev) => prev || wanted);
    openForm();
    const url = new URL(window.location.href);
    url.searchParams.delete("neu");
    window.history.replaceState(null, "", url.pathname + url.search + url.hash);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the address is the event
  }, [wanted]);

  /* Mails and the app know this address for what has a tab of its own now:
     agendas until 28.08.2026, followed matters until 4.0.0. */
  const show = params.get("zeig");
  useEffect(() => {
    if (show === "abos") router.replace("/abos");
    else if (show === "vorgaenge" || window.location.hash === "#vorgaenge") router.replace("/topics/vorgaenge");
  }, [show, router]);

  if (topicsQuery.isPending) return <CardListSkeleton rows={3} />;
  if (topicsQuery.isError) {
    return (
      <ErrorState title="Themen konnten nicht geladen werden"
        onRetry={() => void topicsQuery.refetch()} busy={topicsQuery.isFetching} />
    );
  }
  const topics = Array.isArray(topicsQuery.data) ? topicsQuery.data : [];
  const suggestions = (suggestionsQuery.data ?? []).filter((s) => !findTopic(topics, [s.name]));

  return (
    <div className="@container">
      {topics.length > 0 && <ReportsOff kind="topic" className={NOTICE} />}
      {form.formOffen && <TopicFormCard form={form} className="mb-4 max-w-3xl" />}

      {topics.length === 0 ? (
        !form.formOffen && (
          <EmptyState mascot="wave" title="Noch keine Themen"
            hint="Lege ein Thema an — du bekommst Bescheid, sobald der Rat etwas dazu beschließt."
            action={<Button size="sm" onClick={openForm}><Plus className="h-4 w-4" /> Erstes Thema anlegen</Button>} />
        )
      ) : (
        <div className="grid grid-cols-1 items-start gap-4 @3xl:grid-cols-2 @[100rem]:grid-cols-3">
          {topics.map((t, i) => (
            <TopicCard key={t.id} topic={t} rank={i}
              onEdit={() => setEditing(t)}
              onDelete={() => deleteMutation.mutate(t.id)}
              asksDelete={loeschFrage === t.id}
              onAskDelete={(open) => setLoeschFrage(open ? t.id : null)}
              onAllSeen={() => alleGelesen(t)}
              onSeen={(decisionId) => gelesenMelden(t.id, decisionId)} />
          ))}
          {topics.length % 2 === 1 && (
            // Two columns with an odd number of cards: the free place offers the next one.
            <button type="button" onClick={openForm}
              className="hidden min-h-48 flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-border text-sm font-medium text-muted-foreground transition-colors hover:border-primary/45 hover:text-primary @3xl:flex @[100rem]:hidden">
              <Plus className="h-5 w-5" aria-hidden /> Neues Thema
            </button>
          )}
        </div>
      )}

      {suggestions.length > 0 && (
        <section aria-labelledby="often" className="mt-8">
          <h3 id="often" className="font-display text-base font-semibold text-foreground">
            Oft im Rat <span className="font-sans text-meta font-normal text-muted-foreground">im letzten Jahr</span>
          </h3>
          <ul className="mt-2.5 flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <li key={s.name} className="max-w-full">
                <button type="button" title={s.description} disabled={form.addMutation.isPending}
                  onClick={() => form.addMutation.mutate({ name: s.name, description: s.description })}
                  className="inline-flex min-h-11 max-w-full items-center gap-1.5 rounded-full border border-primary/30 bg-primary/5 px-3.5 py-1.5 text-left text-meta font-medium text-primary transition-[color,background-color,transform] duration-150 ease-out-strong hover:bg-primary/10 active:scale-[0.97] disabled:opacity-50 sm:min-h-9">
                  <Plus className="h-3.5 w-3.5 flex-none" aria-hidden />
                  <span className="min-w-0">{s.name}</span>
                  <span className="flex-none text-xs font-normal text-muted-foreground">{s.n}×</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <GrosseThemen className="mt-8" />

      {editing && (
        <TopicSheet topic={editing} nameEditable onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            toast.success("Thema aktualisiert.");
            qc.invalidateQueries({ queryKey: ["topics"] });
          }} />
      )}
    </div>
  );
}
