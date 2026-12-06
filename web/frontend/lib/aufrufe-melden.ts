"use client";

/**
 * Seitenaufrufe an den EIGENEN Endpunkt melden — anonym und aggregiert.
 *
 * **Warum überhaupt.** Die Nutzung ohne Anmeldung war vollständig unbeobachtet:
 * kein Zugriffslog auf dem Reverse-Proxy, keine Analytik im Frontend. Wer die
 * Startseite ansah oder einem geteilten Beschluss-Link folgte, hinterließ keine
 * Spur. „Viele neue Besucher" ließ sich damit weder bestätigen noch
 * widerlegen.
 *
 * **Warum selbst gebaut und kein fertiges Werkzeug.** Dieselbe Begründung wie
 * bei {@link file://./fehler-melden.ts}: Plausible & Co. sind ein weiterer
 * Empfänger für Daten aus fremden Browsern. Diese Fassung schickt an dieselbe
 * Domäne, aus der die Seite kommt, und landet in einer Tabelle, die nur
 * Summen kennt.
 *
 * **Was gemeldet wird:** der Pfad OHNE Query, der Client, ob jemand angemeldet
 * ist, und ob dies der erste Aufruf in diesem Tab war. Beim ERSTEN Aufruf
 * eines Tabs zusätzlich, woher er kam (seit 12/2026): der Host des Referrers
 * — nie sein Pfad — und der Wert von `utm_source`. Der Server bildet beides
 * auf eine Kategorie ab („Google", „ChatGPT", „direkt", `kern/traffic.py`)
 * und speichert nur die; Host und Wert verwirft er.
 *
 * **Was NICHT gemeldet wird**, und das ist der Punkt:
 *
 * * **Keine Query.** `?id=8525` verriete, welchen Beschluss jemand liest,
 *   `?q=…` wäre eine Suchanfrage. Der Pfad allein ist stumpf. Die einzige
 *   Ausnahme ist `von` — der Anlass der E-Mail, aus der jemand kam. Er ist
 *   für alle Empfänger*innen derselben Mail gleich und deshalb kein
 *   Erkennungsmerkmal; genau daran unterscheidet er sich von den üblichen
 *   Klick-Zählern, die je Empfänger*in eine eigene Umleitung bauen.
 * * **Kein Cookie.** Der Versand geht ausdrücklich OHNE `credentials`. Der
 *   Server löst für diese Meldung kein Konto auf — ob jemand angemeldet ist,
 *   sagt das Feld `logged_in`, und mehr als dieses Ja/Nein wird nicht daraus.
 * * **Kein voller Referrer, kein User-Agent, keine Verweildauer.** Vom
 *   Referrer geht nur der Host mit, und nur beim Einstieg; sein Pfad könnte
 *   eine Suchanfrage oder ein Postfach verraten. Der User-Agent ist ein guter
 *   Teil eines Fingerabdrucks.
 * * **Keine Wiedererkennung.** Die Tab-Marke liegt im `sessionStorage` und
 *   verschwindet mit dem Tab; sie ist ein Ja/Nein, keine Kennung — sie wird
 *   nie mitgeschickt.
 *
 * Der Server prüft den Pfad zusätzlich gegen eine Positivliste
 * (`kern/seitenaufrufe.py`); alles Unbekannte fällt in eine Sammelzeile.
 *
 * **Er darf nie stören.** Jeder Schritt ist abgesichert, der Versand ist
 * `keepalive` und blockiert nichts, ein Fehler wird verschluckt.
 */
import { apiUrl } from "./api";
import { sendAndForget } from "./send-and-forget";

/** Marke für „in diesem Tab war ich schon". Nur lokal, nie im Versand. */
const TAB_MARKE = "ratslotse.aufruf-gesehen";

/** Denselben Pfad nicht zweimal hintereinander melden: Next rendert bei
 *  Query-Wechseln neu, und ein Filterklick ist kein neuer Seitenaufruf. */
let letzterPfad: string | null = null;

function ersterImTab(): boolean {
  try {
    if (window.sessionStorage.getItem(TAB_MARKE)) return false;
    window.sessionStorage.setItem(TAB_MARKE, "1");
    return true;
  } catch {
    // Privates Fenster, blockierter Speicher: dann zählt der Aufruf, aber
    // nicht als Besuch. Lieber eine Zahl zu wenig als ein geworfener Fehler.
    return false;
  }
}

/** Merkt sich, ob die Mail-Herkunft dieses Aufrufs schon gemeldet wurde.
 *  Ein `?von=` bleibt beim Weiterklicken in der Adresszeile nicht stehen,
 *  aber Next rendert dieselbe Seite mehrfach — ohne diese Marke zählte ein
 *  Mail-Besuch zwei- oder dreimal. */
let letztesVon: string | null = null;

/** Woher dieser Tab kam — nur beim ersten Aufruf, nur Host und utm-Wert. */
function herkunft(): { ref_host?: string; utm?: string } {
  try {
    const out: { ref_host?: string; utm?: string } = {};
    if (document.referrer) {
      const host = new URL(document.referrer).hostname;
      if (host) out.ref_host = host.slice(0, 100);
    }
    const utm = new URLSearchParams(window.location.search).get("utm_source");
    if (utm) out.utm = utm.slice(0, 60);
    return out;
  } catch {
    return {};
  }
}

/** Einen Seitenaufruf melden. Wirft nie. */
export function meldeAufruf(pfad: string, angemeldet: boolean, client = "web",
                            von = ""): void {
  try {
    if (typeof window === "undefined") return;
    if (pfad === letzterPfad) return;
    letzterPfad = pfad;
    const mailHerkunft = von && von !== letztesVon ? von.slice(0, 40) : undefined;
    if (von) letztesVon = von;
    const erster = ersterImTab();

    sendAndForget(apiUrl("/page-views"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      // KEIN `credentials: "include"` — die Zählung braucht kein Konto, und
      // ohne Cookie kann der Server sie keinem zuordnen, selbst wenn er wollte.
      keepalive: true,
      body: JSON.stringify({
        route: pfad.slice(0, 200),
        client,
        first: erster,
        logged_in: angemeldet,
        ...(mailHerkunft ? { von: mailHerkunft } : {}),
        ...(erster ? herkunft() : {}),
      }),
    });
    // Angemeldet zusätzlich den BEREICH fürs Konto (seit 11/2026, Tims
    // Entscheidung): Der Aufruf oben bleibt anonym, dieser trägt bewusst das
    // Cookie. Der Server macht aus dem Pfad nur „Fragen", „Karte" usw.
    // (`kern/activity_areas.py`), Unbekanntes zählt er gar nicht.
    if (angemeldet) {
      sendAndForget(apiUrl("/activity/page"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        keepalive: true,
        body: JSON.stringify({ route: pfad.slice(0, 200) }),
      });
    }
  } catch {
    /* dito */
  }
}
