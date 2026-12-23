"use client";

import { useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "@/lib/auth";
import { AufrufZaehler } from "@/components/aufruf-zaehler";
import { OfflinePill } from "@/components/offline-pill";
import { Schneefall } from "@/components/weihnachten";
import { Toaster } from "@/components/ui";
import { fehlerMelderAnhaengen } from "@/lib/fehler-melden";
import { initTheme } from "@/lib/theme";
import { lohntWiederholen } from "@/lib/api";

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            // Einmal nachfassen bei Netz/5xx — nie bei 4xx: Ein 403 oder 404
            // bleibt beim zweiten Mal derselbe und kostete nur eine Sekunde
            // mehr Spinner.
            retry: (n, e) => n < 1 && lohntWiederholen(e),
          },
        },
      }),
  );

  useEffect(() => {
    initTheme();
    // Fehler, die keine React-Grenze fängt: ein `throw` außerhalb des
    // Renderns, ein abgelehntes Versprechen ohne `catch`. Sie landeten bisher
    // nur in der Browser-Konsole des Betroffenen — also nirgendwo.
    fehlerMelderAnhaengen();
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        {/* The page gets a container of its own. Without it, React inserts a
            new page right before the next layer in <body> (snow, toasts). If
            a browser extension has removed that layer — overlay blockers do —
            the insert throws and every navigation ends on the crash page
            (seen 23.12.2026). `contents`: no box, the layout stays as it was. */}
        <div className="contents">{children}</div>
        {/* Der Einrichtungs-Assistent (26a) hing bis 11/2026 hier und kam so
            auf jede Seite. Er erscheint aber nur in der App (APP_BEREICHE),
            und die liegt ganz unter app/(app) — dort hängt jetzt sein Tor
            (components/onboarding-gate.tsx), das ihn erst bei Bedarf lädt. */}
        {/* Zählt Seitenaufrufe (anonym, ohne Cookie). Muss INNERHALB des
            AuthProviders hängen: Ob jemand angemeldet ist, geht als Ja/Nein
            mit, damit der Server dafür kein Konto auflösen muss. */}
        <AufrufZaehler />
      </AuthProvider>
      {/* 1.–26. Dezember: Schnee hinter dem Inhalt (components/weihnachten.tsx). */}
      <Schneefall />
      {/* RL-1103: Offline-Hinweis. */}
      <OfflinePill />
      <Toaster />
    </QueryClientProvider>
  );
}
