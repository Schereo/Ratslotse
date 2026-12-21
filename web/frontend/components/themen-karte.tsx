"use client";

import Link from "next/link";
import { Check, Pencil, Trash2 } from "lucide-react";
import { Mascot } from "@/components/mascot";
import { OutcomeBadge } from "@/components/decision-ui";
import { formatDate } from "@/components/ui";
import { decisionHref, sessionHref } from "@/lib/routes";
import { shortCommittee } from "@/lib/committees";
import { localTodayISO } from "@/lib/live";
import { dayWord, splitNumber } from "@/lib/session-page";
import { reportUiEvent } from "@/lib/ui-events";
import type { Topic } from "@/lib/types";
import { cn } from "@/lib/utils";
import { STAFFEL, staffelStil } from "@/components/staffel";

/** Eine Karte auf „Meine Themen".
 *
 *  Bis zum 28.08.2026 trug sie eine Zahl, einen einzigen Titel und einen Link.
 *  Wer wissen wollte, was in seinen Themen steckt, musste jedes einzeln
 *  öffnen — bei fünf Themen fünf Seitenwechsel. Jetzt steht der jüngste
 *  Bestand direkt darauf: bis zu fünf Beschlüsse mit Datum, Gremium und
 *  Ergebnis, die ungelesenen mit einem Punkt davor.
 *
 *  Die Karte ist bewusst eine eigene Datei und nicht Teil der Seite: Dieselbe
 *  Anatomie trägt Desktop (zwei Spalten) und Telefon (eine) — was sich
 *  unterscheidet, ist nur die Spaltenzahl außen herum.
 */
export function ThemenKarte({
  topic, onEdit, onDelete, loeschFrage, onLoeschFrage, onAlleGelesen, onTrefferGelesen, rang = 0,
}: {
  topic: Topic;
  onEdit: () => void;
  onDelete: () => void;
  /** Die Löschfrage steht offen — sie liegt bei der Seite, damit immer nur
   *  EINE Karte fragt. */
  loeschFrage: boolean;
  onLoeschFrage: (offen: boolean) => void;
  /** Alle Treffer dieses Themas als gelesen markieren. */
  onAlleGelesen: () => void;
  /** EINEN Treffer als gelesen markieren — wer ihn öffnet, hat ihn gelesen. */
  onTrefferGelesen: (decisionId: number) => void;
  /** Platz in der Liste — steuert den Versatz beim gestaffelten Einlaufen. */
  rang?: number;
}) {
  const treffer = topic.recent_hits ?? [];
  const gesamt = topic.decision_count;
  const gedeckelt = !!topic.decision_count_capped;
  const neu = topic.unread_count ?? 0;

  /* Die rechte Hälfte des Kickers beantwortet „wie viel und wie frisch?" —
     und muss dabei die drei Zustände auseinanderhalten, die auf der alten
     Karte alle gleich aussahen: gerechnet mit Treffern, gerechnet ohne
     Treffer, noch nicht gerechnet (Tims Befund 28.08.2026). */
  const bilanz = !topic.matched && gesamt === 0
    ? "Wird noch gezählt"
    : gesamt > 0
      ? `${gesamt}${gedeckelt ? "+" : ""} gesamt · ${topic.hits_6m ?? 0} in 6 Monaten`
      : `Beobachtet seit ${formatDate(topic.created_at)}`;

  return (
    <article
      className={cn("rounded-2xl border border-border bg-card p-4 shadow-[0_1px_2px_rgba(0,0,0,0.04)] sm:px-[18px]", STAFFEL)}
      style={staffelStil(rang)}
    >
      <div className="flex items-start gap-3">
        {/* Das Bild, mit dem das Thema im Assistenten angelegt wurde (nur die
            kuratierten Stadtthemen — ein selbst getipptes hat keins). 64 px
            wie auf den Ausschuss-Abos und leicht herangezoomt: Bei 36 px in
            der Titelzeile war Lotti samt Requisit kaum zu erkennen (Tim
            08.11.2026). Es steht deshalb neben Titel UND Beschreibung. */}
        {topic.image_key && (
          <span aria-hidden className="block h-16 w-16 shrink-0 overflow-hidden rounded-xl bg-muted">
            {/* Feste 256-px-Dateien aus dem Repo; `next/image` optimiert hier nichts (s. next.config.mjs). */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/themen/${topic.image_key}.webp`} alt="" width={64} height={64}
              loading="lazy" decoding="async" className="h-full w-full scale-[1.1] object-cover" />
          </span>
        )}
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2.5">
            <div className="flex min-w-0 items-center gap-2">
              <h2 className="truncate font-display text-base font-semibold text-foreground">{topic.name}</h2>
              {/* Das Abzeichen IST der Knopf, der es wegräumt. Vorher ging es nur
                  weg, wenn man „alle ansehen" antippte — wer die Treffer direkt auf
                  der Karte gelesen hatte, trug es weiter vor sich her (Tims Frage
                  28.08.2026). Einzelne Zeilen abzuhaken wäre die feinere, aber
                  mühsamere Lösung; gemeint ist ja „ich habe das hier gesehen". */}
              {neu > 0 && (
                <button
                  type="button" onClick={onAlleGelesen}
                  title="Alle als gelesen markieren"
                  aria-label={neu === 1
                    ? `1 neuen Treffer bei ${topic.name} als gelesen markieren`
                    : `${neu} neue Treffer bei ${topic.name} als gelesen markieren`}
                  className="group inline-flex shrink-0 items-center gap-1.5 rounded-full bg-signal/[0.12] px-2 py-0.5 text-[11px] font-semibold text-signal-ink transition-colors hover:bg-signal/20"
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-signal group-hover:hidden" aria-hidden />
                  <Check className="hidden h-3 w-3 group-hover:block" aria-hidden />
                  {neu} {neu === 1 ? "neuer" : "neue"}
                </button>
              )}
            </div>
            <div className="flex shrink-0 gap-0.5">
              <button
                type="button" onClick={onEdit} title="Bearbeiten" aria-label={`${topic.name} bearbeiten`}
                className="flex h-[26px] w-[26px] items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              >
                <Pencil className="h-3.5 w-3.5" />
              </button>
              <button
                type="button" onClick={() => onLoeschFrage(true)} title="Löschen" aria-label={`${topic.name} löschen`}
                className="flex h-[26px] w-[26px] items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-red-50 hover:text-red-700 dark:hover:bg-red-950/40 dark:hover:text-red-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
          <p className="mt-1 text-[13.5px] leading-relaxed text-muted-foreground">{topic.description}</p>
        </div>
      </div>

      {/* Die Rückfrage steht IN der Karte, nicht in einem Dialog über der
          Seite: Sie betrifft genau dieses Thema, und man sieht beim Antworten
          noch, was man löscht. */}
      {loeschFrage && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2.5 rounded-xl border border-red-200 bg-red-50 px-3 py-2 dark:border-red-900/50 dark:bg-red-950/30">
          <span className="text-[12.5px] font-medium text-red-700 dark:text-red-300">
            Thema löschen? Du bekommst dazu keine Treffer mehr.
          </span>
          <div className="flex shrink-0 gap-1.5">
            <button
              type="button" onClick={onDelete}
              className="inline-flex h-[26px] items-center rounded-full bg-red-700 px-2.5 text-xs font-semibold text-white"
            >
              Löschen
            </button>
            <button
              type="button" onClick={() => onLoeschFrage(false)}
              className="inline-flex h-[26px] items-center rounded-full border border-border bg-card px-2.5 text-xs font-medium text-foreground"
            >
              Behalten
            </button>
          </div>
        </div>
      )}

      {(topic.upcoming ?? []).length > 0 && <StehtAn punkte={topic.upcoming ?? []} />}

      <div className="mt-4 flex items-baseline justify-between gap-2.5 font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-muted-foreground">
        <span>Zuletzt gefunden</span>
        <span className="text-right">{bilanz}</span>
      </div>

      {treffer.length > 0 ? (
        <ul className="mt-0.5">
          {treffer.map((h, i) => (
            <li
              key={h.id}
              className={`flex items-start justify-between gap-2.5 py-2.5 ${i > 0 ? "border-t border-border/60" : ""}`}
            >
              <div className="min-w-0">
                <div className="flex min-w-0 items-center gap-1.5">
                  {h.is_new && <span role="img" className="h-1.5 w-1.5 shrink-0 rounded-full bg-signal" aria-label="neu" />}
                  {/* Wer einen Beschluss öffnet, hat genau den gelesen — aus
                      „2 neue" wird „1 neuer" (Tims Wunsch 28.08.2026). Vorher
                      räumte nur ein Klick auf das Abzeichen oder auf „alle
                      ansehen" auf, und der räumte gleich alles weg. */}
                  <Link
                    href={decisionHref(h.id)}
                    onClick={() => h.is_new && onTrefferGelesen(h.id)}
                    className={`truncate text-[13.5px] text-foreground hover:underline ${h.is_new ? "font-semibold" : "font-medium"}`}
                  >
                    {/* Ohne Titel war der Link leer — für einen Screenreader
                        ein namenloser Link (axe 11/2026). */}
                    {h.title?.trim() || "Beschluss ohne Titel"}
                  </Link>
                </div>
                {/* `truncate`: Auf dem Telefon brach „27.08.2026 · VERKEHR &
                    MOBILITÄT" in eine zweite Zeile und stand damit ausgerechnet
                    unter einem Titel, der selbst gekürzt ist — das las sich wie
                    ein Fehler. Ein langer Gremiumsname wird lieber gekappt. */}
                <p className="mt-0.5 truncate font-mono text-[10px] uppercase tracking-[0.08em] text-muted-foreground">
                  {formatDate(h.session_date)} · {shortCommittee(h.committee)}
                </p>
              </div>
              <OutcomeBadge outcome={h.outcome} />
            </li>
          ))}
        </ul>
      ) : (
        <div className="flex flex-col items-center gap-2.5 px-3 pb-2.5 pt-4 text-center">
          <Mascot pose="search" decorative className="h-16 w-16" />
          <div>
            <p className="text-[13.5px] font-semibold text-foreground">
              {topic.matched || gesamt > 0 ? "Noch nichts gefunden." : "Treffer werden noch gezählt."}
            </p>
            <p className="mx-auto mt-0.5 max-w-[260px] text-[13px] leading-relaxed text-muted-foreground">
              {topic.matched || gesamt > 0
                ? "Sobald der Rat zu diesem Thema etwas beschließt, sagen wir dir Bescheid."
                : "Gleich steht hier, was der Rat dazu schon entschieden hat."}
            </p>
          </div>
        </div>
      )}

      {gesamt > 0 && (
        <div className="mt-2.5 border-t border-border/60 pt-3">
          {/* `cat=all` ausdrücklich mitgeben, damit die Trefferliste immer
              beides (Beschlüsse & Berichte) zeigt, passend zur gezählten Menge. */}
          {/* Die Trefferliste zu öffnen gilt weiter als gesehen (RL-903) —
              fire-and-forget, der Seitenwechsel wartet nicht auf den Server. */}
          <Link
            href={`/council?tab=decisions&cat=all&topic=${topic.id}`}
            onClick={onAlleGelesen}
            className="text-[13px] font-medium text-primary hover:underline"
          >
            Alle {gesamt}{gedeckelt ? "+" : ""} Beschlüsse →
          </Link>
        </div>
      )}
    </article>
  );
}

type Kommend = NonNullable<Topic["upcoming"]>[number];

/** Höchstens so viele Sitzungen und je Sitzung so viele Punkte — der Rest
 *  steht hinter einem Link. Tagesordnungen erscheinen etwa zwei Wochen vorher,
 *  mehr als zwei Sitzungen je Thema sind selten. */
const MAX_SITZUNGEN = 3;
const MAX_PUNKTE = 3;

function nummer(itemNumber: string): string {
  const { prefix, rest } = splitNumber(itemNumber);
  return prefix === "Ö" ? rest : itemNumber;
}

/** „Heute · 18:00 Uhr · Rat" — wann und wo, in einer Zeile. */
function wannUndWo(p: Kommend): { tag: string; heute: boolean; rest: string } {
  const datum = p.session_date.slice(0, 10);
  const wort = dayWord(datum);
  const [, m, d] = datum.split("-");
  const heute = datum === localTodayISO();
  const tag = wort === "Heute" || wort === "Morgen" ? wort : `${wort}, ${d}.${m}.`;
  const rest = [p.session_time ? `${p.session_time.slice(0, 5)} Uhr` : null, shortCommittee(p.committee)]
    .filter(Boolean).join(" · ");
  return { tag, heute, rest };
}

/** „Steht an": die kommenden Sitzungen, auf deren Tagesordnung das Thema
 *  steht — oben auf der Karte, vor dem, was schon beschlossen ist.
 *
 *  Bis 12/2026 sagte „Meine Themen" nur, was entschieden war. Dass ein Thema
 *  heute im Rat drankommt, stand in der Sitzungsliste („n zu deinen Themen"),
 *  und wer es wissen wollte, musste jede Sitzung durchsehen (Tim, 21.12.2026).
 *  Je Sitzung eine Zeile mit Tag, Uhrzeit und Gremium, darunter die Punkte;
 *  jeder führt in die Sitzung, aufgeklappt an genau dieser Stelle. */
function StehtAn({ punkte }: { punkte: Kommend[] }) {
  const sitzungen: { ksinr: number; punkte: Kommend[] }[] = [];
  for (const p of punkte) {
    const s = sitzungen.find((x) => x.ksinr === p.ksinr);
    if (s) s.punkte.push(p);
    else sitzungen.push({ ksinr: p.ksinr, punkte: [p] });
  }
  const gezeigt = sitzungen.slice(0, MAX_SITZUNGEN);
  const weitere = sitzungen.length - gezeigt.length;

  return (
    <section className="mt-3 rounded-xl border border-primary/20 bg-primary/[0.05] px-3 pt-2.5">
      <h3 className="font-mono text-[10px] font-semibold uppercase tracking-[0.1em] text-primary">Steht an</h3>
      <ul>
        {gezeigt.map((s, i) => {
          const { tag, heute, rest } = wannUndWo(s.punkte[0]);
          const mehr = s.punkte.length - MAX_PUNKTE;
          return (
            <li key={s.ksinr} className={cn("py-2", i > 0 && "border-t border-primary/[0.12]")}>
              {/* Bricht um statt zu kappen: „Allgemeine Angelegenheiten" passte
                  auf 390 px nicht in eine Zeile, und das Gremium ist die halbe
                  Antwort auf „wo kommt es dran?". */}
              <p className="text-[13px] leading-snug text-foreground">
                {/* Der Punkt sagt „heute" ohne Wertung (Signal als Marker,
                    Designsprache § 2) — nicht nur über die Farbe des Worts. */}
                {heute && <span className="mb-px mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-signal align-middle" aria-hidden />}
                <span className="font-semibold">{tag}</span>
                {rest && <span className="text-muted-foreground"> · {rest}</span>}
              </p>
              <ul className="mt-1 space-y-1">
                {s.punkte.slice(0, MAX_PUNKTE).map((p) => (
                  <li key={p.item_number}>
                    <Link
                      href={sessionHref(p.ksinr, [p.item_number])}
                      onClick={() => reportUiEvent("topic_upcoming_opened")}
                      className="group flex min-h-6 items-baseline gap-2"
                    >
                      {/* „Ö 6" wird „6": In der kleinen Mono-Schrift las sich
                          das Ö wie ein ö, und fast jeder kommende Punkt ist
                          öffentlich. Ein nichtöffentlicher behält sein „N". */}
                      <span className="min-w-8 shrink-0 whitespace-nowrap font-mono text-[11px] text-muted-foreground">
                        {nummer(p.item_number)}
                      </span>
                      <span className="line-clamp-2 min-w-0 text-[13.5px] font-medium leading-snug text-foreground group-hover:underline">
                        {p.title || "Punkt ohne Titel"}
                      </span>
                    </Link>
                  </li>
                ))}
                {mehr > 0 && (
                  <li>
                    <Link
                      href={sessionHref(s.ksinr, s.punkte.map((p) => p.item_number))}
                      onClick={() => reportUiEvent("topic_upcoming_opened")}
                      className="inline-flex min-h-6 items-center text-[12.5px] font-medium text-primary hover:underline"
                    >
                      {mehr === 1 ? "1 weiterer Punkt" : `${mehr} weitere Punkte`} →
                    </Link>
                  </li>
                )}
              </ul>
            </li>
          );
        })}
      </ul>
      {weitere > 0 && (
        <p className="border-t border-primary/[0.12] py-2 text-[12.5px] text-muted-foreground">
          {weitere === 1 ? "Dazu eine weitere Sitzung." : `Dazu ${weitere} weitere Sitzungen.`}
        </p>
      )}
    </section>
  );
}
