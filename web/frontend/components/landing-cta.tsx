"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { frageLink } from "@/components/frage-chips";
import { useAuth } from "@/lib/auth";
import { chipMerken } from "@/lib/chip-frage";
import { useNotierteFrage } from "@/lib/noted-question";
import { mitRuecksprung } from "@/lib/public-routes";
import { fragenHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

/** Anmelden oder Registrieren. Steht im Suchfeld gerade eine Frage, reist sie
 *  mit, wie über die Knöpfe am Feld. */
function useKontoWeg(ziel: "/login" | "/register"): { href: string; onClick?: () => void } {
  const frage = useNotierteFrage();
  return frage ? { href: mitRuecksprung(ziel, frageLink(frage)), onClick: () => chipMerken(frage) } : { href: ziel };
}

// Auth-aware call-to-action for the public landing page: "Zum Dashboard" once
// signed in, otherwise "Anmelden". A small client island so the landing page
// itself can stay a server component (good for SEO).
export function HeaderCTA() {
  const { user, loading } = useAuth();
  const anmelden = useKontoWeg("/login");
  if (loading) return <span className="inline-block h-9 w-32 rounded-lg bg-muted/50" aria-hidden />;
  return (
    <Link
      {...(user ? { href: "/dashboard" } : anmelden)}
      className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-2 text-sm sm:px-4 font-medium text-primary-foreground transition-opacity hover:opacity-90"
    >
      {user ? "Zum Dashboard" : "Anmelden"} <span aria-hidden>→</span>
    </Link>
  );
}

/** DIE eine Signal-Handlung der Startseite (RL-101) — für alle ohne Konto. Mit
 *  Konto (`?start=1`) steht hier der Weg ins Programm, ohne Signalfarbe: Die
 *  gehört dann „Antwort holen" am Suchfeld. */
export function HeroCTA() {
  const { user } = useAuth();
  const registrieren = useKontoWeg("/register");
  return (
    <Link {...(user ? { href: "/dashboard" } : registrieren)}
      className={cn("inline-flex min-h-11 items-center gap-1.5 rounded-xl px-5 text-sm font-semibold transition-[opacity,transform] duration-200 ease-out-strong active:scale-[0.97] [@media(hover:hover)_and_(pointer:fine)]:hover:-translate-y-0.5 [@media(hover:hover)_and_(pointer:fine)]:hover:opacity-95",
        user ? "bg-primary text-primary-foreground" : "bg-signal text-signal-foreground shadow-[0_8px_22px_-10px_hsl(19_92%_45%/0.6)]")}>
      {user ? "Zum Dashboard" : "Kostenlos registrieren"} <ArrowRight className="h-4 w-4" aria-hidden />
    </Link>
  );
}

/** Der Schluss der Startseite: registrieren, oder mit Konto zurück ins Programm. */
export function ClosingCTA() {
  const { user } = useAuth();
  const registrieren = useKontoWeg("/register");
  return (
    <Link {...(user ? { href: "/dashboard" } : registrieren)}
      className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-primary px-5 text-sm font-semibold text-primary-foreground transition-opacity hover:opacity-90">
      {user ? "Zum Dashboard" : "Kostenlos registrieren"} <span aria-hidden>→</span>
    </Link>
  );
}

/** Neben der Beispielantwort: selbst fragen — ohne Konto über die Registrierung,
 *  die danach auf die Fragen-Seite führt. */
export function AskCTA({ className }: { className?: string }) {
  const { user } = useAuth();
  return (
    <Link href={user ? fragenHref() : mitRuecksprung("/register", fragenHref())} prefetch={false}
      className={cn("inline-flex min-h-11 items-center gap-1.5 font-semibold text-primary hover:underline", className)}>
      {/* Bei 320 px bräche der Zusatz um, und der Pfeil stünde neben zwei Zeilen. */}
      <span>Selbst fragen{!user && <span className="winzig:sr-only">, mit kostenlosem Konto</span>}</span> <ArrowRight className="h-4 w-4" aria-hidden />
    </Link>
  );
}
