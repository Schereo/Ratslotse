import type { Metadata } from "next";
import Link from "next/link";
import { BrandMark } from "@/components/brand";
import { BackLink } from "@/components/back-link";
import { KONTAKT_EMAIL, KONTAKT_MAILTO } from "@/lib/kontakt";
import { KopfKontoLink } from "@/components/kopf-konto-link";

export const metadata: Metadata = {
  alternates: { canonical: "/barrierefreiheit" },
  title: "Erklärung zur Barrierefreiheit – Ratslotse",
  description: "Wie barrierefrei Ratslotse ist, was noch fehlt und wie du Barrieren meldest.",
};

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-t border-border pt-6">
      <h2 className="text-lg font-semibold text-foreground">{title}</h2>
      <div className="mt-2 space-y-2 leading-relaxed text-muted-foreground">{children}</div>
    </section>
  );
}

/**
 * Erklärung zur Barrierefreiheit (Design „App-Store-Release", Abschnitt ⑨).
 *
 * Bewusst eine Selbsteinschätzung und keine Konformitätsbehauptung: Es gab
 * keine externe Prüfung, und eine behauptete WCAG-Konformität wäre schlimmer
 * als eine ehrliche Lückenliste. Der Meldeweg ist der eigentliche Zweck der
 * Seite — er ist billiger als jede Prüfung und bringt echte Befunde.
 */
export default function BarrierefreiheitPage() {
  return (
    <div className="min-h-screen bg-background">
      <header className="border-b border-border pt-[env(safe-area-inset-top)]">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-3 px-5 py-4">
          <div className="flex items-center gap-3">
            <BackLink />
            <Link href="/" className="flex items-center gap-2"><BrandMark /><span className="sr-only font-semibold text-foreground sm:not-sr-only">Ratslotse</span></Link>
          </div>
          <KopfKontoLink />
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-5 py-10">
        <h1 className="text-3xl font-bold tracking-tight text-foreground">Erklärung zur Barrierefreiheit</h1>
        <p className="mt-3 leading-relaxed text-muted-foreground">
          Ratslotse soll für alle nutzbar sein, die wissen wollen, was der Stadtrat beschließt. Diese Erklärung gilt
          für die Website ratslotse.de und die App für iPhone und iPad. Sie ist eine Selbsteinschätzung des
          Betreibers — eine externe Prüfung hat es bisher nicht gegeben.
        </p>

        <div className="mt-6 space-y-6">
          <Section title="Stand">
            <p>
              Angestrebt wird der Standard WCAG 2.2 Stufe AA. Nach eigener Einschätzung ist Ratslotse{" "}
              <strong className="text-foreground">weitgehend konform</strong>: Die im nächsten Abschnitt genannten
              Einschränkungen sind bekannt und nicht behoben. Diese Erklärung wurde am 13. August 2026 erstellt und
              zuletzt am 17. November 2026 überprüft.
            </p>
          </Section>

          <Section title="Wie geprüft wurde">
            <p>
              Geprüft wurden rund 30 Seiten der Website (öffentliche und angemeldete), jeweils im hellen und im dunklen Modus:
              automatisch mit dem Prüfwerkzeug axe-core gegen WCAG 2.2 AA, dazu von Hand ein Durchlauf nur mit der
              Tastatur, eine Darstellung bei 320 Pixel Breite und bei 200 % Textgröße. Die gefundenen Mängel bei
              Kontrasten, Link-Kennzeichnung, Tippflächen, Seitenstruktur und verdecktem Tastatur-Fokus sind
              behoben. Seitdem läuft dieselbe automatische Prüfung bei jeder Änderung am Code mit. Ein Test mit
              Screenreadern durch Betroffene steht noch aus.
            </p>
          </Section>

          <Section title="Was umgesetzt ist">
            <ul className="list-disc space-y-1 pl-5">
              <li>Bedienung vollständig per Tastatur, mit sichtbarem Fokusring auf jedem interaktiven Element und einem „Zum Inhalt springen“-Link.</li>
              <li>Sprache der Seite ausgezeichnet (<code className="rounded bg-muted px-1 py-0.5 text-[13px]">lang=&quot;de&quot;</code>), Überschriften in einer sinnvollen Reihenfolge, Bedienelemente mit Namen für Screenreader.</li>
              <li>Heller und dunkler Modus mit geprüften Kontrasten; Farbe ist nie der einzige Träger einer Information (Ergebnisse tragen zusätzlich Text, Parteien zusätzlich ein Label, Links im Fließtext sind unterstrichen).</li>
              <li>Klick- und Tippflächen sind mindestens 24 × 24 Pixel groß (Ausnahmen unten).</li>
              <li>Bewegungen und Animationen richten sich nach der Systemeinstellung „Bewegung reduzieren“ — die Lotti-Szenen, Aufbau-Animationen und das automatische Scrollen halten dann still.</li>
              <li>Text lässt sich per Browser- bzw. Systemeinstellung vergrößern, ohne dass Inhalte verloren gehen; die Layouts sind auf 320 px Breite ausgelegt.</li>
              <li>Keine Zeitbegrenzung, kein automatisches Abspielen von Ton oder Video, kein Blinken. Die Videos zu Neuerungen starten erst auf Klick; ihr Ton lässt sich abschalten, und was zu sehen ist, steht als Untertitel im Bild.</li>
            </ul>
          </Section>

          <Section title="Bekannte Einschränkungen">
            <ul className="list-disc space-y-1 pl-5">
              <li>
                <strong>Stadtkarte:</strong> Die Karte ist im Kern eine visuelle Darstellung. Alle Beschlüsse darauf
                sind auch über Suche und Themenlisten ohne Karte erreichbar, die Karte selbst ist aber nur
                eingeschränkt per Tastatur und Screenreader bedienbar.
              </li>
              <li>
                <strong>Diagramme in der Analyse:</strong> Balken- und Verlaufsgrafiken haben eine Textzusammenfassung,
                aber noch keine vollständige Tabellenalternative für jeden Wert.
              </li>
              <li>
                <strong>Grafiken im Haushaltsbereich:</strong> Sehr kleine Abschnitte der Balkengrafiken und die
                Punkte der Schritt-Navigation sind schmaler als 24 Pixel, weil ihre Breite den Betrag abbildet. Jeder
                Abschnitt hat einen Namen für Screenreader und ist per Tastatur erreichbar; die Schritte stehen
                zusätzlich als Liste im Wegweiser.
              </li>
              <li>
                <strong>Amtliche Originaldokumente:</strong> Die verlinkten PDFs stammen aus dem Ratsinformationssystem
                der Stadt Oldenburg. Auf deren Barrierefreiheit habe ich keinen Einfluss; Ratslotse bereitet ihren
                Inhalt aber als Text auf, der ohne PDF lesbar ist.
              </li>
              <li>
                <strong>KI-Antworten</strong> entstehen automatisch. Sprache und Länge schwanken; eine
                Leichte-Sprache-Fassung gibt es nicht, wohl aber zu jedem Beschluss eine kurze Erklärung in
                Alltagssprache („Lotti erklärt&apos;s einfach“).
              </li>
            </ul>
          </Section>

          <Section title="Barriere melden">
            <p>
              Wenn dir etwas begegnet, das du nicht bedienen oder nicht lesen kannst, schreib mir — mit einem Satz,
              worum es ging und womit du unterwegs warst (Screenreader, Vergrößerung, Tastatur, Gerät). So hilfst du
              mir am schnellsten, Barrieren zu beseitigen.
            </p>
            <p>
              <a href={KONTAKT_MAILTO} className="textlink">{KONTAKT_EMAIL}</a>
              {" · "}
              <Link href="/hilfe" className="textlink">Kontaktformular (ohne Anmeldung)</Link>
              {" · "}
              in der App: Konto → Feedback
            </p>
            <p>Ich antworte in der Regel innerhalb weniger Tage.</p>
          </Section>

          <Section title="Rechtlicher Rahmen">
            <p>
              Ratslotse ist ein privates, nicht-kommerzielles Bürgerprojekt einer Einzelperson und kein Angebot einer
              öffentlichen Stelle. Die Anforderungen des Barrierefreiheitsstärkungsgesetzes (BFSG) richten sich an
              Wirtschaftsakteure und sehen für Kleinstunternehmen Ausnahmen vor; ob und in welchem Umfang sie hier
              greifen, ist nicht abschließend geklärt. Diese Erklärung erscheint deshalb freiwillig — der Anspruch,
              nutzbar zu sein, hängt nicht davon ab, ob ein Gesetz ihn erzwingt.
            </p>
          </Section>
        </div>

        <footer className="mt-12 border-t border-border pt-6 text-sm text-muted-foreground">
          <Link href="/impressum" className="textlink">Impressum</Link>
          {" · "}
          <Link href="/datenschutz" className="textlink">Datenschutz</Link>
          {" · "}
          <Link href="/" className="hover:text-foreground">Startseite</Link>
        </footer>
      </main>
    </div>
  );
}
