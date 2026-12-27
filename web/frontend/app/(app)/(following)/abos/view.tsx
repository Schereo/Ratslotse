"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Bell, Check } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { CommitteeDetail } from "@/lib/types";
import { CardListSkeleton, ErrorState, PageHeader, toast } from "@/components/ui";
import { committeeExplains, shortCommittee } from "@/lib/committees";
import { CommitteePicture } from "@/components/committee-picture";
import { KalenderAboKarte, meldungenText, MeldungsMenge, terminText, useCommitteeList } from "@/components/committee-subscriptions";
import { MeldungenNachfrage } from "@/components/meldungen-nachfrage";

/** Eine Kachel je Gremium — Zeichen, Name, Erklärsatz, Termin, Beschlusszahl,
 *  Knopf.
 *
 *  Bis 09/2026 war das eine flache Zeile in einer geteilten Liste. Sie trug
 *  dieselben Angaben, aber sie sahen alle gleich aus: sechzehn Zeilen Text
 *  untereinander, die man lesen musste, um sie zu unterscheiden — genau der
 *  Einwand, der im Einrichtungs-Assistenten schon zu den Kacheln geführt hat
 *  („sehr plain, sehr langweilig", Tim, 01.09.2026). Jetzt steht hier dieselbe
 *  Kachel wie dort, nur um das erweitert, was die Abo-Seite mehr weiß.
 *
 *  Nichts fällt dabei weg: Die Beschlusszahl stand vorher erst ab 576 px
 *  Blattbreite in der Zeile (`@xl:inline`) — auf dem Telefon war sie gar nicht
 *  zu sehen. In der Kachel hat sie ihre eigene Fußzeile und gilt auf jeder
 *  Breite. */
function Kachel({ d, abonniert, onToggle, busy, laeutet }: {
  d: CommitteeDetail; abonniert: boolean; onToggle: () => void; busy: boolean;
  /** Gerade abonniert — die Glocke schwingt einmal aus. */
  laeutet: boolean;
}) {
  const termin = terminText(d);
  const erklaerung = committeeExplains(d.name);
  return (
    <div className={
      "flex flex-col rounded-xl border p-3.5 transition-colors "
      + (abonniert ? "border-primary bg-primary/5" : "border-border bg-card")
    }>
      <div className="flex items-start gap-3 pb-3">
        <CommitteePicture committee={d.name} active={abonniert} />
        <div className="min-w-0 flex-1">
          {/* Der amtliche Name bleibt im title erreichbar — angezeigt wird der
              Kurzname, wie im Einrichtungs-Assistenten (Design 28a/R3). */}
          <p className="text-[13.5px] font-semibold leading-snug text-foreground" title={d.name}>
            {shortCommittee(d.name)}
          </p>
          {/* Der Erklärsatz kam mit Design 28a/R3 dazu, weil ein Gremienname
              allein nicht sagt, worüber dort entschieden wird — und genau das
              ist die Frage vor einem Abo. Ein unbekanntes Gremium bekommt
              keinen erfundenen Satz, dann bleibt es beim Namen. */}
          {erklaerung && (
            <p className="mt-0.5 text-[12px] leading-snug text-muted-foreground">{erklaerung}</p>
          )}
        </div>
      </div>

      {/* Die Fußzeile trägt die harten Angaben und den Knopf. `mt-auto` hält
          sie am Boden: Im zweispaltigen Raster stehen zwei Kacheln
          nebeneinander, deren Erklärsätze verschieden lang umbrechen — ohne
          das säßen ihre Knöpfe auf verschiedenen Höhen. */}
      <div className="mt-auto flex items-end justify-between gap-3 border-t border-border/60 pt-3">
        <div className="min-w-0">
          {/* Mobil ohne das Wort „Nächste Sitzung": Es kostete so viel Zeile,
              dass die Uhrzeit dahinter abgeschnitten wurde — also genau die
              Angabe, für die die Zeile da ist. Neben einem Datum in der Zukunft
              sagt der Zusatz ohnehin wenig; auf dem Desktop ist Platz für ihn. */}
          {termin && (
            <p className="truncate font-mono text-[10px] uppercase tracking-[0.08em] text-muted-foreground">
              <span className="hidden @2xl:inline">Nächste Sitzung · {termin.lang}</span>
              <span className="@2xl:hidden">{termin.kurz}</span>
            </p>
          )}
          {(d.decisions_year > 0 || d.sessions_year > 0) && (
            <p className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[11px] text-muted-foreground">
              {d.decisions_year > 0 && (
                <span>{d.decisions_year} {d.decisions_year === 1 ? "Beschluss" : "Beschlüsse"} {new Date().getFullYear()}</span>
              )}
              {/* Die MENGE, nicht nur der Ertrag: je Sitzung eine
                  Tagesordnungs-Meldung. Am 08.09.2026 hatten vier Konten
                  binnen fünfzehn Sekunden alle sechzehn Ausschüsse abonniert;
                  zwei davon bekamen rund zwanzig Mails und waren nie wieder
                  da. Wer abonniert, soll vorher wissen, was er bestellt — und
                  zwar als eigenes Stück mit Glocke, nicht als Halbsatz hinter
                  der Beschlusszahl (Tims Rückmeldung 09.09.). */}
              {d.sessions_year > 0 && (
                <span className={"inline-flex items-center gap-1 rounded-full px-1.5 py-px font-mono text-[10px] " + (abonniert ? "bg-primary/10 text-primary" : "bg-muted text-muted-foreground")}>
                  <Bell className="h-2.5 w-2.5" aria-hidden />
                  {meldungenText(d.sessions_year)}
                </span>
              )}
            </p>
          )}
        </div>
        <button
          type="button" onClick={onToggle} disabled={busy}
          aria-pressed={abonniert}
          aria-label={`${d.name} ${abonniert ? "abbestellen" : "abonnieren"}`}
          className={
            abonniert
              ? "inline-flex h-8 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl border border-border bg-card px-3 text-[13px] font-medium text-foreground transition-colors hover:bg-muted disabled:opacity-50"
              : "inline-flex h-8 shrink-0 items-center whitespace-nowrap rounded-xl bg-primary px-3 text-[13px] font-medium text-primary-foreground shadow-[0_1px_2px_hsl(var(--primary)/0.25)] transition-opacity hover:opacity-90 disabled:opacity-50"
          }
        >
          {/* Direkt nach dem Abonnieren läutet kurz die Glocke — sie sagt, was
              das Abo zusagt („ab jetzt melde ich mich"). Danach steht dort
              wieder das ruhige Häkchen; ein dauerhaftes Glockensymbol wäre in
              einer Liste mit sechzehn Kacheln nur Unruhe. */}
          {laeutet
            ? <Bell className="glocke-laeutet h-3.5 w-3.5" aria-hidden />
            : abonniert && <Check className="h-3.5 w-3.5" aria-hidden />}
          {abonniert ? "Abonniert" : "Abonnieren"}
        </button>
      </div>
    </div>
  );
}

export function AbosView() {
  const qc = useQueryClient();

  const { gremienQuery, subsQuery, sortiert, abos, anzahlAbos, sitzungenGesamt } = useCommitteeList();

  /* Welches Gremium gerade läutet. Nur beim Abonnieren, nicht beim Abbestellen
     — die Bewegung feiert die Zusage, und eine Glocke beim Abschalten hieße
     das Gegenteil von dem, was gerade passiert. */
  const [laeutet, setLaeutet] = useState<string | null>(null);
  useEffect(() => {
    if (!laeutet) return;
    const t = setTimeout(() => setLaeutet(null), 950);
    return () => clearTimeout(t);
  }, [laeutet]);

  const subMutation = useMutation({
    mutationFn: ({ committee, subscribed }: { committee: string; subscribed: boolean }) =>
      subscribed
        ? api.del("/subscriptions", { committee_name: committee })
        : api.post("/subscriptions", { committee_name: committee }),
    onSuccess: (_daten, { committee, subscribed }) => {
      if (!subscribed) setLaeutet(committee);
      qc.invalidateQueries({ queryKey: ["subscriptions"] });
    },
    onError: () => toast.error("Abo konnte nicht geändert werden."),
  });

  const HEADER_DESC =
    "Benachrichtigungen, sobald ein Gremium eine Tagesordnung veröffentlicht — "
    + "und noch einmal, wenn sie sich danach ändert.";

  // Without the subscriptions every committee would read "Abonnieren" and the
  // head "0 abonniert" — a claim, not a loading state.
  if (gremienQuery.isPending || subsQuery.isPending) {
    return (
      <div>
        <PageHeader title="Ausschuss-Abos" description={HEADER_DESC} />
        <div className="mt-6"><CardListSkeleton rows={4} /></div>
      </div>
    );
  }
  const failed = gremienQuery.isError ? gremienQuery
    : subsQuery.isError && !subsQuery.data ? subsQuery : null;
  if (failed) {
    return (
      <div>
        <PageHeader title="Ausschuss-Abos" description={HEADER_DESC} />
        <div className="mt-6">
          <ErrorState title={failed === gremienQuery
            ? "Ausschüsse konnten nicht geladen werden" : "Deine Abos konnten nicht geladen werden"}
            onRetry={() => void failed.refetch()} busy={failed.isFetching} />
        </div>
      </div>
    );
  }

  const toggle = (name: string, subscribed: boolean) =>
    subMutation.mutate({ committee: name, subscribed });

  return (
    <div className="@container">
      <PageHeader title="Ausschuss-Abos" description={HEADER_DESC} />

      {/* Abos ohne Zustellweg: Die Zahl darunter verspricht Meldungen, die
          nie ankämen. Die Zeile erscheint nur in diesem Fall. */}
      <MeldungenNachfrage className="mt-3" />

      <MeldungsMenge anzahlAbos={anzahlAbos} sitzungenGesamt={sitzungenGesamt} className="mt-3" />

      <KalenderAboKarte anzahlAbos={anzahlAbos} />

      {/* EINE Liste, nicht zwei nach Abo-Status getrennte. Getrennt sprang das
          Gremium beim Abonnieren in die obere Liste, und alles darunter
          verschob sich — man verlor die Stelle, an der man gerade war, und
          traf beim zweiten Klick etwas anderes (Tim, 28.08.2026). Die
          Reihenfolge hängt jetzt nur am Alltagsbezug und ändert sich durch
          einen Klick nie; dass etwas abonniert ist, sagt der Knopf. */}
      <div className="mt-7 flex items-baseline justify-between gap-3 font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-muted-foreground">
        <span>Gremien ({sortiert.length})</span>
        <span>{anzahlAbos} abonniert</span>
      </div>
      {/* Zwei Spalten, sobald das Blatt 576 px hergibt (Container-Query, nicht
          Fensterbreite — DESIGNSPRACHE §4), genau wie im Einrichtungs-
          Assistenten: Sechzehn Kacheln untereinander wären eine Reise, neben-
          einander sind sie ein Überblick. */}
      <div className="mt-2 grid gap-2 @xl:grid-cols-2 @[120rem]:grid-cols-3">
        {sortiert.map((d) => {
          const abonniert = abos.includes(d.name);
          return (
            <Kachel key={d.name} d={d} abonniert={abonniert}
              onToggle={() => toggle(d.name, abonniert)} busy={subMutation.isPending}
              laeutet={laeutet === d.name} />
          );
        })}
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-muted/60 px-4 py-3.5">
        <p className="text-[13.5px] text-muted-foreground">
          Nur ein bestimmtes Anliegen verfolgen? Lege dafür ein Thema an — wir durchsuchen jede neue Sitzung danach.
        </p>
        <Link href="/topics" className="whitespace-nowrap text-[13px] font-medium text-primary hover:underline">
          Zu Meinen Themen →
        </Link>
      </div>
    </div>
  );
}
