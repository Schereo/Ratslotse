"use client";

import { EuFlagge } from "@/components/eu-flagge";
import { useEffect, useState } from "react";
import { SettingRow } from "@/components/account/setting-row";
import { Button, Card, ConfirmDialog, Switch, toast } from "@/components/ui";
import { apiUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";

/** Konto-Einstellung „Gespräche speichern" (Design 6a②): beidseitig änderbar
 *  zur Erstnutzungs-Frage im Ratsgespräch. Der Ausschalt-Dialog entscheidet
 *  getrennt, was mit bestehenden Gesprächen passiert — Schalter und Daten
 *  sind bewusst zwei Handlungen. */
export function GespraecheCard() {
  const { refresh } = useAuth();
  const [einstellung, setEinstellung] = useState<number | null | undefined>(undefined);
  const [count, setAnzahl] = useState(0);
  const [frageLoeschen, setFrageLoeschen] = useState(false);
  const [sicher, setSicher] = useState(false);

  useEffect(() => {
    // `limit=0` holt nur die Zahlen: Hier zählt der Bestand, die Zeilen selbst
    // zeigt diese Karte nie. Vorher zählte sie die gelieferte Liste — und die
    // war auf 50 gedeckelt, „Alle löschen (50)" log also bei größeren Konten.
    fetch(apiUrl("/council/conversations?limit=0"), { credentials: "include" })
      .then((r) => (r.ok ? r.json() : null))
      .then((b) => {
        if (!b) return;
        setEinstellung(b.saves_conversations);
        setAnzahl(b.total ?? 0);
      })
      .catch(() => {});
  }, []);

  const setzen = async (an: boolean) => {
    const vorher = einstellung;
    setEinstellung(an ? 1 : 0);
    setFrageLoeschen(!an && count > 0);
    try {
      const r = await fetch(apiUrl("/council/conversations/setting"), {
        method: "POST", credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ an }),
      });
      if (!r.ok) throw new Error();
      // „Frag den Rat“ and Lotti read the choice from the account.
      void refresh();
    } catch {
      // Gerade bei diesem Datenschutz-Schalter darf die Anzeige nicht vom
      // Server abweichen — Zustand zurückrollen (Befund F13).
      setEinstellung(vorher);
      setFrageLoeschen(false);
      toast.error("Einstellung konnte nicht gespeichert werden.");
    }
  };

  const alleLoeschen = async () => {
    try {
      const r = await fetch(apiUrl("/council/conversations"), {
        method: "DELETE", credentials: "include",
      });
      if (!r.ok) throw new Error();
      setAnzahl(0);
      setFrageLoeschen(false);
      toast.success("Alle gespeicherten Gespräche und Recherchen gelöscht.");
    } catch {
      toast.error("Löschen fehlgeschlagen.");
    }
  };

  return (
    <Card className="p-6">
      <h2 className="font-semibold text-foreground">Gespräche</h2>
      <div className="mt-4">
        <SettingRow
          title="Gespräche speichern"
          hint={einstellung === null
            ? "Noch nicht entschieden. Lotti fragt dich beim nächsten Gespräch."
            : "Dann findest du sie auf allen Geräten unter „Gespräche“."}
        >
          <Switch
            checked={einstellung === 1}
            disabled={einstellung === undefined}
            onCheckedChange={(an) => void setzen(an)}
            aria-label="Gespräche speichern"
          />
        </SettingRow>
      </div>

      {/* 6a②: Ausschalt-Dialog — neue Gespräche werden nicht mehr gespeichert,
          was mit den bestehenden passiert, entscheidet diese Frage. */}
      {frageLoeschen ? (
        <div className="mt-4 rounded-lg border border-border bg-muted/40 p-3">
          <p className="text-sm font-medium text-foreground">
            Was soll mit deinen {count} gespeicherten Gesprächen passieren?
          </p>
          <div className="mt-2.5 flex gap-2">
            <Button size="sm" variant="secondary" onClick={() => setFrageLoeschen(false)}>Behalten</Button>
            <Button size="sm" variant="danger" onClick={() => void alleLoeschen()}>Alle löschen</Button>
          </div>
        </div>
      ) : count > 0 ? (
        <button type="button" onClick={() => setSicher(true)}
          className="mt-3 inline-flex min-h-11 items-center text-sm font-medium text-destructive hover:underline">
          Alle gespeicherten Gespräche löschen ({count})
        </button>
      ) : null}

      {/* Tims TestFlight-Feedback 11.08.: Der KI-Hinweis stand als Dauer-Text
          unter dem Composer und kostete dort Platz — er gehört hierher, zu den
          übrigen Entscheidungen über die eigenen Daten. */}
      <p className="mt-4 border-t border-border/60 pt-3 text-xs leading-relaxed text-muted-foreground">
        Fragen an den Rat gehen an KI-Modelle in Rechenzentren in der EU <EuFlagge />,
        vermittelt über OpenRouter (USA). Auf Themenseiten ordnet vorab ein Modell in den USA
        die Frage ein. Bitte keine personenbezogenen Daten eingeben.
      </p>
      {/* Ein Tipp daneben löschte bis 12/2026 alles, ohne Rückfrage. */}
      <ConfirmDialog
        open={sicher}
        onOpenChange={setSicher}
        title={count === 1 ? "Gespeichertes Gespräch löschen?" : `Alle ${count} Gespräche löschen?`}
        description="Das lässt sich nicht rückgängig machen."
        confirmLabel="Löschen"
        variant="danger"
        onConfirm={() => void alleLoeschen()}
      />
    </Card>
  );
}
