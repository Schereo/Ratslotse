"use client";

/* Follow a topic with nothing but an email address (flag `folgen-per-mail`,
   `web/backend/app/routers/follow.py`): the field that opens under "Kostenlos
   verfolgen" for a guest. One mail goes out; the click in it starts it. */

import { useId, useState } from "react";
import Link from "next/link";
import { MailCheck } from "lucide-react";
import { Button, Input } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { mitRuecksprung } from "@/lib/public-routes";
import { cn } from "@/lib/utils";

/** The page the topic stands on — the backend only follows names of that page. */
export type FollowTarget = { decision_id: number } | { topic_slug: string };

export function FollowByMail({ name, target, named = false, signInHref, className }: {
  name: string; target: FollowTarget; className?: string;
  /** Say the name in the sentence, where it does not stand right above. */
  named?: boolean;
  /** Where "Ich habe ein Konto" leads; without it to a new topic of this name. */
  signInHref?: string;
}) {
  const id = useId();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/follow", { email: email.trim(), name, ...target });
      setSent(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Das hat nicht geklappt. Versuch es bitte noch einmal.");
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    return (
      <p role="status" className={cn("flex items-start gap-2 text-sm leading-relaxed text-foreground", className)}>
        <MailCheck aria-hidden className="mt-0.5 h-[18px] w-[18px] shrink-0 text-primary" />
        <span className="min-w-0 [overflow-wrap:anywhere]">
          Schau in dein Postfach: Mit dem Link in der Mail an {email.trim()} geht es los.
        </span>
      </p>
    );
  }
  return (
    <form onSubmit={onSubmit} className={cn("space-y-2", className)}>
      <label htmlFor={id} className="block text-sm text-foreground">
        E-Mail, sobald {named ? <span className="font-semibold">„{name}“</span> : "es"} auf einer Tagesordnung steht oder entschieden ist
      </label>
      <div className="flex gap-2">
        <Input id={id} type="email" required autoFocus autoComplete="email" inputMode="email" maxLength={254}
          placeholder="Deine E-Mail-Adresse" value={email} onChange={(e) => setEmail(e.target.value)}
          className="h-11 min-w-0 flex-1 bg-card" />
        <Button type="submit" disabled={busy} className="h-11 shrink-0">{busy ? "Moment…" : "Los"}</Button>
      </div>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <p className="text-xs leading-relaxed text-muted-foreground">
        Jederzeit abbestellbar ·{" "}
        <Link href="/datenschutz" prefetch={false} className="underline underline-offset-2 hover:text-foreground">Datenschutz</Link>
        {" · "}
        <Link href={signInHref ?? mitRuecksprung("/login", `/topics?neu=${encodeURIComponent(name)}`)} prefetch={false}
          className="underline underline-offset-2 hover:text-foreground">Ich habe ein Konto</Link>
      </p>
    </form>
  );
}
