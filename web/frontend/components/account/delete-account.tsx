"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation } from "@tanstack/react-query";
import { useConfirmation } from "@/components/account/use-confirmation";
import { passkeyMeldung } from "@/components/passkey-knopf";
import { Button, Card, ConfirmDialog, Label, PasswordInput, toast } from "@/components/ui";
import { abmeldenMerken } from "@/lib/abmelden";
import { api, ApiError } from "@/lib/api";
import { appleIdentityToken } from "@/lib/apple";
import { useAuth } from "@/lib/auth";
import { passkeyBestaetigung } from "@/lib/passkey";

/** Die Gefahrenzone steht quer unter beiden Spalten — sie gehört zu keiner von
 *  beiden und soll auch nicht zwischen zwei harmlose Karten geraten. Ihr
 *  Inhalt legt sich bei Platz nebeneinander: Text und Formular gehören
 *  zusammen gelesen, deshalb kein `justify-between` (das riss auf breiten
 *  Monitoren 350 px dazwischen auf), und oben ausgerichtet, damit das Feld
 *  unabhängig vom Umbruch auf Höhe der Überschrift liegt (Tim, 19.08.). */
export function DeleteAccountCard() {
  const { logout } = useAuth();
  const router = useRouter();
  const { hasPassword, applePossible, byPasskey } = useConfirmation();
  const [asking, setAsking] = useState(false);
  const [password, setPassword] = useState("");

  const remove = useMutation({
    // Löschung verlangt eine frische Bestätigung — eine offene Session allein
    // (fremder Zugriff aufs Gerät) darf das Konto nicht zerstören können.
    mutationFn: async () => {
      if (hasPassword) return api.del("/account", { current_password: password });
      if (byPasskey) return api.del("/account", { passkey: await passkeyBestaetigung() });
      const token = await appleIdentityToken();
      if (!token) throw new ApiError(400, "Apple-Bestätigung abgebrochen.");
      return api.del("/account", { apple_identity_token: token });
    },
    onSuccess: async () => {
      toast.success("Dein Konto wurde gelöscht.");
      abmeldenMerken();
      await logout();
      router.replace("/");
    },
    onError: (err) => {
      const m = passkeyMeldung(err);
      if (m) toast.error(err instanceof ApiError ? err.message : m || "Konto konnte nicht gelöscht werden.");
    },
  });

  return (
    <div className="@container/loeschen">
      <Card className="border-destructive/30 p-6">
        <div className="@3xl/loeschen:flex @3xl/loeschen:items-start @3xl/loeschen:gap-8">
          <div className="@3xl/loeschen:max-w-xl">
            <h2 className="font-semibold text-destructive">Konto löschen</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Löscht dein Konto und alle zugehörigen Daten (Themen, Treffer, Abos) unwiderruflich.
              {!hasPassword && (byPasskey
                ? " Zur Bestätigung fragt dein Passkey einmal nach."
                : " Zur Bestätigung meldest du dich einmal frisch mit Apple an.")}
            </p>
          </div>
          <div className="mt-4 flex flex-wrap items-end gap-3 @3xl/loeschen:mt-0 @3xl/loeschen:shrink-0">
            {hasPassword ? (
              <div className="w-full max-w-xs space-y-1.5 @3xl/loeschen:w-64">
                <Label htmlFor="delete-password">Aktuelles Passwort</Label>
                <PasswordInput
                  id="delete-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                />
              </div>
            ) : !applePossible && !byPasskey ? (
              <p className="text-sm text-muted-foreground @3xl/loeschen:max-w-xs">
                Die Apple-Bestätigung funktioniert nur in der App — oder richte dir unter
                „Anmeldung“ zuerst ein Passwort ein.
              </p>
            ) : null}
            <Button
              variant="danger"
              onClick={() => setAsking(true)}
              disabled={(hasPassword ? !password : !(applePossible || byPasskey)) || remove.isPending}
            >
              {remove.isPending ? "Lösche…" : hasPassword ? "Konto löschen"
                : byPasskey ? "Mit Passkey bestätigen & löschen" : "Mit Apple bestätigen & löschen"}
            </Button>
          </div>
        </div>
      </Card>
      <ConfirmDialog
        open={asking}
        onOpenChange={setAsking}
        title="Konto endgültig löschen?"
        description="Diese Aktion kann nicht rückgängig gemacht werden. Dein Konto und alle zugehörigen Daten (Themen, Treffer, Abos) werden dauerhaft gelöscht."
        confirmLabel="Endgültig löschen"
        variant="danger"
        onConfirm={() => remove.mutate()}
      />
    </div>
  );
}
