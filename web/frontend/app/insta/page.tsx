import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { connection } from "next/server";
import { ArrowRight, ChevronRight, type LucideIcon, MessageCircleQuestion, Search } from "lucide-react";
import { heuteBerlin } from "@/components/archiv";
import { RechtlicherFuss } from "@/components/auth-shell";
import { BrandMark } from "@/components/brand";
import { Harbour } from "@/components/insta/harbour";
import { WordRide } from "@/components/insta/word-ride";
import { ClosingCTA } from "@/components/landing-cta";
import { Mascot } from "@/components/mascot";
import { currentSession } from "@/lib/council-session";
import { loadArchiveSessions, loadTrendWord } from "@/lib/page-data";
import { formatDate } from "@/lib/utils";

/**
 * `/insta` — where the link in our Instagram profile leads: the harbour of our
 * films, and one card per film with what it shows. The word can be tried right
 * here. A new film gets a card (and a short address in next.config.mjs, if it
 * says one).
 *
 * The pictures (`public/insta/`) are frames of the films, rendered from the
 * Blender scene; the bridge is a model after the old Cäcilienbrücke.
 */
export const metadata: Metadata = {
  title: "Neu bei Ratslotse",
  description: "Was unsere Videos zeigen, zum Ausprobieren: Cäcilienbrücke, Wortsuche und Ratssitzung.",
  robots: { index: false, follow: true },
};

/** The words above the field, first the one of the film. */
const WORDS = ["Fahrrad", "Hund", "Hafen", "Grünkohl"];

/** One film: its picture, what the page behind it answers. Plain links: the
 *  two short addresses are redirects. */
function FilmCard({ href, picture, title, text }: { href: string; picture: string; title: string; text: string }) {
  return (
    <a href={href} className="group block overflow-hidden rounded-2xl border border-border bg-card shadow-sm transition-transform duration-tipp ease-out-strong active:scale-[0.985]">
      <span className="relative block aspect-[4/3] overflow-hidden">
        <Image src={picture} alt="" fill sizes="(min-width: 1024px) 560px, 100vw"
          className="object-cover transition-transform duration-buehne ease-out-strong [@media(hover:hover)]:group-hover:scale-[1.03]" />
      </span>
      <span className="flex items-center gap-4 p-4 sm:p-5">
        <span className="min-w-0 flex-1">
          <span className="block font-display text-xl font-bold leading-tight tracking-tight text-foreground">{title}</span>
          <span className="mt-1 block text-quelle text-muted-foreground">{text}</span>
        </span>
        <span aria-hidden className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground transition-transform duration-fluss ease-out-strong [@media(hover:hover)]:group-hover:translate-x-1">
          <ArrowRight className="h-5 w-5" />
        </span>
      </span>
    </a>
  );
}

function MoreRow({ href, icon: Icon, title }: { href: string; icon: LucideIcon; title: string }) {
  return (
    <li className="border-t border-border/60 first:border-t-0">
      <Link href={href} prefetch={false} className="group flex min-h-14 items-center gap-3.5 px-4 hover:bg-accent sm:px-5">
        <Icon aria-hidden className="h-5 w-5 shrink-0 text-primary" />
        <span className="min-w-0 flex-1 font-semibold text-foreground">{title}</span>
        <ChevronRight aria-hidden className="h-4 w-4 shrink-0 text-muted-foreground group-hover:text-primary" />
      </Link>
    </li>
  );
}

export default async function Page() {
  // Not at build time: without an answer there, the first visitor after a
  // release got the page without the word search. The answers themselves are cached.
  await connection();
  const [archive, first] = await Promise.all([loadArchiveSessions("Rat", null), loadTrendWord(WORDS[0])]);
  const session = currentSession(archive?.sessions ?? [], heuteBerlin());
  return (
    <div className="min-h-screen bg-background lg:grid lg:grid-cols-[minmax(0,460px)_minmax(0,1fr)]">
      <header className="relative isolate h-[29rem] max-h-[74svh] min-h-80 lg:sticky lg:top-0 lg:h-screen lg:max-h-none">
        <Harbour />
        <div className="absolute inset-0 bg-gradient-to-b from-[hsl(212_70%_14%/0.6)] via-[hsl(212_70%_14%/0.25)] via-35% to-transparent to-55%" />
        <div className="relative px-5 pt-[calc(1.25rem+env(safe-area-inset-top))] text-white lg:px-9 lg:pt-9">
          <Link href="/" className="inline-flex items-center gap-2.5">
            <BrandMark />
            <span className="font-display text-lg font-bold tracking-tight">Ratslotse</span>
          </Link>
          <h1 className="mt-4 font-display text-[38px] font-extrabold leading-[1.04] tracking-tight winzig:text-[33px] lg:mt-7 lg:text-[52px]">Neu bei Ratslotse</h1>
          <p className="mt-2 max-w-[19rem] text-pretty text-quelle font-medium lg:text-lg">Der Oldenburger Stadtrat, verständlich und mit Quellen.</p>
        </div>
        {/* The water runs into the page. */}
        <svg aria-hidden viewBox="0 0 390 28" preserveAspectRatio="none" className="absolute inset-x-0 -bottom-px h-7 w-full text-background lg:hidden">
          <path fill="currentColor" d="M0 14c32-15 65-15 97 0s65 15 98 0 65-15 97 0 66 15 98 0v14H0z" />
        </svg>
      </header>
      <div className="px-4 pb-[calc(1.5rem+env(safe-area-inset-bottom))] pt-2 lg:px-10 lg:py-10">
        <main className="mx-auto max-w-xl space-y-4 lg:space-y-6">
          <FilmCard href="/bruecke" picture="/insta/bridge.webp" title="Wann ist die Cäcilienbrücke fertig?" text="Der Plan von heute und was seit 2013 geschah" />
          {first && <WordRide first={first} words={WORDS} />}
          <FilmCard href="/sitzung" picture="/insta/session.webp" title="Die Ratssitzung, kurz erklärt"
            text={session ? `Rat am ${formatDate(session.session_date)} mit ${session.items} Punkten` : "Jeder Punkt in wenigen Sätzen"} />
          <section className="hh-tafel flex items-center gap-3 rounded-2xl border border-border bg-background p-4 sm:p-5">
            <Mascot regung="nickt" decorative className="-my-2 -ml-2 h-24 w-24 flex-none winzig:h-20 winzig:w-20" />
            <div className="min-w-0">
              <h2 className="font-display text-xl font-bold leading-tight tracking-tight text-foreground">Dein Thema im Rat?</h2>
              <p className="mb-3 mt-1 text-quelle text-muted-foreground">Folge ihm und bekomm Bescheid.</p>
              <ClosingCTA />
            </div>
          </section>
          <ul className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
            <MoreRow href="/suche" icon={Search} title="Beschlüsse suchen" />
            <MoreRow href="/" icon={MessageCircleQuestion} title="Was Ratslotse sonst kann" />
          </ul>
        </main>
        <RechtlicherFuss />
      </div>
    </div>
  );
}
