"use client";

import { abmeldenMerken } from "@/lib/abmelden";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { appleIdentityToken, appleSignInAvailable } from "@/lib/apple";
import type { User } from "@/lib/types";
import { applyTheme, getTheme, isDarkNow, THEME_EVENT, type Theme } from "@/lib/theme";
import { useFesttagszeit } from "@/components/weihnachten";
import { DEKO_EVENT, dekoAus, setzeDekoAus } from "@/lib/weihnachten";
import { Button, Card, ConfirmDialog, Input, Label, PageHeader, PasswordInput, Switch, toast } from "@/components/ui";
import { CodeEingabe } from "@/components/code-eingabe";
import { DeliverySettings } from "@/components/delivery-settings";
import { BadgesCard } from "@/components/badges";
import { GespraecheCard } from "@/components/gespraeche-settings";
import { LottiCard } from "@/components/assistentin/einstellung";
import { McpCard } from "@/components/mcp-zugang";
import { NotizenVerwalten } from "@/components/notiz/notizen-verwalten";
import { PasskeysCard } from "@/components/konto-passkeys";
import { passkeyMeldung } from "@/components/passkey-knopf";
import { kontoPasskeysLaden, passkeyBestaetigung } from "@/lib/passkey";
import { useFeature } from "@/lib/features";
import { cn } from "@/lib/utils";

/**
 * RL-U09 (Design 9a): „Erscheinungsbild" mit Vorschau-Kacheln im
 * iOS-Settings-Stil — Auswahl = Primär-Ring + Häkchen. „Automatisch"
 * (folgt dem System) gibt es nur in der iOS-App; hier ist der Schalter
 * binär, ein gespeicherter System-Modus zeigt den aktuellen Ist-Zustand.
 */
function AppearanceCard() {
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
          <WeihnachtsSchalter />
        </>
      )}
    </Card>
  );
}

/** Nur an Festtagen: Schnee, Eiszapfen, Girlande und Leuchter auf diesem Gerät
 *  aus (lib/weihnachten.ts). Lottis Mütze bleibt — sie ist ihr Outfit, keine
 *  Deko über dem Inhalt. */
function WeihnachtsSchalter() {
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
    <div className="mt-5 flex items-center justify-between gap-3 border-t border-border pt-4">
      <span className="text-sm font-medium text-foreground">Festtagsdeko</span>
      <Switch checked={an} onCheckedChange={(v) => setzeDekoAus(!v)} aria-label="Festtagsdeko" />
    </div>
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

export default function AccountPage() {
  const mitNotizen = useFeature("notizen");
  const mitPasskeys = useFeature("passkey-anmeldung");
  const { user, logout } = useAuth();
  const router = useRouter();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");
  // Apple-only-Konten (RL-1002): Löschung per Apple-Re-Auth statt Passwort.
  const hasPassword = user?.has_password !== false;
  const [appleMoeglich, setAppleMoeglich] = useState(false);
  useEffect(() => setAppleMoeglich(appleSignInAvailable()), []);
  // Ohne Passwort bestätigt ein Passkey — wenn es einen gibt und Apple hier
  // nicht zur Hand ist.
  const perPasskey = usePerPasskey(hasPassword, mitPasskeys, !!user?.apple_linked && appleMoeglich);

  const deleteMutation = useMutation({
    // Löschung verlangt eine frische Bestätigung — eine offene Session allein
    // (fremder Zugriff aufs Gerät) darf das Konto nicht zerstören können.
    mutationFn: async () => {
      if (hasPassword) return api.del("/account", { current_password: deletePassword });
      if (perPasskey) return api.del("/account", { passkey: await passkeyBestaetigung() });
      const token = await appleIdentityToken();
      if (!token) throw new ApiError(400, "Apple-Bestätigung abgebrochen.");
      return api.del("/account", { apple_identity_token: token });
    },
    onSuccess: async () => {
      toast.success("Dein Konto wurde gelöscht.");
      abmeldenMerken();
      await logout();
      router.replace("/");
    },
    onError: (err) => {
      const m = passkeyMeldung(err);
      if (m) toast.error(err instanceof ApiError ? err.message : m || "Konto konnte nicht gelöscht werden.");
    },
  });

  const changeMutation = useMutation({
    mutationFn: () =>
      api.post("/account/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      }),
    onSuccess: () => {
      toast.success("Passwort erfolgreich geändert.");
      setCurrentPassword("");
      setNewPassword("");
      setConfirm("");
    },
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Passwort konnte nicht geändert werden."),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (newPassword !== confirm) {
      toast.error("Die Passwörter stimmen nicht überein.");
      return;
    }
    changeMutation.mutate();
  };

  return (
    <div>
      <PageHeader title="Mein Konto" description={user?.email} />
      {user?.apple_linked && (
        /* RL-1002: sichtbarer Hinweis, dass dieses Konto mit Apple verknüpft ist. */
        <span className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-muted px-2.5 py-1 text-xs font-medium text-foreground">
           Mit Apple verknüpft
        </span>
      )}

      {/* Karten-Raster (Tims iPad-Befund 16.08.: „Die Karten nutzen nicht die
          ganze Breite und stacken auch nicht so schön wie im Dashboard").
          Beides hatte je eine eigene Ursache:

          1. `max-w-4xl` deckelte das Raster bei 896 px. Auf dem iPad quer
             stehen 1116 px Inhalt zur Verfügung, am Desktop 1136 — 220 bzw.
             240 px blieben ungenutzt. Die Breite gibt jetzt die Hülle vor
             (max-w-7xl in app/(app)/layout.tsx), wie auf allen anderen Seiten.

          2. `lg:grid-cols-2` maß das FENSTER, das Raster liegt aber neben der
             Seitenleiste — dieselbe Falle, die auf dem Dashboard schon
             dokumentiert ist. Deshalb hier dieselbe Antwort: eine
             Container-Query auf der Breite des Rasters. Die Schwelle (768 px)
             ist die des Dashboards; darunter ist eine Spalte breiter als zwei
             enge.

          3. Und der eigentliche Befund: In einem Raster aus sieben Karten
             füllt die Auto-Platzierung ZEILEN, und eine Zeile ist so hoch wie
             ihre höchste Karte. Neben der sehr langen Benachrichtigungen-Karte
             stand deshalb die kurze Abzeichen-Karte und darunter ein halber
             Bildschirm Nichts (gemessen 459 × 494 px), während links noch zu
             scrollen war. Statt eines Rasters aus Einzelkarten sind es jetzt
             ZWEI SPALTEN, die je für sich stapeln — die kurzen Karten füllen
             den Platz neben der langen auf. Auf dem iPad quer sind das
             1116 statt 896 px Breite, 1580 statt 2118 px Höhe und eine größte
             Lücke von 565 × 88 statt 459 × 494 px (im Browser nachgemessen).

          Die Aufteilung ist inhaltlich, nicht nach Höhe gewürfelt: links, was
          Ratslotse von sich aus tut (melden, speichern), rechts, was dich und
          dein Gerät betrifft (Sammlung, Name, Aussehen, Anmeldung). Mobil
          stapelt alles in genau dieser Reihenfolge — die Abzeichen bleiben
          zwischen Benachrichtigungen und Passwort (RL-U12, 11a). */}
      <div className="@container/konto mt-6">
        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 @3xl/konto:grid-cols-2">
          <div className="flex flex-col gap-6">
            <DeliverySettings />

            {/* Design 6a②: „Gespräche speichern" — beidseitig änderbar zur
                Erstnutzungs-Frage im Ratsgespräch. */}
            <GespraecheCard />

            {/* Lotti schwebt über dem Inhalt — wer sie stört, bekommt hier
                den Weg, sie wegzuräumen (und den Weg zurück über ⌘K). */}
            <LottiCard />

            {/* Nur mit dem Recht `mcp` (Rolle „MCP-Zugang“) — sonst null. */}
            <McpCard />
          </div>

          <div className="flex flex-col gap-6">
            <BadgesCard />

            <DisplayNameCard />

            <EmailCard />

            <AppearanceCard />

            {mitPasskeys && <PasskeysCard />}

            {mitNotizen && <NotizenVerwalten />}

            {hasPassword ? (
              <Card className="p-6">
                <h2 className="font-semibold text-foreground">Passwort ändern</h2>
                <form onSubmit={handleSubmit} className="mt-4 space-y-4">
                  <div>
                    <Label htmlFor="current-password">Aktuelles Passwort</Label>
                    <PasswordInput
                      id="current-password"
                      className="mt-1"
                      value={currentPassword}
                      onChange={(e) => setCurrentPassword(e.target.value)}
                      required
                      autoComplete="current-password"
                    />
                  </div>
                  <div>
                    <Label htmlFor="new-password">Neues Passwort</Label>
                    <PasswordInput
                      id="new-password"
                      className="mt-1"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      required
                      minLength={8}
                      autoComplete="new-password"
                    />
                  </div>
                  <div>
                    <Label htmlFor="confirm-password">Neues Passwort bestätigen</Label>
                    <PasswordInput
                      id="confirm-password"
                      className="mt-1"
                      value={confirm}
                      onChange={(e) => setConfirm(e.target.value)}
                      required
                      autoComplete="new-password"
                    />
                  </div>
                  <Button type="submit" disabled={changeMutation.isPending} className="w-full">
                    {changeMutation.isPending ? "Speichern…" : "Passwort ändern"}
                  </Button>
                </form>
              </Card>
            ) : (
              /* Apple-only (RL-1002): keine Passwort-Karte — stattdessen der Weg,
                 eines nachzurüsten (Reset-Link an die Konto-Adresse). */
              <Card className="p-6">
                <h2 className="font-semibold text-foreground">Anmeldung</h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  {user?.apple_linked
                    ? "Du meldest dich mit Apple an — ein Passwort hat dieses Konto nicht."
                    : "Du meldest dich mit Passkey an — ein Passwort hat dieses Konto nicht."}
                  {" "}Falls du zusätzlich eines möchtest, kannst du dir einen Link zum
                  Setzen an deine E-Mail-Adresse schicken lassen.
                </p>
                <Button
                  variant="secondary"
                  size="sm"
                  className="mt-4"
                  onClick={async () => {
                    try {
                      await api.post("/auth/forgot-password", { email: user?.email });
                      toast.success("Link zum Passwort-Setzen ist unterwegs — schau in dein Postfach.");
                    } catch (err) {
                      toast.error(err instanceof ApiError ? err.message : "Konnte den Link nicht senden.");
                    }
                  }}
                >
                  Passwort per E-Mail einrichten
                </Button>
              </Card>
            )}
          </div>

          {/* Die Gefahrenzone steht quer unter beiden Spalten — sie gehört zu
              keiner von beiden und soll auch nicht zwischen zwei harmlose
              Karten geraten. Ihr Inhalt legt sich bei Platz nebeneinander
              (Erklärung links, Bestätigung rechts), statt eine Karte über die
              volle Breite mit einem kurzen Feld am linken Rand zu füllen.
              Kein justify-between: Die Karte ist @3xl/konto:col-span-2, wird
              also auf `weit`-Monitoren (≥1680 px, bis zu 1600 px Inhalts-
              breite seit dem 18.08.) selbst sehr breit — das Auseinander-
              drücken riss dort einen ~350 px breiten Leerraum zwischen
              Erklärung und Passwortfeld auf (Tims Screenshot 19.08.). Text
              und Formular gehören zusammen gelesen; der übrige Platz bleibt
              jetzt hinter dem Button statt mittendrin.
              items-start statt items-end: Die Zeile richtete sich bisher an
              der UNTERKANTE aus, aber die Erklärung ist mal zwei, mal drei
              Zeilen lang (abhängig von der Kartenbreite) — das Feld hing
              dadurch je nach Breite an einer anderen Stelle des Fließtexts,
              nie an der Überschrift (Tims zweiter Befund 19.08., „manchmal
              komisch positioniert"). Oben ausgerichtet liegt „Aktuelles
              Passwort" unabhängig vom Textumbruch immer auf Höhe von „Konto
              löschen". */}
          <Card className="border-destructive/30 p-6 @3xl/konto:col-span-2">
            <div className="@3xl/konto:flex @3xl/konto:items-start @3xl/konto:gap-8">
              <div className="@3xl/konto:max-w-xl">
                <h2 className="font-semibold text-destructive">Konto löschen</h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  Löscht dein Konto und alle zugehörigen Daten (Themen, Treffer, Abos) unwiderruflich.
                  {hasPassword
                    ? " Zur Bestätigung brauchst du dein aktuelles Passwort."
                    : perPasskey
                      ? " Zur Bestätigung fragt dein Passkey einmal nach."
                      : " Zur Bestätigung meldest du dich einmal frisch mit Apple an."}
                </p>
              </div>
              {/* justify-end hier war seit dem justify-between-Fix oben schon
                  wirkungslos: Diese Zeile ist @3xl/konto:shrink-0, hat also nie
                  mehr Breite als ihre Kinder brauchen — kein Rest zum Verteilen. */}
              <div className="mt-4 flex flex-wrap items-end gap-3 @3xl/konto:mt-0 @3xl/konto:shrink-0">
                {hasPassword ? (
                  <div className="w-full max-w-xs space-y-1.5 @3xl/konto:w-64">
                    <Label htmlFor="delete-password">Aktuelles Passwort</Label>
                    <PasswordInput
                      id="delete-password"
                      value={deletePassword}
                      onChange={(e) => setDeletePassword(e.target.value)}
                      autoComplete="current-password"
                    />
                  </div>
                ) : !appleMoeglich && !perPasskey ? (
                  <p className="text-sm text-muted-foreground @3xl/konto:max-w-xs">
                    Die Apple-Bestätigung funktioniert nur in der App — oder richte dir oben
                    zuerst ein Passwort ein.
                  </p>
                ) : null}
                <Button
                  variant="danger"
                  onClick={() => setDeleteOpen(true)}
                  disabled={(hasPassword ? !deletePassword : !(appleMoeglich || perPasskey)) || deleteMutation.isPending}
                >
                  {deleteMutation.isPending ? "Lösche…" : hasPassword ? "Konto löschen"
                    : perPasskey ? "Mit Passkey bestätigen & löschen" : "Mit Apple bestätigen & löschen"}
                </Button>
              </div>
            </div>
          </Card>
        </div>
      </div>

      {/* Pflicht-Links für Handy-Web und App (der Seiten-Fuß ist mobil aus):
          über den Konto-Tab jederzeit in zwei Tipps erreichbar. Darüber die
          Abgrenzung zur Stadt — in der App ist der Konto-Tab die einzige Stelle,
          an der ein Fuß überhaupt steht (App-Store-Guideline 5.2). */}
      <p className="mt-8 text-balance text-center text-xs leading-relaxed text-muted-foreground desk:hidden">
        Ratslotse ist ein privates Bürgerprojekt und kein Angebot der Stadt Oldenburg.
      </p>
      <p className="mt-2 text-center text-xs text-muted-foreground desk:hidden">
        <a href="/impressum" className="hover:text-foreground">Impressum</a>
        {" · "}
        <a href="/datenschutz" className="hover:text-foreground">Datenschutz</a>
        {" · "}
        <a href="/changelog" className="hover:text-foreground">Changelog</a>
        {" · "}
        <a href="/barrierefreiheit" className="hover:text-foreground">Barrierefreiheit</a>
        {" · "}
        <a href="/docs" className="hover:text-foreground">Technik-Doku</a>
      </p>

      <ConfirmDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        title="Konto endgültig löschen?"
        description="Diese Aktion kann nicht rückgängig gemacht werden. Dein Konto und alle zugehörigen Daten (Themen, Treffer, Abos) werden dauerhaft gelöscht."
        confirmLabel="Endgültig löschen"
        variant="danger"
        onConfirm={() => deleteMutation.mutate()}
      />
    </div>
  );
}

/** Anzeigename setzen/ändern — auch für Apple-Konten und Alt-Bestand, die
 *  bei der Registrierung keinen angeben konnten. Speist die persönliche
 *  Ansprache auf der Übersicht und in Benachrichtigungs-Mails. */
/**
 * „E-Mail-Adresse" — Anzeige, Wechsel, schwebende Bestätigung.
 *
 * Der Wechsel ist zweistufig: Passwort jetzt, Bestätigungslink an die neue
 * Adresse. Solange er schwebt, zeigt die Karte KEIN Formular mehr, sondern den
 * Stand samt Ausweg — sonst stünden zwei widersprüchliche Angebote
 * nebeneinander („ändern" und „wird gerade geändert").
 *
 * Ohne Mail-Versand (dev, feature, Browsertests) gilt der Wechsel sofort; die
 * Antwort sagt, was passiert ist, und die Meldung richtet sich danach.
 */
/** Bestätigt dieses Konto Löschen und Adresswechsel mit einem Passkey? Nur
 *  ohne Passwort, mit mindestens einem Passkey und wenn Apple hier nicht geht
 *  (dieselbe Liste wie die Karte „Passkeys“, also kein zweiter Abruf). */
function usePerPasskey(hatPasswort: boolean, mitPasskeys: boolean, appleHier: boolean): boolean {
  const { data } = useQuery({
    queryKey: ["konto-passkeys"], queryFn: kontoPasskeysLaden, enabled: mitPasskeys && !hatPasswort,
  });
  return !hatPasswort && mitPasskeys && !appleHier && (data?.passkeys.length ?? 0) > 0;
}

function EmailCard() {
  const { user, refresh } = useAuth();
  const [neu, setNeu] = useState("");
  const [passwort, setPasswort] = useState("");
  const hatPasswort = user?.has_password !== false;
  const [appleMoeglich, setAppleMoeglich] = useState(false);
  useEffect(() => setAppleMoeglich(appleSignInAvailable()), []);
  const perPasskey = usePerPasskey(hatPasswort, useFeature("passkey-anmeldung"), !!user?.apple_linked && appleMoeglich);
  const schwebend = user?.pending_email ?? null;

  const wechseln = useMutation({
    mutationFn: async () => {
      if (hatPasswort) {
        return api.post<User>("/account/change-email", {
          new_email: neu.trim(),
          current_password: passwort,
        });
      }
      if (perPasskey) {
        return api.post<User>("/account/change-email", { new_email: neu.trim(), passkey: await passkeyBestaetigung() });
      }
      const token = await appleIdentityToken();
      if (!token) throw new ApiError(400, "Apple-Bestätigung abgebrochen.");
      return api.post<User>("/account/change-email", {
        new_email: neu.trim(),
        apple_identity_token: token,
      });
    },
    onSuccess: async (u) => {
      // Zwei Ausgänge, zwei Sätze: Ohne Mail-Versand ist die Adresse schon
      // umgeschrieben, sonst ist erst ein Link unterwegs.
      toast.success(
        u.pending_email
          ? `Bestätigungslink an ${u.pending_email} unterwegs.`
          : "E-Mail-Adresse geändert.",
      );
      setNeu("");
      setPasswort("");
      await refresh();
    },
    onError: (err) => {
      const m = passkeyMeldung(err);
      if (m) toast.error(err instanceof ApiError ? err.message : m || "Adresse konnte nicht geändert werden.");
    },
  });

  const erneut = useMutation({
    mutationFn: () => api.post("/auth/resend-verification"),
    onSuccess: () => toast.success("Bestätigungslink erneut gesendet."),
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Senden fehlgeschlagen."),
  });

  const abbrechen = useMutation({
    mutationFn: () => api.del("/account/change-email"),
    onSuccess: async () => {
      toast.success("Der Wechsel wurde abgebrochen.");
      await refresh();
    },
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Abbrechen fehlgeschlagen."),
  });

  return (
    <Card className="p-6">
      <h2 className="font-semibold text-foreground">E-Mail-Adresse</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        Damit meldest du dich an, und dorthin gehen Benachrichtigungen.
      </p>
      <p className="mt-3 text-sm font-medium text-foreground">{user?.email}</p>

      {schwebend ? (
        <div className="mt-4 rounded-xl border border-primary/20 bg-primary/[0.06] p-4">
          <p className="text-sm text-foreground">
            Link und Code an <span className="font-medium">{schwebend}</span> unterwegs,
            beide 24 Stunden gültig. Bis du bestätigst, bleibt alles bei der
            bisherigen Adresse.
          </p>
          <CodeEingabe onBestaetigt={async () => {
            toast.success("Deine neue E-Mail-Adresse ist bestätigt.");
            await refresh();
          }} className="mt-3" />
          <div className="mt-3 flex flex-wrap gap-4">
            <button
              type="button"
              onClick={() => erneut.mutate()}
              disabled={erneut.isPending}
              className="text-sm font-medium text-primary hover:underline disabled:opacity-60"
            >
              {erneut.isPending ? "Senden…" : "Erneut senden"}
            </button>
            <button
              type="button"
              onClick={() => abbrechen.mutate()}
              disabled={abbrechen.isPending}
              className="text-sm font-medium text-muted-foreground hover:underline disabled:opacity-60"
            >
              {abbrechen.isPending ? "Wird abgebrochen…" : "Wechsel abbrechen"}
            </button>
          </div>
        </div>
      ) : hatPasswort || appleMoeglich || perPasskey ? (
        <form
          onSubmit={(e: React.FormEvent) => {
            e.preventDefault();
            wechseln.mutate();
          }}
          className="mt-4 space-y-4"
        >
          <div>
            <Label htmlFor="neue-email">Neue E-Mail-Adresse</Label>
            <Input
              id="neue-email"
              type="email"
              className="mt-1"
              value={neu}
              onChange={(e) => setNeu(e.target.value)}
              required
              autoComplete="email"
              placeholder="name@example.org"
            />
          </div>
          {hatPasswort && (
            <div>
              <Label htmlFor="email-passwort">Aktuelles Passwort</Label>
              <PasswordInput
                id="email-passwort"
                className="mt-1"
                value={passwort}
                onChange={(e) => setPasswort(e.target.value)}
                required
                autoComplete="current-password"
              />
              <p className="mt-1.5 text-xs text-muted-foreground">
                Wir fragen danach, damit niemand über eine offen liegende Sitzung
                deine Adresse ändern kann.
              </p>
            </div>
          )}
          <Button
            type="submit"
            variant="secondary"
            disabled={wechseln.isPending || !neu.trim() || (hatPasswort && !passwort)}
          >
            {wechseln.isPending ? "Wird geändert…" : "Adresse ändern"}
          </Button>
        </form>
      ) : (
        /* Apple-Konto ohne eigenes Passwort, im Browser: Hier gibt es keine
           Möglichkeit, sich frisch auszuweisen — in der App schon. */
        <p className="mt-4 text-sm text-muted-foreground">
          Dieses Konto meldet sich mit Apple an. Ändere die Adresse in der
          iOS-App, oder richte über „Passwort vergessen“ zuerst ein Passwort ein.
        </p>
      )}
    </Card>
  );
}

function DisplayNameCard() {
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
  return (
    <Card className="p-6">
      <h2 className="font-semibold text-foreground">Anzeigename</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        So sprechen wir dich auf der Übersicht und in E-Mails an. Leer lassen geht nicht.
      </p>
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
        <Button type="submit" variant="secondary" disabled={save.isPending || !name.trim()}>
          {save.isPending ? "Speichern…" : "Speichern"}
        </Button>
      </form>
    </Card>
  );
}
