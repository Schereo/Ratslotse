"use client";

/**
 * Bausteine einer „Frag den Rat"-Antwort — geteilt zwischen dem Gespräch
 * (`council-qa.tsx`) und der öffentlichen Teilen-Seite (`app/g/page.tsx`).
 *
 * Vorher hatte die Teilen-Seite einen eigenen, ärmeren Nachbau: Debatten,
 * Presse, Anlagen und Parteien fehlten dort ganz, und ihr Markdown-Parser
 * setzte einen ganzen Absatz fett, sobald er mit „## " begann (Tims Befund
 * 10.08.). Beide Seiten rendern jetzt dieselben Komponenten — was im
 * Gespräch steht, steht auch im geteilten Link.
 *
 * Design: web/frontend/DESIGNSPRACHE.md — Mono-Kicker über jedem Block,
 * gestrichelter Rahmen für Externes, Paraphrasen kursiv ohne Anführungszeichen.
 */

import { teileKursiv } from "@/lib/kursiv";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, CalendarDays, ChevronDown, ChevronUp, ExternalLink, FileDown, FileText, Landmark, Loader2, MessageSquarePlus, MessagesSquare, Newspaper, type LucideIcon } from "lucide-react";
import { vielfaeltigeAuswahl } from "@/lib/debatten";
import { berlinNow, localTodayISO } from "@/lib/live";
import { cn } from "@/lib/utils";
import { personHref } from "@/lib/routes";
import { nurHttps } from "@/lib/externer-link";
// Reine Beleg-/Datums-Logik liegt in lib/qa-belege.ts — ohne "use client",
// damit auch die Server-Komponente app/g sie AUFRUFEN kann (aus einem
// Client-Modul kämen dort nur Referenzen an, keine Funktionen).
import {
  ANL_EXACT_RE, ANL_SOURCE, anlageNummer, anlagenBuchstaben, anlagenNr, BELEG_SPLIT_RE,
  CITE_EXACT_RE, CITE_SOURCE, citationIds, datenEindeutschen, fmtDatumKurz,
} from "@/lib/qa-belege";
import { markiereBegriffe } from "@/components/glossary-text";
import { Marke, RICHTUNG, TabellenLegende } from "@/components/tabellen-lesehilfen";
import { istTabellenZeile, leseTabelle } from "@/lib/antwort-tabelle";
import { tabellenAuswertung, zahlenSpalten } from "@/lib/bausteine";
import {
  hasNameSignal, namensWoerterDavor, parteiAusListenpunkt, parteienPassen, parteiKuerzel, perPartei, personBadgeLabel, perVollname,
} from "@/lib/person-badge";
import { api, apiUrl } from "@/lib/api";
import type { ApiAntwort } from "@/lib/vertrag";
import { Zeitreihe } from "@/components/grafik/zeitreihe";
import { SuchwegKlappe, SuchwegListe } from "@/components/suchweg";
import type { SuchwegEintrag } from "@/lib/qa-schritte";

/* ------------------------------ Typen ------------------------------ */

export type PresseHinweis = { title: string; url: string; date: string | null;
  /** Anriss der Meldung (600 Zeichen aus dem Volltext). Ältere gespeicherte
   *  Gespräche kennen das Feld nicht — dann bleibt es die reine Titelzeile. */
  excerpt?: string };

/** Ein Paragraf der Geschäftsordnung des Rates, wie ihn
 *  `council/rules_of_procedure.py::card` ausliefert — Wortlaut samt Sprung auf
 *  die Seite im PDF der Stadt. */
export type RulesOfProcedureSection = {
  number: string; label: string; title: string; part: string; url: string; text: string;
};

/** Die Karte „Aus der Geschäftsordnung". `version` ist fertiger Text vom
 *  Server (Fassung, Beschluss, Wahlperiode); `state` sagt, ob sie noch gilt. */
export type RulesOfProcedureCard = {
  title: string; full_title: string; version: string;
  state: "current" | "term_ended" | "superseded";
  url: string;
  sections: RulesOfProcedureSection[];
  /** Nur bei der Frage nach dem Ganzen: das Inhaltsverzeichnis. */
  contents: { label: string; title: string; url: string }[];
};

/** Task 33: Anlagen-Fundstelle (Gutachten, Konzept, Stellungnahme) aus der
 *  schnellen oder gründlichen Recherche. */
export type AnlagenHinweis = {
  /** Beleg-Nummer aus dem Recherchepfad; im Text steht sie als „[A<n>]".
   *  So heißt das Feld im Strom und in Schnappschüssen; gespeicherte
   *  Gespräche von vor dem Wire-Umbau tragen `nr`. Gelesen wird über
   *  `anlageNummer`, das beides kennt. */
  number?: number | null;
  nr?: number | null;
  label: string | null; url: string | null;
  template_number: string | null; template_title: string | null; excerpt: string;
};

/** Task 16: Wortbeitrag aus einem Sitzungsprotokoll (Rede, Anfrage,
 *  Einwohnerfrage oder Verwaltungs-Zusage) im Belege-Bereich. */
/** Die Grafik zur Antwort — Rohreihen aus dem Backend, nie vom Modell.
 *
 *  Der Vertrag steht in `council/qa.py` (geld_grafik): Die Daten kommen aus
 *  dem Store, mit denselben Zahlen, die auch in den Prompt gehen. Das Modell
 *  weiß nicht einmal, dass es die Grafik gibt — sie hängt am
 *  Quellen-Ereignis, nicht an der Antwort. */
export type QaGrafik = {
  kind: string;
  title: string;
  unit: string;
  nachkomma: number;
  series: { year: number; value: number }[];
  note?: string | null;
  source?: string | null;
  /** Anschlussstelle in den Haushalts-Bereich — der Link erscheint nur
   *  hinter dem Umgebungs-Gate (auf Prod ist /haushalt ein 404). */
  mehr?: { href: string; label: string } | null;
};

export type DebattenHinweis = {
  /** Kennung des Beitrags — für den Abgleich mit nachgeladenen Beiträgen. */
  id?: number | null;
  /** Das Backend liefert `kind`/`agenda_item`; gespeicherte Gespräche und
   *  Snapshots tragen noch `art`/`top`. Gelesen wird über `debatteArt`/
   *  `debatteTop`, die beides kennen. */
  kind?: string | null; agenda_item?: string | null;
  speaker: string | null; party: string | null; art?: string;
  top?: string | null; excerpt: string; committee: string | null; date: string | null;
  /** getfile-URL des Protokoll-PDFs — ältere gespeicherte Gespräche kennen
   *  das Feld nicht, dann fehlt schlicht das Icon. */
  minutes_url?: string | null;
  /** PDF-Seite der Fundstelle (über den Sprecher-Namen verankert) —
   *  null/fehlend = Link aufs ganze PDF, nie eine geratene Seite. */
  minutes_page?: number | null;
};

/** Personen-Badge-Eintrag aus /council/people-directory (Tims Wunsch 12.08.):
 *  Ratsmitglieder mit Partei, Verwaltung mit geerntetem Amt; `aktiv` heißt in
 *  den letzten zwölf Monaten in einer Anwesenheitsliste gesehen. */
export type PersonEintrag = {
  slug: string; name: string | null; vorname: string; nachname: string;
  /** "blocker": Gäste/Protokoll/beratende Mitglieder — nie ein Badge, aber
   *  ihr Nachname macht einen kahlen Nachnamen im Text mehrdeutig (Tims
   *  Oltmanns-Befund 12.08.).
   *  "beratend": beratendes Mitglied eines Ausschusses (Verband, Beirat,
   *  Fachperson) — dem Rat gehört es nicht an.
   *  "participation": nur aus dem Beteiligungsbericht bekannt — Aufsichtsorgane
   *  der städtischen Gesellschaften (Landkreis, Belegschaft,
   *  Mitgesellschafter). `von`/`bis` sind hier BERICHTSJAHRGÄNGE, nicht
   *  Sitzungsjahre, und `aktiv` heißt „steht im jüngsten Bericht". */
  art: "council" | "advisory" | "city" | "participation" | "blocker";
  party: string | null; role: string | null;
  /** Fraktions-Phasen mit Zeitraum — NUR bei Wechslern gesetzt (13 Personen im
   *  Bestand). `party` ist die heutige; hier steht, was vorher war. */
  phasen?: { party: string; von: string; bis: string }[] | null;
  aktiv: boolean; von: string | null; bis: string | null;
};

// Das Lexikon einmal je Seite laden — ein Modul-Promise statt Fetch je Turn;
// der Endpunkt ist public (auch die geteilte Seite braucht ihn) und cacht
// serverseitig sechs Stunden.
let _lexikonPromise: Promise<PersonEintrag[]> | null = null;

function usePersonenLexikon(): PersonEintrag[] {
  const [lex, setLex] = useState<PersonEintrag[]>([]);
  useEffect(() => {
    _lexikonPromise ||= fetch(apiUrl("/council/people-directory"),
      { credentials: "include" })
      .then((r) => (r.ok ? r.json() : { people: [] }))
      // Das Feld heißt seit dem englischen Vertrag `people`; das alte
      // `personen` las still eine leere Liste — die Marken fehlten.
      .then((b) => (b?.people ?? []) as PersonEintrag[])
      .catch(() => [] as PersonEintrag[]);
    let lebt = true;
    void _lexikonPromise.then((p) => { if (lebt) setLex(p); });
    return () => { lebt = false; };
  }, []);
  return lex;
}

const falteName = (t: string) =>
  t.toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss");

// Exakte Partei-Labels (gefaltet, ohne Satzzeichen) — NUR solche Klammern
// werden nach einem Badge geschluckt. „(FDP-Fraktion vom 28.07.2026)" trägt
// mehr als das Label und bleibt deshalb stehen.
const _KLAMMER_LABELS = new Set([
  "spd", "cdu", "fdp", "volt", "afd", "bsw", "linke", "die linke",
  "gruene", "die gruenen", "buendnis 90 die gruenen", "buendnis90 die gruenen",
  "fuer oldenburg", "fdp volt", "piraten", "die partei",
]);

function klammerIstParteiLabel(inhalt: string, badgePartei: string | null): boolean {
  if (!badgePartei) return false;
  const gefaltet = falteName(inhalt).replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim();
  if (!_KLAMMER_LABELS.has(gefaltet)) return false;
  // Die Klammer muss DIESELBE Partei meinen wie das Badge daneben.
  return parteiKuerzel(inhalt) === parteiKuerzel(badgePartei);
}

/** Kleines Zugehörigkeits-Badge hinter einem Personennamen: Punkt in
 *  Parteifarbe (Verwaltung: Hafenblau „Stadt", Ehemalige: grau „ehem.") plus
 *  Kürzel; Tipp öffnet den Peek mit Rolle, belegtem Zeitraum und — bei
 *  Ratsmitgliedern — dem Link zur Personen-Seite. */
/** V-06: Sprecher-Zeilen in Debatten und Parteien-Kernaussagen sollen
 *  dieselben Badges tragen wie Namen im Fließtext. Dort läuft ein
 *  Prosa-Matcher; hier steht der Name schon isoliert da, also genügt die
 *  Nachnamen-Suche — MIT derselben Vorsichtsregel: Bei Namensvettern
 *  entscheiden nur BELEGTE Merkmale (Vorname, sonst Fraktion und Sitzungsjahr
 *  der Zeile), sonst gibt es kein Badge (lieber keins als ein geratenes, Tims
 *  Oltmanns-Befund). */
function usePersonSuche(): (name: string, party?: string | null,
                           year?: number | null) => PersonEintrag | null {
  const lexikon = usePersonenLexikon();
  const map = useMemo(() => {
    const m = new Map<string, PersonEintrag[]>();
    for (const p of lexikon || []) {
      if (!p.nachname || p.nachname.length < 3) continue;
      const l = m.get(p.nachname) || [];
      l.push(p);
      m.set(p.nachname, l);
    }
    return m;
  }, [lexikon]);
  return (name: string, party?: string | null, year?: number | null) => {
    const woerter = (name || "").match(/[A-ZÄÖÜ][A-Za-zÄÖÜäöüß-]{2,}/g);
    if (!woerter || map.size === 0) return null;
    const nachname = falteName(woerter[woerter.length - 1]);
    const kandidaten = map.get(nachname);
    if (!kandidaten || kandidaten.length === 0) return null;
    if (kandidaten.length === 1) {
      const p = kandidaten[0];
      return p.art === "blocker" || !p.name ? null : p;
    }
    const vornamen = woerter.slice(0, -1).map(falteName);
    const treffer = kandidaten.filter(
      (p) => p.name && vornamen.some((v) => falteName(p.name!.split(" ")[0] || "") === v));
    if (treffer.length === 1 && treffer[0].art !== "blocker") return treffer[0];
    // Derselbe Mensch zweimal im Lexikon („Ruth Regina" und „Ruth
    // Drügemöller"): Der volle Name der Zeile entscheidet.
    const voll = perVollname(kandidaten, woerter.slice(0, -1), woerter[woerter.length - 1]);
    if (voll && voll.art !== "blocker") return voll;
    // Kein Vorname im Protokoll — dann entscheiden die anderen BELEGTEN
    // Merkmale der Zeile: erst die Fraktion, dann das Sitzungsjahr. Beides
    // steht in den Daten, nichts davon ist geraten.
    let echte = kandidaten.filter((p) => p.name && p.art !== "blocker");
    // (1) Fraktion. „Behrens (SPD)" ist unter neun Lexikon-Behrens genau
    // einer, „Schilling" je nach Fraktion Rita (Grüne) oder Michael (CDU).
    // Nennt die Zeile eine erkannte Fraktion, in der KEINER der Kandidaten
    // steht, gibt es kein Badge: Die Zeile widerspricht dann dem Lexikon
    // (Vally Finke saß 2022 für die SPD, heute für „Für Oldenburg"), und ein
    // Badge würde eine Zugehörigkeit behaupten, die neben der Zeile falsch
    // aussieht. Es bewahrt außerdem vor echten Fehlgriffen: „Dr. Niewerth
    // Baumann (CDU)" hätte sonst das Badge von Udo Baumann bekommen.
    const k = parteiKuerzel(party ?? null);
    if (k !== "Rat") {
      echte = echte.filter((p) => hatteFraktion(p, k, year));
      if (echte.length === 0) return null;
      if (echte.length === 1) return echte[0];
    }
    // (2) Sitzungsjahr gegen den belegten Zeitraum. Tanja Behrens saß 2018
    // eine Sitzung lang im Rat — ein „Behrens" von 2025 ist damit zwangsläufig
    // Paul Behrens. Am Prod-Bestand gemessen bringt die Stufe rund 1.400
    // weitere Beiträge, ohne einer Zuordnung der Fraktions-Stufe zu
    // widersprechen (21.08.2026).
    if (!year) return null;
    const imZeitraum = echte.filter(
      (p) => p.von && p.bis && Number(p.von) <= year && year <= Number(p.bis));
    return imZeitraum.length === 1 ? imZeitraum[0] : null;
  };
}

/** Gehörte diese Person (damals) zu dieser Fraktion? Die heutige Zugehörigkeit
 *  reicht nicht: Vally Finke saß 2022 für die SPD und sitzt heute für „Für
 *  Oldenburg" — ihre Beiträge von damals tragen zu Recht das SPD-Label
 *  (Tims Befund 21.08.2026). Belegt bleibt es trotzdem: Gewertet wird nur, was
 *  in den Anwesenheitslisten steht, und mit Jahr auch nur die passende Phase.
 *  Wer eine Fraktion nie hatte, bekommt weiter kein Badge — „Dr. Niewerth
 *  Baumann (CDU)" wird so nicht zu Udo Baumann. */
function hatteFraktion(p: PersonEintrag, kuerzel: string, year?: number | null): boolean {
  if (parteienPassen(parteiKuerzel(p.party), kuerzel)) return true;
  return (p.phasen ?? []).some((ph) =>
    parteienPassen(parteiKuerzel(ph.party), kuerzel)
    && (!year || (Number(ph.von) <= year && year <= Number(ph.bis))));
}

/** Gruppen-Toleranz beim Fraktions-Vergleich: Die Protokolle labeln mal die
 *  Gruppe („FDP/Volt"), mal die Einzelpartei — Daniela Pfeiffer steht im
 *  Lexikon als FDP, ihre Wortbeiträge tragen „FDP/Volt". Beides ist dieselbe
 *  Zugehörigkeit; alles andere muss exakt stimmen. */
// `parteienPassen` steht in lib/person-badge.ts — dieselbe Gruppen-Toleranz
// gilt dort für die Partei aus einem Listenpunkt.

/** Jahreszahl aus einem Datum — die Zeilen tragen es mal als ISO
 *  („2025-06-30"), mal deutsch („30.06.2025"); die erste vierstellige Zahl
 *  ist in beiden Fällen das Jahr. */
function jahrAus(date?: string | null): number | null {
  const treffer = (date || "").match(/\d{4}/);
  return treffer ? Number(treffer[0]) : null;
}

/** Sprechername mit Badge, wenn die Person eindeutig im Lexikon steht.
 *  `party` ist die Fraktion, unter der die Zeile den Beitrag führt: Sie
 *  trennt Namensvettern (s. o.) und wird mit `zeigePartei` hinter dem Namen
 *  ausgegeben — aber NUR, wenn sie mehr sagt als das Badge. „Woltmann ·CDU
 *  (CDU)" war doppelt gemoppelt (Tims Befund 21.08.); „Grösch ·ehem.
 *  (Naturschutzbund)" bleibt dagegen stehen, weil „ehem." die Fraktion nicht
 *  nennt. */
export function SprecherName({ name, party, date, zeigePartei = false }: {
  name: string; party?: string | null; date?: string | null; zeigePartei?: boolean;
}) {
  const suche = usePersonSuche();
  const p = suche(name, party, jahrAus(date));
  // Das Badge zeigt die Zugehörigkeit ZUR ZEIT DES BEITRAGS, nicht die von
  // heute: So wurde der Beitrag gehalten, und so steht er in der Quelle. Dass
  // sie heute eine andere ist, sagt das Badge daneben (s. PersonBadge).
  const zeilenPartei = p && p.art === "council" && parteiKuerzel(party ?? null) !== "Rat"
    ? party ?? null : null;
  const label = p ? (zeilenPartei ? parteiKuerzel(zeilenPartei) : personBadgeLabel(p)) : null;
  const doppelt = !!label && label !== "Rat" && label === parteiKuerzel(party ?? null);
  return (
    <>
      {name}
      {p && <PersonBadge p={p} zeilenPartei={zeilenPartei} />}
      {zeigePartei && party && !doppelt ? ` (${party})` : ""}
    </>
  );
}

export function PersonBadge({ p, zeilenPartei = null }: {
  p: PersonEintrag;
  /** Fraktion, unter der die ZEILE den Beitrag führt (nur Quellen/Debatten).
   *  Gesetzt heißt: Das Badge zeigt sie statt der heutigen Zugehörigkeit. */
  zeilenPartei?: string | null;
}) {
  const [offen, setOffen] = useState(false);
  // Das Peek wird FEST am Bildschirm positioniert und in den sichtbaren
  // Bereich geklemmt. Zwei Anläufe zuvor scheiterten je an einer anderen
  // Kante: rechts lief es aus dem Text, dann (rechtsbündig geöffnet) links
  // aus dem Bild, wenn die Person früh in der Zeile steht (Tims Befund
  // 12.08.). Mit position: fixed spielt außerdem kein overflow-hidden eines
  // Vorfahren mehr hinein. Beim Scrollen schließt es — mitwandern wäre
  // Bewegung ohne Nutzen.
  const BREITE = 256;   // = w-64
  const RAND = 8;
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  const ref = useRef<HTMLSpanElement>(null);
  const oeffnen = () => {
    if (offen) { setOffen(false); return; }
    const r = ref.current?.getBoundingClientRect();
    if (r) {
      const links = Math.min(Math.max(r.left, RAND), window.innerWidth - BREITE - RAND);
      const platzUnten = window.innerHeight - r.bottom;
      // Unter dem Badge, außer es ist unten zu eng — dann darüber.
      const oben = platzUnten > 190 || r.top < 190 ? r.bottom + 6 : r.top - 6 - 176;
      setPos({ left: Math.max(RAND, links), top: Math.max(RAND, oben) });
    }
    setOffen(true);
  };
  useEffect(() => {
    if (!offen) return;
    const zu = (e: MouseEvent | TouchEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOffen(false);
    };
    const zuBeiScroll = () => setOffen(false);
    document.addEventListener("mousedown", zu);
    document.addEventListener("touchstart", zu);
    window.addEventListener("scroll", zuBeiScroll, { passive: true });
    return () => {
      document.removeEventListener("mousedown", zu);
      document.removeEventListener("touchstart", zu);
      window.removeEventListener("scroll", zuBeiScroll);
    };
  }, [offen]);

  // Seit wann jemand wo sitzt, weiß das Lexikon — was die Zeile sagt, gilt
  // hier trotzdem vor: Der Beitrag stammt aus dieser Zeit.
  const gewechselt = !!zeilenPartei
    && !!p.party
    && !parteienPassen(parteiKuerzel(zeilenPartei), parteiKuerzel(p.party));
  // „beteiligung" und „beratend" tragen einen neutralen Punkt und KEINE
  // Parteifarbe: Weder der Beteiligungsbericht noch eine Ausschuss-Beratung
  // nennt eine Fraktion. Ohne die eigenen Zweige fielen sie in
  // `parteiKuerzel(null)` — und das antwortet „Rat".
  const dot = zeilenPartei ? parteiDot(zeilenPartei)
    : !p.aktiv ? { bg: "hsl(209 10% 62%)", ring: false }
    : p.art === "city" ? { bg: "#0764a6", ring: false }
    : p.art === "participation" ? { bg: "hsl(209 10% 62%)", ring: true }
    : p.art === "advisory" ? { bg: "hsl(209 18% 65%)", ring: true }
    : parteiDot(p.party || "");
  const label = zeilenPartei ? parteiKuerzel(zeilenPartei) : personBadgeLabel(p);
  const role = p.role
    || (p.art === "council" ? `Ratsmitglied${p.party ? ` · ${p.party}` : ""}`
      : p.art === "participation" ? "Aufsichtsorgan einer städtischen Gesellschaft"
      : p.art === "advisory" ? "Beratendes Mitglied"
      : "Stadtverwaltung");
  // Der Zeitraum sagt, WORAUS wir die Person kennen. Bei den Aufsichtsorganen
  // sind das Berichtsjahrgänge, nicht Sitzungen — „In den Sitzungen seit
  // 2022" wäre für eine Betriebsratsvorsitzende schlicht falsch.
  const period = p.art === "participation"
    ? (p.von && p.bis
      ? (p.von === p.bis ? `Im Beteiligungsbericht ${p.von}`
        : `In den Beteiligungsberichten ${p.von}–${p.bis}`)
      : null)
    : p.aktiv
      ? (p.von ? `In den Sitzungen seit ${p.von}` : null)
      : (p.von && p.bis ? `In den Sitzungen ${p.von}–${p.bis}` : null);

  return (
    <span ref={ref} className="relative inline-block align-baseline">
      <button type="button" onClick={oeffnen}
        aria-expanded={offen} title={`${p.name} — ${role}`}
        className="ml-1 inline-flex -translate-y-[1px] items-center gap-1 rounded-full border border-border bg-card px-1.5 py-px align-baseline text-[10px] font-medium leading-[14px] text-muted-foreground transition-colors hover:bg-muted hover:text-foreground">
        <span aria-hidden className={cn("h-[7px] w-[7px] shrink-0 rounded-full", dot.ring && "ring-1 ring-border")}
          style={{ backgroundColor: dot.bg }} />
        {label}
      </button>
      {/* Der Halbsatz, der die Zeit einordnet: „Finke ·SPD (heute Für
          Oldenburg)". Er erscheint nur, wenn sich die Zugehörigkeit
          tatsächlich geändert hat — der Wechsel zwischen Gruppen-Label und
          Einzelpartei („FDP/Volt" ↔ „FDP") ist keiner. */}
      {gewechselt && (
        <span className="ml-1 text-[10.5px] font-normal text-muted-foreground">
          (heute {p.aktiv ? p.party : "nicht mehr im Rat"})
        </span>
      )}
      {offen && pos && (
        <span
          className="fixed z-50 block w-64 rounded-xl border border-border bg-card p-3 text-left shadow-lg"
          style={{ left: pos.left, top: pos.top }}>
          <span className="block text-[13px] font-semibold text-foreground">{p.name}</span>
          <span className="mt-0.5 block text-[11.5px] text-muted-foreground">
            {p.aktiv ? role : `Ehemals: ${role}`}
          </span>
          {gewechselt && (
            <span className="mt-1 block text-[11px] leading-relaxed text-muted-foreground">
              Zum Zeitpunkt des Beitrags: <strong className="font-semibold text-foreground">{zeilenPartei}</strong>
            </span>
          )}
          {period && (
            <span className="mt-1 block text-[10.5px] text-muted-foreground">{period}</span>
          )}
          {/* Verwaltung verlinkt nur mit ERKANNTEM Amt (Tims Wunsch 19.08.) —
              ohne rolle liefert /person/{slug} 404 (verwaltung_detail() im
              Backend), und ein toter Link ist schlimmer als kein Link (#588). */}
          {(p.art === "council" || (p.art === "city" && p.role)) && (
            /* Next-Link statt <a>: Der harte Reload warf beim Zurückkommen
               den Gesprächs-State weg (Tims Befund 12.08.) — client-seitig
               bleibt die History intakt und der Restore greift. */
            <Link href={personHref(p.slug)}
              className="mt-1.5 inline-flex items-center gap-1 text-[11.5px] font-medium text-primary hover:underline">
              Zur Personen-Seite <ArrowRight className="h-3 w-3" aria-hidden />
            </Link>
          )}
        </span>
      )}
    </span>
  );
}

export type ParteiMeinung = {
  party: string; stance?: "dafür" | "dagegen" | "offen" | "gewandelt";
  position: string; unanimous: boolean; note: string | null;
  kernaussage: { text: string; speaker: string | null; date: string | null } | null;
  contributions: number;
  beitraege_liste?: { speaker: string | null; date: string; art: string | null;
    committee: string | null; text: string }[];
};

/* --------------------------- Antworttext ---------------------------- */

/** The small numbered chip that marks a source at a statement — in the
 *  answers of „Frag den Rat“ and in the reading chapters of a topic page. */
export const ZITAT_CHIP = "mx-0.5 inline-flex h-4 min-w-4 -translate-y-[3px] items-center justify-center rounded bg-primary/10 px-1 align-baseline text-[10px] font-semibold leading-none text-primary no-underline transition-colors hover:bg-primary/20";

/**
 * Antworttext mit Fußnoten und SPARSAMEM Markdown: "[id]" → nummerierte Chips;
 * "**fett**" → <strong>; "*kursiv*" → <em> (lib/kursiv.ts); "- "-Zeilen → echte Liste; "## " → Zwischen-
 * überschrift (NUR diese eine Zeile, nicht der Rest des Absatzes);
 * Leerzeilen → Absätze. Streaming-fest: ein offenes "**" bleibt Text.
 *
 * Im Gespräch öffnet ein Chip das Beleg-Peek (`onJump`); auf der geteilten
 * Seite gibt es kein Peek — dort verlinkt `quelleHref` auf die Quellenliste.
 */
export function AntwortText({ text: rohtext, idToNum, onJump, quelleHref,
  anlBuchstaben, onAnlage, ankerPrefix, berichtKoepfe, personen, tabellenHilfen, ende }: {
  text: string; idToNum: Map<number, number>;
  onJump?: (id: number) => void;
  quelleHref?: (nummer: number) => string;
  /** Anlagen-Belege des Recherche-Berichts: nr → a/b/c. */
  anlBuchstaben?: Map<number, string>;
  onAnlage?: (nr: number) => void;
  /** RG-10: „## "-Köpfe bekommen ids `${ankerPrefix}-${i}` für Sprungmarken. */
  ankerPrefix?: string;
  /** RG-10: Bericht-Köpfe größer (Display-Font) statt der kompakten Task-32-Optik. */
  berichtKoepfe?: boolean;
  /** Personen-Lexikon für Zugehörigkeits-Badges hinter Namen (Tims Wunsch
   *  12.08.) — ohne Angabe lädt die Komponente es selbst (Modul-Cache). */
  personen?: PersonEintrag[];
  /** Je Markdown-Tabelle ihre Lesehilfen vom Server, in Lesereihenfolge
   *  (`table_analysis`, council/report_table.analyse_answer). */
  tabellenHilfen?: unknown[] | null;
  /** Steht am Ende der letzten Zeile, nicht in einer eigenen — die
   *  Schreibmarke, solange die Antwort wächst (components/strom-text.tsx). */
  ende?: React.ReactNode;
}) {
  const lexikon = usePersonenLexikon();
  const personenEff = personen ?? lexikon;
  // Nachname → Kandidaten (Blocker zählen mit). Deterministische Regeln
  // statt LLM: Ganzwort, kapitalisiert, Badge nur bei der ERSTEN Nennung
  // einer Person. Bei Namensvettern entscheidet AUSSCHLIESSLICH der Vorname
  // davor — die frühere „einzige Aktive gewinnt"-Heuristik hängte einem
  // Gast von 2019 das Badge einer 2026er-Person um (Tims Oltmanns-Befund):
  // lieber KEIN Badge als ein geratenes.
  const personenMap = useMemo(() => {
    const m = new Map<string, PersonEintrag[]>();
    for (const p of personenEff || []) {
      if (!p.nachname || p.nachname.length < 3) continue;
      const l = m.get(p.nachname) || [];
      l.push(p);
      m.set(p.nachname, l);
    }
    return m;
  }, [personenEff]);
  const badgesGesetzt = new Set<string>();
  // Die Partei, die der gerade gezeichnete Listenpunkt vorne fett nennt
  // („**FDP** unterstützt …") — sie trennt Namensvettern darin.
  let parteiHinweis: string | null = null;

  const mitPersonen = (s: string, keyBase: string): React.ReactNode => {
    if (personenMap.size === 0) return s;
    const re = /[A-ZÄÖÜ][A-Za-zÄÖÜäöüß-]{2,}/g;
    const teile: React.ReactNode[] = [];
    let last = 0;
    let m: RegExpExecArray | null;
    while ((m = re.exec(s))) {
      const kandidaten = personenMap.get(falteName(m[0]));
      if (!kandidaten) continue;
      let p: PersonEintrag | null = null;
      // Ein eindeutiger Nachname ist noch kein Name: „Danke der Nachfrage",
      // „gab es Streit" (s. lib/person-badge.ts). Ohne Zeichen im Text bleibt
      // er hier ohne Badge — eine spätere Nennung mit Vorname bekommt es.
      if (kandidaten.length === 1) {
        if (hasNameSignal(s, m.index, m.index + m[0].length, kandidaten[0].vorname)) {
          p = kandidaten[0];
        }
      } else {
        const davor = falteName((s.slice(0, m.index).trimEnd().split(/\s+/).pop() || "")
          .replace(/[^A-Za-zÄÖÜäöüß-]/g, ""));
        const perVorname = kandidaten.filter((k) => k.vorname && k.vorname === davor);
        if (perVorname.length === 1) p = perVorname[0];
        if (!p) p = perVollname(kandidaten, namensWoerterDavor(s, m.index), m[0]);
        if (!p && parteiHinweis) {
          const k = perPartei(kandidaten, parteiHinweis);
          // Auch hier muss der Nachname ALS Name dastehen („Paul erklärte").
          if (k && hasNameSignal(s, m.index, m.index + m[0].length, k.vorname)) p = k;
        }
      }
      if (!p || p.art === "blocker" || badgesGesetzt.has(p.slug)) continue;
      badgesGesetzt.add(p.slug);
      let ende = m.index + m[0].length;
      teile.push(s.slice(last, ende));
      teile.push(<PersonBadge key={`${keyBase}-p-${p.slug}`} p={p} />);
      // „Ulf Prange ·SPD (SPD)" — nennt der Text die Partei direkt hinter dem
      // Namen noch einmal in Klammern, ersetzt das Badge sie (Tims Befund
      // 12.08.). Geschluckt wird NUR das nackte Partei-Label derselben Partei.
      const klammer = s.slice(ende).match(/^\s*\(([^()]{2,40})\)/);
      if (klammer && klammerIstParteiLabel(klammer[1], p.party)) {
        ende += klammer[0].length;
        re.lastIndex = ende;
      }
      last = ende;
    }
    if (teile.length === 0) return s;
    teile.push(s.slice(last));
    return teile;
  };
  // Fachwörter erklären, wo sie stehen. Ein Begriff je Antwort nur einmal —
  // deshalb ein Set über den ganzen Text, wie bei den Personen-Badges.
  // Die Reihenfolge ist nicht beliebig: Erst die Personen, dann das Glossar
  // über das, was als reiner Text übrig bleibt. Andersherum liefe die
  // Namenssuche über Knoten statt über Zeichen und fände nichts mehr.
  const begriffeGesetzt = new Set<string>();
  const mitLexika = (s: string, keyBase: string): React.ReactNode => {
    const nachPersonen = mitPersonen(s, keyBase);
    if (typeof nachPersonen === "string") {
      return markiereBegriffe(nachPersonen, keyBase, begriffeGesetzt)
        .map((n, i) => <Fragment key={`${keyBase}-b-${i}`}>{n}</Fragment>);
    }
    return (nachPersonen as React.ReactNode[]).map((teil, i) =>
      typeof teil === "string"
        ? <Fragment key={`${keyBase}-b-${i}`}>
            {markiereBegriffe(teil, `${keyBase}-${i}`, begriffeGesetzt)
              .map((n, j) => <Fragment key={j}>{n}</Fragment>)}
          </Fragment>
        : teil);
  };
  // Belege ohne Gegenstück fliegen SAMT führendem Leerzeichen raus (der Deep-
  // Bericht wird roh gespeichert, nur die schnelle Antwort putzt serverseitig).
  // Ohne das bliebe „… nichts her ." mit einer Lücke vor dem Punkt stehen.
  const text = datenEindeutschen(rohtext).replace(
    new RegExp(String.raw`\s*(${CITE_SOURCE}|${ANL_SOURCE})`, "g"),
    (treffer, klammer: string) =>
      (ANL_EXACT_RE.test(klammer)
        ? anlBuchstaben?.has(anlagenNr(klammer))
        : citationIds(klammer).some((id) => idToNum.has(id)))
        ? treffer : "");
  // Laufender Kopf-Index über ALLE Blöcke — muss mit berichtAbschnitte()
  // deckungsgleich zählen, sonst springen die Chips daneben.
  let kopfIndex = -1;
  // Laufender Tabellen-Index: die i-te Tabelle bekommt die i-ten Lesehilfen —
  // der Server schneidet die Tabellen genauso (report_table.markdown_tables).
  let tabellenIndex = -1;
  const inline = (chunk: string, keyBase: string) => {
    const parts = chunk.split(BELEG_SPLIT_RE);
    return parts.map((part, i) => {
      if (ANL_EXACT_RE.test(part)) {
        // Anlagen-Beleg: kleiner Buchstabe statt Zahl. Ohne bekannte Anlage
        // fällt der Marker weg — ein sichtbares „[A9]" wäre schlimmer als
        // gar kein Beleg.
        const nr = anlagenNr(part);
        const b = anlBuchstaben?.get(nr);
        if (!b) return null;
        const anlClass = "mx-0.5 inline-flex h-4 min-w-4 -translate-y-[3px] items-center justify-center rounded border border-primary/25 px-1 align-baseline text-[10px] font-semibold leading-none text-primary/90 no-underline transition-colors hover:bg-primary/10";
        return onAnlage ? (
          <button key={`${keyBase}-${i}`} type="button" onClick={() => onAnlage(nr)}
            title="Zur Anlage springen (Gutachten, Konzept, Stellungnahme)"
            aria-label={`Anlage ${b} anzeigen`} data-beleg={b} className={anlClass}>
            {b}
          </button>
        ) : (
          <a key={`${keyBase}-${i}`} href={`#anlage-${nr}`}
            title="Zur Anlage springen (Gutachten, Konzept, Stellungnahme)"
            aria-label={`Anlage ${b} anzeigen`} data-beleg={b} className={anlClass}>
            {b}
          </a>
        );
      }
      if (CITE_EXACT_RE.test(part)) {
        const ids = citationIds(part).filter((id) => idToNum.has(id));
        if (ids.length === 0) return null;
        return (
          <span key={`${keyBase}-${i}`} className="whitespace-nowrap">
            {ids.map((id) => {
              const nummer = idToNum.get(id)!;
              const chipClass = ZITAT_CHIP;
              return onJump ? (
                <button key={id} type="button" onClick={() => onJump(id)}
                  title="Zur zitierten Quelle springen" aria-label={`Quelle ${nummer} anzeigen`}
                  data-beleg={nummer} className={chipClass}>
                  {nummer}
                </button>
              ) : (
                <a key={id} href={quelleHref ? quelleHref(nummer) : `#source-${nummer}`}
                  title="Zur zitierten Quelle springen" aria-label={`Quelle ${nummer} anzeigen`}
                  data-beleg={nummer} className={chipClass}>
                  {nummer}
                </a>
              );
            })}
          </span>
        );
      }
      const seg = part.split(/(\*\*[^*]+\*\*)/g);
      return seg.map((s, j) =>
        /^\*\*[^*]+\*\*$/.test(s)
          ? <strong key={`${keyBase}-${i}-${j}`} className="font-semibold">{mitLexika(s.slice(2, -2), `${keyBase}-${i}-${j}`)}</strong>
          : <span key={`${keyBase}-${i}-${j}`}>{teileKursiv(s).map((k, n) => k.kursiv
              ? <em key={n}>{mitLexika(k.text, `${keyBase}-${i}-${j}-${n}`)}</em>
              : <span key={n}>{mitLexika(k.text, `${keyBase}-${i}-${j}-${n}`)}</span>)}</span>);
    });
  };

  const bloecke = text.split(/\n{2,}/);
  return (
    <>
      {bloecke.map((block, bi) => {
        // Drei Zeilenarten: „## "-Zwischenüberschrift (Task 32, lange
        // Antworten zu großen Themen), „- "-Listenzeile, Fließtext.
        const gruppen: { art: "kopf" | "unterkopf" | "liste" | "tabelle" | "text"; zeilen: string[] }[] = [];
        for (const z of block.split("\n")) {
          // Listen: „- " laut Prompt, „* " (auch verschachtelt) liefern die
          // Modelle im langen Recherche-Bericht trotzdem gelegentlich.
          // „### " (und tiefer) ebenso — als Unterkopf eine Stufe kleiner,
          // OHNE Anker: Die Sprungmarken zählen nur „## "-Köpfe, ein
          // mitgezählter Unterkopf verschöbe alle Chips (Tims Befund: die
          // Rauten standen als Rohtext in der Antwort).
          // Tabellen (Schalter `antwort-tabellen`): jede Zeile, die mit „|“
          // beginnt, gehört zum selben Tabellen-Block (lib/antwort-tabelle.ts).
          const art = istTabellenZeile(z) ? "tabelle" as const
            : z.trim().startsWith("## ") ? "kopf" as const
            : /^#{1,6}\s+/.test(z.trim()) ? "unterkopf" as const
            : /^[-*]\s+/.test(z.trim()) ? "liste" as const : "text" as const;
          const g = gruppen[gruppen.length - 1];
          if (g && g.art === art && (art === "liste" || art === "tabelle")) g.zeilen.push(z);
          else if (g && g.art === art && art === "text") g.zeilen.push(z);
          else gruppen.push({ art, zeilen: [z] });
        }
        // Die Schreibmarke gehört in die letzte Gruppe des letzten Blocks.
        const amEnde = (gi: number) =>
          ende != null && bi === bloecke.length - 1 && gi === gruppen.length - 1 ? ende : null;
        return (
          <span key={bi} className="block [&:not(:first-child)]:mt-2.5">
            {gruppen.map((g, gi) =>
              g.art === "kopf" ? (
                <span key={gi}
                  id={ankerPrefix ? `${ankerPrefix}-${++kopfIndex}` : undefined}
                  className={cn("block scroll-mt-16 first:mt-0",
                    berichtKoepfe
                      ? "mt-4 font-display text-lg font-bold tracking-tight"
                      : "mt-3 text-lese font-bold tracking-tight")}>
                  {inline(g.zeilen[0].trim().replace(/^##\s+/, ""), `${bi}-${gi}`)}{amEnde(gi)}
                </span>
              ) : g.art === "unterkopf" ? (
                <span key={gi}
                  className={cn("block first:mt-0",
                    berichtKoepfe
                      ? "mt-3 font-display text-lese font-bold tracking-tight"
                      : "mt-2.5 text-lese font-semibold tracking-tight")}>
                  {inline(g.zeilen[0].trim().replace(/^#{1,6}\s+/, ""), `${bi}-${gi}`)}{amEnde(gi)}
                </span>
              ) : g.art === "tabelle" ? (
                <Fragment key={gi}>
                  <AntwortTabelleBlock zeilen={g.zeilen}
                    hilfen={tabellenHilfen?.[++tabellenIndex]}
                    zelle={(t, k) => inline(t, `${bi}-${gi}-${k}`)} />
                  {amEnde(gi)}
                </Fragment>
              ) : g.art === "liste" ? (
                <ul key={gi} className="my-1.5 space-y-1 pl-1">
                  {g.zeilen.filter((z) => z.trim()).map((z, zi, alle) => (
                    <li key={zi} className="flex gap-2">
                      <span aria-hidden className="mt-[9px] h-1 w-1 shrink-0 rounded-full bg-primary/60" />
                      <span className="min-w-0 whitespace-normal">{(() => {
                        const zeile = z.trim().replace(/^[-*]\s+/, "");
                        parteiHinweis = parteiAusListenpunkt(zeile);
                        const knoten = inline(zeile, `${bi}-${gi}-${zi}`);
                        parteiHinweis = null;
                        return knoten;
                      })()}{zi === alle.length - 1 ? amEnde(gi) : null}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <span key={gi}>{inline(g.zeilen.join("\n"), `${bi}-${gi}`)}{amEnde(gi)}</span>
              ))}
          </span>
        );
      })}
    </>
  );
}

/**
 * Eine Tabelle in der Antwort — dieselbe Optik wie der Tabellen-Baustein der
 * Recherche (components/bericht-bausteine.tsx), aber die Zellen laufen durch
 * den Antwort-Renderer: Belegchips, Fettdruck, Personen und Fachwörter wie im
 * Fließtext. Zahlenspalten rechtsbündig, die erste Spalte benennt die Zeile.
 * Breiter als die Spalte? Dann scrollt die Tabelle, nicht die Seite.
 *
 * Mit den Lesehilfen des Servers (`hilfen`, report_table.analyse_answer):
 * ist die erste Spalte Zeit, steht zwischen zwei Zeilen ein Streifen mit
 * Abstand und Veränderung; kleinster und größter Wert je Spalte sind
 * markiert. Während die Antwort noch schreibt, gibt es sie nicht — die
 * Zeilenzahl passt dann nicht, und die Tabelle steht ohne.
 */
function AntwortTabelleBlock({ zeilen, zelle, hilfen }: {
  zeilen: string[];
  zelle: (text: string, key: string) => React.ReactNode;
  hilfen?: unknown;
}) {
  const t = leseTabelle(zeilen);
  if (!t) return null;
  const ohneBelege = (w: string) => w.replace(new RegExp(String.raw`\s*(${CITE_SOURCE}|${ANL_SOURCE})`, "g"), "").trim();
  const rechts = zahlenSpalten(t.kopf.length, t.zeilen.map((r) => r.map(ohneBelege)))
    .map((r, j) => r && j > 0);
  const a = hilfen ? tabellenAuswertung({ auswertung: hilfen }, t.zeilen.length, t.kopf.length) : null;
  return (
    // So breit wie ihr Inhalt, nicht wie die Spalte: Zwei Spalten über
    // 1000 px ließen ein Loch zwischen Jahr und Wert. Auf dem Telefon volle
    // Breite.
    <span className="my-3 block max-w-full whitespace-normal sm:w-fit">
      <span className="block overflow-x-auto rounded-xl border border-border/70 bg-card shadow-[0_1px_2px_rgba(0,0,0,0.04)] sm:min-w-[24rem]">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="bg-muted/40">{t.kopf.map((k, j) => (
              <th key={j} scope="col" className={cn("border-b border-border px-2 py-2 font-mono text-[10px] font-semibold uppercase text-muted-foreground sm:px-4 sm:py-2.5 sm:text-[11px] sm:tracking-wider",
                rechts[j] ? "text-right" : "text-left")}>{zelle(k, `k${j}`)}</th>
            ))}</tr>
          </thead>
          <tbody>
            {t.zeilen.map((r, i) => {
              const zwischen = Boolean(a && (a.abstand[i] || a.spalten.some((s) => s?.delta[i])));
              return (
                <Fragment key={i}>
                  {zwischen && a && (
                    // Zwischen zwei Zeilen: der Abstand in der Zeit und die Veränderung jedes Werts.
                    <tr className="border-y border-border/50 bg-muted/40 font-mono text-[11px]">
                      {t.kopf.map((_, j) => {
                        const delta = a.spalten[j]?.delta[i];
                        return (
                          <td key={j} className={cn("whitespace-nowrap px-2 py-[3px] tabular-nums sm:px-4", rechts[j] && "text-right",
                            j === 0 ? "text-muted-foreground" : delta ? RICHTUNG[delta.richtung] : "")}>
                            {j === 0 ? a.abstand[i] : delta?.text}
                          </td>
                        );
                      })}
                    </tr>
                  )}
                  <tr className={cn("transition-colors duration-tipp hover:bg-muted/40",
                    !a?.zwischen && "border-b border-border/60 last:border-0")}>
                    {r.map((w, j) => {
                      const marke = a?.spalten[j]?.max.has(i) ? "max" : a?.spalten[j]?.min.has(i) ? "min" : null;
                      return (
                        <td key={j} className={cn("px-2 py-2 align-top text-foreground sm:px-4 sm:py-2.5",
                          j === 0 && "font-semibold",
                          rechts[j] && "whitespace-nowrap text-right tabular-nums")}>
                          {marke ? <Marke art={marke}>{zelle(w, `${i}-${j}`)}</Marke> : zelle(w, `${i}-${j}`)}
                        </td>
                      );
                    })}
                  </tr>
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </span>
      {/* w-0 + min-w-full: Die Legende bricht in der Breite der Tabelle um,
          statt sie mit ihrer langen Zeile über die ganze Spalte zu ziehen. */}
      {a && <TabellenLegende a={a} className="mt-2 sm:w-0 sm:min-w-full" />}
    </span>
  );
}

/* ------------------------ Belege-Bausteine -------------------------- */

/** Ein Kasten der Belege-Spalte: Beschlüsse, Wortbeiträge, Anlagen,
 *  Pressemitteilungen.
 *
 *  **Gleich gebaut, klar getrennt** (Tim 08.11.2026). Vorher sah jede Art
 *  anders aus — eigene Kopfzeile, eigene Schriftgröße, mal Karte, mal Liste —,
 *  und man erkannte auf den ersten Blick nicht, dass drei verschiedene Dinge
 *  untereinander stehen; es las sich wie eine lange Liste. Jetzt trägt jeder
 *  Kasten dieselbe Kopfzeile (Zeichen, Name, Zahl) und dieselbe Zeilen-
 *  Typografie. Was von außen kommt, bleibt gestrichelt und sagt „extern"
 *  (DESIGNSPRACHE § 8: Externes nie wie Beschlüsse). */
export function QuellenAbschnitt({ icon: Icon, titel, zusatz, extern = false, children, className }: {
  icon: LucideIcon;
  titel: string;
  /** Rechts in der Kopfzeile, kurz: die Zahl („3 zitiert · 32"). Längeres
   *  gehört in den Kasten — in der schmalen Spalte brach es sonst über drei
   *  Zeilen um. */
  zusatz?: React.ReactNode;
  extern?: boolean;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("rounded-xl border p-3",
      extern ? "border-dashed border-border" : "border-border bg-card", className)}>
      <div data-block-head className="flex items-center justify-between gap-2">
        <h3 className="flex min-w-0 items-center gap-1.5 font-mono text-[10.5px] font-medium uppercase tracking-[0.1em] text-foreground/80">
          <Icon className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden />
          <span className="truncate">{titel}</span>
        </h3>
        {zusatz && <span className="shrink-0 whitespace-nowrap text-[11.5px] text-muted-foreground">{zusatz}</span>}
      </div>
      <div className="mt-2" data-block-content>{children}</div>
    </section>
  );
}

/** Ein Kasten, der noch lädt — in derselben Hülle wie der fertige.
 *
 *  Bis 11/2026 stand vor der Antwort ein einziger Block grauer Balken, und
 *  dann sprangen die Kästen einzeln hinein; die Wortbeiträge kamen sogar erst
 *  nach der Antwort (Tim 08.11.2026: „einfach so aufgeploppt“). Jetzt hat jede
 *  Art ihren Platzhalter mit ihrer Kopfzeile — Beschlüsse, Wortbeiträge,
 *  Pressemitteilungen —, und der fertige Kasten tritt an seine Stelle. */
export function QuellenAbschnittSkelett({ icon, titel, extern = false, zeilen = 3 }: {
  icon: LucideIcon; titel: string; extern?: boolean; zeilen?: number;
}) {
  return (
    <QuellenAbschnitt icon={icon} titel={titel} extern={extern} className="motion-safe:animate-in motion-safe:fade-in-0"
      zusatz={<span aria-hidden className="inline-block h-2.5 w-10 animate-pulse rounded bg-skeleton align-middle" />}>
      <div aria-busy="true" aria-label={`${titel} werden geladen`} className="space-y-3 py-0.5">
        {Array.from({ length: zeilen }, (_, i) => (
          <div key={i} className="space-y-1.5">
            <div className="h-3 animate-pulse rounded bg-skeleton"
              style={{ width: `${[94, 78, 86, 70][i % 4]}%`, animationDelay: `${i * 120}ms` }} />
            <div className="h-2.5 w-2/5 animate-pulse rounded bg-skeleton" style={{ animationDelay: `${i * 120 + 60}ms` }} />
          </div>
        ))}
      </div>
    </QuellenAbschnitt>
  );
}

/** Die Platzhalter der ganzen Belege-Spalte, solange noch nichts gefunden ist. */
export function BelegeSkelett() {
  return (
    <div className="flex flex-col gap-3.5">
      <QuellenAbschnittSkelett icon={Landmark} titel="Beschlüsse" zeilen={4} />
      <QuellenAbschnittSkelett icon={MessagesSquare} titel="Wortbeiträge" zeilen={3} />
      <QuellenAbschnittSkelett icon={Newspaper} titel="Pressemitteilungen" extern zeilen={2} />
    </div>
  );
}

/** „N weitere" / „Weniger" — derselbe Knopf unter jedem Kasten. */
export function MehrKnopf({ offen, anzahl, onClick, einheit }: {
  offen: boolean; anzahl: number; onClick: () => void;
  /** „weitere Beiträge", „weitere" … */
  einheit?: string;
}) {
  return (
    <button type="button" onClick={onClick} aria-expanded={offen}
      className="mt-2 flex items-center gap-1.5 rounded-full border border-border px-3 py-1 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground">
      {offen
        ? (<><ChevronUp className="h-3.5 w-3.5" aria-hidden /> Weniger</>)
        : (<><ChevronDown className="h-3.5 w-3.5" aria-hidden /> {anzahl} {einheit ?? "weitere"}</>)}
    </button>
  );
}

/** One attachment, set like a cited decision (`quellen-block.tsx`): mark,
 *  title, one line of data. Until 22.12.2026 the title stood two sizes larger
 *  than that of a decision, with the number in a column of its own. */
export function AnlageZeile({ a, buchstabe, id, hervor = false }: {
  a: AnlagenHinweis; buchstabe?: string; id?: string;
  /** The reader points at this attachment in the text. */
  hervor?: boolean;
}) {
  return (
    <a id={id} href={nurHttps(a.url)} target="_blank" rel="noopener noreferrer"
      className={cn("group flex w-full scroll-mt-16 items-start gap-2.5 rounded-lg px-1.5 py-1.5 text-left transition-colors hover:bg-muted",
        hervor && "bg-primary/10 ring-1 ring-primary/40")}>
      {buchstabe && (
        <span aria-hidden className="mt-px flex h-5 min-w-5 shrink-0 items-center justify-center rounded-md border border-primary/40 px-1 text-[11px] font-bold text-primary">
          {buchstabe}
        </span>
      )}
      <span className="min-w-0 flex-1">
        <span className="block break-words text-sm font-medium leading-snug">{a.label || "Anlage"}</span>
        {a.template_number && (
          <span className="mt-0.5 block break-words font-mono text-[11.5px] text-muted-foreground">Vorlage {a.template_number}</span>
        )}
        {a.template_title && (
          <span className="mt-0.5 block break-words text-[13px] leading-snug text-muted-foreground">zu: {a.template_title}</span>
        )}
        {a.excerpt && (
          <span className="mt-0.5 block break-words text-[13px] leading-snug text-muted-foreground">
            {a.excerpt}{a.excerpt.length >= 220 ? "…" : ""}
          </span>
        )}
      </span>
      <ExternalLink className="mt-1 h-3 w-3 shrink-0 text-muted-foreground" aria-hidden />
    </a>
  );
}

/** So viele Anlagen stehen da, solange keine belegt ist. */
const ANLAGEN_SICHTBAR = 3;

/** Attachments, templates and budget papers behind an answer, linked to the
 *  public document. The cited ones stand open; what was only read waits
 *  behind the button — a look-up before the answer can bring ten of them. */
export function AnlagenBlock({ attachments, ankerPrefix, buchstaben }: {
  attachments: AnlagenHinweis[]; ankerPrefix: string;
  /** nr → a/b/c für die im Bericht belegten Anlagen. */
  buchstaben: Map<number, string>;
}) {
  const [alle, setAlle] = useState(false);
  const nummeriert = attachments.map((a, i) => ({ a, nr: anlageNummer(a, i) }));
  const belegt = nummeriert.filter(({ nr }) => buchstaben.has(nr));
  const vorn = belegt.length > 0 ? belegt : nummeriert.slice(0, ANLAGEN_SICHTBAR);
  const rest = nummeriert.filter((x) => !vorn.includes(x));
  return (
    <QuellenAbschnitt icon={FileText} titel="Anlagen" zusatz={attachments.length}>
      <ul className="-mx-1.5 flex flex-col">
        {(alle ? [...vorn, ...rest] : vorn).map(({ a, nr }) => (
          <li key={nr}>
            <AnlageZeile a={a} buchstabe={buchstaben.get(nr)} id={`${ankerPrefix}-${nr}`} />
          </li>
        ))}
      </ul>
      {rest.length > 0 && (
        <MehrKnopf offen={alle} anzahl={rest.length} onClick={() => setAlle((v) => !v)}
          einheit={belegt.length > 0 ? "weitere gelesen" : undefined} />
      )}
    </QuellenAbschnitt>
  );
}

/** So viele Pressemitteilungen stehen ohne Klick da. */
const PRESSE_SICHTBAR = 3;

export function PresseBlock({ press_releases }: { press_releases: PresseHinweis[] }) {
  const [alle, setAlle] = useState(false);
  const sichtbar = alle ? press_releases : press_releases.slice(0, PRESSE_SICHTBAR);
  return (
    // Bis 11/2026 hieß der Kasten „Aktuelles von der Stadt" — es sind aber
    // ausschließlich Pressemitteilungen (RSS der Stadt, scripts/check_presse.py).
    <QuellenAbschnitt icon={Newspaper} titel="Pressemitteilungen" extern
      zusatz={<>{press_releases.length} · Stadt, extern</>}>
      <ul className="space-y-1">
        {sichtbar.map((p) => (
          <li key={p.url}>
            <a href={nurHttps(p.url)} target="_blank" rel="noopener noreferrer"
              className="group -mx-1.5 block rounded-lg px-1.5 py-1.5 transition-colors hover:bg-muted">
              <span className="flex items-baseline gap-2">
                <span className="min-w-0 flex-1 break-words text-sm font-medium leading-snug group-hover:underline">{p.title}</span>
                <ExternalLink className="h-3 w-3 shrink-0 self-center text-muted-foreground" aria-hidden />
              </span>
              <span className="mt-0.5 block font-mono text-[11.5px] text-muted-foreground">{fmtDatumKurz(p.date)}</span>
              {/* Die Meldung SELBST, nicht nur ihre Überschrift: Ohne den
                  Anriss war die Karte eine reine Weiterleitung auf die
                  Stadt-Seite (Tims Befund 01.09.2026). */}
              {p.excerpt && (
                <span className="mt-1 line-clamp-2 text-[13px] leading-snug text-muted-foreground">
                  {p.excerpt}
                </span>
              )}
            </a>
          </li>
        ))}
      </ul>
      {press_releases.length > PRESSE_SICHTBAR && (
        <MehrKnopf offen={alle} anzahl={press_releases.length - PRESSE_SICHTBAR} onClick={() => setAlle((v) => !v)} />
      )}
    </QuellenAbschnitt>
  );
}

/** „Aus der Geschäftsordnung" — der Wortlaut, auf den eine Verfahrensfrage
 *  antwortet („Wie lange darf ein Ratsmitglied reden?").
 *
 *  Gestrichelt wie der Presse-Block: Die Geschäftsordnung ist ein Dokument
 *  der Stadt, kein Beschluss aus dem Archiv, und bekommt deshalb auch keine
 *  Fußnoten-Nummer (DESIGNSPRACHE § 8, „Externes nie wie Beschlüsse
 *  stylen"). Der Wortlaut steht DA, nicht nur ein Link: Die Karte ist der
 *  Beleg — wer prüfen will, was die Antwort sagt, liest den Absatz hier und
 *  muss nicht das PDF öffnen. Lange Paragrafen (§ 23 hat 2.900 Zeichen)
 *  beginnen als Vorschau und lassen sich aufklappen. */
export function RulesOfProcedureBlock({ card }: { card: RulesOfProcedureCard }) {
  const veraltet = card.state !== "current";
  return (
    <div className="rounded-xl border border-dashed border-border p-3">
      <p data-block-head className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted-foreground">
        Aus der Geschäftsordnung des Rates
      </p>
      {card.sections.length > 0 && (
        <ul className="mt-2 space-y-3">
          {card.sections.map((s) => <RulesOfProcedureParagraph key={s.number} section={s} />)}
        </ul>
      )}
      {card.contents.length > 0 && (
        <details className="group mt-2">
          <summary className="flex min-h-[44px] cursor-pointer list-none items-center gap-1.5 text-hinweis font-medium text-primary sm:min-h-0">
            <ChevronDown className="h-3.5 w-3.5 transition-transform group-open:rotate-180" aria-hidden />
            Alle {card.contents.length} Paragrafen
          </summary>
          <ul className="mt-1.5 space-y-1">
            {card.contents.map((c) => (
              <li key={c.label}>
                <a href={c.url} target="_blank" rel="noopener noreferrer"
                  className="group/z flex items-baseline gap-2 text-hinweis">
                  <span className="w-11 shrink-0 font-mono text-meta text-muted-foreground">{c.label}</span>
                  <span className="min-w-0 break-words text-foreground group-hover/z:underline">{c.title}</span>
                </a>
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className={cn("mt-2.5 border-t border-border/60 pt-2 text-meta",
        veraltet ? "text-amber-800 dark:text-amber-300" : "text-muted-foreground")}>
        {card.version}
        {" · "}
        <a href={card.url} target="_blank" rel="noopener noreferrer"
          className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
          PDF auf oldenburg.de <ExternalLink className="h-3 w-3" aria-hidden />
        </a>
      </p>
    </div>
  );
}

/** Ein Paragraf: Kopf als Link auf die Seite im PDF, darunter der Wortlaut.
 *  Absätze stehen im Text je auf einer Zeile („(1) …\n(2) …") — daher
 *  `whitespace-pre-line`. */
function RulesOfProcedureParagraph({ section }: { section: RulesOfProcedureSection }) {
  const [offen, setOffen] = useState(false);
  // Ab hier lohnt die Vorschau: Kürzere Paragrafen (§ 30 hat 86 Zeichen)
  // stehen ganz da, ein Knopf für drei Zeilen wäre Lärm.
  const lang = section.text.length > 420;
  return (
    <li>
      <a href={section.url} target="_blank" rel="noopener noreferrer"
        className="group flex items-baseline gap-2">
        <span className="min-w-0 flex-1 break-words text-quelle font-medium group-hover:underline">
          {section.label} {section.title}
        </span>
        <ExternalLink className="h-3 w-3 shrink-0 text-muted-foreground" aria-hidden />
      </a>
      <p className="font-mono text-meta text-muted-foreground">Abschnitt {section.part}</p>
      <p className={cn("mt-1 whitespace-pre-line text-hinweis text-muted-foreground",
        lang && !offen && "line-clamp-5")}>
        {section.text}
      </p>
      {lang && (
        <button type="button" onClick={() => setOffen((o) => !o)} aria-expanded={offen}
          className="mt-1 inline-flex min-h-[44px] items-center gap-1 text-hinweis font-medium text-primary hover:underline sm:min-h-0">
          <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", offen && "rotate-180")} aria-hidden />
          {offen ? "Weniger anzeigen" : "Ganzen Wortlaut lesen"}
        </button>
      )}
    </li>
  );
}

/** Sitzungs-Fragetyp: die aufgelöste Sitzung, wie sie im sources-Event und im
 *  Gesprächs-Snapshot steht — Termin plus angerissene Tagesordnung. */
export type SitzungsInfo = {
  ksinr: number | null;
  committee: string | null;
  session_date: string | null;
  session_time?: string | null;
  location?: string | null;
  kuenftig: boolean;
  n_beschluesse: number;
  agenda: { item_number: string | null; title: string | null }[];
  n_agenda: number;
};

const fmtDatumVoll = (d?: string | null) =>
  d ? new Date(d).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" }) : "";

/** Tagesordnungs-Baustein: Fragt jemand nach einer konkreten Sitzung, deren
 *  Protokoll (noch) fehlt — kommender Termin oder der übliche Wochen-Verzug —,
 *  reißt diese Karte die Tagesordnung an, deterministisch aus dem
 *  Sitzungskalender, nie vom Modell. Sitzungen MIT Beschlüssen brauchen die
 *  Karte nicht: Deren Inhalt steht bereits in den Quellen. */
export function TagesordnungBlock({ sessions }: { sessions: SitzungsInfo[] }) {
  const mitAgenda = sessions.filter((s) => s.n_agenda > 0);
  if (mitAgenda.length === 0) return null;
  return (
    <>
      {mitAgenda.map((s) => (
        <div key={`${s.ksinr ?? "termin"}-${s.session_date}`}
          className="rounded-xl border border-border bg-card px-3.5 py-3">
          <div className="flex items-baseline justify-between gap-2">
            <p className="font-mono text-[9px] font-medium uppercase tracking-[0.1em] text-primary">
              Tagesordnung
            </p>
            <p className="shrink-0 font-mono text-[10px] text-muted-foreground">
              {s.n_agenda === 1 ? "1 Punkt" : `${s.n_agenda} Punkte`}
            </p>
          </div>
          <p className="mt-1.5 flex items-center gap-2 text-[12.5px] font-medium text-foreground">
            <CalendarDays className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden />
            <span className="min-w-0 truncate">
              {s.committee || "Sitzung"} · {fmtDatumVoll(s.session_date)}
              {s.session_time ? `, ${s.session_time} Uhr` : ""}
            </span>
          </p>
          <ul className="mt-2 flex flex-col gap-1">
            {s.agenda.map((a, i) => (
              <li key={`${a.item_number ?? i}`} className="flex items-baseline gap-2">
                <span className="shrink-0 font-mono text-[10px] text-muted-foreground">
                  {a.item_number || "·"}
                </span>
                <span className="min-w-0 flex-1 truncate text-[12.5px] text-foreground">
                  {a.title || "—"}
                </span>
              </li>
            ))}
          </ul>
          <div className="mt-2 flex items-center justify-between gap-2 border-t border-border pt-2">
            <p className="min-w-0 text-[10.5px] leading-relaxed text-muted-foreground">
              {/* By today's date, not by `kuenftig`: a saved conversation
                  keeps that flag as it was when the question was asked. */}
              {(s.session_date ? s.session_date > localTodayISO(berlinNow()) : s.kuenftig)
                ? "Die Sitzung steht noch bevor."
                : s.n_agenda > s.agenda.length
                  ? `+ ${s.n_agenda - s.agenda.length} weitere Punkte — das Protokoll folgt meist einige Wochen nach dem Termin.`
                  : "Das Protokoll folgt meist einige Wochen nach dem Termin."}
            </p>
            {s.ksinr != null && (
              <Link href={`/council?tab=sessions&ksinr=${s.ksinr}`}
                className="shrink-0 text-[11px] font-medium text-primary hover:underline">
                Zur Sitzung →
              </Link>
            )}
          </div>
        </div>
      ))}
    </>
  );
}

/** Task 16: Wortbeiträge aus den Sitzungsprotokollen — was im Rat GESAGT
 *  wurde (Reden, Anfragen mit Verwaltungsantwort, Einwohnerfragen, Zusagen),
 *  im Unterschied zu dem, was beschlossen wurde. */
/** Art des Beitrags (Rede, Anfrage, Zusage …) — neue und alte Feldnamen.
 *  Bis 30.09.2026 las der Baustein nur `art`, das Backend lieferte `kind`:
 *  „Rede“/„Anfrage“ und das Abzeichen „Zusage der Verwaltung“ fehlten immer. */
export function debatteArt(d: DebattenHinweis): string {
  return d.kind ?? d.art ?? "";
}

export function debatteTop(d: DebattenHinweis): string | null {
  return d.agenda_item ?? d.top ?? null;
}

function debatteSchluessel(d: DebattenHinweis): string {
  return d.id != null ? `id:${d.id}` : `${d.speaker ?? ""}|${d.date ?? ""}|${d.excerpt.slice(0, 80)}`;
}

/** Nachgeladene Debatten je Frage — ein Neurendern lädt nicht erneut. */
const debattenCache = new Map<string, DebattenHinweis[]>();
/** Laufende Anfragen je Frage: Spalte und Verlauf rendern denselben Turn auf
 *  breiten Schirmen zweimal — ohne das gingen zwei gleiche Anfragen raus. */
const debattenLaufend = new Map<string, Promise<DebattenHinweis[]>>();

function ladeDebatten(question: string, decisionIds: number[]): Promise<DebattenHinweis[]> {
  const laufend = debattenLaufend.get(question);
  if (laufend) return laufend;
  const p = api.post<ApiAntwort<"/council/debates", "post">>("/council/debates", {
    question, decision_ids: decisionIds,
  })
    .then((b) => {
      const liste = (b.debates ?? []) as DebattenHinweis[];
      debattenCache.set(question, liste);
      return liste;
    })
    .finally(() => { debattenLaufend.delete(question); });
  debattenLaufend.set(question, p);
  return p;
}

/** Der Baustein „Aus den Ratsdebatten“ mit AUTOMATISCHEM Nachladen: Die
 *  Antwort bekommt nur wenige Beiträge (das Modell soll schnell sein);
 *  sobald sie steht, holt dieser Baustein die übrige Debatte zum Thema
 *  (`POST /council/debates`, ohne Sprachmodell) und hängt an, was fehlt.
 *  Anlass: Die Aussage der Verwaltung vom 16.04.2026 zum Schlossplatz-
 *  Spielplatz stand weder in der Antwort noch sonst irgendwo zum Nachlesen. */
export function DebattenBaustein({ question, beschlussIds, debates, nachladen = true, wartet = false, onStand }: {
  question: string; beschlussIds: number[]; debates: DebattenHinweis[];
  /** Aus, solange die Antwort noch streamt — erst danach lohnt es. */
  nachladen?: boolean;
  /** Die Antwort läuft noch, das Nachladen kommt erst danach: Bis dahin
   *  steht der Platzhalter da, statt dass der Kasten später hineinspringt. */
  wartet?: boolean;
  /** Meldet, wie viele Beiträge da sind — für die Zeile in „Mehr dazu“. */
  onStand?: (stand: { laedt: boolean; n: number }) => void;
}) {
  const [weitere, setWeitere] = useState<DebattenHinweis[] | null>(
    () => debattenCache.get(question) ?? null);
  const idsKey = beschlussIds.join(",");
  useEffect(() => {
    if (!nachladen || question.trim().length < 3) return;
    const gemerkt = debattenCache.get(question);
    if (gemerkt) { setWeitere(gemerkt); return; }
    let aktiv = true;
    ladeDebatten(question, idsKey ? idsKey.split(",").map(Number) : [])
      .then((liste) => { if (aktiv) setWeitere(liste); })
      // Nicht cachen: ein Aussetzer soll nur diesen Moment betreffen.
      .catch(() => { if (aktiv) setWeitere([]); });
    return () => { aktiv = false; };
  }, [question, idsKey, nachladen]);

  const alle = useMemo(() => {
    const gesehen = new Set(debates.map(debatteSchluessel));
    const neu = (weitere ?? []).filter((d) => !gesehen.has(debatteSchluessel(d)));
    return { liste: [...debates, ...neu], neu: neu.length };
  }, [debates, weitere]);

  const anzahl = alle.liste.length;
  const laedtNoch = nachladen && weitere === null;
  useEffect(() => { onStand?.({ laedt: laedtNoch, n: anzahl }); }, [onStand, laedtNoch, anzahl]);

  if (alle.liste.length === 0) {
    return wartet || (nachladen && weitere === null)
      ? <QuellenAbschnittSkelett icon={MessagesSquare} titel="Wortbeiträge" zeilen={3} />
      : null;
  }
  return <DebattenBlock debates={alle.liste} nachgeladen={alle.neu}
    laedt={nachladen && weitere === null} />;
}

/** So viele Wortbeiträge stehen ohne Klick da — aus möglichst vielen
 *  verschiedenen Stimmen (`lib/debatten.ts`). */
const DEBATTEN_SICHTBAR = 5;

export function DebattenBlock({ debates, nachgeladen = 0, laedt = false }: {
  debates: DebattenHinweis[];
  /** Wie viele der Beiträge erst nach der Antwort dazukamen. */
  nachgeladen?: number;
  laedt?: boolean;
}) {
  const [alle, setAlle] = useState(false);
  const artLabel: Record<string, string> = {
    speech: "Rede", inquiry: "Anfrage", citizen_question: "Einwohnerfrage", pledge: "Zusage",
  };
  // Erst aus den Beiträgen, auf die sich die Antwort stützt; was nach der
  // Antwort zum Thema nachgeladen wurde, füllt nur auf. Sonst stand oben ein
  // Beitrag der jüngsten Sitzung, der mit der Frage wenig zu tun hatte.
  const auswahl = useMemo(() => {
    const basis = debates.slice(0, debates.length - nachgeladen);
    if (basis.length >= DEBATTEN_SICHTBAR) return vielfaeltigeAuswahl(basis, DEBATTEN_SICHTBAR);
    return [...basis, ...vielfaeltigeAuswahl(debates.slice(basis.length), DEBATTEN_SICHTBAR - basis.length)];
  }, [debates, nachgeladen]);
  const zugeklappt = !alle && debates.length > DEBATTEN_SICHTBAR;
  return (
    <QuellenAbschnitt icon={MessagesSquare} titel="Wortbeiträge" zusatz={debates.length}>
      {zugeklappt ? (
        <ul className="space-y-2.5">
          {auswahl.map((d, i) => <DebattenZeile key={`a${i}`} d={d} artLabel={artLabel} />)}
        </ul>
      ) : (
        <>
          {/* Erst die Beiträge, auf die sich die Antwort stützt; darunter, klar
              abgesetzt, was nach der Antwort dazukam (neueste Sitzung zuerst).
              Ohne die Trennung sprang die Datumsfolge mitten in der Liste. */}
          <ul className="space-y-2.5">
            {debates.slice(0, debates.length - nachgeladen).map((d, i) => (
              <DebattenZeile key={i} d={d} artLabel={artLabel} />
            ))}
          </ul>
          {nachgeladen > 0 && (
            <>
              <p className="mt-3 border-t border-dashed border-border pt-2 font-mono text-[10px] uppercase tracking-[0.12em] text-muted-foreground">
                Weitere Beiträge zum Thema <span className="text-muted-foreground">· neueste zuerst</span>
              </p>
              <ul className="mt-1.5 space-y-2.5">
                {debates.slice(debates.length - nachgeladen).map((d, i) => (
                  <DebattenZeile key={`n${i}`} d={d} artLabel={artLabel} />
                ))}
              </ul>
              <p className="mt-2 text-[10px] leading-relaxed text-muted-foreground">
                Die Antwort oben stützt sich nur auf die Beiträge über der Linie.
              </p>
            </>
          )}
        </>
      )}
      {debates.length > DEBATTEN_SICHTBAR && (
        <MehrKnopf offen={alle} anzahl={debates.length - auswahl.length} einheit="weitere Beiträge"
          onClick={() => setAlle((v) => !v)} />
      )}
      {laedt && (
        <p className="mt-2 text-[11px] text-muted-foreground" aria-live="polite">
          Weitere Beiträge zum Thema werden geladen …
        </p>
      )}
      {/* Ehrlichkeit zur Quelle: Ratsprotokolle sind Verlaufsprotokolle —
          der wesentliche Inhalt in indirekter Rede, kein Wortprotokoll. */}
      <p className="mt-2 text-[10px] leading-relaxed text-muted-foreground">
        Die Protokolle fassen Wortbeiträge sinngemäß zusammen — keine wörtlichen
        Zitate, ohne Anspruch auf Vollständigkeit.
      </p>
    </QuellenAbschnitt>
  );
}

/** Eine Debatten-Zeile mit aufklappbarem VOLLTEXT: Der gekappte Auszug
 *  untergrub das „alles ist belegt"-Versprechen (Tims Befund 10.08.) —
 *  jetzt liefert das Backend die volle Paraphrase, die Anzeige klappt auf. */
function DebattenZeile({ d, artLabel }: { d: DebattenHinweis; artLabel: Record<string, string> }) {
  const [offen, setOffen] = useState(false);
  // Ab dieser Länge lohnt der Toggle; kürzere Beiträge stehen einfach ganz da.
  const lang = d.excerpt.length > 260;
  return (
    <li className="text-[13px] leading-snug">
      <p className="flex items-baseline gap-2">
        <span className="min-w-0 flex-1 truncate font-medium">
          {d.speaker
            ? <SprecherName name={d.speaker} party={d.party} date={d.date} zeigePartei />
            : <>Ohne Namen{d.party ? ` (${d.party})` : ""}</>}
          {/* Zusagen der Verwaltung sind Selbstverpflichtungen — kein
              Meinungsbeitrag unter vielen. Sie bekommen deshalb ein eigenes
              Abzeichen statt nur ein graues Wörtchen. */}
          {debatteArt(d) === "pledge" ? (
            <span className="ml-1.5 rounded-full bg-primary/10 px-1.5 py-0.5 text-[10px] font-semibold text-primary">
              Zusage der Verwaltung
            </span>
          ) : (
            <span className="ml-1.5 font-normal text-muted-foreground">· {artLabel[debatteArt(d)] ?? debatteArt(d)}</span>
          )}
        </span>
        {d.date && <span className="shrink-0 font-mono text-[10px] text-muted-foreground">{fmtDatumKurz(d.date)}</span>}
        {/* Nachlesbar statt nur behauptet: leises Icon zum Protokoll-PDF —
            gleiche Trailing-Icon-Grammatik wie Anlagen/Presse, negative
            Margins vergrößern nur die Tippfläche, nicht die Optik. Mit
            bekannter Fundstelle springt #page direkt zur Seite (Chrome/
            Firefox/Edge; Safari öffnet dann schlicht das PDF). */}
        {d.minutes_url && (
          <a target="_blank" rel="noopener noreferrer"
            href={nurHttps(d.minutes_page ? `${d.minutes_url}#page=${d.minutes_page}` : d.minutes_url)}
            title={d.minutes_page
              ? `Sitzungsprotokoll öffnen (PDF, Seite ${d.minutes_page})`
              : "Sitzungsprotokoll öffnen (PDF)"}
            aria-label={d.minutes_page
              ? `Sitzungsprotokoll öffnen (PDF, Seite ${d.minutes_page})`
              : "Sitzungsprotokoll öffnen (PDF)"}
            className="-m-1.5 shrink-0 p-1.5 text-muted-foreground transition-colors hover:text-primary">
            <FileDown className="h-3 w-3" aria-hidden />
          </a>
        )}
      </p>
      <p className={cn("mt-0.5 whitespace-pre-wrap text-muted-foreground",
        !offen && lang && "line-clamp-4")}>
        {d.excerpt}
      </p>
      {lang && (
        <button type="button" onClick={() => setOffen((v) => !v)} aria-expanded={offen}
          className="mt-0.5 text-[11px] font-medium text-primary hover:underline">
          {offen ? "Weniger anzeigen" : "Ganzen Beitrag anzeigen"}
        </button>
      )}
    </li>
  );
}

/* ------------------ Baustein „Das sagen die Parteien" (RG-09) ------------------ */

/** Haltungs-Badge: Wort statt Grafik (RG-05-Verbot von Stimm-Balken gilt
 *  weiter); „offen" bekommt kein Badge — Grau neben Grau wäre nur Rauschen. */
export const HALTUNG_BADGE: Record<string, { label: string; cls: string }> = {
  "dafür": { label: "dafür", cls: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300" },
  "dagegen": { label: "dagegen", cls: "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300" },
  "gewandelt": { label: "Haltung gewandelt", cls: "bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300" },
};

/** RG-09-Parteifarben (bewusst NICHT partyBrand aus decision-ui — das Artboard
 *  definiert eigene Dot-Farben). Gruppen (FDP/Volt, Für Oldenburg, IBO/LiVe)
 *  behalten ihr kombiniertes Label und bekommen den neutralen Dot. */
export function parteiDot(label: string): { bg: string; ring: boolean } {
  const l = label.toLowerCase();
  if (l.includes("grün")) return { bg: "#3d8f29", ring: false };
  if (l.includes("linke")) return { bg: "#e6007e", ring: false };
  if (l.includes("spd")) return { bg: "#e3000f", ring: false };
  if (l.includes("cdu")) return { bg: "#1a1a1a", ring: false };
  if (l.includes("bsw")) return { bg: "#7d254f", ring: false };
  if (l.includes("afd")) return { bg: "#009ee0", ring: false };
  if (l === "volt") return { bg: "#502379", ring: false }; // seit der Stammdaten-Auflösung eigenständig
  if (l === "fdp") return { bg: "#ffe000", ring: true }; // exakt — „FDP/Volt" ist eine Gruppe
  return { bg: "hsl(209 18% 65%)", ring: false };
}

/**
 * Die verdichteten Fraktions-Positionen (RG-09).
 *
 * Beim Laden zeigt die Karte den echten Suchweg (`SuchwegListe`) statt blinder
 * Skelett-Balken und blendet jede fertige Fraktion live ein, sobald sie aus dem
 * Strom kommt. Danach klappt der Suchweg leise an den Fuß der Karte ein —
 * auf der geteilten Seite (`app/g`) fehlt er und die Karte steht wie gewohnt.
 */
export function ParteienListe({
  parties,
  ohneBeitraege = [],
  onFrageStellen,
  laedt = false,
  suchweg = [],
}: {
  parties: ParteiMeinung[] | null;
  ohneBeitraege?: string[];
  onFrageStellen?: (text: string) => void;
  /** Solange der Strom läuft — auch wenn erste Fraktionen schon da sind. */
  laedt?: boolean;
  /** Suchweg der Auswertung: beim Laden offen, danach leise aufklappbar. */
  suchweg?: SuchwegEintrag[];
}) {
  // Klick auf die Zeile klappt die verdichteten Original-Beiträge auf
  // (Tims Wunsch: „auf die Partei klicken, um alle Beiträge zu sehen").
  const [offen, setOffen] = useState<string | null>(null);
  const laedtAktiv = laedt || parties === null;
  const liste = parties ?? [];
  const daten = [...new Set(liste.map((p) => p.kernaussage?.date).filter(Boolean))];
  // In den Ausschüssen reden auch Verbände und beratende Mitglieder (NABU,
  // BUND, Ortslandvolkverband) — seit die Beiträge über die belegten
  // Beschlüsse kommen, oft ein Drittel der Zeilen. „13 Fraktionen" wäre dann
  // schlicht falsch gezählt.
  const nurFraktionen = liste.every((p) => parteiKuerzel(p.party) !== "Rat");
  const kopfRechts = laedtAktiv
    ? (liste.length === 0
        ? "Debatten werden ausgewertet …"
        : `${liste.length} ${liste.length === 1
            ? (nurFraktionen ? "Fraktion" : "Stimme")
            : (nurFraktionen ? "Fraktionen" : "Fraktionen und Verbände")} · weitere folgen …`)
    : (`${liste.length} ${nurFraktionen ? "Fraktionen" : "Fraktionen und Verbände"}`
        + (daten.length === 1 ? ` · Sitzung ${daten[0]}` : ""));
  return (
    <div className="rounded-xl border border-border bg-card p-3.5 shadow-sm print:break-inside-avoid">
      {/* Umbrechen statt quetschen: Bei 320 px passen Kicker und Zählung
          nicht nebeneinander — sonst zerfielen beide in je zwei Zeilen. */}
      <div data-block-head className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5">
        <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted-foreground">
          Aus den Ratsdebatten
        </p>
        <p className="text-[10.5px] text-muted-foreground">
          {kopfRechts}
        </p>
      </div>
      {liste.length > 0 && (
        <div className="mt-2 flex flex-col divide-y divide-border/60">
          {liste.map((p) => {
            const dot = parteiDot(p.party);
            const aufklappbar = (p.beitraege_liste?.length ?? 0) > 0;
            const istOffen = offen === p.party;
            return (
              <div key={p.party} role={aufklappbar ? "button" : undefined}
                tabIndex={aufklappbar ? 0 : undefined} aria-expanded={aufklappbar ? istOffen : undefined}
                onClick={() => aufklappbar && setOffen(istOffen ? null : p.party)}
                onKeyDown={(e) => { if (aufklappbar && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); setOffen(istOffen ? null : p.party); } }}
                className={cn(
                  "group relative -mx-1.5 flex gap-2.5 rounded-lg px-1.5 py-2.5 transition-colors lg:hover:bg-primary/5",
                  aufklappbar && "cursor-pointer",
                  laedtAktiv && "motion-safe:animate-fade-up",
                )}>
                <span aria-hidden className="mt-[5px] h-2 w-2 shrink-0 rounded-full"
                  style={{ background: dot.bg, boxShadow: dot.ring ? "inset 0 0 0 1px rgba(0,0,0,0.15)" : undefined }} />
                <div className="min-w-0 flex-1">
                  {/* Die Kopfzeile BRICHT UM, statt die Seite zu verbreitern
                      (02.10.2026, 375 px: „Bündnis 90/Die Grünen · dagegen ·
                      12 Beiträge · Dazu fragen" ragte 32 px über den Rand,
                      der Name stand trotzdem auf drei Zeilen). Jedes Stück
                      bleibt für sich ganz; was nicht mehr passt, rutscht in
                      die nächste Zeile — „Dazu fragen" dort an den rechten
                      Rand, wo es auch in den kurzen Zeilen steht.

                      Mit Maus (`desk`) zeigt sich der Knopf erst beim Hover.
                      Im Fluss belegte er dann, umgebrochen, eine UNSICHTBARE
                      Zeile — ein Loch zwischen Name und Position. Dort sitzt
                      er deshalb absolut oben rechts in freigehaltenem Raum. */}
                  <div className={cn("relative flex flex-wrap items-center gap-x-2 gap-y-1",
                    onFrageStellen && "desk:pr-24")}>
                    <p className="text-[12.5px] font-bold">{p.party}</p>
                    {p.stance && HALTUNG_BADGE[p.stance] && (
                      <span className={cn("whitespace-nowrap rounded-full px-2 py-px text-[10px] font-semibold",
                        HALTUNG_BADGE[p.stance].cls)}>
                        {HALTUNG_BADGE[p.stance].label}
                      </span>
                    )}
                    {/* Ehrlichkeit zur Datenbasis: aus wie vielen Wortbeiträgen
                        die Position verdichtet ist (Tims Befund 10.08.). */}
                    {p.contributions > 0 && (
                      <span className="inline-flex items-center gap-0.5 whitespace-nowrap font-mono text-[10px] text-muted-foreground">
                        {p.contributions === 1 ? "1 Beitrag" : `${p.contributions} Beiträge`}
                        {aufklappbar && (
                          <ChevronDown aria-hidden
                            className={cn("h-3 w-3 transition-transform", istOffen && "rotate-180")} />
                        )}
                      </span>
                    )}
                    {!p.unanimous && (
                      <span className="whitespace-nowrap rounded-full bg-amber-100 px-2 py-px text-[10px] font-semibold text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">
                        uneinheitlich
                      </span>
                    )}
                    {onFrageStellen && (
                      <button type="button"
                        onClick={(e) => { e.stopPropagation(); onFrageStellen(`Was sagt ${p.party} dazu im Detail?`); }}
                        className="ml-auto inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-1.5 py-0.5 text-[10.5px] text-muted-foreground transition-opacity hover:text-foreground desk:absolute desk:right-0 desk:top-0 desk:opacity-0 desk:group-hover:opacity-100 desk:focus:opacity-100"
                        title={`Was sagt ${p.party} dazu im Detail?`}>
                        <MessageSquarePlus className="h-3 w-3" aria-hidden /> Dazu fragen
                      </button>
                    )}
                  </div>
                  <p className="mt-0.5 text-[12.5px] leading-relaxed text-foreground/90">
                    {p.position}{!p.unanimous && p.note ? ` — ${p.note}` : ""}
                  </p>
                  {p.kernaussage && (
                    <p className="mt-1 text-[12px] italic leading-snug text-muted-foreground">
                      {p.kernaussage.text}
                      <span className="font-mono text-[10px] not-italic text-muted-foreground">
                        {" "}— {p.kernaussage.speaker ? <SprecherName name={p.kernaussage.speaker} party={p.party} date={p.kernaussage.date} /> : "ohne Namen"}{p.kernaussage.date ? `, ${p.kernaussage.date}` : ""}
                      </span>
                    </p>
                  )}
                  {istOffen && p.beitraege_liste && (
                    <ul className="mt-2 space-y-2 border-l-2 border-border/70 pl-2.5">
                      {p.beitraege_liste.map((b, bi) => (
                        <li key={bi} className="text-[12px] leading-snug">
                          <p className="font-mono text-[10px] text-muted-foreground">
                            {b.speaker ? <SprecherName name={b.speaker} party={p.party} date={b.date} /> : "Ohne Namen"} · {b.date}
                            {b.committee ? ` · ${b.committee}` : ""}
                          </p>
                          <p className="mt-0.5 text-muted-foreground">{b.text}{b.text.length >= 300 ? "…" : ""}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
      {laedtAktiv ? (
        <div role="status" aria-live="polite"
          className={cn(liste.length > 0 ? "mt-2 border-t border-dashed border-border pt-2.5" : "mt-3")}>
          {suchweg.length > 0 ? (
            <SuchwegListe eintraege={suchweg} laeuft />
          ) : (
            <span className="flex items-center gap-2 text-xs font-semibold text-foreground">
              <Loader2 className="h-3 w-3 shrink-0 animate-spin text-primary" aria-hidden />
              Wortbeiträge nach Fraktionen durchsuchen …
            </span>
          )}
        </div>
      ) : (
        <div className="mt-1.5 border-t border-dashed border-border pt-2">
          {suchweg.length > 0 && (
            <div className="mb-1.5 print:hidden">
              <SuchwegKlappe eintraege={suchweg} laeuft={false} inKarte />
            </div>
          )}
          <p className="text-[10px] leading-normal text-muted-foreground">
            {/* Vollständigkeits-Ehrlichkeit (Tims Direktive): fehlende Fraktionen
                benennen statt still weglassen. */}
            {ohneBeitraege.length > 0 && (
              <>Keine passenden Wortbeiträge gefunden von: {ohneBeitraege.join(", ")}.{" "}</>
            )}
            Verdichtet aus den Wortbeiträgen der Sitzungsprotokolle — Paraphrasen, keine wörtlichen Zitate.
          </p>
        </div>
      )}
    </div>
  );
}


/** Die Zeitreihe unter der Antwort — dieselbe Komponente wie im
 *  Haushalts-Bereich (GB-01), mit denselben Regeln: Ableseleiste statt
 *  Tooltip, Werte-Tabelle zum Aufklappen, keine Bewertungsfarben.
 *
 *  Die Quellzeile sagt ausdrücklich, dass die Grafik NICHT vom Modell
 *  stammt — im Chat ist das die eine Verwechslung, die niemand riskieren
 *  darf: Alles andere auf dem Bildschirm ist generierter Text. */
export function GrafikKarte({ chart }: { chart: QaGrafik }) {
  if ((chart.series?.length ?? 0) < 2) return null;
  return (
    <div className="rounded-xl border border-border bg-card p-3">
      <Zeitreihe
        series={chart.series}
        unit={chart.unit}
        nachkomma={chart.nachkomma}
        title={chart.title}
        ariaTitel={`${chart.title} im Verlauf, aus den Daten der Stadt`}
        tabelle
        note={chart.note ?? undefined}
        // Im Chat klebt schon die Eingabezeile am unteren Rand — eine
        // zweite klebende Ebene schob sich darüber (Tims Befund 18.08.).
        leisteHaftet={false}
      />
      {chart.source && (
        <p className="mt-2 border-t border-dashed border-border pt-2 text-[10.5px] leading-relaxed text-muted-foreground">
          {chart.source} — die Reihe kommt aus unserer Datenbank, nicht aus der
          KI-Antwort.
        </p>
      )}
      {/* Die Anschlussstelle: Wer mehr wissen will, bekommt die Seite, die
          genau diese Reihe erklärt (seit 12/2026 für alle — der Haushalt ist
          öffentlich). */}
      {chart.mehr?.href && (
        <Link href={chart.mehr.href}
          className="group mt-2 inline-flex items-center gap-1.5 text-[12.5px] font-semibold text-primary">
          Mehr dazu: {chart.mehr.label}
          <ArrowRight size={14} strokeWidth={2}
            className="transition-transform group-hover:translate-x-0.5" />
        </Link>
      )}
    </div>
  );
}
