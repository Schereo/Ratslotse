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
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, FileCheck2, ListOrdered, Lock, NotebookPen, Users } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { NoteView } from "@/components/notiz/note-view";
import { NotizSchloss, type Offen } from "@/components/notiz/notiz-schloss";
import { Button, EmptyState, ErrorState, toast } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useConfigPending, useFeature } from "@/lib/features";
import { parseNote, type NoteNode } from "@/lib/note-markdown";
import { deleteDoc, noteAad, openNoteNext, type NoteDoc, type NoteEntry } from "@/lib/notizen";
import { accountHref } from "@/lib/account-sections";
import * as k from "@/lib/notiz-krypto";
import { decisionHref, punktHref, sessionHref } from "@/lib/routes";
import { cn, formatDate } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";

type SharedNote = ApiAntwort<"/shared-notes">["notes"][number];
type Ziel = NonNullable<NoteEntry["target"]>;

const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";

/** Der Text einer Notiz ohne Auszeichnung — für zwei Zeilen Vorschau. */
function klartext(text: string): string {
  const teile: string[] = [];
  const gehe = (n: NoteNode) => {
    if (n.text) teile.push(n.text);
    if (n.type === "docRef" && typeof n.attrs?.label === "string") teile.push(n.attrs.label, " ");
    n.content?.forEach(gehe);
    if (n.type === "paragraph" || n.type === "heading" || n.type === "listItem") teile.push(" ");
  };
  try { gehe(parseNote(text)); } catch { return text; }
  return teile.join("").replace(/\s+/g, " ").trim();
}

function zielHref(kind: string, key: string, punktSeite: boolean): string {
  if (kind === "decision") return `${decisionHref(key)}#notiz`;
  // Behind the number: „ (entfallen)" for an item that is gone — then the
  // session — and „ (2)" for a second note on the same item.
  const [ksinr, rest = ""] = key.split("|", 2);
  const top = rest.split(" (")[0];
  const nr = Number(ksinr);
  if (!Number.isFinite(nr) || !top) return "/notizen";
  if (rest.endsWith(" (entfallen)")) return sessionHref(nr);
  return punktSeite ? `${punktHref(nr, top)}#notiz` : sessionHref(nr, [top]);
}

/** What became of the page of a note no page shows any more, `null` for every
 *  other note. */
function verwaist({ target_kind: kind, target_key: key, target }: NoteEntry): string | null {
  if (kind === "decision") return target ? null : "Die Seite zu diesem Beschluss gibt es nicht mehr.";
  if (!target || target.gone) return "Der Punkt steht nicht mehr auf der Tagesordnung.";
  return / \(\d+\)$/.test(key) ? "An diesem Punkt steht schon eine andere Notiz von dir." : null;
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
  const configPending = useConfigPending();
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
      return [`${n.target_kind}|${n.target_key}|${n.kind}`, doc?.text ?? ""] as const;
    })).then((paare) => { if (!weg) setVorschau(Object.fromEntries(paare)); });
    return () => { weg = true; };
  }, [offen, notes]);

  if (loading || configPending || (user && mitNotizen && eigene.isPending)) {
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
            <p className="font-mono text-meta font-semibold uppercase tracking-[0.1em] text-signal-ink">Nur für dich</p>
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
            <NotizSchloss titel="Notizen öffnen" id="notizen-schloss" kopf={false} fuss=""
              angebot="Melde dich an, um deine Notizen zu sehen.">
              {(o) => <Offengelegt o={o} onOffen={setOffen} />}
            </NotizSchloss>
          </div>
        )}
      </header>

      {anzahl === 0 ? (
        <EmptyState mascot="sleep" title="Noch keine Notizen"
          hint="Notizen schreibst du an jedem Tagesordnungspunkt und Beschluss, unter „Meine Notiz“."
          action={<Link href="/council?tab=sessions" className="textlink inline-flex min-h-11 items-center text-sm font-medium">Zu den Sitzungen</Link>} />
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
                  const roh = vorschau[id];
                  const text = roh === undefined ? undefined : klartext(roh);
                  const grund = verwaist(n);
                  return (
                    <li key={id}>
                      <Zeile href={zielHref(n.target_kind, n.target_key, punktSeite)} opens="private"
                        ausklapp={grund && offen ? (
                          <Verwaist n={n} text={roh ?? ""} grund={grund} offen={offen} />
                        ) : undefined}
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
                    <Zeile href={n.target?.gone ? sessionHref(Number(n.target_key.split("|")[0])) : zielHref(n.target_kind, n.target_key, punktSeite)} opens={n.id} icon={Users}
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

      {/* A footnote, not a card (Tim, 28.12.2026: „kein so großen Banner wert"). */}
      <p className="text-meta text-muted-foreground">
        <Lock className="mr-1.5 inline h-3.5 w-3.5 align-[-2px]" aria-hidden />
        Auf deinem Gerät verschlüsselt, Ratslotse kann sie nicht lesen.{" "}
        <Link href={accountHref("daten")} className="whitespace-nowrap underline underline-offset-2 hover:text-foreground">
          Zugang und Export
        </Link>
      </p>
    </div>
  );
}

/** A note without a page: its whole text here, and the only place to delete it. */
function Verwaist({ n, text, grund, offen }: { n: NoteEntry; text: string; grund: string; offen: Offen }) {
  const queryClient = useQueryClient();
  const [frage, setFrage] = useState(false);
  const [busy, setBusy] = useState(false);
  const loeschen = async () => {
    setBusy(true);
    try {
      const r = await deleteDoc(offen.dk, offen.keyVersion, n.target_kind, n.target_key, n.kind, n.version);
      await queryClient.invalidateQueries({ queryKey: ["notizen-alle"] });
      if (r.ok) toast.success("Notiz gelöscht.");
      else { toast.error("Die Notiz hat sich inzwischen geändert."); setBusy(false); setFrage(false); }
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Das Löschen hat nicht geklappt.");
      setBusy(false);
    }
  };
  return (
    <div className="space-y-3 pb-4 pl-16 pr-4">
      <p className="text-meta text-muted-foreground">{grund}</p>
      <NoteView text={text} className="space-y-1.5 break-words text-sm text-foreground" />
      <div className="flex flex-wrap items-center gap-2">
        {frage ? (
          <>
            <span className="text-sm text-foreground">Notiz löschen?</span>
            <Button size="sm" variant="danger" disabled={busy} onClick={() => void loeschen()}>Löschen</Button>
            <Button size="sm" variant="secondary" disabled={busy} onClick={() => setFrage(false)}>Behalten</Button>
          </>
        ) : (
          <>
            {n.target_kind === "agenda_item" && (
              <Link href={sessionHref(Number(n.target_key.split("|")[0]))} className="textlink inline-flex min-h-11 items-center text-sm font-medium">
                Zur Sitzung
              </Link>
            )}
            <Button size="sm" variant="ghost" className="ml-auto" onClick={() => setFrage(true)}>Löschen</Button>
          </>
        )}
      </div>
    </div>
  );
}

const ZEILE = "group flex w-full items-start gap-3 px-4 py-3.5 text-left transition-colors hover:bg-muted/50 focus-visible:bg-muted/50";

/** `ausklapp`: the row opens in place instead of leading somewhere. */
function Zeile({ href, opens, icon: Icon, titel, meta, ausklapp, children }: {
  href: string; /** The note the field behind the link opens with. */ opens: string; icon: React.ComponentType<{ className?: string }>; titel: string; meta: string;
  ausklapp?: React.ReactNode; children: React.ReactNode;
}) {
  const [auf, setAuf] = useState(false);
  const inhalt = (
    <>
      <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-primary/10 text-primary">
        <Icon className="h-4 w-4" aria-hidden />
      </span>
      <span className="min-w-0 flex-1 space-y-1">
        <span className="line-clamp-2 font-medium text-foreground">{titel}</span>
        {!auf && children}
        <span className="block break-words text-meta text-muted-foreground">{meta}</span>
      </span>
      {ausklapp
        ? <ChevronDown className={cn("mt-2.5 h-4 w-4 shrink-0 text-muted-foreground transition-transform", auf && "rotate-180")} aria-hidden />
        : <ChevronRight className="mt-2.5 h-4 w-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" aria-hidden />}
    </>
  );
  if (!ausklapp) return <Link href={href} onClick={() => openNoteNext(opens)} className={ZEILE}>{inhalt}</Link>;
  return (
    <>
      <button type="button" aria-expanded={auf} onClick={() => setAuf((a) => !a)} className={ZEILE}>{inhalt}</button>
      <Aufklapp offen={auf}>{ausklapp}</Aufklapp>
    </>
  );
}
