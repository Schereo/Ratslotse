// Steuer-Steckbriefe (Design H-10/H-11/H-12) — die redaktionelle Schicht.
//
// Die Beträge kommen aus der Datenbank (Ist-Werte des Open-Data-Portals);
// hier steht nur, was keine Datenquelle hergibt: wer welche Stellschraube
// bedient, worauf sie beruht und wie man das jemandem erklärt, der noch nie
// eine Haushaltssatzung gesehen hat.
//
// GEGENCHECK gegen die Daten (16.08.2026), zwei Korrekturen am Entwurf:
//  1. Das Open-Data-CSV führt **Grundsteuer A und B in einer Spalte**. Der
//     Entwurf sah zwei Karten mit eigenen Beträgen vor — die gibt es nicht.
//     Also eine Karte „Grundsteuer A+B" mit beiden Hebesätzen.
//  2. „Gebühren und Beiträge" ist keine Steuer — in den Open-Data-Steuerreihen
//     steht sie deshalb nicht, und `datenArt` bleibt dort `null`. Bis zum
//     24.08.2026 hieß das auf der Seite „keiner der offenen Datensätze führt
//     diese Einnahme", und der Steckbrief blieb leer. Die Zahl lag da: Der
//     Jahresabschluss führt sie als Posten 5 der Ergebnisrechnung
//     („öffentlich-rechtliche Entgelte"), mit Ansatz und Ergebnis je Jahr und
//     aufgeschlüsselt nach Teilhaushalt. Dafür ist `ergebnisPosten` da — der
//     zweite Weg an die Zahl, für Einnahmearten, die keine Steuer sind.

import type { GesetzSchluessel } from "@/lib/gesetze";
import type { SteuerplanZeile } from "@/lib/haushalt";

export type Spielraum = "frei" | "begrenzt" | "keiner";

export type SteuerStufe = {
  /** Wer entscheidet: „Bundestag", „Land", „Rat Oldenburg". */
  wer: string;
  title: string;
  text: string;
  /** true = hier entscheidet der Rat (Signal-Rahmen im Design). */
  rat?: boolean;
  /** Die Vorschrift, auf der diese Stufe beruht — zeigt als Gesetz-Chip auf
   *  den amtlichen Volltext (`lib/gesetze.ts`).
   *
   *  Steht an der Stufe und nicht im Fließtext, weil sie zur Stufe gehört:
   *  Die Karte sagt „wer entscheidet was", und die Rechtsgrundlage ist die
   *  Antwort auf die Anschlussfrage „wonach?". Wo keine einzelne Vorschrift
   *  trägt — der Rat beschließt eine eigene Satzung —, bleibt das Feld leer;
   *  ein Link auf irgendein nahes Gesetz wäre schlechter als keiner. */
  gesetz?: GesetzSchluessel;
};

export type SteuerArt = {
  slug: string;
  /** Genau die Schreibweise aus `council_steuern.art`; null = kein Datensatz. */
  datenArt: string | null;
  /** Further lines of the same data set this kind consists of. The dog tax
   *  stands there as „sonstige Steuern" (council/steuertabellen.py). */
  weitereArten?: string[];
  /** Die Postennummer der **Ergebnisrechnung**, wo `datenArt` nichts hergibt.
   *
   *  Der Jahresabschluss gliedert seine Erträge in 24 Posten; Nummer 5 sind
   *  die öffentlich-rechtlichen Entgelte, also die Gebühren. Diese Quelle kann
   *  mehr als die Steuerreihe: Sie führt Ansatz **und** Ergebnis je Jahr und
   *  schlüsselt beides nach Teilhaushalt auf.
   *
   *  Ihre Grenze steht im Titel des Dokuments und gehört an jede Anzeige: Es
   *  ist der Abschluss **der Kernverwaltung**. Was ein Eigenbetrieb einnimmt —
   *  allen voran die Abfallgebühren des AWB — steht hier nicht (`grenze`). */
  ergebnisPosten?: number;
  /** Was diese Zahl NICHT umfasst, in einem Satz. Pflicht, wo `ergebnisPosten`
   *  steht: Eine Summe ohne ihre Abgrenzung liest sich als Gesamtsumme. */
  grenze?: string;
  /** Der Pro-Kopf-Satz, wo „aus der ${titel}" kein Deutsch ergibt
   *  („aus der Gebühren und Beiträge"). */
  proKopfWas?: string;
  /** Überschrift der Teilhaushalts-Aufschlüsselung im Steckbrief. Der
   *  Vorgabetext „Wofür die Leute zahlen" passt nur für Gebühren —
   *  Erstattungen und Zuweisungen kommen an, niemand zahlt sie. */
  bereicheTitel?: string;
  /** Der Satz, der die Plan-Ist-Abweichung dieser Einnahme einordnet, ohne
   *  zu werten. Die Gebühren-Fassung („Leistungen weniger genutzt") wäre für
   *  eine Erstattung schlicht falsch. */
  planIstWertung?: string;
  title: string;
  /** Ein Satz, der die Steuer erklärt, ohne ein Fachwort zu benutzen. */
  kurz: string;
  spielraum: Spielraum;
  /** Kurzform für die Landkarte („Der Rat setzt den Hebesatz: 439 %"). */
  stellschraube: string;
  stufen: SteuerStufe[];
  /** Rechenbeispiel, wo es eines gibt — konkret statt abstrakt. */
  beispiel?: { rechnung: string; note: string };
  /* Hier stand bis 19.08.2026 `rate?: number` — der aktuelle Satz als
     Zahl im Quelltext (439 bzw. 539). Sie war nicht bloß Deko: Der Steckbrief
     rechnete den Überschlag „was brächte ein Punkt mehr?" damit und druckte
     sie als Rechenweg aus. Seit `council_hebesaetze` die Reihe seit 1980
     führt, kommt der Satz aus den Daten, und zwar der, der im Jahr des
     Aufkommens galt. Ob der Rat für eine Steuer überhaupt einen Hebesatz
     beschließt, sagt jetzt `hebesatzArten` — dasselbe Feld, das auch auf die
     Daten zeigt, statt einer zweiten Wahrheit daneben.

     WAS BLEIBT: In den Erklärtexten unten stehen die Sätze weiter als Zahl
     ausgeschrieben — „Der Hebesatz: 439 %", das Rechenbeispiel, die beiden
     Grundsteuer-Sätze und Lottis Erklärung zum Sprung 445 → 539. Das ist
     Absicht: Ein Beispiel, das mit `${satz}` rechnet, wäre kein Beispiel mehr,
     sondern eine zweite Rechnung neben dem Überschlag. Sie stehen aber im
     Bild neben der Treppe, die die echte Reihe zeichnet — ein Widerspruch
     fiele beim Lesen auf, anders als bei der stillen Division vorher.
     WER EINEN HEBESATZ NACHZIEHT, fasst genau diese Stellen an: `stufen[].title`
     und `.text`, `beispiel.rechnung` sowie `lotti.text`. Sonst nichts. */
  /** Welche Reihen aus `council_hebesaetze` zu diesem Steckbrief gehören —
   *  die erste ist die Haupt-Treppe, eine zweite läuft dünn daneben.
   *
   *  Zwei Einträge gibt es nur bei der Grundsteuer, und dort gehören sie
   *  zusammen: Der Rat beschließt A und B in derselben Satzung, sie stehen in
   *  derselben Tabellenzeile, und beide sind Prozentpunkte — also dieselbe
   *  Achse. Die Reihenfolge ist nicht beliebig: B trifft Wohn- und
   *  Geschäftsgrundstücke und damit fast alle, A die Land- und
   *  Forstwirtschaft. B steht deshalb vorn. */
  hebesatzArten?: string[];
  /** Gesetzt heißt: Der Überschlag „was brächte ein Punkt mehr?" lässt sich
   *  hier NICHT als glatte Zahl rechnen, und das ist der Grund.
   *
   *  Bei der Grundsteuer war er bis 16.08.2026 trotzdem zu sehen: Der Betrag
   *  aus dem Open-Data-Satz umfasst A und B zusammen, der Hebesatz daneben
   *  gilt nur für B — die Division mischte also zwei Steuern.
   *
   *  SEIT DEM WERKBANK-UMBAU (Labor 2.0) rechnet das Labor den Punkt doch —
   *  mit der belegten Aufteilung aus dem Realsteuervergleich des Landes
   *  (lib/haushalt-labor.ts: grundsteuerAnteilA) und dem Anteil als Fähnchen
   *  an der Zahl. Das ist kein Widerspruch zu „zwei Seiten dürfen nicht
   *  verschieden antworten": Der Steckbrief druckt Überschläge als nackte
   *  Rechenwege, das Labor als ausgewiesenes Was-wäre-wenn samt Herkunft der
   *  Aufteilung. Der Text hier sagt beides — wer die glatte Zahl auch im
   *  Steckbrief will, zieht die LSN-Aufteilung dorthin nach, statt diesen
   *  Text zu kürzen. */
  punktUnmoeglich?: string;
  /** Lotti-Erklärung an der schwersten Stelle der Seite. */
  lotti: { title: string; text: string };
};

export const STEUERARTEN: SteuerArt[] = [
  {
    slug: "gewerbesteuer",
    datenArt: "Gewerbesteuer (-umlage)",
    title: "Gewerbesteuer",
    kurz:
      "Jedes Unternehmen in Oldenburg zahlt sie auf seinen Gewinn — vom Handwerksbetrieb " +
      "bis zum Konzern. Freiberufler und Landwirte sind ausgenommen. Sie ist die größte " +
      "eigene Einnahme der Stadt.",
    spielraum: "frei",
    stellschraube: "Der Rat setzt den Hebesatz",
    hebesatzArten: ["Gewerbesteuer"],
    stufen: [
      {
        wer: "Bundestag",
        title: "Was als Gewinn zählt",
        text: "Das Gewerbesteuergesetz legt fest, wer zahlt und was abgezogen werden darf. Daran kann die Stadt nichts ändern.",
        gesetz: "gewstg",
      },
      {
        wer: "Bundestag",
        title: "Die Messzahl: 3,5 %",
        text: "Das Finanzamt rechnet den Gewinn mit 3,5 % in einen Messbetrag um — bundesweit gleich.",
        gesetz: "gewstg-11",
      },
      {
        wer: "Rat Oldenburg",
        title: "Der Hebesatz: 439 %",
        text: "Der Messbetrag wird mit dem Hebesatz multipliziert. Diese eine Zahl beschließt der Rat — jedes Jahr neu mit dem Haushalt.",
        gesetz: "gewstg-16",
        rat: true,
      },
    ],
    beispiel: {
      rechnung: "100.000 € Gewinn × 3,5 % = 3.500 € × 439 % = 15.365 € Steuer",
      note:
        "Vereinfacht: Der Freibetrag für Einzelunternehmen und Personengesellschaften ist " +
        "nicht eingerechnet, ebenso wenig die Umlage an Bund und Land.",
    },
    // Die Kicker-Zeile über einer Lotti-Karte ist überall im Haushalts-Bereich
    // ihre Aussage („Warum Kürzen allein nicht reicht"), nicht ihr Absender.
    // Drei Steckbriefe trugen bis 16.08. das generische „Lotti erklärt's
    // einfach" — eine Überschrift, die nichts überschreibt.
    lotti: {
      title: "Wer an welcher Schraube dreht",
      text:
        "Stell dir die Steuer wie ein Rezept vor: Der Bund bestimmt die Zutaten und die " +
        "Grundmenge, die Stadt dreht am Ende nur an einem Regler — dem Hebesatz. Dreht der " +
        "Rat ihn hoch, zahlen Unternehmen mehr; dreht er ihn runter, weniger.",
    },
  },
  {
    slug: "grundsteuer",
    datenArt: "Grundsteuer A+B",
    title: "Grundsteuer",
    kurz:
      "Wer ein Grundstück oder ein Haus besitzt, zahlt sie — über die Nebenkosten tragen " +
      "sie meist auch Mieter*innen mit. Sie fällt jedes Jahr an, unabhängig davon, " +
      "ob jemand Gewinn macht.",
    spielraum: "frei",
    stellschraube: "Der Rat setzt zwei Hebesätze",
    hebesatzArten: ["Grundsteuer B", "Grundsteuer A"],
    punktUnmoeglich:
      "Was ein Hebesatzpunkt bringt, steht hier nicht als glatte Zahl: Der offene "
      + "Datensatz führt Grundsteuer A und B in einer Spalte zusammen, die Hebesätze "
      + "gelten aber getrennt. Das Haushalts-Labor rechnet den Überschlag mit der "
      + "belegten Aufteilung aus dem Realsteuervergleich des Landes — dort steht er, "
      + "samt Fähnchen, wie groß der Grundsteuer-A-Anteil darin ist.",
    stufen: [
      // KORRIGIERT AM 26.08.2026, aufgefallen beim Verlinken der Gesetze:
      // Hier stand „berechnen die Finanzämter für jedes Grundstück einen neuen
      // WERT" und „nach bundesweit gleichen Regeln". Beides gilt in
      // Niedersachsen nicht. Das Land hat bei der Grundsteuerreform die
      // Öffnungsklausel genutzt und ein eigenes Gesetz beschlossen (NGrStG,
      // Flächen-Lage-Modell): Gerechnet wird mit Flächen und einem Lage-Faktor,
      // und die Messzahlen stehen im Landesgesetz, nicht im Bundesrecht. Die
      // alte Fassung beschrieb das Bundesmodell, nach dem hier niemand zahlt.
      {
        wer: "Land",
        title: "Was zählt: Fläche und Lage",
        text:
          "Für Wohn- und Geschäftsgrundstücke rechnet Niedersachsen seit der Reform nicht " +
          "mit dem Wert, sondern mit der Fläche von Grundstück und Gebäude — angepasst um " +
          "einen Lage-Faktor. Festgestellt haben das die Finanzämter; die Stadt rechnet " +
          "daran nicht mit.",
        gesetz: "ngrstg",
      },
      {
        wer: "Land",
        title: "Die Steuermesszahl",
        text:
          "Daraus wird der Messbetrag, mit Abschlägen unter anderem für Wohnflächen. Die " +
          "Messzahlen stehen im Landesgesetz — auch daran ändert die Stadt nichts.",
        gesetz: "ngrstg-6",
      },
      {
        wer: "Rat Oldenburg",
        title: "Die Hebesätze: 539 % und 500 %",
        text:
          "539 % für Wohn- und Geschäftsgrundstücke (Grundsteuer B), 500 % für Land- und " +
          "Forstwirtschaft (Grundsteuer A). Beide beschließt der Rat.",
        rat: true,
        gesetz: "ngrstg-7",
      },
    ],
    lotti: {
      title: "Warum ist der Satz plötzlich so hoch?",
      text:
        "Bis 2024 lag der Hebesatz für Grundsteuer B bei 445 %, seit der Reform bei 539 %. " +
        "Das heißt nicht automatisch, dass alle mehr zahlen: Weil die Finanzämter gleichzeitig " +
        "alle Grundstückswerte neu berechnet haben, wurde der Hebesatz angepasst. Für einzelne " +
        "Grundstücke kann die Steuer trotzdem steigen oder sinken.",
    },
  },
  {
    slug: "einkommensteueranteil",
    datenArt: "Einkommensteueranteil",
    title: "Anteil an der Einkommensteuer",
    proKopfWas: "aus dem Anteil an der Einkommensteuer",
    kurz:
      "Von der Lohn- und Einkommensteuer, die Menschen in Oldenburg zahlen, bekommt die " +
      "Stadt einen festen Anteil ab. Sie stellt dafür keine eigenen Bescheide aus.",
    spielraum: "keiner",
    stellschraube: "Fester Anteil — nichts zu beschließen",
    stufen: [
      {
        wer: "Bundestag",
        title: "Die Steuer selbst",
        text: "Wie viel Einkommensteuer jemand zahlt, steht im Einkommensteuergesetz.",
        gesetz: "estg",
      },
      {
        wer: "Bundestag",
        title: "Der Gemeindeanteil",
        text: "Das Gemeindefinanzreformgesetz legt fest, welcher Anteil an die Kommunen geht und nach welchem Schlüssel er verteilt wird.",
        gesetz: "gemfinrefg-1",
      },
      {
        wer: "Rat Oldenburg",
        title: "Nichts.",
        text: "Der Rat hat hier keine Stellschraube. Steigt die Summe, liegt es an den Einkommen in der Stadt — nicht an einem Beschluss.",
      },
    ],
    lotti: {
      title: "Warum der Rat hier nichts beschließen kann",
      text:
        "Dieses Geld kommt wie ein Abo aufs Konto: Die Höhe hängt davon ab, wie viel die " +
        "Menschen in Oldenburg verdienen. Der Rat kann daran nichts drehen — er kann nur " +
        "einplanen, was voraussichtlich kommt.",
    },
  },
  {
    slug: "umsatzsteueranteil",
    datenArt: "Gemeindeanteil an der Umsatzsteuer",
    title: "Anteil an der Umsatzsteuer",
    proKopfWas: "aus dem Anteil an der Umsatzsteuer",
    kurz:
      "Ein kleiner Teil der bundesweiten Umsatzsteuer wird an die Städte verteilt — nach " +
      "einem Schlüssel, in den unter anderem die örtliche Wirtschaft einfließt.",
    spielraum: "keiner",
    stellschraube: "Bundesweit verteilt, nach Schlüssel",
    stufen: [
      { wer: "Bundestag", title: "Die Steuer selbst",
        text: "Höhe und Regeln der Umsatzsteuer sind Bundesrecht.", gesetz: "ustg" },
      { wer: "Bundestag", title: "Der Verteilschlüssel",
        text: "Er bestimmt, welcher Anteil bei welcher Kommune landet.",
        gesetz: "gemfinrefg-5a" },
      { wer: "Rat Oldenburg", title: "Nichts.", text: "Keine kommunale Stellschraube." },
    ],
    lotti: {
      title: "Ein kleiner Teil von jedem Einkauf",
      text:
        "Von jedem Einkauf fließt Umsatzsteuer an den Staat. Ein sehr kleiner Teil davon " +
        "wandert weiter an die Städte — Oldenburg bekommt seinen Anteil automatisch.",
    },
  },
  {
    slug: "kleine-steuern",
    datenArt: "Vergnügungssteuer",
    weitereArten: ["sonstige Steuern", "Getränkesteuer"],
    title: "Kleine örtliche Steuern",
    proKopfWas: "aus den kleinen örtlichen Steuern",
    kurz:
      "Vergnügungssteuer auf Spielautomaten, Hundesteuer, früher auch die Getränkesteuer. " +
      "Der Rat beschließt sie selbst — sie fallen im Gesamthaushalt aber kaum ins Gewicht.",
    spielraum: "frei",
    stellschraube: "Der Rat beschließt eigene Satzungen",
    stufen: [
      {
        wer: "Land",
        title: "Der Rahmen",
        text: "Das Kommunalabgabengesetz erlaubt Städten, bestimmte örtliche Steuern zu erheben.",
        gesetz: "nkag",
      },
      {
        wer: "Rat Oldenburg",
        title: "Ob und wie viel",
        text: "Der Rat beschließt die Satzung und die Sätze — bei der Hundesteuer etwa den Betrag je Hund.",
        rat: true,
      },
    ],
    lotti: {
      title: "Klein, aber sichtbar",
      text:
        "Diese Steuern bringen wenig Geld, sind aber die einzigen, bei denen der Rat wirklich " +
        "alles selbst festlegt. Deshalb tauchen sie in Debatten öfter auf, als ihr Anteil " +
        "vermuten lässt.",
    },
  },
  {
    slug: "schluesselzuweisungen",
    datenArt: null, // eigene Tabelle: council_steuerkraft
    title: "Schlüsselzuweisungen vom Land",
    kurz:
      "Niedersachsen gibt Geld an seine Kommunen weiter — nach einer Formel, nicht auf " +
      "Antrag. Wer selbst mehr Steuern einnimmt, bekommt rechnerisch weniger.",
    spielraum: "keiner",
    stellschraube: "Formel des Landes — kein Ratsbeschluss",
    stufen: [
      {
        wer: "Land",
        title: "Die Formel und der Topf",
        text: "Der Landtag beschließt das Finanzausgleichsgesetz und wie viel Geld insgesamt verteilt wird.",
        gesetz: "nfag",
      },
      {
        wer: "Land",
        title: "Die Berechnung je Stadt",
        text: "Steuerkraft gegen Bedarf — daraus ergibt sich die Summe für Oldenburg.",
      },
      {
        wer: "Rat Oldenburg",
        title: "Nichts.",
        text: "Der Rat kann die Höhe nicht beschließen — nur indirekt beeinflussen, weil eigene Steuereinnahmen in die Formel eingehen.",
      },
    ],
    lotti: {
      title: "Warum das Land überhaupt zahlt",
      text:
        "Städte haben sehr unterschiedliche Einnahmen, müssen aber ähnliche Aufgaben " +
        "erfüllen. Der Finanzausgleich gleicht das aus: Wer weniger eigene Steuerkraft hat, " +
        "bekommt mehr aus dem Landestopf.",
    },
  },
  {
    slug: "gebuehren",
    datenArt: null, // In keiner der Open-Data-Steuerreihen enthalten …
    // … dafür im Jahresabschluss, als Posten 5 der Ergebnisrechnung.
    ergebnisPosten: 5,
    // Der Jahresabschluss heißt selbst „der Kernverwaltung und ihrer nicht
    // rechtsfähigen Stiftungen" — Eigenbetriebe zählt er nicht mit. Nachgesehen
    // statt geschlossen: Die Abfallgebühren waren 2024 zusammen 19,4 Mio. €,
    // die größte Teilhaushalts-Zeile dieses Postens in acht Jahrgängen liegt
    // bei 7,5 Mio. € — sie können dort nirgends stecken.
    grenze:
      "Die Müllgebühr steckt hier nicht drin. Sie läuft über den " +
      "Abfallwirtschaftsbetrieb, und der ist ein Eigenbetrieb — der " +
      "Jahresabschluss der Kernverwaltung zählt ihn nicht mit.",
    proKopfWas: "an Gebühren und Beiträgen",
    title: "Gebühren und Beiträge",
    kurz:
      "Wer eine Leistung der Stadt nutzt, zahlt dafür — vom Kita-Beitrag bis zur " +
      "Friedhofsgebühr. Die Sätze beschließt der Rat; höher als die Kosten dürfen " +
      "sie nicht sein.",
    spielraum: "begrenzt",
    stellschraube: "Der Rat beschließt die Sätze, gedeckelt durch die Kosten",
    stufen: [
      {
        wer: "Land",
        title: "Die Grenze",
        text: "Das Kommunalabgabengesetz erlaubt höchstens kostendeckende Gebühren — Gewinn ist nicht vorgesehen.",
        gesetz: "nkag",
      },
      {
        wer: "Rat Oldenburg",
        title: "Die Sätze",
        text: "Innerhalb dieser Grenze beschließt der Rat die einzelnen Gebührensatzungen.",
        rat: true,
      },
    ],
    lotti: {
      title: "Warum Gebühren nicht beliebig steigen",
      text:
        "Eine Gebühr ist kein Preis, sondern eine Umlage der echten Kosten. Deshalb kann die " +
        "Stadt sie nicht erhöhen, um ein Loch im Haushalt zu stopfen — sie darf nur so viel " +
        "verlangen, wie die Leistung sie kostet.",
    },
  },
  // Die beiden Posten, die nach den Steuern die größten Einnahmen sind — und
  // bis 02.09.2026 nur in der Flächen-Aufteilung standen, ohne Karte und ohne
  // Steckbrief: Kostenerstattungen (Posten 7, 2024: 133,6 Mio. € Ist) und
  // Zuwendungen (Posten 2, 179,1 Mio. €). Beide kommen wie die Gebühren aus
  // der Ergebnisrechnung, beide tragen deshalb dieselbe Grenze (Kernverwaltung)
  // und dieselbe Bauform (Ist-Kurve, Plan gegen Ist, Teilhaushalte).
  {
    slug: "kostenerstattungen",
    datenArt: null, // keine Steuer — Posten 7 der Ergebnisrechnung
    ergebnisPosten: 7,
    grenze:
      "Hier steht nur Geld, das die Stadt zuerst selbst ausgezahlt hat und " +
      "zurückbekommt. Was der Bund direkt an die Berechtigten überweist, taucht " +
      "in keinem städtischen Haushalt auf — und die Eigenbetriebe zählt der " +
      "Jahresabschluss der Kernverwaltung nicht mit.",
    proKopfWas: "an Erstattungen",
    bereicheTitel: "Wo die Erstattungen ankommen",
    planIstWertung:
      "Die Farbe bewertet nicht: Erstattungen folgen den Ausgaben, für die sie fließen — " +
      "mehr als geplant heißt meist, dass auch die Sozialleistungen über dem Plan lagen, " +
      "weniger das Gegenteil. Keines von beidem ist für sich genommen gut oder schlecht.",
    title: "Erstattungen von Bund und Land",
    kurz:
      "Viele Sozialleistungen zahlt die Stadt zuerst aus — Bund und Land erstatten " +
      "ihr danach einen festen Anteil. Wie hoch der ist, steht im Gesetz, nicht im Rat.",
    spielraum: "keiner",
    stellschraube: "Erstattungsquoten stehen im Bundes- und Landesrecht",
    stufen: [
      {
        wer: "Bundestag",
        title: "Wer welchen Anteil trägt",
        text: "Die Sozialgesetzbücher legen fest, welchen Teil einer Leistung der Bund erstattet — die Grundsicherung im Alter zum Beispiel ganz, die Unterkunftskosten des Bürgergelds zu einem festen Prozentsatz.",
      },
      {
        wer: "Land",
        title: "Was das Land übernimmt",
        text: "Niedersachsen erstattet der Stadt unter anderem Kosten für die Aufnahme Geflüchteter und beteiligt sich an Sozial- und Eingliederungshilfe — nach Landesrecht.",
      },
      {
        wer: "Rat Oldenburg",
        title: "Nichts.",
        text: "An den Quoten kann der Rat nichts ändern. Ob jede Erstattung beantragt und abgerechnet wird, ist Verwaltungsarbeit, kein Beschluss.",
      },
    ],
    lotti: {
      title: "Warum diese Einnahme kein Spielraum ist",
      text:
        "Eine Erstattung ist Geld, das die Stadt schon einmal ausgegeben hat. Steigt sie, " +
        "sind meist auch die Ausgaben gestiegen, für die sie fließt — mehr Erstattung " +
        "heißt nicht mehr Geld zum Gestalten.",
    },
  },
  {
    slug: "zuweisungen",
    datenArt: null, // Posten 2 der Ergebnisrechnung
    ergebnisPosten: 2,
    grenze:
      "Die Schlüsselzuweisungen von der eigenen Karte stecken hier mit drin — " +
      "dieser Posten ist die Summe aller Zuweisungen, nicht etwas Zusätzliches. " +
      "Die Eigenbetriebe zählt der Jahresabschluss der Kernverwaltung nicht mit.",
    proKopfWas: "an Zuweisungen von Land und Bund",
    bereicheTitel: "Wo die Zuweisungen ankommen",
    planIstWertung:
      "Die Farbe bewertet nicht: Ob mehr oder weniger ankommt als geplant, entscheidet " +
      "sich im Landestopf und in Förderbescheiden, nicht im Rathaus. Keines von beidem " +
      "ist für sich genommen gut oder schlecht.",
    title: "Zuweisungen von Land und Bund",
    kurz:
      "Geld, das Land und Bund der Stadt für ihre Aufgaben überweisen — mal frei " +
      "verwendbar wie die Schlüsselzuweisungen, mal an einen Zweck gebunden wie die " +
      "Förderung der Kitas.",
    spielraum: "keiner",
    stellschraube: "Formeln und Förderprogramme von Land und Bund — kein Ratsbeschluss",
    stufen: [
      {
        wer: "Land",
        title: "Die allgemeinen Zuweisungen",
        text: "Schlüsselzuweisungen und die Zuweisungen für die Aufgaben als kreisfreie Stadt kommen aus dem Finanzausgleich — nach Formel, nicht auf Antrag.",
        gesetz: "nfag",
      },
      {
        wer: "Bund und Land",
        title: "Die zweckgebundenen",
        text: "Für Kitas, Schulen, Kultur oder Straßen gibt es Zuweisungen mit Zweckbindung. Die Stadt darf das Geld nur dafür ausgeben, wofür es gedacht ist — und muss es oft erst beantragen.",
      },
      {
        wer: "Rat Oldenburg",
        title: "Nichts — außer sich zu bewerben",
        text: "Der Rat beschließt keine Zuweisung. Er kann Förderprogramme nutzen, indem die Stadt sich bewirbt, und trägt dann meist einen Eigenanteil.",
      },
    ],
    lotti: {
      title: "Warum „Zuweisung“ nicht „Geschenk“ heißt",
      text:
        "Land und Bund geben der Stadt Aufgaben — Kitaplätze, Schulen, Sozialleistungen — " +
        "und geben Geld dazu, weil die Stadt sie sonst nicht bezahlen könnte. Die " +
        "Zuweisung ist der Anteil des Landes an einer Aufgabe, die es selbst vorschreibt.",
    },
  },
];

export function steuerartNachSlug(slug: string): SteuerArt | undefined {
  return STEUERARTEN.find((s) => s.slug === slug);
}

/** Die Einnahmeart zu `?art=…` — auch wenn im Query nicht der Slug steht.
 *
 *  Derselbe Grund wie beim Bereichs-Steckbrief: Wer den Link weitergibt oder
 *  tippt, schreibt den Titel („Gebühren und Beiträge") statt des Slugs. Der
 *  Vergleich läuft über eine Fassung ohne Trenn- und Sonderzeichen, auf BEIDEN
 *  Seiten dieselbe — geraten wird nichts, nur verschieden geschrieben. */
export function steuerartFinden(eingang: string): SteuerArt | undefined {
  const treffer = steuerartNachSlug(eingang);
  if (treffer) return treffer;
  const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "");
  const gesucht = norm(eingang);
  if (!gesucht) return undefined;
  return STEUERARTEN.find((a) => norm(a.slug) === gesucht || norm(a.title) === gesucht);
}

/** What this tax brought in, one row per year, all its lines added up. */
export function taxSeries(
  taxes: { year: number; kind: string; amount: number | null }[], art: SteuerArt | undefined,
): { year: number; amount: number }[] {
  if (!art?.datenArt) return [];
  const main = taxes.filter((r) => r.kind === art.datenArt && r.amount != null);
  return main.map(({ year, amount }) => ({
    year,
    amount: (amount as number) + taxes
      .filter((r) => r.year === year && art.weitereArten?.includes(r.kind))
      .reduce((sum, r) => sum + (r.amount ?? 0), 0),
  })).sort((a, b) => a.year - b.year);
}

/** Planned and actual of this tax per year, added up the same way. */
export function taxPlanRows(rows: SteuerplanZeile[], art: SteuerArt | undefined): SteuerplanZeile[] {
  if (!art?.datenArt) return [];
  return rows.filter((r) => r.kind === art.datenArt).map((r) => rows
    .filter((o) => o.year === r.year && art.weitereArten?.includes(o.kind))
    .reduce((sum, o) => ({
      ...sum, plan: sum.plan + o.plan, actual: sum.actual + o.actual,
      provisional: sum.provisional || o.provisional,
    }), r));
}

/** Ohne `?art=` zeigt der Steckbrief diese Steuer (haushalt/steuer/view.tsx). */
export const STEUERART_VORGABE = "gewerbesteuer";

/** Die eine Adresse eines Steckbriefs — für Sitemap und Canonical. Die
 *  Vorgabe-Steuer steht ohne `?art=`, sonst wären es zwei Adressen für
 *  dieselbe Seite. */
export function steuerHref(art: SteuerArt): string {
  return art.slug === STEUERART_VORGABE ? "/haushalt/steuer" : `/haushalt/steuer?art=${art.slug}`;
}

export const SPIELRAUM_LABEL: Record<Spielraum, string> = {
  frei: "frei gestaltbar",
  begrenzt: "begrenzt",
  keiner: "kein Einfluss",
};
