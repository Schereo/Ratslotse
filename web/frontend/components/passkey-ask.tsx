"use client";

/**
 * „Nächstes Mal ohne Passwort?“, asked on „Heute“ after signing in with one.
 *
 * Everybody who had an account before passkeys came would otherwise have to
 * find the card in the account settings. The moment after typing a password is
 * the one where the offer explains itself.
 *
 * Only on a device that can keep the passkey itself, only in the tab that just
 * signed in, and never again on this device after „Nein“. No dialog
 * (DESIGNSPRACHE § 8): the same quiet line as the question about e-mails
 * (`components/meldungen-nachfrage.tsx`).
 */

import { useEffect, useRef, useState } from "react";
import {
  declinePasskey, deviceKeepsPasskeys, passkeyDeclined, passkeyUsedHere, rememberPasswordLogin, signedInWithPassword,
} from "@/lib/passkey-device";
import { reportUiEvent } from "@/lib/ui-events";
import { useAddPasskey } from "@/lib/use-add-passkey";
import { Button } from "@/components/ui";
import { Mascot } from "@/components/mascot";
import { usePasskeyAnmeldung } from "@/components/passkey-knopf";

export function PasskeyAsk() {
  const offered = usePasskeyAnmeldung();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!offered || !signedInWithPassword() || passkeyDeclined() || passkeyUsedHere()) return;
    let gone = false;
    void deviceKeepsPasskeys().then((keeps) => { if (!gone) setOpen(keeps); });
    return () => { gone = true; };
  }, [offered]);

  // Shown means seen: behind another hint the line waits in the pill of
  // `HinweisSlot`, and counting it there would spoil the share that says yes.
  const line = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!open || !line.current) return;
    const seen = new IntersectionObserver((entries) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      reportUiEvent("passkey_ask_shown");
      seen.disconnect();
    });
    seen.observe(line.current);
    return () => seen.disconnect();
  }, [open]);

  const close = () => { rememberPasswordLogin(false); setOpen(false); };
  const add = useAddPasskey({
    message: "Passkey angelegt. Damit meldest du dich ab jetzt an.",
    onDone: () => { reportUiEvent("passkey_ask_yes"); close(); },
  });

  if (!open) return null;

  return (
    <section ref={line} aria-label="Passkey anlegen"
      className="flex flex-col gap-3 rounded-2xl border border-primary/20 bg-primary/5 p-3 sm:flex-row sm:items-center sm:px-4">
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <Mascot pose="wave" decorative className="h-10 w-10 shrink-0 sm:h-12 sm:w-12" />
        <div className="min-w-0">
          <p className="text-sm font-medium leading-snug text-foreground">Nächstes Mal ohne Passwort anmelden?</p>
          <p className="mt-0.5 text-meta text-muted-foreground">Mit einem Passkey: Face ID, Touch ID oder Gerätesperre</p>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-4">
        <Button size="sm" className="flex-1 sm:flex-none" disabled={add.isPending} onClick={() => add.mutate()}>
          {add.isPending ? "Wartet auf den Passkey …" : "Passkey anlegen"}
        </Button>
        <button type="button" disabled={add.isPending}
          onClick={() => { reportUiEvent("passkey_ask_no"); declinePasskey(); close(); }}
          className="py-1 text-sm text-muted-foreground transition-colors hover:text-foreground disabled:opacity-50">
          Nein
        </button>
      </div>
    </section>
  );
}
