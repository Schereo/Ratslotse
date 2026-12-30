"use client";

/** What the bell opens: one switch per thing it can report about, and below
 *  them how the reports arrive. Guests see the way in instead. */

import { useEffect } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CodeEingabe } from "@/components/code-eingabe";
import { FollowByMail } from "@/components/follow-by-mail";
import { Button, Skeleton, Switch, toast } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { isUsable } from "@/lib/onboarding-state";
import { mitRuecksprung } from "@/lib/public-routes";
import { rememberTarget, setupWaitsHere } from "@/lib/return-target";
import { cn } from "@/lib/utils";
import {
  kindOn, prefsQuery, REPORT_KIND, setReports, useSwitch,
  type NotifyRow, type NotifyTargets, type SwitchIntent, type SwitchState,
} from "./state";

/** Brings someone back to this very choice after signing up or in. */
export const RETURN_PARAM = "bescheid";

export function NotifyChoice({ rows, state, topic }: { rows: NotifyRow[]; state: SwitchState; topic: NotifyTargets["topic"] }) {
  const { user, loading } = useAuth();
  const flip = useSwitch();
  if (!user && !loading) return <GuestChoice rows={rows} topic={topic} />;
  if (user && !isUsable(user)) return <LockedChoice rows={rows} />;
  return (
    <>
      <ul className="divide-y divide-border/70">
        {rows.map((row) => {
          const on = state.isOn(row.target);
          return (
            <li key={row.target.kind}>
              {/* The whole row is the target: a label passes the tap on. */}
              <label className={cn("flex min-h-[3.5rem] items-center gap-3 py-2.5", state.ready && "cursor-pointer")}>
                <RowText {...row} />
                {state.ready
                  ? <Switch checked={on} aria-label={row.title} onCheckedChange={(next) => flip({ ...row.target, on: next, bell: true })} />
                  : <Skeleton className="h-[31px] w-[51px] rounded-full" />}
              </label>
              {on && !state.reports(row.target) && <ReportsOff kind={row.target.kind} className="-mt-1 pb-2.5" />}
            </li>
          );
        })}
      </ul>
      {user && <Delivery />}
    </>
  );
}

function RowText({ title, note }: Pick<NotifyRow, "title" | "note">) {
  return (
    <span className="min-w-0 flex-1">
      <span className="block text-sm font-semibold leading-snug text-foreground [overflow-wrap:anywhere]">{title}</span>
      <span className="mt-0.5 block text-pretty text-meta leading-snug text-muted-foreground">{note}</span>
    </span>
  );
}

/** `ReportsOff` as a line of its own above a list. */
export const NOTICE = "mb-3 rounded-xl border border-border bg-card px-4 py-2.5 text-sm";

const REPORTS: Record<SwitchIntent["kind"], string> = {
  result: "Ergebnissen", matter: "Vorgängen", topic: "Themen", committee: "neuen Tagesordnungen",
};

/** The account has this kind of report turned off altogether: the switch above
 *  is on and nothing would come. Says so and puts it right in one tap. */
export function ReportsOff({ kind, className }: { kind: SwitchIntent["kind"]; className?: string }) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const prefs = useQuery({ ...prefsQuery, enabled: !!user, staleTime: 60_000 });
  const enable = useMutation({
    mutationFn: () => setReports(qc, REPORT_KIND[kind]),
    onError: () => toast.error("Das ließ sich gerade nicht einschalten."),
  });
  if (kindOn(prefs.data, kind)) return null;
  return (
    <p className={cn("text-meta text-foreground", className)}>
      Meldungen zu {REPORTS[kind]} sind in deinem Konto aus.{" "}
      <button type="button" disabled={enable.isPending} onClick={() => enable.mutate()}
        className="inline-flex min-h-6 items-center font-semibold text-primary hover:underline disabled:opacity-50">
        Einschalten
      </button>
    </p>
  );
}

const ARRIVES = { both: "Per Mail und Push", email: "Per Mail", push: "Per Push" } as const;

/** How reports arrive at this account — or that none do. */
export function Delivery({ className }: { className?: string }) {
  const { user, refresh } = useAuth();
  const byMail = useMutation({
    mutationFn: () => api.put("/account/delivery", { delivery_channel: "email" }),
    onSuccess: () => refresh(),
    onError: () => toast.error("Das ließ sich gerade nicht einschalten."),
  });
  if (!user) return null;
  const channel = user.delivery_channel;
  return (
    <p className={cn("flex min-h-11 items-center justify-between gap-3 border-t border-border/70 text-meta text-muted-foreground", className)}>
      {channel === "off" ? (
        <>
          <span className="py-2 text-foreground">Mail und Push sind aus, es kommt nichts an.</span>
          <button type="button" disabled={byMail.isPending} onClick={() => byMail.mutate()}
            className="inline-flex min-h-11 flex-none items-center font-semibold text-primary hover:underline disabled:opacity-50">
            Per Mail einschalten
          </button>
        </>
      ) : (
        <>
          <span>{ARRIVES[channel ?? "email"]}</span>
          <Link href="/account?zeig=zustellung" prefetch={false}
            className="inline-flex min-h-11 flex-none items-center font-semibold text-primary hover:underline">
            Ändern
          </Link>
        </>
      )}
    </p>
  );
}

/** Signed up, but the account is not open yet: every switch would be refused.
 *  The code from the mail goes in right here, the switches follow. */
function LockedChoice({ rows }: { rows: NotifyRow[] }) {
  const { user, refresh } = useAuth();
  const unconfirmed = !user?.email_verified;
  useEffect(() => {
    if (!unconfirmed) return;
    const back = wayBack();
    window.history.replaceState(null, "", back + window.location.hash);
    rememberTarget(back);
    setupWaitsHere(back);
  }, [unconfirmed]);
  return (
    <>
      <PlainRows rows={rows} />
      <div className="border-t border-border/70 py-3 text-sm">
        {!unconfirmed ? <p className="text-muted-foreground">Das geht, sobald dein Konto freigeschaltet ist.</p> : (
          <>
            <p className="text-foreground">
              Bestätige zuerst deine E-Mail-Adresse.
              {/* A pending change of address comes with a link only. */}
              {!user?.pending_email && " Der Code steht in der Mail."}
            </p>
            {!user?.pending_email && <CodeEingabe onBestaetigt={refresh} className="mt-3" />}
            <Link href="/dashboard" prefetch={false} className="mt-1 inline-flex min-h-11 items-center font-medium text-primary hover:underline">
              Keine Mail bekommen?
            </Link>
          </>
        )}
      </div>
    </>
  );
}

function PlainRows({ rows }: { rows: NotifyRow[] }) {
  return (
    <ul className="divide-y divide-border/70">
      {rows.map((row) => <li key={row.target.kind} className="flex py-2.5"><RowText {...row} /></li>)}
    </ul>
  );
}

/** Drawn only after a tap, so the address is there to come back to. */
function wayBack(): string {
  const url = new URL(window.location.href);
  url.searchParams.set(RETURN_PARAM, "1");
  return url.pathname + url.search;
}

function GuestChoice({ rows, topic }: { rows: NotifyRow[]; topic: NotifyTargets["topic"] }) {
  const byMail = useFeature("folgen-per-mail");
  const back = wayBack();
  const signUp = mitRuecksprung("/register", back);
  const signIn = mitRuecksprung("/login", back);
  if (byMail && topic?.mail) {
    const others = rows.filter((r) => r.target.kind !== "topic");
    return (
      <div className="py-3">
        <FollowByMail name={topic.name} target={topic.mail} named signInHref={signIn} className="[&_label]:text-pretty" />
        {others.length > 0 && (
          <p className="mt-3 border-t border-border/70 pt-3 text-meta text-muted-foreground">
            Mit{" "}
            <Link href={signUp} prefetch={false} className="font-semibold text-primary hover:underline">kostenlosem Konto</Link>
            {" "}auch: {others.map((r) => r.title).join(" · ")}
          </p>
        )}
      </div>
    );
  }
  return (
    <>
      <PlainRows rows={rows} />
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-border/70 py-3">
        <Button asChild className="h-11"><Link href={signUp} prefetch={false}>Kostenloses Konto</Link></Button>
        <Link href={signIn} prefetch={false} className="inline-flex min-h-11 items-center text-sm font-medium text-primary hover:underline">
          Anmelden
        </Link>
      </div>
    </>
  );
}
