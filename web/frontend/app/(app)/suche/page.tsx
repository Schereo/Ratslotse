import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { GrosseThemen } from "@/components/grosse-themen";
import { KICKER, SuchFeld, TITEL, zahl } from "@/components/archiv";
import { OutcomeDot } from "@/components/decision-ui";
import { PageFrame } from "@/components/page-frame";
import { JsonLd } from "@/components/server-page";
import { Card, EmptyState } from "@/components/ui/card";
import { shortCommittee } from "@/lib/committees";
import { isAnonymous, loadAppConfig, loadPublicSearch, type PublicSearch } from "@/lib/page-data";
import { archivHref, decisionHref, sucheHref, themaHref } from "@/lib/routes";
import { websiteJsonLd } from "@/lib/structured-data";
import type { DecisionOutcome } from "@/lib/types";
import { formatDate } from "@/lib/utils";
import { VorgangTreffer } from "./matter-results";

/**
 * The search without an account: keywords over the decisions of the council
 * and its committees, newest first, plus the topic pages whose name matches.
 *
 * **Why it exists (12/2026).** The search of the app needs an account, so an
 * agent asked "what did Oldenburg decide about X" had no address to fill in,
 * and a guest who landed on a decision could not look for the next one.
 * `/suche?q=…` is that address (`llms.txt` and the `SearchAction` in the
 * JSON-LD name it).
 *
 * **With the flag `suche-vorgaenge`** the hits look like those of the search in
 * the app: one card per matter (`matter-results.tsx`).
 *
 * **Deliberately plain.** No filters, no AI answer — that stays the reason for
 * an account. Result pages say `noindex`: search engines follow their links to
 * the decisions but do not list a page per query.
 */
type Props = { searchParams: Promise<{ q?: string | string[]; seite?: string | string[]; sortierung?: string | string[] }> };

/** The backend pages no further (`offset` up to 2,000). */
const LETZTE_SEITE = 100;

async function anfrage(searchParams: Props["searchParams"]): Promise<{ q: string; seite: number; wichtigste: boolean }> {
  const raw = await searchParams;
  const eins = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
  const q = eins(raw.q).split(/\s+/).filter(Boolean).join(" ").slice(0, 200);
  const seite = Math.min(Math.max(Number.parseInt(eins(raw.seite), 10) || 1, 1), LETZTE_SEITE);
  return { q, seite, wichtigste: eins(raw.sortierung) === "wichtigste" };
}

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const { q } = await anfrage(searchParams);
  if (!q) {
    return {
      title: "Suche im Oldenburger Ratsarchiv | Ratslotse",
      description: "Beschlüsse des Oldenburger Stadtrats und seiner Ausschüsse seit 2006 nach Stichwort finden — ohne Konto.",
      alternates: { canonical: sucheHref() },
    };
  }
  return {
    title: `„${q}“ im Oldenburger Ratsarchiv | Ratslotse`,
    alternates: { canonical: sucheHref() },
    robots: { index: false, follow: true },
  };
}

export default async function Page({ searchParams }: Props) {
  const { q, seite, wichtigste } = await anfrage(searchParams);
  const anonymous = await isAnonymous();
  const nachVorgang = !!(await loadAppConfig())?.features?.includes("suche-vorgaenge");
  const ergebnis = q.length >= 2
    ? await loadPublicSearch(q, (seite - 1) * 20, nachVorgang, nachVorgang && wichtigste) : null;
  // A link to a page there is no more leads to the last one.
  if (nachVorgang && ergebnis && ergebnis !== "busy" && ergebnis.matters_total && !ergebnis.decisions.length) {
    const letzte = Math.min(Math.ceil(ergebnis.matters_total / ergebnis.limit), LETZTE_SEITE);
    if (seite > letzte) redirect(sucheHref(q, letzte, wichtigste));
  }
  return (
    <PageFrame anonymous={anonymous}>
      {!q && <JsonLd data={websiteJsonLd()} />}
      <div className="mx-auto max-w-4xl">
        <p className={KICKER}>Suche</p>
        <h1 className={`mt-1.5 ${TITEL}`}>{q ? `„${q}“` : "Suche im Ratsarchiv"}</h1>
        {!q && (
          <p className="mt-2 text-meta text-muted-foreground">
            Beschlüsse des Rats und seiner Ausschüsse seit 2006
          </p>
        )}
        <SuchFeld q={q} autoFocus={!q} className="mt-5" />
        {!q ? <Einstieg /> : q.length < 2 ? (
          <p className="mt-6 text-sm text-muted-foreground">Bitte mindestens zwei Zeichen eingeben.</p>
        ) : ergebnis === "busy" ? (
          <div className="mt-6"><EmptyState mascot="sleep" title="Gerade zu viele Suchen von deinem Anschluss."
            hint="In ein paar Minuten geht es weiter." /></div>
        ) : !ergebnis ? (
          <div className="mt-6"><EmptyState mascot="confused" title="Die Suche antwortet gerade nicht."
            hint="Versuch es in ein paar Minuten noch einmal." /></div>
        ) : nachVorgang ? (
          <VorgangTreffer ergebnis={ergebnis} seite={seite} letzte={LETZTE_SEITE} wichtigste={wichtigste} angemeldet={!anonymous} />
        ) : (
          <Treffer ergebnis={ergebnis} seite={seite} angemeldet={!anonymous} />
        )}
      </div>
    </PageFrame>
  );
}

const BEISPIELE = ["Radweg", "Fliegerhorst", "Bebauungsplan", "Schule", "Haushalt 2027", "Klimaschutz"];

function Einstieg() {
  return (
    <div className="mt-6">
      <p className="text-meta text-muted-foreground">Zum Beispiel</p>
      <ul className="mt-2 flex flex-wrap gap-2">
        {BEISPIELE.map((b) => (
          <li key={b}>
            <Link href={sucheHref(b)} prefetch={false}
              className="inline-flex min-h-9 items-center rounded-full border border-border bg-card px-3 text-sm text-foreground hover:bg-muted">
              {b}
            </Link>
          </li>
        ))}
      </ul>
      <GrosseThemen className="mt-8" />
      <p className="mt-6 text-sm text-muted-foreground">
        Oder nach Gremium und Jahr: <Link href={archivHref()} className="textlink">Ratsarchiv</Link>
      </p>
    </div>
  );
}

function Treffer({ ergebnis, seite, angemeldet }: { ergebnis: PublicSearch; seite: number; angemeldet: boolean }) {
  const { q, searched, total, limit, decisions, topics } = ergebnis;
  const von = (seite - 1) * limit + 1;
  const bis = von + decisions.length - 1;
  const seiten = Math.ceil(total / limit);
  if (total === 0 && topics.length === 0) {
    return (
      <div className="mt-6">
        <EmptyState mascot="confused" title={`Keine Beschlüsse zu „${searched}“.`}
          hint="Ein anderes oder kürzeres Stichwort hilft oft weiter." />
      </div>
    );
  }
  return (
    <div className="mt-6">
      {/* The backend drops question words, the council and the city from a
          question; say what was searched so nobody wonders about the hits. */}
      {searched !== q && (
        <p className="mb-4 text-meta text-muted-foreground">Gesucht nach „{searched}“</p>
      )}
      {topics.length > 0 && (
        <section aria-labelledby="themen">
          <h2 id="themen" className="text-meta font-medium text-muted-foreground">Themen</h2>
          <ul className="mt-2 flex flex-wrap gap-2">
            {topics.map((t) => (
              <li key={t.slug}>
                <Link href={themaHref(t.slug)} prefetch={false}
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-border bg-card px-3 text-sm text-foreground hover:bg-muted">
                  {t.name} <span className="tabular-nums text-muted-foreground">{zahl(t.n)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section aria-labelledby="beschluesse" className={topics.length ? "mt-6" : ""}>
        <h2 id="beschluesse" className="text-meta font-medium text-muted-foreground">
          {total === 0 ? "Keine Beschlüsse" : total === 1 ? "1 Beschluss" : `${zahl(total)} Beschlüsse`}
          {total > limit ? ` · ${zahl(von)}–${zahl(bis)}, neueste zuerst` : total > 1 ? " · neueste zuerst" : ""}
        </h2>
        <ul className="mt-2 flex flex-col gap-2">
          {decisions.map((d) => (
            <li key={d.id}>
              <Link href={decisionHref(d.id)} prefetch={false} className="block">
                <Card className="card-interactive p-3">
                  <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-meta text-muted-foreground">
                    <OutcomeDot outcome={d.outcome as DecisionOutcome | null} />
                    <span title={d.committee ?? undefined}>
                      {[d.committee && shortCommittee(d.committee), d.session_date && formatDate(d.session_date),
                        d.item_number && `TOP ${d.item_number}`].filter(Boolean).join(" · ")}
                    </span>
                    {d.template_number && <span className="font-mono">{d.template_number}</span>}
                  </span>
                  <span className="mt-1 block break-words text-quelle font-medium text-foreground">{d.title}</span>
                  {d.summary && <span className="mt-1 block text-hinweis text-muted-foreground">{d.summary}</span>}
                </Card>
              </Link>
            </li>
          ))}
        </ul>
      </section>
      {seiten > 1 && (
        <nav aria-label="Seiten" className="mt-5 flex flex-wrap items-center justify-between gap-3">
          {seite > 1 ? (
            <Link href={sucheHref(q, seite - 1)} prefetch={false}
              className="inline-flex min-h-10 items-center gap-1 rounded-full border border-border bg-card px-3 text-sm text-foreground hover:bg-muted">
              <ChevronLeft aria-hidden className="h-4 w-4" /> Neuere
            </Link>
          ) : <span />}
          <span className="text-meta tabular-nums text-muted-foreground">Seite {seite} von {seiten}</span>
          {seite < seiten ? (
            <Link href={sucheHref(q, seite + 1)} prefetch={false}
              className="inline-flex min-h-10 items-center gap-1 rounded-full border border-border bg-card px-3 text-sm text-foreground hover:bg-muted">
              Ältere <ChevronRight aria-hidden className="h-4 w-4" />
            </Link>
          ) : <span />}
        </nav>
      )}
      {angemeldet && (
        <p className="mt-6 text-sm">
          <Link href={`/council?q=${encodeURIComponent(q)}`} className="text-primary hover:underline">
            Mit Filtern in der App suchen
          </Link>
        </p>
      )}
    </div>
  );
}
