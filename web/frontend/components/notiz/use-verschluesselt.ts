"use client";

/* Laden und Zwischenspeichern eines verschlüsselten Dokuments (Notiz oder
   Mitschrieb): 0,8 s Ruhe nach dem Tippen, dann verschlüsselt hinaus; ein
   leeres Dokument wird gelöscht; ein Stand von einem anderen Gerät führt zur
   Frage statt zum stillen Überschreiben.

   Leaving the page saves as well (23.12.2026). Until then the unmount only
   cleared the timer: whoever typed and went on to the next item within 1.5 s
   lost the sentence without a word. The text is encrypted right after every
   keystroke and kept ready, because WebCrypto is asynchronous and a page that
   is being closed does not wait for it — a request, once started with
   `keepalive`, it does let finish.

   Until the server confirms it, the same ciphertext also lies on the device
   (`lib/note-pending.ts`): an expired session, a deploy or a closed browser
   while offline used to take the last sentence along. Opening the note again
   brings it back — silently if nobody wrote in between, else as a question.

   Gespeichert wird immer nur EINMAL zur selben Zeit, und die Version kommt
   aus dem Moment des Absendens (`versionRef`), nicht aus dem des Tippens.
   Bis 23.11.2026 nahm der Zeitgeber die Version mit, die beim Tippen galt:
   Lief da noch ein Speichern, schickte das nächste die Version von davor,
   bekam 409 — und Tim las mitten im Schreiben „Auf einem anderen Gerät
   wurde diese Notiz inzwischen geändert“, darunter den eigenen Text. */

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api";
import { dropPending, parsePending, pendingEra, pendingKeys, rawPending, tabId, writePending } from "@/lib/note-pending";
import { deleteDoc, encryptDoc, loadDoc, saveDoc, type Loaded, type NoteArt, type NoteBlob, type TargetKind } from "@/lib/notizen";
import * as krypto from "@/lib/notiz-krypto";
import { toast } from "@/components/ui/sonner";
import type { Offen } from "@/components/notiz/notiz-schloss";

/** `speichert` gilt ab dem ersten Tastendruck, nicht erst ab dem Absenden:
 *  „gespeichert" steht nur da, wenn der Server genau diesen Text hat. Bis
 *  28.12.2026 blieb beim Tippen die alte Uhrzeit stehen, und man musste sie
 *  mit der Uhr vergleichen. */
export type Stand = "lädt" | "ladefehler" | "bereit" | "speichert" | "gespeichert" | "fehler" | "zulang" | "konflikt" | "neuerschluessel";

/** Ruhe nach dem letzten Tastendruck. */
const RUHE_MS = 800;
/** So lange nach einem gescheiterten Speichern der nächste Versuch. */
const NOCHMAL_MS = 8_000;
/** Ein zweites Fenster, das gerade tippt, sichert alle paar Augenblicke —
 *  dessen Text holt dieses hier nicht zu sich. */
const FREMDES_FENSTER_MS = 20_000;

/** Der Text auf diesem Gerät, den der Server noch nicht bestätigt hat.
 *  `base`: die Fassung, auf der er beruht. */
interface Entwurf extends NoteBlob {
  base: number; keyVersion: number; at: number;
  /** The tab was closed or put in the background with this text: nobody is
   *  typing there, so the next one need not wait (`FREMDES_FENSTER_MS`).
   *  Whoever reopened the page right away used to miss the last sentence
   *  for up to 20 s (found 29.12.2026). */
  left?: boolean;
}

/** Saves that outlive their field, per target: whoever comes back to an item
 *  right away waits for them instead of loading the state from before. */
const unterwegs = new Map<string, Promise<void>>();

export function useVerschluesselt<T>({ owner, dk, keyVersion }: Offen, kind: TargetKind, key: string, art: NoteArt,
  leer: T, istLeer: (d: T) => boolean, title?: string) {
  const [doc, setDoc] = useState<T>(leer);
  const [stand, setStand] = useState<Stand>("lädt");
  const [version, setVersion] = useState(0);
  const [um, setUm] = useState<string | null>(null);
  const [konflikt, setKonflikt] = useState<Loaded<T> | null>(null);
  const [unlesbar, setUnlesbar] = useState(false);
  const zuletzt = useRef<string>(JSON.stringify(leer));
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const geladen = useRef(false);
  /** Die Version, auf der das NÄCHSTE Speichern aufsetzt. */
  const versionRef = useRef(0);
  /** Das laufende Speichern — das nächste wartet darauf. */
  const kette = useRef<Promise<void>>(Promise.resolve());
  /** Was dieses Feld seit der letzten Bestätigung abgeschickt hat: Liegt
   *  genau das beim Server, ist es kein fremder Stand (eine Antwort ging
   *  verloren). Älteres zählt nicht mehr — kürzt ein anderes Gerät auf einen
   *  früheren Text zurück, ist das dessen Fassung. */
  const eigene = useRef(new Set<string>());
  /** Der Text von jetzt — auch für den Moment, in dem das Feld verschwindet. */
  const aktuell = useRef<T>(leer);
  /** Derselbe Text, schon verschlüsselt. */
  const bereitliegend = useRef<{ roh: string; blob: NoteBlob } | null>(null);
  const [anlauf, setAnlauf] = useState(0);
  const ziel = `${kind}|${key}|${art}`;
  // Je Fenster ein Platz: Speichert das zweite Fenster, räumt es nur seinen
  // eigenen Entwurf — der dieses Fensters wartet vielleicht noch auf Netz.
  const entwuerfe = `note:${owner}:${ziel}:`;
  const entwurfKey = entwuerfe + tabId();
  /** Woher der zurückgeholte Text kam (auch ein Fenster, das es nicht mehr gibt). */
  const herkunft = useRef<{ k: string; raw: string } | null>(null);
  const era = useRef(pendingEra());
  /** Gerade ist etwas unterwegs — oder das letzte Speichern scheiterte, ohne
   *  dass klar ist, ob es ankam. Dann kann beim Server ein anderer Text liegen
   *  als `zuletzt`. */
  const laeuft = useRef(false);
  const ungewiss = useRef(false);
  /** Ein Löschen ging hinaus, dessen Antwort nie kam. Ist die Notiz dann weg,
   *  waren wir das selbst. */
  const loeschen = useRef(false);
  /** Steht genau das beim Server? */
  const sauber = (roh: string) => roh === zuletzt.current && !laeuft.current && !ungewiss.current;

  const setzeVersion = (v: number) => { versionRef.current = v; setVersion(v); };

  const entwurfAblegen = (blob: NoteBlob) => writePending(entwurfKey,
    // Encrypting takes a moment: the tab may be gone from view by now.
    { ...blob, base: versionRef.current, keyVersion, at: Date.now(),
      ...(document.visibilityState === "hidden" ? { left: true } : {}) } satisfies Entwurf, era.current);
  /** The tab goes away or into the background: whoever opens the note next may take the text over at once. */
  const entwurfFreigeben = () => {
    const e = parsePending<Entwurf>(rawPending(entwurfKey));
    if (e && !e.left) writePending(entwurfKey, { ...e, left: true } satisfies Entwurf, era.current);
  };
  const entwurfWeg = () => {
    dropPending(entwurfKey);
    if (herkunft.current) dropPending(herkunft.current.k, herkunft.current.raw);
    herkunft.current = null;
  };
  const entwurfLesen = async (): Promise<{ doc: T; base: number } | null> => {
    const da = pendingKeys(entwuerfe).flatMap((k) => {
      const raw = rawPending(k);
      const e = parsePending<Entwurf>(raw);
      return raw && e && (k === entwurfKey || e.left || Date.now() - e.at >= FREMDES_FENSTER_MS) ? [{ k, raw, e }] : [];
    }).sort((a, b) => Number(b.k === entwurfKey) - Number(a.k === entwurfKey) || b.e.at - a.e.at);
    for (const { k, raw, e } of da) {
      // Unter einem neueren Schlüssel geschrieben: nicht unserer zum Wegräumen.
      if (e.keyVersion > keyVersion) continue;
      const d = e.keyVersion === keyVersion
        ? await krypto.decryptNote<T>(dk, krypto.aad(kind, key, art), e.iv, e.ciphertext) : null;
      if (d != null) { herkunft.current = { k, raw }; return { doc: d, base: e.base }; }
      dropPending(k, raw);
    }
    return null;
  };

  useEffect(() => {
    let weg = false;
    geladen.current = false;
    era.current = pendingEra();
    setStand("lädt");
    void (unterwegs.get(ziel) ?? Promise.resolve()).then(() => loadDoc<T>(dk, kind, key, art, title)).then(async (n) => {
      const entwurf = await entwurfLesen();
      if (weg) return;
      const server = n?.doc ?? leer;
      const stehtSchon = !entwurf || JSON.stringify(entwurf.doc) === JSON.stringify(server);
      if (entwurf && stehtSchon) entwurfWeg();
      const d = stehtSchon ? server : entwurf.doc;
      aktuell.current = d;
      setDoc(d);
      zuletzt.current = JSON.stringify(server);
      ungewiss.current = false;
      loeschen.current = false;
      eigene.current = new Set();
      setUm(n?.updatedAt ?? null);
      setUnlesbar(n != null && !n.lesbar);
      geladen.current = true;
      if (!stehtSchon && entwurf.base !== (n?.version ?? 0)) {
        // Inzwischen kam von woanders eine neuere Fassung: fragen. Die Basis
        // bleibt die alte, damit auch das nächste Laden noch fragt.
        setzeVersion(entwurf.base);
        setKonflikt(n);
        setStand("konflikt");
        return;
      }
      setzeVersion(n?.version ?? 0);
      setKonflikt(null);
      // Ein zurückgeholter Text geht von selbst hinaus (Zeitgeber unten).
      setStand("bereit");
    }).catch(() => { if (!weg) setStand("ladefehler"); });
    return () => { weg = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dk, kind, key, art, anlauf]);

  /** `basis`: nur beim „Meine behalten“ vorgegeben, sonst der Stand von jetzt. */
  const einmal = useCallback(async (wert: T, erzwingen: boolean, basis?: number) => {
    const roh = JSON.stringify(wert);
    if (!erzwingen && sauber(roh)) {
      // Wieder der gespeicherte Text: Dann ist auch nichts mehr gescheitert.
      setStand((s) => (s === "fehler" || s === "zulang" || s === "speichert" ? "bereit" : s));
      return;
    }
    const b = basis ?? versionRef.current;
    setStand("speichert");
    laeuft.current = true;
    try {
      const fertig = bereitliegend.current?.roh === roh ? bereitliegend.current.blob : undefined;
      const senden = (auf: number) => {
        if (!istLeer(wert)) return saveDoc<T>(dk, keyVersion, kind, key, art, wert, auf, fertig, title);
        // Nie etwas abgeschickt: Dann liegt auch nichts zum Löschen da.
        if (auf === 0 && eigene.current.size === 0) return Promise.resolve({ ok: true, version: 0, updatedAt: null } as const);
        loeschen.current = true;
        return deleteDoc<T>(dk, keyVersion, kind, key, art, auf, title);
      };
      if (!istLeer(wert)) eigene.current.add(roh);
      let r = await senden(b);
      if (!r.ok && r.conflict?.doc != null && eigene.current.has(JSON.stringify(r.conflict.doc))) {
        // Der Stand beim Server ist unser eigener: darauf aufsetzen, nicht fragen.
        r = await senden(r.conflict.version);
      } else if (!r.ok && !r.neuerSchluessel && !r.conflict && loeschen.current) {
        r = await senden(0);
      }
      loeschen.current = false;
      laeuft.current = false;
      ungewiss.current = false;
      if (r.ok) {
        zuletzt.current = roh;
        eigene.current.clear();
        setzeVersion(r.version);
        setUm(r.updatedAt);
        const offen = bereitliegend.current;
        const allesDa = JSON.stringify(aktuell.current) === roh;
        // Inzwischen weitergeschrieben: Der Zeitgeber schickt den Rest gleich nach.
        setStand(allesDa ? "gespeichert" : "speichert");
        if (allesDa) entwurfWeg();
        else if (offen && offen.roh !== roh) entwurfAblegen(offen.blob);
      } else if (r.neuerSchluessel) {
        setStand("neuerschluessel");
      } else {
        setKonflikt(r.conflict);
        setStand("konflikt");
      }
    } catch (e) {
      laeuft.current = false;
      const zulang = e instanceof ApiError && (e.status === 413 || e.status === 422);
      // Signed out while writing: the editor closes at once. What was typed lies
      // encrypted on this device and goes out after the next sign-in — say so,
      // in place of the general message (lib/api.ts, same id).
      if (e instanceof ApiError && e.status === 401 && rawPending(entwurfKey)) {
        toast.info("Sitzung abgelaufen — dein Text ist gesichert.", { id: "sitzung-abgelaufen" });
      }
      ungewiss.current ||= !zulang;
      setStand(zulang ? "zulang" : "fehler");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dk, keyVersion, kind, key, art, istLeer, title]);

  /** Hinten anstellen: Wer während eines Speicherns kommt, wartet und setzt
   *  dann auf dessen Version auf. Doppelte Anläufe (Zeitgeber und Verlassen
   *  des Felds) fallen am Vergleich mit `zuletzt` weg. */
  const speichern = useCallback((wert: T, erzwingen = false, basis?: number): Promise<void> => {
    const dran = kette.current.then(() => einmal(wert, erzwingen, basis));
    const lauf = dran.catch(() => {});
    kette.current = lauf;
    unterwegs.set(ziel, lauf);
    void lauf.then(() => { if (unterwegs.get(ziel) === lauf) unterwegs.delete(ziel); });
    return dran;
  }, [einmal, ziel]);

  const standRef = useRef(stand);
  useEffect(() => { standRef.current = stand; }, [stand]);

  useEffect(() => {
    aktuell.current = doc;
    if (!geladen.current) return;
    const roh = JSON.stringify(doc);
    if (sauber(roh)) {
      // Getippt und wieder zurückgenommen: Der Entwurf von eben gilt nicht
      // mehr — beim nächsten Öffnen überschriebe er sonst die Notiz.
      bereitliegend.current = null;
      entwurfWeg();
      setStand((s) => (s === "speichert" ? "bereit" : s));
    } else {
      setStand((s) => (s === "bereit" || s === "gespeichert" ? "speichert" : s));
      void encryptDoc(dk, kind, key, art, doc).then((blob) => {
        if (JSON.stringify(aktuell.current) !== roh || sauber(roh)) return;
        bereitliegend.current = { roh, blob };
        entwurfAblegen(blob);
      });
    }
    if (stand === "konflikt" || stand === "neuerschluessel") return;
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => { void speichern(doc); }, RUHE_MS);
    return () => { if (timer.current) clearTimeout(timer.current); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doc]);

  // Beim Weggehen sofort: Feld verschwindet (nächster Punkt, Reiter,
  // Sperren), Tab in den Hintergrund, Seite geschlossen oder neu geladen.
  useEffect(() => {
    const sichern = () => {
      if (!geladen.current || standRef.current === "konflikt" || standRef.current === "neuerschluessel") return;
      if (!sauber(JSON.stringify(aktuell.current))) void speichern(aktuell.current);
    };
    const weg = () => { sichern(); entwurfFreigeben(); };
    const versteckt = () => { if (document.visibilityState === "hidden") weg(); };
    window.addEventListener("pagehide", weg);
    document.addEventListener("visibilitychange", versteckt);
    return () => {
      window.removeEventListener("pagehide", weg);
      document.removeEventListener("visibilitychange", versteckt);
      sichern();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [speichern]);

  // Kein Netz im Sitzungssaal: von selbst nochmal, auch ohne weiteren Tastendruck.
  useEffect(() => {
    if (stand !== "fehler") return;
    const nochmal = () => { void speichern(aktuell.current); };
    const t = setTimeout(nochmal, NOCHMAL_MS);
    window.addEventListener("online", nochmal);
    return () => { clearTimeout(t); window.removeEventListener("online", nochmal); };
  }, [stand, speichern]);

  return {
    doc, setDoc, stand, version, um, unlesbar, konflikt,
    /** Schreiben geht erst, wenn der gespeicherte Stand da ist — sonst
     *  ersetzte der erste Satz eine Notiz, die nur nicht geladen war. */
    zu: stand === "lädt" || stand === "ladefehler",
    nochmalLaden: () => setAnlauf((n) => n + 1),
    jetztSpeichern: () => {
      if (timer.current) clearTimeout(timer.current);
      // Solange die Frage offen ist, entscheidet die Antwort — nicht das
      // Verlassen des Felds auf dem Weg zum Knopf.
      if (stand === "konflikt" || stand === "neuerschluessel" || !geladen.current) return Promise.resolve();
      return speichern(doc);
    },
    uebernehmen: () => {
      const d = konflikt?.doc ?? leer;
      aktuell.current = d;
      setDoc(d);
      zuletzt.current = JSON.stringify(d);
      eigene.current.clear();
      setzeVersion(konflikt?.version ?? 0);
      setUm(konflikt?.updatedAt ?? null);
      setKonflikt(null);
      setStand("bereit");
      entwurfWeg();
    },
    behalten: () => {
      const basis = konflikt?.version ?? 0;
      setKonflikt(null);
      setStand("bereit");
      void speichern(doc, true, basis);
    },
  };
}

/** Wann zuletzt gespeichert wurde: heute nur die Uhrzeit, sonst mit Datum. */
function wann(um: string): string {
  const d = new Date(um.endsWith("Z") ? um : `${um}Z`);
  const heute = new Date();
  const uhr = `${d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })} Uhr`;
  if (d.toDateString() === heute.toDateString()) return uhr;
  const tag = d.toLocaleDateString("de-DE", { day: "numeric", month: "long",
    ...(d.getFullYear() === heute.getFullYear() ? {} : { year: "numeric" }) });
  return `${tag}, ${uhr}`;
}

/** Was unter dem Feld steht, und in welchem Ton (`Speicherstand`). */
export function statusZeile(stand: Stand, version: number, um: string | null):
  { art: "laeuft" | "gut" | "warnung" | "still"; text: string; zeit?: string } | null {
  if (stand === "speichert") return { art: "laeuft", text: "Speichert …" };
  // Auch gleich nach dem Öffnen: Was dasteht, ist der Stand vom Server.
  if ((stand === "gespeichert" || stand === "bereit") && version) {
    return { art: "gut", text: "Aktuelle Version gespeichert", zeit: um ? wann(um) : undefined };
  }
  if (stand === "gespeichert") return { art: "still", text: "Gelöscht" };
  if (stand === "fehler") return { art: "warnung", text: "Noch nicht gespeichert, wird gleich nochmal versucht." };
  if (stand === "neuerschluessel") return { art: "warnung", text: "Nicht gespeichert: Deine Notizen wurden auf einem anderen Gerät neu eingerichtet. Kopier dir den Text und lade die Seite neu." };
  if (stand === "zulang") return { art: "warnung", text: "Nicht gespeichert: Der Text ist zu lang." };
  return null;
}
