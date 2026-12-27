"use client";

/* The link from the mail of `components/follow-by-mail.tsx`:
   /folgen#<token>. The token sits in the fragment, so no server log and no
   referrer sees it. Opening the page changes nothing — mail scanners open
   links on their own; the button starts it. */

import { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2 } from "lucide-react";
import { AuthShell } from "@/components/auth-shell";
import { Button } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { decisionHref, themaHref } from "@/lib/routes";
import type { ApiAntwort } from "@/lib/vertrag";

type Preview = ApiAntwort<"/follow/preview", "post">;

const NOTHING: Preview = { valid: false, name: null, decision_id: null, topic_slug: null };
const FAILED = "Das hat nicht geklappt. Versuch es bitte noch einmal.";

function Follow() {
  const [token, setToken] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    (async () => {
      const fromLink = window.location.hash.slice(1);
      let answer = NOTHING;
      try {
        // Too short for a token: the backend would refuse it as malformed.
        if (fromLink.length >= 20) answer = await api.post<Preview>("/follow/preview", { token: fromLink });
      } catch (err) {
        if (current && err instanceof ApiError && err.status !== 422) setError(err.message);
      }
      if (!current) return;
      setToken(fromLink);
      setPreview(answer);
    })();
    return () => { current = false; };
  }, []);

  const confirm = async () => {
    setBusy(true);
    setError("");
    try {
      await api.post("/follow/confirm", { token });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : FAILED);
    } finally {
      setBusy(false);
    }
  };

  if (!preview) return <p className="mt-6 text-sm text-muted-foreground">Lädt…</p>;

  const back = preview.decision_id ? decisionHref(preview.decision_id)
    : preview.topic_slug ? themaHref(preview.topic_slug) : "/";

  if (!preview.valid) {
    return (
      <div className="mt-6 space-y-5">
        <p className="text-sm leading-relaxed text-muted-foreground">
          {error || "Dieser Link gilt nicht mehr. Du kannst das Thema auf seiner Seite noch einmal verfolgen."}
        </p>
        <Button asChild variant="secondary" className="w-full"><Link href="/">Zur Startseite</Link></Button>
      </div>
    );
  }
  if (done) {
    return (
      <div className="mt-6 space-y-5" role="status">
        <p className="flex items-start gap-2.5 text-sm leading-relaxed text-foreground">
          <CheckCircle2 aria-hidden className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
          <span className="min-w-0 [overflow-wrap:anywhere]">
            Du bekommst Bescheid, sobald „{preview.name}“ auf einer Tagesordnung steht oder entschieden ist.
          </span>
        </p>
        <Button asChild variant="secondary" className="w-full">
          <Link href={back}>{preview.decision_id ? "Zurück zum Beschluss" : "Zurück zum Thema"}</Link>
        </Button>
      </div>
    );
  }
  return (
    <div className="mt-6 space-y-5">
      <p className="text-sm leading-relaxed text-foreground [overflow-wrap:anywhere]">
        E-Mails, sobald <strong className="font-semibold">„{preview.name}“</strong> auf einer Tagesordnung steht
        oder entschieden ist.
      </p>
      <Button className="h-11 w-full" disabled={busy} onClick={confirm}>
        {busy ? "Moment…" : "Ja, Bescheid geben"}
      </Button>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </div>
  );
}

export default function FollowPage() {
  return (
    <AuthShell title="Verfolgen" pose="wave">
      <Follow />
    </AuthShell>
  );
}
