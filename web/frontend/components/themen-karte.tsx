"use client";

import Link from "next/link";
import { Check, Pencil, Trash2 } from "lucide-react";
import { Mascot } from "@/components/mascot";
import { OutcomeBadge } from "@/components/decision-ui";
import { formatDate } from "@/components/ui";
import { decisionHref, sessionHref } from "@/lib/routes";
import { shortCommittee } from "@/lib/committees";
import { localTodayISO } from "@/lib/live";
import { splitNumber } from "@/lib/session-page";
import { kurzDatum, terminWort } from "@/lib/termin";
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
  const bilanz = topicBalance(topic);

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
        <TopicPicture topic={topic} />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2.5">
            <div className="flex min-w-0 items-center gap-2">
              <h2 className="truncate font-display text-base font-semibold text-foreground">{topic.name}</h2>
              {/* Das Abzeichen IST der Knopf, der es wegräumt. Vorher ging es nur
                  weg, wenn man „alle ansehen" antippte — wer die Treffer direkt auf
                  der Karte gelesen hatte, trug es weiter vor sich her (Tims Frage
                  28.08.2026). Einzelne Zeilen abzuhaken wäre die feinere, aber
                  mühsamere Lösung; gemeint ist ja „ich habe das hier gesehen". */}
              <NewHits topic={topic} onSeen={onAlleGelesen} />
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
      {loeschFrage && <DeleteQuestion onDelete={onDelete} onKeep={() => onLoeschFrage(false)} />}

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
      ) : <NoHits topic={topic} />}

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

/** Wie viel und wie frisch — die rechte Hälfte des Kickers. Sie hält die drei
 *  Zustände auseinander, die auf der alten Karte alle gleich aussahen:
 *  gerechnet mit Treffern, gerechnet ohne Treffer, noch nicht gerechnet (Tims
 *  Befund 28.08.2026). */
export function topicBalance(topic: Topic): string {
  const n = topic.decision_count;
  if (!topic.matched && n === 0) return "Wird noch gezählt";
  return n > 0
    ? `${n}${topic.decision_count_capped ? "+" : ""} gesamt · ${topic.hits_6m ?? 0} in 6 Monaten`
    : `Beobachtet seit ${formatDate(topic.created_at)}`;
}

export function TopicPicture({ topic }: { topic: Topic }) {
  if (!topic.image_key) return null;
  return (
    <span aria-hidden className="block h-16 w-16 shrink-0 overflow-hidden rounded-xl bg-muted">
      {/* Feste 256-px-Dateien aus dem Repo; `next/image` optimiert hier nichts (s. next.config.mjs). */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={`/themen/${topic.image_key}.webp`} alt="" width={64} height={64}
        loading="lazy" decoding="async" className="h-full w-full scale-[1.1] object-cover" />
    </span>
  );
}

/** „2 neue": Das Abzeichen ist der Knopf, der es wegräumt. */
export function NewHits({ topic, onSeen, className }: { topic: Topic; onSeen: () => void; className?: string }) {
  const neu = topic.unread_count ?? 0;
  if (neu <= 0) return null;
  return (
    <button
      type="button" onClick={onSeen}
      title="Alle als gelesen markieren"
      aria-label={neu === 1
        ? `1 neuen Treffer bei ${topic.name} als gelesen markieren`
        : `${neu} neue Treffer bei ${topic.name} als gelesen markieren`}
      className={cn("group inline-flex shrink-0 items-center gap-1.5 rounded-full bg-signal/[0.12] px-2 py-0.5 text-[11px] font-semibold text-signal-ink transition-colors hover:bg-signal/20", className)}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-signal group-hover:hidden" aria-hidden />
      <Check className="hidden h-3 w-3 group-hover:block" aria-hidden />
      {neu} {neu === 1 ? "neuer" : "neue"}
    </button>
  );
}

export function DeleteQuestion({ onDelete, onKeep }: { onDelete: () => void; onKeep: () => void }) {
  // Die Tippfläche reicht über die kleinen Knöpfe hinaus (44 px).
  const tap = "relative after:absolute after:inset-x-0 after:-inset-y-[9px] after:content-['']";
  return (
    <div className="mt-3 flex flex-wrap items-center justify-between gap-2.5 rounded-xl border border-red-200 bg-red-50 px-3 py-2 dark:border-red-900/50 dark:bg-red-950/30">
      <span className="text-[12.5px] font-medium text-red-700 dark:text-red-300">
        Thema löschen? Du bekommst dazu keine Treffer mehr.
      </span>
      <div className="flex shrink-0 gap-1.5">
        <button
          type="button" onClick={onDelete}
          className={cn("inline-flex h-[26px] items-center rounded-full bg-red-700 px-2.5 text-xs font-semibold text-white", tap)}
        >
          Löschen
        </button>
        <button
          type="button" onClick={onKeep}
          className={cn("inline-flex h-[26px] items-center rounded-full border border-border bg-card px-2.5 text-xs font-medium text-foreground", tap)}
        >
          Behalten
        </button>
      </div>
    </div>
  );
}

export function NoHits({ topic }: { topic: Topic }) {
  const gezaehlt = topic.matched || topic.decision_count > 0;
  return (
    <div className="flex flex-col items-center gap-2.5 px-3 pb-2.5 pt-4 text-center">
      <Mascot pose="search" decorative className="h-16 w-16" />
      <div>
        <p className="text-[13.5px] font-semibold text-foreground">
          {gezaehlt ? "Noch nichts gefunden." : "Treffer werden noch gezählt."}
        </p>
        <p className="mx-auto mt-0.5 max-w-[260px] text-[13px] leading-relaxed text-muted-foreground">
          {gezaehlt
            ? "Sobald der Rat zu diesem Thema etwas beschließt, sagen wir dir Bescheid."
            : "Gleich steht hier, was der Rat dazu schon entschieden hat."}
        </p>
      </div>
    </div>
  );
}

type Kommend = NonNullable<Topic["upcoming"]>[number];

/** Höchstens so viele Punkte; der Rest steht hinter einem Link in die
 *  Sitzungsliste. Tagesordnungen erscheinen etwa zwei Wochen vorher, mehr als
 *  vier passende Punkte je Thema sind selten. */
const MAX_PUNKTE = 4;

/** „Ö 6" → „6": In der kleinen Mono-Schrift las sich das Ö wie ein ö, und
 *  fast jeder kommende Punkt ist öffentlich. Ein nichtöffentlicher behält
 *  sein „N". */
function nummer(itemNumber: string): string {
  const { prefix, rest } = splitNumber(itemNumber);
  return prefix === "Ö" ? rest : itemNumber;
}

/** „Steht an": die Tagesordnungspunkte kommender Sitzungen, die zum Thema
 *  passen — oben auf der Karte, vor dem, was schon beschlossen ist.
 *
 *  Bis 12/2026 sagte „Meine Themen" nur, was entschieden war. Dass ein Thema
 *  heute im Rat drankommt, stand in der Sitzungsliste („n zu deinen Themen"),
 *  und wer es wissen wollte, musste jede Sitzung durchsehen (Tim, 21.12.2026).
 *
 *  Jede Zeile ist gebaut wie die unter „Zuletzt gefunden": Titel, darunter
 *  Uhrzeit · Gremium · TOP, rechts statt des Ergebnisses der Termin in Worten
 *  („Morgen", „Nächste Woche", `lib/termin.ts`), darunter das Datum. Die erste
 *  Fassung stellte eine Kopfzeile je Sitzung über die Punkte und davor nur die
 *  nackte Nummer — Tim las weder, zu welcher Sitzung ein Punkt gehört, noch was
 *  die „6" bedeutet. Jetzt sagt jede Zeile für sich, wann, wo und welcher
 *  Punkt. Sie führt in die Sitzung, aufgeklappt an genau dieser Stelle. */
export function StehtAn({ punkte, plain = false }: {
  punkte: Kommend[];
  /** Angaben in der Textschrift, 12 px — die Karte in „Was du verfolgst". */
  plain?: boolean;
}) {
  const klein = plain ? "text-xs tabular-nums text-muted-foreground" : "font-mono text-[10px] uppercase tracking-[0.08em] text-muted-foreground";
  const gezeigt = punkte.slice(0, MAX_PUNKTE);
  const weitere = punkte.length - gezeigt.length;
  const heuteIso = localTodayISO();

  return (
    <section className="mt-3 rounded-xl border border-primary/20 bg-primary/[0.05] px-3 pt-2.5">
      <h3 className={plain ? "text-xs font-semibold text-primary" : "font-mono text-[10px] font-semibold uppercase tracking-[0.1em] text-primary"}>Steht an</h3>
      <ul className="mt-0.5">
        {gezeigt.map((p, i) => {
          const datum = p.session_date.slice(0, 10);
          const heute = datum === heuteIso;
          const wo = [
            p.session_time ? `${p.session_time.slice(0, 5)} Uhr` : null,
            shortCommittee(p.committee),
            `TOP ${nummer(p.item_number)}`,
          ].filter(Boolean).join(" · ");
          return (
            <li key={`${p.ksinr}-${p.item_number}`} className={cn(i > 0 && "border-t border-primary/[0.12]")}>
              <Link
                href={sessionHref(p.ksinr, [p.item_number])}
                onClick={() => reportUiEvent("topic_upcoming_opened")}
                className="group flex items-start justify-between gap-2.5 py-2.5"
              >
                <span className="min-w-0">
                  <span lang="de" className={cn("line-clamp-2 text-[13.5px] font-medium leading-snug text-foreground group-hover:underline", plain && "[hyphens:auto] [overflow-wrap:anywhere]")}>
                    {p.title || "Punkt ohne Titel"}
                  </span>
                  {/* Bricht um statt zu kappen: Das Gremium ist die halbe
                      Antwort auf „wo kommt es dran?". */}
                  <span className={cn("mt-0.5 block", klein)}>
                    {wo}
                  </span>
                </span>
                {/* Vorn das Wort („Nächste Woche"), darunter das Datum: Ein
                    nacktes „Do 08.01." ließ rechnen, ob das diese oder nächste
                    Woche ist (Tim, 21.12.2026). Heute braucht kein Datum. Der
                    Punkt sagt „heute" ohne Wertung (Signal als Marker,
                    Designsprache § 2) — nicht nur über die Farbe des Worts. */}
                <span className="flex shrink-0 flex-col items-end gap-1">
                  <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-md bg-primary/10 px-2.5 py-0.5 text-xs font-semibold text-primary">
                    {heute && <span className="h-1.5 w-1.5 rounded-full bg-signal" aria-hidden />}
                    {terminWort(datum) ?? kurzDatum(datum)}
                  </span>
                  {!heute && (
                    <span className={cn("whitespace-nowrap", klein)}>
                      {kurzDatum(datum)}
                    </span>
                  )}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      {weitere > 0 && (
        <div className="border-t border-primary/[0.12] py-2">
          <Link
            href="/council?tab=sessions"
            onClick={() => reportUiEvent("topic_upcoming_opened")}
            className="inline-flex min-h-6 items-center text-[12.5px] font-medium text-primary hover:underline"
          >
            {weitere === 1 ? "1 weiterer Punkt" : `${weitere} weitere Punkte`} in den Sitzungen →
          </Link>
        </div>
      )}
    </section>
  );
}
