"use client";

import { Fragment, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { ScrollZeile } from "@/components/ui/scroll-zeile";
import { api } from "@/lib/api";
import { shortCommittee } from "@/lib/committees";
import { beforeCouncil, speechGroups, type SpeechItem } from "@/lib/person-page";
import { decisionHref, sitzungHref } from "@/lib/routes";
import type { MemberDetail } from "@/lib/types";
import { cn, formatDate } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";
import { Abschnitt, KICKER } from "./bausteine";

const ART: Record<string, string> = {
  inquiry: "Anfrage", citizen_question: "Einwohnerfrage", pledge: "Zusage",
};
/** Groups shown at first; the profile brings ten speeches. */
const ZUERST = 6;
/** Committees offered as filters at first — twelve buttons stood taller than
 *  the first speech. */
const FILTER_ZUERST = 5;

function Beitrag({ w }: { w: SpeechItem }) {
  const [offen, setOffen] = useState(false);
  const lang = w.text.length > 420;
  const art = ART[w.kind ?? ""];
  return (
    <div className="mt-1.5">
      <p className={cn("whitespace-pre-wrap text-[15px] leading-relaxed text-foreground", !offen && lang && "line-clamp-5")}>
        {art && <span className="font-medium">{art}: </span>}{w.text}
      </p>
      {lang && (
        <button type="button" onClick={() => setOffen((v) => !v)} aria-expanded={offen}
          className="mt-0.5 min-h-6 text-sm font-medium text-primary hover:underline">
          {offen ? "Weniger anzeigen" : "Ganzen Beitrag anzeigen"}
        </button>
      )}
    </div>
  );
}

function Gruppe({ items }: { items: SpeechItem[] }) {
  const w = items[0];
  return (
    <li className="py-5 first:pt-4">
      <p className={KICKER}>{formatDate(w.session_date ?? "")} · {shortCommittee(w.committee ?? "")}</p>
      <h3 className="mt-1 text-quelle font-semibold leading-snug text-foreground [overflow-wrap:anywhere]">
        {/* What came of it — the decision where there is one, else the session. */}
        <Link href={w.decision_id ? decisionHref(w.decision_id) : sitzungHref(w.ksinr)} prefetch={false}
          className="group/titel hover:text-primary">
          {w.title}
          <ArrowRight aria-hidden className="ml-1.5 inline h-4 w-4 align-[-2px] text-primary transition-transform group-hover/titel:translate-x-0.5" />
        </Link>
      </h3>
      {items.map((x, i) => <Beitrag key={i} w={x} />)}
    </li>
  );
}

/** What somebody said, latest first, filterable by committee. The first page
 *  comes with the profile; "more" and a filter ask the backend. */
export function Speeches({ slug, first, total: all, committees, since, before }: {
  slug: string; first: SpeechItem[]; total: number; committees: { committee: string; n: number }[];
  /** First day in the council, and where the person sat before it. */
  since?: string | null; before?: MemberDetail["before_council"];
}) {
  const [items, setItems] = useState(first);
  const [sichtbar, setSichtbar] = useState(ZUERST);
  const [committee, setCommittee] = useState("");
  const [total, setTotal] = useState(all);
  const [alleFilter, setAlleFilter] = useState(false);
  const [laedt, setLaedt] = useState(false);
  const [fehler, setFehler] = useState<(() => void) | null>(null);

  const laden = async (gremium: string, ab: number) => {
    setLaedt(true);
    setFehler(null);
    try {
      const p = new URLSearchParams({ offset: String(ab), limit: "20" });
      if (gremium) p.set("committee", gremium);
      const b = await api.get<ApiAntwort<"/council/person/{slug}/speeches">>(`/council/person/${encodeURIComponent(slug)}/speeches?${p}`);
      setItems((alt) => (ab === 0 ? b.items : [...alt, ...b.items]) as SpeechItem[]);
      setTotal(b.total);
    } catch {
      setFehler(() => () => void laden(gremium, ab));
    } finally {
      setLaedt(false);
    }
  };
  const filtern = (gremium: string) => {
    setCommittee(gremium);
    setSichtbar(ZUERST);
    void laden(gremium, 0);
  };

  const gremien = alleFilter || committees.length <= FILTER_ZUERST + 1 ? committees : committees.slice(0, FILTER_ZUERST);
  const gruppen = speechGroups(items);
  const gezeigt = gruppen.slice(0, sichtbar);
  // Speeches older than the seat would otherwise look like somebody else's.
  const davor = beforeCouncil(before, committee);
  const abHier = since && davor.length ? gezeigt.findIndex((g) => (g.items[0].session_date ?? since) < since) : -1;
  const gezeigteBeitraege = gezeigt.reduce((s, g) => s + g.items.length, 0);
  const mehr = () => {
    setSichtbar((n) => n + 12);
    if (gruppen.length <= sichtbar + 12 && items.length < total) void laden(committee, items.length);
  };

  return (
    <Abschnitt id="beitraege" titel="Aus den Protokollen" neben={`${all.toLocaleString("de-DE")} ${all === 1 ? "Wortbeitrag" : "Wortbeiträge"}`}>
      {committees.length > 1 && (
        <ScrollZeile role="group" aria-label="Nach Gremium filtern" className="-mx-1 mt-3 flex gap-1.5 px-1 py-0.5 sm:flex-wrap">
          {[{ committee: "", n: all }, ...gremien].map((g) => (
            <button key={g.committee} type="button" aria-pressed={committee === g.committee} disabled={laedt}
              onClick={() => committee !== g.committee && filtern(g.committee)} title={g.committee || undefined}
              className={cn("inline-flex min-h-8 shrink-0 items-center gap-1.5 rounded-full border px-3 text-sm transition-colors",
                committee === g.committee ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card text-foreground hover:bg-muted")}>
              {g.committee ? shortCommittee(g.committee) : "Alle"}
              <span className={cn("tabular-nums", committee !== g.committee && "text-muted-foreground")}>{g.n.toLocaleString("de-DE")}</span>
            </button>
          ))}
          {gremien.length < committees.length && (
            <button type="button" onClick={() => setAlleFilter(true)}
              className="inline-flex min-h-8 shrink-0 items-center px-2 text-sm font-medium text-primary hover:underline">
              {committees.length - gremien.length} weitere
            </button>
          )}
        </ScrollZeile>
      )}
      <ul className={cn("mt-1 divide-y divide-border", laedt && "liste-laedt")} aria-busy={laedt}>
        {gezeigt.map((g, i) => (
          <Fragment key={`${g.key}-${i}`}>
            {i === abHier && (
              <li className="pb-4 pt-6">
                <p className="font-display text-base font-semibold text-foreground">Vor dem Einzug in den Rat</p>
                {davor.map((d) => <p key={d} className="mt-0.5 text-sm text-muted-foreground">{d}</p>)}
              </li>
            )}
            <Gruppe items={g.items} />
          </Fragment>
        ))}
      </ul>
      {gezeigteBeitraege < total && !fehler && (
        <button type="button" disabled={laedt} onClick={mehr}
          className="min-h-11 w-full rounded-[10px] border border-border bg-card text-sm font-medium transition-colors hover:bg-muted disabled:opacity-60">
          {laedt ? "Wird geladen …" : `Mehr anzeigen (noch ${(total - gezeigteBeitraege).toLocaleString("de-DE")})`}
        </button>
      )}
      {fehler && (
        <p role="alert" className="mt-2 text-sm text-signal-ink">
          Konnte nicht geladen werden.{" "}
          <button type="button" onClick={fehler} className="min-h-6 font-medium underline">Nochmal versuchen</button>
        </p>
      )}
      <p className="mt-3 text-meta text-muted-foreground">
        Die Protokolle geben Wortbeiträge sinngemäß wieder; nicht jede Wortmeldung steht darin.
      </p>
    </Abschnitt>
  );
}
