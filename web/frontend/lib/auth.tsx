"use client";

import { createContext, useContext, useEffect, useRef, useState, ReactNode, useCallback } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { AppleCredential } from "./apple";
import { api, ApiError, setUnauthorizedHandler } from "./api";
import { dropEarlyData } from "./early-data";
import { kontoDatenRaeumen } from "./konto-raeumen";
import type { PasskeyLoginOptions } from "./passkey";
import { rememberPasskeyHere, rememberPasswordLogin } from "./passkey-device";
import { setBadgeKonto } from "./badge-ereignis";
import { User } from "./types";
import { setEventAccount } from "./ui-events";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  /** `/auth/me` kam nicht an (Netz, 5xx, Deploy) — NICHT „abgemeldet".
   *  Die Hülle zeigt dann „antwortet gerade nicht" statt der Anmeldung. */
  authFehler: boolean;
  login: (email: string, password: string) => Promise<void>;
  /** Einen Anmeldelink aus einer Mail einlösen (`lib/zugangslink.ts`). */
  loginPerLink: (token: string) => Promise<void>;
  register: (email: string, password: string, displayName: string) => Promise<void>;
  loginWithApple: (cred: AppleCredential) => Promise<User>;
  /** Mit Passkey anmelden bzw. registrieren (`lib/passkey.ts`). Dieselbe
   *  Abfrage schließt, wo möglich, gleich die Notizen auf. */
  loginWithPasskey: (opts?: PasskeyLoginOptions) => Promise<User>;
  registerWithPasskey: (email: string, displayName: string) => Promise<User>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [authFehler, setAuthFehler] = useState(false);
  // Every answer that settles who is signed in — sign-in, sign-out, a 401 —
  // also ends an earlier failure; otherwise badge events (below) keep waiting.
  // What the page asked for in advance (lib/early-data.ts) belongs to whoever it
  // was loaded for, an account or a guest. Only the first `/auth/me` is about
  // them; every other answer may be about someone else.
  const kontoSteht = useCallback((u: User | null, ersteAntwort = false) => {
    if (!ersteAntwort) dropEarlyData();
    setEventAccount(!!u);
    setUser(u);
    setAuthFehler(false);
  }, []);

  const gefragt = useRef(false);
  const refresh = useCallback(async () => {
    const ersteAntwort = !gefragt.current;
    gefragt.current = true;
    try {
      const u = await api.get<User>("/auth/me");
      kontoSteht(u, ersteAntwort);
    } catch (e) {
      // Nur ein 401 heißt „nicht angemeldet". Bis 10/2026 landete auch jeder
      // 5xx und jedes Funkloch beim ersten Laden auf der Anmeldung — bei
      // jedem Deploy also alle, die gerade eine Seite öffneten.
      if (e instanceof ApiError && e.status === 401) {
        kontoSteht(null, ersteAntwort);
      } else {
        // Ein schon geladenes Konto bleibt stehen.
        setAuthFehler(true);
      }
    }
  }, [kontoSteht]);

  // Einmal je Seitenaufruf, auch wenn der Effekt doppelt läuft (StrictMode in
  // der Entwicklung): Der erste Abruf nimmt die Antwort, die schon seit dem
  // <head> unterwegs ist (lib/early-auth.ts) — ein zweiter ginge neu ans Netz.
  const ersterAbruf = useRef<Promise<void> | null>(null);
  useEffect(() => {
    ersterAbruf.current ??= refresh();
    void ersterAbruf.current.then(() => setLoading(false));
  }, [refresh]);

  // Abzeichen gehören zu einem Konto (lib/badge-ereignis.ts). Ein Fehler beim
  // ersten Abruf lässt die Frage offen — dann warten die Ereignisse weiter.
  useEffect(() => {
    if (!loading && !authFehler) setBadgeKonto(!!user);
  }, [loading, authFehler, user]);

  const queryClient = useQueryClient();

  // Clear state when any API call reports the session expired. Mit dem Konto
  // geht auch, was es zwischengespeichert hat (F8/F17) — nur der gerettete
  // Entwurf bleibt, er soll nach der Anmeldung zurückkommen.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      kontoSteht(null);
      queryClient.clear();
      kontoDatenRaeumen({ mitEntwurf: false });
    });
    return () => setUnauthorizedHandler(null);
  }, [queryClient, kontoSteht]);

  const login = async (email: string, password: string) => {
    const u = await api.post<User>("/auth/login", { email, password });
    rememberPasswordLogin(true);
    kontoSteht(u);
  };

  const loginPerLink = async (token: string) => {
    const u = await api.post<User>("/auth/magic", { token });
    kontoSteht(u);
  };

  const register = async (email: string, password: string, displayName: string) => {
    // Der Name ist Pflicht (Backend weist einen leeren ab) — deshalb kein
    // `|| null` mehr, das die Prüfung nur zum Server verschöbe.
    const u = await api.post<User>("/auth/register", { email, password, display_name: displayName.trim() });
    kontoSteht(u);
  };

  const loginWithApple = async (cred: AppleCredential) => {
    // RL-1002: Backend verifiziert das Token gegen Apples JWKS und meldet an
    // (bzw. verknüpft/erstellt das Konto).
    const u = await api.post<User>("/auth/apple", {
      identity_token: cred.identityToken,
      given_name: cred.givenName,
      family_name: cred.familyName,
    });
    kontoSteht(u);
    // Zurückgegeben, damit der Knopf sofort sehen kann, ob Apple einen Namen
    // mitgeliefert hat — `user` aus dem Context steht erst im nächsten Rendern.
    return u;
  };

  const loginWithPasskey = async (opts?: PasskeyLoginOptions) => {
    const { mitPasskeyAnmelden, notizenMitPasskey, passkeyFehlerMelden } = await import("./passkey");
    let antwort: Awaited<ReturnType<typeof mitPasskeyAnmelden>>;
    try {
      antwort = await mitPasskeyAnmelden(opts);
    } catch (err) {
      // The passkey was removed from the account: e-mail first again.
      if (err instanceof ApiError && err.status === 401) rememberPasskeyHere(false);
      throw err;
    }
    const { user: u, treffer } = antwort;
    rememberPasskeyHere(true);
    kontoSteht(u);
    // Die Notizen hängen an der Anmeldung, nicht umgekehrt: Scheitert das,
    // ist man trotzdem angemeldet, und das Schloss fragt später selbst. Was
    // der Browser dabei ablehnt, landet still im Fehlerprotokoll.
    void notizenMitPasskey(u.id, treffer).catch((e) => passkeyFehlerMelden(e, "Notizen nach der Anmeldung"));
    return u;
  };

  const registerWithPasskey = async (email: string, displayName: string) => {
    const { mitPasskeyRegistrieren, notizenMitPasskey, passkeyFehlerMelden } = await import("./passkey");
    const { user: u, treffer } = await mitPasskeyRegistrieren(email, displayName.trim());
    rememberPasskeyHere(true);
    kontoSteht(u);
    void notizenMitPasskey(u.id, treffer).catch((e) => passkeyFehlerMelden(e, "Notizen nach der Registrierung"));
    return u;
  };

  const logout = async () => {
    await api.post("/auth/logout");
    rememberPasswordLogin(false);
    kontoSteht(null);
    // Was das Konto im Tab hinterlassen hat, gehört nicht der nächsten
    // Person an diesem Gerät (zweite Sicherheitsprüfung, F8/F17).
    queryClient.clear();
    kontoDatenRaeumen({ mitEntwurf: true });
  };

  return (
    <AuthContext.Provider value={{ user, loading, authFehler, login, loginPerLink, register, loginWithApple, loginWithPasskey, registerWithPasskey, logout, refresh }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
