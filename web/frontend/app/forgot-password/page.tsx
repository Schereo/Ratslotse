"use client";

import { useState } from "react";
import Link from "next/link";
import { api, ApiError } from "@/lib/api";
import { Button, Input } from "@/components/ui";
import { AuthShell } from "@/components/auth-shell";
import { useEarlyInput } from "@/lib/use-early-input";
import { cn } from "@/lib/utils";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const ready = useEarlyInput({ email: setEmail });
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api.post("/auth/forgot-password", { email });
      setSent(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Etwas ist schiefgelaufen.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Passwort vergessen?" pose="confused">
        {sent ? (
          <>
            <p className="mt-3 text-sm text-muted-foreground">
              Falls ein Konto mit dieser Adresse existiert, haben wir dir eine E-Mail mit einem Link zum
              Zurücksetzen geschickt. Der Link ist 1 Stunde gültig.
            </p>
            <p className="mt-6 text-center text-sm">
              <Link href="/login" className="font-medium text-primary hover:underline">Zurück zur Anmeldung</Link>
            </p>
          </>
        ) : (
          <>
            <p className="mt-3 text-sm text-muted-foreground">
              Gib deine E-Mail-Adresse ein — wir schicken dir einen Link zum Zurücksetzen deines Passworts.
            </p>
            <form onSubmit={onSubmit} className="mt-6 space-y-4">
              <div>
                <label htmlFor="email" className="mb-1 block text-sm font-medium text-foreground">E-Mail</label>
                {/* Kein autoFocus — dieselbe Lehre wie auf Anmelden und
                    Registrieren: Das statische HTML trägt das Attribut, der
                    Browser setzt es schon beim Parsen, und die Tastatur klappt
                    auf, bevor die Seite überhaupt steht. */}
                <Input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
              </div>
              {error && <p className="text-sm text-destructive">{error}</p>}
              <Button type="submit" disabled={busy || !ready} className={cn("w-full", !ready && "disabled:opacity-100")}>
                {busy ? "Senden…" : "Link senden"}
              </Button>
            </form>
            <p className="mt-6 text-center text-sm text-muted-foreground">
              <Link href="/login" className="hover:text-foreground hover:underline">Zurück zur Anmeldung</Link>
            </p>
          </>
        )}
    </AuthShell>
  );
}
