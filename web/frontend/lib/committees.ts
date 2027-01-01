import {
  Baby, Building2, Bus, ClipboardList, Coins, Drama, Gavel, Globe, GraduationCap,
  Hammer, HeartHandshake, HeartPulse, Landmark, Laptop, Leaf, Recycle, Trophy, Users, type LucideIcon,
} from "lucide-react";

// Kurznamen für die (langen) Oldenburger Gremiennamen — eine Funktion, überall
// (Design 19a). Amtliche Namen wie „Ausschuss für Wirtschaftsförderung,
// Digitalisierung und internationale Zusammenarbeit" sprengen jede Karte, jedes
// Chip, jedes Dropdown. `shortCommittee` bildet sie auf eine knappe, sinntragende
// Kurzform ab — der volle Name bleibt im title/aria-label und (auf Karten) als
// Unterzeile erhalten. Nie stumpf nach n Zeichen abschneiden.

// Die Oldenburger Gremienliste ist endlich (~15 aktuell + ein paar historische
// Umbenennungen). Gepflegte Tabelle zuerst, Heuristik nur als Fallback.
const SHORT: Record<string, string> = {
  "Rat": "Rat",
  "Rat der Stadt Oldenburg": "Rat",
  "Rat der Stadt Oldenburg (Oldb)": "Rat",
  "Verwaltungsausschuss": "Verwaltungsausschuss",
  "Ausschuss für Allgemeine Angelegenheiten": "Allgemeine Angelegenheiten",
  "Ausschuss für Finanzen und Beteiligungen": "Finanzen & Beteiligungen",
  "Ausschuss für Integration und Migration": "Integration & Migration",
  "Ausschuss für Stadtgrün, Umwelt und Klima": "Stadtgrün & Klima",
  "Ausschuss für Stadtplanung und Bauen": "Stadtplanung & Bauen",
  "Ausschuss für Wirtschaftsförderung, Digitalisierung und internationale Zusammenarbeit": "Wirtschaft & Digitales",
  "Betriebsausschuss Abfallwirtschaftsbetrieb": "Abfallwirtschaft",
  "Betriebsausschuss Eigenbetrieb Gebäudewirtschaft und Hochbau": "Betrieb Gebäudewirtschaft",
  "Jugendhilfeausschuss": "Jugendhilfe",
  "Kulturausschuss": "Kultur",
  "Schulausschuss": "Schule",
  "Sozialausschuss": "Soziales",
  // Seit der Wahlperiode 2026–2031 (erste Sitzungen 11/2026).
  "Ausschuss für Gesundheit und Soziales": "Gesundheit & Soziales",
  "Sportausschuss": "Sport",
  "Verkehrsausschuss": "Verkehr",
  // historische Umbenennungen (Bestand seit 2018)
  "Ausschuss für Umwelt, Grünflächen und Klimaschutz": "Umwelt & Klima",
  "Ausschuss für Umwelt und Klimaschutz": "Umwelt & Klima",
  "Betriebsausschuss Gebäudewirtschaft und Hochbau": "Betrieb Gebäudewirtschaft",
  "Ausschuss für Wirtschaftsförderung und Digitalisierung": "Wirtschaft & Digitales",
};

/** Amtlicher Gremienname → knappe Kurzform. Unbekannte Namen laufen in eine
 *  Heuristik (Präfix „Ausschuss für …" streichen, „und" → „&", „…ausschuss" →
 *  Kern), nie ein hartes Zeichen-Abschneiden. */
export function shortCommittee(name: string | null | undefined): string {
  if (!name) return "";
  const key = name.trim();
  if (SHORT[key]) return SHORT[key];

  let s = key
    .replace(/^Ausschuss für (den |die |das )?/i, "")
    .replace(/^Betriebsausschuss (Eigenbetrieb )?/i, "");
  // Ein einzelnes „Xausschuss" (Verkehrsausschuss, Kulturausschuss) → Kern.
  if (/^\S+ausschuss$/i.test(s)) s = s.replace(/s?ausschuss$/i, "");
  s = s.replace(/\s+und\s+/gi, " & ");
  s = s.trim();
  return s.length >= 2 ? s : key;
}

/** The way from a session to the page of its committee. */
export function committeeLink(name: string): string {
  if (name.trim() === "Rat") return "Zum Rat";
  return /ausschuss/i.test(name) ? "Zum Ausschuss" : "Zum Gremium";
}

/** True, wenn der Kurzname vom vollen Namen abweicht — dann lohnt die Unterzeile. */
export function hasShortCommittee(name: string | null | undefined): boolean {
  return !!name && shortCommittee(name) !== name.trim();
}

// Ein Satz „was hier behandelt wird" je Gremium (Design 26a, Schritt 1). Ohne
// das ist die Abo-Auswahl eine Liste von Amtsbezeichnungen — „Ausschuss für
// Allgemeine Angelegenheiten" sagt niemandem, was drin verhandelt wird.
// Bewusst dieselbe Datei wie shortCommittee: eine Quelle je Gremium.
const EXPLAINS: Record<string, string> = {
  "Rat": "Entscheidet die großen Linien: Haushalt, Satzungen und Grundsatzbeschlüsse.",
  "Verwaltungsausschuss": "Bereitet die Ratsbeschlüsse vor und entscheidet Eilfälle — tagt nichtöffentlich.",
  "Allgemeine Angelegenheiten": "Verwaltung, Personal, Ordnung und alles, was in keinen Fachausschuss fällt.",
  "Finanzen & Beteiligungen": "Haushalt, Zuwendungen und die städtischen Beteiligungen.",
  "Integration & Migration": "Zuwanderung, Teilhabe und interkulturelle Arbeit in der Stadt.",
  "Stadtgrün & Klima": "Grünflächen, Klimaschutz, Energie und Naturschutz in der Stadt.",
  "Umwelt & Klima": "Grünflächen, Klimaschutz, Energie und Naturschutz in der Stadt.",
  "Stadtplanung & Bauen": "Bebauungspläne, Bauprojekte und wie sich Viertel entwickeln.",
  "Wirtschaft & Digitales": "Wirtschaftsförderung, Digitalisierung und internationale Zusammenarbeit.",
  "Abfallwirtschaft": "Müllabfuhr, Recycling und der städtische Abfallbetrieb.",
  "Betrieb Gebäudewirtschaft": "Bau und Unterhalt der städtischen Gebäude — Schulen, Kitas, Verwaltung.",
  "Jugendhilfe": "Kitas, Jugendarbeit und Hilfen für Familien.",
  "Kultur": "Museen, Theater, Bibliotheken und die Förderung der freien Szene.",
  "Schule": "Schulen, Ganztagsbetreuung und neue Bildungsstandorte.",
  "Soziales": "Wohnen, Pflege, Teilhabe und soziale Angebote der Stadt.",
  "Gesundheit & Soziales": "Gesundheit, Pflege, Wohnen, Teilhabe und soziale Angebote der Stadt.",
  "Sport": "Sportstätten, Vereinsförderung und Bäder.",
  "Verkehr": "Radwege, Straßen, Bus & Bahn, Parken und Verkehrsberuhigung.",
};

/** Ein Satz, was in diesem Gremium behandelt wird — leer, wenn unbekannt (dann
 *  zeigt die Oberfläche einfach nur den Namen, statt etwas zu erfinden). */
export function committeeExplains(name: string | null | undefined): string {
  if (!name) return "";
  return EXPLAINS[shortCommittee(name)] ?? "";
}

// Reihenfolge für Auswahllisten (26a): Was die meisten Menschen betrifft, steht
// oben. Der Rat entscheidet alles Grundsätzliche, danach die Fachausschüsse mit
// dem größten Alltagsbezug; Betriebsausschüsse und Gremien ohne eigenes
// Sachgebiet stehen unten — nicht unwichtig, aber selten der Einstieg.
const RANK: Record<string, number> = {
  "Rat": 0,
  "Stadtplanung & Bauen": 1,
  "Verkehr": 2,
  "Stadtgrün & Klima": 3,
  "Umwelt & Klima": 3,
  "Schule": 4,
  "Soziales": 5,
  "Gesundheit & Soziales": 5,
  "Jugendhilfe": 6,
  "Finanzen & Beteiligungen": 7,
  "Kultur": 8,
  "Sport": 9,
  "Wirtschaft & Digitales": 10,
  "Integration & Migration": 11,
  "Verwaltungsausschuss": 12,
  "Allgemeine Angelegenheiten": 13,
  "Betrieb Gebäudewirtschaft": 14,
  "Abfallwirtschaft": 15,
};

/** Sortierschlüssel: kleiner = weiter oben. Unbekannte Gremien landen hinter
 *  den gepflegten, aber vor gar nichts — sie verschwinden nie aus der Liste. */
export function committeeRank(name: string | null | undefined): number {
  return RANK[shortCommittee(name)] ?? 50;
}

// Ein Zeichen je Gremium (Onboarding, Schritt 1). Zwölf gleich gebaute Kacheln
// mit Name und Satz waren „sehr plain, sehr langweilig" (Tim, 01.09.2026): Man
// muss jede lesen, um sie zu unterscheiden. Ein Zeichen sagt es auf einen Blick.
//
// Lucide (DESIGNSPRACHE §4), je eins, das den Sachbereich trägt — kein
// Schmuck: Kelle für den Bau, Blatt fürs Grün, Bus für den Verkehr. Tim wünscht
// sich hier eigentlich kleine Lotti-Varianten je Ausschuss; der Sprite-Katalog
// (public/lotti/lotti.json) kennt aber nur Verhaltensweisen — nickt, liest,
// hebt Pokal — und keine Sachbereiche. Dafür bräuchte es eine Render-Runde im
// Lotti-Studio mit einem Requisit je Gremium (Bauhelm, Gießkanne, Fahrradhelm,
// Sparschwein …). Bis dahin steht hier das Zeichen; die Kachel ist so gebaut,
// dass das Sprite an dieselbe Stelle rückt (`GremiumZeichen` im Onboarding).
//
// Bewusst dieselbe Datei wie shortCommittee und EXPLAINS: eine Quelle je Gremium.
const ICONS: Record<string, LucideIcon> = {
  "Rat": Landmark,
  "Verwaltungsausschuss": Gavel,
  "Allgemeine Angelegenheiten": ClipboardList,
  "Finanzen & Beteiligungen": Coins,
  "Integration & Migration": Globe,
  "Stadtgrün & Klima": Leaf,
  "Umwelt & Klima": Leaf,
  "Stadtplanung & Bauen": Building2,
  "Wirtschaft & Digitales": Laptop,
  "Abfallwirtschaft": Recycle,
  "Betrieb Gebäudewirtschaft": Hammer,
  "Jugendhilfe": Baby,
  "Kultur": Drama,
  "Schule": GraduationCap,
  "Soziales": HeartHandshake,
  "Gesundheit & Soziales": HeartPulse,
  "Sport": Trophy,
  "Verkehr": Bus,
};

// Das Bild je Gremium: Lotti mit einem Requisit aus dem Sachbereich, matt in 3D
// gerendert (`public/gremien/<key>.webp`; Szenen in ratslotse-social,
// `studio/blender/zeichen_gremien.py`). Das ist Tims alter Wunsch „eine
// Lotti je Ausschuss" — das Zeichen oben bleibt der Fallback für Gremien ohne Bild
// und für alle Stellen, an denen ein Bild zu viel wäre (Filter, Chips, Listen).
const BILDER: Record<string, string> = {
  "Rat": "council",
  "Verwaltungsausschuss": "executive",
  "Allgemeine Angelegenheiten": "general",
  "Finanzen & Beteiligungen": "finance",
  "Integration & Migration": "integration",
  "Stadtgrün & Klima": "green",
  "Umwelt & Klima": "green",
  "Stadtplanung & Bauen": "planning",
  "Wirtschaft & Digitales": "business",
  "Abfallwirtschaft": "waste",
  "Betrieb Gebäudewirtschaft": "buildings",
  "Jugendhilfe": "youth",
  "Kultur": "culture",
  "Schule": "school",
  "Soziales": "social",
  "Gesundheit & Soziales": "health",
  "Sport": "sport",
  "Verkehr": "traffic",
};

/** Die Schlüssel aller Gremienbilder — für den Test, der sie gegen
 *  `public/gremien/` hält. */
export const GREMIEN_BILD_SCHLUESSEL: readonly string[] = [...new Set(Object.values(BILDER))];

/** Adresse des Gremienbilds, `null` für ein Gremium ohne eigenes. */
export function committeeImage(name: string | null | undefined): string | null {
  const key = BILDER[shortCommittee(name)];
  return key ? `/gremien/${key}.webp` : null;
}

/** Das Zeichen des Gremiums. Unbekannte Gremien bekommen die Gruppe — ein
 *  Gremium sind Menschen, die zusammensitzen; das ist nie falsch, nur allgemein. */
export function committeeIcon(name: string | null | undefined): LucideIcon {
  return ICONS[shortCommittee(name)] ?? Users;
}
