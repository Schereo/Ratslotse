"use client";

// Reiter-Gerüst — gebaut für die Haushalts-Bereichsseite, seit 09/2026 auch
// unter dem Wahlabend (Ergebnis · Wahlbereiche · Kandidat*innen), deshalb
// hier unter ui/ und mit eigener Beschriftung je Verwendung.
//
// Warum Reiter und nicht einfach untereinander: Die Seite beantwortet drei
// verschiedene Fragen — was der Bereich ist und kostet, was am Jahresende
// wirklich daraus wurde, und woher wir das wissen. Als eine Rolle ist das auf
// 375 px eine sehr lange Strecke, an deren Ende die Quellenangaben stehen, die
// kaum jemand sucht, während der Vergleich Plan/Ist mittendrin untergeht.
//
// Was NICHT hinter einen Reiter gehört: der Brutto/Netto-Umschalter. Er ist
// das Lehrstück der Seite (der Grund, warum „größter Bereich" und „teuerster
// Bereich" nicht dasselbe sind) und steht deshalb im Überblick, also im ersten
// Blick. Ein Reiter „Alle Bereiche", hinter dem er verschwindet, wäre eine
// Aufräum-Entscheidung mit inhaltlichem Preis.
//
// Kein Zustand in der URL: Ein Reiterwechsel per `router.replace` setzt in
// Next die Scrollposition zurück — man tippt oben auf einen Reiter und landet
// wieder oben, nachdem man gerade gescrollt hatte. Der Reiter ist eine
// Ansichts-Einstellung, kein Ort.
//
// Bedienung nach WAI-ARIA (Tabs mit manueller Aktivierung): Pfeiltasten
// wandern, Pos1/Ende springen, Auswahl per Tastendruck. Nur der aktive Reiter
// liegt im Tab-Fokus (`tabIndex`), sonst hangelt man sich mit Tab durch alle.

import { useEffect, useRef } from "react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

/** `count`: eine Zahl hinter der Beschriftung (Punkt-Seite: „Unterlagen 30").
 *  `icon`: ein Zeichen davor — für alle Reiter einer Leiste oder für keinen. */
export type Reiter<T extends string> = { id: T; label: string; count?: number; icon?: LucideIcon };

export function ReiterLeiste<T extends string>({ reiter, aktiv, onChange, label, className, knopf, zeichen }: {
  reiter: Reiter<T>[];
  aktiv: T;
  onChange: (id: T) => void;
  /** Was die Leiste umschaltet — für Screenreader (`aria-label`). */
  label: string;
  className?: string;
  /** Klassen für jeden Reiter, etwa `min-h-11` auf einer Seite fürs Telefon. */
  knopf?: string;
  /** Klassen für die Zeichen (`icon`), etwa um sie erst ab einer Breite zu
   *  zeigen: Je Reiter kosten sie 21 px. */
  zeichen?: string;
}) {
  const leiste = useRef<HTMLDivElement>(null);
  // Der aktive Reiter gehört ins Bild: Auf 375 px passen fünf Reiter (die
  // Stichwahl nach der Wahl) nicht nebeneinander, und ein Link mit
  // `?ansicht=hochrechnung` öffnete die Leiste mit dem gewählten Reiter
  // außerhalb des Blicks. Nur waagerecht — die Seite selbst bleibt stehen.
  useEffect(() => {
    const innen = leiste.current;
    const huelle = innen?.parentElement;
    const knopf = innen?.querySelector<HTMLElement>(`#reiter-${CSS.escape(aktiv)}`);
    if (!huelle || !knopf) return;
    // Über die Bildschirmlage, nicht `offsetLeft` — das misst gegen den
    // nächsten positionierten Vorfahren, und das ist nicht die Leiste.
    const versatz = knopf.getBoundingClientRect().left - huelle.getBoundingClientRect().left + huelle.scrollLeft;
    const links = versatz - 8;
    const rechts = versatz + knopf.getBoundingClientRect().width + 8;
    if (links < huelle.scrollLeft) huelle.scrollLeft = links;
    else if (rechts > huelle.scrollLeft + huelle.clientWidth) huelle.scrollLeft = rechts - huelle.clientWidth;
  }, [aktiv]);

  function taste(e: React.KeyboardEvent<HTMLButtonElement>, i: number) {
    const schritt = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    let ziel: number | null = null;
    if (schritt) ziel = (i + schritt + reiter.length) % reiter.length;
    if (e.key === "Home") ziel = 0;
    if (e.key === "End") ziel = reiter.length - 1;
    if (ziel === null) return;
    e.preventDefault();
    onChange(reiter[ziel].id);
    // Der neue Reiter bekommt den Fokus mit — sonst bedient die Tastatur eine
    // Auswahl, die sie nicht mehr sieht.
    const knoepfe = leiste.current?.querySelectorAll("button");
    knoepfe?.[ziel]?.focus();
  }

  return (
    // Scrollzeile statt Umbruch: Vier Reiter passen auf 375 px nicht in eine
    // Zeile, und eine umgebrochene Reiterleiste liest sich als zwei Leisten.
    <div className={cn("scrollbar-none -mx-1 overflow-x-auto px-1", className)}>
      <div
        ref={leiste}
        role="tablist"
        aria-label={label}
        className="flex w-max min-w-full items-stretch gap-0.5 border-b border-border"
      >
        {reiter.map((r, i) => {
          const an = r.id === aktiv;
          const Icon = r.icon;
          return (
            <button
              key={r.id}
              type="button"
              role="tab"
              id={`reiter-${r.id}`}
              aria-selected={an}
              aria-controls={`tafel-${r.id}`}
              tabIndex={an ? 0 : -1}
              onClick={() => onChange(r.id)}
              onKeyDown={(e) => taste(e, i)}
              className={cn(
                "whitespace-nowrap border-b-2 px-3 py-2.5 text-[13px] transition-colors",
                an
                  ? "border-primary font-semibold text-primary"
                  : "border-transparent text-foreground/70 hover:text-foreground",
                knopf,
              )}
            >
              {Icon && <Icon aria-hidden className={cn("mr-1.5 inline-block h-[15px] w-[15px] align-[-2.5px]", !an && "text-muted-foreground", zeichen)} />}
              {r.label}
              {r.count != null && <span className="ml-1 text-xs font-normal text-muted-foreground">{r.count}</span>}
            </button>
          );
        })}
      </div>
    </div>
  );
}

/** Die zugehörige Tafel. `tabIndex={0}`, weil ihr Inhalt scrollbar sein kann
 *  und sonst mit der Tastatur nicht erreichbar wäre. */
export function ReiterTafel({ id, aktiv, children, className, bleibt = false }: {
  id: string;
  aktiv: string;
  children: React.ReactNode;
  className?: string;
  /** Auch geschlossen im Dokument: für Suchmaschinen, Sprungziele und den
   *  Druck. Ohne das zeichnet die Tafel nur ihren offenen Inhalt. */
  bleibt?: boolean;
}) {
  if (id !== aktiv && !bleibt) return null;
  return (
    <div
      role="tabpanel"
      id={`tafel-${id}`}
      aria-labelledby={`reiter-${id}`}
      tabIndex={0}
      className={cn("rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring", className, id !== aktiv && "hidden print:block")}
    >
      {children}
    </div>
  );
}
