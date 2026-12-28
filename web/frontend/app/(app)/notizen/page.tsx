"use client";

/* „Meine Notizen": alle eigenen und gemeinsamen Notizen an einem Ort, ein
   Klick führt zum Punkt oder Beschluss.

   Bis 12/2026 standen Notizen nur dort, wo sie geschrieben wurden — wer
   wissen wollte, was er sich wo notiert hatte, musste sich erinnern (Tim,
   04.12.2026: „dass irgendwo alle Notizen zentral abrufbar sind, dass man da
   draufklicken kann und dann zum jeweiligen TOP kommt"). Die App hat
   dieselbe Übersicht (`NotesOverviewView.swift`).

   Der Server liefert je Notiz nur, wozu sie gehört (`target`: Titel,
   Gremium, Datum — öffentliche Ratsdaten); die Vorschau entschlüsselt der
   Browser. Solange die Notizen zu sind, stehen dort graue Balken. */

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, EyeOff, FileCheck2, ListOrdered, Lock, NotebookPen, Users } from "lucide-react";
import { NotizSchloss, type Offen } from "@/components/notiz/notiz-schloss";
import { EmptyState, ErrorState } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { parseNote, type NoteNode } from "@/lib/note-markdown";
import { noteAad, type NoteDoc, type NoteEntry } from "@/lib/notizen";
import { accountHref } from "@/lib/account-sections";
import * as k from "@/lib/notiz-krypto";
import { decisionHref, punktHref, sessionHref } from "@/lib/routes";
import { formatDate } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";

type SharedNote = ApiAntwort<"/shared-notes">["notes"][number];
type Ziel = NonNullable<NoteEntry["target"]>;

const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";

/** Der Text einer Notiz ohne Auszeichnung — für zwei Zeilen Vorschau. */
function klartext(text: string): string {
  const teile: string[] = [];
  const gehe = (n: NoteNode) => {
    if (n.text) teile.push(n.text);
    if (n.type === "docRef" && typeof n.attrs?.label === "string") teile.push(n.attrs.label);
    n.content?.forEach(gehe);
    if (n.type === "paragraph" || n.type === "heading" || n.type === "listItem") teile.push(" ");
  };
  try { gehe(parseNote(text)); } catch { return text; }
  return teile.join("").replace(/\s+/g, " ").trim();
}

function zielHref(kind: string, key: string, punktSeite: boolean): string {
  if (kind === "decision") return decisionHref(key);
  // Behind the number: „ (entfallen)" for an item that is gone — then the
  // session — and „ (2)" for a second note on the same item.
  const [ksinr, rest = ""] = key.split("|", 2);
  const top = rest.split(" (")[0];
  const nr = Number(ksinr);
  if (!Number.isFinite(nr) || !top) return "/notizen";
  if (rest.endsWith(" (entfallen)")) return sessionHref(nr);
  return punktSeite ? punktHref(nr, top) : sessionHref(nr, [top]);
}

function meta(z: Ziel | null | undefined, extra?: string): string {
  return [extra, z?.committee, z?.session_date ? formatDate(z.session_date) : null].filter(Boolean).join(" · ");
}

/** Meldet den offenen Schlüssel nach oben und zeigt selbst nichts — das
 *  Schloss davor zeigt Entsperren, solange die Notizen zu sind. */
function Offengelegt({ o, onOffen }: { o: Offen; onOffen: (o: Offen) => void }) {
  useEffect(() => { onOffen(o); }, [o, onOffen]);
  return null;
}

export default function NotizenSeite() {
  const { user, loading } = useAuth();
  const mitNotizen = useFeature("notizen");
  const teilen = useFeature("notizen-teilen");
  const punktSeite = useFeature("punkt-seite");
  const [offen, setOffen] = useState<Offen | null>(null);
  const [vorschau, setVorschau] = useState<Record<string, string>>({});

  const eigene = useQuery({
    queryKey: ["notizen-alle"],
    queryFn: () => api.get<ApiAntwort<"/notes">>("/notes"),
    enabled: Boolean(user) && mitNotizen,
  });
  const gemeinsame = useQuery({
    queryKey: ["gemeinsame-notizen-alle"],
    queryFn: () => api.get<ApiAntwort<"/shared-notes">>("/shared-notes"),
    enabled: Boolean(user) && mitNotizen && teilen,
  });

  const notes = useMemo(
    () => [...(eigene.data?.notes ?? [])].sort((a, b) => b.updated_at.localeCompare(a.updated_at)),
    [eigene.data]);
  const shared = useMemo(
    () => [...(gemeinsame.data?.notes ?? [])].sort((a, b) => b.updated_at.localeCompare(a.updated_at)),
    [gemeinsame.data]);

  useEffect(() => {
    if (!offen || notes.length === 0) return;
    let weg = false;
    void Promise.all(notes.map(async (n) => {
      const doc = await k.decryptNote<NoteDoc>(offen.dk, noteAad(n), n.iv, n.ciphertext);
      return [`${n.target_kind}|${n.target_key}|${n.kind}`, doc ? klartext(doc.text ?? "") : ""] as const;
    })).then((paare) => { if (!weg) setVorschau(Object.fromEntries(paare)); });
    return () => { weg = true; };
  }, [offen, notes]);

  if (loading || (user && mitNotizen && eigene.isPending)) {
    return <div className="mx-auto max-w-3xl"><div className="h-36 animate-pulse rounded-[18px] bg-muted" /></div>;
  }
  if (!mitNotizen) {
    return (
      <div className="mx-auto max-w-3xl">
        <EmptyState titleAs="h1" title="Meine Notizen" hint="Notizen sind hier noch nicht freigeschaltet." icon={NotebookPen} />
      </div>
    );
  }
  if (eigene.isError) {
    return <div className="mx-auto max-w-3xl"><ErrorState onRetry={() => void eigene.refetch()} /></div>;
  }

  const anzahl = notes.length + shared.length;
  const name = (n: SharedNote) => {
    const andere = n.members.filter((m) => m.user_id !== user?.id).map((m) => m.display_name);
    if (!andere.length) return "Noch allein";
    return `Mit ${andere.slice(0, 2).join(", ")}${andere.length > 2 ? ` +${andere.length - 2}` : ""}`;
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header className="hh-tafel rounded-[18px] p-4 sm:p-6" aria-labelledby="notizen-titel">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="font-mono text-meta font-semibold uppercase tracking-[0.1em] text-signal">Nur für dich</p>
            <h1 id="notizen-titel" className="mt-1 font-display text-[28px] font-bold leading-tight text-foreground">
              Meine Notizen
            </h1>
            <p className="mt-1.5 text-sm text-muted-foreground">
              Alles, was du dir zu Punkten und Beschlüssen notiert hast. Ein Klick führt hin.
            </p>
          </div>
          <div className="shrink-0 text-right" aria-label={`${anzahl} ${anzahl === 1 ? "Notiz" : "Notizen"}`}>
            <p className="font-display text-[44px] font-bold leading-none text-primary tabular-nums">{anzahl}</p>
            <p className={`${KICKER} mt-1`}>{anzahl === 1 ? "Notiz" : "Notizen"}</p>
          </div>
        </div>
        {notes.length > 0 && !offen && (
          <div className="mt-4">
            <NotizSchloss titel="Notizen öffnen" id="notizen-schloss" kopf={false}
              angebot="Melde dich an, um deine Notizen zu sehen.">
              {(o) => <Offengelegt o={o} onOffen={setOffen} />}
            </NotizSchloss>
          </div>
        )}
      </header>

      {anzahl === 0 ? (
        <EmptyState mascot="sleep" title="Noch keine Notizen"
          hint="Notizen schreibst du an jedem Tagesordnungspunkt und Beschluss, unter „Meine Notiz“." />
      ) : (
        <>
          {notes.length > 0 && (
            <section aria-labelledby="eigene-titel" className="space-y-2">
              <h2 id="eigene-titel" className={`${KICKER} flex justify-between`}>
                <span>Deine Notizen</span><span>{notes.length}</span>
              </h2>
              <ul className="divide-y divide-border overflow-hidden rounded-[14px] border border-border bg-card">
                {notes.map((n) => {
                  const id = `${n.target_kind}|${n.target_key}|${n.kind}`;
                  const text = vorschau[id];
                  return (
                    <li key={id}>
                      <Zeile href={zielHref(n.target_kind, n.target_key, punktSeite)}
                        icon={n.target_kind === "decision" ? FileCheck2 : ListOrdered}
                        titel={n.target?.title ?? (n.target_kind === "decision" ? "Beschluss" : "Tagesordnungspunkt")}
                        meta={meta(n.target, n.kind === "transcript" ? "Mitschrieb" : undefined)
                          || `geändert ${formatDate(n.updated_at)}`}>
                        {!offen ? (
                          <span className="block space-y-1.5 py-1" aria-label="Verschlossen">
                            <span className="block h-2 w-full max-w-md rounded-full bg-muted" />
                            <span className="block h-2 w-40 rounded-full bg-muted" />
                          </span>
                        ) : text ? (
                          <span className="line-clamp-2 text-sm text-foreground/85">{text}</span>
                        ) : (
                          <span className="text-sm italic text-muted-foreground">{text === "" ? "Leer" : "…"}</span>
                        )}
                      </Zeile>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}

          {shared.length > 0 && (
            <section aria-labelledby="gemeinsam-titel" className="space-y-2">
              <h2 id="gemeinsam-titel" className={`${KICKER} flex justify-between`}>
                <span>Gemeinsam</span><span>{shared.length}</span>
              </h2>
              <ul className="divide-y divide-border overflow-hidden rounded-[14px] border border-border bg-card">
                {shared.map((n) => (
                  <li key={n.id}>
                    <Zeile href={zielHref(n.target_kind, n.target_key, punktSeite)} icon={Users}
                      titel={n.target?.title ?? (n.target_kind === "decision" ? "Beschluss" : "Tagesordnungspunkt")}
                      meta={meta(n.target) || `geändert ${formatDate(n.updated_at)}`}>
                      <span className="text-sm text-muted-foreground">{name(n)}</span>
                    </Zeile>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      <section aria-labelledby="schutz-titel" className="rounded-[14px] border border-border bg-card p-4 sm:p-5">
        <h2 id="schutz-titel" className={KICKER}>So sind sie geschützt</h2>
        <ul className="mt-3 space-y-2.5 text-sm text-foreground">
          <li className="flex gap-2.5"><Lock className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden />Verschlüsselt auf deinem Gerät, bevor sie gespeichert werden.</li>
          <li className="flex gap-2.5"><EyeOff className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden />Ratslotse sieht davon nur unlesbare Zeichen.</li>
        </ul>
        <Link href={accountHref("daten")} className="mt-3 inline-flex min-h-11 items-center gap-1 text-sm font-medium text-primary hover:underline">
          Zugang und Export im Konto <ChevronRight className="h-4 w-4" aria-hidden />
        </Link>
      </section>
    </div>
  );
}

function Zeile({ href, icon: Icon, titel, meta, children }: {
  href: string; icon: React.ComponentType<{ className?: string }>; titel: string; meta: string; children: React.ReactNode;
}) {
  return (
    <Link href={href} className="group flex items-start gap-3 px-4 py-3.5 transition-colors hover:bg-muted/50 focus-visible:bg-muted/50">
      <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-primary/10 text-primary">
        <Icon className="h-4 w-4" aria-hidden />
      </span>
      <span className="min-w-0 flex-1 space-y-1">
        <span className="line-clamp-2 font-medium text-foreground">{titel}</span>
        {children}
        <span className="block truncate text-meta text-muted-foreground">{meta}</span>
      </span>
      <ChevronRight className="mt-2.5 h-4 w-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" aria-hidden />
    </Link>
  );
}
