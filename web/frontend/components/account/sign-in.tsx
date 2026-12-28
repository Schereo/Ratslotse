"use client";

import { useRef, useState, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { SettingRow } from "@/components/account/setting-row";
import { useConfirmation } from "@/components/account/use-confirmation";
import { Aufklapp } from "@/components/aufklapp";
import { CodeEingabe } from "@/components/code-eingabe";
import { passkeyMeldung } from "@/components/passkey-knopf";
import { Button, Card, Input, Label, PasswordInput, toast } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { appleIdentityToken } from "@/lib/apple";
import { useAuth } from "@/lib/auth";
import { passkeyBestaetigung } from "@/lib/passkey";
import type { User } from "@/lib/types";

/** „Zugangsdaten“: je Zeile der Stand und daneben „Ändern“. Die Formulare
 *  klappen erst dort auf — bis 12/2026 standen fünf leere Felder offen da,
 *  auch für alle, die nur nachsehen wollten. */
export function SignInCard() {
  const { user } = useAuth();
  return (
    <Card className="p-6">
      <h2 className="font-semibold text-foreground">Zugangsdaten</h2>
      <div className="mt-4 divide-y divide-border [&>*]:py-4 [&>*:first-child]:pt-0 [&>*:last-child]:pb-0">
        <EmailRow />
        <PasswordRow />
        {/* RL-1002: sichtbarer Hinweis, dass dieses Konto mit Apple verknüpft ist. */}
        {user?.apple_linked && <SettingRow title="Apple" hint="Mit deinem Konto verknüpft" />}
      </div>
    </Card>
  );
}

/** A row whose button opens the form below it and closes it again. `form` gets
 *  the way to close, for after it has saved. */
function EditRow({ title, hint, action, form }: {
  title: string;
  hint?: ReactNode;
  /** What the button does, in full — it only shows "Ändern". */
  action: string;
  form: (close: () => void) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const close = () => { setOpen(false); button.current?.focus(); };
  return (
    <div onKeyDown={(e) => { if (open && e.key === "Escape") close(); }}>
      <SettingRow title={title} hint={hint}>
        <Button
          ref={button} variant="secondary" size="sm" aria-expanded={open}
          aria-label={open ? `${action} abbrechen` : action} onClick={() => setOpen(!open)}
        >
          {open ? "Abbrechen" : "Ändern"}
        </Button>
      </SettingRow>
      {/* The fold clips what stands out of it: the padding leaves room for focus rings. */}
      <Aufklapp offen={open} className="-mx-1">
        <div className="px-1 pb-1 pt-4">{form(close)}</div>
      </Aufklapp>
    </div>
  );
}

/**
 * „E-Mail-Adresse" — Anzeige, Wechsel, schwebende Bestätigung.
 *
 * Der Wechsel ist zweistufig: Passwort jetzt, Bestätigungslink an die neue
 * Adresse. Solange er schwebt, zeigt die Zeile KEIN Formular mehr, sondern den
 * Stand samt Ausweg — sonst stünden zwei widersprüchliche Angebote
 * nebeneinander („ändern" und „wird gerade geändert").
 */
function EmailRow() {
  const { user } = useAuth();
  const { hasPassword, applePossible, byPasskey } = useConfirmation();
  if (user?.pending_email) return <PendingEmail address={user.pending_email} />;
  if (!hasPassword && !applePossible && !byPasskey) {
    /* Apple-Konto ohne eigenes Passwort, im Browser: Hier gibt es keine
       Möglichkeit, sich frisch auszuweisen. */
    return (
      <SettingRow title="E-Mail-Adresse" hint={<>
        {user?.email}<br />Zum Ändern brauchst du zuerst ein Passwort.
      </>} />
    );
  }
  return (
    <EditRow title="E-Mail-Adresse" hint={user?.email} action="E-Mail-Adresse ändern"
      form={(close) => <EmailForm onDone={close} />} />
  );
}

function EmailForm({ onDone }: { onDone: () => void }) {
  const { refresh } = useAuth();
  const { hasPassword, byPasskey } = useConfirmation();
  const [address, setAddress] = useState("");
  const [password, setPassword] = useState("");

  const change = useMutation({
    mutationFn: async () => {
      const new_email = address.trim();
      if (hasPassword) return api.post<User>("/account/change-email", { new_email, current_password: password });
      if (byPasskey) return api.post<User>("/account/change-email", { new_email, passkey: await passkeyBestaetigung() });
      const token = await appleIdentityToken();
      if (!token) throw new ApiError(400, "Apple-Bestätigung abgebrochen.");
      return api.post<User>("/account/change-email", { new_email, apple_identity_token: token });
    },
    onSuccess: async (u) => {
      // Zwei Ausgänge, zwei Sätze: Ohne Mail-Versand (dev, Browsertests) ist
      // die Adresse schon umgeschrieben, sonst ist erst ein Link unterwegs.
      toast.success(
        u.pending_email
          ? `Bestätigungslink an ${u.pending_email} unterwegs.`
          : "E-Mail-Adresse geändert.",
      );
      onDone();
      await refresh();
    },
    onError: (err) => {
      const m = passkeyMeldung(err);
      if (m) toast.error(err instanceof ApiError ? err.message : m || "Adresse konnte nicht geändert werden.");
    },
  });

  return (
    <form
      onSubmit={(e: React.FormEvent) => {
        e.preventDefault();
        change.mutate();
      }}
      className="space-y-4"
    >
      <div>
        <Label htmlFor="neue-email">Neue E-Mail-Adresse</Label>
        <Input
          id="neue-email"
          type="email"
          className="mt-1"
          value={address}
          onChange={(e) => setAddress(e.target.value)}
          required
          autoComplete="email"
          placeholder="name@example.org"
        />
      </div>
      {hasPassword && (
        <div>
          <Label htmlFor="email-passwort">Aktuelles Passwort</Label>
          <PasswordInput
            id="email-passwort"
            className="mt-1"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            autoComplete="current-password"
          />
        </div>
      )}
      <Button type="submit" disabled={change.isPending || !address.trim() || (hasPassword && !password)}>
        {change.isPending ? "Wird geändert…" : "Adresse ändern"}
      </Button>
    </form>
  );
}

function PendingEmail({ address }: { address: string }) {
  const { user, refresh } = useAuth();
  const resend = useMutation({
    mutationFn: () => api.post("/auth/resend-verification"),
    onSuccess: () => toast.success("Bestätigungslink erneut gesendet."),
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Senden fehlgeschlagen."),
  });
  const cancel = useMutation({
    mutationFn: () => api.del("/account/change-email"),
    onSuccess: async () => {
      toast.success("Der Wechsel wurde abgebrochen.");
      await refresh();
    },
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Abbrechen fehlgeschlagen."),
  });
  return (
    <div>
      <SettingRow title="E-Mail-Adresse" hint={user?.email} />
      <div className="mt-4 rounded-xl border border-primary/20 bg-primary/[0.06] p-4">
        <p className="text-sm text-foreground">
          Link und Code an <span className="font-medium">{address}</span> unterwegs,
          beide 24 Stunden gültig. Bis du bestätigst, bleibt alles bei der
          bisherigen Adresse.
        </p>
        <CodeEingabe onBestaetigt={async () => {
          toast.success("Deine neue E-Mail-Adresse ist bestätigt.");
          await refresh();
        }} className="mt-3" />
        <div className="mt-3 flex flex-wrap gap-4">
          <button
            type="button"
            onClick={() => resend.mutate()}
            disabled={resend.isPending}
            className="text-sm font-medium text-primary hover:underline disabled:opacity-60"
          >
            {resend.isPending ? "Senden…" : "Erneut senden"}
          </button>
          <button
            type="button"
            onClick={() => cancel.mutate()}
            disabled={cancel.isPending}
            className="text-sm font-medium text-muted-foreground hover:underline disabled:opacity-60"
          >
            {cancel.isPending ? "Wird abgebrochen…" : "Wechsel abbrechen"}
          </button>
        </div>
      </div>
    </div>
  );
}

function PasswordRow() {
  const { user } = useAuth();
  const setUp = useMutation({
    mutationFn: () => api.post("/auth/forgot-password", { email: user?.email }),
    onSuccess: () => toast.success("Link zum Passwort-Setzen ist unterwegs — schau in dein Postfach."),
    onError: (err) => toast.error(err instanceof ApiError ? err.message : "Konnte den Link nicht senden."),
  });
  if (user?.has_password !== false) {
    return (
      <EditRow title="Passwort" action="Passwort ändern"
        form={(close) => <PasswordForm onDone={close} />} />
    );
  }
  /* Apple-only (RL-1002) oder nur Passkey: der Weg, ein Passwort nachzurüsten
     (Link an die Konto-Adresse). */
  return (
    <SettingRow title="Passwort" hint={`Keins. Du meldest dich mit ${user.apple_linked ? "Apple" : "Passkey"} an.`}>
      <Button variant="secondary" size="sm" disabled={setUp.isPending} onClick={() => setUp.mutate()}>
        Per E-Mail einrichten
      </Button>
    </SettingRow>
  );
}

function PasswordForm({ onDone }: { onDone: () => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeated, setRepeated] = useState("");
  const change = useMutation({
    mutationFn: () => api.post("/account/change-password", { current_password: current, new_password: next }),
    onSuccess: () => {
      toast.success("Passwort erfolgreich geändert.");
      onDone();
    },
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Passwort konnte nicht geändert werden."),
  });
  return (
    <form
      onSubmit={(e: React.FormEvent) => {
        e.preventDefault();
        if (next !== repeated) {
          toast.error("Die Passwörter stimmen nicht überein.");
          return;
        }
        change.mutate();
      }}
      className="space-y-4"
    >
      <div>
        <Label htmlFor="current-password">Aktuelles Passwort</Label>
        <PasswordInput id="current-password" className="mt-1" value={current}
          onChange={(e) => setCurrent(e.target.value)} required autoComplete="current-password" />
      </div>
      <div>
        <Label htmlFor="new-password">Neues Passwort</Label>
        <PasswordInput id="new-password" className="mt-1" value={next}
          onChange={(e) => setNext(e.target.value)} required minLength={8} autoComplete="new-password" />
        <p className="mt-1.5 text-xs text-muted-foreground">Mindestens 8 Zeichen</p>
      </div>
      <div>
        <Label htmlFor="confirm-password">Neues Passwort bestätigen</Label>
        <PasswordInput id="confirm-password" className="mt-1" value={repeated}
          onChange={(e) => setRepeated(e.target.value)} required autoComplete="new-password" />
      </div>
      <Button type="submit" disabled={change.isPending}>
        {change.isPending ? "Speichern…" : "Passwort ändern"}
      </Button>
    </form>
  );
}
