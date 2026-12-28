"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing } from "lucide-react";
import { Columns } from "@/components/account/columns";
import { SettingRow } from "@/components/account/setting-row";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, Card, CardListSkeleton, Switch, toast } from "@/components/ui";
import type { DeliveryChannel, User } from "@/lib/types";
import { cn } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";

/** Anlässe, die per Mail auch ohne gewählten Kanal kommen — Spiegel von
 *  `kern.notify.IMMER_PER_MAIL`. */
const IMMER_PER_MAIL = ["n7_news", "n8_note_invite"];

/** The row a mail link points to (`?zeig=<key>`). The rows have no padding of
 *  their own, so a ring sat on the text: tint and line are drawn 6 px outside,
 *  as shadow and outline, which moves nothing. */
const FLASH_ROW =
  "bg-primary/10 shadow-[0_0_0_6px_hsl(var(--primary)/0.1)] outline outline-2 outline-offset-[6px] outline-primary";

type NotifyPrefs = ApiAntwort<"/account/notifications">;

/** Reiter „Benachrichtigungen“ (RL-702, Design 6a; erweitert nach 30a/E): **erst wo,
 *  dann wofür.** Oben E-Mail und Push als unabhängige Schalter (intern weiter
 *  der eine delivery_channel: email | push | both), dann die Anlässe, einzeln
 *  abschaltbar und nach dem Zeitpunkt gegliedert (`group`).
 *
 *  Die Anlass-Liste kommt vom Server (`GET /account/notifications`) statt hier
 *  hartkodiert zu stehen: Sonst fiele ein neu dazugekommener Anlass erst auf,
 *  wenn sich jemand über eine unabschaltbare Meldung ärgert. */
export function DeliverySettings() {
  const { user, refresh } = useAuth();

  const mutation = useMutation({
    mutationFn: (channel: DeliveryChannel) =>
      api.put<User>("/account/delivery", { delivery_channel: channel }),
    onSuccess: (_d, channel) => {
      refresh();
      toast.success(
        channel === "off"
          ? "Benachrichtigungen sind aus. Du kannst sie jederzeit wieder anschalten."
          : "Zustellung aktualisiert.",
      );
    },
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Konnte nicht gespeichert werden."),
  });

  const testMutation = useMutation({
    mutationFn: () => api.post<{ sent: string[] }>("/account/test-notification", {}),
    onSuccess: (d) =>
      d.sent.length > 0
        ? toast.success(`Test unterwegs: ${d.sent.map((s) => (s === "email" ? "E-Mail" : "Push")).join(" + ")}.`)
        : toast.error("Die Test-Mitteilung konnte nicht gesendet werden. Prüfe bitte, ob E-Mail oder Push aktiviert ist."),
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Test konnte nicht gesendet werden."),
  });

  const qc = useQueryClient();
  const prefsQuery = useQuery({
    queryKey: ["notify-prefs"],
    queryFn: () => api.get<NotifyPrefs>("/account/notifications"),
  });
  const kindMutation = useMutation({
    mutationFn: (prefs: Record<string, boolean>) =>
      api.put<NotifyPrefs>("/account/notifications", { prefs }),
    onSuccess: (d) => qc.setQueryData(["notify-prefs"], d),
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Konnte nicht gespeichert werden."),
  });

  const toggleKind = (key: string, next: boolean) => {
    const alle = Object.fromEntries(
      (prefsQuery.data?.kinds ?? []).map((k) => [k.key, k.key === key ? next : k.enabled]),
    );
    kindMutation.mutate(alle);
  };

  // ?zeig= aus der URL — Deep-Link aus den E-Mails („Mein Konto"-Fußzeile,
  // „Nur Änderungs-Meldungen abschalten"): zum gemeinten Schalter springen und
  // ihn kurz hervorheben. `zustellung` meint den Kanal-Block, alles andere den
  // Anlass mit diesem Schlüssel. Bewusst window.location statt useSearchParams
  // (der Hook zwänge die Seite in eine Suspense-Grenze, wie in
  // lib/public-routes.ts) — und als Query statt #-Anker, weil nur Pfad + Query
  // den Login-Umweg über ?weiter= überleben.
  const [flashZiel, setFlashZiel] = useState<string | null>(null);
  const jumped = useRef(false);
  const prefsData = prefsQuery.data;
  useEffect(() => {
    if (jumped.current) return;
    const zeig = new URLSearchParams(window.location.search).get("zeig");
    if (!zeig) return;
    // Anlass-Zeilen existieren erst, wenn die Liste vom Server da ist.
    if (zeig !== "zustellung" && !prefsData) return;
    jumped.current = true;
    // Nach dem Rendern springen, nicht währenddessen (Muster aus badges.tsx).
    setTimeout(() => {
      const id = zeig === "zustellung" ? "zustellung" : `anlass-${zeig}`;
      document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "center" });
      setFlashZiel(zeig);
      setTimeout(() => setFlashZiel(null), 4000);
    }, 50);
  }, [prefsData]);

  const current = user?.delivery_channel ?? "email";
  const emailOn = current === "email" || current === "both";
  const pushOn = current === "push" || current === "both";
  const alleAus = !emailOn && !pushOn;

  /** Beide Schalter aus heißt aus — und wird auch so gespeichert.
   *
   *  Hier stand eine Sperre („Mindestens ein Kanal muss an bleiben"), und das
   *  Backend kannte gar keinen anderen Wert. Wer nichts mehr hören wollte,
   *  musste stattdessen die sechs Anlass-Schalter einzeln umlegen — sechs
   *  Handgriffe für etwas, das eine Person als einen denkt, und niemand fand
   *  sie. Eine App, die man nicht abstellen kann, verliert man ganz. */
  const apply = (email: boolean, push: boolean) => {
    mutation.mutate(email && push ? "both" : email ? "email" : push ? "push" : "off");
  };

  // Die Überschriften kommen mit den Anlässen; die Reihenfolge ist die der Liste.
  const kinds = prefsQuery.data?.kinds ?? [];
  const groups = [...new Set(kinds.map((k) => k.group))];
  // Was trotz „aus“ noch per Mail kommt, steht beim Namen da.
  const trotzdem = kinds.filter((k) => IMMER_PER_MAIL.includes(k.key) && k.enabled).map((k) => `„${k.label}“`);
  const limits = prefsQuery.data?.limits;

  const group = (title: string) => (
    <Card key={title} className="p-6">
      <h2 className="font-semibold text-foreground">{title}</h2>
      <div className="mt-4 space-y-4">
        {kinds.filter((k) => k.group === title).map((k) => {
          // Unter-Option (z. B. „Änderungen an Tagesordnungen" unter N1):
          // eingerückt, und ohne den Eltern-Anlass sichtbar wirkungslos —
          // das Backend würde sie ohnehin nicht zustellen.
          const elternAn = !k.parent || (kinds.find((p) => p.key === k.parent)?.enabled ?? true);
          // Ist gar kein Kanal an, hätten die Schalter keine Wirkung: Sie
          // bleiben sichtbar (die Einstellung geht nicht verloren), aber
          // gedimmt. Ausgenommen, was auch ohne Kanal per Mail kommt
          // (kern/notify.py: IMMER_PER_MAIL) — sonst gäbe es für genau diese
          // Konten keinen Weg, es abzubestellen.
          const wirkungslos = (alleAus && !IMMER_PER_MAIL.includes(k.key)) || !elternAn;
          return (
            <div
              key={k.key}
              id={`anlass-${k.key}`}
              // Gedimmt heißt hier „Schalter gerade wirkungslos" — ein
              // inaktives Bedienelement samt Beschriftung nimmt WCAG 1.4.3
              // aus (a11y-ausnahmen.json).
              data-a11y-ausnahme={wirkungslos ? "color-contrast" : undefined}
              className={cn(
                "scroll-mt-24 rounded-lg transition-shadow duration-300",
                k.parent && "ml-3 border-l-2 border-border pl-3",
                wirkungslos && "opacity-45",
                flashZiel === k.key && FLASH_ROW,
              )}
            >
              <SettingRow title={k.label} hint={k.hint}>
                <Switch
                  checked={k.enabled}
                  aria-label={k.label}
                  disabled={wirkungslos || kindMutation.isPending}
                  onCheckedChange={(v) => toggleKind(k.key, v)}
                />
              </SettingRow>
            </div>
          );
        })}
      </div>
    </Card>
  );

  return (
    <Columns
      left={<>
        <Card className="p-6">
          <h2 className="font-semibold text-foreground">Zustellung</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {alleAus
              ? trotzdem.length > 0
                ? `Aus. Per Mail kommt nur noch ${trotzdem.join(" und ")}.`
                : "Aus. Ratslotse meldet sich nicht."
              : limits
                ? `Höchstens ${limits.per_day} am Tag, zwischen ${limits.quiet_from} und ${limits.quiet_to} Uhr keine.`
                : "Zu deinen Themen und Gremien."}
          </p>
          <div
            id="zustellung"
            className={cn(
              "mt-4 space-y-4 scroll-mt-24 rounded-lg transition-shadow duration-300",
              flashZiel === "zustellung" && FLASH_ROW,
            )}
          >
            <SettingRow title="E-Mail" hint={`an ${user?.email}`}>
              <Switch
                checked={emailOn}
                aria-label="E-Mail-Benachrichtigungen"
                disabled={mutation.isPending}
                onCheckedChange={(v) => apply(v, pushOn)}
              />
            </SettingRow>
            {/* Anschalten lässt sich Push nur auf dem Telefon selbst. Hier steht
                die Zeile deshalb nur, wenn es etwas abzuschalten gibt — ein
                Schalter, der sich nie bewegen lässt, ist keiner. */}
            {pushOn && (
              <SettingRow title="Push" hint="Mitteilung direkt auf dein Telefon">
                <Switch
                  checked
                  aria-label="Push-Benachrichtigungen"
                  disabled={mutation.isPending}
                  onCheckedChange={(v) => apply(emailOn, v)}
                />
              </SettingRow>
            )}
          </div>
          {/* Ohne Kanal gibt es nichts zu testen — der Knopf würde zuverlässig
              „Kein Kanal konnte zustellen" melden und wie ein Fehler aussehen. */}
          {!alleAus && (
            <Button
              variant="secondary"
              size="sm"
              className="mt-5"
              onClick={() => testMutation.mutate()}
              disabled={testMutation.isPending}
            >
              <BellRing /> {testMutation.isPending ? "Sende…" : "Test senden"}
            </Button>
          )}
        </Card>
        {groups.slice(0, 1).map(group)}
      </>}
      right={prefsQuery.isPending
        ? <CardListSkeleton rows={2} />
        : groups.length > 1 && groups.slice(1).map(group)}
    />
  );
}
