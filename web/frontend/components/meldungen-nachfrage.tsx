"use client";

/**
 * Die Nachfrage: „Soll Lotti dir per E-Mail Bescheid sagen?"
 *
 * Ein Browser-Konto startet ohne Zustellweg; der Einrichtungs-Assistent fragt
 * im letzten Schritt danach. Am 07.12.2026 stand trotzdem bei 13 von 40 Konten
 * mit Themen oder Abos „aus" — sie hatten eingerichtet, worüber sie Bescheid
 * wissen wollen, und bekamen nie eine Meldung. Für diese Konten gibt es im
 * Assistenten keine zweite Gelegenheit: Er kommt nie wieder.
 *
 * Diese Zeile ist die zweite Gelegenheit, und zwar dort, wo der Widerspruch
 * sichtbar ist: auf „Heute", bei den Themen und bei den Abos. Die Seite „Meine
 * Themen" verspricht im Kopf „… und meldet dir Treffer" — bei „aus" stimmt
 * das nicht.
 *
 * **Wer sie sieht, entscheidet der Server** (`GET /account/delivery-ask`,
 * Regel in `Store.delivery_ask`) — wie beim Assistenten und bei „Neu bei
 * Ratslotse". Frühestens einen Tag nach der Einrichtung, und nur, solange das
 * Konto den Zustellweg nie selbst gewählt hat.
 *
 * **Beide Antworten sind endgültig.** Ja schaltet die E-Mail ein, Nein
 * schreibt „aus" als eigene Entscheidung fest (`PUT /account/delivery`) —
 * danach fragt niemand mehr. Eine Zeile, die nach dem Nein wiederkäme, wäre
 * keine Frage, sondern Drängeln; ändern lässt es sich jederzeit im Konto.
 *
 * Kein Dialog und keine Sprechblase (DESIGNSPRACHE § 8): eine ruhige Zeile im
 * Fluss der Seite, ein Satz, zwei Antworten.
 */

import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ApiAntwort } from "@/lib/vertrag";
import { reportUiEvent } from "@/lib/ui-events";
import { Button, toast } from "@/components/ui";
import { Mascot } from "@/components/mascot";
import { cn } from "@/lib/utils";

type Nachfrage = ApiAntwort<"/account/delivery-ask">;

const NACHFRAGE_KEY = ["account", "delivery-ask"] as const;

/** Der eine Satz. Mit Treffern steht da, was eine Meldung angekündigt hätte —
 *  eine Zahl statt einer Beteuerung; sonst, worüber Lotti schreiben würde. */
export function nachfrageSatz(f: Pick<Nachfrage, "topics" | "committees" | "missed">): string {
  if (f.missed > 0) {
    const treffer = f.missed === 1 ? "1 neuer Treffer" : `${f.missed} neue Treffer`;
    return `${treffer} zu deinen Themen — soll Lotti dir so etwas künftig per E-Mail melden?`;
  }
  const worueber = f.topics > 0 && f.committees > 0 ? "bei deinen Themen und Ausschüssen"
    : f.committees > 0 ? "in deinen Ausschüssen" : "bei deinen Themen";
  return `Soll Lotti dir per E-Mail Bescheid sagen, wenn sich ${worueber} etwas tut?`;
}

function useNachfrage() {
  const { user } = useAuth();
  const aus = user?.delivery_channel === "off";
  const frage = useQuery({
    queryKey: NACHFRAGE_KEY,
    queryFn: () => api.get<Nachfrage>("/account/delivery-ask"),
    // Nur wer „aus" hat, kann gefragt werden — alle anderen sparen den Abruf.
    enabled: aus,
    staleTime: 5 * 60_000,
    retry: false,
  });
  return { frage, zeigen: aus && frage.data?.ask === true };
}

/** Is Lotti asking this account right now? */
export const useDeliveryAsk = (): boolean => useNachfrage().zeigen;

export function MeldungenNachfrage({ className }: { className?: string }) {
  const { user, refresh } = useAuth();
  const qc = useQueryClient();
  const { frage, zeigen } = useNachfrage();

  // „Gezeigt" einmal je Seitenaufbau — der Nenner zu Ja und Nein.
  const gemeldet = useRef(false);
  useEffect(() => {
    if (!zeigen || gemeldet.current) return;
    gemeldet.current = true;
    reportUiEvent("mail_ask_shown");
  }, [zeigen]);

  const antwort = useMutation({
    mutationFn: (ja: boolean) =>
      api.put("/account/delivery", { delivery_channel: ja ? "email" : "off" }),
    onSuccess: (_d, ja) => {
      reportUiEvent(ja ? "mail_ask_yes" : "mail_ask_no");
      qc.setQueryData<Nachfrage>(NACHFRAGE_KEY, (d) => (d ? { ...d, ask: false } : d));
      void refresh();
      if (ja) toast.success("Lotti meldet sich ab jetzt per E-Mail.");
    },
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Das ließ sich gerade nicht speichern."),
  });

  if (!zeigen || !frage.data) return null;

  return (
    <section
      aria-label="Benachrichtigungen per E-Mail"
      className={cn(
        "flex flex-col gap-3 rounded-2xl border border-primary/20 bg-primary/5 p-3 sm:flex-row sm:items-center sm:px-4",
        className,
      )}
    >
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <Mascot pose="wave" decorative className="h-10 w-10 shrink-0 sm:h-12 sm:w-12" />
        <div className="min-w-0">
          <p className="text-sm font-medium leading-snug text-foreground">{nachfrageSatz(frage.data)}</p>
          <p className="mt-0.5 break-words text-meta text-muted-foreground">
            Höchstens zwei am Tag · an {user?.email}
          </p>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-4">
        <Button size="sm" className="flex-1 sm:flex-none" disabled={antwort.isPending}
          onClick={() => antwort.mutate(true)}>
          Ja, per E-Mail
        </Button>
        <button type="button" disabled={antwort.isPending} onClick={() => antwort.mutate(false)}
          className="py-1 text-sm text-muted-foreground transition-colors hover:text-foreground disabled:opacity-50">
          Nein
        </button>
      </div>
    </section>
  );
}
