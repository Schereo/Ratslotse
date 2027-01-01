"use client";

/* „Mit Passkey anmelden“ (seit 11/2026, Schalter `passkey-anmeldung`). Steht
   bei der Registrierung VOR dem Passwort (Tim wollte, dass die Seite zu
   Passkey oder Apple lenkt) und bei der Anmeldung dort, wo er auf diesem
   Gerät schon benutzt wurde; sonst darunter, denn wer noch keinen hat, landet
   sonst in einem leeren Dialog. Die Adresse bleibt trotzdem Pflicht, sonst
   gäbe es keine Benachrichtigungen. Dieselbe Abfrage schließt, wo der
   Browser es kann, auch die Notizen auf (`lib/passkey.ts`). */

import { useEffect, useState } from "react";
import { KeyRound } from "lucide-react";
import { useFeature } from "@/lib/features";
import { passkeyAnmeldungMoeglich, passkeyFehlerMelden, passkeyFehlerText } from "@/lib/passkey";
import { deviceKeepsPasskeys, isInAppBrowser, passkeyUsedHere } from "@/lib/passkey-device";
import { Button } from "@/components/ui";
import { cn } from "@/lib/utils";

/** Ist der Passkey-Weg hier anzubieten? Erst nach dem Mount gefragt, damit
 *  Server- und Browser-HTML übereinstimmen. */
export function usePasskeyAnmeldung(): boolean {
  const an = useFeature("passkey-anmeldung");
  const [moeglich, setMoeglich] = useState(false);
  useEffect(() => setMoeglich(passkeyAnmeldungMoeglich() && !isInAppBrowser(navigator.userAgent)), []);
  return an && moeglich;
}

/** Where the passkey stands on the page: `first` before the password, `second`
 *  below it, `null` not at all (or not known yet). */
export type PasskeyPlace = "first" | "second" | null;

/** Signing in: first where a passkey was used on this device before. */
export function usePasskeyLoginPlace(): PasskeyPlace {
  const offered = usePasskeyAnmeldung();
  const [known, setKnown] = useState(false);
  useEffect(() => setKnown(passkeyUsedHere()), []);
  return !offered ? null : known ? "first" : "second";
}

/** Signing up: first where the device itself can keep the passkey. */
export function usePasskeySignupPlace(): PasskeyPlace {
  const offered = usePasskeyAnmeldung();
  const [keeps, setKeeps] = useState<boolean | null>(null);
  useEffect(() => { void deviceKeepsPasskeys().then(setKeeps); }, []);
  return !offered || keeps === null ? null : keeps ? "first" : "second";
}

/** What happened to the passkey, right below its button. `muted`: nothing
 *  went wrong, but silence after a cancelled dialog leaves people puzzled. */
export interface PasskeyNote { text: string; muted?: boolean }

export function PasskeyHinweis({ note }: { note: PasskeyNote | null }) {
  if (!note) return null;
  return (
    <p role="status" className={cn("mt-2 text-sm leading-relaxed", note.muted ? "text-muted-foreground" : "text-destructive")}>
      {note.text}
    </p>
  );
}

/** Die Meldung zu einem Fehlschlag — oder `null`, wenn niemand eine braucht
 *  (selbst abgebrochen). */
export function passkeyMeldung(err: unknown): string | null {
  passkeyFehlerMelden(err);
  return passkeyFehlerText(err);
}

export function PasskeyKnopf({ label, onClick, busy, variant = "primary" }: {
  label: string; onClick: (e: React.MouseEvent<HTMLButtonElement>) => void; busy: boolean; variant?: "primary" | "secondary" | "signal";
}) {
  return (
    <Button type="button" variant={variant} disabled={busy} onClick={onClick} className="h-11 w-full gap-2">
      <KeyRound className="h-4 w-4" aria-hidden />
      {busy ? "Wartet auf den Passkey …" : label}
    </Button>
  );
}

/** Die Linie zwischen dem empfohlenen Weg und E-Mail/Passwort. */
export function OderTrenner({ text }: { text: string }) {
  return (
    <div className="my-5 flex items-center gap-3 text-xs text-muted-foreground" role="separator">
      <span className="h-px flex-1 bg-border" />
      {text}
      <span className="h-px flex-1 bg-border" />
    </div>
  );
}
