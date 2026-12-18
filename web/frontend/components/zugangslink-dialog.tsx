"use client";

import * as DialogPrimitive from "@radix-ui/react-dialog";
import { MailCheck, X } from "lucide-react";
import { Button, Spinner } from "@/components/ui";

export interface ZugangslinkDialogProps {
  open: boolean;
  displayName: string | null;
  emailMasked: string | null;
  busy?: boolean;
  fehler?: string;
  onBestaetigen: () => void;
  onAbbrechen: () => void;
}

/**
 * Bestätigungsdialog für Anmeldelinks aus einer Ratslotse-Mail (`?ml=<token>`).
 *
 * Zeigt Namen und maskierte Adresse des Zielkontos, bevor `POST /api/auth/magic`
 * eine Sitzung anlegt — verhindert Login-CSRF / Konto-Fixierung (F20), falls
 * jemand einen fremden Anmeldelink verschickt.
 */
export function ZugangslinkDialog({
  open,
  displayName,
  emailMasked,
  busy = false,
  fehler = "",
  onBestaetigen,
  onAbbrechen,
}: ZugangslinkDialogProps) {
  const kontoTitel = displayName || emailMasked || "dein Konto";
  const initial = (displayName || emailMasked || "R").trim().charAt(0).toUpperCase();

  return (
    <DialogPrimitive.Root
      open={open}
      onOpenChange={(next) => {
        if (!next && !busy) onAbbrechen();
      }}
    >
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="scrim fixed inset-0 z-[var(--level-dialog)] data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=closed]:animate-out data-[state=closed]:fade-out-0" />
        <DialogPrimitive.Content
          onInteractOutside={(e) => { if (busy) e.preventDefault(); }}
          onEscapeKeyDown={(e) => { if (busy) e.preventDefault(); }}
          className="fixed left-1/2 top-1/2 z-[var(--level-dialog)] w-[calc(100%-2rem)] max-w-[26rem] -translate-x-1/2 -translate-y-1/2 rounded-[18px] border border-border bg-card p-6 shadow-lifted outline-none ease-out-strong data-[state=open]:animate-in data-[state=open]:duration-200 data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95 data-[state=closed]:animate-out data-[state=closed]:duration-150 data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <MailCheck className="h-5 w-5" aria-hidden />
            </div>
            <DialogPrimitive.Close
              disabled={busy}
              aria-label="Schließen"
              className="flex h-9 w-9 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50"
            >
              <X className="h-4 w-4" aria-hidden />
            </DialogPrimitive.Close>
          </div>

          <p className="mt-4 font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-muted-foreground">
            Anmeldelink aus einer Mail
          </p>

          <DialogPrimitive.Title className="mt-1.5 font-display text-[22px] font-bold leading-snug tracking-tight text-foreground [overflow-wrap:anywhere]">
            Als {kontoTitel} anmelden?
          </DialogPrimitive.Title>

          <DialogPrimitive.Description className="mt-2 text-hinweis text-muted-foreground">
            Dieser Link stammt aus einer Ratslotse-Mail. Bestätige kurz, dass du
            dich mit diesem Konto anmelden möchtest.
          </DialogPrimitive.Description>

          {(displayName || emailMasked) && (
            <div className="mt-4 flex items-center gap-3 rounded-xl border border-border bg-muted/50 px-3.5 py-3">
              <span
                aria-hidden
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary/10 font-display text-sm font-bold text-primary"
              >
                {initial}
              </span>
              <div className="min-w-0">
                {displayName && (
                  <p className="truncate text-sm font-semibold text-foreground">
                    {displayName}
                  </p>
                )}
                {emailMasked && (
                  <p
                    className={
                      displayName
                        ? "truncate font-mono text-[13px] text-muted-foreground"
                        : "truncate font-mono text-sm font-medium text-foreground"
                    }
                  >
                    {emailMasked}
                  </p>
                )}
              </div>
            </div>
          )}

          {fehler && (
            <p role="alert" className="mt-3 text-sm text-destructive">
              {fehler}
            </p>
          )}

          <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button
              type="button"
              variant="secondary"
              onClick={onAbbrechen}
              disabled={busy}
              className="h-11 sm:h-10"
            >
              Abbrechen
            </Button>
            <Button
              type="button"
              variant="primary"
              onClick={onBestaetigen}
              disabled={busy}
              className="h-11 sm:h-10"
              autoFocus
            >
              {busy ? (
                <>
                  <Spinner /> Anmelden…
                </>
              ) : (
                "Anmelden"
              )}
            </Button>
          </div>

          <p className="mt-4 border-t border-border pt-3 text-xs leading-relaxed text-muted-foreground">
            Du kennst dieses Konto nicht? Brich einfach ab — du wirst nicht angemeldet.
          </p>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
