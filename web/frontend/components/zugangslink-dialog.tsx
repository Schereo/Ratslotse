"use client";

import { useEffect, useRef, useState } from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { Button, Spinner } from "@/components/ui";

const AUTO_SEKUNDEN = 4;

export interface ZugangslinkDialogProps {
  open: boolean;
  displayName: string | null;
  email: string | null;
  busy?: boolean;
  fehler?: string;
  onBestaetigen: () => void;
  onAbbrechen: () => void;
}

/**
 * Bestätigungsdialog für Anmeldelinks aus einer Ratslotse-Mail (`?ml=<token>`).
 *
 * Zeigt Namen und E-Mail-Adresse des Zielkontos, bevor `POST /api/auth/magic`
 * eine Sitzung anlegt — verhindert Login-CSRF / Konto-Fixierung (F20), falls
 * jemand einen fremden Anmeldelink verschickt.
 *
 * Bewusste UX-Entscheidung (Tim, 12/2026): minimalistisch ohne Warn-Optik, mit
 * kurzem 4-Sekunden-Countdown (nur bei sichtbarem Tab) und direktem Abbruch,
 * damit eigene Mail-Links fast reibungslos anmelden, fremde Konten aber sofort
 * auffallen und abgebrochen werden können.
 */
export function ZugangslinkDialog({
  open,
  displayName,
  email,
  busy = false,
  fehler = "",
  onBestaetigen,
  onAbbrechen,
}: ZugangslinkDialogProps) {
  const [restSek, setRestSek] = useState(AUTO_SEKUNDEN);
  const [sichtbar, setSichtbar] = useState(
    () => typeof document === "undefined" || document.visibilityState === "visible",
  );
  const autoAusgeloestRef = useRef(false);
  const abgebrochenRef = useRef(false);
  const onBestaetigenRef = useRef(onBestaetigen);
  onBestaetigenRef.current = onBestaetigen;

  useEffect(() => {
    if (typeof document === "undefined") return;
    const aktualisieren = () => setSichtbar(document.visibilityState === "visible");
    aktualisieren();
    document.addEventListener("visibilitychange", aktualisieren);
    return () => document.removeEventListener("visibilitychange", aktualisieren);
  }, []);

  useEffect(() => {
    if (!open) {
      autoAusgeloestRef.current = false;
      abgebrochenRef.current = false;
      setRestSek(AUTO_SEKUNDEN);
    }
  }, [open]);

  useEffect(() => {
    if (fehler && !busy) {
      autoAusgeloestRef.current = false;
    }
  }, [fehler, busy]);

  useEffect(() => {
    if (!open || busy || Boolean(fehler) || !sichtbar) return;
    if (autoAusgeloestRef.current || abgebrochenRef.current) return;

    if (restSek <= 0) {
      autoAusgeloestRef.current = true;
      onBestaetigenRef.current();
      return;
    }

    const timer = window.setTimeout(() => {
      if (
        document.visibilityState !== "visible" ||
        autoAusgeloestRef.current ||
        abgebrochenRef.current
      ) {
        return;
      }
      setRestSek((sek) => Math.max(0, sek - 1));
    }, 1000);

    return () => window.clearTimeout(timer);
  }, [open, busy, fehler, sichtbar, restSek]);

  const jetztAnmelden = () => {
    if (busy || autoAusgeloestRef.current || abgebrochenRef.current) return;
    autoAusgeloestRef.current = true;
    setRestSek(0);
    onBestaetigen();
  };

  const abbrechen = () => {
    if (busy) return;
    abgebrochenRef.current = true;
    autoAusgeloestRef.current = true;
    onAbbrechen();
  };

  const initial = (displayName || email || "R").trim().charAt(0).toUpperCase();
  const zeigeCountdown = !busy && !fehler && restSek > 0;

  return (
    <DialogPrimitive.Root
      open={open}
      onOpenChange={(next) => {
        if (!next && !busy) abbrechen();
      }}
    >
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="scrim fixed inset-0 z-[var(--level-dialog)] data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=closed]:animate-out data-[state=closed]:fade-out-0" />
        <DialogPrimitive.Content
          onInteractOutside={(e) => { if (busy) e.preventDefault(); }}
          onEscapeKeyDown={(e) => { if (busy) e.preventDefault(); }}
          className="fixed left-1/2 top-1/2 z-[var(--level-dialog)] w-[calc(100%-2rem)] max-w-[21.5rem] -translate-x-1/2 -translate-y-1/2 rounded-[18px] border border-border bg-card px-6 pb-5 pt-7 text-center shadow-lifted outline-none ease-out-strong data-[state=open]:animate-in data-[state=open]:duration-200 data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95 data-[state=closed]:animate-out data-[state=closed]:duration-150 data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95"
        >
          <DialogPrimitive.Close
            disabled={busy}
            aria-label="Schließen"
            className="absolute right-3 top-3 flex h-9 w-9 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50"
          >
            <X className="h-4 w-4" aria-hidden />
          </DialogPrimitive.Close>

          <div
            aria-hidden
            className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 font-display text-lg font-bold text-primary"
          >
            {initial}
          </div>

          <DialogPrimitive.Title className="mt-4 text-balance font-display text-[21px] font-bold leading-snug tracking-tight text-foreground [overflow-wrap:anywhere]">
            {displayName ? `Als ${displayName} anmelden?` : "Anmelden?"}
          </DialogPrimitive.Title>

          <DialogPrimitive.Description
            title={email ?? undefined}
            className={
              email
                ? "mt-1 font-mono text-[13px] text-muted-foreground [overflow-wrap:anywhere]"
                : "mt-1 text-sm text-muted-foreground"
            }
          >
            {email || "Über deinen Ratslotse-Anmeldelink"}
          </DialogPrimitive.Description>

          {fehler && (
            <p role="alert" className="mt-4 text-sm text-destructive">
              {fehler}
            </p>
          )}

          <Button
            type="button"
            variant="primary"
            onClick={jetztAnmelden}
            disabled={busy}
            className="mt-6 h-11 w-full focus-visible:ring-offset-card"
            autoFocus
          >
            {busy ? (
              <>
                <Spinner /> Anmelden…
              </>
            ) : zeigeCountdown ? (
              <span>
                Anmelden <span className="font-normal tabular-nums">({restSek} s)</span>
              </span>
            ) : (
              "Anmelden"
            )}
          </Button>

          <button
            type="button"
            onClick={abbrechen}
            disabled={busy}
            className="mt-2 inline-flex h-9 items-center justify-center rounded-lg px-4 text-sm font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50"
          >
            Abbrechen
          </button>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
