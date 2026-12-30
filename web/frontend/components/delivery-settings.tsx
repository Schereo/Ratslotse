"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Image from "next/image";
import { ChevronDown } from "lucide-react";
import { Columns } from "@/components/account/columns";
import { SettingRow } from "@/components/account/setting-row";
import { Aufklapp } from "@/components/aufklapp";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Card, CardListSkeleton, Switch, toast } from "@/components/ui";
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
type NotifyKind = NotifyPrefs["kinds"][number];

/** One message the way it lies in the inbox or on the lock screen. */
function SampleMessage({ kind }: { kind: NotifyKind }) {
  return (
    <div className="rounded-xl border border-border bg-muted/50 p-3.5">
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        <Image src="/icon-192.png" alt="" width={20} height={20} className="h-5 w-5 rounded" />
        <span className="font-medium text-foreground">Ratslotse</span>
        <span className="ml-auto">Beispiel</span>
      </div>
      <p className="mt-2 text-sm font-semibold leading-snug text-foreground [overflow-wrap:anywhere]">{kind.sample.title}</p>
      <p className="mt-1 line-clamp-3 text-[13px] leading-snug text-muted-foreground">{kind.sample.body}</p>
    </div>
  );
}

/** Reiter „Benachrichtigungen“ (RL-702, Design 6a; erweitert nach 30a/E): **erst wo,
 *  dann wofür.** Oben E-Mail und Push als unabhängige Schalter (intern weiter
 *  der eine delivery_channel: email | push | both), dann die Anlässe, einzeln
 *  abschaltbar und nach dem Zeitpunkt gegliedert (`group`).
 *
 *  Die Anlass-Liste kommt vom Server (`GET /account/notifications`) statt hier
 *  hartkodiert zu stehen: Sonst fiele ein neu dazugekommener Anlass erst auf,
 *  wenn sich jemand über eine unabschaltbare Meldung ärgert.
 *
 *  Shown instead of explained: a row says only when a message comes; what it
 *  looks like is the sample — beside the list where there is room, folded open
 *  under the row on a phone. */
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

  // Only what was switched: the server merges it. Sending the whole list put
  // back what a second window had changed in the meantime.
  const toggleKind = (key: string, next: boolean) => kindMutation.mutate({ [key]: next });

  // ?zeig= aus der URL — Deep-Link aus den E-Mails („Mein Konto"-Fußzeile,
  // „Nur Änderungs-Meldungen abschalten"): zum gemeinten Schalter springen und
  // ihn kurz hervorheben. `zustellung` meint den Kanal-Block, alles andere den
  // Anlass mit diesem Schlüssel. Bewusst window.location statt useSearchParams
  // (der Hook zwänge die Seite in eine Suspense-Grenze, wie in
  // lib/public-routes.ts) — und als Query statt #-Anker, weil nur Pfad + Query
  // den Login-Umweg über ?weiter= überleben.
  const [flashZiel, setFlashZiel] = useState<string | null>(null);
  // Whose sample is shown. The first one from the start, so that nobody has to
  // discover that the rows open; a mail link starts with the row it means.
  const [picked, setPicked] = useState<string | null>(() =>
    typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("zeig"));
  const [folded, setFolded] = useState(false);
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
  const shown = kinds.find((k) => k.key === picked) ?? kinds[0];
  const pick = (key: string) => {
    setFolded(key === shown?.key && !folded);
    setPicked(key);
  };
  const groups = [...new Set(kinds.map((k) => k.group))];
  // Was trotz „aus“ noch per Mail kommt, steht beim Namen da.
  const trotzdem = kinds.filter((k) => IMMER_PER_MAIL.includes(k.key) && k.enabled).map((k) => `„${k.label}“`);
  const limits = prefsQuery.data?.limits;

  const group = (title: string) => (
    <Card key={title} className="p-6">
      <h2 className="font-semibold text-foreground">{title}</h2>
      <div className="mt-3 space-y-1">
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
          const open = k.key === shown?.key;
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
                "-mx-2 scroll-mt-24 rounded-lg px-2 transition duration-300",
                k.parent && "ml-1",
                wirkungslos && "opacity-45",
                open ? "@3xl/konto:bg-muted/60" : "@3xl/konto:hover:bg-muted/40",
                flashZiel === k.key && FLASH_ROW,
              )}
            >
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  aria-expanded={open && !folded}
                  onClick={() => pick(k.key)}
                  className={cn("group min-w-0 flex-1 py-2 text-left", k.parent && "border-l-2 border-border pl-3")}
                >
                  <span className="block text-sm font-medium text-foreground">{k.label}</span>
                  <span className="block text-xs leading-relaxed text-muted-foreground group-hover:text-foreground">
                    {k.when}
                    <ChevronDown
                      aria-hidden
                      className={cn("ml-1 inline h-3.5 w-3.5 align-[-2px] transition-transform @3xl/konto:hidden", open && !folded && "rotate-180")}
                    />
                  </span>
                </button>
                <Switch
                  checked={k.enabled}
                  aria-label={k.label}
                  disabled={wirkungslos || kindMutation.isPending}
                  onCheckedChange={(v) => toggleKind(k.key, v)}
                />
              </div>
              <Aufklapp offen={open && !folded} className="@3xl/konto:hidden">
                <div className="pb-4 pt-1"><SampleMessage kind={k} /></div>
              </Aufklapp>
            </div>
          );
        })}
      </div>
    </Card>
  );

  return (
    <Columns
      stickyLeft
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
        </Card>
        {shown && (
          <Card className="hidden p-6 @3xl/konto:block">
            <h2 className="font-semibold text-foreground">So sieht das aus</h2>
            <p className="mb-4 mt-1 text-sm text-muted-foreground">{shown.label}</p>
            <SampleMessage kind={shown} />
          </Card>
        )}
      </>}
      right={prefsQuery.isPending
        ? <CardListSkeleton rows={3} />
        : groups.length > 0 && groups.map(group)}
    />
  );
}
