"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/lib/auth";
import { PasskeyFehler } from "@/lib/notiz-passkey";
import { kontoPasskeyHinzufuegen, notizenMitPasskey, passkeyFehlerMelden, type KontoPasskeys } from "@/lib/passkey";
import { rememberPasskeyHere } from "@/lib/passkey-device";
import { toast } from "@/components/ui";
import { passkeyMeldung } from "@/components/passkey-knopf";

export const PASSKEYS_KEY = ["konto-passkeys"];

/** Create a passkey for the signed-in account, from the account page and from
 *  the question on „Heute“. Where the browser can, it opens the notes too. */
export function useAddPasskey({ message, onDone }: { message: string; onDone?: () => void }) {
  const { user } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { liste, treffer } = await kontoPasskeyHinzufuegen();
      if (user) {
        // The list came before the notes took the passkey. Without a second
        // look it lacks „auch für Notizen“, and so does the question on removal.
        void notizenMitPasskey(user.id, treffer)
          .then(() => qc.invalidateQueries({ queryKey: PASSKEYS_KEY }))
          .catch((e) => passkeyFehlerMelden(e, "Notizen nach neuem Passkey"));
      }
      return liste;
    },
    onSuccess: (liste) => {
      rememberPasskeyHere(true);
      qc.setQueryData<KontoPasskeys>(PASSKEYS_KEY, liste);
      toast.success(message);
      onDone?.();
    },
    onError: (err) => {
      // The device has one already: from now on the sign-in page starts with it.
      if (err instanceof PasskeyFehler && err.art === "schon-da") rememberPasskeyHere(true);
      const m = passkeyMeldung(err);
      if (m) toast.error(m);
    },
  });
}
