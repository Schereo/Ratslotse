"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { XCircle } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { accountHref } from "@/lib/account-sections";
import type { User } from "@/lib/types";
import { Button, Spinner, toast } from "@/components/ui";
import { AuthShell } from "@/components/auth-shell";
import { useAuth } from "@/lib/auth";
import { SETUP_QUERY_KEY, holeSetupStand } from "@/lib/onboarding-setup";
import { mitRuecksprung } from "@/lib/public-routes";
import { offeneEinladung } from "@/lib/einladung-merken";
import { headFor, pendingTarget } from "@/lib/return-target";

// "anmelden": Die Erstbestätigung braucht die Sitzung des Kontos selbst
// (Backend, `verify_email`). Der Link ist dabei NICHT verbraucht — nach der
// Anmeldung kommt man hierher zurück, und er greift.
type State = "missing" | "verifying" | "ok" | "error" | "anmelden";

function VerifyInner() {
  const params = useSearchParams();
  const token = params.get("token") ?? "";
  // Nur Kosmetik: Steuert Erfolgstext und Sprungziel. Ob wirklich ein
  // Adresswechsel dahintersteht, entscheidet allein der Token im Backend —
  // ein manipuliertes `change=1` ändert nichts an der Wirkung.
  const istWechsel = params.get("change") === "1";
  const { refresh } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [state, setState] = useState<State>(token ? "verifying" : "missing");
  const [error, setError] = useState("");
  // The link belongs to another account than the one signed in here: the
  // message already says what to do.
  const [foreign, setForeign] = useState(false);
  const ran = useRef(false);
  const targetRef = useRef<string | null>(null);

  useEffect(() => {
    if (!token || ran.current) return;
    ran.current = true; // verify exactly once, even under StrictMode double-mount
    // The tab that waits for the confirmation may use it up before this one.
    targetRef.current = pendingTarget();
    (async () => {
      try {
        await api.post<User>("/auth/verify-email", { token });
        try { await refresh(); } catch { /* not logged in — fine */ }
        if (istWechsel) {
          // Ein Adresswechsel ist kein Einstieg: Wer hier landet, benutzt
          // Ratslotse längst. Der Assistenten-Vorgriff unten wäre also
          // sinnlos, und das Ziel ist die Konto-Seite, von der aus der
          // Wechsel angestoßen wurde.
          toast.success("Deine neue E-Mail-Adresse ist bestätigt.");
          setState("ok");
          return;
        }
        // Den Stand des Assistenten schon HIER holen, nicht erst im Dashboard:
        // Sonst stünde nach dem Sprung erst „Heute" und der Assistent legte
        // sich eine Antwort später darüber. Fehlschlag ist egal — dann fragt
        // der Assistent selbst nach (er tut es ohnehin).
        try {
          await queryClient.prefetchQuery({ queryKey: SETUP_QUERY_KEY, queryFn: holeSetupStand, retry: false });
        } catch { /* nicht angemeldet o. Ä. — der Assistent fragt selbst */ }
        setState("ok");
      } catch (err) {
        // Opened a second time, or after the code from the same mail: the
        // address is confirmed, and an error would send people for a new link.
        if (!istWechsel && err instanceof ApiError && err.status === 400
            && (await api.get<User>("/auth/me").catch(() => null))?.email_verified) {
          toast.success("Deine E-Mail-Adresse ist schon bestätigt.");
          setState("ok");
          return;
        }
        setForeign(err instanceof ApiError && err.status === 409);
        setError(err instanceof ApiError ? err.message : "Bestätigung fehlgeschlagen.");
        setState(err instanceof ApiError && err.status === 401 ? "anmelden" : "error");
      }
    })();
  }, [token, refresh, queryClient, istWechsel]);

  // Nach dem Bestätigen nicht stehenbleiben: In der App kommt man über einen
  // Deep-Link aus dem Mail-Programm hierher. Wer danach die App wechselt und
  // später zurückkommt, landete sonst wieder auf dieser Seite — mitten im
  // Einrichten und ohne erkennbaren Grund.
  //
  // Ohne Verzögerung und ohne eigene Erfolgskarte: Bis 09/2026 stand hier 1,4 s
  // lang ein helles „E-Mail bestätigt" mit Weiter-Knopf, bevor der dunkle
  // Assistent kam — ein dritter Screen zwischen Mail und Einrichtung, der
  // nichts trug. Wer aus der Mail zurückkommt, springt jetzt direkt ins
  // Einrichten; bis dahin läuft der Lade-Zustand dieser Seite weiter.
  //
  // Kam die Person über eine Einladung zu einer gemeinsamen Notiz, geht es
  // dorthin zurück statt auf „Heute“: Sie hat sich nur deshalb registriert.
  // Dasselbe gilt für die Glocke auf einer Seite (lib/return-target.ts).
  useEffect(() => {
    if (state !== "ok") return;
    if (istWechsel) { router.replace(accountHref("anmeldung")); return; }
    const target = pendingTarget() ?? targetRef.current;
    router.replace(offeneEinladung() ?? (target ? headFor(target) : "/dashboard"));
  }, [state, router, istWechsel]);

  if (state === "missing") {
    return (
      <p className="mt-6 text-sm text-muted-foreground">
        Der Bestätigungslink ist unvollständig. Bitte öffne den Link aus der E-Mail erneut
        oder fordere im eingeloggten Zustand einen neuen an.
      </p>
    );
  }
  // „ok" zeigt dasselbe Bild wie „verifying": Der Sprung ins Einrichten ist
  // schon unterwegs, ein zweiter Zustand wäre nur ein Aufblitzen.
  if (state === "verifying" || state === "ok") {
    return (
      <div className="mt-6 flex items-center gap-3 text-sm text-muted-foreground">
        <Spinner />{" "}
        {state !== "ok"
          ? "E-Mail wird bestätigt…"
          : istWechsel
            ? "Adresse geändert — einen Moment…"
            : "Es geht los…"}
      </div>
    );
  }
  if (state === "anmelden") {
    const zurueck = `/verify-email?token=${encodeURIComponent(token)}${istWechsel ? "&change=1" : ""}`;
    return (
      <div className="mt-6 space-y-4">
        <p className="text-sm text-muted-foreground">Melde dich kurz an — dann ist deine Adresse bestätigt.</p>
        <Link href={mitRuecksprung("/login", zurueck)} className="block">
          <Button className="w-full">Anmelden und bestätigen</Button>
        </Link>
        <Link href="/forgot-password" className="block text-center text-sm text-muted-foreground underline underline-offset-2">
          Passwort vergessen?
        </Link>
      </div>
    );
  }
  return (
    <div className="mt-6 space-y-4">
      <div className="flex items-center gap-2 text-sm font-medium text-destructive">
        <XCircle className="h-5 w-5" /> {error}
      </div>
      {!foreign && (
        <p className="text-sm text-muted-foreground">
          Melde dich an und fordere im Hinweis einen neuen Bestätigungslink an.
        </p>
      )}
      <Link href={foreign ? "/dashboard" : "/login"} className="block">
        <Button variant="secondary" className="w-full">{foreign ? "Zu „Heute“" : "Zur Anmeldung"}</Button>
      </Link>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <AuthShell title="E-Mail bestätigen" pose="search">
      <Suspense fallback={<p className="mt-6 text-sm text-muted-foreground">Lädt…</p>}>
        <VerifyInner />
      </Suspense>
    </AuthShell>
  );
}
