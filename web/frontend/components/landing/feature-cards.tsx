import Link from "next/link";
import { BarChart3, Bell, Landmark, MapPin, Search, Sparkles } from "lucide-react";
import { Reveal } from "@/components/reveal";
import { sucheHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

// Bento-Anordnung statt drei gleicher Spalten: `wide`-Karten spannen auf
// Desktop zwei Spalten (Zick-Zack 2-1 / 1-2 / 1-2), `hero` hebt das
// Killerfeature farblich heraus. RL-U08: jede Karte verlinkt auf ihr Ziel —
// der Login-Gate der App übernimmt, wenn noch kein Konto da ist.
const FEATURES = [
  { icon: Sparkles, title: "Frag den Rat", desc: "Stell deine Frage in eigenen Worten. Ratslotse findet passende Beschlüsse und antwortet mit Quellen.", href: "/fragen", wide: true, hero: true },
  { icon: Search, title: "Beschlüsse durchsuchen", desc: "Volltextsuche mit Filtern nach Fraktion, Themenfeld und Geldbeträgen — statt PDF-Wälzen.", href: "/council" },
  { icon: MapPin, title: "Themen & Karte", desc: "Orte, Straßen und Projekte verständlich beschrieben — und auf einer Stadtkarte, wo der Rat aktiv ist.", href: "/karte" },
  { icon: BarChart3, title: "Analyse", desc: "Sieh, wer Anträge stellt, wie oft der Rat uneinig ist, welche Summen beschlossen werden und welche Themen häufig vorkommen.", href: "/council?tab=analysis", wide: true },
  { icon: Landmark, title: "Amtliche Quelle", desc: "Alle Angaben stammen aus dem Ratsinformationssystem der Stadt. Zu jedem Eintrag findest du das Originaldokument.", href: "/docs" },
  { icon: Bell, title: "Benachrichtigungen", desc: "Lege Themen an und werde bei neuen Beschlüssen informiert — per Push oder E-Mail, sobald der Rat entscheidet.", href: "/topics", wide: true },
];

/** Was die Suche ohne Konto kann, steht auf der Karte, die dorthin führt: Die
 *  Filter gibt es erst mit Konto. */
const OFFENE_SUCHE = {
  href: sucheHref(),
  desc: "Ein Stichwort genügt, auch ohne Konto. Mit Konto filterst du nach Fraktion, Themenfeld und Betrag.",
};

/** Die Funktionskarten der Startseite.
 *
 *  `neu` (Schalter `startseite-suche`): „Beschlüsse durchsuchen" führt in die
 *  Suche ohne Konto statt zur Anmeldung, die Titel stehen unter einer eigenen
 *  Überschrift, und am Handy sitzt das Zeichen neben dem Text — sechs Karten
 *  untereinander waren dort zwei Bildschirme hoch. */
export function FeatureCards({ neu = false }: { neu?: boolean }) {
  const Titel = neu ? "h3" : "h2";
  return (
    <div className={cn("grid sm:grid-cols-2 sm:gap-6 lg:grid-cols-3", neu ? "gap-3" : "gap-6")}>
      {FEATURES.map((karte, i) => {
        const f = neu && karte.href === "/council" ? { ...karte, ...OFFENE_SUCHE } : karte;
        const Icon = f.icon;
        const card = (
          <div
            className={cn(
              "h-full rounded-xl border transition-[box-shadow,border-color] duration-200",
              neu ? "flex gap-3.5 p-4 sm:block sm:p-5" : "p-5",
              "[@media(hover:hover)_and_(pointer:fine)]:hover:border-primary/30 [@media(hover:hover)_and_(pointer:fine)]:hover:shadow-lifted",
              f.hero
                ? "border-primary/25 bg-gradient-to-br from-primary/[0.07] to-transparent"
                : "border-border bg-background",
            )}
          >
            <span
              className={cn(
                "flex h-10 w-10 items-center justify-center rounded-lg", neu && "flex-none",
                f.hero ? "bg-primary text-primary-foreground shadow-sm shadow-primary/30" : "bg-primary/10 text-primary",
              )}
            >
              <Icon className="h-5 w-5" />
            </span>
            <div>
              <Titel className={cn("font-semibold text-foreground", neu ? "sm:mt-3" : "mt-3")}>{f.title}</Titel>
              <p className={cn("mt-1 max-w-prose text-sm leading-relaxed text-muted-foreground", neu && "lg:text-balance")}>{f.desc}</p>
            </div>
          </div>
        );
        const linkClass = "block h-full rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2";
        return (
          <Reveal key={f.title} delay={i * 80} className={f.wide ? "lg:col-span-2" : undefined}>
            {/* /docs liegt außerhalb des App-Routers — plain <a>.
                prefetch={false}: Fast alle Ziele verlangen ein Konto. Ohne
                Konto führt der Klick zur Anmeldung, mit Konto leitet
                die Startseite ohnehin nach /dashboard um — vorgeladen
                wurde trotzdem für jede Karte das App-Gerüst. */}
            {f.href === "/docs"
              ? <a href={f.href} className={linkClass}>{card}</a>
              : <Link href={f.href} prefetch={false} className={linkClass}>{card}</Link>}
          </Reveal>
        );
      })}
    </div>
  );
}
