"use client";

import { useEffect, useState } from "react";
import { MessageCircleQuestion } from "lucide-react";
import { useFeature } from "@/lib/features";
import { sicheresZiel } from "@/lib/public-routes";
import { cn } from "@/lib/utils";

/** Die Frage, die im Rücksprungziel (`?weiter=/fragen?q=…`) mitreist — oder
 *  schon in der Adresse steht, solange ein neues Konto auf seine Bestätigung
 *  wartet. Sonst `null`. Nach dem Einhängen gelesen, wie `useWeiterSuffix`. */
export function useMitgebrachteFrage(): string | null {
  const an = useFeature("startseite-suche");
  const [frage, setFrage] = useState<string | null>(null);
  useEffect(() => {
    const hier = new URL(window.location.href);
    const ziel = sicheresZiel(hier.searchParams.get("weiter"));
    const url = ziel ? new URL(ziel, hier.origin) : hier;
    if (url.pathname === "/fragen") setFrage(url.searchParams.get("q")?.trim() || null);
  }, []);
  return an ? frage : null;
}

/** „Deine Frage: …" auf Registrierung, Anmeldung und beim Warten auf die
 *  Bestätigung: Wer auf der Startseite gefragt hat, sieht, dass die Frage nicht
 *  verloren ist. */
export function MitgebrachteFrage({ frage, className }: { frage: string | null; className?: string }) {
  if (!frage) return null;
  return (
    <p className={cn("mt-4 flex items-start gap-2.5 rounded-xl border border-primary/20 bg-primary/[0.06] px-3.5 py-3 text-left text-sm leading-relaxed text-foreground", className)}>
      <MessageCircleQuestion className="mt-0.5 h-4 w-4 flex-none text-primary" aria-hidden />
      <span className="line-clamp-3 min-w-0 [overflow-wrap:anywhere]">
        <span className="text-muted-foreground">Deine Frage:</span> <span className="font-semibold">{frage}</span>
      </span>
    </p>
  );
}
