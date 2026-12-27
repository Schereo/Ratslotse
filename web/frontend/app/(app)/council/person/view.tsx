"use client";

import { useEffect } from "react";
import { notFound } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, ArrowRight, Users } from "lucide-react";
import type { MemberDetail, PersonProfil, VerwaltungDetail } from "@/lib/types";
import { DetailSkeleton, formatDate } from "@/components/ui";
import { AffiliationBadge, PartyBadge } from "@/components/decision-ui";
import { AbrufFehler } from "@/components/abruf-fehler";
import { AbweichendeZugehoerigkeit, useGewaehlt, type Gewaehlt, type GewaehlterRat } from "@/components/neuer-rat";
import { Abschnitt } from "@/components/person/bausteine";
import { PersonHero } from "@/components/person/hero";
import { CommitteePath } from "@/components/person/path";
import { Speeches } from "@/components/person/speeches";
import { OwnPageNote, OwnWords } from "@/components/person/statement";
import { istNichtGefunden } from "@/lib/api";
import { shortCommittee } from "@/lib/committees";
import { risPerson } from "@/lib/ris";
import { chairSentence, mandateSentence, pastSentence, showsOwnPageNote, type CouncilSeat, type Statement } from "@/lib/person-page";
import { personHref, ratsmitgliederHref, sitzungHref } from "@/lib/routes";
import { useFetch, type Initial } from "@/lib/use-fetch";
import type { ApiAntwort } from "@/lib/vertrag";
import { cn } from "@/lib/utils";
import { useZurueck } from "@/lib/zurueck";

type StatementAnswer = ApiAntwort<"/council/person/{slug}/statement">;

/** What the server knows about the page before the profile is there
 *  (`page.tsx`): the same for guests and accounts. */
export type PersonContext = {
  /** Today in Oldenburg — from the server, so both renders draw the same bars. */
  today: string;
  seat: CouncilSeat | null;
  /** Start of the council term in office; `null` before one began. */
  termStart: string | null;
  /** Committees with a page of their own (`/council/archiv?gremium=`). */
  committees: string[];
};

const zahl = (n: number) => n.toLocaleString("de-DE");
const jahr = (iso: string) => iso.slice(0, 4);
const mengen = (n: number | undefined, eins: string, viele: string) => (n ? [{ n, label: n === 1 ? eins : viele }] : []);

function PersonInner({ slug, initial, statement: ersteAngaben, context }: Props) {
  const { data, loading, error, refetch } = useFetch<PersonProfil>(slug ? `/council/person/${slug}` : null,
    // Still: Die Seite zeigt den Fehler selbst (<AbrufFehler>) — der Toast
    // daneben sagte denselben Satz ein zweites Mal.
    { quiet: true, initial: initial ?? undefined });
  const angaben = useFetch<StatementAnswer>(slug ? `/council/person/${slug}/statement` : null,
    { quiet: true, initial: ersteAngaben ?? undefined });

  // Eine Person kann in den Anwesenheitslisten unter zwei Namensformen stehen;
  // das Backend liefert für beide dasselbe Profil und nennt in `slug` die
  // aktuelle Adresse. Die Zeile korrigiert nur die Adressleiste — der alte Link
  // funktioniert weiter, aber wer von hier aus teilt, teilt die aktuelle
  // Adresse. Ohne Router-Navigation, damit die Seite nicht neu lädt.
  const kanon = data?.slug ?? null;
  useEffect(() => {
    if (kanon && slug && kanon !== slug) {
      window.history.replaceState(null, "", personHref(kanon));
    }
  }, [kanon, slug]);

  // Der gewählte Rat (Ratswahl 2026): Wer neu gewählt ist, steht bis zur
  // ersten Sitzung in keinem Protokoll und hätte sonst keine Seite; bei allen
  // anderen kommen Wahlbereich, Stimmen und Beruf von hier.
  const { data: gewaehlt, laedt: gewaehltLaedt } = useGewaehlt<Gewaehlt>(slug);

  if (loading || gewaehltLaedt) return <DetailSkeleton />;
  if (!data && !gewaehlt) {
    if (error && !istNichtGefunden(error)) return <AbrufFehler error={error} onRetry={refetch} was="Dieses Profil" />;
    notFound();
  }
  return <Profil data={data} gewaehlt={gewaehlt} context={context}
    statement={angaben.data?.statement ?? null} />;
}

function Profil({ data, gewaehlt, statement, context }: {
  data: PersonProfil | null; gewaehlt: Gewaehlt | null; statement: Statement | null; context: PersonContext;
}) {
  const { zeigen: zeigeZurueck, zurueck } = useZurueck();
  const member = data && data.type !== "administration" ? data : null;
  const amt = data?.type === "administration" ? data : null;
  const name = (data ?? gewaehlt)?.name ?? "";
  const slug = (data ?? gewaehlt)?.slug ?? "";
  const { seat } = context;
  const recent = member?.recent.slice(0, 5) ?? [];
  const wechsel = member && member.faction_timeline.length > 1 ? member.faction_timeline : [];
  const reden = data?.speeches_total ?? 0;
  const rand = recent.length > 0 || wechsel.length > 0 || !!seat?.others.length;

  return (
    <div className={cn("mx-auto space-y-9", rand || seat ? "max-w-[1216px]" : "max-w-4xl")}>
      <div>
        {zeigeZurueck && (
          <button type="button" onClick={() => zurueck(ratsmitgliederHref)} className="mb-3 inline-flex min-h-8 items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
            <ArrowLeft aria-hidden className="h-4 w-4" /> Zurück
          </button>
        )}
        {amt ? <AmtHero data={amt} />
          : member?.kind === "advisory" && !gewaehlt ? <BeratendHero data={member} />
          : <RatHero data={member} gewaehlt={gewaehlt} context={context} name={name} />}
      </div>

      {statement && <OwnWords s={statement} name={name} slug={slug} />}

      {member && <CommitteePath data={member} today={context.today} pages={context.committees} />}

      {!data && (
        <p className="text-hinweis text-muted-foreground">
          Ausschüsse, Sitzungen und Wortbeiträge stehen hier, sobald die ersten Protokolle vorliegen.
        </p>
      )}

      {(reden > 0 || rand) && (
        <div className={rand && reden > 0 ? "grid gap-x-12 gap-y-8 breit:grid-cols-[1fr_300px]" : ""}>
          {data && reden > 0 && (
            <div className="min-w-0">
              <Speeches slug={slug} first={data.speeches ?? []} total={reden} committees={data.speeches_committees ?? []}
                since={member?.active_from} before={member?.before_council} />
            </div>
          )}
          {rand && (
            // Beside a long list of speeches the column stays in view.
            <div className={cn("min-w-0 space-y-8", reden > 0 && "breit:sticky breit:top-20 breit:self-start")}>
              {recent.length > 0 && <LetzteSitzungen recent={recent} gesamt={member?.n_sessions ?? 0} />}
              {wechsel.length > 0 && <Zugehoerigkeit phasen={wechsel} />}
              {seat && seat.others.length > 0 && <GleicheListe seat={seat} />}
            </div>
          )}
        </div>
      )}

      {showsOwnPageNote(gewaehlt?.list_short ?? member?.party) && <OwnPageNote slug={slug} name={name} statement={statement} />}
      <p className="text-meta text-muted-foreground">
        Quellen: Protokolle und {member?.ris
          ? <a href={risPerson(member.ris.kpenr)} target="_blank" rel="noreferrer" className="textlink">Eintrag im Ratsinformationssystem</a>
          : "Ratsinformationssystem"} der Stadt Oldenburg
        {gewaehlt && ", Wahlergebnis und amtliche Bekanntmachung der Wahlvorschläge 2026"}.
      </p>
    </div>
  );
}

function RatHero({ data, gewaehlt: g, context, name }: {
  data: MemberDetail | null; gewaehlt: Gewaehlt | null; context: PersonContext; name: string;
}) {
  const { seat, termStart } = context;
  const zug = data?.current_affiliation ?? (data?.faction_timeline.at(-1) ?? null);
  // In office: elected into the running term, or (without an election in
  // force) an open seat in the council information system.
  const imAmt = termStart ? !!seat : !!data?.ris?.memberships.some((m) => m.committee === "Rat" && !m.valid_until);
  const kicker = imAmt ? null : g ? "Gewählt" : "Früher im Rat";
  const vorsitz = chairSentence(data?.ris ?? null);
  const wahljahr = termStart ? Number(jahr(termStart)) : null;
  return (
    <PersonHero kicker={kicker} name={name} seat={seat}
      figures={imAmt || g ? [] : [
        ...mengen(data?.committees.find((c) => c.committee === "Rat")?.n, "Ratssitzung", "Ratssitzungen"),
        ...mengen(data?.speeches_total, "Wortbeitrag", "Wortbeiträge"),
      ]}
      line={g ? [g.occupation, g.born ? `Jahrgang ${g.born}` : null].filter(Boolean).join(", ") : null}
      badge={g?.affiliation ? null : zug
        ? <AffiliationBadge label={zug.label} kind={zug.kind} parties={zug.parties} />
        : g ? <PartyBadge party={g.list_short} /> : data?.party ? <PartyBadge party={data.party} /> : null}>
      <p>{imAmt && g && wahljahr ? mandateSentence(g, wahljahr) : g ? wahlSatz(g, wahljahr ?? 2026) : pastSentence(data)}</p>
      {vorsitz && <p>{vorsitz}</p>}
      {g?.mandate === "successor" && <Vorgaenger name={g.name} />}
      {g?.affiliation && <p className="text-hinweis"><AbweichendeZugehoerigkeit a={g.affiliation} /></p>}
    </PersonHero>
  );
}

/** Whoever moves up does so for somebody: that is written in the list of
 *  changes, not with the person. */
function Vorgaenger({ name }: { name: string }) {
  const v = useGewaehlt<GewaehlterRat>().data?.vacancies.find((x) => x.successor === name);
  if (!v) return null;
  return (
    <p className="text-hinweis">
      Anstelle von {v.name}: {v.reason}
      {v.source && <> (<a href={v.source} target="_blank" rel="noreferrer" className="text-primary underline underline-offset-2">Quelle</a>)</>}.
    </p>
  );
}

/** "2026 im Wahlbereich Nordwest gewählt, mit 1.172 Personenstimmen." */
function wahlSatz(g: Gewaehlt, wahljahr: number): string {
  if (g.mandate === "successor") return `${wahljahr} im Wahlbereich ${g.area_name} nachgerückt.`;
  return `${wahljahr} im Wahlbereich ${g.area_name} gewählt${g.votes != null ? `, mit ${zahl(g.votes)} Personenstimmen` : ""}.`;
}

function BeratendHero({ data }: { data: MemberDetail }) {
  const von = data.active_from && jahr(data.active_from), bis = data.active_to && jahr(data.active_to);
  return (
    <PersonHero kicker="Beratendes Mitglied" name={data.name}
      figures={[mengen(data.n_sessions, "Sitzung", "Sitzungen"), mengen(data.speeches_total, "Wortbeitrag", "Wortbeiträge")].flat()}
      badge={(
        <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-0.5 text-sm font-medium text-foreground">
          <Users className="h-3.5 w-3.5 text-muted-foreground" aria-hidden />
          {data.organisation ?? "Ohne Ratsmandat"}
        </span>
      )}>
      <p>{von === bis ? von : `Von ${von} bis ${bis}`} beratend in Ausschüssen.</p>
    </PersonHero>
  );
}

/** Verwaltungsleute mit erkanntem Amt (Tims Wunsch 19.08.): kein Mandat, also
 *  keine Fraktion, kein Vorsitz und keine Gremien. Das Ratsinformationssystem
 *  führt keine Amtszeiten der Verwaltung — belegt ist nur, seit wann jemand
 *  in den Anwesenheitslisten steht. */
function AmtHero({ data }: { data: VerwaltungDetail }) {
  return (
    <PersonHero kicker="Stadtverwaltung" name={data.name} line={data.role}>
      {data.von && (
        <p>{data.aktiv
          ? `Nimmt seit ${data.von} für die Stadtverwaltung an Sitzungen teil.`
          : `Hat ${data.von === data.bis ? data.von : `von ${data.von} bis ${data.bis}`} für die Stadtverwaltung an Sitzungen teilgenommen.`}</p>
      )}
    </PersonHero>
  );
}

function LetzteSitzungen({ recent, gesamt }: { recent: MemberDetail["recent"]; gesamt: number }) {
  return (
    <Abschnitt id="sitzungen" titel="Zuletzt dabei" neben={`${zahl(gesamt)} ${gesamt === 1 ? "Sitzung" : "Sitzungen"}`}>
      <ul className="mt-2 divide-y divide-border">
        {recent.map((r) => (
          <li key={r.ksinr}>
            <Link href={sitzungHref(r.ksinr)} prefetch={false} className="group flex min-h-11 items-center justify-between gap-3 text-sm text-foreground hover:text-primary">
              <span className="min-w-0" title={r.committee}>{shortCommittee(r.committee)}</span>
              <span className="shrink-0 tabular-nums text-muted-foreground">{formatDate(r.session_date)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Abschnitt>
  );
}

function Zugehoerigkeit({ phasen }: { phasen: MemberDetail["faction_timeline"] }) {
  return (
    <Abschnitt id="zugehoerigkeit" titel="Fraktionen und Gruppen">
      <ol className="mt-3 space-y-2.5">
        {phasen.map((f) => (
          <li key={`${f.label}-${f.first}`} className="flex items-center justify-between gap-3">
            <AffiliationBadge label={f.label} kind={f.kind} parties={f.parties} />
            <span className="shrink-0 text-sm tabular-nums text-muted-foreground">
              {jahr(f.first) === jahr(f.last) ? jahr(f.first) : `${jahr(f.first)}–${jahr(f.last)}`}
            </span>
          </li>
        ))}
      </ol>
    </Abschnitt>
  );
}

function GleicheListe({ seat }: { seat: CouncilSeat }) {
  return (
    <Abschnitt id="mitgewaehlt" titel={`Auch über die Liste ${seat.electedOn} gewählt`}>
      <ul className="mt-2 flex flex-wrap gap-x-4">
        {seat.others.map((p) => (
          <li key={p.slug}>
            <Link href={personHref(p.slug)} prefetch={false} className="inline-flex min-h-8 items-center text-sm text-primary hover:underline">{p.name}</Link>
          </li>
        ))}
      </ul>
      <Link href={ratsmitgliederHref} className="mt-2 inline-flex min-h-8 items-center gap-1.5 text-sm font-medium text-foreground hover:text-primary">
        Alle Ratsmitglieder <ArrowRight aria-hidden className="h-4 w-4" />
      </Link>
    </Abschnitt>
  );
}

type Props = {
  slug: string | null;
  initial?: Initial<PersonProfil> | null;
  statement?: Initial<StatementAnswer>;
  context: PersonContext;
};

/** The slug comes from the page (the server reads the address), not from
 *  `useSearchParams`: that hook needs a Suspense boundary, and a boundary
 *  this size reaches a crawler as a hidden block (components/page-frame.tsx).
 *  `initial` is the profile the server already has, for guests. */
export default function PersonPage(props: Props) {
  return <PersonInner key={props.slug ?? ""} {...props} />;
}
