/**
 * The directory of people in a public function: the council by list, the
 * administration with an office, and everyone who held a council seat since
 * 2006 (page `/council/person` without a slug).
 *
 * Before 12/2026 a person page was reachable only from a decision or the
 * sitemap; an agent asked "who sits in the Oldenburg council?" found no page
 * that answered it. Server-rendered, the same for everyone. Advisory
 * committee members are not listed here (their pages say `noindex`); the
 * app's directory with attendance and filters stays in the analysis.
 */
import Link from "next/link";
import { ChevronDown } from "lucide-react";
import { KICKER, TITEL, zahl } from "@/components/archiv";
import { Card } from "@/components/ui/card";
import { Punkt } from "@/components/wahlabend/bausteine";
import type { MemberDirectory } from "@/lib/page-data";
import { archivHref, personHref } from "@/lib/routes";

type Person = MemberDirectory["current"][number];
type Official = MemberDirectory["administration"][number];

const COLLATOR = new Intl.Collator("de");
/** By surname — the last word ("Ruth Regina Drügemöller"), then the name. */
const nachname = (name: string) => name.trim().split(/\s+/).at(-1) ?? name;
const alphabetisch = (a: { name: string }, b: { name: string }) =>
  COLLATOR.compare(nachname(a.name), nachname(b.name)) || COLLATOR.compare(a.name, b.name);

const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
  "September", "Oktober", "November", "Dezember"];
const datum = (iso: string) => `${Number(iso.slice(8, 10))}. ${MONATE[Number(iso.slice(5, 7)) - 1]} ${iso.slice(0, 4)}`;

/** The lists, largest first; within a list by surname. */
function nachListe(people: Person[]): [string, Person[]][] {
  const gruppen = new Map<string, Person[]>();
  for (const p of people) {
    const k = p.party ?? "Ohne Angabe";
    gruppen.set(k, [...(gruppen.get(k) ?? []), p]);
  }
  return [...gruppen]
    .map(([k, v]): [string, Person[]] => [k, v.sort(alphabetisch)])
    .sort((a, b) => b[1].length - a[1].length || COLLATOR.compare(a[0], b[0]));
}

const EINTRAG = "flex min-h-11 flex-col justify-center rounded-lg px-3 py-1.5 transition-colors hover:bg-muted";
const NAME = "text-quelle font-medium text-foreground [overflow-wrap:anywhere]";

export function Ratsmitglieder({ daten }: { daten: MemberDirectory }) {
  const term = daten.term_start;
  const listen = nachListe(daten.current);
  const frueher = [...daten.former].sort(alphabetisch);
  const verwaltung = [...daten.administration].sort((a, b) => Number(b.active) - Number(a.active) || alphabetisch(a, b));
  return (
    <div className="mx-auto max-w-4xl">
      <nav aria-label="Brotkrumen" className={KICKER}>
        <Link href={archivHref()} className="underline decoration-muted-foreground/40 underline-offset-2 hover:text-foreground">Ratsarchiv</Link>
      </nav>
      <h1 className={`mt-1.5 ${TITEL}`}>Ratsmitglieder der Stadt Oldenburg</h1>
      <p className="mt-2 text-meta text-muted-foreground">
        {zahl(daten.current.length)} Sitze{term ? ` seit ${datum(term)}` : ""}
        {frueher.length > 0 ? ` · ${zahl(frueher.length)} frühere Ratsmitglieder seit 2006` : ""}
      </p>

      <section aria-labelledby="council" className="mt-8">
        <h2 id="council" className="font-display text-lg font-bold text-foreground">
          {term ? `Rat seit ${datum(term)}` : "Rat"}
        </h2>
        <p className="mt-1 text-meta text-muted-foreground">
          {term ? "Nach der Liste, für die sie gewählt wurden, mit ihrem Wahlbereich." : "Wer im letzten Jahr an Ratssitzungen teilnahm."}
        </p>
        {listen.map(([liste, people]) => (
          <div key={liste} className="mt-5">
            <h3 className="flex items-center gap-2 text-quelle font-semibold text-foreground">
              {people[0]?.color && <Punkt color={people[0].color} dark={people[0].color_dark ?? people[0].color} />}
              {liste}
              <span className="font-normal tabular-nums text-muted-foreground">{people.length}</span>
            </h3>
            <Card className="mt-1.5 p-1.5">
              <ul className="grid grid-cols-2 lg:grid-cols-3">
                {people.map((p) => (
                  <li key={p.slug}>
                    <Link href={personHref(p.slug)} prefetch={false} className={EINTRAG}>
                      <span className={NAME}>{p.name}</span>
                      {(p.area || p.years) && (
                        <span className="text-meta text-muted-foreground">{p.area ?? p.years}</span>
                      )}
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        ))}
      </section>

      {verwaltung.length > 0 && (
        <section aria-labelledby="administration" className="mt-8">
          <h2 id="administration" className="font-display text-lg font-bold text-foreground">Stadtverwaltung</h2>
          <p className="mt-1 text-meta text-muted-foreground">Amt laut den Anwesenheitslisten der Protokolle.</p>
          <Card className="mt-2 p-1.5">
            <ul className="grid sm:grid-cols-2">
              {verwaltung.map((p: Official) => (
                <li key={p.slug}>
                  <Link href={personHref(p.slug)} prefetch={false} className={EINTRAG}>
                    <span className={NAME}>{p.name}</span>
                    <span className="text-meta text-muted-foreground">
                      {p.role}{!p.active && p.years ? ` · ${p.years}` : ""}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        </section>
      )}

      {frueher.length > 0 && (
        <section aria-labelledby="former" className="mt-8">
          <h2 id="former" className="font-display text-lg font-bold text-foreground">Frühere Ratsmitglieder</h2>
          {/* Collapsed for people (146 names were a long scroll on a phone),
              in the HTML for crawlers — `<details>` content is part of the
              document, not hidden by a script. */}
          <details className="group mt-2">
            <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 rounded-xl border border-border bg-card px-4 text-sm font-medium text-foreground transition-colors hover:bg-muted [&::-webkit-details-marker]:hidden">
              Alle {zahl(frueher.length)} seit 2006 anzeigen
              <ChevronDown aria-hidden className="h-4 w-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" />
            </summary>
            <Card className="mt-2 p-1.5">
              <ul className="grid grid-cols-2 lg:grid-cols-3">
                {frueher.map((p) => (
                  <li key={p.slug}>
                    <Link href={personHref(p.slug)} prefetch={false} className={EINTRAG}>
                      <span className={NAME}>{p.name}</span>
                      <span className="text-meta text-muted-foreground">
                        {[p.party, p.years].filter(Boolean).join(" · ")}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          </details>
        </section>
      )}
    </div>
  );
}
