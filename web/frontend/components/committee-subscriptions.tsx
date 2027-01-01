"use client";

/** What the page "Ausschuss-Abos" and the tab "Gremien" share: the list of
 *  committees with their next session, what a choice means in reports, and the
 *  calendar subscription. */

import { useEffect, useState } from "react";
import { CalendarPlus, ChevronDown, ChevronUp, Link2, RefreshCw } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, formatDate, toast } from "@/components/ui";
import { api } from "@/lib/api";
import { committeeRank, shortCommittee } from "@/lib/committees";
import type { CommitteeDetail } from "@/lib/types";
import { cn, wochentagKurz } from "@/lib/utils";
import { vertrag } from "@/lib/vertrag";

/** Der Termin in zwei Längen — oder gar nicht.
 *
 *  Ohne Termin gibt es keine Zeile: Einen zu erfinden wäre schlimmer als
 *  keinen zu zeigen. Und ohne Uhrzeit bleibt es beim Datum; das Ratsinfo
 *  führt sie nicht immer.
 *
 *  Zwei Längen, weil die Zeile neben dem Knopf steht: Auf 390 px schnitt
 *  „MO 14.09.2026 · 17:00" genau die Uhrzeit ab — also die Angabe, für die
 *  die Zeile da ist. Kurz fällt das Jahr weg, das bei einem Termin in den
 *  nächsten Wochen ohnehin nichts beiträgt.
 */
export function terminText(d: CommitteeDetail): { kurz: string; lang: string } | null {
  if (!d.next_date) return null;
  const tag = wochentagKurz(d.next_date);
  const voll = formatDate(d.next_date);                 // 14.09.2026
  const ohneJahr = voll.split(".").slice(0, 2).join(".") + ".";
  const zeit = d.next_time ? ` · ${d.next_time.slice(0, 5)}` : "";
  const praefix = tag ? `${tag} ` : "";
  return { kurz: `${praefix}${ohneJahr}${zeit}`, lang: `${praefix}${voll}${zeit}` };
}

/** Sitzungen im Jahr → „ungefähr so viele Meldungen im Monat".
 *
 *  Bewusst gerundet und mit „≈": Die Zahl ist eine Erwartung aus den letzten
 *  zwölf Monaten, keine Zusage. Unter zwölf Sitzungen im Jahr wäre „0 im
 *  Monat" falsch — dann steht die Jahreszahl da, weil sie ehrlicher ist.
 */
export function meldungenText(sitzungen: number): string {
  if (sitzungen >= 12) {
    const n = Math.round(sitzungen / 12);
    return `≈ ${n} ${n === 1 ? "Meldung" : "Meldungen"} im Monat`;
  }
  return sitzungen === 1 ? "1 Meldung im Jahr" : `≈ ${sitzungen} Meldungen im Jahr`;
}

/** The committees one can subscribe to, everyday life first, and which are. */
export function useCommitteeList() {
  const gremienQuery = useQuery({
    queryKey: ["committees"],
    queryFn: () => api.get<{ committees: string[]; details?: CommitteeDetail[] }>("/council/committees"),
  });

  const subsQuery = useQuery({
    queryKey: ["subscriptions"],
    queryFn: () => vertrag.get("/subscriptions").then((d) => d.subscriptions),
  });

  const namen = Array.isArray(gremienQuery.data?.committees) ? gremienQuery.data.committees : [];
  const details = Array.isArray(gremienQuery.data?.details) ? gremienQuery.data!.details! : [];
  const abos = Array.isArray(subsQuery.data) ? subsQuery.data : [];

  /* Aus den Namen die Liste bauen, nicht aus `details`: Ein älteres Backend
     (native App auf altem Stand gegen neues Web, oder umgekehrt) liefert die
     Zusatzangaben noch nicht — dann fehlen Termin und Zahl, die Seite steht
     aber vollständig. */
  const perName = new Map(details.map((d) => [d.name, d]));
  const alle: CommitteeDetail[] = namen.map((n) =>
    perName.get(n) ?? { name: n, next_date: null, next_time: null, decisions_year: 0,
                        sessions_year: 0, subscribable: true })
    // What can never report a session is not on offer — unless it is already
    // subscribed: then it stays here so that it can be switched off.
    .filter((d) => d.subscribable !== false || abos.includes(d.name));

  // Alltagsbezug zuerst, wie im Einrichtungs-Assistenten (Design 28a/R3).
  const sortiert = alle.slice().sort((a, b) =>
    committeeRank(a.name) - committeeRank(b.name)
    || shortCommittee(a.name).localeCompare(shortCommittee(b.name), "de"));

  const anzahlAbos = sortiert.filter((d) => abos.includes(d.name)).length;
  // Was die aktuelle Auswahl an Post bedeutet — LIVE, nicht erst hinterher.
  // Am 08.09.2026 hatten vier Konten binnen fünfzehn Sekunden alle sechzehn
  // Ausschüsse abonniert; zwei davon bekamen rund zwanzig Mails und waren nie
  // wieder da. Kein Riegel, nur eine Zahl vor der Entscheidung.
  const sitzungenGesamt = sortiert
    .filter((d) => abos.includes(d.name))
    .reduce((summe, d) => summe + (d.sessions_year ?? 0), 0);
  return { gremienQuery, subsQuery, sortiert, abos, anzahlAbos, sitzungenGesamt };
}

/** What the current choice means in post. */
export function MeldungsMenge({ anzahlAbos, sitzungenGesamt, className }: { anzahlAbos: number; sitzungenGesamt: number; className?: string }) {
  if (anzahlAbos === 0) return null;
  return (
    <div className={cn("flex flex-wrap items-center gap-x-5 gap-y-2 rounded-[14px] border border-primary/20 bg-primary/[0.04] px-4 py-3", className)}>
      <div className="flex items-baseline gap-2">
        <span className="font-display text-[26px] font-extrabold leading-none tracking-tight tabular-nums text-foreground">
          {sitzungenGesamt >= 12 ? `≈ ${Math.round(sitzungenGesamt / 12)}` : "< 1"}
        </span>
        <span className="text-[13px] font-medium text-foreground">
          {sitzungenGesamt >= 12 && Math.round(sitzungenGesamt / 12) === 1 ? "Meldung" : "Meldungen"} im Monat
        </span>
      </div>
      <p className="min-w-0 flex-1 text-[12px] leading-snug text-muted-foreground">
        aus {anzahlAbos === 1 ? "einem Abo" : `${anzahlAbos} Abos`} · gerechnet aus den Sitzungen der letzten zwölf Monate ·
        höchstens zwei am Tag, zwischen 21 und 7 Uhr keine
      </p>
    </div>
  );
}

/** „Im Kalender abonnieren" — die Karte des Kalender-Abos.
 *
 *  Sie steht auf der Anzeigetafel (`hh-tafel`), weil sie das eine Besondere
 *  der Seite ist: Alles andere sind Schalter, das hier ist ein Weg nach
 *  draußen. Genau davor hatte Tim Bedenken (05.09.2026): Wer den Kalender
 *  hat, kommt vielleicht nie wieder. Deshalb sagt der Text, was jeder Termin
 *  mitbringt — die wichtigsten Punkte und den Link zu Tagesordnung, Vorlagen
 *  und Ergebnis — und der Feed hält das (`kern/calendar_feed.py`).
 *
 *  `webcal://` öffnet auf Telefon und Mac direkt den Abo-Dialog der
 *  Kalender-App; die https-Adresse ist zum Einfügen bei Google und Outlook.
 *  „Neue Adresse" ist absichtlich klein und fragt nach: Sie macht jeden
 *  bestehenden Kalender-Eintrag stumm.
 *
 *  Einmal groß, danach eine Zeile (Tim, 06.09.2026 — „nimmt immer extrem
 *  viel Platz weg"): Beim ersten Besuch steht die Karte ganz da, ab dem
 *  zweiten nur noch als schmaler Streifen, der sich per Klick öffnet. Gemerkt
 *  im Browser (`localStorage`), nicht im Konto — eine Sehgewohnheit, kein
 *  Zustand. Bis der Effekt gelaufen ist, steht der Streifen; so springt beim
 *  Wiederbesuch nichts. */
const LS_KALENDER_GESEHEN = "ratslotse.kalender-abo.gesehen";

export function KalenderAboKarte({ anzahlAbos, zu = false }: {
  anzahlAbos: number;
  /** Below the committees (`following/committees-tab.tsx`): the strip, also on
   *  the first visit. Otherwise the card stands above them. */
  zu?: boolean;
}) {
  const qc = useQueryClient();
  const [offen, setOffen] = useState(false);
  useEffect(() => {
    let gesehen = false;
    try {
      gesehen = localStorage.getItem(LS_KALENDER_GESEHEN) === "1";
      localStorage.setItem(LS_KALENDER_GESEHEN, "1");
    } catch { /* privates Fenster o. ä.: dann eben jedes Mal groß */ }
    setOffen(!gesehen && !zu);
  }, [zu]);
  const abo = useQuery({
    queryKey: ["calendar-subscription"],
    queryFn: () => vertrag.get("/calendar/subscription"),
  });
  const rotate = useMutation({
    mutationFn: () => vertrag.post("/calendar/subscription/rotate"),
    onSuccess: (daten) => {
      qc.setQueryData(["calendar-subscription"], daten);
      toast.success("Neue Kalender-Adresse erzeugt. Bitte einmal neu abonnieren.");
    },
    onError: () => toast.error("Die Adresse konnte nicht erneuert werden."),
  });

  const kopieren = async () => {
    if (!abo.data) return;
    try {
      await navigator.clipboard.writeText(abo.data.url);
      toast.success("Link kopiert.");
    } catch {
      toast.error("Link konnte nicht kopiert werden.");
    }
  };

  const umfang = anzahlAbos === 0
    ? `Ohne Ausschuss-Abo landen alle Sitzungen im Kalender. ${zu ? "Schalte oben Gremien ein" : "Abonniere unten Gremien"}, dann nur deren Termine – plus jede Sitzung, die eines deiner Themen berührt.`
    : `Im Kalender: die Sitzungen ${anzahlAbos === 1 ? "deines abonnierten Gremiums" : `deiner ${anzahlAbos} abonnierten Gremien`} – plus jede Sitzung, die eines deiner Themen berührt, mit Erinnerung am Vorabend.`;

  if (!offen) {
    // Der zugängliche Name heißt bewusst nicht „… abonnieren": Die
    // Gremien-Knöpfe darunter heißen „<Gremium> abonnieren", und wer den
    // ersten davon sucht (Tests, Screenreader-Sprungliste), soll nicht hier
    // landen.
    return (
      <button type="button" onClick={() => setOffen(true)} aria-expanded={false}
        aria-label="Kalender-Abo anzeigen"
        className="hh-tafel mt-6 flex w-full items-center gap-3 rounded-2xl border border-border bg-background px-4 py-3 text-left text-foreground transition-colors hover:bg-accent">
        <CalendarPlus className="h-4 w-4 shrink-0 text-primary" strokeWidth={2} aria-hidden />
        <span className="min-w-0 flex-1 truncate text-[14px] font-semibold">Im Kalender abonnieren</span>
        <span className="hidden text-[12px] text-muted-foreground @md:inline">Apple, Google, Outlook</span>
        <ChevronDown className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
      </button>
    );
  }

  return (
    <section className="hh-tafel mt-6 rounded-2xl border border-border bg-background p-4 text-foreground @xl:p-5"
      aria-labelledby="kalender-abo-titel">
      <div className="flex items-start gap-3">
        <span aria-hidden className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[12px] bg-primary text-primary-foreground">
          <CalendarPlus className="h-5 w-5" strokeWidth={2} />
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-muted-foreground">Kalender-Abo</p>
          <h2 id="kalender-abo-titel" className="text-[15px] font-semibold leading-snug">Im Kalender abonnieren</h2>
          <p className="mt-1 text-[13px] leading-snug text-muted-foreground">
            Deine Sitzungen in Apple Kalender, Google oder Outlook – jeder Termin mit den wichtigsten
            Punkten der Tagesordnung und dem Link zu Vorlagen und Ergebnis auf Ratslotse.
          </p>
        </div>
        <button type="button" onClick={() => setOffen(false)} aria-label="Kalender-Abo einklappen"
          className="-mr-1 -mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground">
          <ChevronUp className="h-4 w-4" aria-hidden />
        </button>
      </div>

      {abo.isPending && <p className="mt-4 text-[12px] text-muted-foreground">Kalender-Adresse wird geholt …</p>}
      {abo.isError && (
        <p className="mt-4 text-[12px] text-muted-foreground">
          Die Kalender-Adresse konnte nicht geladen werden.{" "}
          <button type="button" className="font-medium text-primary hover:underline" onClick={() => void abo.refetch()}>Noch einmal</button>
        </p>
      )}
      {abo.data && (
        <>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button asChild size="sm">
              <a href={abo.data.webcal_url}><CalendarPlus /> Kalender abonnieren</a>
            </Button>
            <Button type="button" variant="secondary" size="sm" onClick={() => void kopieren()}>
              <Link2 /> Link kopieren
            </Button>
          </div>
          <p className="mt-3 text-[12px] leading-snug text-muted-foreground">{umfang}</p>
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-muted-foreground">
            <span>Aktualisiert sich alle paar Stunden von selbst.</span>
            <button type="button" disabled={rotate.isPending}
              className="inline-flex items-center gap-1 font-medium text-primary hover:underline disabled:opacity-50"
              onClick={() => {
                if (window.confirm("Neue Kalender-Adresse erzeugen? Die bisherige hört auf zu funktionieren – jeder Kalender, der sie abonniert hat, bekommt dann keine Termine mehr.")) {
                  rotate.mutate();
                }
              }}>
              <RefreshCw className={"h-3 w-3" + (rotate.isPending ? " animate-spin" : "")} aria-hidden /> Neue Adresse
            </button>
          </div>
        </>
      )}
    </section>
  );
}
