"use client";

import { useEffect, useMemo, useState } from "react";
import { notFound, useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, ChevronRight, X } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { featureAktiv, useAppConfig } from "@/lib/features";
import { AbrufFehler } from "@/components/abruf-fehler";
import { karteHref } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { Button, DetailSkeleton, EmptyState, Sheet, SheetContent, SheetTitle, toast } from "@/components/ui";
import { COLUMN_END } from "@/lib/page-end";
import { SEITEN_POLSTER } from "@/lib/vollbreit";
import { useUltra } from "@/lib/use-ultra";
import { StadtKarte, type KartenStufe } from "@/components/stadt-karte";
import { EbenenChips } from "@/components/ebenen-chips";
import { ebeneUmschalten, ebenenMerken, ebenenStart, ebenenZuUrl, type EbenenId } from "@/lib/karten-ebenen";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { api, ApiError } from "@/lib/api";
import { themaHref } from "@/lib/routes";
import type { Entity, EntityMapPoint } from "@/lib/types";
import { loadOrtsbereiche, ortsbereichFor, type OrtsbereichFeature } from "@/lib/districts";
import { bezirkeIn, wahlParam, type Wahlkarte } from "@/lib/wahlkarte";
import { WahlBezirkTafel, WahlChips, WahlStadtTafel, WahlViertelTafel } from "@/components/wahl-karte";
import { EBENEN } from "@/lib/karten-ebenen";
import { KIND_COLOR, istBeschlussort, punktHref } from "@/components/council-map";
import { ENTITY_KIND } from "@/lib/entity-kind";
import { StadtteilKarte } from "@/components/stadtteil-karte";
import { ShareButton } from "@/components/share-button";
import { Mascot } from "@/components/mascot";
import { STAFFEL, staffelStil } from "@/components/staffel";
import {
  BeteiligungKarte, DemnaechstKarte, Highlights, InvestitionenKarte, MeineKnoepfe, Nachbarn, OrtSuche, PlaeneKarte, PresseBlock, ViertelMerken,
  QUELLEN_HINWEIS, Rangliste, SperrungenKarte, StandChips, StandortKnopf, Stadtzahl, VorhabenDetail, VorhabenListe,
  datenstand, useMeineOrtsbereiche, useTafel, useTafelZustand, useUebersicht,
} from "@/components/viertel/bausteine";

/** Die vereinte Stadtkarte — Richtung A aus `STADTKARTE-PLAN.md`: die Karte
 *  füllt die Seite, rechts läuft eine Tafel-Spalte mit, die mit dem Zoom
 *  ihren Inhalt wechselt.
 *
 *  Drei Stufen, eine Adresse:
 *  - `/karte`            Stadt: Wärmekarte der 31 Ortsbereiche, Stadtzahl,
 *                        Suche, Standort, Highlights, Rangliste.
 *  - `/karte?ort=…`      Viertel: Umriss, Pins, Planflächen, Sperrungen — und
 *                        die Tafel des Viertels (dieselben Bausteine wie
 *                        `/viertel`).
 *  - `/karte?ort=…&v=…`  Vorhaben: das Detail in der Spalte, der Pin mit
 *                        Schild und Ring.
 *
 *  Der Ortsbereich steht als `push` in der Geschichte (zurück = Stadt), das
 *  Vorhaben als `replace` (zurück springt nicht durch jeden Pin).
 *
 *  Hinter dem Schalter `mein-viertel` — die Karte IST „Mein Viertel" (Schritt 5
 *  des Plans: der Menüpunkt führt hierher, `/viertel` leitet weiter). Tims
 *  Entscheidung 07.09.2026: die Karte liegt hinter der Anmeldung; öffentlich
 *  bleibt nur die Landingpage — das regelt das App-Layout, `/karte` steht
 *  nicht in `OEFFENTLICHE_PFADE`.
 *
 *  `?orte=Name,Name` (V-05, aus der Mini-Karte einer KI-Antwort): schaltet die
 *  Ebene „Themen-Orte" ein und zeigt nur diese Orte, mit abwählbarem Chip.
 */
export default function KarteView() {
  const cfg = useAppConfig();
  const sp = useSearchParams();
  // Übersicht und Tafel nicht erst nach /app-config holen: Bis 11/2026 starteten
  // sie, wenn der Schalter geantwortet hatte — eine Netzlaufzeit mehr
  // (auth/me → app-config → Seitendaten). Dieselben Schlüssel wie in `Buehne`,
  // react-query legt die Abrufe zusammen. Die Endpunkte prüfen den Schalter
  // nicht; ist er aus, bleibt es beim 404 hier unten.
  const fetchEarly = cfg.isPending || (cfg.isSuccess && featureAktiv(cfg.data, "mein-viertel"));
  useUebersicht(fetchEarly);
  useTafel(fetchEarly ? sp.get("ort") : null);
  // `undefined` heißt „noch nicht geladen" und wäre AUS — ein notFound() in
  // diesem Moment träfe jeden beim ersten Aufruf. Deshalb erst nach Antwort.
  if (cfg.isSuccess && !featureAktiv(cfg.data, "mein-viertel")) notFound();
  // Das Polster, das die randlose Hülle hier nicht mehr gibt (lib/vollbreit.ts).
  // Scheitert die Konfiguration, blieb hier bis 10/2026 das Skelett für immer.
  if (cfg.isError) {
    return (
      <div className={SEITEN_POLSTER}>
        <AbrufFehler error={cfg.error} onRetry={() => void cfg.refetch()} was="Die Karte" />
      </div>
    );
  }
  if (!cfg.isSuccess) return <div className={SEITEN_POLSTER}><DetailSkeleton /></div>;
  return <Buehne />;
}

function Buehne() {
  const router = useRouter();
  const sp = useSearchParams();
  const cfg = useAppConfig();
  const ort = sp.get("ort");
  const v = Number(sp.get("v"));
  const vorgewaehlt = Number.isFinite(v) && v > 0 ? v : null;
  const { user } = useAuth();

  const uebersicht = useUebersicht();
  const orte = uebersicht.data?.districts;
  const meine = useMeineOrtsbereiche(orte);
  const byName = useMemo(() => new Map((orte ?? []).map((o) => [o.name, o])), [orte]);
  const byId = useMemo(() => new Map((orte ?? []).map((o) => [o.place_id, o])), [orte]);
  const gewichte = useMemo(() => new Map((orte ?? []).map((o) => [o.name, o.count])), [orte]);
  const ortName = ort ? byId.get(ort)?.name ?? null : null;

  const tafel = useTafel(ort);
  const z = useTafelZustand(tafel.data, vorgewaehlt);
  const [schwebtOrt, setSchwebtOrt] = useState<string | null>(null);

  // Die Ebenen: Adresse vor Speicher vor Vorgabe (lib/karten-ebenen.ts).
  // Ein Wechsel schreibt beides — die Adresse, damit ein geteilter Link zeigt,
  // was man sah, und den Speicher, damit es beim nächsten Mal so bleibt.
  const ebenenParam = sp.get("ebenen");
  // Die Orte aus einer KI-Antwort (V-05): Namen, komma-getrennt. Mit ihnen
  // ist die Ebene „Themen-Orte" an, egal was Adresse oder Speicher sagen —
  // sonst führte der Link auf eine Karte ohne die versprochenen Punkte.
  const orteParam = sp.get("orte");
  const probe = sp.get("probe");
  // Die Wahl-Ebene: welche Wahl, welcher Bezirk — beides in der Adresse,
  // damit sich ein Bezirk teilen lässt (docs/plan-viertel-wahlkarte.md).
  const [wahlSlug, setWahlSlug] = useState<string | null>(() => sp.get("wahl"));
  const [wahlBezirk, setWahlBezirk] = useState<number | null>(() => {
    const b = Number(sp.get("bezirk"));
    return Number.isInteger(b) && b > 0 ? b : null;
  });
  const orteFilter = useMemo(() => {
    const namen = (orteParam ?? "").split(",").map((n) => n.trim().toLowerCase()).filter(Boolean);
    return namen.length ? new Set(namen) : null;
  }, [orteParam]);
  const [ebenen, setEbenen] = useState<Set<EbenenId>>(() => {
    const start = ebenenStart(ebenenParam);
    return orteParam ? new Set<EbenenId>([...start, "themen-orte"]) : start;
  });
  function orteWeg() {
    const p = new URLSearchParams(sp.toString());
    p.delete("orte");
    const q = p.toString();
    router.replace(`${window.location.pathname}${q ? `?${q}` : ""}`, { scroll: false });
  }
  function ebeneWechseln(id: EbenenId) {
    const neu = ebeneUmschalten(ebenen, id);
    setEbenen(neu);
    ebenenMerken(neu);
  }

  // Ein neues Vorhaben in der Adresse (Highlight, geteilter Link) → auswählen.
  useEffect(() => {
    z.setAktiv(vorgewaehlt);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vorgewaehlt, ort]);
  // Kennt die Tafel das Vorhaben aus der Adresse nicht (alter Link,
  // inzwischen ausgeblendet): Viertel zeigen, sagen warum, `v` aus der Adresse.
  useEffect(() => {
    if (!z.vorhabenFehlt) return;
    toast.info("Dieses Vorhaben steht so nicht mehr auf der Tafel — hier ist das Viertel.");
    z.setAktiv(null);
    const p = new URLSearchParams(sp.toString());
    p.delete("v");
    const q = p.toString();
    router.replace(`${window.location.pathname}${q ? `?${q}` : ""}`, { scroll: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [z.vorhabenFehlt]);
  // Ein anderer Ortsbereich → der Bezirk des vorigen gilt nicht mehr.
  const [ortVorher, setOrtVorher] = useState(ort);
  if (ortVorher !== ort) { setOrtVorher(ort); if (wahlBezirk != null && ortVorher != null) setWahlBezirk(null); }
  // Ein Vorhaben gewählt → der Bezirk tritt zurück (eine Auswahl zur Zeit).
  useEffect(() => { if (z.aktiv != null) setWahlBezirk(null); }, [z.aktiv]);
  // Die Ebene „Wahlergebnis": das Ergebnis je Urnenbezirk, gerechnet im
  // Backend (`/api/wahlabend/karte`). Nur mit dem Schalter `wahlabend` —
  // ohne ihn antwortet der Endpunkt 404, und der Chip bleibt weg. EINE
  // Abfrage für beide Stufen: Die Antwort kennt je Bezirk seine Ortsbereiche.
  const wahlSchalter = featureAktiv(cfg.data, "wahlabend");
  const verborgen = useMemo(() => new Set<EbenenId>(EBENEN.filter((e) => e.schalter && !featureAktiv(cfg.data, e.schalter)).map((e) => e.id)), [cfg.data]);
  const wahlAn = wahlSchalter && ebenen.has("wahlergebnis");
  const wahlQ = useQuery({
    queryKey: ["wahlkarte", wahlSlug],
    queryFn: () => api.get<Wahlkarte>(wahlSlug ? `/wahlabend/karte?wahl=${encodeURIComponent(wahlSlug)}` : "/wahlabend/karte"),
    enabled: wahlAn,
    staleTime: 60_000,
    // Nur solange noch gezählt wird, lohnt der Takt.
    refetchInterval: (q) => (wahlAn && q.state.data?.phase === "counting" ? 60_000 : false),
  });
  const wahl = wahlAn ? wahlQ.data : undefined;
  const wahlImViertel = useMemo(() => (wahl && ortName ? bezirkeIn(wahl, ortName) : []), [wahl, ortName]);
  const gewaehlterBezirk = wahl && ortName && wahlBezirk != null ? wahl.districts.find((d) => d.number === wahlBezirk) ?? null : null;

  // Auswahl und Ebenen → Adresse (replace: zurück soll nicht durch jeden Pin
  // und jeden Chip springen). Die Vorgabe der Ebenen bleibt aus der Adresse
  // heraus — sie soll sauber sein, solange nichts Besonderes gilt.
  useEffect(() => {
    const basis = karteHref(ort, ort ? z.aktiv : null);
    const e = ebenenZuUrl(ebenen);
    // `probe` (Generalprobe der Wahl-Ebene) reist mit — sonst löschte der
    // erste Chip-Wechsel die Probe aus der Adresse.
    const mitWahl = ebenen.has("wahlergebnis");
    const w = mitWahl ? wahlParam(wahlSlug, wahlQ.data) : null;
    const teile = [e == null ? null : `ebenen=${e}`, orteParam ? `orte=${encodeURIComponent(orteParam)}` : null,
      probe ? `probe=${encodeURIComponent(probe)}` : null,
      w ? `wahl=${encodeURIComponent(w)}` : null,
      mitWahl && ort && wahlBezirk != null ? `bezirk=${wahlBezirk}` : null].filter(Boolean);
    const ziel = teile.length ? `${basis}${basis.includes("?") ? "&" : "?"}${teile.join("&")}` : basis;
    if (window.location.pathname + window.location.search !== ziel) router.replace(ziel, { scroll: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [z.aktiv, ebenen, orteParam, probe, wahlSlug, wahlBezirk, wahlQ.data]);

  // Die Ebene „Themen-Orte" (Schritt 3): die Punkte der alten Themen-Karte,
  // geladen erst, wenn die Ebene an ist (der Endpunkt verlangt ein Konto —
  // die Karte auch, also passt das). Auf der Viertel-Stufe nur die Punkte
  // im Ortsbereich, zugeordnet im Browser über die Umrisse.
  const themenAn = ebenen.has("themen-orte");
  const themenQ = useQuery({
    queryKey: ["entities-map"],
    queryFn: () => api.get<{ entities: EntityMapPoint[] }>("/council/entities-map"),
    enabled: themenAn,
    staleTime: 10 * 60_000,
  });
  const entitiesQ = useQuery({
    queryKey: ["entities-liste"],
    queryFn: () => api.get<{ entities: Entity[] }>("/council/entities"),
    enabled: themenAn && !ort,
    staleTime: 10 * 60_000,
  });
  const [art, setArt] = useState<ThemenArt>("");
  const [umrisse, setUmrisse] = useState<OrtsbereichFeature[]>([]);
  useEffect(() => {
    if (!themenAn || umrisse.length) return;
    void loadOrtsbereiche().then(setUmrisse).catch(() => {});
  }, [themenAn, umrisse.length]);
  const themenOrte = useMemo(() => {
    if (!themenAn) return [];
    const alle = (themenQ.data?.entities ?? []).filter((p) => !orteFilter || orteFilter.has(p.name.toLowerCase()));
    const nachArt = alle.filter((p) => !art || themenArt(p) === art);
    if (!ortName) return nachArt;
    if (!umrisse.length) return [];
    return nachArt.filter((p) => ortsbereichFor(p.lat, p.lon, umrisse) === ortName);
  }, [themenAn, themenQ.data, art, ortName, umrisse, orteFilter]);
  const artZaehler = useMemo(() => {
    const alle = themenQ.data?.entities ?? [];
    const imBereich = ortName && umrisse.length ? alle.filter((p) => ortsbereichFor(p.lat, p.lon, umrisse) === ortName) : alle;
    const z: Record<string, number> = {};
    for (const p of imBereich) {
      const k = themenArt(p);
      z[k] = (z[k] ?? 0) + 1;
    }
    return z;
  }, [themenQ.data, ortName, umrisse]);

  // Schreibtisch: Tafel-Spalte neben der Karte. Telefon: Karte oben, Tafel
  // darunter, Detail als Sheet — die Grenze wie auf /viertel.
  const [breit, setBreit] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia("(min-width: 900px)");
    const h = () => setBreit(mq.matches);
    h(); mq.addEventListener("change", h);
    return () => mq.removeEventListener("change", h);
  }, []);
  // 1440p und 21:9: Die Tafel wird zweispaltig, und ein gewähltes Vorhaben
  // (bzw. ein Wahlbezirk) öffnet in der rechten Spalte, statt die Liste zu
  // ersetzen.
  const ultra = useUltra();

  function zumOrt(placeId: string) { router.push(karteHref(placeId)); }
  function zurStadt() { router.push(karteHref()); }

  if (uebersicht.isLoading) return <div className={SEITEN_POLSTER}><DetailSkeleton /></div>;
  if (!orte || !uebersicht.data) {
    return (
      <div className={SEITEN_POLSTER}>
        <EmptyState title="Die Karte lässt sich gerade nicht laden." hint="Vielleicht hakt die Verbindung. Ein zweiter Versuch hilft meistens."
          mascot="confused"
          action={<Button variant="secondary" onClick={() => void uebersicht.refetch()} disabled={uebersicht.isFetching}>
            {uebersicht.isFetching ? "Lädt …" : "Erneut versuchen"}
          </Button>} />
      </div>
    );
  }
  const daten = uebersicht.data;
  const stufe: KartenStufe = ortName ? { art: "district", name: ortName } : { art: "city" };
  const place = tafel.data?.place as { id: string; name: string } | undefined;

  // Der Schließen-Knopf des Details gehört in die Seitenspalte, NICHT ins
  // Sheet: Das bringt sein eigenes X mit, und beide standen übereinander
  // (Tims Befund 07.09.2026).
  const detail = (schliessenSichtbar: "immer" | "nie") => z.ausgewaehlt && (
    <VorhabenDetail
      v={z.ausgewaehlt}
      ortName={place?.name}
      angemeldet={!!user}
      gemeldet={z.istGemeldet(z.ausgewaehlt)}
      onMelden={(grund) => z.melden(z.ausgewaehlt!, grund)}
      onZuruecknehmen={() => z.zuruecknehmen(z.ausgewaehlt!)}
      onSchliessen={() => z.setAktiv(null)}
      schliessenSichtbar={schliessenSichtbar}
    />
  );

  return (
    // Randlos: Die Hülle lässt für /karte Deckel und Polster weg
    // (lib/vollbreit.ts) — bis 09/2026 brach die Bühne mit negativen Rändern
    // aus dem Polster aus, blieb dabei aber im 1600er-Deckel stecken.
    // `@container` für die Spalten-Varianten der Bausteine.
    <div className="to-the-edge @container flex flex-col desk:h-[calc(100dvh)] desk:flex-row desk:overflow-hidden">
      {/* Die Seite braucht eine Hauptüberschrift auch dann, wenn kein Ort
          gewählt ist — sonst springt der Screenreader ins Leere (axe 11/2026).
          Mit Ort trägt die Seitenspalte den Ortsnamen als h1. */}
      {!place && <h1 className="sr-only">Stadtkarte</h1>}
      {/* `isolate`: Leaflet stapelt seine Ebenen bis z-index 1000 — ohne
          eigenen Stapelkontext lägen Karte, Brotkrumen und Chips damit ÜBER
          jedem Dialog (z-50), etwa der Melde-Rückfrage. */}
      <div className="@container/karte relative isolate h-[45dvh] min-h-[280px] desk:h-auto desk:min-h-0 desk:flex-1">
        <StadtKarte
          stufe={stufe}
          ebenen={ebenen}
          orte={gewichte}
          gewaehlt={new Set(meine.map((o) => o.name))}
          schwebtOrt={schwebtOrt}
          onOrt={(name) => { const o = byName.get(name); if (o) zumOrt(o.place_id); }}
          onStadt={zurStadt}
          vorhaben={z.vorhaben}
          sperrungen={tafel.data?.closures}
          beteiligungen={tafel.data?.participations}
          themenOrte={themenOrte}
          onThemenOrt={(p) => router.push(punktHref(p))}
          wahl={wahl}
          wahlBezirk={wahlBezirk}
          onWahlBezirk={(nr) => { setWahlBezirk(nr); if (nr != null) z.setAktiv(null); }}
          aktiv={z.aktiv}
          gedimmt={z.gedimmt}
          schwebt={z.schwebt}
          onSelect={z.setAktiv}
          onHover={z.setSchwebt}
          className="h-full w-full"
        />
        {/* Ebenen-Chips oben links AUF der Karte — zugleich die Legende. Die
            Zähler sagen, was gerade auf dieser Stufe liegt.

            **`z-10`, nicht `z-[500]`** (03.10.2026). Leaflet hält seine
            Ebenen in einem eigenen Stapel (`.leaflet-container { isolation:
            isolate }` in globals.css) — über der Karte liegt alles, was im
            DOM danach kommt, schon mit `z-10`. Die 500 galten dagegen im
            Stapel der ganzen Seite: Chips und Brotkrumen lagen auf dem
            Handy ÜBER Lottis Fenster (damals `z-50`, heute `z-[45]`) und verdeckten dessen Kopf. */}
        <EbenenChips
          ebenen={ebenen}
          stufe={stufe.art}
          verborgen={verborgen}
          zaehler={stufe.art === "city"
            ? { vorhaben: daten.total, ...(themenAn ? { "themen-orte": themenOrte.length } : {}), ...(wahl ? { wahlergebnis: wahl.counted } : {}) }
            : {
              vorhaben: z.vorhaben.length,
              plaene: z.vorhaben.reduce((n, v) => n + v.locations.filter((l) => l.kind === "bplan").length, 0),
              sperrungen: tafel.data?.closures.length ?? 0,
              mitreden: tafel.data?.participations.filter((b) => b.geometry).length ?? 0,
              ...(themenAn ? { "themen-orte": themenOrte.length } : {}),
              ...(wahl ? { wahlergebnis: wahlImViertel.length } : {}),
            }}
          onToggle={ebeneWechseln}
          unterzeile={(themenAn || wahl) && (
            <div className="flex flex-col gap-1">
              {wahl && <WahlChips daten={wahl} onWahl={(slug) => { setWahlSlug(slug); setWahlBezirk(null); }} />}
              {orteFilter && (
                <button type="button" onClick={orteWeg}
                  className="inline-flex w-fit items-center gap-1 rounded-full border border-primary/40 bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary shadow-sm backdrop-blur transition-colors hover:bg-primary/15"
                  aria-label="Ortsfilter aus der Frage entfernen">
                  Orte aus deiner Frage · {themenOrte.length === 1 ? "1 Ort" : `${themenOrte.length} Orte`}
                  <X className="h-3 w-3" aria-hidden />
                </button>
              )}
              {themenAn && <ThemenArtChips art={art} zaehler={artZaehler} onArt={setArt} />}
            </div>
          )}
          className="absolute left-3 top-3 z-10 max-w-[calc(100%-4.5rem)]"
        />
        {/* Brotkrumen: wo bin ich, und wie komme ich eine Stufe hoch. */}
        {/* Am Schreibtisch sitzt unten rechts die Mini-Karte (180 px + Rand);
            die Pille hört davor auf, statt unter ihr zu verschwinden — auf
            schmaler Kartenfläche stand sonst nur „Oldenburg > Evers…".
            Den Hinweis aufs Hineinzoomen gibt es erst, wenn er in EINE Zeile
            passt (gemessen an der Kartenfläche, nicht am Fenster). */}
        <nav aria-label="Stufe" className={cn(
          "absolute bottom-4 left-4 z-10 flex min-w-0 items-center gap-2 rounded-xl border border-border bg-card/95 px-3 py-2 text-[12.5px] font-medium shadow-lg backdrop-blur",
          ortName ? "max-w-[calc(100%-2rem)] desk:max-w-[calc(100%-14rem)]" : "max-w-[calc(100%-2rem)]",
        )}>
          {ortName ? (
            <>
              <button type="button" onClick={zurStadt} className="shrink-0 text-muted-foreground hover:text-foreground">Oldenburg</button>
              <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden />
              <span className="min-w-0 truncate font-bold">{ortName}</span>
              <button type="button" onClick={zurStadt} className="ml-1 shrink-0 whitespace-nowrap font-semibold text-primary hover:underline">Stadt zeigen</button>
            </>
          ) : (
            <>
              <span className="whitespace-nowrap font-bold">Oldenburg · 31 Ortsbereiche</span>
              <span className="hidden whitespace-nowrap text-muted-foreground @lg/karte:inline">· hineinzoomen öffnet ein Viertel</span>
            </>
          )}
        </nav>
        {/* Mini-Stadtkarte unten rechts: wo das Viertel in der Stadt liegt —
            und ein Tipp auf einen Nachbarn wechselt dorthin. */}
        {ortName && (
          <div className="absolute bottom-4 right-4 z-10 hidden w-[180px] rounded-xl border border-border bg-card/95 p-1.5 shadow-lg backdrop-blur desk:block">
            <StadtteilKarte
              gewaehlt={new Set([ortName])}
              auswaehlbar={new Set(orte.map((o) => o.name))}
              gewichte={gewichte}
              titel={(name) => `${name} · ${byName.get(name)?.count ?? 0} Vorhaben`}
              onWaehlen={(name) => { const o = byName.get(name); if (o) zumOrt(o.place_id); }}
            />
          </div>
        )}
      </div>

      <aside className={cn("min-w-0 border-t border-border bg-card desk:w-[420px] ultra:desk:w-[840px] desk:shrink-0 desk:overflow-y-auto desk:border-l desk:border-t-0", COLUMN_END)} aria-label={ortName ? `Tafel ${ortName}` : "Tafel Oldenburg"}>
        {stufe.art === "city" ? (
          <StadtTafel daten={daten} orte={orte} meine={meine} byName={byName} onOrt={zumOrt} onHoverOrt={setSchwebtOrt}
            themen={themenAn ? entitiesQ.data?.entities : undefined} wahl={wahl} />
        ) : tafel.isLoading ? (
          <div className="p-5"><DetailSkeleton /></div>
        ) : !tafel.data || !place ? (
          <div className="p-5">
            {/* Nur ein 404 heißt „gibt es nicht". Alles andere (Netz weg,
                Server-Fehler) ist ein Ladefehler — bis 10/2026 stand auch
                dann „Diesen Ortsbereich gibt es nicht", und der Weg zurück
                war der einzige Knopf. */}
            {tafel.error instanceof ApiError && tafel.error.status === 404 ? (
              <EmptyState title="Diesen Ortsbereich gibt es nicht." mascot="search" action={<Button variant="secondary" onClick={zurStadt}>Zur Stadt</Button>} />
            ) : (
              <EmptyState title="Die Tafel lässt sich gerade nicht laden." hint="Vielleicht hakt die Verbindung. Ein zweiter Versuch hilft meistens."
                mascot="confused"
                action={
                  <div className="flex flex-wrap justify-center gap-2">
                    <Button onClick={() => void tafel.refetch()} disabled={tafel.isFetching}>{tafel.isFetching ? "Lädt …" : "Erneut versuchen"}</Button>
                    <Button variant="secondary" onClick={zurStadt}>Zur Stadt</Button>
                  </div>
                } />
            )}
          </div>
        ) : wahl && gewaehlterBezirk && !ultra ? (
          <div className="p-5">
            <WahlBezirkTafel daten={wahl} bezirk={gewaehlterBezirk} ort={ortName} onZurueck={() => setWahlBezirk(null)} />
          </div>
        ) : breit && z.ausgewaehlt && !ultra ? (
          <div className="p-5">
            <button type="button" onClick={() => z.setAktiv(null)} className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
              <ArrowLeft className="h-4 w-4" /> {place.name}
            </button>
            {detail("immer")}
          </div>
        ) : (
          <ViertelTafel data={tafel.data} place={place} z={z}
            nebenan={!ultra ? null
              : wahl && gewaehlterBezirk
                ? <WahlBezirkTafel daten={wahl} bezirk={gewaehlterBezirk} ort={ortName} onZurueck={() => setWahlBezirk(null)} />
                // Das X im Detail führt zurück; die Liste links bleibt ja stehen.
                : z.ausgewaehlt ? detail("immer") : null}
            wahl={wahl && ortName ? <WahlViertelTafel daten={wahl} ort={ortName} onBezirk={(nr) => { setWahlBezirk(nr); z.setAktiv(null); }} className={STAFFEL} style={staffelStil(1)} /> : null} />
        )}
      </aside>

      {!breit && (
        <Sheet open={!!z.ausgewaehlt} onOpenChange={(o) => { if (!o) z.setAktiv(null); }}>
          <SheetContent side="bottom" className="px-5 pt-4">
            <SheetTitle className="sr-only">{z.ausgewaehlt?.name ?? "Vorhaben"}</SheetTitle>
            {detail("nie")}
          </SheetContent>
        </Sheet>
      )}
    </div>
  );
}

/** Die Tafel-Spalte auf der Stadt-Stufe: Stadtzahl, die eine Handlung,
 *  Highlights, Rangliste — die heutige Auswahl, nur in einer Spalte. */
/** Die Arten der Themen-Orte als Unter-Chips: Ort, Organisation, Projekt —
 *  und die konkreten Beschlussorte (Straßen, Plätze, Gebäude aus der
 *  Orts-Pipeline) in ihrer eigenen Farbe. */
type ThemenArt = "" | "place" | "organisation" | "project" | "location";
/** Every point belongs to one chip: whole districts named by decisions lead to
 *  their own page, but are places of decisions like the streets. */
const themenArt = (p: EntityMapPoint): string => (istBeschlussort(p) || p.kind === "beschlussort" ? "location" : p.kind);
const THEMEN_ARTEN: { id: ThemenArt; label: string; farbe: string }[] = [
  ...(Object.keys(ENTITY_KIND) as ("place" | "organisation" | "project")[]).map((k) => ({ id: k, label: ENTITY_KIND[k].plural, farbe: KIND_COLOR[k] })),
  { id: "location", label: "Beschlussorte", farbe: KIND_COLOR.beschlussort },
];

function ThemenArtChips({ art, zaehler, onArt }: { art: ThemenArt; zaehler: Record<string, number>; onArt: (a: ThemenArt) => void }) {
  return (
    <div className="flex flex-wrap gap-1" role="group" aria-label="Art der Themen-Orte">
      {THEMEN_ARTEN.map((a) => {
        const an = art === a.id;
        return (
          <button key={a.id} type="button" aria-pressed={an} onClick={() => onArt(an ? "" : a.id)}
            className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium shadow-sm backdrop-blur transition-colors",
              an ? "border-current bg-card/95 text-foreground" : "border-border/70 bg-card/70 text-muted-foreground hover:text-foreground")}>
            <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: a.farbe }} />
            {a.label}
            {zaehler[a.id] != null && <span className="font-mono text-[10px] tabular-nums opacity-70">{zaehler[a.id]}</span>}
          </button>
        );
      })}
    </div>
  );
}

/** „Gerade aktiv" — die Themen mit den meisten Beschlüssen in zwölf Monaten,
 *  aus dem Themen-Tab in die Stadt-Tafel gewandert (Schritt 3). */
function ThemenAktiv({ themen }: { themen: Entity[] }) {
  const top = [...themen]
    .filter((e) => (e.n_recent ?? 0) > 0)
    .sort((a, b) => (b.n_recent ?? 0) - (a.n_recent ?? 0) || (b.last_date ?? "").localeCompare(a.last_date ?? "") || b.n - a.n)
    .slice(0, 6);
  if (!top.length) return null;
  return (
    <section aria-labelledby="karte-themen-titel">
      <div className="flex items-baseline justify-between gap-2">
        <h2 id="karte-themen-titel" className="font-display text-base font-bold text-foreground">Themen, die gerade laufen</h2>
        <Link href="/council?tab=themen" className="shrink-0 text-xs font-medium text-primary hover:underline">Alle Themen als Liste →</Link>
      </div>
      <ol className="mt-2 divide-y divide-border rounded-2xl border border-border bg-card">
        {top.map((e) => {
          const k = ENTITY_KIND[e.kind] ?? ENTITY_KIND.project;
          return (
            <li key={e.slug}>
              <Link href={themaHref(e.slug)} className="group flex items-center gap-3 px-3 py-2.5 transition-colors hover:bg-accent">
                <k.Icon className="h-4 w-4 shrink-0" style={{ color: KIND_COLOR[e.kind] ?? KIND_COLOR.projekt }} aria-hidden />
                <span className="min-w-0 flex-1 truncate text-sm font-medium text-foreground">{e.name}</span>
                <span className="shrink-0 font-mono text-[11px] tabular-nums text-muted-foreground" title="Beschlüsse in zwölf Monaten">{e.n_recent}</span>
                <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" aria-hidden />
              </Link>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function StadtTafel({ daten, orte, meine, byName, onOrt, onHoverOrt, themen, wahl }: {
  daten: ReturnType<typeof useUebersicht>["data"] & object;
  orte: NonNullable<ReturnType<typeof useUebersicht>["data"]>["districts"];
  meine: { name: string; place_id: string }[];
  byName: Map<string, { place_id: string; count: number }>;
  onOrt: (placeId: string) => void;
  onHoverOrt: (name: string | null) => void;
  /** Die Themen-Liste, wenn die Ebene an ist — sonst bleibt der Block weg. */
  themen?: Entity[];
  /** Das Ergebnis je Bezirk, wenn die Wahl-Ebene an ist. */
  wahl?: Wahlkarte;
}) {
  // Ab `ultra` zwei Spalten (die Tafel ist dann 840 px breit): links, was
  // zum Einstieg gehört, rechts die Listen. Darunter bleibt es EINE Spalte in
  // derselben Reihenfolge — die beiden Gruppen stapeln einfach.
  return (
    <div className="flex flex-col gap-5 p-5 ultra:grid ultra:grid-cols-2 ultra:items-start">
      <div className="flex flex-col gap-5">
      <section className={cn("hh-tafel relative z-30 rounded-2xl border border-border bg-background p-4 text-foreground", STAFFEL)} style={staffelStil(0)} aria-labelledby="viertel-stadt-titel">
        <Stadtzahl data={daten} orte={orte} kompakt />
        <div className="mt-4 border-t border-border pt-4">
          <h2 className="font-display text-base font-bold leading-snug">Und vor deiner Haustür?</h2>
          <MeineKnoepfe meine={meine} byName={byName} ortHref={(id) => karteHref(id)} />
          {meine.length === 0 && <p className="mt-1 text-hinweis text-muted-foreground">
            Such deine Straße oder tippe auf ein Viertel — mit „Zu meinen Vierteln“ steht es auf deiner Startseite.
          </p>}
          <OrtSuche className="mt-3" onWaehlen={onOrt} />
          <StandortKnopf className="mt-2" onGefunden={(name) => {
            const o = byName.get(name);
            if (o) onOrt(o.place_id);
            else toast.error("Dieser Ort liegt außerhalb der 31 Ortsbereiche.");
          }} />
        </div>
      </section>
      {/* Mit der Wahl-Ebene gehört die Legende nach oben — sonst erklärt die
          Karte ihre Farben erst unter den Vorhaben. */}
      {wahl && <WahlStadtTafel daten={wahl} className={STAFFEL} style={staffelStil(1)} />}
      <div className={STAFFEL} style={staffelStil(1)}>
        <Highlights data={daten} ortHref={karteHref} kompakt />
      </div>
      </div>
      <div className="flex flex-col gap-5">
      {themen && <div className={STAFFEL} style={staffelStil(2)}><ThemenAktiv themen={themen} /></div>}
      <div className={STAFFEL} style={staffelStil(2)}>
        <Rangliste orte={orte} ortHref={karteHref} spalten="grid-cols-1" onHover={onHoverOrt} />
      </div>
      </div>
    </div>
  );
}

/** Die Tafel-Spalte auf der Viertel-Stufe — die Karten und die Liste von
 *  `/viertel`, in der Reihenfolge, die dort gilt. */
function ViertelTafel({ data, place, z, wahl, nebenan }: {
  data: NonNullable<ReturnType<typeof useTafel>["data"]>;
  place: { id: string; name: string };
  z: ReturnType<typeof useTafelZustand>;
  /** Die Wahlbezirke dieses Ortsbereichs, wenn die Wahl-Ebene an ist. */
  wahl?: React.ReactNode;
  /** Ab `ultra`: was statt der rechten Spalte steht (Vorhaben, Wahlbezirk).
   *  Die Liste links bleibt dabei stehen — man springt von Pin zu Pin, ohne
   *  jedes Mal zurück zu müssen. */
  nebenan?: React.ReactNode;
}) {
  // „Pläne, die dein Viertel betreffen“ steht hinter dem Schalter der Pläne-Seiten.
  const plaene = featureAktiv(useAppConfig().data, "plaene");
  // Ab `ultra` zwei Spalten: links Kopf, Stand und die Vorhaben-Liste (sie
  // gehört zu den Pins der Karte), rechts Termine, Sperrungen, Beteiligung,
  // Geld, Presse. Darunter lösen sich die Spalten auf (`contents`), und
  // `order` stellt die bisherige Reihenfolge her: die Liste NACH Termine,
  // Sperrungen und Beteiligung.
  return (
    <div className="flex flex-col gap-4 p-5 ultra:grid ultra:grid-cols-2 ultra:items-start ultra:gap-5">
      <div className="contents ultra:flex ultra:flex-col ultra:gap-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wider text-primary">Mein Viertel</p>
          <h1 className="mt-0.5 font-display text-2xl font-bold text-foreground">{place.name}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {z.vorhaben.length === 0
              ? (data.updated_at ? "Noch kein Vorhaben aus den Beschlüssen der letzten zwei Jahre." : "Die Tafel ist noch nicht gerechnet.")
              : `${z.vorhaben.length} Vorhaben aus den Beschlüssen der letzten zwei Jahre` +
                (datenstand(data) ? ` · ${datenstand(data)}` : "")}
          </p>
          <ViertelMerken name={place.name} className="mt-3" />
        </div>
        {/* Die Tafel liegt hinter der Anmeldung — eine öffentliche Ansicht
            gibt es nicht. Der Hinweis reist mit dem Link, damit niemand
            überrascht auf der Anmeldeseite steht. */}
        <ShareButton path={karteHref(place.id)} title={`Mein Viertel: ${place.name} — Ratslotse`}
          hinweis={`Was sich in ${place.name} tut — zum Öffnen braucht man ein kostenloses Ratslotse-Konto.`} />
      </div>

      {wahl}

      {z.vorhaben.length > 0 && <StandChips zaehler={z.zaehler} stufe={z.stufe} onStufe={(s) => { z.setStufe(s); z.setAktiv(null); }} />}

      <div className="order-1 flex flex-col gap-4">
      {z.vorhaben.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-xl border-2 border-dashed border-border px-4 py-8 text-center">
          <Mascot pose="search" decorative className="h-16 w-16" />
          <p className="max-w-md text-sm text-muted-foreground">
            {data.updated_at
              ? `Für ${place.name} hat der Rat in den letzten zwei Jahren nichts beschlossen, was sich als Vorhaben zeigen ließe. Nebenan ist mehr los:`
              : `Die Tafel für ${place.name} ist noch nicht gerechnet — der nächste Lauf füllt sie. Nebenan:`}
          </p>
          <Nachbarn nachbarn={data.neighbours} ortHref={karteHref} />
        </div>
      ) : (
        <VorhabenListe sichtbar={z.sichtbar} aktiv={z.aktiv} schwebt={z.schwebt} onAktiv={z.setAktiv} onSchwebt={z.setSchwebt} className={STAFFEL} style={staffelStil(2)} />
      )}
      </div>
      </div>

      <div className="contents ultra:flex ultra:flex-col ultra:gap-4">
      {nebenan ?? <>
      <DemnaechstKarte items={data.upcoming} className={STAFFEL} style={staffelStil(1)} />
      <SperrungenKarte items={data.closures} className={STAFFEL} style={staffelStil(1)} />
      <BeteiligungKarte items={data.participations} className={STAFFEL} style={staffelStil(2)} />
      <div className="order-2 flex flex-col gap-4">
      <InvestitionenKarte items={data.investments} />
      {plaene && (data.plans || data.renewal_areas) && <PlaeneKarte items={data.plans ?? []} renewal={data.renewal_areas ?? []} className={STAFFEL} style={staffelStil(3)} />}
      <PresseBlock items={data.press} className={STAFFEL} style={staffelStil(3)} />

      {z.vorhaben.length > 0 && data.neighbours.length > 0 && (
        <div className="border-t border-border pt-4">
          <p className="mb-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">Nebenan</p>
          <Nachbarn nachbarn={data.neighbours} ortHref={karteHref} />
        </div>
      )}
      <p className="text-xs leading-relaxed text-muted-foreground">{QUELLEN_HINWEIS}</p>
      </div>
      </>}
      </div>
    </div>
  );
}
