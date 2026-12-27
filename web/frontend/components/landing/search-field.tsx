"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { ArrowRight, ChevronRight, Hash, Search, X } from "lucide-react";
import type { GrossesThema } from "@/components/grosse-themen";
import { frageLink } from "@/components/frage-chips";
import { Mascot } from "@/components/mascot";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { chipMerken } from "@/lib/chip-frage";
import { beginntWieFrage, isQuestion } from "@/lib/frage-erkennung";
import { setztFort, verschiedeneBeschluesse, type SearchAnswer } from "@/lib/landing-search";
import { frageNotieren } from "@/lib/noted-question";
import { mitRuecksprung } from "@/lib/public-routes";
import { decisionHref, sucheHref, themaHref } from "@/lib/routes";
import { useDebounce } from "@/lib/use-debounce";
import { cn, formatDate } from "@/lib/utils";

/** So lang nimmt die offene Suche eine Eingabe an (`public_search`). */
const SUCHE_MAX = 200;
const ERGEBNIS: Record<string, string> = {
  accepted: "angenommen", rejected: "abgelehnt", postponed: "vertagt",
  noted: "zur Kenntnis genommen", no_decision: "ohne Beschluss", settled: "als behandelt erklärt",
};

/** Lange Eingaben in einem Satz: genug, um sie wiederzuerkennen. */
const kurz = (s: string) => (s.length > 60 ? `${s.slice(0, 60).trimEnd()}…` : s);

type Stand = { q: string; antwort: SearchAnswer | null };

/** Das Suchfeld im Kopf der Startseite (Schalter `startseite-suche`).
 *
 *  Ohne JavaScript ist es ein Formular nach `/suche?q=…`. Mit JavaScript zeigt
 *  es beim Tippen, was dahinter liegt: zu einem Stichwort die Themenseite, drei
 *  Beschlüsse und den Weg zu allen Treffern; zu einer ganzen Frage, dass sie
 *  notiert ist und mit einem Konto beantwortet wird. Bleibt die Suche stumm
 *  (Netz weg, zu viele Abrufe), steht noch der Weg zu allen Treffern da.
 *
 *  Kein Dialog: Am Rechner hängt die Vorschau am Feld und liegt über dem, was
 *  darunter steht; am Handy schiebt sie es nach unten. */
export function LandingSearch({ keywords, themen }: {
  keywords: readonly string[];
  themen: readonly GrossesThema[];
}) {
  const router = useRouter();
  const { user } = useAuth();
  const id = useId();
  const kasten = useRef<HTMLDivElement>(null);
  const vorschau = useRef<HTMLDivElement>(null);
  const feld = useRef<HTMLInputElement>(null);
  const weiterKnopf = useRef<HTMLAnchorElement>(null);
  const merken = useRef(new Map<string, SearchAnswer>());
  const [wert, setWert] = useState("");
  const [offen, setOffen] = useState(false);
  // Das Ziel, nicht der Platz: Die Liste wächst, während sie lädt, und Enter
  // muss dorthin führen, wo die Markierung steht. Nur die Pfeiltasten setzen
  // sie — die Maus zeichnet ihren Hover per CSS, sonst wählte ein ruhender
  // Zeiger aus, was unter ihm aufgeht.
  const [markiert, setMarkiert] = useState<string | null>(null);
  const [stand, setStand] = useState<Stand | null>(null);
  const [zeilen, setZeilen] = useState(3);

  const getippt = wert.replace(/\s+/g, " ").trim();
  const ruhig = useDebounce(getippt, 280);
  // Solange weitergetippt wird, gilt der letzte ruhige Stand — aber nie einer,
  // der zu einem geleerten Feld oder zu einem anderen Wort gehört.
  const q = getippt.length < 2 ? "" : setztFort(ruhig, getippt) ? ruhig : getippt;
  const frage = isQuestion(q);
  const suchbar = q.length >= 2 && !beginntWieFrage(q);

  // Vor dem Hydrieren Getipptes übernehmen; der Browser stellt nach „Zurück"
  // auch alte Eingaben wieder her.
  useEffect(() => { if (feld.current?.value) setWert(feld.current.value); }, []);

  useEffect(() => {
    if (!suchbar || q !== ruhig) return;
    const suche = q.slice(0, SUCHE_MAX);
    const schluessel = suche.toLowerCase();
    const bekannt = merken.current.get(schluessel);
    if (bekannt) { setStand({ q, antwort: bekannt }); return; }
    const abbruch = new AbortController();
    api.get<SearchAnswer>(`/council/public-search?sort=importance&q=${encodeURIComponent(suche)}`, { signal: abbruch.signal })
      .then((antwort) => {
        merken.current.set(schluessel, antwort);
        setStand({ q, antwort });
      })
      .catch(() => { if (!abbruch.signal.aborted) setStand({ q, antwort: null }); });
    return () => abbruch.abort();
  }, [q, ruhig, suchbar]);

  const laedt = suchbar && stand?.q !== q;
  // Lädt die Antwort noch, bleibt die vorige gedämpft stehen, wenn das Wort nur
  // weitergeschrieben wurde. Zu einem anderen Wort gehört sie nicht: Skelett.
  const antwort = stand && (!laedt || setztFort(stand.q, q)) ? stand.antwort : null;
  const beschluesse = useMemo(() => verschiedeneBeschluesse(antwort?.decisions ?? [], zeilen), [antwort, zeilen]);
  const thema = useMemo(() => {
    const t = antwort?.topic;
    if (!t) return null;
    const gross = themen.find((g) => g.slug === t.slug);
    return {
      slug: t.slug, name: t.name, bild: gross?.image?.small ?? gross?.image?.url,
      zeile: gross ? "Stand und Beschlüsse im Überblick" : `${t.n.toLocaleString("de-DE")} ${t.n === 1 ? "Beschluss" : "Beschlüsse"}`,
    };
  }, [themen, antwort]);

  const nichts = !laedt && antwort != null && antwort.total === 0 && !thema;
  const ziele = [
    ...(thema ? [themaHref(thema.slug)] : []),
    ...beschluesse.map((b) => decisionHref(b.id)),
    ...(nichts ? [] : [sucheHref(q.slice(0, SUCHE_MAX))]),
  ];
  const auf = offen && suchbar;
  const liste = auf && !frage && !nichts;
  const platz = markiert ? ziele.indexOf(markiert) : -1;
  useEffect(() => { if (!auf) setMarkiert(null); }, [auf]);

  // „Deine Frage ist notiert": dann gilt das für jeden Weg zum Konto auf dieser
  // Seite, nicht nur für die Knöpfe am Feld.
  const notiz = !user && isQuestion(getippt) ? getippt : null;
  useEffect(() => { frageNotieren(notiz); }, [notiz]);
  useEffect(() => () => frageNotieren(null), []);

  // In einem niedrigen Fenster läge „Alle Treffer" sonst unter dem Rand.
  useEffect(() => {
    const niedrig = window.matchMedia("(min-width: 640px) and (max-height: 949px)");
    const messen = () => setZeilen(niedrig.matches ? 2 : 3);
    messen();
    niedrig.addEventListener("change", messen);
    return () => niedrig.removeEventListener("change", messen);
  }, []);

  // Am Handy liegt unter dem Feld die Tastatur: Es rückt an den oberen Rand,
  // sobald die Vorschau aufgeht.
  useEffect(() => {
    if (!auf || window.matchMedia("(min-width: 640px)").matches) return;
    const ruhe = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    kasten.current?.scrollIntoView({ block: "start", behavior: ruhe ? "auto" : "smooth" });
  }, [auf]);

  // Am Rechner hängt sie unter dem Feld. Reicht das Fenster nicht, rückt die
  // Seite so weit nach, wie unten fehlt — höchstens, bis das Feld unter der
  // Kopfzeile steht.
  useEffect(() => {
    if (!auf || !window.matchMedia("(min-width: 640px)").matches) return;
    const unten = vorschau.current?.getBoundingClientRect().bottom ?? 0;
    const oben = kasten.current?.getBoundingClientRect().top ?? 0;
    const fehlt = Math.min(unten - window.innerHeight, oben - 80);
    if (fehlt <= 0) return;
    const ruhe = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollBy({ top: fehlt, behavior: ruhe ? "auto" : "smooth" });
  }, [auf, laedt, frage, nichts, ziele.length]);

  // Was die Pfeiltasten markieren, muss zu sehen sein.
  useEffect(() => {
    if (platz >= 0) document.getElementById(`${id}-e${platz}`)?.scrollIntoView({ block: "nearest" });
  }, [platz, id]);

  // Klick daneben schließt — nur, wo die Vorschau über der Seite liegt. Im
  // Fluss verschöbe das Schließen genau das, was man gerade antippt.
  useEffect(() => {
    if (!auf) return;
    const zu = (e: PointerEvent) => {
      if (!window.matchMedia("(min-width: 640px)").matches) return;
      if (!kasten.current?.contains(e.target as Node)) setOffen(false);
    };
    document.addEventListener("pointerdown", zu);
    return () => document.removeEventListener("pointerdown", zu);
  }, [auf]);

  function absenden(e: React.FormEvent) {
    e.preventDefault();
    if (!getippt) { feld.current?.focus(); return; }
    if (!isQuestion(getippt)) { router.push(sucheHref(getippt.slice(0, SUCHE_MAX))); return; }
    if (user) { chipMerken(getippt); router.push(frageLink(getippt)); return; }
    // Eine Frage geht nicht verloren: Der nächste Schritt steht am Feld.
    setOffen(true);
    window.setTimeout(() => weiterKnopf.current?.focus(), 300);
  }

  function tasten(e: React.KeyboardEvent) {
    if (e.key === "Escape" && auf) { e.preventDefault(); setOffen(false); return; }
    if (!liste) {
      if (e.key === "ArrowDown" && suchbar) setOffen(true);
      return;
    }
    if (e.key === "ArrowDown") { e.preventDefault(); setMarkiert(ziele[(platz + 1) % ziele.length]); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setMarkiert(ziele[(platz <= 0 ? ziele.length : platz) - 1]); }
    else if (e.key === "Enter" && platz >= 0) { e.preventDefault(); router.push(ziele[platz]); }
  }

  const eintrag = (i: number) => ({
    id: `${id}-e${i}`, role: "option", "aria-selected": platz === i, tabIndex: -1,
    prefetch: false as const,
    className: cn("flex min-h-11 scroll-mb-4 scroll-mt-24 items-center gap-3 rounded-xl px-2.5 py-2 text-left text-sm",
      platz === i ? "bg-accent ring-2 ring-inset ring-primary/50" : "maus:hover:bg-muted"),
  });
  const ersterBeschluss = thema ? 1 : 0;

  return (
    <div className="text-left">
      <div ref={kasten} className="relative scroll-mt-24"
        onBlur={(e) => {
          if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget as Node)
            && window.matchMedia("(min-width: 640px)").matches) setOffen(false);
        }}>
        <form action="/suche" method="get" role="search" onSubmit={absenden}>
          <div className="flex h-14 items-center rounded-2xl border-[1.5px] border-input bg-card pl-4 pr-1.5 shadow-[0_10px_28px_-16px_rgba(2,32,71,0.45)] transition-[border-color,box-shadow] duration-150 focus-within:border-primary focus-within:ring-4 focus-within:ring-primary/15 lg:h-[60px] lg:pr-2">
            <Search className="h-5 w-5 flex-none text-muted-foreground" aria-hidden />
            <label htmlFor={`${id}-q`} className="sr-only">Beschlüsse und Themen suchen oder eine Frage stellen</label>
            <input ref={feld} id={`${id}-q`} name="q" type="text" value={wert} maxLength={300}
              onChange={(e) => { setWert(e.target.value); setOffen(true); setMarkiert(null); }}
              onFocus={() => setOffen(true)}
              onKeyDown={tasten}
              role="combobox" aria-expanded={liste} aria-controls={`${id}-liste`} aria-autocomplete="list"
              aria-activedescendant={liste && platz >= 0 ? `${id}-e${platz}` : undefined}
              placeholder="Stichwort oder Frage" autoComplete="off" enterKeyHint="search"
              className="h-full min-w-0 flex-1 bg-transparent px-3 text-base text-foreground outline-none placeholder:text-muted-foreground lg:text-lg" />
            {wert && (
              <button type="button" aria-label="Eingabe löschen"
                onClick={() => { setWert(""); setOffen(false); feld.current?.focus(); }}
                className="flex h-11 w-11 flex-none items-center justify-center rounded-lg text-muted-foreground hover:text-foreground">
                <X className="h-4 w-4" aria-hidden />
              </button>
            )}
            <button type="submit"
              className="inline-flex h-11 min-w-11 flex-none items-center justify-center gap-1.5 rounded-xl bg-primary px-3 text-sm font-semibold text-primary-foreground transition-[background-color,transform] duration-150 ease-out-strong hover:bg-primary/90 active:scale-[0.97] sm:px-5">
              <span className="sr-only sm:not-sr-only">Suchen</span>
              <ArrowRight className="h-5 w-5 sm:hidden" aria-hidden />
            </button>
          </div>
        </form>

        <p role="status" className="sr-only">
          {!auf || laedt ? "" : frage ? (user ? "Das ist eine Frage für „Frag den Rat“."
            : "Deine Frage ist notiert. Die Antwort mit Quellen gibt es mit einem kostenlosen Konto.")
            : nichts ? `Zu „${kurz(q)}“ habe ich nichts gefunden.`
              : antwort ? `${antwort.total.toLocaleString("de-DE")} Treffer, ${ziele.length} Vorschläge. Mit den Pfeiltasten auswählen.` : ""}
        </p>

        {auf && (
          <div ref={vorschau} className="mt-2.5 overflow-hidden rounded-2xl border border-border bg-card shadow-[0_24px_48px_-24px_rgba(2,32,71,0.55)] sm:absolute sm:inset-x-0 sm:top-full sm:z-20 sm:mt-2">
            {frage ? (
              <Frage frage={getippt} angemeldet={!!user} knopf={weiterKnopf}
                treffer={laedt ? null : antwort?.total ?? null} />
            ) : nichts ? (
              <p className="px-4 py-3.5 text-sm text-muted-foreground [overflow-wrap:anywhere]">Zu „{kurz(q)}“ habe ich nichts gefunden.</p>
            ) : (
              <div id={`${id}-liste`} role="listbox" aria-label="Vorschläge" aria-busy={laedt} className="p-1.5">
               <div className={cn("transition-opacity duration-150", laedt && antwort && "opacity-50")}>
                {thema && (
                  <div role="group" aria-labelledby={`${id}-t`}>
                    <Kicker id={`${id}-t`}>Thema</Kicker>
                    <Link href={themaHref(thema.slug)} {...eintrag(0)}>
                      {thema.bild ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={thema.bild} alt="" className="h-11 w-11 flex-none rounded-lg bg-muted object-cover" />
                      ) : (
                        <span className="flex h-11 w-11 flex-none items-center justify-center rounded-lg bg-primary/10 text-primary"><Hash className="h-5 w-5" aria-hidden /></span>
                      )}
                      <span className="min-w-0 flex-1">
                        <span className="line-clamp-2 font-semibold leading-snug text-foreground">{thema.name}</span>
                        <span className="block text-meta text-muted-foreground">{thema.zeile}</span>
                      </span>
                      <ChevronRight className="h-4 w-4 flex-none text-muted-foreground" aria-hidden />
                    </Link>
                  </div>
                )}
                {laedt && !thema && !beschluesse.length ? (
                  <div aria-hidden className="space-y-3 px-2.5 py-3">
                    {Array.from({ length: zeilen }, (_, i) => (
                      <div key={i} className="space-y-1.5">
                        <div className="h-3.5 w-4/5 rounded bg-muted" />
                        <div className="h-3 w-1/3 rounded bg-muted/70" />
                      </div>
                    ))}
                  </div>
                ) : beschluesse.length > 0 && (
                  <div role="group" aria-labelledby={`${id}-b`}>
                    <Kicker id={`${id}-b`}>Beschlüsse</Kicker>
                    {beschluesse.map((b, i) => (
                      <Link key={b.id} href={decisionHref(b.id)} {...eintrag(ersterBeschluss + i)}>
                        <span className="min-w-0 flex-1">
                          <span lang="de" className="line-clamp-2 text-pretty [@media(min-width:640px)_and_(max-height:859px)]:line-clamp-1 font-medium leading-snug text-foreground [overflow-wrap:anywhere]">{b.title}</span>
                          <span className="block text-meta text-muted-foreground">
                            {[b.committee, b.session_date && formatDate(b.session_date), b.outcome && ERGEBNIS[b.outcome]].filter(Boolean).join("\u00a0· ")}
                          </span>
                        </span>
                      </Link>
                    ))}
                  </div>
                )}
               </div>
                <div className="mt-1 border-t border-border pt-1">
                  <Link href={sucheHref(q.slice(0, SUCHE_MAX))} {...eintrag(ziele.length - 1)}>
                    <span className="min-w-0 flex-1 truncate font-semibold text-primary">
                      {!laedt && antwort ? `Alle ${antwort.total.toLocaleString("de-DE")} Treffer` : "Alle Treffer"} zu „{q}“
                    </span>
                    <ArrowRight className="h-4 w-4 flex-none text-primary" aria-hidden />
                  </Link>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {keywords.length > 0 && (
        // Am Handy steht hier gerade die Vorschau; am Rechner liegt sie darüber.
        <nav aria-label="Stichwörter aus den letzten Sitzungen" className={cn("mt-3 flex-wrap gap-2 sm:flex", auf ? "hidden" : "flex")}>
          {keywords.map((k) => (
            <Link key={k} href={sucheHref(k)} prefetch={false}
              className="inline-flex min-h-11 items-center rounded-full border border-primary/25 bg-card/80 px-3.5 text-sm font-medium text-primary transition-colors hover:bg-primary/10">
              {k}
            </Link>
          ))}
        </nav>
      )}
    </div>
  );
}

function Kicker({ id, children }: { id: string; children: React.ReactNode }) {
  return <div id={id} className="px-2.5 pb-0.5 pt-2 text-meta font-semibold text-muted-foreground">{children}</div>;
}

/** Eine ganze Frage braucht ein Konto. Sie reist als Rücksprung durch
 *  Registrierung und Anmeldung; die Marke im Tab (`chipMerken`) sagt der
 *  Fragen-Seite, dass sie wirklich hier gestellt wurde. */
function Frage({ frage, angemeldet, treffer, knopf }: {
  frage: string;
  angemeldet: boolean;
  /** `null`, solange die Suche nicht geantwortet hat. */
  treffer: number | null;
  knopf: React.RefObject<HTMLAnchorElement | null>;
}) {
  const ziel = frageLink(frage);
  const merken = () => chipMerken(frage);
  const signal = "inline-flex min-h-11 items-center justify-center rounded-xl bg-signal px-5 text-sm font-semibold text-signal-foreground transition-opacity hover:opacity-90";
  if (angemeldet) {
    return (
      <div data-frage="" className="flex flex-wrap items-center justify-between gap-3 p-4">
        <p className="text-sm text-foreground">Das ist eine Frage für „Frag den Rat“.</p>
        <Link ref={knopf} href={ziel} prefetch={false} onClick={merken} className={cn(signal, "w-full sm:w-auto")}>Antwort holen <ArrowRight className="ml-1.5 h-4 w-4" aria-hidden /></Link>
      </div>
    );
  }
  return (
    <div data-frage="">
      <div className="p-4 sm:p-5">
        <div className="flex items-start gap-3">
          <Mascot regung="nickt" decorative className="-ml-2 -mt-1 h-14 w-14 flex-none" />
          <div className="min-w-0">
            <p className="font-display text-lg font-bold leading-snug text-foreground">Deine Frage ist notiert.</p>
            <p className="mt-0.5 text-sm text-muted-foreground">Die Antwort mit Quellen gibt es mit einem kostenlosen Konto.</p>
          </div>
        </div>
        <div className="mt-3.5 flex flex-col gap-2.5 sm:flex-row">
          <Link ref={knopf} href={mitRuecksprung("/register", ziel)} prefetch={false} onClick={merken} className={signal}>
            Konto anlegen<span className="winzig:hidden">&nbsp;und Antwort sehen</span>
          </Link>
          <Link href={mitRuecksprung("/login", ziel)} prefetch={false} onClick={merken}
            className="inline-flex min-h-11 items-center justify-center rounded-xl border border-border px-5 text-sm font-semibold text-foreground transition-colors hover:bg-accent">
            Anmelden
          </Link>
        </div>
      </div>
      {treffer !== 0 && (
        <Link href={sucheHref(frage.slice(0, SUCHE_MAX))} prefetch={false}
          className="flex min-h-12 items-center justify-between gap-3 border-t border-border px-4 text-sm font-semibold text-primary hover:bg-accent sm:px-5">
          <span>
            Ohne Konto: {treffer ? `${treffer.toLocaleString("de-DE")} ` : ""}{treffer === 1 ? "Beschluss" : "Beschlüsse"}
            <span className="winzig:hidden"> dazu</span>
          </span>
          <ArrowRight className="h-4 w-4 flex-none" aria-hidden />
        </Link>
      )}
    </div>
  );
}
