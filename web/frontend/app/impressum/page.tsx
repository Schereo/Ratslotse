import type { Metadata } from "next";
import Link from "next/link";
import { BrandMark } from "@/components/brand";
import { BackLink } from "@/components/back-link";
import { ANSCHRIFT, KONTAKT_EMAIL, KONTAKT_MAILTO } from "@/lib/kontakt";
import { RIS_BASE, RIS_HOST } from "@/lib/ris";
import { KopfKontoLink } from "@/components/kopf-konto-link";

export const metadata: Metadata = {
  alternates: { canonical: "/impressum" },
  title: "Impressum – Ratslotse",
  description: "Anbieterkennzeichnung und Kontakt für Ratslotse.",
};

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-t border-border pt-6">
      <h2 className="text-lg font-semibold text-foreground">{title}</h2>
      <div className="mt-2 space-y-2 leading-relaxed text-muted-foreground">{children}</div>
    </section>
  );
}

export default function ImpressumPage() {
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
        <h1 className="text-3xl font-bold tracking-tight text-foreground">Impressum</h1>

        {/* Steht bewusst vor allen Formalien: Ratslotse arbeitet mit städtischen
            Dokumenten und klingt nach Amtsstelle — wer hier landet, soll in der
            ersten Zeile lesen, dass die Stadt damit nichts zu tun hat
            (App-Store-Guideline 5.2 verlangt genau diese Klarstellung). */}
        <p className="mt-5 rounded-xl border border-border bg-muted/40 p-4 leading-relaxed text-muted-foreground">
          <span className="font-semibold text-foreground">Ratslotse ist ein privates Bürgerprojekt</span> und
          kein amtliches Angebot der Stadt Oldenburg. Es besteht keine Verbindung zur Stadtverwaltung, zum
          Stadtrat, zu einer Fraktion oder Partei; niemand von dort betreibt, beauftragt oder prüft dieses
          Angebot. Ratslotse bereitet ausschließlich die öffentlich zugänglichen Dokumente des
          Ratsinformationssystems auf — verbindlich sind allein die amtlichen Originale unter{" "}
          <a
            href={RIS_BASE}
            target="_blank"
            rel="noopener noreferrer"
            className="textlink"
          >
            {RIS_HOST}
          </a>
          .
        </p>

        <div className="mt-6 space-y-6">
          <Section title="Angaben gemäß § 5 DDG">
            <p>
              {ANSCHRIFT.name}<br />
              {ANSCHRIFT.street}<br />
              {ANSCHRIFT.city}<br />
              {ANSCHRIFT.country}
            </p>
          </Section>

          <Section title="Kontakt">
            <p>
              E-Mail:{" "}
              <a href={KONTAKT_MAILTO} className="textlink">{KONTAKT_EMAIL}</a>
            </p>
          </Section>

          <Section title="Inhaltlich verantwortlich gemäß § 18 Abs. 2 MStV">
            <p>{ANSCHRIFT.name} (Anschrift wie oben).</p>
          </Section>

          <Section title="Haftung für Inhalte">
            <p>
              Die Inhalte dieser Seiten wurden mit größter Sorgfalt erstellt; für Richtigkeit, Vollständigkeit und
              Aktualität kann jedoch keine Gewähr übernommen werden. Ratslotse bereitet öffentlich zugängliche
              Informationen aus dem Ratsinformationssystem der Stadt Oldenburg automatisiert auf — maßgeblich sind
              stets die amtlichen Originaldokumente. Als Diensteanbieter bin ich gemäß § 7 Abs. 1 DDG für eigene
              Inhalte nach den allgemeinen Gesetzen verantwortlich.
            </p>
          </Section>

          <Section title="Haftung für Links">
            <p>
              Diese Seite enthält Links zu externen Websites Dritter, auf deren Inhalte ich keinen Einfluss habe.
              Für die Inhalte der verlinkten Seiten ist stets der jeweilige Anbieter verantwortlich.
            </p>
          </Section>

          <Section title="Urheberrecht">
            <p>
              Die durch den Seitenbetreiber erstellten Inhalte unterliegen dem deutschen Urheberrecht. Inhalte und
              Rechte Dritter (z. B. Presseartikel) sind als solche gekennzeichnet und verbleiben bei deren Inhabern.
            </p>
            <p>
              Geräusche in den Videos unter „Neu bei Ratslotse“: Material Design sound resources, Google,{" "}
              <a href="https://creativecommons.org/licenses/by/4.0/deed.de" target="_blank" rel="noopener noreferrer" className="textlink">CC BY 4.0</a>
              , bearbeitet.
            </p>
          </Section>
        </div>

        <footer className="mt-12 border-t border-border pt-6 text-sm text-muted-foreground">
          <Link href="/datenschutz" className="textlink">Datenschutzerklärung</Link>
          {" · "}
          <Link href="/" className="hover:text-foreground">Startseite</Link>
        </footer>
      </main>
    </div>
  );
}
