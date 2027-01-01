"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Clock, MailWarning } from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { darfAdmin } from "@/lib/rechte";
import { DesktopSidebar, MobileTopbar, MobileBottomNav, TABLEISTE_HOEHE } from "@/components/nav";
import { SlashSearchShortcut } from "@/components/keyboard-shortcuts";
import { GuidedTour } from "@/components/tour";
import { TourEinladung } from "@/components/tour-einladung";
import { CommandPalette } from "@/components/command-palette";
import { LottiAssistentin } from "@/components/assistentin";
import { FeedbackDialog } from "@/components/feedback";
import { BesuchErfassen } from "@/components/besuch-erfassen";
import { OnboardingTracker } from "@/components/onboarding";
import { BadgeCelebrator } from "@/components/badges";
import { OnboardingGate } from "@/components/onboarding-gate";
import { BackToTop } from "@/components/back-to-top";
import { ScrollMemory } from "@/components/scroll-memory";
import { PeekingChick } from "@/components/peeking-chick";
import { PublicShell } from "@/components/public-shell";
import { ShellSkeleton } from "@/components/shell-skeleton";
import { ShellPhaseContext } from "@/components/page-frame";
import { Button, Card, ErrorState, Input, Label, PasswordInput, Spinner, toast } from "@/components/ui";
import { CodeEingabe } from "@/components/code-eingabe";
import { MitgebrachteFrage, useMitgebrachteFrage } from "@/components/landing/carried-question";
import { SETUP_QUERY_KEY, holeSetupStand } from "@/lib/onboarding-setup";
import { KONTAKT_EMAIL, KONTAKT_MAILTO } from "@/lib/kontakt";
import { isUsable } from "@/lib/onboarding-state";
import { istOeffentlich, mitRuecksprung } from "@/lib/public-routes";
import { headFor, pendingTarget, rememberTarget } from "@/lib/return-target";
import { framesItself } from "@/lib/self-framed";
import { pruefeZugangslink, useZugangAusAdresseRaeumen, zugangAus } from "@/lib/zugangslink";
import { ZugangslinkDialog } from "@/components/zugangslink-dialog";
import { abmeldenAbholen, abmeldenMerken } from "@/lib/abmelden";
import { pageEndClass } from "@/lib/page-end";
import { cn } from "@/lib/utils";
import { breiteFuer, huellenKlasse } from "@/lib/vollbreit";
import type { User } from "@/lib/types";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, loading, authFehler, refresh, logout, loginPerLink } = useAuth();
  // Angemeldet und aus einer Mail mit Anmeldelink gekommen: Das Token hat hier
  // nichts mehr zu suchen (lib/zugangslink.ts).
  useZugangAusAdresseRaeumen(!!user);
  const router = useRouter();
  const abmelden = async () => {
    abmeldenMerken();
    await logout();
    router.replace("/login");
  };
  const pathname = usePathname();
  // Geteilte Detailseiten lassen sich ohne Konto lesen (s. lib/public-routes.ts).
  const oeffentlich = istOeffentlich(pathname);

  const needsVerify = !!user && !user.email_verified && !darfAdmin(user);
  // Alles, was nicht `active` ist und nicht auf die eigene Bestätigung wartet,
  // ist abgeschaltet. Bewusst über „nicht aktiv" statt über `status ===
  // "disabled"`: Ein Konto, das die Migration auf den eigenen Status nicht
  // erwischt hat, bliebe sonst ungesperrt sichtbar — ein unbekannter Wert
  // gehört auf die Sperrseite, nicht in die App.
  const gesperrt = !!user && !needsVerify && user.status !== "active" && !darfAdmin(user);
  const gated = needsVerify || gesperrt;

  // Solange das Konto gesperrt ist, hier auf die Bestätigung warten, statt eine
  // Seite neu laden zu lassen. Beim Warten auf die E-Mail im Sekundentakt: Das
  // ist der Tab, in dem registriert wurde, und die Bestätigung passiert in
  // aller Regel binnen einer Minute im Nachbartab. Die 30 s von früher hießen,
  // dass dieser Screen nach der Bestätigung noch eine halbe Minute stehenblieb.
  // Für ein deaktiviertes Konto bleibt der ruhige Takt.
  const queryClient = useQueryClient();
  // Confirmed here, after coming from the bell on a page: back to it, before
  // "Heute" and the assistant open up (lib/return-target.ts).
  const backToTarget = () => {
    const target = window.location.pathname === "/dashboard" ? pendingTarget() : null;
    if (target) router.replace(headFor(target));
  };
  useQuery({
    queryKey: ["me-poll"],
    queryFn: () => api.get<User>("/auth/me").then((u) => {
      if (isUsable(u)) backToTarget();
      refresh();
      // Sobald es freigegeben ist: den Stand des Assistenten gleich mitholen,
      // damit direkt das Einrichten steht und nicht erst „Heute" aufblitzt.
      if (u.email_verified && u.status === "active") {
        void queryClient.prefetchQuery({ queryKey: SETUP_QUERY_KEY, queryFn: holeSetupStand, retry: false });
      }
      return u;
    }),
    refetchInterval: needsVerify ? 3_000 : gesperrt ? 30_000 : false,
    enabled: gated,
  });

  // Anmeldelink aus einer Mail (lib/zugangslink.ts): Token sofort aus der
  // Adresszeile räumen, beim Server unverbindlich prüfen (`/api/auth/magic/preview`)
  // und im Bestätigungsdialog mit kurzem Countdown + Abbruch einlösen (F20).
  // `null` = noch nicht nachgesehen, `true` = Prüfung oder Dialog offen.
  const [zugangOffen, setZugangOffen] = useState<boolean | null>(null);
  const [zugangDialog, setZugangDialog] = useState<{
    token: string;
    displayName: string | null;
    email: string | null;
  } | null>(null);
  const [zugangBusy, setZugangBusy] = useState(false);
  const [zugangFehler, setZugangFehler] = useState("");
  const zugangGeprueft = useRef(false);
  const zugangEinloesenRef = useRef(false);

  useEffect(() => {
    if (loading || zugangGeprueft.current) return;
    zugangGeprueft.current = true;
    const zugang = user ? null : zugangAus(
      window.location.pathname + window.location.search + window.location.hash);
    if (!zugang) { setZugangOffen(false); return; }
    // Token sofort aus der Adresszeile entfernen, damit Kopieren, Neuladen
    // oder der Browser-Verlauf es nicht weitertragen.
    window.history.replaceState(window.history.state, "", zugang.ziel);
    setZugangOffen(true);
    pruefeZugangslink(zugang.token).then(
      (vorschau) => {
        if (vorschau.valid) {
          setZugangDialog({
            token: zugang.token,
            displayName: vorschau.display_name,
            email: vorschau.email,
          });
        } else {
          toast("Dieser Anmeldelink ist abgelaufen oder gilt nicht mehr.");
          setZugangOffen(false);
        }
      },
      (err) => {
        if (!(err instanceof ApiError && err.status === 404)) {
          toast("Der Anmeldelink konnte gerade nicht geprüft werden.");
        }
        setZugangOffen(false);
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
      setZugangDialog(null);
      setZugangOffen(false);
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
    setZugangOffen(false);
  };

  const zugangslinkModal = zugangDialog ? (
    <ZugangslinkDialog
      open
      displayName={zugangDialog.displayName}
      email={zugangDialog.email}
      busy={zugangBusy}
      fehler={zugangFehler}
      onBestaetigen={() => void zugangBestaetigen()}
      onAbbrechen={zugangAbbrechen}
    />
  ) : null;

  useEffect(() => {
    // `authFehler`: Der Server kam nicht an — das ist kein Abmelden. Der
    // Rauswurf hier traf bei jedem Deploy alle, die gerade eine Seite luden.
    if (loading || user || oeffentlich || authFehler || zugangOffen !== false) return;
    // Das Ziel mitnehmen, statt es zu verlieren: Wer aus einem Lesezeichen oder
    // einer angetippten Mitteilung auf „Meine Themen" kommt und sich anmelden
    // muss, landete danach stumpf auf dem Dashboard.
    const ziel = window.location.pathname + window.location.search;
    // A session from a mail („Ganze Tagesordnung ansehen"): the list with it
    // unfolded needs an account, the page of the session does not.
    const query = new URLSearchParams(window.location.search);
    if (window.location.pathname === "/council" && /^\d+$/.test(query.get("ksinr") ?? "")) {
      const top = query.get("top");
      router.replace(`/council/sitzung?ksinr=${query.get("ksinr")}${top ? `&top=${encodeURIComponent(top)}` : ""}`);
      return;
    }
    // Bewusst abgemeldet (lib/abmelden.ts): ohne Rücksprung.
    if (abmeldenAbholen()) { router.replace("/login"); return; }
    router.replace(ziel === "/dashboard" ? "/login" : mitRuecksprung("/login", ziel));
  }, [user, loading, router, oeffentlich, authFehler, zugangOffen]);

  // Ganzseitig laden: mittig statt oben. Ohne das klebte der Spinner am
  // oberen Rand — in der App halb hinter der Dynamic Island.
  // Solange das Konto gesperrt ist, gibt es die App-Hülle noch nicht: Topbar,
  // Suche und Bottom-Nav führen alle ins Leere, wenn man nichts darf. Der
  // Hinweis steht deshalb für sich, wie die Auth-Seiten davor.
  //
  // Ausnahme: die öffentlichen Detailseiten. Die liest jede:r ohne Konto — ein
  // unbestätigtes Konto sah bis 10/2026 dort trotzdem nur die Wand und damit
  // WENIGER als ein anonymer Besuch. Jetzt bekommt es dieselbe Seite, dazu
  // oben den Hinweis, was noch fehlt, und den Weg hinaus.
  if (gated && oeffentlich) {
    return (
      <PublicShell
        onAbmelden={() => void abmelden()}
        hinweis={<KontoHinweis verify={needsVerify} email={user!.pending_email ?? user!.email} />}
      >
        {children}
      </PublicShell>
    );
  }
  if (gated) {
    return (
      <div className="flex min-h-[100dvh] flex-col items-center justify-center bg-waves px-4 py-10">
        <div className="w-full max-w-sm">
          {needsVerify ? <VerifyNotice email={user!.email} onConfirmed={() => { backToTarget(); return refresh(); }} /> : <PendingNotice email={user!.email} />}
          {/* Der Weg hinaus. Bis 10/2026 fehlte er: Wer sich mit dem
              falschen Konto angemeldet hatte, kam von hier nirgends hin. */}
          <p className="mt-4 text-center">
            <button type="button" onClick={() => void abmelden()}
              className="text-sm font-medium text-muted-foreground underline-offset-4 hover:text-foreground hover:underline">
              Abmelden
            </button>
          </p>
        </div>
      </div>
    );
  }

  // Pages that render their content on the server (decision, session, item,
  // topic) draw their own frame until someone is signed in: on the server
  // this layout cannot know whether a guest is reading — the page can, from
  // the cookie (components/page-frame.tsx). The same element in both phases,
  // so nothing remounts when the check comes back without an account.
  if (!user && framesItself(pathname)) {
    return (
      <>
        <ShellPhaseContext.Provider value={loading ? "loading" : "guest"}>{children}</ShellPhaseContext.Provider>
        {zugangslinkModal}
      </>
    );
  }

  // Ohne Konto auf einer geteilten Detailseite: lesen lassen, statt zur
  // Anmeldung zu schicken. Die App-Hülle passt hier nicht — ihre Navigation
  // führt ausschließlich zu Seiten, die ein Konto verlangen.
  if (!loading && !user && oeffentlich) {
    return (
      <>
        <PublicShell>{children}</PublicShell>
        {zugangslinkModal}
      </>
    );
  }

  if (!loading && !user && authFehler) return <NichtErreichbar onRetry={refresh} />;

  // Design 29a (P3): Der erste Eindruck war ein Spinner auf weißem Grund — die
  // Marke verschwand ausgerechnet in der Sekunde, die zählt, und jeder App-Start
  // begann mit etwas, das aussah wie eine hängende Seite. Jetzt steht die Hülle
  // sofort (Logo, Navigations-Silhouette), nur der Inhalt füllt sich nach.
  if (loading || !user) {
    return (
      <>
        <ShellSkeleton />
        {zugangslinkModal}
      </>
    );
  }

  return (
    // `--rl-unten` steht HIER und nicht nur auf <main>: CSS-Variablen vererben
    // sich nach unten, und der schwebende Lotti-Knopf ist ein GESCHWISTER von
    // <main>. Am 21.09.2026 im Browsertest gemessen — er sah die Variable nicht
    // und lag auf dem Handy über dem Composer der Fragen-Seite.
    <div style={{ "--rl-unten": TABLEISTE_HOEHE } as React.CSSProperties}
      className="flex min-h-screen flex-col desk:flex-row">
      {/* Screenreader/Tastatur: direkt zum Inhalt, an Sidebar und Topbar vorbei. */}
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[100] focus:rounded-lg focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-foreground"
      >
        Zum Inhalt springen
      </a>
      {user && !gated && <BesuchErfassen userId={user.id} />}
      <SlashSearchShortcut />
      <GuidedTour />
      {/* Lotti lädt nach der Einrichtung zur Tour ein — statt jemanden auf
          einem vollen „Heute" stehen zu lassen. */}
      <TourEinladung />
      <CommandPalette />
      <FeedbackDialog />
      {/* useSearchParams braucht eine Suspense-Grenze (CSR-Bailout beim Prerender). */}
      <Suspense fallback={null}>
        <OnboardingTracker />
      </Suspense>
      {/* RL-U12: feiert neu verdiente Lotsen-Abzeichen — auf jeder Seite. */}
      <BadgeCelebrator />
      {/* 26a: richtet ein statt nur vorzustellen. Das Tor fragt den Server,
          ob die Einrichtung dran ist, und lädt den Assistenten erst dann. */}
      <OnboardingGate />
      {/* BackToTop liest useSearchParams (im Ratsgespräch ausgeblendet). */}
      <Suspense fallback={null}>
        <BackToTop />
      </Suspense>
      {/* Scroll-Position je Seite behalten (Tims iOS-Befund 12.08.). */}
      <Suspense fallback={null}>
        <ScrollMemory />
      </Suspense>
      <PeekingChick />
      <DesktopSidebar />
      <MobileTopbar />
      {/* Der Freiraum am Seitenende steht in lib/page-end.ts: Tab-Leiste plus
          so viel, dass das letzte Bedienelement über Lotti steht (12/2026).
          KEIN overflow-y-auto: Der Root ist min-h-screen, gescrollt wird immer
          am Window — ein overflow-Container, der nie selbst scrollt, macht
          nur jede sticky-Leiste in main wirkungslos (Composer 2①, RG-10-
          Sprungmarken, Analyse-/Quiz-Leisten klebten deshalb nie). */}
      {/* min-w-0: `main` liegt als Flex-Kind NEBEN der Seitenleiste. Ohne das
          gilt `min-width:auto`, und die Mindestbreite des längsten
          unumbrechbaren Inhalts (ein Beschluss-Titel in „Zuletzt angesehen")
          schiebt die ganze Seite auf. Auf dem iPad hochkant lief das Layout
          dadurch 1228 px breit bei 834 px Fenster — die Karten rechts waren
          abgeschnitten, die Seite ließ sich seitlich wegschieben. */}
      {/* Der Platzhalter unter dem Inhalt rechnet mit derselben Leistenhöhe wie
          die Leiste selbst (TABLEISTE_HOEHE aus components/nav.tsx) — vorher
          stand hier eine eigene Zahl, und genau solche zweiten Zahlen sind am
          16.08. auseinandergelaufen. Als Variable, nicht als Inline-Höhe: Die
          `desk:`-Klasse muss weiter gewinnen, wo es keine Leiste gibt. */}
      <main id="main" tabIndex={-1} style={{ "--rl-unten": TABLEISTE_HOEHE } as React.CSSProperties}
        className={cn("flex min-w-0 flex-1 flex-col outline-none", pageEndClass(pathname))}>
        {/* Design 11a: Inhalt läuft breiter (~1280 px statt 1024) — die Karten
            atmen wie im Mock; Text-Detailseiten begrenzen sich weiter selbst. */}
        {/* weit (21:9): Der 1280er-Deckel ließ auf Ultrawide-Monitoren den
            halben Schirm brachliegen (Tims Befund 18.08.). Seiten mit
            Lesetext deckeln sich weiterhin selbst — hier wächst nur der
            Rahmen, den z. B. die Fragen-Seite für ihre Spalten nutzt. */}
        {/* Das Seiten-Polster steht als `--rl-luft` da, statt nur als py-Klasse:
            Viewport-hohe Seiten (Fragen-Bühne) müssen es von ihrer Höhe
            abziehen und hatten dafür bisher eine eigene Zahl — die lief beim
            ersten Kopf-Umbau auseinander (s. fragen/view.tsx). */}
        {/* Wie breit, steht je Seite in lib/vollbreit.ts: randlos (Karten),
            bis 2200 px ab `ultra` (Seiten mit Spalten) oder wie bisher. */}
        <div className={huellenKlasse(breiteFuer(pathname))}>
          {children}
        </div>
        {/* Design 6a③: Der sticky Seiten-Footer entfällt — die Pflicht-Links
            sitzen jetzt im Sidebar-Fuß (Desktop) bzw. Burger-Menü (mobil),
            beides über den UserFooter in components/nav.tsx. */}
      </main>
      {/* Lotti als Assistentin: der schwebende Knopf und ihr Fenster.
          HIER und nicht je Seite — der Verlauf soll den Seitenwechsel
          überleben (components/assistentin/index.tsx). NACH dem Inhalt:
          Davor stand ihr Knopf in der Tab-Reihenfolge noch vor der ganzen
          Navigation — der zweite Tab-Druck landete bei Lotti. */}
      <LottiAssistentin />
      <MobileBottomNav />
    </div>
  );
}

function VerifyNotice({ email, onConfirmed }: { email: string; onConfirmed: () => Promise<void> | void }) {
  const { user, refresh } = useAuth();
  const frage = useMitgebrachteFrage();
  const [busy, setBusy] = useState(false);
  // Der Ausweg beim Tippfehler. Er steht HIER und nicht auf der Konto-Seite:
  // Diese Ansicht ersetzt die ganze App-Hülle, ein unbestätigtes Konto kommt
  // also gar nicht bis `/account`. Ohne diese Zeilen wäre eine vertippte
  // Adresse eine Sackgasse — Konto löschen und neu anlegen.
  const [aendern, setAendern] = useState(false);
  const [neu, setNeu] = useState("");
  const [passwort, setPasswort] = useState("");
  // A topic they brought along: the link in the mail opens another tab.
  useEffect(() => {
    const { pathname: here, search } = window.location;
    const sp = new URLSearchParams(search);
    if (here === "/topics" && sp.get("neu")) rememberTarget(here + search);
  }, []);
  // Wohin der Link zuletzt ging: die neue Adresse, sobald ein Wechsel schwebt.
  const zieladresse = user?.pending_email ?? email;
  // Unbestätigte Adresswechsel laufen nur über den Bestätigungslink (ohne
  // 6-stelligen Code) — das Code-Feld bleibt dann ausgeblendet.
  const nurLink = Boolean(user?.pending_email && !user.email_verified);
  const ohnePasswort = user?.has_password === false && !user?.apple_linked;

  const resend = async () => {
    setBusy(true);
    try {
      await api.post("/auth/resend-verification");
      toast.success("Bestätigungs-E-Mail wurde erneut gesendet.");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Senden fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  };

  const wechseln = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      // Ein Passkey-Konto hat kein Passwort — dort bestätigt der Passkey.
      const u = await api.post<{ pending_email?: string | null }>("/account/change-email", ohnePasswort
        ? { new_email: neu.trim(), passkey: await (await import("@/lib/passkey")).passkeyBestaetigung() }
        : { new_email: neu.trim(), current_password: passwort });
      toast.success(
        u.pending_email
          ? `Bestätigungslink an ${u.pending_email} unterwegs.`
          : "E-Mail-Adresse geändert.",
      );
      setAendern(false);
      setNeu("");
      setPasswort("");
      await refresh();
    } catch (err) {
      if ((err as { art?: string })?.art === "abgebrochen") return;
      toast.error(err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Adresse konnte nicht geändert werden.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="mx-auto mt-10 max-w-md p-8 text-center">
      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-blue-100">
        <MailWarning className="h-6 w-6 text-blue-600" />
      </div>
      <h1 className="mt-4 text-xl font-bold text-foreground">Bitte bestätige deine E-Mail</h1>
      <p className="mt-2 text-sm text-muted-foreground">
        {nurLink ? (
          <>
            Wir haben dir einen Bestätigungslink an <span className="font-medium">{zieladresse}</span> geschickt.
            Klick den Link in der E-Mail. Schau auch im Spam-Ordner nach.
          </>
        ) : (
          <>
            Wir haben dir einen Link und einen Code an <span className="font-medium">{zieladresse}</span> geschickt.
            Klick den Link oder gib den Code hier ein. Schau auch im Spam-Ordner nach.
          </>
        )}
      </p>
      <MitgebrachteFrage frage={frage} />
      {!nurLink && <CodeEingabe onBestaetigt={onConfirmed} className="mx-auto mt-5" />}
      {/* Der Screen wartet sichtbar mit: Sobald der Link im anderen Tab (oder
          auf dem Handy) geklickt ist, springt es hier von selbst weiter — ohne
          diesen Hinweis sieht die Seite aus, als wäre sie zu Ende. */}
      <div className="mt-5 flex items-center justify-center gap-2 text-sm text-muted-foreground">
        <Spinner /> Warten auf deine Bestätigung …
      </div>
      <Button onClick={resend} disabled={busy} variant="secondary" className="mt-5">
        {busy ? "Senden…" : "E-Mail erneut senden"}
      </Button>

      {aendern ? (
        <form onSubmit={wechseln} className="mt-6 space-y-3 text-left">
          <div>
            <Label htmlFor="verify-neue-email">Richtige E-Mail-Adresse</Label>
            <Input
              id="verify-neue-email"
              type="email"
              className="mt-1"
              value={neu}
              onChange={(e) => setNeu(e.target.value)}
              required
              autoComplete="email"
              placeholder="name@example.org"
            />
          </div>
          {!ohnePasswort && (
            <div>
              <Label htmlFor="verify-passwort">Dein Passwort</Label>
              <PasswordInput
                id="verify-passwort"
                className="mt-1"
                value={passwort}
                onChange={(e) => setPasswort(e.target.value)}
                required
                autoComplete="current-password"
              />
            </div>
          )}
          <div className="flex gap-2">
            <Button type="submit" variant="secondary" disabled={busy || !neu.trim() || (!ohnePasswort && !passwort)}>
              {busy ? "Wird geändert…" : "Adresse ändern"}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setAendern(false)} disabled={busy}>
              Abbrechen
            </Button>
          </div>
        </form>
      ) : (
        <button
          type="button"
          onClick={() => setAendern(true)}
          className="mt-4 text-sm font-medium text-primary hover:underline"
        >
          Falsche Adresse? Ändern
        </button>
      )}
    </Card>
  );
}

/** Der Streifen über einer öffentlichen Seite, solange das Konto noch nicht
 *  freigeschaltet ist. Er erklärt, warum hier keine Navigation steht, und
 *  führt zur Bestätigung — die liegt auf jeder Seite mit Konto-Pflicht. */
function KontoHinweis({ verify, email }: { verify: boolean; email: string }) {
  return (
    <div role="status" className="mb-6 flex items-start gap-3 rounded-xl border border-border bg-muted/60 px-4 py-3 text-sm">
      {verify
        ? <MailWarning className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden />
        : <Clock className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />}
      <p className="min-w-0 text-foreground [overflow-wrap:anywhere]">
        {verify ? (
          <>
            Bestätige noch deine E-Mail-Adresse (<span className="font-medium">{email}</span>) —
            dann kannst du Themen anlegen und dich benachrichtigen lassen.{" "}
            <Link href="/dashboard" className="font-medium textlink">Zur Bestätigung</Link>
          </>
        ) : (
          <>
            Dein Konto ist derzeit deaktiviert. Diese Seite kannst du trotzdem lesen.{" "}
            <a href={KONTAKT_MAILTO} className="font-medium textlink">{KONTAKT_EMAIL}</a>
          </>
        )}
      </p>
    </div>
  );
}

/** Das Konto wurde von einem Admin abgeschaltet (`status: "disabled"`).

    Bis 09/2026 war das ein Umkehrschluss — `pending` trotz bestätigter
    Adresse. Jetzt sagt der Status es selbst. */
function PendingNotice({ email }: { email: string }) {
  // Auf dev (SIGNUP_REQUIRES_APPROVAL) beginnt jedes neue Konto als `disabled`
  // und wartet auf die Freischaltung — „deaktiviert" klänge dort nach Strafe.
  const freischaltung = process.env.NEXT_PUBLIC_RATSLOTSE_ENV === "dev";
  return (
    <Card className="mx-auto mt-10 max-w-md p-8 text-center">
      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-amber-100">
        <Clock className="h-6 w-6 text-amber-600" />
      </div>
      <h1 className="mt-4 text-xl font-bold text-foreground">
        {freischaltung ? "Konto wartet auf Freischaltung" : "Konto ist deaktiviert"}
      </h1>
      <p className="mt-2 text-sm text-muted-foreground">
        {freischaltung ? (
          <>
            Dein Konto <span className="font-medium">{email}</span> ist angelegt. Diese
            Testumgebung schaltet neue Konten von Hand frei — das kann etwas dauern.
          </>
        ) : (
          <>
            Dein Konto <span className="font-medium">{email}</span> ist derzeit deaktiviert.
            Wenn du meinst, dass das ein Irrtum ist, melde dich gern.
          </>
        )}
      </p>
      {/* Die Adresse steht hier direkt statt als Verweis aufs Impressum: Wer
          gesperrt ist, sieht nur noch diese eine Karte — ihn von dort erst
          suchen zu schicken, ist genau der falsche Moment. */}
      <a
        href={KONTAKT_MAILTO}
        className="mt-4 inline-block text-sm font-medium text-primary hover:underline"
      >
        {KONTAKT_EMAIL}
      </a>
    </Card>
  );
}


/** Der Server antwortet nicht — beim ersten Laden, also bevor klar ist, wer
 *  hier ist. Statt der Anmeldung (die genauso wenig ankäme) ein Weg zurück:
 *  nochmal fragen, und im Hintergrund alle 10 s von selbst. */
function NichtErreichbar({ onRetry }: { onRetry: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const versuchen = async () => {
    setBusy(true);
    try { await onRetry(); } finally { setBusy(false); }
  };
  useEffect(() => {
    const t = setInterval(() => { void onRetry(); }, 10_000);
    const an = () => { void onRetry(); };
    window.addEventListener("online", an);
    return () => { clearInterval(t); window.removeEventListener("online", an); };
  }, [onRetry]);
  return (
    <div className="flex min-h-[100dvh] flex-col items-center justify-center bg-waves px-4 py-10">
      <div className="w-full max-w-sm">
        <ErrorState
          title="Ratslotse antwortet gerade nicht"
          hint="Meist ist das nach einer Minute vorbei — zum Beispiel, wenn gerade ein Update eingespielt wird. Wir versuchen es von selbst weiter."
          onRetry={() => void versuchen()}
          busy={busy}
        />
      </div>
    </div>
  );
}
