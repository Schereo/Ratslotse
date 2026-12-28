"use client";

import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { LottiSwitch } from "@/components/assistentin/einstellung";
import { SettingRow } from "@/components/account/setting-row";
import { useFesttagszeit } from "@/components/weihnachten";
import { Button, Card, Input, Switch, toast } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { applyTheme, getTheme, isDarkNow, THEME_EVENT, type Theme } from "@/lib/theme";
import { cn } from "@/lib/utils";
import { DEKO_EVENT, dekoAus, setzeDekoAus } from "@/lib/weihnachten";

/** Anzeigename setzen/ändern — auch für Apple-Konten und Alt-Bestand, die
 *  bei der Registrierung keinen angeben konnten. Speist die persönliche
 *  Ansprache auf „Heute“ und in Benachrichtigungs-Mails. */
export function DisplayNameCard() {
  const { user, refresh } = useAuth();
  const [name, setName] = useState("");
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (user && !ready) {
      setName(user.display_name ?? "");
      setReady(true);
    }
  }, [user, ready]);
  const save = useMutation({
    // Kein `|| null` mehr: Der Name ist Pflicht, und der Endpunkt weist einen
    // leeren ab — er wäre sonst die Hintertür zurück in ein namenloses Konto.
    mutationFn: () => api.post("/account/display-name", { display_name: name.trim() }),
    onSuccess: async () => {
      await refresh();
      toast.success("Anzeigename gespeichert.");
    },
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Speichern fehlgeschlagen."),
  });
  const unchanged = name.trim() === (user?.display_name ?? "");
  return (
    <Card className="p-6">
      <h2 className="font-semibold text-foreground">Anzeigename</h2>
      <p className="mt-1 text-sm text-muted-foreground">So sprechen wir dich auf „Heute“ und in E-Mails an.</p>
      <form
        onSubmit={(e: React.FormEvent) => {
          e.preventDefault();
          save.mutate();
        }}
        className="mt-4 flex gap-2"
      >
        <Input
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={60}
          required
          autoComplete="name"
          placeholder="z. B. Tim"
          aria-label="Anzeigename"
        />
        <Button type="submit" variant="secondary" disabled={save.isPending || !name.trim() || unchanged}>
          {save.isPending ? "Speichern…" : "Speichern"}
        </Button>
      </form>
    </Card>
  );
}

/**
 * RL-U09 (Design 9a): „Erscheinungsbild" mit Vorschau-Kacheln im
 * iOS-Settings-Stil — Auswahl = Primär-Ring + Häkchen. „Automatisch"
 * (folgt dem System) gibt es nur in der iOS-App; hier ist der Schalter
 * binär, ein gespeicherter System-Modus zeigt den aktuellen Ist-Zustand.
 *
 * Darunter, was sonst noch im Browser wohnt und nicht im Konto: Festtagsdeko
 * und Lottis Knopf. Deshalb steht „nur auf diesem Gerät“ einmal für alle.
 */
export function AppearanceCard() {
  const [ready, setReady] = useState(false);
  const [theme, setTheme] = useState<Theme>("light");
  useEffect(() => {
    // Auswahl synchron halten, wenn ein anderer Regler (Sidebar-Schalter,
    // ⌘K-Palette) das Theme wechselt — beide sind gleichzeitig sichtbar.
    const sync = () => {
      const stored = getTheme();
      setTheme(stored === "system" ? (isDarkNow() ? "dark" : "light") : stored);
    };
    sync();
    setReady(true);
    window.addEventListener(THEME_EVENT, sync);
    return () => window.removeEventListener(THEME_EVENT, sync);
  }, []);
  const choose = (t: Theme) => {
    setTheme(t);
    applyTheme(t);
  };
  const options: { value: Theme; label: string; preview: React.ReactNode }[] = [
    { value: "light", label: "Hell", preview: <TilePreview mode="light" /> },
    { value: "dark", label: "Dunkel", preview: <TilePreview mode="dark" /> },
  ];
  return (
    <Card className="p-6">
      <h2 className="font-semibold text-foreground">Erscheinungsbild</h2>
      <p className="mt-1 text-sm text-muted-foreground">Gilt nur auf diesem Gerät.</p>
      {ready && (
        <>
          <div className="mt-4 grid grid-cols-2 gap-2.5" role="radiogroup" aria-label="Erscheinungsbild">
            {options.map((o) => (
              <button
                key={o.value}
                type="button"
                role="radio"
                aria-checked={theme === o.value}
                onClick={() => choose(o.value)}
                className={cn(
                  "rounded-xl border border-border p-1.5 transition-shadow focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  theme === o.value && "ring-2 ring-primary",
                )}
              >
                {o.preview}
                <span className="mt-1.5 flex items-center justify-center gap-1 text-xs font-medium text-foreground">
                  {theme === o.value && <Check className="h-3.5 w-3.5 text-primary" />}
                  {o.label}
                </span>
              </button>
            ))}
          </div>
          <div className="mt-5 space-y-4 border-t border-border pt-4 empty:hidden">
            <LottiSwitch />
            <FestiveSwitch />
          </div>
        </>
      )}
    </Card>
  );
}

/** Nur an Festtagen: Schnee, Eiszapfen und Kugeln auf diesem Gerät aus
 *  (lib/weihnachten.ts). Lottis Mütze bleibt — sie ist ihr Outfit, keine
 *  Deko über dem Inhalt. */
function FestiveSwitch() {
  const zeit = useFesttagszeit();
  const [an, setAn] = useState(true);
  useEffect(() => {
    const sync = () => setAn(!dekoAus());
    sync();
    window.addEventListener(DEKO_EVENT, sync);
    return () => window.removeEventListener(DEKO_EVENT, sync);
  }, []);
  if (!zeit) return null;
  return (
    <SettingRow title="Festtagsdeko">
      <Switch checked={an} onCheckedChange={(v) => setzeDekoAus(!v)} aria-label="Festtagsdeko" />
    </SettingRow>
  );
}

/** Mini-Vorschau einer Kachel: helle/dunkle Fläche mit angedeuteten Zeilen. */
function TilePreview({ mode }: { mode: "light" | "dark" }) {
  const bg = mode === "light" ? "bg-white" : "bg-[#0d1826]";
  return (
    <span className={cn("block h-14 overflow-hidden rounded-lg border border-border", bg)} aria-hidden>
      <span className="mx-2 mt-2 block h-1.5 w-8 rounded-full bg-[#9db2c4]/70" />
      <span className="mx-2 mt-1.5 block h-1 w-12 rounded-full bg-[#9db2c4]/45" />
      <span className="mx-2 mt-1 block h-1 w-10 rounded-full bg-[#9db2c4]/45" />
    </span>
  );
}
