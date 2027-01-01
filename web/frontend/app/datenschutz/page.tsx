import type { Metadata } from "next";
import Link from "next/link";
import { BrandMark } from "@/components/brand";
import { BackLink } from "@/components/back-link";
import { ANSCHRIFT, KONTAKT_EMAIL, KONTAKT_MAILTO } from "@/lib/kontakt";
import { RIS_BASE, RIS_HOST } from "@/lib/ris";
import { KopfKontoLink } from "@/components/kopf-konto-link";

export const metadata: Metadata = {
  alternates: { canonical: "/datenschutz" },
  title: "Datenschutzerklärung – Ratslotse",
  description: "Welche Daten Ratslotse verarbeitet, zu welchen Zwecken, an welche Empfänger — und welche Rechte du hast.",
};

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-t border-border pt-6">
      <h2 className="text-lg font-semibold text-foreground">{title}</h2>
      <div className="mt-2 space-y-2 leading-relaxed text-muted-foreground">{children}</div>
    </section>
  );
}

export default function DatenschutzPage() {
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
        <h1 className="text-3xl font-bold tracking-tight text-foreground">Datenschutzerklärung</h1>
        <p className="mt-3 leading-relaxed text-muted-foreground">
          Diese Erklärung informiert über die Verarbeitung personenbezogener Daten bei der Nutzung von Ratslotse
          (ratslotse.de) gemäß Art. 13 DSGVO — und, im vorletzten Abschnitt, über die Verarbeitung der Daten von
          Ratsmitgliedern und Verwaltungsbeschäftigten aus den amtlichen Ratsdokumenten (Art. 14 DSGVO).
        </p>

        <div className="mt-6 space-y-6">
          <Section title="Verantwortlicher">
            <p>
              {ANSCHRIFT.name}, {ANSCHRIFT.street}, {ANSCHRIFT.city} ·{" "}
              <a href={KONTAKT_MAILTO} className="textlink">{KONTAKT_EMAIL}</a>
            </p>
          </Section>

          <Section title="Welche Daten wir verarbeiten">
            <ul className="list-disc space-y-1 pl-5">
              <li><strong>Konto:</strong> E-Mail-Adresse und ein Passwort-Hash (das Passwort selbst wird nicht im Klartext gespeichert).</li>
              <li><strong>Anmeldung mit Passkey (optional):</strong> Meldest du dich mit einem Passkey an, speichern wir dessen Kennung, den öffentlichen Schlüssel, einen Zähler, eine Gerätebezeichnung wie „iPhone“ sowie Datum der Einrichtung und der letzten Anmeldung. Der private Schlüssel und dein Fingerabdruck bzw. Gesicht bleiben auf deinem Gerät oder in deinem Schlüsselbund; wir sehen sie nie. Für die Anmeldung merken wir uns fünf Minuten lang eine Zufallszahl, bei der Registrierung zusätzlich Name und E-Mail-Adresse, bis das Konto angelegt ist. Kommt ein Passkey dazu, schicken wir dir einen Hinweis an deine bestätigte Adresse. Passkeys werden mit deinem Konto gelöscht.</li>
              <li><strong>Anmeldung mit Apple (optional):</strong> Meldest du dich mit Apple an, erhalten wir von Apple eine pseudonyme Nutzerkennung und deine E-Mail-Adresse (bei „E-Mail-Adresse verbergen" eine Apple-Weiterleitungsadresse). Beides dient ausschließlich der Anmeldung und Konto-Verknüpfung.</li>
              <li><strong>Push (optional):</strong> ein Geräte-Token, wenn du App-Push-Benachrichtigungen aktivierst.</li>
              <li><strong>Themen &amp; Watchlists:</strong> die von dir angelegten Suchthemen und Benachrichtigungseinstellungen. Dazu gehören auch die Stadtteile, die „Mein Viertel" als deine Viertel zeigt — sie sind Themen deines Kontos und liegen wie diese auf dem Server.</li>
              <li><strong>Ratsmitglied in den Werkzeugen (nur mit Zugang zu den Werkzeugen):</strong> Dein Konto wird dort dem Ratsmitglied zugeordnet, das du bist oder für das du arbeitest, damit dessen Gremien zuerst stehen. Wir erkennen es an deinem Anzeigenamen oder deiner E-Mail-Adresse oder tragen es selbst ein; du kannst es dort jederzeit ändern oder entfernen. Andere Nutzer*innen sehen die Zuordnung nicht. Eine gespeicherte Zuordnung wird mit deinem Konto gelöscht.</li>
              <li><strong>Meldungen zu „Mein Viertel":</strong> Meldest du ein Vorhaben als „Gehört nicht hierher", speichern wir die Meldung samt dem Grund, den du optional angibst, und dein Konto dazu. Die Redaktion sieht Vorhaben und Grund, nicht aber, wer gemeldet hat. Du kannst die Meldung zurücknehmen; mit deinem Konto wird sie gelöscht.</li>
              <li><strong>„Frag den Rat"-Anfragen und Fragen an Lotti:</strong> die von dir eingegebenen Fragen, um eine KI-Antwort zu erzeugen — bei Lotti zusammen mit dem Ausschnitt der Seite, auf den sich die Frage bezieht (etwa ein angeklickter Baustein oder markierter Text).</li>
              <li><strong>Gespeicherte Gespräche (nur mit deiner Einwilligung):</strong> Erlaubst du das Speichern, legen wir Fragen und Antworten mit deinem Konto ab, damit du sie auf allen Geräten unter „Gespräche" wiederfindest. Du kannst einzelne Gespräche oder alle auf einmal löschen und das Speichern jederzeit wieder ausschalten. Zur Verbesserung der Antworten sehe ich mir in der Verwaltung Fragen aus gespeicherten Gesprächen an, auf die es keine belegte Antwort gab (die letzten 30 Tage) — ohne Angabe, von welchem Konto sie stammen.</li>
              <li><strong>Kopie zum Teilen:</strong> Damit du eine Antwort teilen kannst, speichern wir sie nach dem Beantworten zusammen mit der Frage und deinem Konto. Steht sie in keinem gespeicherten Gespräch, löschen wir diese Kopie nach spätestens zwei Tagen, sonst nach 90 Tagen oder sobald du das Gespräch löschst. Öffentlich wird sie erst, wenn du „Teilen" auswählst.</li>
              <li><strong>Gründliche Recherche:</strong> Eine Recherche läuft im Hintergrund weiter, auch wenn du die App schließt. Deshalb speichern wir Frage und Bericht mit deinem Konto, bis du sie abrufst. Ohne Einwilligung ins Speichern von Gesprächen löschen wir beides sieben Tage nach Fertigstellung; mit Einwilligung steht der Bericht als Gespräch in deinem Konto. „Alle Gespräche löschen" entfernt auch deine Recherchen.</li>
              <li><strong>Rückmeldungen zu KI-Antworten:</strong> Gibst du einer Antwort einen Daumen hoch oder runter, speichern wir die Frage, einen Auszug der Antwort, die Bewertung, den optional angegebenen Grund und — wenn du angemeldet bist — dein Konto. Beim Daumen runter ist das Häkchen „Antwort mit Quellen zur Prüfung mitschicken“ vorausgewählt: Dann speichern wir zusätzlich die vollständige Antwort und die Liste ihrer Quellen, um den Fehler nachvollziehen zu können. Nimmst du das Häkchen heraus, speichern wir sie nicht. Nimmst du den Daumen zurück (Daumen hoch), wird diese Kopie gelöscht. Alles wird mit deinem Konto gelöscht.</li>
              <li><strong>Feedback und Kontaktformular:</strong> Über den Feedback-Dialog (angemeldet) oder das Kontaktformular der Hilfe-Seite (ohne Konto) speichern wir deine Nachricht, ihre Art und deine E-Mail-Adresse und schicken sie mir per E-Mail, damit ich antworten kann. Feedback aus dem Konto wird mit dem Konto gelöscht.</li>
              <li><strong>Nutzung je Konto:</strong> Für angemeldete Konten zählen wir je Tag, welche Funktionen wie oft genutzt wurden (etwa Frage, Recherche, Suche, Karte), wie viele Minuten das Konto aktiv war, welche Bereiche es wie oft aufgerufen hat (etwa Fragen, Beschlüsse, Tagesordnungspunkte, Notizen, Karte, Haushalt) und ob über Web oder App — ohne Inhalte, ohne einzelne Seiten, ohne Uhrzeit, ohne IP-Adresse. Kommst du angemeldet über einen Link aus einer unserer E-Mails, zählen wir zu deinem Konto außerdem je Tag, aus welcher Art von E-Mail du kamst (etwa Tagesordnung oder Wochenvorschau), nicht aus welcher einzelnen E-Mail und nicht über welchen Link. Das gilt auch, wenn du dich erst nach dem Klick im selben Browser-Tab oder in der geöffneten App anmeldest. Daraus entstehen die Übersichten in der Verwaltung, etwa wie viele Konten eine Woche aktiv waren und wie Ratslotse genutzt wird. Die Zählung wird mit deinem Konto gelöscht. Seitenaufrufe zählen wir daneben nur als Summe je Seite und Tag, ohne Konto- oder Gerätebezug. Beim ersten Aufruf in einem Browser-Tab zählen wir außerdem, von welcher Art Seite er kam (etwa Suchmaschine, KI-Dienst, E-Mail oder direkt); dafür wertet der Server den Namen der vorherigen Website aus und speichert nur diese Kategorie, nicht die Adresse. Ob danach im selben Tab eine weitere Seite aufgerufen wurde, zählen wir ebenfalls nur als Summe je Tag. Bei Themenseiten (etwa zur Cäcilienbrücke) zählen wir für Besuche ohne Anmeldung zusätzlich je Tag, welches Thema aufgerufen wurde, aus welcher dieser Kategorien der Besuch kam und ob danach eine weitere Seite oder die Registrierung geöffnet wurde — auch das nur als Summe und ohne Gerätebezug. Kommt ein Besuch ohne Anmeldung und ohne vorherige Website, zählen wir außerdem je Tag, aus dem Netz welches Anbieters (etwa eines Rechenzentrums oder Internetanbieters) und mit welcher Browserfamilie (etwa Firefox) er kam, um automatische Abrufe zu erkennen. Dafür schlägt der Server die IP-Adresse in einer Liste nach, die bei uns liegt; IP-Adresse und genaue Browserkennung speichern wir dabei nicht. Namen von Netzen mit weniger als zehn Besuchen an einem Tag entfernen wir mit dem ersten solchen Besuch eines späteren Tages. Browser, die sich als automatisiert gesteuert ausweisen, zählen wir nicht.</li>
              <li><strong>Eigener Agent (MCP, nur mit dem Recht „MCP-Zugang“):</strong> Schließt du einen eigenen KI-Agenten an Ratslotse an, speichern wir je Werkzeugaufruf mit deinem Konto: Zeitpunkt, Werkzeug, den Namen des Agenten bzw. Schlüssels, Dauer, ob der Aufruf gelang, die Zahl der Treffer, welche Angaben gesetzt waren und ihre Werte (etwa Suchtext, Gremium, Zeitraum), Texte gekürzt und ohne Kontaktdaten. Damit sehen wir, wie Agenten den Zugang nutzen und wo die Suche nichts findet. Suchtext und Werte löschen wir nach 90 Tagen, die übrigen Angaben nach einem Jahr, alles zusammen mit deinem Konto. Bei einer Verbindung per Anmeldung (OAuth) speichern wir außerdem Name und Rücksprungadresse des Agenten und nur Prüfsummen seiner Zugangsschlüssel.</li>
              <li><strong>Themen verfolgen nur mit E-Mail-Adresse:</strong> Auf Beschluss- und Themenseiten kannst du ein Thema ohne Registrierung verfolgen. Wir schicken dir dann eine E-Mail mit einem Bestätigungslink. Erst mit deinem Klick speichern wir deine Adresse und das Thema. Wir schreiben dir, wenn das Thema auf einer Tagesordnung steht oder entschieden ist. Unter jeder dieser E-Mails kannst du sie abbestellen. Bestellst du alle ab und hast dich nicht registriert, löschen wir deine Adresse und deine Themen.</li>
              <li><strong>Mailprotokoll:</strong> Welche Service- und Benachrichtigungs-Mails an dein Konto gingen (Anlass, Betreff, Zeitpunkt, Zustellkennung) — damit sich Fragen wie „warum kam keine Mail?" beantworten lassen. Es wird mit deinem Konto gelöscht.</li>
              <li><strong>Tippspiel zur Wahl:</strong> Spielst du mit, speichern wir den Namen, den du dafür wählst, optional eine Parteizugehörigkeit und deine Tipps. <strong>Name, Partei und Platzierung sind in der Rangliste öffentlich sichtbar</strong> — wähle also keinen Namen, der dich ungewollt erkennbar macht. Ohne Konto erkennt dich das Spiel an einem Cookie (siehe unten), in Konto-Runden an deinem Konto.</li>
              <li><strong>Geteilte Antworten:</strong> Wenn du ausdrücklich „Teilen" auswählst, speichern wir Frage, Antwort und die dazugehörigen Belege unter einem nicht erratbaren öffentlichen Link. Jede Person mit dem Link kann den Inhalt lesen und melden. Der Link wird mit deinem Konto gelöscht; gemeldete Links können wir vorher entfernen.</li>
              <li><strong>Rückmeldungen zu Einordnungen:</strong> Wenn du bei „Ideen aus anderen Städten" angibst, ob eine Einordnung stimmt, speichern wir deine Antwort mit deinem Konto, damit du sie wiedersiehst und wir die Einordnungen prüfen können. Sie werden mit deinem Konto gelöscht.</li>
              <li><strong>Notizen (optional):</strong> Notizen zu Tagesordnungspunkten und Beschlüssen werden auf deinem Gerät verschlüsselt, bevor sie an uns gehen. Den Schlüssel schließt ein Passkey auf (über die WebAuthn-Erweiterung „PRF“; der Passkey selbst bleibt in deinem Schlüsselbund) oder eine eigene Notiz-Passphrase. Wir speichern nur den verschlüsselten Text, den verpackten Schlüssel und je Passkey dessen Kennung und eine Gerätebezeichnung wie „iPhone“ — die Notizen können wir nicht lesen. Sichtbar ist, zu welchem Punkt es eine Notiz gibt, wann sie geändert wurde und wie lang sie ungefähr ist. Wählst du „Auf diesem Gerät offen lassen“, liegt der Schlüssel in deinem Browser (IndexedDB), nicht exportierbar. Text, der noch nicht gespeichert werden konnte, etwa ohne Netz, liegt bis dahin verschlüsselt auf deinem Gerät (im Browser im localStorage); mit dem Abmelden wird er gelöscht. Notizen, Schlüssel und Passkey-Einträge werden mit deinem Konto gelöscht.</li>
              <li><strong>Gemeinsame Notizen (optional):</strong> Eine gemeinsame Notiz schreiben mehrere Konten zusammen. Ihr Inhalt wird wie deine eigenen Notizen auf den Geräten der Mitglieder verschlüsselt; jede gemeinsame Notiz hat einen eigenen Schlüssel, den nur die Mitglieder haben, und wir speichern nur verschlüsselte Stände und Änderungen. Eingeladen wird per Link oder per E-Mail-Adresse eines Kontos. Beim Link wird der Teil, der den Schlüssel öffnet, von deinem Browser nicht an uns gesendet. Bei einer Einladung per Adresse speichern wir, wer wen eingeladen hat, aber nur, wenn es zu der Adresse ein Konto gibt, und nur bis zur Antwort, höchstens 14 Tage. Das eingeladene Konto bekommt dann eine E-Mail, auch wenn es seine übrigen Benachrichtigungen ausgeschaltet hat; abbestellen lässt sie sich in den Einstellungen. Für Einladungen per Adresse hat jedes Konto ein Schlüsselpaar; den öffentlichen Teil speichern wir offen, der private ist mit deinem Notizschlüssel verschlüsselt. Wir sehen, wer Mitglied welcher gemeinsamen Notiz zu welchem Punkt ist, deinen Anzeigenamen sehen die anderen Mitglieder, und wir sehen, wann und wie viel geschrieben wird. Während du in einer gemeinsamen Notiz bist, steht eine Live-Verbindung zu unserem Server; dein Name und die Position deines Cursors gehen verschlüsselt an die anderen Mitglieder. Verlässt du die Notiz oder löschst dein Konto, endet deine Mitgliedschaft; was du geschrieben hast, bleibt den anderen ohne deinen Namen erhalten. Wer eine Notiz leitet, kann sie für alle löschen.</li>
              <li><strong>Server-Logs:</strong> beim Aufruf technische Daten wie IP-Adresse, Zeitpunkt und User-Agent — zur Sicherheit und Fehleranalyse.</li>
            </ul>
          </Section>

          <Section title="Zwecke und Rechtsgrundlagen">
            <p>
              Bereitstellung von Konto, Themen und Benachrichtigungen zur Erfüllung des Nutzungsverhältnisses
              (Art. 6 Abs. 1 lit. b DSGVO). Server-Logs und Sicherheit auf Grundlage des berechtigten Interesses am
              sicheren Betrieb (Art. 6 Abs. 1 lit. f DSGVO). Das Speichern von Gesprächen erfolgt nur mit deiner
              Einwilligung (Art. 6 Abs. 1 lit. a DSGVO), die du in den Einstellungen jederzeit widerrufen kannst.
              Nutzungszählung, Mailprotokoll und Rückmeldungen zu Antworten dienen dem berechtigten Interesse, den
              Dienst zuverlässig zu betreiben und zu verbessern (Art. 6 Abs. 1 lit. f DSGVO).
            </p>
          </Section>

          <Section title="Empfänger / Auftragsverarbeiter">
            <p>Zur Erbringung des Dienstes setze ich folgende Dienstleister ein:</p>
            <ul className="list-disc space-y-1 pl-5">
              <li><strong>Hosting:</strong> Hetzner Online GmbH (Serverstandort EU). Betrieb der Server und Verarbeitung von Server-Logs.</li>
              <li><strong>KI-Verarbeitung (OpenRouter):</strong> „Frag den Rat"-Anfragen und Fragen an Lotti werden zur Beantwortung über den Vermittler OpenRouter (USA) an KI-Sprachmodelle übermittelt, die <strong>ausschließlich in Rechenzentren in der EU</strong> laufen, jeweils mit der Zusage, Anfragen nicht zu speichern („Zero Data Retention"). Die Antworten und die vorbereitende Auswertung deiner Frage (Suchbegriffe) erzeugen Modelle von OpenAI bei Microsoft Azure in der EU. Zur Qualitätssicherung prüft ein Modell von Anthropic bei Google Cloud bzw. Amazon Web Services in der EU außerdem eine zufällige Stichprobe von Lottis Antworten nachträglich — dafür gehen Frage, Antwort und der Seitenausschnitt noch einmal über OpenRouter. Dasselbe gilt für die Beschreibung, die Lotti zu einem neu angelegten Thema vorschlägt, und für die Prüfung, ob ein Thema zu allgemein ist. Eine Ausnahme gilt für das Fragefeld auf Themenseiten: Ob eine Frage zum Thema der Seite gehört, beurteilt vorab ein Entscheidungsmodell von TypeSafe AI in den USA — ebenfalls über OpenRouter und mit der Zusage, Anfragen nicht zu speichern und nicht zum Training zu verwenden. Dorthin gehen deine Frage, der bisherige Verlauf des Gesprächs und die Beschreibung der Themenseite; die Antwort entsteht weiterhin in der EU. Darüber hinaus gehen diese Anfragen nicht an Anbieter außerhalb der EU; sollte das bei einer längeren Störung vorübergehend nötig werden, steht es hier. Ausgeschlossen sind in jedem Fall Anbieter, die Anfragen zum Training verwenden, und Anbieter mit Sitz in China. Gespeichert wird bei uns das Urteil mit der Seite, auf der gefragt wurde; Frage und Antwort samt Konto-Zuordnung nur, wenn du das Speichern deiner Gespräche erlaubt hast, und sie werden mit deinem Konto gelöscht. <strong>Bitte gib keine personenbezogenen oder sensiblen Daten in die Fragen ein.</strong></li>
              <li><strong>Resend:</strong> Versand von Benachrichtigungs-E-Mails (wenn du E-Mail als Kanal wählst oder ein Thema nur mit deiner E-Mail-Adresse verfolgst) samt der Bestätigung dafür und der seltenen Ankündigung „Neu bei Ratslotse“, die auch ohne gewählten Kanal per Mail kommt und sich in den Einstellungen einzeln abschalten lässt.</li>
              <li><strong>CARTO:</strong> Die Kartendarstellung lädt Kartenkacheln von CARTO; dabei wird deine IP-Adresse an CARTO übermittelt.</li>
              <li><strong>Apple / Google (Push):</strong> App-Benachrichtigungen werden über den Push-Dienst des Betriebssystems (APNs bzw. FCM) zugestellt — nur, wenn du Push als Kanal aktivierst.</li>
              <li><strong>Apple (Sign in with Apple):</strong> Nutzt du die Anmeldung mit Apple, wickelt Apple den Anmeldevorgang ab (Apple Distribution International Ltd., Irland); wir erhalten dabei nur die oben genannte Kennung und E-Mail-Adresse. Rechtsgrundlage ist die Vertragserfüllung (Art. 6 Abs. 1 lit. b DSGVO).</li>
            </ul>
          </Section>

          <Section title="Drittlandübermittlung">
            <p>
              Die KI-Modelle laufen in Rechenzentren in der EU — bis auf die oben genannte Einordnung von Fragen auf
              Themenseiten (TypeSafe AI, USA). Der Vermittler OpenRouter hat seinen Sitz in den USA;
              deine Anfrage läuft über ihn, bevor sie das Rechenzentrum erreicht. Insoweit ist eine Übermittlung in
              ein Land außerhalb der EU/des EWR möglich. Ich bemühe mich, die Verarbeitung auf Anbieter mit
              angemessenem Datenschutzniveau bzw. geeigneten Garantien zu beschränken und keine personenbezogenen
              Inhalte zu übermitteln.
            </p>
          </Section>

          <Section title="Cookies und lokale Speicherung">
            <p>
              Ratslotse setzt ein technisch notwendiges Cookie zur Anmeldung (Session). Spielst du ohne Konto beim
              Tippspiel mit, kommt ein zweites hinzu, das dich als Mitspieler*in wiedererkennt und nach 30 Tagen
              abläuft; es enthält nur ein zufälliges Geheimnis, gespeichert wird bei uns lediglich dessen Prüfsumme.
              Im Browser und in der App werden außerdem einige technisch notwendige Daten lokal auf deinem Gerät
              gespeichert (localStorage): deine Design-Einstellung (hell/dunkel), ob du dich auf diesem Gerät mit einem
              Passkey anmeldest, in der App das Anmelde-Token sowie
              ein Zwischenspeicher der zuletzt geladenen Inhalte (bis zu 24 Stunden), damit die App auch offline etwas
              anzeigen kann. Es gibt kein Tracking durch Dritte, keine Werbung und keine Analyse-Software; die
              oben beschriebene Nutzungszählung läuft auf unserem eigenen Server und braucht kein Cookie. Daher ist
              keine Einwilligung (Cookie-Banner) erforderlich (§ 25 Abs. 2 TDDDG).
            </p>
          </Section>

          <Section title="Speicherdauer">
            <p>
              Kontodaten werden gespeichert, solange dein Konto besteht; mit der Löschung des Kontos entfernen wir
              auch Themen, gespeicherte Gespräche, Recherchen, Rückmeldungen, Feedback, Nutzungszählung,
              MCP-Aufrufe und Mailprotokoll. Recherchen ohne Einwilligung ins Speichern von Gesprächen löschen wir schon sieben Tage
              nach Fertigstellung. Server-Logs bewahren wir zur Sicherheit bis zu 180 Tage auf.
              Sicherungskopien der Datenbanken auf dem Server löschen wir nach rund fünf Wochen, verschlüsselte
              Kopien an einem zweiten Ort nach spätestens zwölf Monaten; gelöschte Daten verschwinden aus ihnen
              spätestens dann. Du kannst die Löschung deines Kontos jederzeit selbst unter „Konto"
              auslösen oder verlangen.
            </p>
          </Section>

          {/* Art. 14 DSGVO: Ratslotse verarbeitet die mit Abstand meisten
              personenbezogenen Daten NICHT über seine Nutzer, sondern über
              Mandatsträger — erhoben aus amtlichen Protokollen, also nicht bei
              den Betroffenen selbst. Ohne diesen Abschnitt fehlte die
              Informationspflicht, und Apple liest das Zusammentragen aus
              öffentlichen Quellen ohne Erklärung als Verstoß gegen
              Guideline 5.1.1(viii). */}
          <Section title="Daten von Ratsmitgliedern und Verwaltung">
            <p>
              Ratslotse wertet die öffentlich zugänglichen Dokumente des Ratsinformationssystems der Stadt Oldenburg
              aus. Darin kommen Menschen vor: Ratsmitglieder, sachkundige Bürger*innen, Ausschussvorsitzende und
              Beschäftigte der Verwaltung. Diese Daten stammen nicht von den Betroffenen selbst, deshalb informiert
              dieser Abschnitt nach Art. 14 DSGVO.
            </p>
            <ul className="list-disc space-y-1 pl-5">
              <li>
                <strong>Welche Daten:</strong> Name, Fraktion bzw. Gruppe und Parteizugehörigkeit, Mitgliedschaften
                und Ämter in Gremien samt Zeiträumen, protokollierte Anwesenheit, sinngemäß zusammengefasste
                Wortbeiträge und eingebrachte Anträge — jeweils mit Datum und Gremium.
              </li>
              <li>
                <strong>Woher:</strong> ausschließlich aus den veröffentlichten Einladungen, Vorlagen, Niederschriften
                und Beschlüssen unter{" "}
                <a href={RIS_BASE} target="_blank" rel="noopener noreferrer" className="textlink">
                  {RIS_HOST}
                </a>
                . Es werden keine weiteren Quellen zusammengeführt, keine Profile aus sozialen Netzwerken ergänzt und
                keine Kontaktdaten, Anschriften oder Angaben aus dem Privatleben erhoben.
              </li>
              <li>
                <strong>Eigene Angaben:</strong> Auf manchen Seiten stehen ein Text und Kontaktdaten, die mir die
                Person selbst dafür geschickt hat, als eigene Angabe gekennzeichnet. Grundlage ist ihre Einwilligung
                (Art. 6 Abs. 1 lit. a DSGVO); E-Mail und Telefon erscheinen erst auf Klick. Eine Nachricht an{" "}
                <a href={KONTAKT_MAILTO} className="textlink">{KONTAKT_EMAIL}</a> genügt, um sie zu ändern oder zu
                löschen.
              </li>
              <li>
                <strong>Wozu und auf welcher Grundlage:</strong> die Arbeit des Stadtrats nachvollziehbar zu machen
                (Art. 6 Abs. 1 lit. f DSGVO). Das berechtigte Interesse ist die öffentliche Kontrolle politischer
                Entscheidungen; verarbeitet wird deshalb nur, was Personen in Ausübung ihres öffentlichen Mandats
                oder Amtes tun, nicht ihre Privatsphäre. Wortbeiträge werden als Zusammenfassung wiedergegeben, nicht
                als wörtliches Zitat.
              </li>
              <li>
                <strong>KI-Antworten:</strong> Für die Beantwortung einer Frage können Ausschnitte dieser Dokumente
                — und damit auch Namen von Mandatsträger*innen — an den KI-Dienst übermittelt werden. Antworten
                belegen jede Aussage mit der Quelle; maßgeblich bleibt das amtliche Original.
              </li>
              <li>
                <strong>Speicherdauer:</strong> solange die zugrunde liegenden Dokumente amtlich veröffentlicht sind
                und Ratslotse betrieben wird.
              </li>
              <li>
                <strong>Widerspruch und Korrektur:</strong> Wer in diesen Daten vorkommt, kann der Verarbeitung nach
                Art. 21 DSGVO widersprechen sowie Auskunft, Berichtigung oder Löschung verlangen — formlos an{" "}
                <a href={KONTAKT_MAILTO} className="textlink">{KONTAKT_EMAIL}</a>.
                Fehlerhafte Zuordnungen (etwa Namensverwechslungen) korrigiere ich auch ohne förmlichen Antrag; ein
                Hinweis genügt. Bei einem Widerspruch prüfe ich im Einzelfall, ob das öffentliche Interesse an der
                Nachvollziehbarkeit einer konkreten Entscheidung überwiegt. Während der Prüfung blende ich die Daten
                aus; du erhältst innerhalb eines Monats Antwort.
              </li>
              <li>
                <strong>Nach einem erfolgreichen Widerspruch:</strong> Es gibt keine Profilseite mehr, und Beiträge
                erscheinen ohne Namen. Bestehen bleiben die Originaldokumente der Stadt, der Name in einzelnen
                Beschlüssen zum Mandat und ein Eintrag in einer geschützten Liste, die nur das erneute Einlesen
                verhindert.
              </li>
            </ul>
          </Section>

          <Section title="Deine Rechte">
            <p>
              Du hast das Recht auf Auskunft, Berichtigung, Löschung, Einschränkung der Verarbeitung,
              Datenübertragbarkeit und Widerspruch (Art. 15–21 DSGVO). Wende dich dafür an die oben genannte
              Kontaktadresse. Außerdem besteht ein Beschwerderecht bei einer Datenschutz-Aufsichtsbehörde, z. B. der
              Landesbeauftragten für den Datenschutz Niedersachsen.
            </p>
          </Section>
        </div>

        <footer className="mt-12 border-t border-border pt-6 text-sm text-muted-foreground">
          <Link href="/impressum" className="textlink">Impressum</Link>
          {" · "}
          <Link href="/" className="hover:text-foreground">Startseite</Link>
        </footer>
      </main>
    </div>
  );
}
