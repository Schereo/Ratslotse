/**
 * Anmeldelinks aus Mails (`kern/zugangslink.py`): `?ml=<token>` an einem
 * Link der Release-Ankündigung.
 *
 * Wer nicht angemeldet ist, räumt das Token sofort aus der Adresszeile,
 * prüft es unverbindlich per `POST /api/auth/magic/preview` und zeigt einen
 * Bestätigungsdialog mit Namen und maskierter Adresse des Zielkontos. Erst
 * der Klick auf „Anmelden“ löst das Token über `POST /api/auth/magic` ein —
 * kein automatischer Aufruf beim Laden (Schutz vor Login-CSRF / Konto-
 * Fixierung sowie vor Mail-Scannern). Gilt das Token nicht mehr, bleibt der
 * normale Weg über das Anmeldeformular zum selben Ziel.
 */
import { useEffect } from "react";
import { sicheresZiel } from "./public-routes";
import { vertrag, type ApiAntwort } from "./vertrag";

export const ZUGANG_PARAM = "ml";

export type MagicLinkVorschau = ApiAntwort<"/auth/magic/preview", "post">;

/** Aus einem Rücksprungziel das Token und das Ziel ohne Token. */
export function zugangAus(weiter: string | null | undefined): { token: string; ziel: string } | null {
  const ziel = sicheresZiel(weiter);
  if (!ziel) return null;
  const url = new URL(ziel, "https://ratslotse.invalid");
  const token = url.searchParams.get(ZUGANG_PARAM);
  if (!token || token.length < 20 || token.length > 800) return null;
  url.searchParams.delete(ZUGANG_PARAM);
  return { token, ziel: `${url.pathname}${url.search}${url.hash}` };
}

/**
 * Sucht auf `/login` nach einem Anmeldelink — entweder im `weiter=`-Ziel
 * (`/login?weiter=/karte%3Fml%3D…`) oder direkt in der Adresse (`/login?ml=…`).
 * Liefert neben Token und Ziel auch die gesäuberte `/login`-Adresse ohne Token.
 */
export function zugangAusLoginSuche(
  search: string,
): { token: string; ziel: string; sauberLoginUrl: string } | null {
  const params = new URLSearchParams(search);
  const ausWeiter = zugangAus(params.get("weiter"));
  if (ausWeiter) {
    params.delete(ZUGANG_PARAM);
    if (ausWeiter.ziel === "/dashboard") {
      params.delete("weiter");
    } else {
      params.set("weiter", ausWeiter.ziel);
    }
    const qs = params.toString();
    return {
      token: ausWeiter.token,
      ziel: ausWeiter.ziel,
      sauberLoginUrl: qs ? `/login?${qs}` : "/login",
    };
  }
  const direkt = params.get(ZUGANG_PARAM);
  if (!direkt || direkt.length < 20 || direkt.length > 800) return null;
  params.delete(ZUGANG_PARAM);
  const ziel = sicheresZiel(params.get("weiter")) ?? "/dashboard";
  const qs = params.toString();
  return {
    token: direkt,
    ziel,
    sauberLoginUrl: qs ? `/login?${qs}` : "/login",
  };
}

/** Prüft das Token beim Server ohne Sitzung anzulegen (für die Bestätigung). */
export function pruefeZugangslink(token: string): Promise<MagicLinkVorschau> {
  return vertrag.post("/auth/magic/preview", { token });
}

/** Eine Adresse ohne das Token — für die Adresszeile und für `weiter=`. */
export function ohneZugang(pfadMitQuery: string): string {
  const url = new URL(pfadMitQuery, "https://ratslotse.invalid");
  if (!url.searchParams.has(ZUGANG_PARAM)) return pfadMitQuery;
  url.searchParams.delete(ZUGANG_PARAM);
  return `${url.pathname}${url.search}${url.hash}`;
}

/** Wer schon angemeldet ist und einen Link aus der Mail öffnet, braucht das
 *  Token nicht — es verschwindet still aus der Adresszeile (und damit aus
 *  Lesezeichen, geteilten Links und dem Verlauf), ohne das Konto zu wechseln. */
export function useZugangAusAdresseRaeumen(angemeldet: boolean): void {
  useEffect(() => {
    if (!angemeldet) return;
    const jetzt = `${window.location.pathname}${window.location.search}${window.location.hash}`;
    const sauber = ohneZugang(jetzt);
    if (sauber !== jetzt) window.history.replaceState(window.history.state, "", sauber);
  }, [angemeldet]);
}
