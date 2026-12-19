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
 * **Automated browsers are not counted** (since 12/2026). A browser driven by
 * a program says so itself (`navigator.webdriver`); such a visit is no reader.
 * On 16. and 19.12.2026 visits of exactly one page with no referrer jumped
 * from about 20 to 86 and 154 a day and made the guest count look like
 * interest. What does not identify itself stays in the count — the admin
 * overview shows visits of one page with no referrer as a share of their
 * own, which is why the second page of a tab is reported once, together with
 * how the tab started (`entry`: `direct` or `other`, kept in the tab marker).
 *
 * Der Server prüft den Pfad zusätzlich gegen eine Positivliste
 * (`kern/seitenaufrufe.py`); alles Unbekannte fällt in eine Sammelzeile.
 *
 * **Per account, signed in only (second call below).** The area of the page
 * since 11/2026, and since 12/2026 (Tim's decision, 19.12.2026) the kind of
 * mail someone came through — `von` again, this time with the cookie. Someone
 * who follows a mail link signed out and signs in afterwards in the same tab
 * is counted then: the value waits in `sessionStorage` and is gone with the
 * tab. The privacy policy names both.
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

type Einstieg = { entry: "direct" | "other"; angemeldet: boolean };

/** Where this page view stands in its tab: the first one, the second
 *  (different) page, or anything later.
 *
 *  The marker holds how the tab started — `d`/`o` for direct or other, `1`/`0`
 *  for signed in, then the first path — until the second page is reported;
 *  after that it is just "2". A marker written before 12/2026 ("1") counts as
 *  reported. Only the yes/no values ever leave the browser. */
function standImTab(pfad: string, angemeldet: boolean, direkt: boolean):
    { erster: boolean; einstieg?: Einstieg; zweite?: Einstieg } {
  try {
    const marke = window.sessionStorage.getItem(TAB_MARKE);
    if (!marke) {
      window.sessionStorage.setItem(TAB_MARKE, `${direkt ? "d" : "o"}${angemeldet ? 1 : 0}|${pfad}`);
      return { erster: true, einstieg: { entry: direkt ? "direct" : "other", angemeldet } };
    }
    const m = /^([do])([01])\|(.*)$/.exec(marke);
    if (m && m[3] !== pfad) {
      window.sessionStorage.setItem(TAB_MARKE, "2");
      return { erster: false, zweite: { entry: m[1] === "d" ? "direct" : "other", angemeldet: m[2] === "1" } };
    }
    return { erster: false };
  } catch {
    // Privates Fenster, blockierter Speicher: dann zählt der Aufruf, aber
    // nicht als Besuch. Lieber eine Zahl zu wenig als ein geworfener Fehler.
    return { erster: false };
  }
}

/** Merkt sich, ob die Mail-Herkunft dieses Aufrufs schon gemeldet wurde.
 *  Ein `?von=` bleibt beim Weiterklicken in der Adresszeile nicht stehen,
 *  aber Next rendert dieselbe Seite mehrfach — ohne diese Marke zählte ein
 *  Mail-Besuch zwei- oder dreimal. */
let letztesVon: string | null = null;

/** A mail arrival seen while signed out, waiting for a sign-in in this tab. */
const VON_OFFEN = "ratslotse.mail-von";

function merkeVon(von: string): void {
  try {
    window.sessionStorage.setItem(VON_OFFEN, von);
  } catch {
    /* private window: the arrival stays anonymous */
  }
}

/** The waiting arrival, taken out — it is reported once. */
function nimmVon(): string | undefined {
  try {
    const von = window.sessionStorage.getItem(VON_OFFEN);
    if (von) window.sessionStorage.removeItem(VON_OFFEN);
    return von || undefined;
  } catch {
    return undefined;
  }
}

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
    // A browser driven by a program is no visit — see the note at the top.
    if (typeof navigator !== "undefined" && navigator.webdriver) return;
    if (pfad === letzterPfad) return;
    letzterPfad = pfad;
    const mailHerkunft = von && von !== letztesVon ? von.slice(0, 40) : undefined;
    if (von) letztesVon = von;
    const her = herkunft();
    const { erster, einstieg, zweite } = standImTab(pfad, angemeldet, !her.ref_host && !her.utm && !von);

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
        ...(erster ? her : {}),
        ...(einstieg ? { entry: einstieg.entry } : {}),
        ...(zweite ? { second: true, entry: zweite.entry, entry_logged_in: zweite.angemeldet } : {}),
      }),
    });
    // Angemeldet zusätzlich den BEREICH fürs Konto (seit 11/2026, Tims
    // Entscheidung): Der Aufruf oben bleibt anonym, dieser trägt bewusst das
    // Cookie. Der Server macht aus dem Pfad nur „Fragen", „Karte" usw.
    // (`kern/activity_areas.py`), Unbekanntes zählt er gar nicht.
    if (angemeldet) {
      // Arrived through a mail on this page, or earlier in this tab while
      // signed out. Either way the waiting value is used up.
      const kontoVon = mailHerkunft ?? nimmVon();
      if (mailHerkunft) nimmVon();
      sendAndForget(apiUrl("/activity/page"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        keepalive: true,
        body: JSON.stringify({ route: pfad.slice(0, 200), ...(kontoVon ? { von: kontoVon } : {}) }),
      });
    } else if (mailHerkunft) {
      merkeVon(mailHerkunft);
    }
  } catch {
    /* dito */
  }
}
