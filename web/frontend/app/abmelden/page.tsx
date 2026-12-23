"use client";

/* Switch mails off without signing in — the target of the footer link in every
   notification mail (`kern/unsubscribe.py`): /abmelden#<token>. The token sits
   in the fragment, so no server log and no referrer sees it.

   Opening the page changes nothing; mail scanners open links on their own.
   Only a click switches something off. */

import { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2 } from "lucide-react";
import { AuthShell } from "@/components/auth-shell";
import { Button } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { ApiAntwort } from "@/lib/vertrag";

type Preview = ApiAntwort<"/mail/unsubscribe/preview", "post">;
type Scope = "kind" | "all";

const CHOICE = "h-auto min-h-11 w-full whitespace-normal text-balance py-2.5 leading-snug";

function SettingsLink() {
  return (
    <Button asChild variant="secondary" className="w-full">
      <Link href="/account?zeig=zustellung">Einstellungen öffnen</Link>
    </Button>
  );
}

function Unsubscribe() {
  const [token, setToken] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState<Scope | null>(null);
  const [done, setDone] = useState<Scope | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    (async () => {
      const fromLink = window.location.hash.slice(1);
      let answer: Preview = { valid: false, kind_label: null };
      try {
        // Too short for a token: the backend would refuse it as malformed.
        if (fromLink.length >= 20) answer = await api.post<Preview>("/mail/unsubscribe/preview", { token: fromLink });
      } catch (err) {
        if (current && !(err instanceof ApiError && err.status === 422)) {
          setError(err instanceof ApiError ? err.message : "Das hat nicht geklappt. Versuch es bitte noch einmal.");
        }
      }
      if (!current) return;
      setToken(fromLink);
      setPreview(answer);
    })();
    return () => { current = false; };
  }, []);

  const switchOff = async (scope: Scope) => {
    setBusy(scope);
    setError("");
    try {
      await api.post("/mail/unsubscribe", { token, scope });
      setDone(scope);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Das hat nicht geklappt. Versuch es bitte noch einmal.");
    } finally {
      setBusy(null);
    }
  };

  if (!preview) return <p className="mt-6 text-sm text-muted-foreground">Lädt…</p>;

  if (done) {
    return (
      <div className="mt-6 space-y-5" role="status">
        <p className="flex items-start gap-2.5 text-sm leading-relaxed text-foreground">
          <CheckCircle2 aria-hidden className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
          {done === "all"
            ? "Du bekommst keine Meldungen mehr per E-Mail."
            : `„${preview.kind_label}“ ist abbestellt.`}
        </p>
        <SettingsLink />
      </div>
    );
  }

  if (!preview.valid) {
    return (
      <div className="mt-6 space-y-5">
        <p className="text-sm leading-relaxed text-muted-foreground">
          {error || "Dieser Link gilt nicht mehr. In den Einstellungen kannst du deine E-Mails abbestellen."}
        </p>
        <SettingsLink />
      </div>
    );
  }

  return (
    <div className="mt-6 space-y-3">
      {preview.kind_label && (
        <Button variant="secondary" className={CHOICE} disabled={busy !== null} onClick={() => switchOff("kind")}>
          Nur „{preview.kind_label}“
        </Button>
      )}
      <Button className={CHOICE} disabled={busy !== null} onClick={() => switchOff("all")}>
        Alle Meldungen per E-Mail
      </Button>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </div>
  );
}

export default function UnsubscribePage() {
  return (
    <AuthShell title="Abbestellen" pose="wave">
      <Unsubscribe />
    </AuthShell>
  );
}
