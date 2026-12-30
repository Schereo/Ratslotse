"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { MailWarning } from "lucide-react";
import { ApiError } from "@/lib/api";
import { entwurfZiel } from "@/lib/draft";
import { useWeiterSuffix, zielNachAnmeldung } from "@/lib/public-routes";
import { pruefeZugangslink, zugangAusLoginSuche } from "@/lib/zugangslink";
import { useAuth } from "@/lib/auth";
import { Button, Input, PasswordInput } from "@/components/ui";
import { AuthShell } from "@/components/auth-shell";
import { MitgebrachteFrage, useMitgebrachteFrage } from "@/components/landing/carried-question";
import { AppleSignInButton } from "@/components/apple-sign-in-button";
import {
  OderTrenner, PasskeyHinweis, PasskeyKnopf, passkeyMeldung, usePasskeyLoginPlace, type PasskeyNote,
} from "@/components/passkey-knopf";
import { useEarlyInput } from "@/lib/use-early-input";
import { usePasskeyAutofill } from "@/lib/use-passkey-autofill";
import { cn } from "@/lib/utils";
import { ZugangslinkDialog } from "@/components/zugangslink-dialog";
// Aus lib/, nicht aus dem Assistenten: Für eine Konstante kam sonst sein
// ganzes Modul (gut 90 KB Quelltext) auf die Anmeldeseite.
import { ONBOARDING_NEEDS_LOGIN_EVENT } from "@/lib/onboarding-state";

export default function LoginPage() {
  const { user, loading, login, loginPerLink, loginWithPasskey } = useAuth();
  const passkeyPlace = usePasskeyLoginPlace();
  const [passkeyBusy, setPasskeyBusy] = useState(false);
  const [passkeyNote, setPasskeyNote] = useState<PasskeyNote | null>(null);
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const ready = useEarlyInput({ email: setEmail, password: setPassword });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [linkHinweis, setLinkHinweis] = useState("");
  const [zugangDialog, setZugangDialog] = useState<{
    token: string;
    ziel: string;
    displayName: string | null;
    email: string | null;
  } | null>(null);
  const [zugangBusy, setZugangBusy] = useState(false);
  const [zugangFehler, setZugangFehler] = useState("");
  const zugangGeprueft = useRef(false);
  const zugangEinloesenRef = useRef(false);
  // Seit 26a führt der Willkommens-Auftakt hierher — wer von dort kommt, ist
  // gerade zum ersten Mal da und wäre mit „Willkommen zurück" falsch begrüßt.
  const weiter = useWeiterSuffix();
  const frage = useMitgebrachteFrage();
  const [firstRun, setFirstRun] = useState(false);
  useEffect(() => {
    const check = () => {
      try {
        setFirstRun(!!localStorage.getItem("ratslotse.onboarding.step")
          && !localStorage.getItem("ratslotse.onboarding.done"));
      } catch { /* Speicher gesperrt — dann eben die neutrale Begrüßung */ }
    };
    check();
    window.addEventListener(ONBOARDING_NEEDS_LOGIN_EVENT, check);
    return () => window.removeEventListener(ONBOARDING_NEEDS_LOGIN_EVENT, check);
  }, []);

  // Ein Anmeldelink in `?weiter=` oder direkt als `?ml=` (lib/zugangslink.ts):
  // Token sofort aus der Adresszeile räumen, unverbindlich prüfen und über den
  // Bestätigungsdialog mit kurzem Countdown + Abbruch einlösen (F20).
  useEffect(() => {
    if (loading || zugangGeprueft.current) return;
    zugangGeprueft.current = true;
    const gefunden = zugangAusLoginSuche(window.location.search);
    if (!gefunden) return;
    window.history.replaceState(window.history.state, "", gefunden.sauberLoginUrl);
    // Wer bereits angemeldet ist, wechselt nicht still das Konto.
    if (user) return;
    pruefeZugangslink(gefunden.token).then(
      (vorschau) => {
        if (vorschau.valid) {
          setZugangDialog({
            token: gefunden.token,
            ziel: gefunden.ziel,
            displayName: vorschau.display_name,
            email: vorschau.email,
          });
        } else {
          setLinkHinweis("Dieser Anmeldelink ist abgelaufen oder gilt nicht mehr. Melde dich einfach wie gewohnt an.");
        }
      },
      (err) => {
        if (!(err instanceof ApiError && err.status === 404)) {
          setLinkHinweis("Der Anmeldelink konnte gerade nicht geprüft werden. Melde dich bitte wie gewohnt an.");
        }
      },
    );
  }, [loading, user]);

  const zugangBestaetigen = async () => {
    if (!zugangDialog || zugangEinloesenRef.current) return;
    zugangEinloesenRef.current = true;
    setZugangBusy(true);
    setZugangFehler("");
    try {
      await loginPerLink(zugangDialog.token);
      const ziel = zugangDialog.ziel;
      setZugangDialog(null);
      router.replace(ziel);
    } catch (err) {
      setZugangFehler(err instanceof ApiError ? err.message : "Anmeldung über den Link fehlgeschlagen.");
    } finally {
      zugangEinloesenRef.current = false;
      setZugangBusy(false);
    }
  };

  const zugangAbbrechen = () => {
    if (zugangBusy || zugangEinloesenRef.current) return;
    setZugangDialog(null);
    setZugangFehler("");
  };

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setPasskeyNote(null);
    setBusy(true);
    try {
      await login(email, password);
      // Design 29a (P8): Wer mitten in einer Frage rausgeflogen ist, kommt
      // genau dorthin zurück — das Feld holt seinen Text dann selbst ab. Der
      // geretteten Arbeit gebührt der Vorrang vor `?weiter=`; letzteres bringt
      // die zurück, die von einem geteilten Beschluss aus hergefunden haben.
      router.replace(entwurfZiel() ?? zielNachAnmeldung());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Anmeldung fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  };

  // Passkeys, die das Gerät schon hat, schlägt der Browser im E-Mail-Feld vor.
  const vorschlag = usePasskeyAutofill({
    active: passkeyPlace !== null && !loading && !user && !busy && !passkeyBusy && !zugangDialog,
    onPicked: () => { setError(""); setPasskeyNote(null); setPasskeyBusy(true); },
    onSignedIn: () => router.replace(entwurfZiel() ?? zielNachAnmeldung()),
    onError: (err) => {
      const text = passkeyMeldung(err);
      setPasskeyNote(text ? { text } : null);
      setPasskeyBusy(false);
    },
  });

  const mitPasskeyAnmelden = async () => {
    vorschlag.stop();
    setError("");
    setPasskeyNote(null);
    setPasskeyBusy(true);
    try {
      await loginWithPasskey();
      router.replace(entwurfZiel() ?? zielNachAnmeldung());
    } catch (err) {
      const text = passkeyMeldung(err);
      if (text) setPasskeyNote({ text });
      // Abgebrochen, und auf diesem Gerät war noch nie einer in Gebrauch:
      // meist, weil es keinen gibt.
      else if (passkeyPlace === "second") {
        setPasskeyNote({ muted: true, text: "Noch keinen Passkey? Melde dich mit E-Mail und Passwort an, danach kannst du einen anlegen." });
      }
    } finally {
      setPasskeyBusy(false);
    }
  };

  const passkeyKnopf = passkeyPlace && (
    <>
      <PasskeyKnopf label="Mit Passkey anmelden" busy={passkeyBusy} onClick={mitPasskeyAnmelden}
        variant={passkeyPlace === "first" ? "primary" : "secondary"} />
      <PasskeyHinweis note={passkeyNote} />
    </>
  );

  return (
    <>
      <AuthShell title="Moin!" pose="wave">
        <p className="mt-3 text-sm text-muted-foreground">
          {firstRun
            ? "Erstelle nur noch dein Konto, dann richten wir Ratslotse gemeinsam ein."
            : frage
              ? "Melde dich an, dann bekommst du die Antwort mit Quellen."
            : weiter
              // Kam man über einen Link auf eine Seite mit Konto-Pflicht, sagte
              // die Anmeldung bis 10/2026 nur „Willkommen zurück" — wer noch
              // gar kein Konto hatte, erfuhr nicht, warum er hier stand.
              ? "Für diese Seite brauchst du ein Konto. Melde dich an — danach geht es genau dort weiter."
              : "Willkommen zurück — melde dich an, um fortzufahren."}
        </p>
        {weiter && !firstRun && (
          <p className="mt-1.5 text-sm text-muted-foreground">
            Noch kein Konto?{" "}
            <Link href={`/register${weiter}`} className="font-medium textlink">Kostenlos registrieren</Link>
          </p>
        )}
        <MitgebrachteFrage frage={frage} />
        {linkHinweis && (
          <div role="status" className="mt-4 flex items-start gap-2.5 rounded-xl border border-border bg-muted/60 px-3.5 py-3 text-sm text-foreground">
            <MailWarning className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
            <p className="min-w-0 leading-relaxed">{linkHinweis}</p>
          </div>
        )}
        <div className="mt-6">
          {/* RL-1001: Apple steht immer an erster Stelle (nur in der App sichtbar). */}
          <AppleSignInButton label="Mit Apple anmelden" />
          {/* Passkey vor E-Mail und Passwort (Tim 11.11.2026: zu Passkey oder
              Apple lenken), wo auf diesem Gerät schon einer benutzt wurde.
              Apple bleibt davor, wo es ihn gibt — in der App. */}
          {passkeyPlace === "first" && (
            <>
              <div className="mt-3">{passkeyKnopf}</div>
              <OderTrenner text="oder mit E-Mail" />
            </>
          )}
        </div>
        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label htmlFor="email" className="mb-1 block text-sm font-medium text-foreground">E-Mail</label>
            {/* Kein autoFocus: Das statische HTML trägt das Attribut, der Browser
                setzt es schon beim Parsen — die Tastatur klappte damit noch vor
                React auf, auf dem Gerät sogar über dem Willkommens-Auftakt. */}
            <Input id="email" type="email" className="h-11" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="username webauthn" />
          </div>
          <div>
            <label htmlFor="password" className="mb-1 block text-sm font-medium text-foreground">Passwort</label>
            <PasswordInput id="password" className="h-11" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <Button type="submit" variant={passkeyPlace === "first" ? "secondary" : "primary"} disabled={busy || !ready} className={cn("h-11 w-full", !ready && "disabled:opacity-100")}>
            {busy ? "Anmelden…" : "Anmelden"}
          </Button>
        </form>
        <p className="mt-4 text-center text-sm">
          <Link href="/forgot-password" className="text-muted-foreground hover:text-foreground hover:underline">
            Passwort vergessen?
          </Link>
        </p>
        {passkeyPlace === "second" && (
          <>
            <OderTrenner text="oder" />
            {passkeyKnopf}
          </>
        )}
        {/* Beim ersten Start ist „Registrieren" der wahrscheinliche Weg, nicht
            die Fußnote — deshalb dort als eigener Knopf statt als Textlink. */}
        {firstRun ? (
          <Link
            href={`/register${weiter}`}
            className="mt-4 flex h-11 w-full items-center justify-center rounded-xl border border-primary/30 bg-primary/[0.06] text-sm font-medium text-primary transition-colors hover:bg-primary/10"
          >
            Neu hier? Konto erstellen
          </Link>
        ) : (
          <p className="mt-3 text-center text-sm text-muted-foreground">
            Noch kein Konto?{" "}
            <Link href={`/register${weiter}`} className="font-medium textlink">
              Registrieren
            </Link>
          </p>
        )}
        {/* RL-F08: Docs-Link gestrichen — bleibt über Landing + Footer erreichbar.
            Abgrenzung zur Stadt (Richtlinie 5.2) und „Hilfe" (Richtlinie 1.5)
            standen bis 15.08. hier in der Karte; sie stehen jetzt unter der
            Karte auf dem Hintergrund und gelten dort für alle Auth-Seiten
            (siehe AuthShell) — auf der Anmeldung, die in der App der erste
            Bildschirm überhaupt ist, genauso sichtbar wie vorher. */}
      </AuthShell>
      {zugangDialog && (
        <ZugangslinkDialog
          open
          displayName={zugangDialog.displayName}
          email={zugangDialog.email}
          busy={zugangBusy}
          fehler={zugangFehler}
          onBestaetigen={() => void zugangBestaetigen()}
          onAbbrechen={zugangAbbrechen}
        />
      )}
    </>
  );
}
