"use client";

// Was der Haushaltsentwurf gegenüber dem beschlossenen Vorjahresplan ändert —
// die Auswertung unter der Anzeigetafel, solange oben das Entwurfsjahr steht.
//
// Vier Antworten, in der Reihenfolge, in der man fragt:
//
//  1. Wird das Minus größer?            → ein gerechneter Satz, zwei Zahlen
//  2. Woran liegt es?                   → die Brücke (GB-17)
//  3. Welche Bereiche bewegen sich?     → Zahlentabelle, größte Änderung zuerst
//  4. Welche einzelnen Posten?          → die acht größten Konten
//
// Darunter der Ausblick (das Ergebnis über die Jahre, jede Säule mit ihrer
// Art) und drei Kacheln für das, was der Entwurf außerhalb des
// Ergebnishaushalts mitbringt.
//
// Alles ist Stand der Einbringung. Das steht EINMAL an der Tafel darüber und
// nicht an jeder Zahl hier — derselbe Satz achtmal ist Lärm (Feinschliff
// 09/2026, Muster 1).

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { Bruecke } from "@/components/grafik/bruecke";
import { ArtLegende, VorzeichenSaeulen } from "@/components/grafik/vorzeichen-saeulen";
import { Hinweis } from "@/components/haushalt/hinweis";
import { Beleg } from "@/components/haushalt/source";
import { BetragZelle, TextZelle, ZahlenTabelle } from "@/components/haushalt/zahlen-tabelle";
import { amount, bereichSlug, deMio, mio } from "@/lib/haushalt";
import { sessionHref } from "@/lib/routes";
import {
  ausblick, ausblickSatz, bereichsAenderungen, bewegung, bruecke, ergebnisSatz,
  groessteMassnahmen, mioMitVorzeichen, mioStand, sicherungsBruecke, sicherungsSatz, stellen,
  tagMonat, tarif,
  tarifName, type BrueckenDaten, type OffenerEntwurf, type Sicherung,
} from "@/lib/haushalt-entwurf";

const KICKER = "font-mono text-[10px] font-medium uppercase tracking-[0.11em] text-muted-foreground";
const KARTE = "rounded-2xl border border-border bg-card p-4 shadow-sm sm:p-5";

function Zwischentitel({ children }: { children: ReactNode }) {
  return (
    <h3 className="font-display text-[15px] font-bold leading-snug tracking-tight">
      {children}
    </h3>
  );
}

/** Die größten Konten — eine Liste, keine Tabelle: Jede Zeile ist ein Satz
 *  aus Name, Bereich und Bewegung, und auf dem Telefon bricht sie von selbst. */
function Konten({ e }: { e: OffenerEntwurf }) {
  if (!e.movers.length) return null;
  return (
    <div className="flex flex-col gap-2">
      <Zwischentitel>Die größten einzelnen Posten</Zwischentitel>
      <ul className="divide-y divide-border/50 rounded-xl border border-border/60">
        {e.movers.map((k) => (
          <li key={k.account_no}
            className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 px-3 py-2">
            <span className="min-w-0 text-[13px] leading-snug">
              <span className="font-medium">{k.label}</span>
              <span className="text-muted-foreground">
                {" · "}{k.kind === "revenue" ? "Einnahme" : "Ausgabe"}
                {k.area ? ` · ${k.area}` : ""}
              </span>
            </span>
            <span className="whitespace-nowrap font-mono text-[11.5px] tabular-nums text-muted-foreground">
              {deMio(mio(k.previous ?? 0))} → {deMio(mio(k.amount ?? 0))}
              <span className={k.change < 0
                ? "ml-2 font-medium text-signal"
                : "ml-2 font-medium text-emerald-700 dark:text-emerald-400"}>
                {mioMitVorzeichen(k.change)}&#8239;Mio.&nbsp;€
              </span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Die Schritte der Brücke untereinander — die Fassung fürs Telefon.
 *  Balken nach rechts heben das Ergebnis, Balken nach links senken es; die
 *  Länge misst sich am größten Schritt. */
function SchrittListe({ b }: { b: BrueckenDaten }) {
  const max = Math.max(...b.steps.map((s) => Math.abs(s.value)), 0.1);
  // Anfang und Ende sind STÄNDE, keine Veränderungen — ohne Plus davor.
  const summe = (p: { label: string; value: number }) => (
    <li className="flex items-baseline justify-between gap-3 py-1.5 text-[13px] font-semibold">
      <span>{p.label}</span>
      <span className="whitespace-nowrap font-mono text-[12px] tabular-nums">
        {mioStand(p.value * 1e6)}&#8239;Mio.&nbsp;€
      </span>
    </li>
  );
  return (
    <ul className="divide-y divide-border/50 sm:hidden">
      {summe(b.start)}
      {b.steps.map((s) => (
        <li key={s.label} className="grid grid-cols-[minmax(0,1fr)_72px_auto] items-center gap-2.5 py-1.5">
          <span className="text-[12.5px] leading-snug text-foreground/90">{s.label}</span>
          <span aria-hidden className="relative h-2.5">
            <span className="absolute inset-y-0 left-1/2 w-px bg-border" />
            <span className="absolute inset-y-0 rounded-[2px]"
              style={{
                background: `var(--hh-${s.value < 0 ? "aus" : "ein"}-3)`,
                width: `${(Math.abs(s.value) / max) * 50}%`,
                ...(s.value < 0 ? { right: "50%" } : { left: "50%" }),
              }} />
          </span>
          <span className="min-w-[48px] whitespace-nowrap text-right font-mono text-[11.5px] tabular-nums">
            {mioMitVorzeichen(s.value * 1e6)}
          </span>
        </li>
      ))}
      {summe(b.end)}
    </ul>
  );
}

const QUELLE = "text-[11.5px] leading-relaxed text-muted-foreground";

/** Haushaltssicherung: was der Vorbericht feststellt, seine Rechnung zur
 *  Rücklage und was das Sicherungskonzept bisher vorsieht.
 *
 *  Die Aussage selbst steht als wörtliches Zitat da — ob eine Stadt in die
 *  Haushaltssicherung muss, ist eine Feststellung der Verwaltung, keine
 *  Folgerung dieser Seite. Die Zahlen sind die der beiden Dokumente
 *  (`council/budget_security.py`). */
function Haushaltssicherung({ e, s }: { e: OffenerEntwurf; s: Sicherung }) {
  const b = sicherungsBruecke(s, e.year);
  const eigenes = s.concept?.years.find((z) => z.year === e.year);
  const groesste = groessteMassnahmen(s, e.year);
  const betrag = (euro: number) => { const a = amount(euro); return `${a.value} ${a.unit}`; };
  const link = (q: { label: string | null; url: string | null }, text: string) =>
    q.url
      ? <a href={q.url} target="_blank" rel="noopener noreferrer" className="underline decoration-dotted">{text}</a>
      : text;
  return (
    <section className={`${KARTE} flex flex-col gap-4`}>
      <div>
        <p className={KICKER}>Haushaltssicherung ab {e.year}</p>
        <h2 className="mt-1.5 max-w-[34ch] text-balance font-display text-[19px] font-bold leading-snug tracking-tight sm:text-[22px]">
          {sicherungsSatz(s)}
        </h2>
        <p className="mt-1.5 max-w-[74ch] text-sm leading-relaxed text-foreground/90">
          Ein geplantes Minus darf die Stadt aus ihrer Rücklage decken. Reicht sie
          nicht, braucht es ein Haushaltssicherungskonzept: einen Plan zum Ausgleich,
          den der Rat mit dem Haushalt beschließt und die Kommunalaufsicht prüft.
          {s.reserve && (
            <Hinweis titel="Welches Ergebnis hier gerechnet wird">
              Gerechnet wird hier mit dem Jahresergebnis {e.year} von{" "}
              {mioStand(-s.reserve.draft_deficit)}&#8239;Mio.&nbsp;€. Es enthält auch
              außerordentliche Erträge; die Tafel oben zeigt das ordentliche Ergebnis.
            </Hinweis>
          )}
        </p>
      </div>

      {b && s.reserve && (
        <>
          <div className="hidden sm:block">
            <Bruecke start={b.start} steps={b.steps} end={b.end} unit="Mio. €"
              label={`Von der Rücklage Ende ${s.reserve.forecast_year - 1} über das erwartete `
                + `Minus ${s.reserve.forecast_year} und das Minus des Entwurfs ${e.year} `
                + "zum ungedeckten Betrag"} />
          </div>
          <SchrittListe b={b} />
        </>
      )}

      <blockquote className="border-l-2 border-primary/40 pl-3">
        <p className="max-w-[74ch] text-[13.5px] leading-relaxed text-foreground/90">
          „{s.statement}“
        </p>
        <footer className={`mt-1 ${QUELLE}`}>
          {link(s.source, `Vorbericht zum Haushaltsentwurf ${e.year}`)}
        </footer>
      </blockquote>

      {s.concept && eigenes && (
        <div className="flex flex-col gap-2">
          <Zwischentitel>Was das Sicherungskonzept bisher bringt</Zwischentitel>
          <p className="max-w-[74ch] text-sm leading-relaxed text-foreground/90">
            Die vorgesehenen Maßnahmen senken das Minus {e.year} um{" "}
            {mioStand(eigenes.relief)}&#8239;Mio.&nbsp;€. Im Entwurf sind sie noch nicht
            eingerechnet.
          </p>
          <ZahlenTabelle spalten={[
            { title: "Jahr" },
            { title: "Minus laut Entwurf", zahl: true },
            { title: "Maßnahmen", zahl: true },
            { title: "Minus danach", zahl: true },
          ]}>
            {s.concept.years.map((z) => (
              <tr key={z.year}>
                <TextZelle><span className="font-medium tabular-nums">{z.year}</span></TextZelle>
                <BetragZelle schlicht euro={z.deficit} label="Minus laut Entwurf"
                  text={`${mioStand(z.deficit)} Mio. €`} />
                <BetragZelle schlicht euro={z.relief} label="Maßnahmen"
                  text={`${mioStand(z.relief)} Mio. €`} />
                <BetragZelle schlicht euro={z.deficit_after} label="Minus danach"
                  text={`${mioStand(z.deficit_after)} Mio. €`} />
              </tr>
            ))}
          </ZahlenTabelle>
          {groesste && (
            <ZahlenTabelle spalten={[
              { title: "Größte Maßnahmen" },
              { title: String(e.year), zahl: true },
              { title: String(groesste.lastYear), zahl: true },
            ]}>
              {groesste.top.map((m) => (
                <tr key={m.label}>
                  <TextZelle>{m.label}</TextZelle>
                  <BetragZelle schlicht euro={m.first} label={String(e.year)} text={betrag(m.first)} />
                  <BetragZelle schlicht euro={m.last} label={String(groesste.lastYear)} text={betrag(m.last)} />
                </tr>
              ))}
              {groesste.rest.count > 0 && (
                <tr>
                  <TextZelle>
                    <span className="text-muted-foreground">{groesste.rest.count} weitere Maßnahmen</span>
                  </TextZelle>
                  <BetragZelle schlicht euro={groesste.rest.first} label={String(e.year)}
                    text={betrag(groesste.rest.first)} />
                  <BetragZelle schlicht euro={groesste.rest.last} label={String(groesste.lastYear)}
                    text={betrag(groesste.rest.last)} />
                </tr>
              )}
            </ZahlenTabelle>
          )}
          <p className={QUELLE}>
            Quelle: {link(s.concept.source, `Haushaltssicherungskonzept ${s.concept.years[0].year}–${s.concept.years[s.concept.years.length - 1].year}`)}
            {" "}· Stand der Einbringung.
          </p>
        </div>
      )}
    </section>
  );
}

function Kachel({ kicker, href, linkText, children }: {
  kicker: ReactNode; href: string; linkText: string; children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-2 rounded-2xl border border-border bg-card p-4 shadow-sm">
      <p className={KICKER}>{kicker}</p>
      <div className="flex flex-1 flex-col gap-1">{children}</div>
      <Link href={href} className="text-[12.5px] font-medium text-primary hover:underline">{linkText} →</Link>
    </div>
  );
}

/** Wie viele Bereiche gestapelt zuerst stehen. */
const ZUERST = 6;

const GROSS = "font-display text-[22px] font-bold leading-none tracking-tight tabular-nums";
const KLEIN = "text-[12.5px] leading-snug text-muted-foreground";

export function EntwurfAuswertung({ e }: { e: OffenerEntwurf }) {
  const b = bruecke(e);
  const bereiche = bereichsAenderungen(e);
  const reihe = ausblick(e);
  const reiheSatz = ausblickSatz(e);
  const hatVorjahr = bereiche.some((x) => x.change != null);
  // Gestapelt braucht jeder Bereich vier Zeilen — dreizehn davon sind auf dem
  // Telefon über tausend Pixel. Dort stehen zuerst die sechs mit der größten
  // Bewegung; in der Tabelle (ab `breit`) immer alle.
  const [alle, setAlle] = useState(false);

  return (
    <>
      {/* Solange der Entwurf offen ist, hat genau eine Frage ein Datum: wo
          er als Nächstes beraten wird. */}
      {e.upcoming.length > 0 && (
        <section className={`${KARTE} flex flex-col gap-1.5 sm:flex-row sm:items-baseline sm:gap-5 sm:py-3.5`}>
          <p className={`${KICKER} flex-none`}>Nächste Beratungen</p>
          <ul className="flex min-w-0 flex-col gap-1 sm:flex-row sm:flex-wrap sm:gap-x-5">
            {e.upcoming.map((t) => (
              <li key={t.ksinr} className="text-[13px] leading-snug">
                <Link href={sessionHref(t.ksinr)} className="text-primary hover:underline">
                  <span className="font-medium tabular-nums">{tagMonat(t.date)}</span>
                  {" · "}{t.committee}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {e.security && <Haushaltssicherung e={e} s={e.security} />}

      {e.previous && (
        <section className={`${KARTE} flex flex-col gap-4`}>
          <div>
            <p className={KICKER}>Entwurf {e.year} gegen Plan {e.previous_year}</p>
            <h2 className="mt-1.5 max-w-[34ch] text-balance font-display text-[19px] font-bold leading-snug tracking-tight sm:text-[22px]">
              {ergebnisSatz(e.previous.result, e.totals.result)}
            </h2>
            <p className="mt-1.5 max-w-[74ch] text-sm leading-relaxed text-foreground/90">
              Die Einnahmen {bewegung(e.previous.revenues, e.totals.revenues)}, die
              Ausgaben {bewegung(e.previous.expenses, e.totals.expenses)}
              <Beleg q="income_budget" />.
            </p>
          </div>

          {/* Die Brücke braucht acht Säulen nebeneinander. Auf dem Telefon
              bleiben je Säule 35 px, und die Beschriftungen laufen ineinander
              (gemessen bei 390 px) — dort stehen dieselben Schritte als Liste. */}
          {b && (
            <>
              <div className="hidden sm:block">
                <Bruecke start={b.start} steps={b.steps} end={b.end} unit="Mio. €"
                  label={`Vom geplanten Ergebnis ${e.previous_year} zum Entwurf ${e.year}, `
                    + "in Schritten nach Einnahme- und Ausgabearten"} />
              </div>
              <SchrittListe b={b} />
            </>
          )}

          {hatVorjahr && (
            <div className="flex flex-col gap-2">
              <Zwischentitel>Welche Bereiche mehr oder weniger ausgeben<Beleg q="teilhaushalt" /></Zwischentitel>
              <ZahlenTabelle spalten={[
                { title: "Bereich" },
                { title: `Plan ${e.previous_year}`, zahl: true },
                { title: `Entwurf ${e.year}`, zahl: true },
                { title: "Veränderung", zahl: true },
              ]}>
                {bereiche.map((a, i) => (
                  <tr key={a.sub_budget_no}
                    className={!alle && i >= ZUERST ? "!hidden breit:!table-row" : undefined}>
                    <TextZelle>
                      <Link href={`/haushalt/bereich?name=${bereichSlug(a.area)}`}
                        className="font-medium hover:underline">
                        {a.area}
                      </Link>
                      {/* Der Zuschnitt hat sich geändert: Dann ist die
                          Veränderung nicht nur mehr oder weniger Geld (2027
                          wandert der Sport von „Kultur" zu „Schule"). */}
                      {a.previous_area && (
                        <span className="block text-[11.5px] text-muted-foreground">
                          {e.previous_year} noch: {a.previous_area}
                        </span>
                      )}
                    </TextZelle>
                    <BetragZelle schlicht euro={a.previous_expenses}
                      label={`Plan ${e.previous_year}`}
                      text={`${deMio(mio(a.previous_expenses))} Mio. €`} />
                    <BetragZelle schlicht euro={a.expenses} label={`Entwurf ${e.year}`}
                      text={`${deMio(mio(a.expenses))} Mio. €`} />
                    <BetragZelle euro={mio(a.change) || null} label="Veränderung"
                      text={a.change == null ? "—" : `${mioMitVorzeichen(a.change)} Mio. €`} />
                  </tr>
                ))}
              </ZahlenTabelle>
              {!alle && bereiche.length > ZUERST && (
                <button type="button" onClick={() => setAlle(true)}
                  className="self-start text-[12.5px] font-medium text-primary hover:underline breit:hidden">
                  Alle {bereiche.length} Bereiche zeigen
                </button>
              )}
            </div>
          )}

          <Konten e={e} />
        </section>
      )}

      {reihe.values.length > 1 && (
        <section className={`${KARTE} flex flex-col gap-3`}>
          <div>
            <p className={KICKER}>Ergebnis der Stadt · Mio. € · markiert: Entwurf {e.year}</p>
            {reiheSatz && (
              <h2 className="mt-1.5 max-w-[40ch] text-balance font-display text-[19px] font-bold leading-snug tracking-tight">
                {reiheSatz}
              </h2>
            )}
          </div>
          <VorzeichenSaeulen categories={reihe.categories} kinds={reihe.kinds}
            series={[{ name: "Ergebnis", values: reihe.values }]}
            highlight={reihe.highlight} unit="Mio. €"
            label={`Ordentliches Ergebnis der Stadt von ${reihe.categories[0]} bis `
              + `${reihe.categories[reihe.categories.length - 1]}`} />
          <ArtLegende kinds={reihe.kinds} minus={reihe.values.some((v) => v < 0)} />
        </section>
      )}

      {(e.investments || e.staff || e.fees) && (
        <div className="grid gap-4 breit:grid-cols-3">
          {e.investments && (
            <Kachel kicker={<>Investitionen {e.year}<Beleg q="finance_budget" /></>}
              href="/haushalt/investitionen" linkText="Zu den Investitionen">
              <p className={GROSS}>
                {deMio(mio(e.investments.payments))}
                <span className="ml-1 text-[12px] font-semibold text-muted-foreground">Mio.&nbsp;€</span>
              </p>
              <p className={KLEIN}>
                geplante Auszahlungen für Investitionen
                {e.investments.measures > 0 && (
                  <> · {e.investments.measures.toLocaleString("de-DE")} Vorhaben im Programm</>
                )}
              </p>
            </Kachel>
          )}
          {e.staff && (
            <Kachel kicker={<>Stellen {e.year}<Beleg q="stellenplan" /></>}
              href="/haushalt/personal" linkText="Zum Stellenplan">
              {e.staff.map((s) => (
                <p key={s.part} className="flex items-baseline justify-between gap-3">
                  <span className={KLEIN}>{s.part === "A" ? "Beamt*innen" : "Tarifbeschäftigte"}</span>
                  <span className="whitespace-nowrap font-mono text-[12.5px] tabular-nums">
                    {stellen(s.positions)}
                    {s.previous_positions != null && s.positions !== s.previous_positions && (
                      <span className="ml-1.5 text-muted-foreground">
                        ({s.positions > s.previous_positions ? "+" : "−"}
                        {stellen(Math.abs(s.positions - s.previous_positions))})
                      </span>
                    )}
                  </span>
                </p>
              ))}
            </Kachel>
          )}
          {e.fees && (
            <Kachel kicker={<>Gebühren {e.year}<Beleg q="fees" /></>}
              href="/haushalt/konzern" linkText="Zu den Gebühren">
              {e.fees.map((f) => (
                <p key={f.key} className="flex items-baseline justify-between gap-3">
                  <span className={KLEIN}>{tarifName(f.key, f.label)}</span>
                  <span className="whitespace-nowrap font-mono text-[12.5px] tabular-nums">
                    {f.previous != null && f.previous !== f.amount && (
                      <span className="mr-1.5 text-muted-foreground">{tarif(f.previous)} →</span>
                    )}
                    {tarif(f.amount)}
                  </span>
                </p>
              ))}
            </Kachel>
          )}
        </div>
      )}
    </>
  );
}
