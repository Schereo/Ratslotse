"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useWeiterSuffix, zielNachAnmeldung } from "@/lib/public-routes";
import { useAuth } from "@/lib/auth";
import { Button, Input, PasswordInput } from "@/components/ui";
import { AuthShell } from "@/components/auth-shell";
import { MitgebrachteFrage, useMitgebrachteFrage } from "@/components/landing/carried-question";
import { AppleSignInButton } from "@/components/apple-sign-in-button";
import { useEarlyInput } from "@/lib/use-early-input";
import { cn } from "@/lib/utils";
import {
  OderTrenner, PasskeyHinweis, PasskeyKnopf, passkeyMeldung, usePasskeySignupPlace, type PasskeyNote,
} from "@/components/passkey-knopf";

export default function RegisterPage() {
  const { register, registerWithPasskey } = useAuth();
  const passkeyPlace = usePasskeySignupPlace();
  const [passkeyBusy, setPasskeyBusy] = useState(false);
  const [passkeyNote, setPasskeyNote] = useState<PasskeyNote | null>(null);
  const router = useRouter();
  const weiter = useWeiterSuffix();
  const frage = useMitgebrachteFrage();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const ready = useEarlyInput({ "display-name": setDisplayName, email: setEmail, password: setPassword });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setPasskeyNote(null);
    if (!displayName.trim()) {
      setError("Bitte trage deinen Namen ein.");
      return;
    }
    if (password.length < 8) {
      setError("Das Passwort muss mindestens 8 Zeichen lang sein.");
      return;
    }
    setBusy(true);
    try {
      await register(email, password, displayName.trim());
      // Von einem geteilten Beschluss aus registriert? Dann dorthin zurück.
      router.replace(zielNachAnmeldung());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registrierung fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  };

  // Name und Adresse braucht auch der Passkey-Weg — die Adresse für die
  // Benachrichtigungen. Das Passwortfeld zählt hier nicht mit, deshalb ein
  // eigener Knopf statt des Formular-Absendens.
  const mitPasskeyRegistrieren = async (e: React.MouseEvent<HTMLButtonElement>) => {
    setError("");
    setPasskeyNote(null);
    const form = e.currentTarget.closest("form");
    const felder = form ? [form.querySelector<HTMLInputElement>("#display-name"), form.querySelector<HTMLInputElement>("#email")] : [];
    for (const f of felder) if (f && !f.reportValidity()) return;
    if (!displayName.trim()) {
      setPasskeyNote({ text: "Bitte trage deinen Namen ein." });
      return;
    }
    setPasskeyBusy(true);
    try {
      await registerWithPasskey(email, displayName.trim());
      router.replace(zielNachAnmeldung());
    } catch (err) {
      const text = passkeyMeldung(err);
      setPasskeyNote(text ? { text } : { muted: true, text: "Abgebrochen. Versuch es noch einmal oder nimm ein Passwort." });
    } finally {
      setPasskeyBusy(false);
    }
  };

  const passkeyKnopf = passkeyPlace && (
    <div>
      <PasskeyKnopf label="Mit Passkey registrieren" variant={passkeyPlace === "first" ? "signal" : "secondary"}
        busy={passkeyBusy} onClick={mitPasskeyRegistrieren} />
      {passkeyNote ? <PasskeyHinweis note={passkeyNote} />
        : <p className="mt-2 text-center text-xs text-muted-foreground">Face ID, Touch ID oder Gerätesperre statt Passwort</p>}
    </div>
  );

  return (
    <AuthShell title="Leinen los!" pose="celebrate" breit>
        <p className="mt-3 text-sm text-muted-foreground">
          Erstelle dein kostenloses Konto — Lotti lotst dich danach durch die ersten Schritte.
        </p>
        <MitgebrachteFrage frage={frage} />
        <div className="mt-5">
          {/* RL-1001: Apple steht immer an erster Stelle (nur in der App sichtbar). */}
          <AppleSignInButton label="Mit Apple registrieren" />
        </div>
        <form onSubmit={onSubmit} className="space-y-4">
          {/* Zwei Spalten, sobald die Karte breit ist (ab lg): Auf dem iPad quer
              ist Höhe die knappe Größe, Breite die üppige — Name und E-Mail
              nebeneinander sparen eine ganze Feldzeile. Schmal bleibt es
              einspaltig, dort wäre nebeneinander unbedienbar. */}
          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              {/* Pflicht seit 09/2026 (Tims Entscheidung): Die Ansprache in Mails
                  und auf „Heute" fiel sonst still auf „Moin!" zurück, und im
                  Admin-Panel war ein Konto nur eine Adresse. Wer über Apple
                  kommt, liefert oft keinen Namen mit — den fragt der
                  Namens-Riegel gleich nach der Anmeldung nach
                  (components/apple-sign-in-button.tsx). */}
              <label htmlFor="display-name" className="mb-1 block text-sm font-medium text-foreground">
                Anzeigename
              </label>
              {/* Kein autoFocus — dieselbe Lehre wie auf der Anmeldung: Das
                  statische HTML trägt das Attribut, iOS klappt die Tastatur schon
                  beim Parsen auf und scrollt das Feld über sie. Dabei wanderte die
                  ganze Karte nach oben und Lotti über ihrer Kante in die Dynamic
                  Island (Tims Befund 14.08.). Ohne Autofokus bleibt der Screen
                  stehen, wie er gebaut ist. */}
              <Input id="display-name" className="h-11" value={displayName} onChange={(e) => setDisplayName(e.target.value)} required maxLength={60} autoComplete="name" placeholder="Dein Vorname genügt" />
            </div>
            <div>
              <label htmlFor="email" className="mb-1 block text-sm font-medium text-foreground">E-Mail</label>
              <Input id="email" type="email" className="h-11" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
            </div>
          </div>
          {/* Der empfohlene Weg (Tim 11.11.2026), wo das Gerät den Passkey
              selbst aufbewahrt. Darunter, abgesetzt, das Passwort. */}
          {passkeyPlace === "first" && (
            <>
              {passkeyKnopf}
              <OderTrenner text="oder mit Passwort" />
            </>
          )}
          <div>
            {/* Die Längenregel steht neben dem Label statt darunter: dieselbe
                Auskunft, eine Zeile weniger Karte — und sie ist dort zu lesen,
                bevor jemand tippt, nicht erst danach. */}
            <div className="mb-1 flex items-baseline justify-between gap-2">
              <label htmlFor="password" className="block text-sm font-medium text-foreground">Passwort</label>
              <span id="password-note" className="text-xs text-muted-foreground">Mindestens 8 Zeichen</span>
            </div>
            <PasswordInput id="password" aria-describedby="password-note" className="h-11" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="new-password" />
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
          {/* RL-1001: Registrieren ist DIE Signal-Handlung dieses Screens. */}
          <Button type="submit" variant={passkeyPlace === "first" ? "secondary" : "signal"} disabled={busy || !ready} className={cn("h-11 w-full", !ready && "disabled:opacity-100")}>
            {busy ? "Erstellen…" : "Konto erstellen"}
          </Button>
          {passkeyPlace === "second" && (
            <>
              <OderTrenner text="oder" />
              {passkeyKnopf}
            </>
          )}
          {/* RL-F01: DSGVO-Transparenz direkt an der Handlung (App-Review-relevant). */}
          <p className="text-center text-xs leading-relaxed text-muted-foreground">
            Mit der Registrierung akzeptierst du unsere{" "}
            <Link href="/datenschutz" className="underline hover:text-foreground">Datenschutzerklärung</Link>.
            Danach bestätigst du kurz deine E-Mail-Adresse.
          </p>
        </form>
        <p className="mt-4 text-center text-sm text-muted-foreground">
          Schon registriert?{" "}
          <Link href={`/login${weiter}`} className="font-medium textlink">
            Anmelden
          </Link>
        </p>
        {/* Hier endete bis 15.08. der Bürgerprojekt-Hinweis mit den
            Pflicht-Links. Beides steht jetzt unter der Karte auf dem
            Hintergrund (siehe AuthShell) — das ist der Platz, der auf dem
            iPad quer gefehlt hat. */}
    </AuthShell>
  );
}
