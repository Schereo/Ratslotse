"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Plus } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { Topic } from "@/lib/types";
import { useTopicList } from "@/lib/use-topic-list";
import { Button, CardListSkeleton, EmptyState, ErrorState, PageHeader, toast } from "@/components/ui";
import { TopicFormCard, useTopicForm } from "@/components/topic-form";
import { TopicSheet } from "@/components/topic-sheet";
import { ThemenKarte } from "@/components/themen-karte";
import { FollowedVorgaenge } from "@/components/followed-vorgaenge";
import { MeldungenNachfrage } from "@/components/meldungen-nachfrage";

const HEADER_DESC = "Ratslotse prüft neue Sitzungen auf diese Themen und meldet dir Treffer.";

export function TopicsView() {
  const qc = useQueryClient();
  const router = useRouter();
  const sp = useSearchParams();

  const [editing, setEditing] = useState<Topic | null>(null);
  const form = useTopicForm();
  const { formOffen, setFormOffen, setName, focusName, addMutation } = form;
  const { topicsQuery, suggestionsQuery, deleteMutation, loeschFrage, setLoeschFrage, gelesenMelden, alleGelesen } = useTopicList();

  /* ?neu= aus der URL (KI-Frage ohne Treffer → „Als Thema anlegen"): Namen
     vorbefüllen UND das Formular aufklappen. */
  useEffect(() => {
    const neu = sp.get("neu");
    if (neu) {
      setName((prev) => prev || neu);
      setFormOffen(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* ?zeig=abos: Deep-Link aus Tagesordnungs-Mails, die vor dem 28.08.2026
     verschickt wurden — damals lag der Abo-Block auf DIESER Seite. Die Mails
     sind draußen und werden noch geöffnet, also führt der alte Weg weiter ans
     Ziel, statt auf einer Seite ohne Abo-Block zu enden. `replace`, damit der
     Zurück-Knopf nicht in die Weiterleitung zurückspringt. */
  useEffect(() => {
    if (sp.get("zeig") === "abos") router.replace("/abos");
  }, [sp, router]);

  if (topicsQuery.isPending) {
    return (
      <div>
        <PageHeader title="Meine Themen" description={HEADER_DESC} />
        <div className="mt-6"><CardListSkeleton rows={3} /></div>
      </div>
    );
  }
  if (topicsQuery.isError) {
    return (
      <div>
        <PageHeader title="Meine Themen" description={HEADER_DESC} />
        <div className="mt-6">
          <ErrorState title="Themen konnten nicht geladen werden"
            onRetry={() => void topicsQuery.refetch()} busy={topicsQuery.isFetching} />
        </div>
      </div>
    );
  }

  // Array.isArray statt ?? []: schützt vor Query-Daten, die fälschlich ein
  // Objekt sind — teilen sich zwei Abfragen einen Schlüssel mit verschiedener
  // Form, entscheidet die Ladereihenfolge.
  const topics = Array.isArray(topicsQuery.data) ? topicsQuery.data : [];
  const vorschlaege = suggestionsQuery.data ?? [];

  return (
    <div>
      {/* Der Knopf heißt mobil nur „Neu": Der volle Text nahm dem Kopf so viel
          Breite, dass die Erklärzeile daneben auf 390 px in drei Zeilen umbrach. */}
      <PageHeader
        title="Meine Themen"
        description={HEADER_DESC}
        action={
          <Button variant="signal" onClick={() => { setFormOffen((o) => !o); focusName(); }}>
            <Plus />
            <span className="sm:hidden">Neu</span>
            <span className="hidden sm:inline">Neues Thema</span>
          </Button>
        }
      />

      {/* Der Kopf verspricht „… und meldet dir Treffer" — steht der Zustellweg
          auf „aus", stimmt das nicht. Die Zeile erscheint nur dann. */}
      <MeldungenNachfrage className="mt-4" />

      {formOffen && (
        <TopicFormCard form={form} className="mt-4" />
      )}

      {vorschlaege.length > 0 && (
        <div className="mt-5">
          <p className="font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-muted-foreground">
            Aktuell im Rat — mit einem Klick übernehmen
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {vorschlaege.map((s) => (
              <button
                key={s.name} type="button" title={s.description} disabled={addMutation.isPending}
                onClick={() => addMutation.mutate({ name: s.name, description: s.description })}
                className="inline-flex items-center gap-1 rounded-full border border-primary/30 bg-primary/5 px-3 py-1.5 text-xs font-medium text-primary transition-[color,background-color,transform] duration-150 ease-out-strong hover:bg-primary/10 active:scale-[0.97] disabled:opacity-50"
              >
                <Plus className="h-3 w-3" /> {s.name}
                {/* „n im letzten Jahr" statt „n Beschlüsse": Diese Zahl kommt
                    aus der Entitäten-Erkennung der letzten 365 Tage und ist
                    etwas anderes als die Trefferzahl auf der Karte
                    („Fliegerhorst" hier 12, dort 40+). Zwei verschiedene Zahlen
                    dürfen nicht dasselbe Wort tragen — sonst steht die nächste
                    Verwirrung schon fertig da (Tims Befund 16.08.). */}
                <span className="text-muted-foreground">· {s.n} im letzten Jahr</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {topics.length === 0 ? (
        <div className="mt-6">
          <EmptyState
            mascot="wave"
            title="Noch keine Themen"
            hint="Lege ein Thema an — du bekommst Bescheid, sobald der Rat etwas dazu beschließt."
            action={<Button size="sm" onClick={() => setFormOffen(true)}><Plus className="h-4 w-4" /> Erstes Thema anlegen</Button>}
          />
        </div>
      ) : (
        /* Zwei Spalten ab 768 px Container-Breite (nicht Fensterbreite: neben
           der 240-px-Seitenleiste meint dieselbe Fensterbreite ein anderes
           Platzangebot als auf dem iPad).

           Bewusst ein `grid` und nicht die sonst vorgeschriebenen
           Flex-Spalten: Die Spalten-Bauform hält die Lesereihenfolge nur
           breit durch — schmal stapelte sie erst Spalte A und dann B, aus
           1,2,3,4 würde also 1,3,2,4. Und die Löcher, gegen die sie gedacht
           ist, entstehen hier kaum: Jede Karte trägt höchstens fünf Zeilen,
           die Höhen liegen also nah beieinander. `items-start` hält die
           Karten trotzdem auf ihrer eigenen Höhe. */
        <div className="@container mt-6">
          <div className="grid grid-cols-1 items-start gap-4 @3xl:grid-cols-2">
            {topics.map((t, i) => (
              <ThemenKarte
                key={t.id}
                topic={t}
                rang={i}
                onEdit={() => setEditing(t)}
                onDelete={() => deleteMutation.mutate(t.id)}
                loeschFrage={loeschFrage === t.id}
                onLoeschFrage={(offen) => setLoeschFrage(offen ? t.id : null)}
                onAlleGelesen={() => alleGelesen(t)}
                onTrefferGelesen={(did) => gelesenMelden(t.id, did)}
              />
            ))}
            <button
              type="button" onClick={() => { setFormOffen(true); focusName(); }}
              className="flex min-h-[180px] flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-border text-[13.5px] font-medium text-muted-foreground transition-colors hover:border-primary/45 hover:text-primary"
            >
              <Plus className="h-5 w-5" />
              Neues Thema anlegen
            </button>
          </div>
        </div>
      )}

      {/* Design 28a/W1: Verfolgte Vorgänge sind eine dritte Art von Abo neben
          Themen (breit, semantisch) und Ausschüssen (institutionell) — die
          engste: EINE Vorlage auf ihrem Weg durch die Gremien. */}
      <FollowedVorgaenge />

      <div className="mt-6 flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-muted/60 px-4 py-3.5">
        <p className="text-[13.5px] text-muted-foreground">
          Ganze Gremien im Blick behalten? Abos benachrichtigen dich bei jeder neuen Tagesordnung.
        </p>
        <Link href="/abos" className="whitespace-nowrap text-[13px] font-medium text-primary hover:underline">
          Zu den Ausschuss-Abos →
        </Link>
      </div>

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
