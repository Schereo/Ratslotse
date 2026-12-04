"use client";

/* Pieces of the shared notes at a target that two surfaces use: the web card
   „Meine Notiz" (`meine-notiz.tsx`) and the app's embedded editor
   (`embed/notiz`, Tim's decision 04.12.2026 — the app shows shared notes
   with the same code as the web). */

import { useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import type { Offen } from "@/components/notiz/notiz-schloss";
import { acceptInvitation, declineInvitation, joinInvitation, type Invitation } from "@/lib/shared-note-invite";

/** Eine Einladung per Adresse zu diesem Punkt: annehmen oder ablehnen; nach
 *  dem Annehmen warten, bis ein Mitglied den Schlüssel übergibt (die Liste
 *  wird solange alle paar Sekunden neu geholt), dann von selbst beitreten. */
export function EinladungHier({ inv, o, onChanged, onJoined }: {
  inv: Invitation; o: Offen; onChanged: () => void; onJoined: (noteId: string) => void;
}) {
  const [laeuft, setLaeuft] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);
  const wartet = inv.accepted && !inv.grant;
  const onChangedRef = useRef(onChanged);
  useEffect(() => { onChangedRef.current = onChanged; });
  useEffect(() => {
    if (!wartet) return;
    const t = window.setInterval(() => { if (document.visibilityState === "visible") onChangedRef.current(); }, 5000);
    const ende = window.setTimeout(() => window.clearInterval(t), 15 * 60 * 1000);
    return () => { window.clearInterval(t); window.clearTimeout(ende); };
  }, [wartet]);
  const beigetreten = useRef(false);
  useEffect(() => {
    if (!inv.grant || beigetreten.current) return;
    beigetreten.current = true;
    joinInvitation(inv, o.dk, o.keyVersion, o.owner)
      .then((n) => (n ? onJoined(n.id) : setFehler("Der Schlüssel ließ sich nicht öffnen. Lass dich noch einmal einladen.")))
      .catch((e) => setFehler(e instanceof Error ? e.message : "Das hat nicht geklappt."));
  }, [inv, o, onJoined]);
  const tun = async (fn: () => Promise<unknown>) => {
    setLaeuft(true);
    setFehler(null);
    try {
      await fn();
      onChanged();
    } catch (e) {
      setFehler(e instanceof Error ? e.message : "Das hat nicht geklappt.");
    } finally {
      setLaeuft(false);
    }
  };
  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-primary/30 bg-primary/[0.06] px-3 py-2 text-sm text-foreground">
      {!inv.accepted ? (
        <>
          <p className="min-w-0 flex-1"><strong>{inv.inviter_name}</strong> lädt dich zu dieser Notiz ein.</p>
          <div className="flex gap-1">
            <button type="button" disabled={laeuft} onClick={() => void tun(() => acceptInvitation(inv, o.dk, o.keyVersion))}
              className="inline-flex h-11 items-center rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-60 desk:h-9">
              Annehmen
            </button>
            <button type="button" disabled={laeuft} onClick={() => void tun(() => declineInvitation(inv))}
              className="inline-flex h-11 items-center rounded-lg px-3 text-sm font-medium text-foreground hover:bg-accent disabled:opacity-60 desk:h-9">
              Ablehnen
            </button>
          </div>
        </>
      ) : (
        <p className="flex min-h-9 items-center gap-2" role="status">
          <Loader2 className="h-4 w-4 shrink-0 animate-spin text-primary" aria-hidden />
          {inv.grant ? "Tritt bei …" : "Angenommen. Gleich bist du dabei."}
        </p>
      )}
      {fehler && <p className="basis-full text-destructive" role="alert">{fehler}</p>}
    </div>
  );
}

export function Anlegen({ eigenerText, onAnlegen }: { eigenerText: string; onAnlegen: (mitText: boolean) => Promise<void> }) {
  const [mitText, setMitText] = useState(Boolean(eigenerText.trim()));
  const [laeuft, setLaeuft] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);
  return (
    <div className="rounded-xl border border-dashed border-border p-4">
      <p className="text-sm text-foreground">Schreibt zu mehreren an einer Notiz, live und verschlüsselt.</p>
      {eigenerText.trim() && (
        <label className="mt-2 flex min-h-11 items-center gap-2 text-sm text-foreground">
          <input type="checkbox" checked={mitText} onChange={(e) => setMitText(e.target.checked)} className="h-4 w-4 accent-primary" />
          Mit meiner Notiz beginnen
        </label>
      )}
      <button type="button" disabled={laeuft} onClick={async () => {
        setLaeuft(true);
        setFehler(null);
        try { await onAnlegen(mitText); } catch (e) { setFehler(e instanceof Error ? e.message : "Das hat nicht geklappt."); }
        setLaeuft(false);
      }} className="mt-3 inline-flex h-11 items-center rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-60">
        {laeuft ? "Legt an …" : "Gemeinsame Notiz anlegen"}
      </button>
      {fehler && <p className="mt-2 text-sm text-destructive" role="alert">{fehler}</p>}
    </div>
  );
}
