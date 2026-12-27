/**
 * Wahlabend: reine Helfer für die Seite `/wahlabend`.
 *
 * Die Zahlen kommen fertig gerechnet vom Backend (`GET /api/wahlabend`,
 * Sitzzuteilung nach NKWG §§ 36, 37 in `web/backend/app/election/`). Hier
 * steht nur, was die Anzeige daraus macht: Formate, Sortierung, der Status
 * einer Kandidatur in Worten.
 */
import type { ApiAntwort } from "./vertrag";

export type Wahlabend = ApiAntwort<"/wahlabend">;
export type WahlabendPartei = Wahlabend["parties"][number];
export type WahlabendBereich = Wahlabend["areas"][number];
export type WahlabendBereichPartei = WahlabendBereich["parties"][number];
export type WahlabendKandidat = WahlabendBereichPartei["candidates"][number];
export type WahlabendMandat = Wahlabend["mandates"][number];
export type Kandidatenliste = ApiAntwort<"/wahlabend/kandidaten">;
export type KandidatenZeile = Kandidatenliste["rows"][number];
export type KandidatenListe = Kandidatenliste["parties"][number];
export type KandidatenBezirk = Kandidatenliste["districts"][number];
export type KandidatenSortierung = "votes" | "party" | "area" | "name";
export type KandidatDetail = ApiAntwort<"/wahlabend/kandidat">;
export type KandidatBezirk = KandidatDetail["districts"][number];
export type Wahlbezirke = ApiAntwort<"/wahlabend/wahlbezirke">;
/** Alle Wahlbezirke aus der Sicht einer Liste, mit Rang — der Server sortiert. */
export type BezirksRangliste = ApiAntwort<"/wahlabend/wahlbezirke/rangliste">;
export type BezirksSortierung = "share" | "votes";
export type Wahlbezirk = Wahlbezirke["districts"][number];
export type Beobachtet = ApiAntwort<"/wahlabend/beobachtet">;
export type BeobachtetEintrag = Beobachtet["entries"][number];

/** Schlüssel im localStorage: die zuletzt gewählte Liste. */
export const LISTE_SPEICHER = "wahlabend.liste";

const ZAHL = new Intl.NumberFormat("de-DE");

export function zahl(n: number | null | undefined): string {
  return n === null || n === undefined ? "–" : ZAHL.format(n);
}

/** Kaufmännisch gerundet, mit Komma: `fixed(51.55) === "51,6"`.
 *
 *  `toFixed` rundet die GLEITKOMMAZAHL, und 51,55 ist binär 51,5499… — am
 *  Abend der Stichwahl (27.09.2026) stand deshalb „Rohr 51,5 %" auf der
 *  Seite, amtlich waren es 51,55 %. Verschoben wird hier über den Text der
 *  Zahl (`"51.55e1"` ist exakt 515,5), also über genau die Ziffern, die aus
 *  der Ergebnisdarstellung kamen. Das Backend rundet dasselbe mit `Decimal`
 *  (`election/rounding.py`). */
export function fixed(n: number, digits = 1): string {
  // Erst das Rauschen einer Rechnung glätten: 51,55 − 30,5 ist 21,0499…97.
  // Zwölf gültige Stellen tragen jede Zahl dieser Seiten, das Rauschen
  // liegt dahinter.
  const clean = Number.isFinite(n) ? Number(n.toPrecision(12)) : n;
  const shifted = Math.round(Number(`${Math.abs(clean)}e${digits}`));
  const rounded = Number.isFinite(shifted) ? Math.sign(clean) * Number(`${shifted}e-${digits}`) : clean;
  return (Object.is(rounded, -0) ? 0 : rounded).toFixed(digits).replace(".", ",");
}

export function prozent(n: number | null | undefined, stellen = 1): string {
  if (n === null || n === undefined) return "–";
  return `${fixed(n, stellen)} %`;
}

/** Abstand in Prozentpunkten, mit Vorzeichen: „+2,4" / „−1,0"; null ohne Vergleich. */
export function delta(jetzt: number | null | undefined, vorher: number | null | undefined): string | null {
  if (jetzt === null || jetzt === undefined || vorher === null || vorher === undefined) return null;
  const d = jetzt - vorher;
  const text = fixed(Math.abs(d));
  if (Math.abs(d) < 0.05) return "±0,0";
  return d > 0 ? `+${text}` : `−${text}`;
}

/** Uhrzeit eines ISO-Zeitstempels in deutscher Zeit, „20:14". */
export function uhrzeit(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" });
}

/** „21:26 Uhr" am selben Tag, sonst „31.08., 12:54 Uhr" — ein alter
 *  Stand soll nicht wie ein frischer aussehen. */
export function standText(iso: string | null | undefined, jetzt: Date = new Date()): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  const tag = (x: Date) => x.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", timeZone: "Europe/Berlin" });
  const zeit = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" });
  return tag(d) === tag(jetzt) ? `${zeit} Uhr` : `${tag(d)}, ${zeit} Uhr`;
}

export function fortschritt(gezaehlt: number, gesamt: number): number {
  if (gesamt <= 0) return 0;
  return Math.max(0, Math.min(100, Math.round((100 * gezaehlt) / gesamt)));
}

/** Nach Stimmen absteigend; ohne Zahl nach hinten, dort Stimmzettel-Reihenfolge. */
export function nachStimmen<T extends { votes: number | null; index: number }>(parteien: readonly T[]): T[] {
  return [...parteien].sort((a, b) => {
    if (a.votes === null && b.votes === null) return a.index - b.index;
    if (a.votes === null) return 1;
    if (b.votes === null) return -1;
    return b.votes - a.votes || a.index - b.index;
  });
}

export type StatusTon = "seated" | "shaky" | "projected" | "close" | "open" | "out" | "unknown";

/** Ab wie vielen fehlenden Stimmen es „knapp" heißt — in einem Wahlbereich
 *  mit rund 6.000 Wähler*innen je Liste sind 250 Personenstimmen ein Abend. */
export const KNAPP_BIS = 250;

function art(kind: string | null): string {
  if (kind === "direct") return "direkt";
  if (kind === "list") return "über die Liste";
  if (kind === "transfer") return "aus einem anderen Wahlbereich";
  return "";
}

/**
 * Der Status einer Kandidatur in Worten. `phase` und `personen` kommen vom
 * Backend: Vor der Auszählung gibt es nichts zu sagen, und ohne
 * Personenstimmen kennt niemand die Namen — dann sagt der Status genau das.
 */
export function kandidatenStatus(
  k: Pick<WahlabendKandidat, "votes" | "elected" | "projected_elected" | "votes_to_seat">,
  phase: string,
  personen: boolean,
  bereichGezaehlt = true,
): { ton: StatusTon; text: string } {
  if (phase === "before" || !bereichGezaehlt) return { ton: "unknown", text: "noch nichts ausgezählt" };
  if (!personen || k.votes === null) return { ton: "unknown", text: "Personenstimmen fehlen noch" };
  if (k.elected) {
    if (phase === "counting" && k.projected_elected === null) {
      return { ton: "shaky", text: `nach Auszählung drin (${art(k.elected)}) · laut Hochrechnung raus` };
    }
    return { ton: "seated", text: `drin · ${art(k.elected)}` };
  }
  if (k.projected_elected) return { ton: "projected", text: `laut Hochrechnung drin (${art(k.projected_elected)})` };
  if (k.votes_to_seat !== null && k.votes_to_seat > 0) {
    const text = `${zahl(k.votes_to_seat)} Stimmen bis zum Sitz`;
    return { ton: k.votes_to_seat <= KNAPP_BIS ? "close" : "open", text };
  }
  // No distance means one of two things: too many votes away, or not computed
  // (a single polling district, the archived view). Until 12/2026 both read
  // "außer Reichweite", also for somebody 73 votes short of a seat.
  return { ton: "out", text: phase === "complete" ? "nicht gewählt" : "derzeit ohne Sitz" };
}

/**
 * Welche drei Kandidaturen eine Wahlbereichs-Karte zeigt — und welche hinter
 * dem Aufklappen bleiben.
 *
 * Tims Befund (14.09.2026): „bei großen Listen die Boxen der Kandidaten nur
 * pro Wahlbereich mit jeweils max drei Kandidaten". Gemessen an 2026 führen
 * SPD und Linke in einem Wahlbereich bis zu zwölf Kandidaturen; sechs Karten
 * untereinander waren auf dem Telefon rund siebzig Zeilen.
 *
 * **Die Auswahl geht nach Bedeutung, die Reihenfolge nach Listenplatz.** Wer
 * gewählt ist, gehört in die drei — auch von Platz 9, denn Listensitze und
 * Übergänge treffen nicht die Stimmstärksten. Gezeigt werden sie trotzdem in
 * der Reihenfolge des Stimmzettels: Zwei Ordnungen in einer Karte wären eine
 * zu viel, und die Platznummer steht an jeder Zeile.
 *
 * Vor der Auszählung gibt es nichts zu gewichten — dann sind es die ersten
 * drei Listenplätze.
 */
export function vorneDrei<T extends Pick<WahlabendKandidat, "position" | "votes" | "elected" | "projected_elected" | "votes_to_seat">>(
  kandidaten: readonly T[],
  phase: string,
  anzahl = 3,
): { vorne: T[]; rest: T[] } {
  const nachPlatz = (a: T, b: T) => a.position - b.position;
  const alle = [...kandidaten].sort(nachPlatz);
  if (alle.length <= anzahl) return { vorne: alle, rest: [] };
  if (phase === "before" || alle.every((k) => k.votes === null)) {
    return { vorne: alle.slice(0, anzahl), rest: alle.slice(anzahl) };
  }
  const gewicht = (k: T): number => {
    if (k.elected) return 0;
    if (k.projected_elected) return 1;
    if (k.votes_to_seat !== null && k.votes_to_seat > 0 && k.votes_to_seat <= KNAPP_BIS) return 2;
    return 3;
  };
  const gewaehlt = [...alle]
    .sort((a, b) => gewicht(a) - gewicht(b) || (b.votes ?? 0) - (a.votes ?? 0) || a.position - b.position)
    .slice(0, anzahl);
  const drin = new Set(gewaehlt.map((k) => k.position));
  return {
    vorne: alle.filter((k) => drin.has(k.position)),
    rest: alle.filter((k) => !drin.has(k.position)),
  };
}

/** Die Punkte des Sitzbands: je Sitz einer, in Stimmzettel-Reihenfolge der Listen. */
export function sitzband(
  parteien: readonly WahlabendPartei[],
  feld: "seats" | "projected_seats",
): { slug: string; short: string; color: string; color_dark: string; n: number }[] {
  return parteien
    .map((p) => ({ slug: p.slug, short: p.short, color: p.color, color_dark: p.color_dark, n: p[feld] ?? 0 }))
    .filter((p) => p.n > 0);
}

/** Query-String für den Abruf: Generalprobe und Auszählungsstand durchreichen.
 *
 *  `kandidaten: false` lässt die Kandidaturen je Wahlbereich weg
 *  (`area_candidates=false`): gut 60 % der Antwort, die nur die Reiter
 *  „Wahlbereiche" und „Kandidat*innen" lesen. Alle anderen Pfade, die hierauf
 *  aufbauen (Bilder, Karten), bleiben ohne den Parameter. */
export function abfragePfad(probe: string | null, counted: string | null, wahl?: string | null, kandidaten = true): string {
  const q = new URLSearchParams();
  // `wahl` und `probe` schließen sich aus: Der Rückblick IST die echte Zahl,
  // eine Generalprobe darauf ergäbe nichts.
  if (wahl) q.set("wahl", wahl);
  else {
    if (probe) q.set("probe", probe);
    if (counted && /^\d+$/.test(counted)) q.set("counted", counted);
  }
  if (!kandidaten) q.set("area_candidates", "false");
  const s = q.toString();
  return s ? `/wahlabend?${s}` : "/wahlabend";
}

/** Die Beobachtungsliste dieses Kontos — dieselbe Wahl wie die Seite. */
export function beobachtetPfad(wahl: string | null | undefined, probe: string | null, counted: string | null): string {
  const q = new URLSearchParams();
  if (wahl) q.set("wahl", wahl);
  else if (probe) {
    q.set("probe", probe);
    if (counted && /^\d+$/.test(counted)) q.set("counted", counted);
  }
  const s = q.toString();
  return s ? `/wahlabend/beobachtet?${s}` : "/wahlabend/beobachtet";
}

/** Dieselbe Herkunft für die Wahlbezirke — sie kennen weder Sortierung noch
 *  Filter, die Karte zeigt immer alle. */
export function bezirkePfad(probe: string | null, counted: string | null, wahl: string | null | undefined): string {
  const basis = abfragePfad(probe, counted, wahl);
  const q = basis.includes("?") ? basis.slice(basis.indexOf("?")) : "";
  return `/wahlabend/wahlbezirke${q}`;
}

/** Die Bezirks-Rangliste einer Liste — Herkunft wie die Wahlbezirke, dazu
 *  Liste, Sortierung und optional ein Wahlbereich; alles rechnet der Server. */
export function bezirksRanglistePfad(
  probe: string | null,
  counted: string | null,
  wahl: string | null | undefined,
  party: string,
  sortierung: BezirksSortierung,
  bereich: number | null,
): string {
  const basis = abfragePfad(probe, counted, wahl);
  const q = new URLSearchParams(basis.includes("?") ? basis.slice(basis.indexOf("?") + 1) : "");
  q.set("party", party);
  if (sortierung !== "share") q.set("sort", sortierung);
  if (bereich !== null) q.set("area", String(bereich));
  return `/wahlabend/wahlbezirke/rangliste?${q.toString()}`;
}

/** Dieselbe Herkunft (Probe/Stand/Rückblick) für die Kandidaten-Rangliste —
 *  plus Sortierung und Filter, die der SERVER anwendet. */
export function kandidatenPfad(
  probe: string | null,
  counted: string | null,
  wahl: string | null | undefined,
  sortierung: KandidatenSortierung,
  liste: string | null,
  bereich: number | null,
  bezirk: number | null = null,
): string {
  const basis = abfragePfad(probe, counted, wahl);
  const q = new URLSearchParams(basis.includes("?") ? basis.slice(basis.indexOf("?") + 1) : "");
  if (sortierung !== "votes") q.set("sort", sortierung);
  if (liste) q.set("party", liste);
  // Der Wahlbezirk bringt seinen Wahlbereich mit — beide zu schicken hieße,
  // demselben Filter zweimal zu widersprechen.
  if (bezirk !== null) q.set("district", String(bezirk));
  else if (bereich !== null) q.set("area", String(bereich));
  const s = q.toString();
  return s ? `/wahlabend/kandidaten?${s}` : "/wahlabend/kandidaten";
}

/** Die Gegenrichtung zur Rangliste: EINE Kandidatur in allen Wahlbezirken
 *  ihres Wahlbereichs. Sortierung und Filter der Liste gelten hier nicht —
 *  gefragt ist eine Person, nicht eine Auswahl. */
export function kandidatPfad(
  probe: string | null,
  counted: string | null,
  wahl: string | null | undefined,
  liste: string,
  bereich: number,
  platz: number,
): string {
  const basis = abfragePfad(probe, counted, wahl);
  const q = new URLSearchParams(basis.includes("?") ? basis.slice(basis.indexOf("?") + 1) : "");
  q.set("party", liste);
  q.set("area", String(bereich));
  q.set("position", String(platz));
  return `/wahlabend/kandidat?${q.toString()}`;
}


/* ── Sitze, Mehrheiten, Halbkreis ───────────────────────────────────────── */

/** Absolute Mehrheit: mehr als die Hälfte der Sitze — bei 52 also 27. */
export function mehrheit(sitze: number): number {
  return Math.floor(sitze / 2) + 1;
}

export type Koalition = { slugs: string[]; seats: number };

/**
 * Rechnerisch mögliche Mehrheitsbündnisse: jede Gruppe von Listen, die
 * zusammen die Mehrheit hat und aus der KEIN Partner entfallen könnte, ohne
 * sie zu verlieren (minimal). Nur Rechnung, keine Politik — wer mit wem
 * kann, sagt die Liste nicht. Höchstens `maxPartner` Partner, sonst wird die
 * Aufzählung lang und sagt nichts mehr.
 */
export function koalitionen(
  parteien: readonly { slug: string; seats: number | null }[],
  gesamt: number,
  maxPartner = 3,
): Koalition[] {
  const noetig = mehrheit(gesamt);
  const mit = parteien
    .map((p) => ({ slug: p.slug, seats: p.seats ?? 0 }))
    .filter((p) => p.seats > 0)
    .sort((a, b) => b.seats - a.seats);
  const out: Koalition[] = [];
  const n = mit.length;
  for (let maske = 1; maske < 1 << n; maske++) {
    const glieder = mit.filter((_, i) => maske & (1 << i));
    if (glieder.length > maxPartner) continue;
    const summe = glieder.reduce((s, g) => s + g.seats, 0);
    if (summe < noetig) continue;
    if (!glieder.every((g) => summe - g.seats < noetig)) continue;
    out.push({ slugs: glieder.map((g) => g.slug), seats: summe });
  }
  return out.sort((a, b) => a.slugs.length - b.slugs.length || b.seats - a.seats);
}

export type HalbkreisPunkt = { x: number; y: number; r: number; reihe: number };

/**
 * Die Plätze eines Halbkreis-Parlaments, links nach rechts, in einem Kasten
 * von 2 × 1 (Mittelpunkt unten bei 1|1). Die Reihen bekommen Plätze im
 * Verhältnis ihres Umfangs, damit die Abstände überall gleich aussehen; die
 * Rückgabe ist nach Winkel sortiert, die Listen füllen sie der Reihe nach.
 */
export function halbkreis(n: number, reihen = 3, innen = 0.48): HalbkreisPunkt[] {
  if (n <= 0) return [];
  const radien = Array.from({ length: reihen }, (_, i) => (reihen === 1 ? 1 : innen + (i * (1 - innen)) / (reihen - 1)));
  const summe = radien.reduce((s, r) => s + r, 0);
  const jeReihe = radien.map((r) => Math.floor((n * r) / summe));
  let rest = n - jeReihe.reduce((s, k) => s + k, 0);
  for (let i = reihen - 1; rest > 0; i = (i - 1 + reihen) % reihen, rest--) jeReihe[i] += 1;
  const lueckeReihe = reihen > 1 ? (1 - innen) / (reihen - 1) : 0.3;
  const punkte: (HalbkreisPunkt & { winkel: number })[] = [];
  radien.forEach((r, i) => {
    const m = jeReihe[i];
    const bogen = (Math.PI * r) / Math.max(m, 1);
    const radius = Math.min(lueckeReihe, bogen) * 0.34;
    for (let j = 0; j < m; j++) {
      const winkel = Math.PI * (1 - (j + 0.5) / m);
      punkte.push({ x: 1 + r * Math.cos(winkel), y: 1 - r * Math.sin(winkel), r: radius, reihe: i, winkel });
    }
  });
  return punkte
    .sort((a, b) => b.winkel - a.winkel || a.reihe - b.reihe)
    .map(({ x, y, r, reihe }) => ({ x, y, r, reihe }));
}

/* ── Kandidatenrennen und Bild ──────────────────────────────────────────── */

/** Die Sitzgrenze einer Liste im Wahlbereich: die Stimmen des schwächsten
 *  Personensitzes. Ohne Personensitz gibt es keine Grenze (null) — ein
 *  Listensitz hängt an der Reihenfolge, nicht an einer Stimmenzahl. */
export function sitzgrenze(kandidaten: readonly Pick<WahlabendKandidat, "votes" | "elected">[]): number | null {
  const direkt = kandidaten.filter((k) => k.elected === "direct" && k.votes !== null).map((k) => k.votes as number);
  return direkt.length ? Math.min(...direkt) : null;
}

/** Pfad des teilbaren Bilds (ohne `/api`, wie bei `api.get`). */
export function bildPfad(feld: "seats" | "projected_seats", probe: string | null, counted: string | null): string {
  const q = new URLSearchParams({ feld });
  if (probe) q.set("probe", probe);
  if (counted && /^\d+$/.test(counted)) q.set("counted", counted);
  return `/wahlabend/bild.png?${q.toString()}`;
}

/** Die Formate der Karte: Beitrag 4:5, Story 9:16, quer für Link-Vorschauen. */
export type KartenFormat = "beitrag" | "story" | "quer";

/** Die Karte zum Teilen: eine Liste, eine Liste im Wahlbereich oder eine Person. */
export function kartePfad(
  liste: string,
  bereich: number | null,
  platz: number | null,
  format: KartenFormat,
  probe: string | null,
  counted: string | null,
  vergleich = true,
): string {
  const q = new URLSearchParams({ list: liste });
  if (bereich !== null) q.set("area", String(bereich));
  if (bereich !== null && platz !== null) q.set("position", String(platz));
  q.set("format", format);
  if (!vergleich) q.set("compare", "false");
  if (probe) q.set("probe", probe);
  if (counted && /^\d+$/.test(counted)) q.set("counted", counted);
  return `/wahlabend/karte.png?${q.toString()}`;
}

/* ── Wann ist Wahlabend? ────────────────────────────────────────────────── */

export type WahlabendZeit = {
  /** `vorher` = Countdown, `laeuft` = der Abend selbst, `danach` = Ergebnis. */
  phase: "vorher" | "laeuft" | "danach";
  /** Kalendertage bis zum Wahltag in deutscher Zeit; 0 am Wahltag selbst. */
  tage: number;
  /** Kurz, für den Mono-Kicker: „Noch 6 Tage", „Heute ab 18 Uhr", „Live",
   *  „Ergebnis". */
  kicker: string;
  /** Ein Satzanfang für Überschriften: „Am Sonntag ab 18 Uhr", „Heute ab 18 Uhr". */
  wann: string;
};

function berlinerTag(d: Date): number {
  const t = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Berlin", year: "numeric", month: "2-digit", day: "2-digit" }).format(d);
  const [j, m, tag] = t.split("-").map(Number);
  return Date.UTC(j, m - 1, tag);
}

/** Vor dem Wahlabend zählt die Seite herunter, danach „läuft" sie — dieselbe
 *  Regel für Landing, Heute-Seite und die Tafel.
 *
 *  Der Termin kommt als Parameter, seit 09/2026 aus der Antwort
 *  (`election.polls_close`). Davor stand er hier als `WAHLABEND_BEGINN_UTC`
 *  — eine Konstante, die ein Deploy braucht und die niemand mit der Registry
 *  abgleicht. Ein unbrauchbarer Termin ergibt „läuft": lieber kein Countdown
 *  als ein Countdown auf NaN. */
export function wahlabendZeit(pollsClose: string | null | undefined, jetzt: Date = new Date()): WahlabendZeit {
  const schluss = pollsClose ? new Date(pollsClose).getTime() : NaN;
  if (!Number.isFinite(schluss)) return { phase: "laeuft", tage: 0, kicker: "Live", wann: "Jetzt" };
  if (jetzt.getTime() >= schluss) {
    // Der Wahlabend endet mit dem Wahltag. Bis 09/2026 kannte diese Funktion
    // nur „vorher" und „laeuft" — und weil nichts danach kam, stand am
    // Montagmorgen nach der Wahl immer noch „Der Wahlabend läuft" auf der
    // Startseite (Tims Befund am 14.09.2026, live auf Prod). Ab Mitternacht
    // ist es ein Ergebnis, kein Abend.
    const danach = berlinerTag(jetzt) > berlinerTag(new Date(schluss));
    return danach
      ? { phase: "danach", tage: 0, kicker: "Ergebnis", wann: "Seit dem Wahlabend" }
      : { phase: "laeuft", tage: 0, kicker: "Live", wann: "Jetzt" };
  }
  const tage = Math.max(0, Math.round((berlinerTag(new Date(schluss)) - berlinerTag(jetzt)) / 86_400_000));
  if (tage === 0) return { phase: "vorher", tage, kicker: "Heute ab 18 Uhr", wann: "Heute ab 18 Uhr" };
  if (tage === 1) return { phase: "vorher", tage, kicker: "Morgen ab 18 Uhr", wann: "Morgen ab 18 Uhr" };
  const wochentag = new Intl.DateTimeFormat("de-DE", { weekday: "long", timeZone: "Europe/Berlin" }).format(new Date(schluss));
  return { phase: "vorher", tage, kicker: `Noch ${tage} Tage`, wann: `Am ${wochentag} ab 18 Uhr` };
}

/** Tag und Monat ausgeschrieben: „13. September 2026". */
export function datumLang(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(`${iso}T12:00:00Z`);
  if (!Number.isFinite(d.getTime())) return iso;
  return new Intl.DateTimeFormat("de-DE", { day: "numeric", month: "long", year: "numeric", timeZone: "Europe/Berlin" }).format(d);
}
