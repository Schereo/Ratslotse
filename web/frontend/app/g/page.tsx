/**
 * Öffentliche Ansicht einer geteilten „Frag den Rat"-Antwort (Task 31):
 * ratslotse.de/g?t=<token> zeigt EXAKT die Antwort, die geteilt wurde.
 *
 * Server-Komponente mit dynamischer Metadata (Task 31b): Messenger-Crawler
 * (WhatsApp, Signal, Slack …) lesen og:title/description aus dem initialen
 * HTML ohne JavaScript — deshalb passiert der Snapshot-Fetch hier auf dem
 * Server.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { cache } from "react";
import { Sparkles } from "lucide-react";
import { BrandMark } from "@/components/brand";
import { ShareAktionen } from "@/components/share-aktionen";
import { GeteilteAntwort, type GeteilteAntwortDaten } from "@/components/geteilte-antwort";
import { Mascot } from "@/components/mascot";

export const dynamic = "force-dynamic";

type Share = GeteilteAntwortDaten;

const BACKEND = process.env.BACKEND_URL || "http://localhost:8000";

// `cache`: Metadaten und Seite fragen dasselbe Token ab — einmal je Aufruf
// statt zweimal. Reacts eigene fetch-Merkliste greift hier nicht, sie steigt
// bei einem fremden `signal` (der Zeitgrenze unten) aus; bis 11/2026 ging
// deshalb jeder Aufruf, auch jede Link-Vorschau, zweimal ans Backend.
const ladeShare = cache(async (token: string): Promise<Share | null> => {
  if (!token || token.length > 64) return null;
  try {
    const r = await fetch(`${BACKEND}/api/council/qa-share/${encodeURIComponent(token)}`,
      // Die geteilte Antwort IST der Seiteninhalt — großzügiger als die
      // Vorschau, aber nicht unbegrenzt (Node wartet sonst bis zu 300 s).
      { cache: "no-store", signal: AbortSignal.timeout(5000) });
    if (!r.ok) return null;
    return (await r.json()) as Share;
  } catch {
    return null;
  }
});

function fmtDatum(iso: string | null | undefined): string {
  if (!iso || iso.length < 10) return "";
  return `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}`;
}

type PageProps = { searchParams: Promise<{ t?: string }> };

export async function generateMetadata({ searchParams }: PageProps): Promise<Metadata> {
  const { t } = await searchParams;
  const share = await ladeShare(t ?? "");
  if (!share) {
    return { title: "Geteilte Antwort – Ratslotse", robots: { index: false } };
  }
  // V-08: Der geteilte Link ist das Schaufenster für Leute, die Ratslotse
  // noch nicht kennen — die Vorschau zeigt deshalb die FRAGE als Titel (nicht
  // den App-Namen) und als Text den ersten ganzen Satz der Antwort statt
  // eines Schnipsels, der mitten im Wort endet.
  // Zitatmarker putzen — „[8677]" sagt Empfängern nichts.
  // Ebenso die Auszeichnung: „von rund **25 Millionen …“ stand so im Messenger.
  const sauber = share.answer.replace(/\[[^\]\n]{1,160}\]/g, "").replace(/^\s*(?:#{1,6}|[-*])\s+/gm, "")
    .replace(/\*\*|`/g, "").replace(/\s+/g, " ").trim();
  const ersterSatz = (sauber.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? "").trim();
  const beschreibung = (ersterSatz.length >= 40 && ersterSatz.length <= 200
    ? ersterSatz
    : sauber.slice(0, 160).replace(/\s+\S*$/, "") + (sauber.length > 160 ? " …" : ""));
  const title = share.question.trim() || "Frag den Rat";
  const bild = { url: "/og-teilen.png", width: 1200, height: 630, alt: "Ratslotse — Frag den Rat" };
  return {
    title: `${title} – Ratslotse`,
    description: beschreibung,
    robots: { index: false }, // geteilte Inhalte nicht in Suchmaschinen sammeln
    openGraph: {
      title: title, description: beschreibung, siteName: "Ratslotse", type: "article",
      images: [bild],
    },
    twitter: { card: "summary_large_image", title: title, description: beschreibung,
      images: [bild.url] },
  };
}

export default async function GeteiltPage({ searchParams }: PageProps) {
  const { t } = await searchParams;
  const share = await ladeShare(t ?? "");
  return (
    <main className="mx-auto min-h-dvh w-full max-w-2xl px-4 py-8">
      <div className="flex items-center justify-between gap-3">
        <Link href="/" className="flex items-center gap-2">
          <BrandMark className="h-7 w-7" />
          <span className="font-display text-lg font-bold tracking-tight">Ratslotse</span>
        </Link>
        {/* prefetch={false}: /fragen verlangt ein Konto. Vorgeladen wurde für
            Empfänger*innen ohne Konto das ganze App-Gerüst (gut 100 KB JS),
            und der Klick führt dann doch zur Anmeldung. */}
        <Link href="/fragen" prefetch={false}
          className="inline-flex items-center gap-1.5 rounded-full bg-primary px-3.5 py-1.5 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90">
          <Sparkles className="h-3.5 w-3.5" aria-hidden /> Selbst den Rat fragen
        </Link>
      </div>
      {!share ? (
        /* Wie die 404: Lotti und zwei Wege weiter — bis 10/2026 stand hier ein
           einzelner Satz auf leerer Seite. */
        <div className="mt-10 flex flex-col items-center rounded-2xl border border-dashed border-border bg-card px-6 py-10 text-center">
          <Mascot regung="sucht" className="h-28 w-28" />
          <h1 className="mt-3 font-semibold">Diese geteilte Antwort gibt es nicht mehr.</h1>
          <p className="mt-1 max-w-sm text-sm text-muted-foreground">
            Der Link ist abgelaufen oder wurde gelöscht — du kannst dem Rat die Frage selbst stellen.
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-2">
            <Link href="/fragen" prefetch={false}
              className="inline-flex items-center gap-1.5 rounded-xl bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90">
              <Sparkles className="h-3.5 w-3.5" aria-hidden /> Selbst fragen
            </Link>
            <Link href="/"
              className="inline-flex items-center rounded-xl border border-border bg-card px-4 py-2 text-sm font-semibold text-foreground hover:bg-muted">
              Was ist Ratslotse?
            </Link>
          </div>
        </div>
      ) : (
        <>
          <h1 className="mt-8 ml-auto w-fit max-w-[85%] text-wrap rounded-2xl rounded-br-md border border-primary/20 bg-primary/5 px-4 py-2.5 font-sans text-[15px]">
            {share.question}
          </h1>
          {/* Die ganze Antwort, wie sie im Gespräch stand (Tim, 08.12.2026). */}
          <GeteilteAntwort share={share} />
          <ShareAktionen token={t ?? ""} />
          <p className="mt-4 text-hinweis text-muted-foreground">
            Automatische Antwort von „Frag den Rat" auf ratslotse.de, geteilt am {fmtDatum(share.created)} —
            Stand des Ratsinformationssystems zu diesem Zeitpunkt. Kann unvollständig sein; Quellen prüfen.
          </p>
        </>
      )}
    </main>
  );
}
