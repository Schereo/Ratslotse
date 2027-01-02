import type { Metadata, Viewport } from "next";
import { Inter, Bricolage_Grotesque } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";
import { EARLY_AUTH_SCRIPT } from "@/lib/early-auth";
import { EARLY_DATA_SCRIPT } from "@/lib/early-data";
import { EARLY_LANDING_SCRIPT } from "@/lib/landing-wanted";
import { EARLY_THEME_SCRIPT } from "@/lib/theme";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
// Display-Schrift für Überschriften und Wortmarke — gibt der UI ihren Charakter.
const bricolage = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-display" });

export const metadata: Metadata = {
  metadataBase: new URL("https://ratslotse.de"),
  title: "Ratslotse — Oldenburger Ratsinformationen verständlich",
  description:
    "Ratslotse macht die Beschlüsse des Oldenburger Stadtrats durchsuchbar, vergleichbar und verständlich — mit Fragen in eigenen Worten, Themen-Seiten, Karten und Analysen.",
  applicationName: "Ratslotse",
  manifest: "/manifest.json",
  // No title, description or address here: a page without an `openGraph` of its
  // own takes this object whole, and until 12/2026 a shared word search or
  // budget page announced the home page and named its address. Left out, Next
  // fills title and description in from the page's own.
  openGraph: { type: "website", locale: "de_DE", siteName: "Ratslotse" },
  // Großes Vorschaubild (1200×630) statt Mini-Thumbnail — das Bild selbst
  // kommt per Datei-Konvention aus app/twitter-image.png.
  twitter: { card: "summary_large_image" },
};

export const viewport: Viewport = {
  // Statusleiste folgt dem System-Farbschema und passt so zur Topbar der App.
  // Bewusst die KARTEN-Farbe (--card), nicht der Seitenhintergrund: Die
  // MobileTopbar steht auf `bg-card/95` und reicht bis unter die Statusleiste —
  // mit dem Hintergrundton lag darüber ein sichtbar hellerer Streifen (29a P9).
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#101b28" },
  ],
  width: "device-width",
  initialScale: 1,
  // Extend the page into the iOS safe areas so env(safe-area-inset-*) reports
  // real values — required for the bottom nav to clear the home indicator.
  viewportFit: "cover",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="de" className={`${inter.variable} ${bricolage.variable}`} suppressHydrationWarning>
      <head>
        {/* First of all: light or dark, before the first paint (lib/theme.ts). */}
        <script dangerouslySetInnerHTML={{ __html: EARLY_THEME_SCRIPT }} />
        {/* Wer ist da? Jede Seite fragt das als Erstes — hier startet der
            Abruf schon, während das JS noch lädt (lib/early-auth.ts; dort
            auch, warum kein <link rel="preload">). Auf dem Telefon spart das
            eine volle Netzlaufzeit vor allem anderen. Dass dabei genau EINE
            Anfrage rausgeht, prüft der Browsertest 01-auth. */}
        <script dangerouslySetInnerHTML={{ __html: EARLY_AUTH_SCRIPT }} />
        {/* The analysis pages: their data likewise (lib/early-data.ts). */}
        <script dangerouslySetInnerHTML={{ __html: EARLY_DATA_SCRIPT }} />
        {/* Die Fluchttür `/?start=1` merkt sich der Browser schon hier, nicht
            erst nach dem Hydrieren (lib/landing-wanted.ts). */}
        <script dangerouslySetInnerHTML={{ __html: EARLY_LANDING_SCRIPT }} />
      </head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
