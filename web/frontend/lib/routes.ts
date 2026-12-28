// Central URL builders for the auth-gated council detail views.
//
// They use query params (not path segments): one page per kind, no dynamic
// [id]/[slug] routes. These pages sit behind login, so path-based SEO URLs
// would add nothing — see the sitemap note.
export const decisionHref = (id: number | string) => `/council/decision?id=${id}`;
/** Where an old decision address leads now; the other parameters stay. */
export const movedDecisionHref = (params: URLSearchParams, id: number): string => {
  const p = new URLSearchParams(params);
  p.set("id", String(id));
  return `/council/decision?${p}`;
};
/** The decision behind a source of an answer. Saved answers outlive decisions:
 *  `link_id` is the id it has today, `gone` has no address any more. */
export const sourceHref = (s: { id: number; link_id?: number; gone?: boolean }): string | null =>
  s.gone ? null : decisionHref(s.link_id ?? s.id);
/** Die KI-Frage als eigene Seite (Split 12.08.): Headliner mit eigener
 *  Adresse. `q` befüllt den Composer vor, `share` öffnet einen geteilten
 *  Antwort-Snapshot. Alt-Links auf /council?mode=fragen leitet die
 *  Council-Seite hierher um. */
export const fragenHref = (opts?: { q?: string; share?: string }) => {
  const p = new URLSearchParams();
  if (opts?.q) p.set("q", opts.q);
  if (opts?.share) p.set("share", opts.share);
  const qs = p.toString();
  return qs ? `/fragen?${qs}` : "/fragen";
};
export const personHref = (slug: string) => `/council/person?slug=${encodeURIComponent(slug)}`;
/** The directory of council members and the administration — the person page without a slug. */
export const ratsmitgliederHref = "/council/person";
export const themaHref = (slug: string) => `/council/thema?slug=${encodeURIComponent(slug)}`;
export const ortHref = (id: string) => `/council/ort?id=${encodeURIComponent(id)}`;
/** Ein Plan der Stadt (Schalter `plaene`); Schlüssel aus `council/plans.py`. */
export const planHref = (key: string) => `/council/plan?key=${encodeURIComponent(key)}`;
/** Die Übersicht der Pläne — der Analyse-Reiter, der vorher „Ziele" hieß. */
export const plaeneHref = "/council?tab=analysis&sub=ziele";
/** Die vereinte Stadtkarte (`/karte`, STADTKARTE-PLAN.md): ohne `ort` die
 *  Stadt-Stufe, mit `ort` das Viertel, mit `vorhaben` das Detail. */
export const karteHref = (ort?: string | null, vorhaben?: number | null) =>
  ort ? `/karte?ort=${encodeURIComponent(ort)}${vorhaben ? `&v=${vorhaben}` : ""}` : "/karte";
/** „Mein Viertel" — seit dem Umzug (Schritt 5) dieselbe Adresse wie die Karte.
 *  Der Name bleibt, weil die Tafel-Bausteine und die Startseite ihn kennen;
 *  `/viertel` selbst leitet nur noch weiter. */
export const viertelHref = karteHref;
/** Quiz-Start, optional mit vorgewähltem Gebiet (z. B. "electoral_district:3"). */
export const quizHref = (area?: string) => (area ? `/quiz?area=${encodeURIComponent(area)}` : "/quiz");
/** Sitzungsliste, aufgeklappt bei einer bestimmten Sitzung (Design 28a/S2:
 *  Ziel des Zurück-Knopfs, wenn es keine History gibt — etwa aus Push oder
 *  geteiltem Link). Die Sitzungen-Ansicht wertet ?ksinr= bereits aus. */
// `tops` nennt die Tagesordnungspunkte, zu denen gesprungen werden soll — die
// Sitzung klappt auf UND die Ansicht rollt zur gemeldeten Zeile. Die Nummern
// gehen vollständig mit („Ö 6", nicht „6"): „Ö 6" und „N 6" sind verschiedene
// Punkte. Spiegelt `sitzung_href` in council/ergebnisse.py.
export const sessionHref = (ksinr: number, tops?: string[]) => {
  const ziel = `/council?tab=sessions&ksinr=${ksinr}`;
  const sauber = (tops ?? []).map((t) => t.trim()).filter(Boolean);
  return sauber.length ? `${ziel}&top=${encodeURIComponent(sauber.join(","))}` : ziel;
};

/** „Zurück zu den Sitzungen“ von der Sitzungs-Seite: die Liste, aufgeklappt
 *  bei dieser Sitzung, wenn sie im gezeigten Zeitraum steht — sonst einfach die
 *  Liste. `sessionHref` springt im zweiten Fall auf die Sitzungs-Seite, und
 *  genau von dort kam man: Der Knopf führte im Kreis (Tim, 13.11.2026). */
export const sitzungslisteHref = (ksinr: number) => `${sessionHref(ksinr)}&bleiben=1`;

/** Die eigenständige Sitzungs-Seite — Ziel der Teilen-Knöpfe.
 *
 *  Bewusst ein anderer Pfad als `sessionHref`: Der führt in die Sitzungs*liste*
 *  und verlangt ein Konto (dort stehen Filter, Merkliste und die eigenen
 *  Themen). Ein weitergereichter Link soll dagegen ohne Anmeldung lesbar sein
 *  — „guck mal, was am Donnerstag drankommt" endet sonst im
 *  Registrierungsformular. Diese Seite steht deshalb in
 *  `lib/public-routes.ts::OEFFENTLICHE_PFADE` und holt ihre Tagesordnung vom
 *  ohnehin offenen `/council/session/{ksinr}`.
 *
 *  `tops` reist wie bei `sessionHref` als volle Nummer („Ö 6", nicht „6"): Die
 *  Seite rollt zu dieser Zeile und hebt sie kurz hervor.
 */
/** Ein Tagesordnungspunkt auf seiner eigenen Seite (Schalter `punkt-seite`,
 *  Plan Sitzungsseite § 3.15): `top` im selben Format wie beim geteilten Punkt. */
/** Mitlesen einer Sitzung (Schalter `mitlesen`). */
export const mitlesenHref = (ksinr: number) => `/council/sitzung/mitlesen?ksinr=${ksinr}`;
/** The council archive (page `/council/archiv`): without arguments the index of
 *  all committees and years, otherwise the sessions of one committee or year. */
export const archivHref = (opts: { gremium?: string | null; jahr?: number | null } = {}) => {
  const q = new URLSearchParams();
  if (opts.gremium) q.set("gremium", opts.gremium);
  if (opts.jahr) q.set("jahr", String(opts.jahr));
  const s = q.toString();
  return s ? `/council/archiv?${s}` : "/council/archiv";
};
/** The search without an account (page `/suche`); `seite` counts from 1. */
export const sucheHref = (q?: string | null, seite?: number) => {
  const term = (q ?? "").trim();
  if (!term) return "/suche";
  return `/suche?q=${encodeURIComponent(term)}${seite && seite > 1 ? `&seite=${seite}` : ""}`;
};
export const punktHref = (ksinr: number, itemNumber: string) =>
  `/council/punkt?ksinr=${ksinr}&top=${encodeURIComponent(itemNumber.trim())}`;
/** The session folder — one session as one document (Werkzeuge). */
export const mappeHref = (ksinr: number) => `/werkzeuge/mappe?ksinr=${ksinr}`;
export const sitzungHref = (ksinr: number, tops?: string[]) => {
  const ziel = `/council/sitzung?ksinr=${ksinr}`;
  const sauber = (tops ?? []).map((t) => t.trim()).filter(Boolean);
  return sauber.length ? `${ziel}&top=${encodeURIComponent(sauber.join(","))}` : ziel;
};
