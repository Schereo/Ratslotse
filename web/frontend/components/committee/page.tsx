/**
 * The page of one committee (`/council/archiv?gremium=…`): who sits in it,
 * what it decided, when it meets. Before 12/2026 the address showed a bare
 * list of sessions, and nothing here answered "who sits in the traffic
 * committee?". Server-rendered and the same for everyone, like the rest of
 * the council archive.
 */
import Link from "next/link";
import { CalendarDays, Gavel } from "lucide-react";
import { SitzungZeile, datumMitTag, heuteBerlin, zahl, type ArchivSitzung } from "@/components/archiv";
import { OutcomeDot } from "@/components/decision-ui";
import { Abschnitt, KICKER } from "@/components/person/bausteine";
import { Card } from "@/components/ui/card";
import { Punkt } from "@/components/wahlabend/bausteine";
import { committeeExplains, committeeImage } from "@/lib/committees";
import { committeeTitle, offices, seatSentence, type CommitteeGroup, type Office } from "@/lib/committee-page";
import type { CommitteeProfile } from "@/lib/page-data";
import { archivHref, decisionHref, personHref, sitzungHref, themaHref } from "@/lib/routes";
import type { DecisionOutcome } from "@/lib/types";
import { cn, formatDate } from "@/lib/utils";
import { CommitteeSeats } from "./seats";

/** So many sessions stand on the page; the rest is one click away by year. */
const SESSIONS = 6;

export function CommitteePage({ c, sessions, feed }: {
  c: CommitteeProfile; sessions: ArchivSitzung[]; feed?: React.ReactNode;
}) {
  const heute = heuteBerlin();
  const rand = c.topics.length > 0 || !!c.former_name;
  return (
    <div className="mx-auto max-w-[1216px] space-y-9">
      <Buehne c={c} sessions={sessions} heute={heute} />
      {c.groups.length > 0 && <Mitglieder c={c} />}
      {(sessions.length > 0 || rand) && (
        <div className={rand ? "grid gap-x-12 gap-y-9 breit:grid-cols-[1fr_300px]" : ""}>
          <div className="min-w-0 space-y-9">
            {c.decisions.length > 0 && <Beschluesse decisions={c.decisions} />}
            {sessions.length > 0 && <Sitzungen c={c} sessions={sessions} heute={heute} feed={feed} />}
          </div>
          {rand && (
            <div className="min-w-0 space-y-9">
              {c.topics.length > 0 && <Themen topics={c.topics} />}
              {c.former_name && (
                <Abschnitt id="frueher" titel="Früherer Name">
                  <p className="mt-2 text-sm">
                    <Link href={archivHref({ gremium: c.former_name })} prefetch={false} className="textlink">{c.former_name}</Link>
                  </p>
                </Abschnitt>
              )}
            </div>
          )}
        </div>
      )}
      {c.source_url && (
        <p className="text-meta text-muted-foreground">
          Quellen: <a href={c.source_url} target="_blank" rel="noreferrer" className="textlink">Besetzung im Ratsinformationssystem</a>
          {c.as_of && ` (Stand ${formatDate(c.as_of)})`} und Beschlüsse des Rats vom 02.11.2026.
        </p>
      )}
    </div>
  );
}

function Buehne({ c, sessions, heute }: { c: CommitteeProfile; sessions: ArchivSitzung[]; heute: string }) {
  const satz = seatSentence(c);
  const bild = committeeImage(c.name);
  const thema = committeeExplains(c.name);
  const chair = offices(c, "chair");
  const deputy = offices(c, "deputy");
  return (
    <header className="hh-tafel rounded-[18px] p-5 sm:p-8">
      <div className="grid items-center gap-x-10 gap-y-7 md:grid-cols-[1fr_auto]">
        <div className="min-w-0">
          <nav aria-label="Brotkrumen" className={KICKER}>
            <Link href={archivHref()} className="underline decoration-muted-foreground/40 underline-offset-2 hover:text-foreground">Rat und Ausschüsse</Link>
          </nav>
          <h1 className="mt-1.5 hyphens-auto font-display text-3xl font-bold leading-tight tracking-tight text-foreground [overflow-wrap:anywhere] sm:text-4xl">{committeeTitle(c.name)}</h1>
          {thema && <p className="mt-2 max-w-[52ch] text-quelle text-muted-foreground">{thema}</p>}
          <div className="mt-4 max-w-[56ch] space-y-2 text-lese text-foreground">
            {satz && <p>{satz}</p>}
            {chair.length > 0 && (
              <p>
                Den Vorsitz hat <Personen offices={chair} />
                {deputy.length > 0 && <>, {deputy.length > 1 ? "in Stellvertretung" : "die Stellvertretung"} <Personen offices={deputy} /></>}.
              </p>
            )}
            {!chair.length && deputy.length > 0 && <p>Stellvertretender Vorsitz: <Personen offices={deputy} />.</p>}
            {!satz && sessions.length > 0 && <p>{zeitraum(sessions)}</p>}
            {c.later_name && (
              <p>Heißt heute <Link href={archivHref({ gremium: c.later_name })} prefetch={false} className="textlink">{c.later_name}</Link>.</p>
            )}
          </div>
          <Termin c={c} sessions={sessions} heute={heute} />
        </div>
        {c.groups.length > 0 ? (
          <div className="flex justify-center md:w-[320px] md:justify-end"><CommitteeSeats c={c} /></div>
        ) : bild && (
          // eslint-disable-next-line @next/next/no-img-element -- 256 px, already WebP
          <img src={bild} alt="" width={136} height={136} className="hidden rounded-full md:block" />
        )}
      </div>
    </header>
  );
}

function Personen({ offices: liste }: { offices: Office[] }) {
  return liste.map((o, i) => (
    <span key={o.slug}>
      {i > 0 && (i === liste.length - 1 ? " und " : ", ")}
      <Link href={personHref(o.slug)} prefetch={false} className="textlink">{o.name}</Link> ({o.group})
    </span>
  ));
}

/** "Tagte von 2013 bis 2021." — for a committee without members today. The
 *  archive starts in 2006, so a committee may be older than its first row. */
function zeitraum(sessions: ArchivSitzung[]): string {
  const bis = sessions[0].session_date.slice(0, 4);
  const von = sessions[sessions.length - 1].session_date.slice(0, 4);
  if (von === bis) return `Tagte ${von}.`;
  return von === "2006" ? `Tagte bis ${bis}.` : `Tagte von ${von} bis ${bis}.`;
}

/** The next session, or without a date the latest one. */
function Termin({ c, sessions, heute }: { c: CommitteeProfile; sessions: ArchivSitzung[]; heute: string }) {
  const n = c.next_session;
  const letzte = sessions.find((s) => s.session_date.slice(0, 10) < heute);
  if (!n && (!letzte || !c.groups.length)) return null;
  const ksinr = n ? n.ksinr : letzte?.ksinr;
  const text = (
    <>
      <CalendarDays aria-hidden className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
      <span>
        <span className="text-muted-foreground">{n ? "Nächste Sitzung" : "Letzte Sitzung"}</span>{" "}
        <span className="font-medium">
          {datumMitTag(n ? n.session_date : letzte!.session_date)}{n?.session_time && `, ${n.session_time} Uhr`}
        </span>
        {/* The street stands on the session page. */}
        {n?.location && <span className="text-muted-foreground"> · {n.location.split(",")[0]}</span>}
      </span>
    </>
  );
  const form = "mt-5 inline-flex min-h-11 items-start gap-2.5 rounded-[10px] border border-border bg-card px-4 py-2.5 text-sm text-foreground";
  return ksinr
    ? <Link href={sitzungHref(ksinr)} prefetch={false} className={cn(form, "transition-colors hover:bg-accent")}>{text}</Link>
    : <p className={form}>{text}</p>;
}

function Mitglieder({ c }: { c: CommitteeProfile }) {
  // The council: groups of one to thirteen. Side by side they would leave
  // holes, so each gets a row of its own with the names across.
  const gross = c.groups.some((g) => g.seats > 5);
  return (
    <Abschnitt id="mitglieder" titel="Mitglieder">
      <Card className="mt-3 p-5 sm:p-6">
        <div className={gross ? "divide-y divide-border" : "grid gap-x-8 gap-y-6 sm:grid-cols-2 breit:grid-cols-3"}>
          {c.groups.map((g) => <Gruppe key={g.key} g={g} quer={gross} />)}
        </div>
        {(c.others.length > 0 || c.advisory.length > 0) && (
          <dl className="mt-6 space-y-3 border-t border-border pt-4 text-sm">
            {c.others.length > 0 && (
              <div>
                <dt className="text-meta text-muted-foreground">Stimmen außerdem ab</dt>
                <dd className="mt-0.5 text-foreground">
                  {c.others.map((o) => `${o.seats} ${o.label}`).join(", ")}{c.note && `. ${c.note}`}
                </dd>
              </div>
            )}
            {c.advisory.length > 0 && (
              <div>
                <dt className="text-meta text-muted-foreground">Beraten ohne Stimme mit</dt>
                <dd className="mt-0.5 text-foreground">
                  {c.advisory.map((a, i) => (
                    <span key={a.slug}>
                      {i > 0 && ", "}
                      <Link href={personHref(a.slug)} prefetch={false} className="textlink">{a.name}</Link>{a.faction && ` (${a.faction})`}
                    </span>
                  ))}
                </dd>
              </div>
            )}
          </dl>
        )}
      </Card>
    </Abschnitt>
  );
}

/** One faction. `quer`: its name on the left, its members in columns beside
 *  it. */
function Gruppe({ g, quer }: { g: CommitteeGroup; quer: boolean }) {
  return (
    <section className={quer ? "gap-x-6 py-3 first:pt-0 last:pb-0 breit:grid breit:grid-cols-[13rem_1fr]" : undefined}>
      <h3 className={cn("flex items-center gap-2 text-sm font-semibold text-foreground", quer ? "min-h-9 breit:self-start" : "border-b border-border pb-1.5")}>
        <Punkt color={g.color} dark={g.color_dark} /> {g.name}
        {g.seats > 1 && <span className="font-normal tabular-nums text-muted-foreground">{g.seats}</span>}
      </h3>
      <ul className={quer ? "grid grid-cols-2 gap-x-4 sm:grid-cols-3 breit:grid-cols-4" : "mt-1"}>
        {g.members.map((m) => (
          <li key={m.slug} className={cn("flex min-h-9 flex-wrap content-start items-center gap-x-2.5", quer && m.role && "pb-1.5")}>
            <Link href={personHref(m.slug)} prefetch={false}
              className="py-1.5 text-quelle text-foreground underline-offset-4 [overflow-wrap:anywhere] hover:text-primary hover:underline">{m.name}</Link>
            {m.role && (
              <span className="inline-flex items-center gap-1 whitespace-nowrap text-xs font-medium text-signal-ink">
                <Gavel aria-hidden className="h-3 w-3 shrink-0" />{m.role === "chair" ? "Vorsitz" : "stellv. Vorsitz"}
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Beschluesse({ decisions }: { decisions: CommitteeProfile["decisions"] }) {
  return (
    <Abschnitt id="beschluesse" titel="Wichtige Beschlüsse">
      <Card className="mt-3 p-1.5">
        <ul className="divide-y divide-border/60">
          {decisions.map((d) => (
            <li key={d.id}>
              <Link href={decisionHref(d.id)} prefetch={false}
                className="block rounded-lg px-3 py-2.5 transition-colors hover:bg-muted">
                <span className="block text-quelle font-medium text-foreground [overflow-wrap:anywhere]">{d.title}</span>
                <span className="mt-0.5 flex flex-wrap items-center gap-x-2.5 text-meta text-muted-foreground">
                  <OutcomeDot outcome={d.outcome as DecisionOutcome} /> {formatDate(d.session_date)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </Abschnitt>
  );
}

function Sitzungen({ c, sessions, heute, feed }: {
  c: CommitteeProfile; sessions: ArchivSitzung[]; heute: string; feed?: React.ReactNode;
}) {
  const jahre = [...new Set(sessions.map((s) => Number(s.session_date.slice(0, 4))))];
  return (
    <Abschnitt id="sitzungen" titel="Sitzungen" neben={(
      <span className="inline-flex flex-wrap items-center gap-x-3">
        <span>{zahl(sessions.length)} seit {jahre[jahre.length - 1]}</span>{feed}
      </span>
    )}>
      <Card className="mt-3 p-1.5">
        <ul className="divide-y divide-border/60">
          {sessions.slice(0, SESSIONS).map((s) => <SitzungZeile key={s.ksinr} s={s} mitGremium={false} heute={heute} />)}
        </ul>
      </Card>
      {sessions.length > SESSIONS && (
        <nav aria-label="Sitzungen nach Jahr" className="mt-3 flex flex-wrap gap-1.5">
          {jahre.map((j) => (
            <Link key={j} href={archivHref({ gremium: c.name, jahr: j })} prefetch={false}
              className="inline-flex min-h-8 items-center rounded-full border border-border bg-card px-2.5 text-meta tabular-nums text-foreground hover:bg-muted">
              {j}
            </Link>
          ))}
        </nav>
      )}
    </Abschnitt>
  );
}

function Themen({ topics }: { topics: CommitteeProfile["topics"] }) {
  return (
    <Abschnitt id="themen" titel="Häufige Themen" neben="letzte zwei Jahre">
      <ul className="mt-2 divide-y divide-border">
        {topics.map((t) => (
          <li key={t.slug}>
            <Link href={themaHref(t.slug)} prefetch={false}
              className="flex min-h-11 items-center justify-between gap-3 py-2 text-sm text-foreground hover:text-primary">
              <span className="min-w-0 [overflow-wrap:anywhere]">{t.name}</span>
              <span className="shrink-0 text-meta tabular-nums text-muted-foreground">{t.sessions} Sitzungen</span>
            </Link>
          </li>
        ))}
      </ul>
    </Abschnitt>
  );
}
