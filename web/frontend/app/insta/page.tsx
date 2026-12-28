import type { Metadata } from "next";
import { ChevronRight } from "lucide-react";
import { heuteBerlin } from "@/components/archiv";
import { AuthShell } from "@/components/auth-shell";
import { currentSession } from "@/lib/council-session";
import { loadArchiveSessions } from "@/lib/page-data";
import { formatDate } from "@/lib/utils";

/**
 * `/insta` — where the link in our Instagram profile leads: what the films are
 * about, one tap each, all of it readable without an account. A new film gets
 * a line here (and a short address in next.config.mjs, if it says one).
 */
export const metadata: Metadata = {
  title: "Links aus unseren Videos | Ratslotse",
  description: "Was unsere Videos zeigen, zum Nachlesen: Cäcilienbrücke, Wortsuche und Ratssitzung.",
  robots: { index: false, follow: true },
};

export const revalidate = 600;

export default async function Page() {
  const session = currentSession((await loadArchiveSessions("Rat", null))?.sessions ?? [], heuteBerlin());
  const links = [
    { href: "/bruecke", title: "Cäcilienbrücke", text: "Wann sie fertig wird und was seit 2013 geschah" },
    { href: "/analyse", title: "Dein Wort im Rat", text: "Wie oft es seit 2007 auf der Tagesordnung stand" },
    { href: "/sitzung", title: "Ratssitzung", text: session
      ? `Rat am ${formatDate(session.session_date)}: ${session.items} Punkte, kurz erklärt` : "Jeder Punkt kurz erklärt" },
    { href: "/suche", title: "Beschlüsse suchen", text: "Alles, was der Rat seit 2006 entschieden hat" },
    { href: "/", title: "Was Ratslotse sonst kann", text: "Themen verfolgen, Fragen stellen" },
  ];
  return (
    <AuthShell title="Ratslotse">
      <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
        Der Oldenburger Stadtrat, verständlich und mit Quellen.
      </p>
      <ul className="-mx-2 mt-4">
        {links.map(({ href, title, text }) => (
          <li key={href} className="border-t border-border/60 first:border-t-0">
            {/* Plain links: two of the addresses are redirects. */}
            <a href={href} className="group flex items-center gap-3 rounded-lg px-2 py-3 hover:bg-accent">
              <span className="min-w-0 flex-1">
                <span className="block font-semibold text-foreground">{title}</span>
                <span className="mt-0.5 block text-sm text-muted-foreground">{text}</span>
              </span>
              <ChevronRight aria-hidden className="h-4 w-4 shrink-0 text-muted-foreground group-hover:text-primary" />
            </a>
          </li>
        ))}
      </ul>
    </AuthShell>
  );
}
