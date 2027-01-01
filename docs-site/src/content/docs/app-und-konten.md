---
title: App & Konten
description: Native SwiftUI-App, Anmeldung und Kontofunktionen wie Benachrichtigungen und persönliche Daten.
---

Seit Version 2.0 hat Ratslotse eine eigene **SwiftUI-App** für iPhone und iPad.
Sie nutzt direkt dasselbe FastAPI-Backend wie die Website. Im Web
authentifiziert ein Cookie die Sitzung, in der App ein Bearer-Token aus
dem Keychain. Seit der Umstellung auf die native App nutzt sie keine
WebView mehr.

## Native App (SwiftUI)

Das Projekt liegt unter `ios/`, sein technischer Einstiegspunkt ist
`ios/README.md`. Es besteht aus drei lokalen Swift Packages:

| Paket | Verantwortung |
|---|---|
| `RatslotseAPI` | URLSession, Codable-Verträge, Keychain, SSE und Link-Routing |
| `RatslotseDesign` | Farben, Schriften und SwiftUI-Bausteine der Ratslotse-Designsprache |
| `RatslotseFeatures` | Auth, Heute, Fragen, Rat, Themen, Quiz und Konto |

Die App läuft ab iOS 17 auf iPhone und iPad. Sie nutzt native Systembausteine:
Sign in with Apple, APNs, Universal Links, `NWPathMonitor`, MapKit, EventKit und
das Share-Sheet. Der Ratsdialog verbindet sich per POST und SSE direkt mit
FastAPI. Ausführliche Recherchen setzt die App nach einem Verbindungsabbruch
ab dem letzten Ereignis fort.

Öffentlich genannt wird die App erst, wenn sie im App Store steht. Bis dahin
tragen Changelog-Einträge nur über die App `schalter: app-oeffentlich` und
bleiben beim Versionsschnitt liegen.

Auch der Erststart ist nativ: Lotti begrüßt vor der Anmeldung und führt danach
durch Gremien-Abos, automatisch beschriebene Themen und Push. Alle drei Schritte
lassen sich überspringen. `UserDefaults` speichert den lokalen Fortschritt.
`GET/POST /api/onboarding/setup` speichert ihn zusätzlich beim Konto. So
lässt sich die Einrichtung nach einem Gerätewechsel oder einer
Neuinstallation fortsetzen. In den Kontoeinstellungen kann sie erneut
geöffnet werden.

Die Seite einer Sitzung zeichnet `SessionDetailView` aus demselben Feld
`course` wie das Web (Etappen, wichtige Punkte, Weg der Vorlagen; siehe
[Sitzungen](/docs/sitzungen/)). Ab 860 Punkt Breite, also auf dem iPad im
Querformat, steht die Tagesordnung links und der gewählte Punkt daneben. Ein
geteilter Link auf einen Punkt öffnet dort dieselbe Ansicht mit diesem Punkt.
Liefert ein älterer Server kein `course`, zeigt die App eine einzige Etappe.

Der Release-Build behält `de.ratslotse.app`. Debug verwendet
`de.ratslotse.dev`, damit Entwicklungs- und Release-Build getrennt installiert
sein können. Vorhandene TestFlight-Anmeldungen werden einmalig aus
`CapacitorStorage.access_token` in den Keychain übernommen.

```bash
xcodegen generate --spec ios/project.yml
swift test --package-path ios/Packages/RatslotseAPI
xcodebuild -project ios/Ratslotse.xcodeproj -scheme Ratslotse \
  -configuration Debug -destination 'platform=iOS Simulator,name=Ratslotse iPhone 17' \
  CODE_SIGNING_ALLOWED=NO build
```

## Mobiler Plattformstand

Es gibt genau eine App: die SwiftUI-App unter `ios/`. Die frühere
Capacitor/WebView-App für iOS wurde nach dem Paritätsabgleich entfernt, das
unveröffentlichte Android-Gerüst (statischer Next-Export in einer WebView) im
November 2026 ebenfalls — samt `capacitor.config.ts`, `build:mobile` und den
JS-Brücken für Token, Push und App-Links. `web/frontend/` ist seitdem nur noch
die Webanwendung.

Was davon im Web geblieben ist, gilt dort für sich:

- **Tab-Leiste unten statt Sidebar** (`MobileBottomNav` vs. `DesktopSidebar`
  in `components/nav.tsx`) greift auf allen schmalen Viewports.
- **Safe-Area:** `viewportFit: "cover"` liefert echte
  `env(safe-area-inset-*)`-Werte, Topbar, Tab-Leiste und Offline-Pille rechnen
  damit (`app/layout.tsx`).
- **Offline-Pille** (`components/offline-pill.tsx`): hört auf
  `navigator.onLine` und die `online`/`offline`-Events.
- **Query-Parameter statt Pfadsegmente** für Detailseiten
  (`/council/decision?id=…`, `lib/routes.ts`). Entstanden ist die Regel für
  den statischen Export; sie bleibt als Konvention, weil Mails, geteilte Links
  und die iOS-App diese Adressen kennen.

## Anmeldung

Passwörter werden mit **scrypt** gehasht, Sitzungs-Token sind
**HS256-JWTs**, signiert mit `WEB_JWT_SECRET` — beides stdlib-pur in
`web/backend/app/security.py` (kein passlib/bcrypt/cryptography).

**Web:** Login/Registrierung setzen ein `access_token`-Cookie — `httponly`,
`samesite=lax`, `secure` gesteuert über `COOKIE_SECURE` (Default `True`),
Laufzeit `ACCESS_TOKEN_EXPIRE_MINUTES` (Default 90 Tage). Page-JS sieht das
Token nie.

**App:** Der Client schickt den Header `X-Client` und nennt darin seine
Plattform — `ios` aus der nativen App; Browser schicken den Header gar nicht.
`android` (aus der entfernten Capacitor-Hülle) und `app` bleiben als Altwerte
gültig, weil im Feld Stände laufen, die `app` noch senden. Die Zuordnung macht
`web/backend/app/clients.py`. Unbekannte Werte ordnet das Backend
`web` zu, damit die Statistiktabelle nur bekannte Client-Werte enthält. Erkennt das Backend einen der nativen Werte,
liefert es zusätzlich ein **langlebiges Token im Antwort-Body**
(`app_access_token_expire_minutes`, Default 90 Tage), das die SwiftUI-App im
Keychain ablegt und als `Authorization: Bearer …` mitschickt.
`deps.get_current_user` akzeptiert beides — Bearer zuerst, sonst Cookie. Reset
und Passwortwechsel liefern unmittelbar ein Ersatz-Token, weil beide die
`token_version` erhöhen.

**Angemeldet bleiben:** Beide Sitzungen verlängern sich still bei Nutzung, sonst
stünde man nach Ablauf der Laufzeit trotz täglicher Nutzung wieder vor dem
Login.

- *Web:* Die Middleware `SitzungsVerlaengerung` (`web/backend/app/session.py`,
  rohes ASGI, damit der SSE-Strom der KI-Frage unberührt bleibt) hängt ein
  frisches Cookie an die Antwort, sobald weniger als
  `SESSION_RENEW_WITHIN_MINUTES` (Default 45 Tage, `0` schaltet ab) Restlaufzeit
  übrig sind. Weil das erneuerte Cookie wieder voll läuft, fällt die nächste
  Erneuerung erst eine halbe Laufzeit später an — kein `Set-Cookie` an jeder
  Antwort. Sie greift auf **allen** Routen, auch den öffentlichen; wer nur
  Beschluss-Seiten liest, behält seine Sitzung trotzdem. Ausgenommen sind
  Antworten, die selbst schon ein Cookie setzen (Login, Logout,
  Passwortwechsel — sonst überschriebe die Verlängerung das Abmelden), sowie
  `401`-Antworten.
- *App:* Cookies helfen dort nicht. Stattdessen liefert `GET /api/auth/me` an
  native Clients ein frisch datiertes Token, das der native `APIClient` im
  Keychain ersetzt — die App fragt den Endpunkt bei jedem Start.

Der Widerruf bleibt davon unberührt: Das erneuerte Token trägt dieselbe
`token_version` wie das alte.

**Widerruf** läuft über `web_users.token_version`: Der Wert steckt als `ver` im
Token; passt er nicht mehr zur Zeile, ist die Sitzung ungültig. Erhöht wird er
bei Passwort-Änderung und Passwort-Reset. `POST /api/auth/logout` löscht nur das
Cookie (`lib/auth.tsx`). Die native App entfernt ihr Token zusätzlich aus dem
Schlüsselbund und meldet vorher ihren Push-Token ab.

| Endpunkt | Zweck | Limit |
|---|---|---|
| `POST /api/auth/register` | Konto anlegen (E-Mail, Passwort ≥ 8 Zeichen, optional `display_name`) | 5 / 5 min |
| `POST /api/auth/login` | Anmelden | 10 / min |
| `POST /api/auth/logout` | Session-Cookie löschen | — |
| `GET /api/auth/me` | aktuelles Konto (`UserOut`) | — |
| `POST /api/auth/forgot-password` | Reset-Link (1 h gültig); antwortet **immer** 200, verrät also nicht, ob ein Konto existiert | 5 / 15 min |
| `POST /api/auth/reset-password` | neues Passwort setzen, danach alle Sitzungen ungültig | — |
| `POST /api/auth/verify-email` | Adresse bestätigen (Link 24 h gültig) → Konto wird aktiv; derselbe Endpunkt schließt auch einen **Adresswechsel** ab | — |
| `POST /api/auth/resend-verification` | Bestätigungslink erneut senden — an die neue Adresse, wenn ein Wechsel schwebt | 5 / 15 min |
| `POST /api/account/change-email` | Adresswechsel anstoßen (Passwort bzw. Apple-Re-Auth) | 5 / 15 min je Konto |
| `DELETE /api/account/change-email` | schwebenden Wechsel verwerfen | — |
| `POST /api/auth/apple` | Sign in with Apple | 10 / min |
| `POST /api/auth/passkey/signup/options`, `…/signup` | Mit Passkey registrieren (Schalter `passkey-anmeldung`) | 5 / 5 min bzw. 10 / min |
| `POST /api/auth/passkey/login/options`, `…/login` | Mit Passkey anmelden; die Optionen auch zum Bestätigen beim Löschen und Adresswechsel | 30 / min bzw. 10 / min |
| `GET/POST /api/account/passkeys`, `DELETE …/{id}` | Passkeys im Konto | 10 / 15 min je Konto |

Die Registrierung braucht **keine Admin-Freigabe**: Wer die E-Mail bestätigt,
ist aktiv; die Admins bekommen nur eine FYI-Mail. Ohne konfigurierten
E-Mail-Versand (`RESEND_API_KEY` fehlt) wird die Verifikation übersprungen —
sonst ließe sich das Konto nie bestätigen. Solange ein Konto nicht aktiv ist,
zeigt die Oberfläche einen Hinweis statt der Inhalte und pollt `/auth/me`
(`app/(app)/layout.tsx`); serverseitig blockt `require_active`.

**Wegwerf-Adressen bekommen keine Mail** (seit 09/2026, still seit 11/2026).
Die Bestätigung hält sie nicht ab — ein Zehn-Minuten-Postfach empfängt den
Link genauso. Erkannt werden sie an der Domain (samt Eltern-Domains) über
`kern/disposable_email_domains.txt`, eine öffentlich gepflegte Liste mit rund
10.000 Anbietern (CC0), die der Herzschlag wöchentlich nachzieht
([Betrieb](/docs/betrieb/#der-herzschlag)).

Bis 11/2026 antworteten Registrierung und Adresswechsel darauf mit 400 und
einem Satz ohne Grund. Seitdem weisen sie **gar nicht** ab: Das Konto
entsteht, die Antwort ist dieselbe wie immer — nur geht an eine
Wegwerf-Adresse keine Mail raus (`kern.email.send_email` lässt sie fallen,
egal aus welchem Anlass). Das Konto bleibt damit unbestätigt, auch auf
Servern ohne Mail-Versand, und wer es angelegt hat, glaubt, die Mail sei nicht
angekommen. Eine Abweisung war selbst ein Signal: Wer sie sah, probierte die
nächste Domain. Die Sperre sitzt am Versand und nicht an der Registrierung,
weil „Passwort vergessen“ die Adresse mitbestätigt — ein still angelegtes
Konto käme darüber sonst doch noch herein.

Im Admin-Panel trägt ein solches Konto das Abzeichen *Wegwerf-Adresse*
(`disposable_email` in `GET /api/admin/users`, live berechnet: Zieht die Liste
einen Anbieter nach, sind auch die älteren Konten markiert). Auf dev, wo jedes
Konto freigeschaltet werden muss, ist das die Stelle, an der es auffällt.
`PROTECTED_DOMAINS` in `kern/disposable_email.py` nennt Anbieter, die nie als
Wegwerf gelten, darunter Apples `privaterelay.appleid.com`. Die Domain steht
im Server-Log, die Adresse nie. Die Repo-Datei nachziehen:
`scripts/update_disposable_domains.py --schreiben`.

**Abgewiesene Registrierungen werden gezählt.** Sichtbar war bis 09/2026 nur,
wer durchkam — wer an der Bremse oder am Wegwerf-Riegel hängenblieb,
hinterließ nirgends eine Spur. Die Tabelle `signup_rejections` zählt deshalb
je Tag und Grund (`rate_limit`, `disposable_email`, `duplicate_email` aus
`kern.store.SIGNUP_REJECTION_REASONS`; `disposable_email` zählt seit 11/2026
die still angenommenen Wegwerf-Konten), und zwar **nur** das: keine Adresse,
keine Domain, keine Netzadresse, kein Konto — dieselbe Haltung wie bei
`page_views`. Sichtbar unter `GET /api/admin/stats/signups` und im Admin-Panel
unter *Statistik → Registrierungen*.

`scripts/check_herzschlag.py` schlägt einmal täglich Alarm, wenn in 24 Stunden
zehn oder mehr Konten dazukommen, ebenso viele davon unbestätigt bleiben oder
gestern und heute zusammen zwanzig Versuche abgewiesen wurden. Der Grund für
diese Schwelle: Die FYI-Mail an die Admins geht erst raus, wenn jemand seine
Adresse **bestätigt** hat — ein Skript, das tausend Konten anlegt und nie
einen Link klickt, löst ohne den Herzschlag keine einzige Mail aus.
`duplicate_email` löst bewusst keinen Alarm aus: Wer sein Konto vergessen hat,
landet dort genauso wie jemand, der Adressen durchprobiert.

### Was ohne Konto sichtbar ist

Vier Detail-Endpunkte und ein Endpunkt für die Link-Vorschau antworten
**ohne Anmeldung**, damit geteilte Inhalte direkt aufrufbar sind. Früher
mussten sich Empfänger*innen eines Beschlusslinks registrieren, bevor sie
den Beschluss lesen konnten.

| Endpunkt | Seite |
|---|---|
| `GET /api/council/decision/{decision_id}` | Beschluss |
| `GET /api/council/entity/{slug}` | Thema |
| `GET /api/council/person/{slug}` | Person |
| `GET /api/council/person/{slug}/statement` | eigener Text der Person, `null` ohne |
| `GET /api/council/member-directory` | Ratsmitglieder (Personen-Seite ohne `slug`) |
| `GET /api/council/session/{ksinr}` | Sitzung (die Beschluss-Seite zieht Gremium + Datum daraus) |
| `GET /api/council/preview/{kind}/{key}` | nur Titel + Kurzfassung für die Link-Vorschau |
| `GET /api/council/trends/words`, `…/trends/word`, `…/trends/word/items` | Wortsuche (`/analyse`), je Adresse gebremst |

Der öffentliche Zugriff betrifft die teilbaren Seiten, die Wortsuche und die
Link-Vorschau. Ratslotse bereitet dafür Daten auf, die im amtlichen
Ratsinformationssystem bereits öffentlich einsehbar sind.

:::caution[Die Grenze steht im Backend, nicht im Frontend]
`optional_user` (`web/backend/app/deps.py`) liefert `None` statt eines 401 und
legt **dieselbe Schwelle an wie `require_active`**: Ein unbestätigtes oder
gesperrtes Konto gilt hier als Gast und sieht die öffentliche Fassung. Ohne
das wäre der Weg ein stiller Seiteneingang an der Sperre vorbei.

Persönliches hängt an dieser Prüfung: `follow` (verfolge ich diesen Vorgang?)
kommt nur in die Antwort, wenn wirklich jemand angemeldet ist. Stöbern, Suche,
Analyse, eigene Themen und Benachrichtigungen bleiben zu —
`test_stoebern_und_persoenliches_bleiben_hinter_der_anmeldung` hält diese
Liste fest, damit die Grenze beim nächsten Aufräumen sichtbar ist.

Die Pfadliste im Frontend (`web/frontend/lib/public-routes.ts`) entscheidet nur,
wo statt der Weiterleitung zur Anmeldung die Gast-Hülle erscheint. Sie macht für
sich genommen nichts sichtbar.
:::

Gäste sehen `components/public-shell.tsx` statt der App-Navigation — deren
Ziele verlangen ausnahmslos ein Konto. Die Einladung zum Registrieren steht am
**Ende** der Seite: Erst wer gelesen hat, weiß, wofür sich ein Konto lohnt.
`?weiter=<pfad>` bringt nach Anmeldung, Registrierung oder Apple-Login zurück
zum Ausgangspunkt (nur seiteneigene Pfade, siehe `sicheresZiel`).

Die Gastansicht enthält keinen „Zurück"-Knopf. Bei einem aus einem Messenger
geöffneten Tab kann `router.back()` von Ratslotse wegführen. Die
Sitzungsübersicht als Fallback würde eine Anmeldung verlangen.
`history.length > 1` unterscheidet diese Fälle nicht, weil es auch
Einträge anderer Websites zählt.

### Kurze Adressen für Filme und Beiträge

Was in einem Film gesagt oder eingeblendet wird, muss man abtippen können:

| Adresse | führt zu |
|---|---|
| `/analyse` | Wortsuche ohne Konto (`app/(app)/analyse`); wer angemeldet ist, landet auf `/council?tab=analysis` (`proxy.ts`) |
| `/sitzung` | nächste Ratssitzung mit Tagesordnung, sonst die letzte (`app/sitzung/route.ts`) |
| `/bruecke`, `/brücke` | Themenseite der Cäcilienbrücke (`next.config.mjs`) |
| `/insta` | Seite hinter dem Link im Instagram-Profil (`app/insta`), `noindex`: je Reel eine Karte, das Wort zählt gleich dort; `/analyse?wort=…` führt weiter |

Die Weiterleitungen hängen `utm_source=instagram` an, damit die Besuche in der
Statistik unter „soziale Netzwerke“ stehen: Eine abgetippte Adresse hat keinen
Referrer. Sie sind nie dauerhaft (307), ein kurzes Wort kann später etwas
anderes meinen.

### Die Startseite

`/` ist die Seite für Gäste; wer angemeldet ist, landet auf „Heute“ (außer mit
`?start=1`). Mit dem Schalter `startseite-suche` steht dort die neue Fassung
(`components/landing/`), ohne ihn die bisherige (`classic.tsx`). Welche gilt,
entscheidet der Server beim Ausliefern anhand von `GET /api/app-config`; eine
zweite Fassung lädt der Browser nie nach.

- **Suchfeld im Kopf** (`components/landing/search-field.tsx`). Ohne
  JavaScript ist es ein Formular nach `/suche?q=…`. Mit JavaScript zeigt es
  beim Tippen eine Vorschau aus `GET /api/council/public-search?sort=preview`:
  die passende Themenseite (`topic`), bis zu drei Beschlüsse und den Weg zu
  allen Treffern. `topic` ist strenger als die Themenliste der Suche: Ein Wort
  muss ein Wort des Namens beginnen, ein kurzes muss es sein, und bei mehreren
  gleich guten Namen bleibt das Feld leer (`council/landing.py`,
  `topic_named`). Bei den Beschlüssen stehen die vorn, die das Wort im Titel
  tragen. Bremst der Endpunkt
  (60 Abrufe in fünf Minuten je Netzadresse) oder fehlt das Netz, bleibt der
  Weg zu allen Treffern stehen.
- **Eine ganze Frage** (`lib/frage-erkennung.ts`) braucht ein Konto. Sie reist
  als `?weiter=/fragen?q=…` durch Registrierung und Anmeldung. Beide Seiten und
  der Hinweis „Bitte bestätige deine E-Mail“ zeigen sie an, „Frag den Rat“
  beantwortet sie nach der Anmeldung.
- **Stichwörter und „Zuletzt im Rat“** kommen aus `GET /api/council/landing`
  (`council/landing.py`): die wichtigen Punkte der jüngsten Ratssitzungen mit
  ihrem Stand, dieselbe Auswahl wie auf der Sitzungsseite. Abgesetzte Punkte
  fehlen. Die Stichwörter sind eine feste Wortliste, geordnet danach, was in
  den Tagesordnungen der letzten 60 Tage am weitesten reicht.
- **Große Themen** sind die Themenseiten aus `GET /api/council/topic-pages`
  mit Titelbild (400 und 640 px breit) und Bildnachweis
  (`components/grosse-themen.tsx`).
- **Die Beispielantwort** (`components/landing/example-answer.tsx`) ist von
  Hand gesetzt und nennt im Code, woher jede Zahl stammt.

Ob die Seite weiterführt, zeigen die Aufrufe von Startseite, Suche, Themenseiten
und Registrierung vor und nach dem Einschalten (Messung `startseite-suche`).

### Suchmaschinen und KI-Agenten

Seit 12/2026 dürfen Suchmaschinen und die Agenten hinter KI-Suchen
(OAI-SearchBot, PerplexityBot, Claude-User …) die offenen Ratsseiten lesen.
Crawler, die Trainingsdaten sammeln, sind ausgesperrt — dieselbe Liste wie im
Ratsinformationssystem der Stadt: GPTBot, ClaudeBot, CCBot, Google-Extended,
Applebot-Extended, meta-externalagent, dazu seit 03.12.2026 Bytespider,
Amazonbot, anthropic-ai, cohere-training-data-crawler, Diffbot, AI2Bot und
PanguBot. Regeln und Begründung stehen in
`web/frontend/lib/robots.ts`, `web/frontend/lib/robots.test.ts` prüft sie so,
wie Google sie liest (die längste passende Regel gewinnt).

| Pfad | Für Crawler |
|---|---|
| `/council/decision`, `/council/sitzung`, `/council/punkt`, `/council/thema`, `/council/archiv`, `/suche` | offen (Suchergebnisse mit `noindex, follow`) |
| `/haushalt` und Unterseiten | offen seit 12/2026 — rendern für Gäste auf dem Server mit den Daten ihres ersten Abrufs (`lib/haushalt-ssr.ts`); je Bereich eine Seite in `pages.xml` |
| `/council/person` | offen seit 12/2026 — Ratsmandate und Ämter der Verwaltung; Seiten beratender Ausschussmitglieder tragen `noindex`, die Sitemap (`people.xml`) zieht dieselbe Grenze. Kontaktdaten aus dem Ratsinfo stehen dort ohnehin nicht |
| `/council/sitzung/mitlesen`, alles Übrige unter `/council` | gesperrt — Live-Ansicht bzw. nur mit Konto |
| Varianten mit `?suche=` (Beschluss) und `&top=` (Sitzung) | gesperrt — dieselbe Seite mit Rücksprung bzw. Sprungziel |
| App-Bereiche hinter der Anmeldung, Konto-Seiten, `/tipp`, `/api/` | gesperrt |

Auf dev sperrt `robots.ts` weiterhin alles.

**Ob es wirkt, zeigen zwei Zähler** (Admin-Panel, *Statistik → Reichweite*,
`GET /api/admin/stats/traffic`). Beide speichern nur Kategorien aus
`kern/traffic.py`, keinen Host, keinen User-Agent, kein Konto:

- **Herkunft der Besuche.** Beim ersten Aufruf eines Tabs schickt der Browser
  den Host des Referrers (nie den Pfad) und den Wert von `utm_source` mit
  (`lib/aufrufe-melden.ts`). Der Server macht daraus Google, Bing, ChatGPT,
  Perplexity, E-Mail, direkt … und verwirft den Rest (Tabelle
  `visit_sources`).
- **Ging der Besuch weiter?** Die zweite, andere Seite eines Tabs wird einmal
  gemeldet, zusammen mit der Angabe, ob der Tab ohne Verweis begann (`direct`)
  oder nicht (`other`); beides hält der Browser nur in der Tab-Marke. Daraus
  entsteht je Tag die Zahl der Besuche und derer mit zweiter Seite (Tabelle
  `visit_depth`). Der Überblick im Admin-Panel (`GET /api/admin/overview`)
  und die Ansichten *Nutzung* und *Reichweite* rechnen Besuche mit einer Seite
  ohne Verweis und ohne Konto aus den Hauptzahlen heraus und weisen sie
  daneben als „vermutlich automatisch“ aus: So sieht ein nicht erkanntes
  Programm aus, aber auch ein Lesezeichen. Die Liste der Seiten enthält sie
  weiterhin, Tage vor dem 19.12.2026 ebenso. Ein Browser, der
  sich als automatisiert ausweist (`navigator.webdriver`), meldet nichts.
- **Aus welchem Netz?** Nur für Besuche ohne Konto und ohne Verweis zählt
  `visit_networks` je Tag den Netzbetreiber und die Browserfamilie. Der Server
  schlägt die Adresse in einer lokalen Liste nach (`kern/ip_networks.py`,
  Quelle iptoasn.com, gemeinfrei) und verwirft sie; kein fremder Dienst erfährt
  von einem Besuch. `check_herzschlag` holt die Liste alle 30 Tage nach
  `data/ip_networks.db`; ohne sie steht dort „Netz unbekannt“. „Rechenzentrum“
  ist eine Deutung des Betreibernamens. Betreiber mit weniger als zehn Besuchen
  am Tag verlieren ihren Namen mit dem ersten gezählten Besuch eines späteren Tages.
- **Welche Themenseite?** Nur für Besuche ohne Konto zählt
  `topic_page_visits` je Tag, Thema und Herkunft: Aufrufe, wie viele danach
  eine zweite Seite öffneten und wie viele die Registrierung. Dafür kommt der
  `slug` von `/council/thema` mit; der Server behält ihn nur, wenn es das
  Thema gibt. Das Admin-Panel zeigt es unter *Nutzung → Themenseiten*
  (`GET /api/admin/usage`): jede kuratierte Seite, auch die ohne Besuch, und
  die meistbesuchten Themen ohne eigene Seite.
- **Crawler-Abrufe.** Crawler führen kein JavaScript aus, der Zähler im
  Browser sieht sie also nie. Der Next-Proxy sieht jeden Abruf der offenen
  Ratsseiten, von `robots.txt`, den Sitemaps und `llms.txt`
  (`lib/bot-counter.ts`). Er schickt bot-artige User-Agents einmal je Minute
  summiert an `POST /api/page-views/bots`. Der Endpunkt nimmt nur Aufrufe vom
  eigenen Rechner an (kein `X-Forwarded-For`), ordnet sie Bot und Seitenart
  zu und verwirft den User-Agent (Tabelle `bot_hits`). Ein User-Agent ohne
  Kategorie wird nicht gezählt.

**Die Sitemap** ist ein Index (`/sitemap.xml`) mit einer Datei je Jahr der
Sitzung (`/sitemaps/council-2025.xml`), dazu `/sitemaps/topics.xml` und
`/sitemaps/pages.xml` für die festen Seiten. Was hineinkommt, entscheidet das
Backend (`council/store_sitemap.py`, öffentlich über
`GET /api/council/sitemap`, `…/sitemap/{year}` und `…/sitemap/topics`): Sitzungen,
Beschlüsse ohne Teilabstimmungen, öffentliche Tagesordnungspunkte nur mit dem
Schalter `punkt-seite`, Themen nie der Art `person`. `lastmod` ist ein Datum je
Sitzung: das jüngere von Protokoll-Auslesung und Tagesordnungs-Stand. Das
Backend rechnet jede Antwort einmal je Datenstand (`app/response_cache.py`),
das Frontend hält sie eine Stunde. Ist das Backend nicht erreichbar, antworten
die Sitemaps mit 503 statt mit einer verkürzten Liste.

**Kanonische Adressen:** Jede Detailseite nennt ihre bereinigte Adresse
(`alternates.canonical`, `lib/share-metadata.ts`) — auch wenn die Vorschau
ausfällt. Varianten mit `&zeig=`, `&suche=` oder Tracking-Parametern zählen so
nicht als eigene Seiten; die Sitzung aus der Liste (`/council?ksinr=…`) zeigt
auf `/council/sitzung?ksinr=…`.

**Inhalt vom Server.** Beschluss, Sitzung, Tagesordnungspunkt und Thema kommen
fertig im ersten HTML: Titel, Gremium, Datum, Ergebnis, Kurzfassung und
amtlicher Wortlaut, Tagesordnung, Vorlagennummer, Link ins Ratsinfo — dieselbe
Ansicht wie im Browser, kein Extra-Text für Crawler. Drei Teile greifen
ineinander:

- **Die Seite holt ihre Daten selbst** (`web/frontend/lib/page-data.ts`):
  dieselben öffentlichen Endpunkte, ohne Cookie, mit React `cache` (Metadaten
  und Seite fragen einmal) und Next' Daten-Cache (Beschluss und Thema
  zehn Minuten, Sitzung und Punkt eine Minute). Ein Crawler, der alle
  Beschlüsse abläuft, kostet je Beschluss eine Backend-Abfrage pro Fenster.
  Gäste bekommen die Antwort als Startwert (`useFetch(…, { initial })`), der
  Browser fragt nicht nach. Die Namen in Anwesenheitslisten werden vorher
  geleert — die Seiten zeigen nur Zahlen je Fraktion, die Antwort reist aber
  im HTML mit. Die Schalter (`/api/app-config`) kommen mit, damit der Server
  dasselbe rendert wie der Browser. Ein unbekannter Datensatz ist ein echter
  404. Mit Sitzungs-Cookie bleibt alles wie vorher: kein Abruf auf dem
  Server, der Browser holt selbst — nur seine Antwort trägt `follow`.
- **Die Seite rahmt sich selbst**, solange niemand angemeldet ist
  (`components/page-frame.tsx`). Das App-Layout erfährt erst im Browser, wer
  da ist; das Sitzungs-Cookie im Layout zu lesen hätte jede Seite der App
  dynamisch gemacht (`/dashboard`, `/fragen` … sind vorgerendert). Die vier
  Seiten sind ohnehin dynamisch: Ohne Cookie zeichnen sie die Gast-Hülle samt
  Inhalt, mit Cookie das Gerüst wie bisher.
- **Gäste bekommen das Dokument in einem Stück** (`web/frontend/lib/full-page.ts`,
  `proxy.ts`). Ein `loading.tsx` ist eine Suspense-Grenze, und React streamt
  eine Grenze über 12,8 KB als Platzhalter plus `<div hidden>`, auch wenn der
  Inhalt längst fertig ist. Ein Crawler ohne JavaScript sah dann das Gerüst;
  Extraktoren wie Readability verwerfen `hidden`. Ein ganzer Seitenaufruf ohne
  Sitzungs-Cookie geht deshalb an dasselbe Seitenmodul unter `/full-page/…`,
  ohne Ladegrenze darüber. Entschieden wird am Cookie, nicht am User-Agent;
  Navigation in der App und Angemeldete behalten `loading.tsx`.

Dazu schlankes JSON-LD (`lib/structured-data.ts`): die Sitzung als `Event`
(nur auf der Sitzungsseite, mit den Feldern, die Googles Event-Prüfung
erwartet), Beschluss und Punkt als `WebPage` mit `recordedAt` (ein Verweis
per `@id` auf die Sitzung) und `isBasedOn` (dem Ratsinfo), das Thema als
`CollectionPage`. Sitzung, Beschluss und Punkt tragen ihren Weg durchs Archiv
als `BreadcrumbList` (Ratsarchiv › Gremium › Jahr › Sitzung). Eine Sitzung
ohne Ort, die man besuchen kann (Videokonferenz, Umlaufverfahren), ist eine
`WebPage`, kein `Event`.

**`/llms.txt`** beschreibt in wenigen Zeilen, was Ratslotse ist und welche
Adressmuster es gibt (`web/frontend/app/llms.txt/route.ts`). Zeilen zu Seiten
hinter einem Schalter erscheinen nur, solange er an ist. Der MCP-Server steht
dort bewusst nicht: Er ist kein öffentliches Angebot, der Zugang wird je
Konto vergeben.

**Die Wege hinein: Ratsarchiv und Suche ohne Konto** (seit 12/2026). Vorher
erreichte man eine Sitzungsseite nur über einen ihrer Beschlüsse oder die
Sitemap, und die Suche verlangte ein Konto — ein Agent hatte keine Adresse,
in die er ein Stichwort einsetzen konnte.

- `/council/archiv` listet alle Gremien und Jahre, `?gremium=…` ist die Seite
  eines Gremiums (nächster Punkt), `?jahr=…` zeigt die Sitzungen eines Jahres
  nach Monaten, beide zusammen die eines Gremiums in einem Jahr (`GET
  /api/council/archive` und `…/archive/sessions`, aus
  `council/store_sitemap.py`). Jede Sitzungsseite verlinkt ihr Gremium dort,
  die Fußzeile der Gast-Hülle und der Startseite verlinkt Archiv und Suche.
  Die Archivseiten stehen in `pages.xml` der Sitemap.
- Die **Seite eines Gremiums** nennt Vorsitz und Stellvertretung, die
  Stimmen im Halbkreis, alle Mitglieder nach Fraktion mit Link zur Person,
  wer ohne Stimme mitberät, wichtige Beschlüsse und häufige Themen der
  letzten zwei Jahre und die Sitzungen (`GET /api/council/committee?name=…`,
  `app/committee_page.py`). Grundlage ist `council_committee_seats` aus dem
  Ratsinfo, dieselbe Tabelle wie beim Mehrheitsrechner. Wo die Liste dort
  nachweislich falsch oder unvollständig ist, gilt der Beschluss des Rats:
  `council/committee_rules.py` hält die Größe jedes Ausschusses, den
  Ratsvorsitz (`COUNCIL_CHAIR`), umbenannte Gremien (`RENAMED`) und Einträge,
  die aus der vorigen Wahlperiode stehen geblieben sind (`LEFT_OVER`, auch
  für die Personen-Seiten). Fehlt ein Vorsitz im Ratsinfo, steht keiner da.
  Der Verwaltungsausschuss tagt nichtöffentlich und hat deshalb Mitglieder,
  aber keine Sitzungen. Für Suchmaschinen steht die Besetzung als
  `GovernmentOrganization` mit `member` im JSON-LD.
- `/council/person` ohne `slug` ist das Verzeichnis der Ratsmitglieder: der
  gewählte Rat nach Liste mit Wahlbereich (ab Beginn der Wahlperiode aus den
  Wahldaten, vorher aus den Anwesenheitslisten des letzten Jahres), die
  Stadtverwaltung mit Amt und alle früheren Ratsmitglieder seit 2006
  (`GET /api/council/member-directory`). Beratende Ausschussmitglieder fehlen
  dort wie in der Sitemap. Das Archiv verlinkt es, `people.xml` nennt es
  zuerst.
- Mit `slug` steht dort die Person: ihr Sitz im Rat, die Ämter als Zeitleiste,
  Wortbeiträge mit Link zum Beschluss, zuletzt besuchte Sitzungen und unten
  der Hinweis auf eigene Angaben (nächster Abschnitt).
- `/feed.xml` ist ein Atom-Feed der 50 neuesten Beschlüsse (nach
  Sitzungsdatum, je mit Ergebnis und Kurzfassung), `?gremium=…` der eines
  Gremiums (`GET /api/council/feed`, `council/store_sitemap.py`; ein
  unbekanntes Gremium ist 404). Nicht nach Änderungszeit sortiert: Das
  Nachlesen alter Protokolle hätte sonst Beschlüsse von 2006 nach oben
  gespült. `updated` eines Eintrags ist die letzte Änderung seiner Seite.
  Die Archivseiten verlinken den Feed sichtbar und per
  `<link rel="alternate">`, `llms.txt` nennt ihn.
- `/suche?q=…` sucht über die Beschlüsse, neueste zuerst, 20 je Seite
  (`&seite=2`), dazu Themen, deren Name passt (`GET
  /api/council/public-search`). Eine Frage wird vorher zu ihren
  Stichwörtern: Fragewörter, Hilfsverben, „Rat“, „Oldenburg“ und Wörter wie
  „beschlossen“ fallen weg (`keywords_of_question` in
  `council/decision_search.py`, `searched` in der Antwort) — am 07.12.2026
  fand „Was hat der Rat zum Stadion beschlossen“ einen Beschluss, „Stadion“
  189; „Was kostet das neue Stadion“ fand bis zum 26.12.2026 keinen. Bewusst schlicht: keine Filter, kein Modell —
  die Suche der App bleibt hinter der Anmeldung. Gebremst je Netzadresse
  (60 in fünf Minuten); die Seite reicht dafür `X-Forwarded-For` an das
  Backend weiter, sonst teilten sich alle Gäste den Eimer des Next-Servers.
  Ergebnisseiten tragen `noindex, follow`. Die Adressvorlage steht in
  `llms.txt` und als `SearchAction` im JSON-LD der Startseite.

Beide Seiten rendern auf dem Server wie die vier Ratsseiten
(`SELF_FRAMED_PATHS`, Zwilling unter `/full-page/…`, Eintrag im Matcher von
`proxy.ts`).

**Der Seitentitel ist nicht der Kartentitel.** Die Link-Vorschau
(`og:title`) bleibt kurz, weil Messenger sie abschneiden. Der `<title>` nennt
zusätzlich Gremium, Stadt und Datum („… — angenommen · Verkehrsausschuss der
Stadt Oldenburg, 11.05.2026 | Ratslotse“): Eine Trefferliste zeigt von der
Seite nichts anderes, und Agenten wählen danach aus. Beide kommen aus
`GET /api/council/preview/…` (`title`, `page_title`).

**Personen-Seiten sagen, wer jemand heute ist** (`app/person_preview.py`).
Titel und Beschreibung nennen Liste, Zeit im Rat und Vorsitze in der
richtigen Zeitform („… · bis 2026 im Rat der Stadt Oldenburg“); bis 12/2026
hießen auch 147 frühere Mitglieder „Ratsmitglied in Oldenburg“. Das JSON-LD
ist eine `ProfilePage` mit den Ämtern samt Beginn und Ende
(`OrganizationRole`) und dem Eintrag im Ratsinformationssystem als `sameAs`;
Beruf und Jahrgang stehen dort nicht. Die Jahre im Rat kommen aus den Daten
der Mandate, nicht aus ganzen Wahlperioden (`council_years`): Wer nachrückt,
war nicht seit Beginn der Periode dabei. `people.xml` nennt als `lastmod` den
Tag, an dem das letzte Protokoll mit der Person gelesen wurde oder ein Amt
begann oder endete.

**Neues geht per IndexNow an die Suchmaschinen** (`council/indexnow.py`).
Nach `check_committees` und `check_protocols` meldet der Lauf die Adressen
der Sitzungen, deren Tagesordnung sich geändert hat oder deren Protokoll
gelesen wurde, samt ihrer Beschlüsse und Punkte und der Seiten der Personen,
die das Protokoll nennt, an `api.indexnow.org`; Bing
und die übrigen teilnehmenden Suchmaschinen holen sie dann, statt auf den
nächsten Abruf der Sitemap zu warten. Ein Konto braucht es dafür nicht: Der
Schlüssel aus `INDEXNOW_KEY` antwortet unter `https://ratslotse.de/<Schlüssel>.txt`
(`GET /api/council/indexnow-key/{file}` hinter einer Weiterleitung in
`next.config.mjs`), und die Suchmaschine prüft diese Datei. Ohne Schlüssel
ist alles aus, also auf dev und lokal. Der erste Lauf meldet nichts und
merkt sich nur den Stand (`council_ingest_marks`, Schlüssel `indexnow`),
ebenso ein Lauf mit mehr als 10.000 Adressen: Der Bestand ist Sache der
Sitemap. Die Kennzahl „IndexNow gemeldet“ steht im Lauf unter
*Statistik → Cron-Jobs*; ein abgelehnter Versuch (`IndexNow Status`) lässt
den Stand stehen und wird beim nächsten Lauf wiederholt.

### Eigene Angaben auf der Personen-Seite

Auf einer Seite unter `/council/person` kann ein eigener Text der Person mit
Kontaktmöglichkeiten stehen. Der Weg geht **per E-Mail**: Der Hinweis am Ende
der Seite öffnet eine vorbereitete Nachricht (auf den Seiten der AfD steht er
nicht, `WITHOUT_NOTE` in `lib/person-page.ts`). Es gibt keine Eingabemaske und
keinen Schreib-Endpunkt; eingetragen wird auf dem Server:

```bash
.venv/bin/python scripts/person_statement.py set <slug> --text text.md \
    --email … --phone … --web https://…
.venv/bin/python scripts/person_statement.py show
.venv/bin/python scripts/person_statement.py remove <slug>
```

- **Text:** ein wenig Markdown (Absätze, `##`, Listen, fett, kursiv, Links),
  höchstens 2.000 Zeichen. `lib/plain-markdown.ts` liest ihn in Daten ein, HTML
  entsteht dabei nie. Eine E-Mail-Adresse oder Telefonnummer im Text lehnt das
  Skript ab, sie stünde dort für jeden Bot lesbar.
- **Speicher:** `person_statements` in `data/ratslotse.sqlite`, nicht im Repo:
  Das ist öffentlich.
- **Kontaktdaten gegen Abgreifen:** Die Seite und
  `GET /api/council/person/{slug}/statement` nennen nur, **welche** Wege es
  gibt. E-Mail und Telefon kommen erst auf Klick über
  `POST /api/council/person/{slug}/contact`: höchstens zehn Abrufe je Stunde und
  Anschluss, keine für Programme, die sich als solche ausweisen. Wer einen echten
  Browser fernsteuert, bekommt sie einzeln trotzdem; ganz verhindern lässt sich
  das nicht, solange Menschen sie sehen sollen. Webseiten stehen offen da.
- **iOS:** Die App zeigt die Angaben noch nicht.

### Sign in with Apple

`web/backend/app/routers/auth_apple.py`. Die App holt über das native
`AuthenticationServices`-Framework ein **Identity-Token**, im Browser tut das
„Sign in with Apple JS" als Popup-Flow (`lib/apple.ts`). Beide Wege schicken
dasselbe Token an `POST /api/auth/apple` — Secrets oder Schlüssel braucht keine
Seite.

Geprüft wird das RS256-Token gegen **Apples JWKS**
(`https://appleid.apple.com/auth/keys`, 24 h gecacht, bei unbekannter `kid`
einmal Zwangs-Refresh): Signatur, `exp`, `iss` und `aud`.

| Variable | Bedeutung |
|---|---|
| `APPLE_BUNDLE_ID` | erlaubte `aud` der nativen App (Default `de.ratslotse.app`) |
| `APPLE_SERVICE_ID` | erlaubte `aud` des Web-Flows (Services ID, z. B. `de.ratslotse.web`); **leer = Web-Flow aus**, weil dann keine passende `aud` akzeptiert wird |
| `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY` | signieren das kurzlebige Client-Secret, mit dem das Backend bei einer Kontolöschung Apples Token-Widerrufs-API aufruft |

Danach entscheidet die Kontozuordnung:

- `apple_sub` bereits bekannt → Anmeldung in dieses Konto.
- sonst: gleiche, **von Apple bestätigte** E-Mail vorhanden → **verknüpfen**
  (`apple_sub` setzen, offene Verifikation gilt als erledigt, `pending` wird
  `active`). Private-Relay-Adressen sind dabei normale Adressen.
- sonst: **neues Konto**, sofort `active` und `email_verified`, mit
  Zufalls-Passwort-Hash und `password_set = 0` — ein eigenes Passwort lässt sich
  über „Passwort vergessen" nachrüsten.

Nur die E-Mail **aus dem signierten Token** zählt; eine Client-Angabe wäre
fälschbar. Liefert Apple **keine** E-Mail und ist die `sub` unbekannt, kann kein
Konto zugeordnet werden — die API antwortet mit 400 und dem Hinweis, Ratslotse
in den Apple-ID-Einstellungen unter „Mit Apple anmelden" zu entfernen und es
erneut zu versuchen (Apple sendet die Adresse nur bei der Erstautorisierung).

### Mit Passkey anmelden

Seit 11/2026, hinter dem Schalter `passkey-anmeldung`. Die Prüfung steht in
`web/backend/app/passkeys.py` (mit `py_webauthn`), die Konten-Seite in
`routers/auth_passkey.py`, der Browser-Teil in `web/frontend/lib/passkey.ts`.

- **Challenge** serverseitig, fünf Minuten gültig, genau einmal einlösbar
  (`webauthn_challenges`, gelöscht beim Einlösen). Geprüft werden Herkunft,
  RP-ID, Signatur gegen den gespeicherten öffentlichen Schlüssel
  (`web_passkeys`), Nutzerverifikation und Zähler. Attestierung: `none`.
- **RP-ID = Host der Seite.** Erlaubt sind die Herkunft aus `APP_BASE_URL`,
  die aus `CORS_ORIGINS` und lokal (`COOKIE_SECURE=false`) jedes `localhost`.
- **Registrieren** läuft durch dieselben Prüfungen wie mit Passwort und legt
  das Konto genauso unbestätigt an (Tims Entscheidung 11.11.2026). Im Hash steht
  ein Zufallswert, `password_set = 0`; ein Passwort lässt sich über „Passwort
  vergessen“ nachrüsten.
- **Anmelden** ohne Adresse: kein `allowCredentials`, der Passkey nennt sein
  Konto selbst (`userHandle`, je Konto eine Kennung).
- **Vorschlag im E-Mail-Feld:** Solange die Anmeldeseite sichtbar ist, hält der
  Browser eine Abfrage offen (`mediation: "conditional"`,
  `lib/use-passkey-autofill.ts`) und bietet vorhandene Passkeys zusammen mit
  gespeicherten Passwörtern an. Die Abfrage erneuert sich alle vier Minuten.
- **Was zuerst steht**, entscheidet das Gerät (`lib/passkey-device.ts`): Bei der
  Anmeldung steht der Passkey oben, wenn auf diesem Gerät schon einer benutzt
  wurde, sonst unter E-Mail und Passwort. Bei der Registrierung steht er oben,
  wenn das Gerät ihn selbst aufbewahren kann. In Browsern anderer Apps
  (Instagram, Facebook …) gibt es ihn nicht: Dort kommt niemand an die Passkeys
  des Geräts.
- **Frage nach der Anmeldung mit Passwort:** „Heute“ bietet einmal an, einen
  Passkey anzulegen (`components/passkey-ask.tsx`); ein Nein gilt auf diesem
  Gerät dauerhaft.
- **Im Konto** braucht Hinzufügen und Entfernen eine volle Anmeldung; ein neuer
  Passkey meldet sich per Mail (`passkey_added`). Der letzte Weg ins Konto —
  kein Passwort, kein Apple, nur dieser Passkey — bleibt (409).
- **Ohne Passwort** bestätigen Löschen und Adresswechsel mit einem Passkey
  (`passkey` im Rumpf statt `current_password`).
- **Zurückholen:** Setzt die Besitzerin einer Adresse über „Passwort
  vergessen“ ein unbestätigtes Konto neu, verschwinden dessen Passkeys — sie
  könnten von jemand Fremdem stammen. Dasselbe beim Verknüpfen mit Apple.

**Dieselbe Abfrage schließt die Notizen auf.** Bei Registrierung und Anmeldung
fragt der Browser die Erweiterung PRF mit einem festen Salz an (SHA-256 von
„ratslotse-passkey-notizen-v1“; bei der Anmeldung weiß niemand vorher, welcher
Passkey kommt, und `evalByCredential` geht ohne `allowCredentials` nicht). Das
Ergebnis bleibt auf dem Gerät: Noch keine Notiz-Schlüssel → still einrichten;
mit diesem Passkey eingerichtet → entsperren; mit anderem Schlüssel → für die
Sitzung merken und beim nächsten Entsperren dazulegen. Die Formen im Backend
nehmen `clientExtensionResults` gar nicht erst an.

**In der iOS-App** fragt `ASAuthorizationPlatformPublicKeyCredentialProvider`
(`ios/…/PasskeyAuthenticator.swift`) mit demselben Salz; PRF gibt es ab
iOS 18, davor geht nur die Anmeldung. Was ohne AuthenticationServices geht —
Optionen lesen, das Ergebnis für den Server ohne PRF schreiben, Schlüssel per
HKDF ableiten, die drei Lagen der Notizen — steht testbar in
`ios/Packages/RatslotseAPI/Sources/RatslotseAPI/Passkeys.swift`, mit denselben Testvektoren wie im Web. Die App
schickt keine `Origin`; die RP-ID kommt dann aus `APP_BASE_URL`, auf Prod also
`ratslotse.de`. Damit das Gerät der App einen Passkey dieser Domain gibt,
braucht es beides: `webcredentials:ratslotse.de` im Entitlement und
`webcredentials` in `public/.well-known/apple-app-site-association.json`
(`tests/test_universal_links.py` hält beides fest). Weil diese Datei erst mit
dem Release auf Prod liegt, steht auch die App hinter dem Schalter.

### Anmeldelinks in Mails

Hinter dem Schalter `zugangslinks` tragen die Links der Release-Ankündigung
(„Neu bei Ratslotse“) einen Anmeldelink je Empfänger*in: `?ml=<token>`
(`kern/zugangslink.py`). Wer nicht angemeldet ist, räumt das Token sofort aus
der Adresszeile, prüft es unverbindlich per `POST /api/auth/magic/preview` und
sieht einen knappen Bestätigungsdialog mit Namen und E-Mail-Adresse
des Zielkontos. Ein Klick auf „Anmelden“ meldet sofort an; sonst läuft ein
4-Sekunden-Countdown (nur bei sichtbarem Tab) ab und löst das Token dann ein
(`POST /api/auth/magic`). „Abbrechen“ stoppt den Countdown und lässt die Person
abgemeldet (bewusste UX-Entscheidung, Tim 12/2026: eigene Mail-Links bleiben
reibungslos, fremde Konten fallen sofort auf). Wer bereits angemeldet ist,
behält seine Sitzung (das Token wird nur still aus der Adresse entfernt). Gilt
der Link nicht mehr, erscheint ein ruhiger Hinweis und es geht über die normale
Anmeldung mit `weiter=` weiter — gezählt wird der Fall je Grund im
Fehlersammler (Admin → *Fehler*, „AnmeldelinkNichtEingeloest“), ohne Token und
ohne Konto.

| Regel | Warum |
|---|---|
| zehn Tage gültig, danach das normale Formular mit `weiter=` | ein alter Link führt weiter zum Ziel, nur eben über die Anmeldung |
| an `token_version` gebunden | Abmelden überall, Passwortwechsel und Sperre machen jeden offenen Link wertlos |
| Zweck `magic`, nie eine Sitzung | `decode_access_token` weist jedes Token mit Zweck ab — sonst wäre der Link ein zehn Tage gültiger Generalschlüssel |
| Vorschau per POST, Einlösen erst nach Bestätigung oder sichtbarem 4-s-Countdown | verhindert stilles Login-CSRF (ein fremder Link zeigt das Zielkonto mit Abbruchmöglichkeit, im Hintergrund-Tab passiert nichts) und verhindert, dass Link-Vorschauen oder Mail-Scanner Sitzungen auslösen; das Token taucht nie im GET-Pfad der API auf |
| hinter dem Schalter `zugangslinks` auch am Backend | ohne aktiven Schalter antworten Vorschau und Einlösen mit 404 |
| Sitzung `via: magic`, auch über die Verlängerung | Passwort, Adresse, Konto löschen, MCP-Schlüssel, OAuth-Freigabe und das Admin-Panel verlangen die echte Anmeldung (`deps.require_volle_anmeldung`) |
| nur im Browser | die App meldet sich per Bearer an und kennt keine Mail-Links (400) |

Eine weitergeleitete Mail meldet damit an, übergibt aber kein Konto. Das Token
entsteht in `kern/` (die Zustellung läuft dort), mit derselben HS256-Formel
wie `app.security`; `tests/test_zugangslink.py` hält fest, dass das Backend es
annimmt und nie als Sitzung gelten lässt.

### Rollen und Status

| Spalte | Werte | Bedeutung |
|---|---|---|
| `web_user_roles` | eine Zeile je Rolle | Ein Konto trägt mehrere Rollen, jede bündelt Rechte. Geprüft wird immer gegen ein **Recht** (`require_permission`), nie gegen einen Rollennamen. Welche es gibt, steht unter [Rollen und Rechte](/docs/referenz/rollen-rechte/), erzeugt aus `kern/roles.py` |
| `web_users.role` | abgeleitet | nur noch ein Schaufenster für ältere App-Builds; nie die Grundlage einer Rechteprüfung |
| `web_users.status` | `pending`, `active`, `disabled` | `pending` = wartet auf die **eigene** E-Mail-Bestätigung; `disabled` = von einem Admin abgeschaltet |
| `web_users.email_verified` | 0/1 | gesetzt durch Verifikationslink oder Apple-Login |
| `web_users.password_set` | 0/1 | 0 = Apple-Konto ohne selbst gesetztes Passwort |

**Die beiden Wartezustände sind seit 09/2026 getrennt.** Bis dahin trug
`pending` beide: „E-Mail noch nicht bestätigt" und „von einem Admin
abgeschaltet". Das war nicht nur unscharf, sondern hatte zwei Folgen:

- Der Apple-Verknüpfungspfad las `pending` als „unbestätigt" und schaltete das
  Konto frei. Ein gesperrtes Konto hob damit seine Sperre selbst auf, sobald
  die Apple-ID dieselbe bestätigte Adresse trug.
- Die iOS-App zeigte einer gesperrten Person „Bestätige deine E-Mail-Adresse",
  die sie längst bestätigt hatte, samt eines Knopfes, der Erfolg meldete und
  nichts verschickte.

Der Bestand wurde einmalig nachgezogen: bestätigt **und** nicht aktiv heißt
rückwirkend `disabled`. Der Schritt trägt eine Migrationsmarke und läuft
deshalb genau einmal je Datenbank — `verify_email` setzt erst
`email_verified`, dann den Status, und in diesem Moment sähe eine ganz normale
Bestätigung wie ein abgeschaltetes Konto aus.

`PUT /api/admin/users/{id}/status` nimmt `active` und `disabled`. Der alte Wert
`pending` wird weiterhin angenommen und als `disabled` gespeichert: Die im App
Store ausgelieferte Admin-Ansicht schickt beim „Sperren" genau ihn.
**Die Registrierung vergibt keine Rollen**: Jedes über `/api/auth/register`
angelegte Konto ist `user` — auch die Adresse aus `WEB_ADMIN_EMAIL` und auch das
erste Konto einer leeren Datenbank. Andernfalls bekäme Adminrechte, wer die
konfigurierte Adresse als Erstes ins Formular tippt, ohne Zugriff auf dieses
Postfach nachzuweisen.

**Admin wird** die Adresse aus `WEB_ADMIN_EMAIL`, sobald sie ihre E-Mail
**bestätigt** hat (`/api/auth/verify-email`, nach verbrauchtem Einmal-Token) —
und nur, solange es im Deployment noch gar keinen Admin gibt. Damit holt sich ein
bewusst degradiertes oder gesperrtes Konto die Rechte nicht über einen neuen
Bestätigungslink zurück. Ohne `RESEND_API_KEY` gibt es keinen Link: dann vergibt
`scripts/grant_admin.py <adresse>` die Rechte an ein **bestehendes** Konto (das
Backend weist bei Registrierung und bei jedem Start im Log darauf hin).

**Beim Apple-Login** gilt eine eigene Regel: Wird dabei ein Konto *neu* angelegt
und entspricht die Adresse `WEB_ADMIN_EMAIL`, ist es sofort Admin — ohne
Bestätigungslink und ohne die „noch kein Admin vorhanden"-Bedingung. Das ist
vertretbar, weil Apple die Adresse im signierten Token bereits nachweist; der
Nachweis, den die klassische Registrierung erst über den Link erbringt, liegt
hier schon vor. Der „erstes Konto einer leeren Datenbank"-Notnagel entfällt aber
auch hier.

### E-Mail-Adresse ändern

Zweistufig, und zwar aus zwei verschiedenen Gründen:

1. **Passwort jetzt.** Eine offen liegende Sitzung (fremdes Gerät, gestohlenes
   Cookie) darf die Adresse nicht wechseln können — sonst übernimmt, wer die
   Sitzung hat, per „Passwort vergessen" gleich das ganze Konto. Apple-Konten
   ohne eigenes Passwort weisen sich mit einem frischen Apple-Identity-Token
   aus, dessen `sub` zum Konto gehören muss.
2. **Link an die neue Adresse.** Bis er geklickt ist, ändert sich nichts:
   Anmeldung, Benachrichtigungen und Passwort-Reset laufen weiter über die
   bisherige Adresse. Erst der Klick schreibt sie um.

Der Token liegt in derselben Tabelle wie die Erstbestätigung
(`email_verification_tokens.new_email`), und bestätigt wird über denselben
Endpunkt. Das ist Absicht: Die im App Store ausgelieferte App kennt den Pfad
`/verify-email` und schickt jeden anderen nach Safari — so kann auch eine alte
App-Fassung einen Wechsel abschließen. Weil je Konto nur **ein** Token gilt,
macht ein Wechsel nebenbei einen älteren Bestätigungslink ungültig.

Die bisherige Adresse wird **zweimal** angeschrieben: beim Anstoßen („wenn du
das nicht warst, ändere jetzt dein Passwort" — solange der Wechsel schwebt,
gehen Reset-Mails noch dorthin) und nach dem Wechsel als Quittung.

`UserOut.pending_email` trägt einen schwebenden Wechsel; die Sitzungen bleiben
gültig (`token_version` steigt nicht). Ein **unbestätigtes** Konto darf
wechseln — der Tippfehler bei der Registrierung ist der häufigste Anlass, und
der Hinweisbildschirm bietet die Korrektur deshalb selbst an. Ein vom Admin
**deaktiviertes** Konto darf es nicht, und ein alter Token schaltet es auch
nicht frei. Ohne `RESEND_API_KEY` (dev, feature, Tests) gilt der Wechsel
sofort, dieselbe Regel wie bei der Registrierung.

:::caution[Für den Betrieb]
Wechselt das **Admin-Konto** seine Adresse weg von `WEB_ADMIN_EMAIL`, findet
`scripts/rauchprobe.py` es nach dem nächsten Deploy nicht mehr — der
angemeldete Teil der Probe entfällt dann mit der Meldung „kein Konto". Dann
`RAUCHPROBE_KONTO` in der `.env` auf die neue Adresse setzen. Die Rollen selbst
hängen an der Konto-id und bleiben beim Wechsel unberührt.
:::

## Was am Konto hängt

Alle Konto-Daten liegen in `ratslotse.sqlite` (siehe
[Architektur](/docs/architektur/)); Eigentum ist durchgängig über
`owner_id = web_users.id` modelliert.

### Zustellkanal

`web_users.delivery_channel` ∈ `email` | `push` | `both` | `off`. Ein Konto aus
der App startet auf `email`, ein Browser-Konto seit 09/2026 auf `off`: Der
Einrichtungs-Assistent fragt im letzten Schritt, ob Meldungen per E-Mail kommen
sollen, und belegt die Antwort nicht vor.

`web_users.delivery_decided_at` hält fest, wann das Konto den Kanal **selbst**
gewählt hat (`PUT /api/account/delivery`). `NULL` bei `off` heißt deshalb „nie
entschieden“, nicht „abbestellt“. Solche Konten mit Themen oder Abos fragt die
Web-App frühestens einen Tag nach der Einrichtung einmal nach — auf „Heute“,
bei den Themen und bei den Abos (`GET /api/account/delivery-ask`, Regel in
`Store.delivery_ask`). Ja schaltet `email` ein, Nein schreibt `off` als
Entscheidung fest; danach bleibt die Frage aus. Wie oft gefragt, zugesagt und
abgelehnt wird, zählen `setup_mail_*` (Assistent) und `mail_ask_*` (Nachfrage)
in `user_activity`.

`off` heißt: gar keine Benachrichtigungen. Kein eigenes Feld, weil es dieselbe
Frage beantwortet wie die anderen drei — wohin? — nur mit „nirgendwohin". Die
Prüfung sitzt in `kern.notify.gewuenscht()`, also **vor** der Warteschlange:
Bei `off` wird nichts eingereiht, sonst zählten unzustellbare Meldungen gegen
die Tagesgrenze und kämen beim Wiedereinschalten als Nachlieferung an.
Zusätzlich verwirft `PUT /api/account/delivery` beim Umschalten auf `off`, was
noch offen in der Warteschlange liegt. Die einmalige Erinnerung an eine
liegengebliebene Einrichtung (`setups_to_remind()`) geht trotzdem raus: Sie
ist eine Service-Mail zum eigenen Konto, keine Ratsmeldung.

| Endpunkt | Zweck |
|---|---|
| `PUT /api/account/delivery` | Kanal setzen und als eigene Entscheidung vermerken; `email`/`both` scheitern, wenn keine echte Adresse hinterlegt ist; `off` räumt zusätzlich die Warteschlange |
| `GET /api/account/delivery-ask` | Ob die App nachfragen soll (`ask`), dazu die Zahl der Themen, Abos und neuen Treffer |
| `POST /api/account/test-notification` | Test über alle aktiven Kanäle, exakt über den Cron-Versandpfad `kern.delivery.deliver_message`; gibt die tatsächlich bedienten Kanäle zurück |

- **E-Mail** über **Resend** (`kern/email.py`). Ohne `RESEND_API_KEY` wird der
  Versand still übersprungen.
- **Push** über **APNs** (iOS, token-basiert mit `.p8` — kein Firebase) und
  **FCM v1** (Android) in `kern/push.py`. Geräte-Token, die die Gateways als
  ungültig melden, werden ausgesortiert.
- In der App fragt der dritte Schritt der Einrichtung nach Push, nach
  Gremien-Abos und Themen und vor dem System-Dialog; er lässt sich
  überspringen. Den Web-Baustein dazu gab es nur in der früheren WebView-App,
  er ist mit ihr im November 2026 entfernt worden.

Geräte-Token registriert die App selbst:

| Endpunkt | Zweck |
|---|---|
| `POST /api/push/register` | Token + Plattform (`ios`/`android`) speichern; idempotent, die App registriert bei jedem Start neu |
| `POST /api/push/unregister` | Token entfernen (Logout, Push abschalten) — nur eigene Token |

```
push_tokens
  token PK, owner_id, platform, created_at, last_seen
```

### Themen und Ausschuss-Abos

`web/backend/app/routers/topics.py`. Themen sind die Watchlist des Kontos;
Ausschuss-Abos liegen daneben in `committee_subscriptions`.

| Endpunkt | Zweck |
|---|---|
| `GET /api/topics` | Themen inkl. Trefferzahl, jüngstem Treffer, `unread_count` und `upcoming` (kommende Tagesordnungspunkte) |
| `POST /api/topics` · `PUT /api/topics/{id}` · `DELETE /api/topics/{id}` | anlegen, ändern, löschen |
| `GET /api/topics/suggestions` | anklickbare Vorschläge aus echten Entitäten mit jüngster Ratsaktivität (Ähnlichkeits-Dedupe gegen vorhandene Themen) |
| `GET /api/topics/{id}/decisions` | gematchte Beschlüsse mit Score |
| `GET /api/topics/latest-hits` | jüngste Treffer über **alle** Themen (Heute-Briefing) |
| `GET /api/topics/unread-count` | neue Beschlüsse seit dem letzten Blick auf die Übersicht |
| `POST /api/topics/{id}/seen` | alle aktuellen Treffer eines Themas als gesehen markieren |
| `GET/POST/DELETE /api/subscriptions` | Ausschuss-Abos lesen, anlegen, entfernen |

Der **„Neu"-Zähler** speist sich aus `topic_hits_seen` (`owner_id`, `topic_id`,
`decision_id`, `seen_at`): Alles, was nicht darin steht, gilt als ungesehen. Neu
heißt ein ungesehener Treffer aber nur, wenn seine Sitzung höchstens 90 Tage
zurückliegt (`_is_news` in `routers/topics.py`, dasselbe Fenster wie bei den
Mails). Wird ein altes Protokoll neu eingelesen, bekommen seine Beschlüsse neue
Kennungen, und der Wochenabgleich hielte sie sonst für neu. Die
Navigation pollt `unread-count` im Minutentakt und zeigt die Zahl an „Meine
Themen" bzw. einen orangen Punkt am Themen-Tab; das Öffnen der Beschlussliste
eines Themas ruft `/seen` (`components/nav.tsx`).

**„Steht an"** oben auf jeder Themenkarte kommt aus `upcoming`: die Punkte
kommender Sitzungen (heute eingeschlossen), die die Tagesordnungs-Klassifikation
dem Thema zugeordnet hat (`council_agenda_matches`, dieselben Zeilen wie
„n zu deinen Themen" in der Sitzungsliste). Datum, Uhrzeit, Gremium und Titel
liefert der Rats-Store (`kommende_punkte`); jede Zeile führt in die Sitzung,
aufgeklappt am Punkt. Ein **neu angelegtes** Thema bekommt dort erst Treffer,
wenn sich die Tagesordnung der Sitzung ändert — der Wächter klassifiziert je
Konto nur einen neuen Tagesordnungsstand (`council_agenda_classified`).
Die iOS-App zeigt denselben Block (`TopicUpcomingSection` in
`TopicsAndAccountViews.swift`); das Wort am Tag („Nächste Woche") rechnet dort
`SessionClock.dayWord` nach denselben Kalenderwochen wie `lib/termin.ts`.

Wie Themen gegen Tagesordnungen und Beschlüsse gematcht werden, steht in
[KI-Pipeline](/docs/ki-pipeline/) und
[Ratsdokumente & Beschlüsse](/docs/beschluesse/).

### Was auf „Heute“ steht

Schalter `heute-neu`. Ohne ihn gilt die bisherige Anordnung.

- **Eigene Themen im Rückblick**: „Zu deinen Themen“ in „Seit deinem letzten
  Besuch“ zeigt die Beschlüsse, die das Menü zählt. Beide lesen
  `new_topic_decisions` (`routers/topics.py`): die Beschlüsse seit dem letzten
  Blick auf die Themen-Übersicht, jeder einmal, auch wenn er zu zwei Themen
  passt. `GET /api/today/topic-hits` macht daraus eine Zeile je Vorgang
  (`topic_page.matters`): Hat eine Sache Ausschuss und Rat beschäftigt, steht die
  letzte Station da. `total` zählt Beschlüsse, `matter_count` Zeilen. Wer eine
  Zeile öffnet, hat alle Beschlüsse darin gelesen, wie auf den Themen-Karten.
  „Alles gesehen“ wirkt wie ein Blick auf die Übersicht; „Wieder einblenden“
  nimmt ihn zurück, solange die Seite offen ist
  (`POST /api/topics/overview-seen/undo`).
- **Sitzungen im Rückblick**: „Neu aus den Sitzungen“ nennt je Sitzung, wie die
  Beschlüsse ausgingen (`outcomes`) oder wie viele Punkte die neue Tagesordnung
  hat (`item_count`). Ergebnisse stehen zuerst; bei mehr als zweien steht die
  nächste neue Tagesordnung an dritter Stelle (`updates_since`).
- **Protokolle im Rückblick**: Ein Protokoll zählt mit, wenn seine Sitzung beim
  Eingang höchstens ein Jahr zurücklag (`updates_since`, `ARCHIVE_DAYS`). Ältere
  kommen nur, wenn wir das Archiv auffüllen. Das gilt auch ohne den Schalter.
- **Eingabefeld „Frag den Rat“**: Die Frage geht mit auf `/fragen` und wird dort
  gestellt (`components/today/ask-field.tsx`, Marke aus `lib/chip-frage.ts`).
  Leer abgeschickt öffnet es die Seite, `/` setzt den Fokus hinein.
- **Große Themen**: die gestalteten Themenseiten als Bilder, ohne die, denen das
  Konto schon folgt (`components/today/big-topics.tsx`; braucht den Schalter
  `themenseiten`).
- **„Neu bei Ratslotse“** steht beim ersten Besuch groß da und ab dem nächsten
  als eine Zeile; „Ansehen“ klappt sie auf. Ob sie schon zu sehen war, merkt
  sich der Browser je Konto (`shownBefore` in `lib/neuigkeiten.ts`). Kann er das nicht,
  bleibt sie groß.

### Benachrichtigungen: sechs Anlässe, vier Grenzen

Der Zustellkanal sagt **wo**, die Anlässe sagen **wofür**. Beides steht in
„Mein Konto" (im Web im Reiter „Benachrichtigungen“); die Anlass-Schalter liegen als
JSON in `web_users.notify_prefs` (leer = Vorgaben aus `kern/notify.py`). Unter
welcher Überschrift ein Anlass dort steht („Vor der Sitzung“, „Nach der
Sitzung“, „Auf dem Laufenden“), sagt `NOTIFY_GROUP` in derselben Datei.

| Anlass | wann | Vorgabe | Auslöser |
|---|---|---|---|
| `n1_tagesordnung` | Tagesordnung eines abonnierten Gremiums erscheint | **aus** — an mit Recht `mandate` (Ratsmitglied) | `scripts/check_committees.py` (7 Uhr) |
| `n2_thema` | ein eigenes Thema steht auf einer Tagesordnung | an | `council/watcher.py` über `check_council.py` (8/14 Uhr) |
| `n3_result` | zu gemeldeten oder gemerkten TOPs liegen Ergebnisse vor — **ein Brief je Protokoll-Schub** | an | `council/ergebnisse.py` am Protokoll-Import (`check_protocols.py`, 9 Uhr) |
| `n4_vorgang` | eine verfolgte Vorlage bewegt sich | an | `scripts/check_vorlage_follows.py` |
| `n5_vorabend` | morgen tagt ein Gremium, das dich betrifft | **aus** | `scripts/abendmeldungen.py` (18 Uhr) |
| `n6_woche` | Wochenüberblick | an | dasselbe Skript, nur sonntags |
| `n9_session_report` | Bericht nach der Ratssitzung, für alle mit Abo auf den Rat (Schalter `sitzungsbericht`) | an | `scripts/record_council_livestream.py` am Ende des Mitschnitts |

**Nicht jede Mail ist eine Benachrichtigung.** Die sechs Anlässe oben laufen
über `kern.notify.einreihen` und hängen damit an Aus-Schalter, Nachtruhe und
Tagesgrenze. Daneben gibt es **Service-Mails zum eigenen Konto**, die direkt
verschickt werden: Bestätigungslink, Passwort-Reset, Freischaltung durch einen
Admin, die Abschieds-Mail bei der Löschung, die Hinweise beim Adresswechsel —
und seit 10.09.2026 die **Rückmeldung auf eigenes Feedback** („Dein Vorschlag
ist umgesetzt"). Der Unterschied ist nicht formal: Wer uns schreibt, bekommt
eine Antwort, und eine Antwort an einer Nachtruhe scheitern zu lassen wäre die
falsche Sparsamkeit.

Die Rückmeldung löst ein Admin im Panel unter *Feedback* aus, mit optionalen
eigenen Zeilen dazu. Vier Riegel sitzen davor: gemeldete Inhalte (`qa_share`)
lösen nie Post aus, ohne hinterlegte Adresse geht nichts, ein zweites Mal gibt
es nicht (`feedback.notified_at`), und scheitert der Versand, wird weder der
Vermerk gesetzt noch abgehakt.

**Vorgaben nach Nutzerart (seit 06.09.2026).** Ein gewöhnliches Konto bekommt
die Tagesordnung je Gremium nur, wenn es den Schalter ausdrücklich
einschaltet — ein Abo ohne Sofort-Meldung ist kein Widerspruch, das Gremium
steht in der Ratswoche und im Wochenüberblick, der jetzt ab Werk kommt. Ein
Konto mit Ratsmandat (Recht `mandate`, Rolle *Ratsmitglied*) bekommt alle
abonnierten Gremien sofort. Entschieden wird über das Recht
(`kern.notify.vorgaben_fuer`), nie über den Rollennamen. Gemessen war das
Gegenteil im Bestand: Die Tagesordnungs-Meldungen machten 41 % aller Posten
aus, getrieben von Konten mit im Mittel neun Abos, während der
Wochenüberblick bei fast allen aus war.

**Bestandskonten bleiben, wie sie waren.** Beim ersten Start nach dem Umbau
schreibt `Store._notify_vorgaben_einfrieren` jedem vorhandenen Konto die
alten Vorgaben (`n1_tagesordnung` an, `n6_woche` aus) ausdrücklich in die
Spalte — nur für diese zwei Schalter und nur, wo noch nichts stand. Marke
`notify_vorgaben_2026_09` in `migration_marks`.

**Die Tagesgrenze ist durchlässig.** Eine Meldung mit der Marke `wichtig`
(Spalte in `notification_queue`, gesetzt über `notify.einreihen(...,
wichtig=True)`) geht auch dann einzeln raus, wenn die zwei des Tages
verbraucht sind; sie zählt danach mit und wartet wie alles auf das Ende der
Nachtruhe. Gesetzt wird sie nur mit gemessener Tragweite ab
`CouncilStore.TOP_MINDEST` (60): bei N1, wenn die Tagesordnung so einen Punkt
trägt, bei N3, wenn ein Beschluss des Briefs ihn erreicht.

:::caution[N3 kommt spät — und das ist keine Panne]
Beschlüsse entstehen ausschließlich aus dem **Protokoll-PDF**, und das
erscheint Wochen nach der Sitzung. Gemessen am 26.07.2026: Von 15
Juni-Sitzungen hatte **eine** ein Protokoll; der Verkehrsausschuss vom 08.06.
nach 48 Tagen noch keines, während 20.04. längst vorlag. Der Rat ist schneller
(rund 3,5 Wochen) als die Ausschüsse.

Schnellere Quellen gibt es nicht: Die Sitzungsseite enthält „angenommen",
„abgelehnt", „einstimmig" **kein einziges Mal**, und `council_deliberations.ergebnis`
trägt nur die Beratungs*art* (`Kenntnisnahme` · `Entscheidung` · `Vorberatung`).
Die Meldung nennt deshalb immer das **Sitzungsdatum**, statt Frische zu
behaupten.
:::

#### Die Warteschlange

Kein Anlass sendet selbst. Alle reihen über `kern.notify.einreihen()` in
`notification_queue` ein; zugestellt wird zentral in `notify.zustellen()`, das
die Cron-Jobs am Ende ihres Laufs aufrufen. Ein eigener Cron dafür ist nicht
nötig — `check_committees` läuft um 7 Uhr und leert damit, was über Nacht liegen
blieb.

| Grenze | Regel |
|---|---|
| **Zwei am Tag** | pro Person, nicht pro Anlass. Was darüber hinausgeht, nimmt die letzte freie Zustellung als **ein Bündel** mit; ein Bündel zählt als eine Zustellung. Nichts geht verloren — der Rest kommt morgen. |
| **… außer termingebunden** | `kern.notify.TERMINGEBUNDEN` (derzeit nur `n5_vorabend`) hat einen **eigenen** Vorrat von zwei am Tag. Die Vorabend-Erinnerung muss vor dem Sitzungstag ankommen. Im früheren gemeinsamen Kontingent war das Tageslimit beim letzten Lauf um 18 Uhr oft schon erreicht. Am 16.08.2026 stand die Erinnerung in der Produktionsumgebung ab 18 Uhr bereit, wurde aber erst am Sitzungstag zugestellt. Dieselben Regeln gelten jetzt getrennt je Kontingent, einschließlich der Bündelung ab der dritten Nachricht. `notifications_sent_on()` zählt je Kontingent nach `kind`. `_zustellen_fuer()` bündelt nur innerhalb desselben Kontingents, da ein gemischtes Bündel in beiden zählen würde. |
| **Nachtruhe 21–7 Uhr** | Ortszeit (`zoneinfo`, Europe/Berlin). Was abends anfällt, bekommt `deliver_after` auf 7 Uhr. |
| **Nie ohne Ereignis** | Es gibt keine Funktion, die ohne Ratsvorgang einreiht. Abzeichen und Quiz-Serien bleiben in der App. |
| **Immer ein Ziel** | `url` ist Pflichtfeld; `einreihen()` wirft ohne. Antippen öffnet den Beschluss oder die Tagesordnung, nie die Startseite. |

```
notification_queue
  id PK, owner_id, kind, title, body_html, url,
  created_at, deliver_after, sent_at, bundled
```

Zwei Regeln verhindern Dubletten: `check_committees` schickt die Tagesordnung
nicht an ein Konto, das für dieselbe Sitzung schon einen Themen-Treffer gemeldet
bekam (**Themen-Treffer gewinnt**), und eine Änderungsmeldung geht nur noch
**≤ 48 h vor der Sitzung** raus. Sie kommt bei allen an, die die Tagesordnung
bekommen haben, auch mit einem Themen-Treffer.

| Endpunkt | Zweck |
|---|---|
| `GET /api/account/notifications` | Anlässe mit Beschriftung, Zeitpunkt, Beispiel-Nachricht, Vorgabe und Zustand + die geltenden Grenzen |
| `PUT /api/account/notifications` | Schalter setzen; unbekannte Schlüssel werden verworfen |

Die Oberfläche pflegt **keine** eigene Anlass-Liste — sie rendert, was der
Endpunkt liefert. Sonst fiele ein neu dazugekommener Anlass erst auf, wenn sich
jemand über eine unabschaltbare Meldung ärgert.

#### Abbestellen ohne Anmeldung

Jede Benachrichtigungs-Mail trägt seit 12/2026 einen persönlichen Weg hinaus,
der kein Passwort braucht (`kern/unsubscribe.py`, angehängt in
`kern.delivery.deliver_message`): den Link „abbestellen“ im Fuß
(`/abmelden#<token>`) und die Kopfzeilen `List-Unsubscribe` und
`List-Unsubscribe-Post`, aus denen Mail-Programme ihren eigenen Knopf bauen
(RFC 8058). Mails zum Konto selbst (Bestätigung, Passwort) und die Testmail
tragen ihn nicht.

| Endpunkt | Zweck |
|---|---|
| `POST /api/mail/unsubscribe/preview` | wofür der Link steht: gültig oder nicht, Name des Anlasses; ändert nichts |
| `POST /api/mail/unsubscribe` | nach einem Klick auf der Seite: `scope: kind` nur dieser Anlass, `scope: all` alle Mails |
| `POST /api/mail/unsubscribe/one-click?t=…` | der Knopf im Mail-Programm, vom Postfach-Anbieter aufgerufen |
| `GET /api/mail/unsubscribe/one-click?t=…` | dieselbe Adresse im Browser: leitet auf `/abmelden` weiter, ändert nichts |

- **Das Token schaltet nur aus.** Es ist mit `WEB_JWT_SECRET` signiert, trägt
  `zweck: unsubscribe` und gilt damit nie als Sitzung. Es läuft nicht ab und
  hängt nicht an `token_version`: Auch eine alte Mail muss nach einem
  Passwortwechsel noch zum Abbestellen taugen.
- **„Alle“ heißt alle Mails.** Der Zustellweg `both` wird `push`, `email` wird
  `off`, und auch die Anlässe aus `IMMER_PER_MAIL` gehen aus. Push auf dem
  Handy bleibt, wie es war.
- **Ein Klick im Mail-Programm** heißt ebenfalls alle Mails. Ausnahme sind die
  seltenen Anlässe aus `IMMER_PER_MAIL`: Wer die Ankündigung „Neu bei
  Ratslotse“ abbestellt, bekommt weiter, was er aus dem Rat wollte.
- **Wartendes wird verworfen**, sonst käme es nach dem Abbestellen noch an.
- Der Link bekommt weder `?von=` noch einen Anmeldelink
  (`mail_links.PLAIN_PATHS`): Abbestellen ist kein Besuch, den die Mail
  zurückgeholt hat.

### Verfolgen nur mit E-Mail-Adresse

Hinter dem Schalter `folgen-per-mail` fragt „Kostenlos verfolgen“ auf
Beschluss- und Themenseiten Gäste nur nach der E-Mail-Adresse, nicht mehr nach
einem Konto (`web/backend/app/routers/follow.py`,
`web/frontend/components/follow-by-mail.tsx`). Eine Mail geht raus, der Klick
darin startet es.

| Endpunkt | Zweck |
|---|---|
| `POST /api/follow` | Adresse, Name des Themas und die Seite, auf der es steht; verschickt die Bestätigung und speichert nichts |
| `POST /api/follow/preview` | wofür der Link aus der Mail steht; ändert nichts |
| `POST /api/follow/confirm` | nach einem Klick auf `/folgen`: legt das Thema an |

- **Vor dem Klick gibt es kein Konto.** Adresse und Thema stehen nur im
  signierten Link (`zweck: follow`, 48 Stunden gültig, nie eine Sitzung). Er
  liegt hinter dem `#`, also in keinem Server-Log. Im Mailprotokoll steht der
  Versand ohne Adresse.
- **Angeboten wird eine Sache, kein Amtswort.** Ein Beschluss bietet genau
  einen Namen an: den Ort, das Projekt oder die Einrichtung, um die es geht,
  am liebsten aus dem Titel (`council/follow_topic.py`, Feld `follow_topic` am
  Beschluss). Stichwörter wie „Bebauungsplan“ oder „Jahresabschluss“ sammeln
  fremde Beschlüsse ein; gibt es sonst nichts, entfällt die Zeile. Der
  Endpunkt nimmt nur diesen einen Namen an.
- **Der Name muss auf der Seite stehen.** Sonst ließe sich über das Formular
  ein beliebiger Text an fremde Adressen schicken. Je Adresse gehen höchstens
  drei Mails am Tag raus, insgesamt 60 in der Stunde; die Antwort ist immer
  dieselbe und verrät nicht, ob es zu einer Adresse ein Konto gibt.
- **Der Klick legt ein Konto ohne Anmeldung an** (`password_set = 0`, keine
  Apple-ID, kein Passkey; `Store.has_sign_in`). An sind nur Tagesordnung und
  Ergebnis zum Thema; Wochenvorschau, „Neu bei Ratslotse“ und
  Notiz-Einladungen bleiben aus. Der Klick meldet nicht an.
- **Zu einer vorhandenen Adresse** kommt nur das Thema hinzu; Passwort und
  Zustellweg bleiben. War der Zustellweg aus, geht er auf E-Mail. Ein nie
  bestätigtes Konto wird übernommen wie beim Zurücksetzen des Passworts. Ein
  gesperrtes antwortet mit 403.
- **Wer alle Mails abbestellt, wird gelöscht**, wenn sich niemand an dem Konto
  anmelden kann (`_delete_if_mail_only` in `routers/unsubscribe.py`). Gesperrte
  Konten bleiben, sonst höbe eine alte Mail die Sperre auf.
- **Ein richtiges Konto daraus machen:** Wer sich mit der Adresse registriert,
  bekommt eine Mail mit dem Weg zum ersten Passwort. Die Themen bleiben.

### Bescheid und Was du verfolgst

Hinter dem Schalter `bescheid` steht an Tagesordnungspunkt, Beschluss,
Themenseite und Sitzung derselbe Knopf „Bescheid“
(`web/frontend/components/bescheid/`). Er bringt keine neue Art von Meldung,
sondern schaltet die vorhandenen:

| Zeile | gespeichert als | meldet über |
|---|---|---|
| Ergebnis dieses Punkts | gemerkter Punkt mit `notify_result` (`POST /api/bookmarks` mit `notify_result: true`) | `n3_result` |
| Vorgang | `template_follows` (`/api/council/template/{kvonr}/follow`) | `n4_vorgang` |
| Thema | eigenes Thema (`POST /api/topics` mit `describe: true`, die Beschreibung schreibt das Modell) | `n2_thema` |
| Gremium | Abo (`/api/subscriptions`) | `n1_tagesordnung` |

- **Der erste Tipp schaltet die erste Zeile ein**, weitere Tipps klappen nur
  auf und zu. Der Zustand kommt an allen Orten aus denselben Abfragen
  (`state.ts`); ein laufender Tipp liegt als Überlagerung darüber und
  verschwindet bei einem Fehler von selbst.
- **„Bescheid an“ steht nur da, wenn auch etwas kommt.** Dafür muss die Art der
  Meldung im Konto an sein und ein Zustellweg gesetzt. Meldungen zu
  Tagesordnungen sind ab Werk aus: Wer an der Glocke einschaltet, schaltet die
  Art mit ein. Hat das Konto schon andere Gremien, melden die dann auch; ein
  Toast sagt das und nimmt es auf Wunsch zurück. In der Liste der Gremien gilt
  das nur für das erste, darüber bietet eine Zeile „Einschalten“ an.
- **Welches Thema ein Beschluss anbietet,** entscheidet `council/follow_topic.py`
  (Feld `title_topic`): der Ort, das Projekt oder die Einrichtung im Titel.
  Amtswörter („Flächennutzungsplan“) und der Absender eines Antrags
  („- NABU, 22.09.2020“) sind keines; dann gibt es die Zeile nicht.
- **Gezählt wird, was bleibt.** `template_follow` und `result_hint` gehen wieder
  ab, wenn der Schalter am selben Tag zurückgeht (`Store.take_back_activity`),
  `bescheid_on` zählt je Ziel und Seitenaufruf einmal.
- **Ausschalten an der Glocke** entfernt den gemerkten Punkt nur, wenn die
  Glocke ihn im selben Besuch angelegt hat. Was jemand selbst gemerkt hat,
  bleibt gemerkt.
- **Gäste** bekommen das Mail-Feld (siehe
  [Verfolgen nur mit E-Mail-Adresse](#verfolgen-nur-mit-e-mail-adresse)) oder
  den Weg zum Konto. Der Rücksprung trägt `?bescheid=1`: Die Auswahl steht dann
  offen, eingeschaltet wird nichts.

**„Was du verfolgst“** fasst „Meine Themen“, „Ausschuss-Abos“, „Merkliste“ und
die verfolgten Vorgänge zu einer Seite mit vier Reitern zusammen
(`web/frontend/components/following/`). Die Adressen bleiben: `/topics`,
`/abos`, `/bookmarks`, neu `/topics/vorgaenge`. `/topics?zeig=abos`,
`/topics?zeig=vorgaenge` und `/topics#vorgaenge` leiten weiter. Die Mail zu
einem Vorgang führt zum Punkt in seiner letzten Sitzung
(`council/vorgang_mail.py`) und nur ohne einen solchen zur Liste.

`GET /api/council/follows` nennt dafür je Vorgang `matter_title` (ohne
Antragsteller und Beratungsart) und mit `last_page` und `next_page`, wo die
letzte und die nächste Station in Ratslotse stehen. `GET /api/topics` fasst mit
`recent_matters` die Beratungen eines Vorgangs in Ausschuss und Rat zusammen.

### Notizen: auf dem Gerät verschlüsselt

Hinter dem Schalter `notizen` gibt es „Meine Notiz“ an Tagesordnungspunkten
und Beschlüssen. Notizen zu Ratsthemen können politische Meinungen tragen.
Sie sind deshalb Ende-zu-Ende verschlüsselt: Der Server speichert und liefert
**nur Geheimtext** (`web/backend/app/routers/notes.py`). Er prüft Form und
Größe, nie den Inhalt.

| Was | Wie | Wo |
|---|---|---|
| Datenschlüssel | AES-256-GCM, beim Einrichten zufällig erzeugt | nur auf dem Gerät |
| Verpackung mit Passkey | WebAuthn-Erweiterung PRF, daraus per HKDF-SHA-256 der Schlüssel der Verpackung | Kennung, Salz und Verpackung in `note_passkeys` |
| Verpackung mit Passphrase | PBKDF2-SHA-256, 600.000 Runden, 16 Byte Salz | Verpackung in `note_keys` |
| Notfall-Code | 160 Bit Zufall, einmal beim Einrichten gezeigt | nur bei der Person |
| Notiz | Initialisierungsvektor und Geheimtext je Ziel | `user_notes` in `ratslotse.sqlite` |

Der Normalweg ist der Passkey, damit sich niemand etwas merken muss:
Derselbe Passkey, der anmeldet, schließt die Notizen auf (siehe
[Mit Passkey anmelden](#mit-passkey-anmelden)). Passphrase plus
Notfall-Code bleiben der Rückfall für Browser ohne PRF. Der Server
prüft beim Notiz-Passkey keine WebAuthn-Signatur, und das mit Absicht: Der
Passkey meldet hier niemanden an (das tut die Sitzung), er ersetzt nur die
Passphrase. Wer eine falsche Verpackung hochlädt, sperrt sich selbst aus,
niemanden sonst.

Im Browser bleiben die Notizen auf dem Gerät offen (Häkchen „Auf diesem
Gerät offen lassen“, an als Vorgabe): Der Schlüssel liegt dann nicht
exportierbar in IndexedDB. Abmelden räumt ihn weg, ebenso „Auf diesem Gerät
sperren“ im Konto; an der Notiz selbst gibt es keinen Sperren-Knopf. Unter dem
Feld steht „Aktuelle Version gespeichert“ nur, solange der Server genau den
Text hat, der dasteht; vom ersten Tastendruck an steht dort „Speichert …“.

**Gezeigt wird formatiert, gespeichert als Klartext mit Markdown.** Das Feld
ist ein Editor (TipTap, `components/notiz/note-editor.tsx`, nur geladen, wo
eine Notiz offen ist): zwei Größen Überschrift, fett, kursiv, Aufzählung,
nummerierte Liste und Checkliste mit Kästchen, über die Leiste, die
üblichen Kürzel oder wie in Markdown getippt („# “, „## “, „- “, „1. “,
„[ ] “). Gespeichert wird Text mit `# Titel`, `## Titel`, `**fett**`,
`*kursiv*`, `- Punkt`, `1. Punkt`, `- [ ] Aufgabe`, zwei Leerzeichen je
Ebene (`lib/note-markdown.ts`). Die Überschriften sind im Dokument `h3` und
`h4`, weil die Karte drumherum schon ein `h2` ist. Der Grund ist das Format
`{ text }`: Die App bearbeitet dasselbe Feld in einem schlichten Textfeld,
Export und Notizen von vorher bleiben lesbar. **Das Format ist
zeilenweise, nicht CommonMark:** Eine Zeile ist ein Absatz oder ein
Listenpunkt. In CommonMark verschmölzen zwei Zeilen ohne Leerzeile zu einem
Absatz, und eine Zeile unter einem Punkt gehörte zu ihm; eine Notiz von
vorher änderte beim ersten Öffnen ihre Form. Fett und Kursiv liest `marked`
(nur Hervorhebung; Code, Links und HTML bleiben Text), damit
Verschachtelungen wie `**fett *und kursiv***` den Hin- und Rückweg
überstehen. Der Editor kennt keine Zitate, keinen Code und keine
Zeilenumbrüche mit Umschalt+Enter: Was keine eigene Zeile im Text hat, ginge
auf dem Rückweg verloren.
Dasselbe Feld trägt „Mein Mitschrieb“.

**Notizen bleiben bei ihrem Punkt.** Eine Notiz hängt an `ksinr|Nummer`. Kommt
am Sitzungstag ein Dringlichkeitsantrag dazu, rücken alle Nummern dahinter um
eine weiter. Jede Zeile merkt sich deshalb Titel und Vorlagennummer ihres
Punkts, und `council/item_place.py` hängt sie um, sobald ein Lauf die
Tagesordnung neu gelesen hat (ebenso gemeinsame Notizen und die Treffer zu
eigenen Themen). Der Geheimtext ist an die Nummer von damals gebunden, die
steht in `sealed_key`; die Clients entschlüsseln damit und nicht mit
`target_key`. Wer die Seite schon vorher offen hatte, trifft trotzdem die
richtige Notiz: Beim Lesen, Speichern und Löschen geht der Titel mit, den die
Seite zeigt. Vorher rückt der Server die Notizen dieser Sitzung an ihren Platz
(`notiz_ziel.place`), falls der Lauf noch nicht so weit war. Ist der
Punkt ganz weg und seine Nummer neu vergeben, steht die Notiz mit dem Zusatz
„(entfallen)“ nur noch in „Meine Notizen“. Gelöscht wird dabei nie etwas.

**Verweise auf Unterlagen.** Über die Büroklammer in der Leiste verweist eine
Notiz auf eine Unterlage des Punkts oder auf eine Seite davon (Vorlage,
Anlage, Protokoll — alles mit getfile-Kennung). Im Text steht ein Link aufs
Ratsinfo, beschriftet „Anlage 1, S. 14“, mit der Seite als Sprungmarke
(`getfile.asp?id=…#page=14`); im Editor ein Chip
(`components/notiz/doc-ref.tsx`). Er öffnet das PDF auf der Seite und bietet
„Im Chat fragen“: Dann bekommt „Frag den Rat“ daneben Kennung und Seite als
Bezug (`components/notiz/chat-bridge.tsx`) und schickt sie als
`screen.refs.document_id` und `page` mit. Den Seitentext holt der Server
selbst (`document_page` in `council/store_unterlagen.py`, aus den
Seitenanfängen in `council_documents`). **Nur der Verweis reist, nie der
Notiztext.**

**Vorschau der Seite.** In der Auswahl steht die gewählte Seite als Bild
daneben, mit ‹ › zum Blättern; über einem Chip erscheint sie beim Überfahren
mit der Maus oder beim Fokus mit der Tastatur. Der Browser darf das PDF nicht
selbst vom Ratsinfo laden (keine CORS-Kopfzeilen), deshalb rendert der Server:
`GET /api/council/documents/{id}/page/{n}?w=320|640|1280` (1280 für die
Vergrößerung) und
`…/documents/{id}/pages` (`council/page_images.py`). Nur mit Konto, nur
Adressen aus der eigenen Datenbank und nur vom Ratsinfo; PDF und Seitenbilder
liegen in `data/page-images/` mit Obergrenze (400 MB PDFs, 200 MB Bilder, das
zuletzt Benutzte bleibt). Das PDF kommt gestreamt: Über 60 MB bricht der
Abruf ab, schon an der angekündigten Länge oder beim Lesen, und die Absage
bleibt je Unterlage gemerkt (zu groß oder kein PDF 24 h, Abruffehler 5 min).
Höchstens zwei Abrufe oder Renderings laufen zugleich. PyMuPDF liegt auf dev und Prod in der venv, ist aber
bewusst nicht in `requirements.txt` (AGPL); wo es fehlt, antwortet der
Endpunkt 503 und die Vorschau sagt „Keine Vorschau“.

Zwei Geräte, eine Notiz: Jede Notiz trägt eine Version. Wer eine ältere
schickt, bekommt 409 und den neuen Stand, und der Client fragt, statt still
zu überschreiben. Ein Feld speichert dafür nie zweimal zugleich, und die
Version gilt ab dem Absenden (`use-verschluesselt.ts`): Sonst hielte es den
eigenen Text von eben für den Stand eines anderen Geräts. Auch das Löschen
nennt die Fassung, die gemeint ist. Der letzte Weg zu den Notizen lässt sich nicht löschen.

**Bis der Server bestätigt, liegt der Text verschlüsselt im Browser**
(`lib/note-pending.ts`, `localStorage`): eine eigene Notiz als letzter Stand je
Fenster, eine gemeinsame als unbestätigte Änderungen. Beim nächsten Öffnen
geht er von selbst hinaus, oder das Feld fragt, wenn inzwischen eine andere
Fassung da ist. Den Stand eines anderen Fensters lässt es liegen, solange dort
jemand schreibt: 20 Sekunden lang, außer das Fenster ist zu oder im Hintergrund
(`pagehide`, `visibilitychange` geben ihn sofort frei). Abmelden löscht ihn,
eine abgelaufene Sitzung nicht. Die
iPhone-App macht es mit der eigenen Notiz genauso (`NotePending`,
`UserDefaults`), dort geht der Text schon hinaus, sobald die Notizen offen sind,
mit dem Titel des Punkts. Gemeinsame Notizen brauchen in der App Netz.

**Neu anfangen** löscht Schlüssel und Notizen und nimmt das Konto aus allen
gemeinsamen Notizen heraus, denn deren Schlüssel könnte es nicht mehr
auspacken. Der nächste Schlüssel trägt eine höhere Nummer als jeder frühere
(`note_key_versions`); ein Gerät mit dem alten Schlüssel kann deshalb nichts
mehr speichern, was niemand lesen könnte. Die App legt die Nummer dafür mit dem
Schlüssel im Schlüsselbund ab (`NoteDataKey`); ein Eintrag ohne Nummer aus
einer älteren Fassung muss erst eine Notiz öffnen, sonst gilt er als veraltet
und die Notizen werden einmal neu geöffnet. Dasselbe prüft der Server für
gemeinsame Notizen: Anlegen und Beitreten geht nur mit dem gültigen Schlüssel.
Angenommene Einladungen per Adresse stehen danach wieder offen da;
wurde der Notizschlüssel schon übergeben, fällt die Einladung weg und muss neu
ausgesprochen werden, denn die Übergabe galt dem alten Schlüsselpaar.

Grenzen: 16 KB je Geheimtext, 2.000 Notizen und zehn Passkeys je Konto.

Was man dazu sagen muss, steht auf der Seite und nicht im Kleingedruckten:

1. Wer alle Wege zu den Notizen verliert, verliert die Notizen. Ratslotse
   kann sie nicht zurückholen.
2. Der Server kann nicht in ihnen suchen. Suche geht nur auf dem Gerät.
3. „Frag den Rat“ kennt sie nicht. Keine Notiz geht an ein Sprachmodell; „Im Chat
   fragen“ an einem Verweis schickt nur Kennung und Seite der Unterlage.
4. Im Web ist das Versprechen schwächer als in der App: Den Code, der
   verschlüsselt, liefert im Browser derselbe Server, der die Daten
   speichert. Die App bringt ihren Code aus dem Store mit.
5. Der Server sieht trotzdem, zu welchem Punkt es eine Notiz gibt, wann sie
   geändert wurde und wie lang sie ungefähr ist.

Beide Tabellen hängen am Konto und gehen mit dessen Löschung. Den
„Mitschrieb“ beim [Mitlesen](/docs/sitzungen/#mitlesen) speichert dieselbe
Tabelle mit einer anderen Art (`kind`). Web und App lesen dieselben
Testvektoren (`lib/notiz-krypto.test.ts`, `tests/test_notizen.py`).

### Gemeinsame Notizen

Hinter dem Schalter `notizen-teilen` (braucht `notizen`) schreiben mehrere
Konten live an einer Notiz zu einem Punkt oder Beschluss, Ende-zu-Ende
verschlüsselt wie die eigenen. Bedient wird das im Umschalter über dem
Notizfeld: „Nur ich“, die gemeinsamen Notizen zu diesem Ziel, „+ Gemeinsam“.

| Was | Wie | Wo |
|---|---|---|
| Notizschlüssel | AES-256-GCM, je gemeinsamer Notiz zufällig | nur in den Browsern der Mitglieder |
| Verpackung je Mitglied | mit dem eigenen Datenschlüssel (derselbe wie für die eigenen Notizen) | `shared_note_members` |
| Inhalt | ein Yjs-Dokument: verschlüsselter Stand plus verschlüsselte, nummerierte Änderungen | `shared_notes.snapshot`, `shared_note_updates` |
| Einladung | Notizschlüssel verpackt mit einem Geheimnis, das nur im Link-Anker steht | `shared_note_invites` (das Geheimnis nie) |
| Nachweis | aus dem Geheimnis abgeleitet (HKDF, eigene Kennung), öffnet nichts | beim Server nur sein SHA-256 (`verifier_hash`) |
| Schlüsselpaar je Konto | ECDH P-256; privat mit dem eigenen Datenschlüssel verpackt | `note_identities` (öffentlich offen) |
| Übergabe | Notizschlüssel per ECDH (kurzlebiger Schlüssel, HKDF, AES-GCM) für den öffentlichen Schlüssel des Eingeladenen | `shared_note_address_invites.grant_*` |

**Einladen per Link.** Der Link heißt `/notiz-einladung?i=<Kennung>#<Geheimnis>`.
Kein Browser schickt den Anker an einen Server; die Seite legt ihn in den
`localStorage` und nimmt ihn aus der Adresszeile. Dort bleibt er höchstens 48
Stunden, gehört dem ersten Konto, das die Seite damit öffnet (ein anderes im
selben Browser bekommt ihn nicht), und fällt mit dem Beitreten, einer
abgelaufenen Einladung und dem Abmelden weg. `localStorage` und nicht `sessionStorage`, weil jemand ohne
Konto sich erst registriert und die Adresse über einen Link aus der Mail
bestätigt — der öffnet einen neuen Tab. Die Bestätigungsseite führt dann
zurück zur Einladung (`lib/einladung-merken.ts`), bis dahin sagt die
Einladungsseite „Bestätige noch deine E-Mail-Adresse“ und fragt beim
Zurückkommen erneut. Nach dem Beitreten wartet der Einrichtungs-Assistent
eines neuen Kontos bis zum nächsten Besuch: erst die Notiz. Wer
beitritt, packt den Notizschlüssel mit dem Geheimnis aus und verpackt ihn mit
dem eigenen Datenschlüssel neu. Es gibt kein Adressbuch und keine Suche nach
Konten, und der Server kann sich nicht selbst einladen, weil er das Geheimnis
nie sieht. Die Kennung allein reicht zum Beitreten nicht, denn sie steht im
sichtbaren Teil des Links und damit womöglich in Protokollen: Beitreten
verlangt den Nachweis, den nur das Geheimnis ergibt. Ein Link gilt sieben
Tage und darf mehrere einladen. Jedes Mitglied kann einladen; seine eigenen
Einladungen sieht und zieht es zurück, die Leitung alle. **Endet eine
Mitgliedschaft** — entfernt, gegangen, Konto gelöscht —, fallen alle offenen
Einladungen der Notiz weg: Wer geht, kennt den alten Schlüssel und womöglich
die Links der anderen und wäre damit sonst gleich wieder drin.

**Einladen per Adresse.** Daneben lässt sich ein bestimmtes Konto einladen
(`lib/shared-note-invite.ts`, `POST /{id}/address-invites`). Die Antwort ist
immer dieselbe, ob es zu der Adresse ein Konto gibt oder nicht; Einladung und
Meldung entstehen erst nach der Antwort, damit auch die Dauer nichts verrät.
Gibt es das Konto, bekommt es den Anlass `n8_note_invite` über
`notify.einreihen` (an der Tagesgrenze vorbei, nie in der Nachtruhe, sofort
zugestellt; per Mail auch bei ausgeschalteten Benachrichtigungen, wie „Neu bei
Ratslotse“ über `IMMER_PER_MAIL` — abbestellbar nur über den eigenen
Schalter, auf den die Fußzeile der Mail führt) und sieht die
Einladung an der Notiz des Punkts sowie unter `/notiz-einladung?a=<Kennung>`.
Annehmen braucht ein Schlüsselpaar, das der Browser beim ersten Öffnen einer
gemeinsamen Notiz oder beim Annehmen anlegt. Danach übergibt der Browser eines
Mitglieds, das die Notiz offen hat, den Notizschlüssel von selbst (die
Live-Verbindung meldet `pending`); die eingeladene Person packt ihn mit ihrem
privaten Schlüssel aus und tritt bei. Nur dieses Konto kann annehmen.
**Übergeben wird nur an Einladungen aus der Notiz selbst:** Der einladende
Browser legt eine Zufallskennung verschlüsselt ins Yjs-Dokument (Map
`invites`) und schickt dieselbe mit; ein Mitglied verpackt den Schlüssel nur
für wartende Einträge, deren Kennung es dort findet, und löscht sie danach.
Ohne das könnte ein unehrlicher Server einen Wartenden erfinden und den
Notizschlüssel einsammeln. Den öffentlichen Schlüssel des Eingeladenen muss
man ihm dagegen glauben, wie bei einem Messenger ohne Code-Vergleich; einen
Sicherheitscode zeigt die Oberfläche bewusst nicht (Tim, 24.11.2026: zu
kompliziert). Tritt ein Konto auf irgendeinem Weg bei oder endet seine
Mitgliedschaft, fallen Einladungen per Adresse an dieses Konto weg. Eine Einladung
per Adresse gilt 14 Tage; geht die einladende Person, fällt sie weg.

**Live.** `web/frontend/lib/shared-note-live.ts` hält das Yjs-Dokument über
einen WebSocket (`{id}/live` neben den übrigen Pfaden der gemeinsamen Notizen; WebSockets stehen in keinem OpenAPI-Vertrag) mit den anderen im Takt: Tippen
geht gesammelt als eine Änderung hinaus, nach einer Unterbrechung holt der
Browser nach und schickt Unbestätigtes neu, ab 200 Änderungen fasst ein
Mitglied sie zu einem Stand zusammen. Eine Verbindung, die offen aussieht, aber
nichts mehr zustellt (WLAN gewechselt, Rechner war im Ruhezustand), erkennt der
Browser daran, dass der Server auf eine Änderung 8 Sekunden lang nicht
antwortet; er fragt auch ohne Änderung alle 30 Sekunden nach. Dann steht
„Offline“ da, und er verbindet neu. Auch Anwesenheit (Name, Cursor) geht
verschlüsselt. Angemeldet wird die Verbindung mit einer Einmal-Kennung aus
`POST /{id}/ticket`, nicht mit dem Cookie (sonst könnte jede fremde Seite eine
Verbindung im Namen der Person öffnen). Die Mitgliedschaft prüft der Server
beim Verbinden, bei jedem Nachholen und alle 30 Sekunden; ein Rauswurf trennt
sofort und verwirft auch noch nicht eingelöste Tickets. Der Server nummeriert, speichert und
verteilt nur; die Räume liegen im Speicher des einen API-Prozesses. Auf Prod
geht der WebSocket über Caddy und den Rewrite von Next; `next start` reicht
Upgrade-Anfragen eines Rewrites wie `next dev` durch.

**Rollen.** Wer anlegt, leitet: entfernt Mitglieder und löscht die Notiz für
alle. Geht die Leitung (oder löscht ihr Konto), übernimmt das älteste
Mitglied; ist niemand mehr da, verschwindet die Notiz samt Änderungen und
Einladungen (`kern/store.py::_shared_notes_hand_over`). Eigene Änderungen
verlieren beim Kontolöschen ihren Urheber, der Text bleibt den anderen.

Was ausdrücklich noch fehlt:

1. **Entfernen verschlüsselt nicht neu.** Wer entfernt wird, bekommt keine
   Änderungen mehr, weil der Server sie ihm nicht liefert. Den alten
   Notizschlüssel kennt er aber; gegen einen Server, der ihm trotzdem
   Änderungen gäbe, hilft erst ein neuer Schlüssel für alle übrigen.
2. **Wer den ganzen Link hat, kann beitreten**, bis er abläuft, zurückgezogen
   ist oder eine Mitgliedschaft endet. Die Leitung sieht, wer dabei ist. Eine
   Einladung per Adresse ist dagegen an ein Konto gebunden — dafür hängt sie
   am öffentlichen Schlüssel, den der Server liefert (s. o.).
3. **Der Server sieht**, wer mit wem eine gemeinsame Notiz zu welchem Punkt
   hat, wann geschrieben wird und wie groß die Änderungen sind.

Grenzen: 25 Mitglieder je Notiz, 200 gemeinsame Notizen je Konto, 5.000
Änderungen ohne Stand, 256 KB je Änderung. Prüfungen:
`tests/test_shared_notes.py`, `lib/shared-note-crypto.test.ts`,
`lib/shared-note-live.test.ts` (zwei Clients und ein Relais im Speicher) und
der Browsertest `35-gemeinsame-notizen` (zwei Konten, echtes Backend, echter
WebSocket).

### Werkzeuge: die eigenen Gremien zuerst

`/werkzeuge` (Recht `council_tools`) beginnt mit den Gremien der Person, für
die das Konto steht, die nächste Sitzung zuerst. Von jedem geht es zu seiner
Seite und mit `?gremium=…` in den Mehrheitsrechner, dessen Auswahlliste
dieselben Gremien oben führt.

Welches Ratsmitglied zu einem Konto gehört, steht in
`web_users.council_person_id` (Personennummer des Ratsinfos):

| Wert | Bedeutung |
|---|---|
| `NULL` | niemand hat es festgelegt; dann entscheiden Name und Adresse: Vor- **und** Nachname müssen im Anzeigenamen oder vor dem @ stehen und auf genau ein Ratsmitglied passen (`own_committees.recognise`) |
| Nummer | gesetzt vom Konto selbst (`PUT /api/tools/person`) oder im Admin-Panel unter *Verwaltung* (`PUT /api/admin/users/{id}/council-person`) |
| `0` | bewusst niemand |

Ein Vorname allein genügt nicht, solche Konten verknüpft ein Admin. Die
Zuordnung sortiert nur, sie gibt keine Rechte; Fraktionsmitarbeitende wählen
das Ratsmitglied, für das sie arbeiten. Scheidet die Person aus dem Rat aus,
fragt die Seite neu.

`GET /api/tools/committees` (`app/own_committees.py`) liefert Personen und
Gremien. Wer wo sitzt, kommt aus denselben Zeilen wie die Seiten der Gremien,
Stimmen und Mehrheit aus derselben Rechnung wie der Mehrheitsrechner.

### Abzeichen

`web/backend/app/routers/badges.py` — **acht** Lotsen-Abzeichen, kein Ranking,
keine Serien, die reißen können: `erste-frage`, `themen-lotse`, `quiz-serie`
(5 Tage), `kartograf` (3 Orte), `analyst`, `sitzungsgast`, `fruehwarner`,
`kompass`.

Der Stand wird bei jedem `GET /api/badges` **neu berechnet**, teils aus
vorhandenen Daten (Themen vorhanden, Quiz-Serie, Push-Gerät registriert,
Onboarding-Schritt „analyse"), teils aus Ereignis-Flags, die das Frontend
gemeldet hat. Persistiert wird in der JSON-Spalte `web_users.badges`:

```
{"earned": [ids], "map_places": [slugs], "flags": ["frage","sitzung","tour"]}
```

- `POST /api/badges/event` meldet ein Ereignis (`frage`, `sitzung`, `tour` oder
  `map_place` mit `key`) — idempotent, Unbekanntes wird still verworfen. Das
  Frontend ruft das fire-and-forget über `reportBadgeEvent()`
  (`components/badges.tsx`).
- `newly_earned` enthält die Abzeichen, die **in genau diesem GET** neu dazukamen;
  sie werden dabei in `earned` geschrieben und tauchen danach nie wieder auf.
  Das ist der Auslöser für die Feier-Karte (`BadgeCelebrator`) — genau einmal.
- Einmal verdient bleibt verdient: Wer ein Thema löscht oder die Quiz-Serie
  reißt, behält das Abzeichen.

Die Feier selbst ist reines Frontend: eine Karte, die unten über den laufenden
Screen fährt (bewusst **kein** Vollbild — sie blockiert nichts und geht nach 6 s
von selbst), mit Konfetti *innerhalb* der Karte und einem Weg zur Sammlung.
Mehrere gleichzeitig verdiente Abzeichen laufen nacheinander statt gestapelt.
Welche gerade neu sind, merkt sich der Browser unter `ratslotse:badges-neu` und
zeigt sie in der Konto-Karte als **„NEU"** — bis die Sammlung einmal offen war.
Das ist bewusst gerätelokal: Es markiert „hier noch nicht angesehen", nicht
einen Kontostand.

### Onboarding

`web/backend/app/routers/onboarding.py`, Spalte `web_users.onboarding` (JSON:
`{"steps": [...], "celebrated": bool}`). Bewusst **serverseitig am Konto statt
im localStorage**, damit der Kurs „Erste Schritte mit Lotti" auf jedem Gerät
denselben Stand hat und nach Abschluss überall verschwindet.

- `GET /api/onboarding` liefert den Stand, `POST /api/onboarding` merged
  erledigte Schritte dazu und/oder setzt `celebrated`.
- Erlaubt sind nur die bekannten Schritte `frag`, `beschluesse`, `analyse`,
  `karten` — alles andere wird verworfen, damit die Spalte nicht
  zuwuchert. Schritte gelten schon beim **Besuch** der jeweiligen Seite als
  erledigt (`components/onboarding.tsx`).
- Davon getrennt speichert `GET/POST /api/onboarding/setup` den erreichten
  Schritt des Ersteinrichtungs-Assistenten sowie Start und Abschluss. Dieser Stand dient der
  Wiederaufnahme (nach Neuinstallation, auf einem anderen Gerät) und dem
  Einrichtungs-Reminder (`scripts/remind_setup.py`).

#### Wer den Assistenten zu sehen bekommt

Der Assistent lief bis 09/2026 nur in der App; im Browser existierte er im Code,
war aber hinter `isNativeApp()` unsichtbar. Seither läuft er auf beiden
Plattformen — und **die Entscheidung, ob er dran ist, fällt im Backend**
(`Store.get_setup`, Feld `pending` in der Antwort). Nicht im Frontend, aus zwei
Gründen: Beide Clients sollen dieselbe Regel benutzen, und sie hängt an Daten
(Themen, Abos), die ein Frontend erst in zwei zusätzlichen Requests holen
müsste, bevor es überhaupt weiß, ob es etwas anzeigen soll.

| Zustand | `pending` |
|---|---|
| `setup_done_at` gesetzt | **nein** — auch wenn nur „Überspringen" geklickt wurde. Ein weggeklickter Assistent, der wiederkommt, wäre keiner. |
| `setup_step ≥ 1`, nicht abgeschlossen | **ja**, und zwar bei genau diesem Schritt weiter |
| nie angefangen, Konto hat weder Thema noch Abo | **ja** |
| nie angefangen, Konto hat Themen oder Abos | **nein** — hier hat sich jemand erkennbar selbst eingerichtet |

Im Browser kommt eine Ortsprüfung dazu: Der Assistent hängt global in
`app/providers.tsx` (in der App muss er das, dort liegt er über dem Login),
darf im Web aber nur innerhalb von `app/(app)/` erscheinen — sonst deckte er
Landingpage, Changelog oder Impressum zu.

#### Die Schritte

| # | Browser | App |
|---|---|---|
| 1 | Gremien | Gremien |
| 2 | **Stadtteile** (Karte + Liste, mehrfach) | — |
| 3 | Themen (je Stadtteil + stadtweit) | Themen |
| 4 | E-Mail-Zustellung | Push-Erlaubnis |

Zwei Unterschiede, beide plattformbedingt:

**Der letzte Schritt.** Die App holt die Push-Erlaubnis, der Browser fragt nach
der E-Mail. Web-Push (VAPID) gibt es nicht — `kern/push.py` spricht nur APNs und
FCM. Weil die Zustellung der Punkt ist, an dem die ganze Idee steht oder fällt
(ohne Mitteilung erfährt niemand, dass sein Thema auf einer Tagesordnung steht),
wirbt der Schritt dafür statt bloß zu fragen — mit dem, was konkret käme, und
mit den echten Mengen aus `kern/notify.py`.

**Die Reihenfolge.** Im Browser kommen die Themen (Schritt 2) VOR den Stadtteilen
(Schritt 3). Bis 30.09.2026 war es umgekehrt, und neue Konten nahmen fast nur
Stadtteile: Eine Karte mit einem Klick je Fläche ist die leichteste Wahl im
ganzen Ablauf. Die Themen stehen als Kacheln mit einem kleinen 3D-Bild,
in dem Lotti und ihre Küken Mila und Fiete mitspielen
(`public/themen/<key>.webp`, gerendert in der Blender-Werkstatt des Repos
ratslotse-social), in
einer von Hand gemischten Reihenfolge (`ANZEIGE` in `council/city_topics.py`)
statt nach Zahl. Die Gremien im ersten Schritt tragen je eine Lotti mit einem
Requisit (`public/gremien/<key>.webp`, Zuordnung in `lib/committees.ts`,
aus derselben Werkstatt); `GET /api/topics`
liefert für ein Thema, das so heißt wie ein Stadtthema, `image_key` — daran
hängt das Bild auf der Themen-Karte. Der Assistent nimmt höchstens **drei Stadtteile** an; mehr
lassen sich später unter „Themen" anlegen.

**Was angeklickt wird, steht in `onboarding_chip_stats`.** Je Tag und Chip ein
Zähler für „angezeigt" und „gewählt" — ohne Konto, Sitzung oder Namen
(`POST /api/onboarding/chips`, Positivliste: `city_topic:<key>`, `district`,
`district_suggestion`, `own`). Gelesen wird mit
`python scripts/onboarding_chips.py --tage 14`.

**Die Stadtteile.** Sie sind im Browser ein eigener Schritt NACH den Themen; dort
erscheinen auch lokale Vorschläge:
`GET /api/topics/suggestions?district=<place_id>` (mehrfach erlaubt) liefert
`districts` — je gefragtem Ortsbereich eine Gruppe, in der gefragten
Reihenfolge — plus `suggestions` (stadtweit). Keine Liste wiederholt, was in
einer anderen schon steht.

Gefragt wird nach **Interesse, nicht nach der Wohnadresse** („Welche Stadtteile
interessieren dich?"). Das ist keine Kosmetik: Ratslotse braucht keine
Meldedaten, und wer im Dobbenviertel wohnt und die Baustelle in Osternburg
verfolgt, soll beides angeben können — deshalb ist die Auswahl mehrfach. Der Ortsbezug hängt am **Beschluss**, nicht an
der Entität: Ein Thema erbt seinen Ort von den Beschlüssen, in denen es
vorkommt (`suggested_entity_topics(place_id=…)`, dieselbe Bedingung wie im
Beschlussfilter). Gewählt wird auf einer Inline-SVG-Karte aus
`public/geo/stadtteile-oldenburg.json`; sie braucht keinen Kachel-Dienst und
keinen CARTO-Key. Die Namensliste daneben ist nicht bloß der Ersatz fürs kleine
Fenster, sondern der Weg für Tastatur und Screenreader.

Der gewählte Stadtteil wird als **Thema** angelegt — nur so löst er Hinweise
aus. In „Deine Themen" trägt er dafür eine eigene Beschriftung, sonst wirkte die
Trennung der beiden Schritte hinterher hinfällig.

Die App kennt den Stadtteil-Schritt (noch) nicht und läuft mit drei Schritten;
`set_setup_step` deckelt bei 4, was ihr nichts abschneidet.
Im Themen-Schritt der App stehen dafür seit 10/2026 dieselben Stadtthemen-Kacheln
wie im Web, über dem (einzelnen) Stadtteil-Menü; Bilder liegen als Imagesets
im Asset-Katalog (`scripts/ios_themenbilder.py`, ein Test hält sie gegen
`public/` und die Registry).

### Anzeigename und Konto löschen

`web_users.display_name` (max. 60 Zeichen, optional) wird bei der Registrierung
abgefragt und ist über `POST /api/account/display-name` änderbar — auch für
Apple-Konten und Altbestand, die bei der Anmeldung keinen angeben konnten. Er
dient der persönlichen Ansprache, u. a. in der Begrüßung der
Benachrichtigungs-Mails.

`DELETE /api/account` löscht das Konto endgültig (Recht auf Löschung nach
DSGVO). Verlangt wird eine **frische Bestätigung** — eine offene Sitzung
allein darf ein Konto nicht zerstören können:

- Konten mit Passwort bestätigen mit dem aktuellen Passwort,
- Apple-only-Konten (`password_set = 0`) mit einem frischen Apple-Identity-Token,
  dessen `sub` zum Konto passt (Re-Auth in der App).

`Store.delete_web_user` räumt jede Tabelle aus `USER_OWNED_TABLES`
(`kern/store.py`) ab und löscht zuletzt die Zeile in `web_users` — derzeit
**18 Tabellen**. Diese Seite zählt sie bewusst *nicht* mehr einzeln auf: Die
frühere Aufzählung nannte sechs und war damit lange falsch. Maßgeblich ist die
Konstante, und dass sie vollständig bleibt, prüft
`test_delete_web_user_covers_every_user_table` gegen das Schema — wer eine neue
nutzerbezogene Tabelle anlegt, muss sie dort eintragen, sonst schlägt der Test
fehl. Anschließend geht eine Bestätigungs-Mail raus (Best-Effort). Die Löschmöglichkeit **in der App** ist
zugleich eine App-Store-Anforderung für Apps mit Registrierung.

## Datenschutz-relevante Punkte

Personenbezogen gespeichert werden ausschließlich Daten, die aus der Nutzung
selbst entstehen:

| Daten | Wo |
|---|---|
| E-Mail-Adresse, Passwort-Hash (scrypt), Anzeigename | `web_users` |
| Apple-Kennung (`apple_sub`) und die von Apple bestätigte Adresse — bei „E-Mail verbergen" eine Weiterleitungsadresse | `web_users` |
| Themen und Ausschuss-Abos (frei formulierte Interessen; bei [Verfolgen nur mit E-Mail-Adresse](#verfolgen-nur-mit-e-mail-adresse) erst nach dem Klick in der Mail) | `topics`, `committee_subscriptions` |
| gesehene Treffer, im Rückblick „Seit deinem letzten Besuch“ abgehakte Einträge, Onboarding-Fortschritt, Abzeichen-Stand | `topic_hits_seen`, `today_updates_seen`, `web_users.onboarding`, `web_users.badges` |
| Ratsmitglied, dessen Gremien in den Werkzeugen zuerst stehen (selbst gewählt oder von einem Admin gesetzt; andere Konten sehen es nicht) | `web_users.council_person_id` |
| Quiz-Antworten (Punkte je Gebiet) | `quiz_answers` |
| Push-Geräte-Token | `push_tokens` |
| Aktivität für die Admin-Statistik: eine Zeile je Konto/Tag/Feature/Client mit Zähler. Features sind die genutzten Funktionen, seit 11/2026 außerdem `minutes` (Minuten mit Aktivität) und `area:<bereich>` (besuchte Bereiche aus `kern/activity_areas.py`, keine einzelnen Seiten, keine Uhrzeit), seit 12/2026 `mail:<anlass>` (das Konto kam über einen Link aus einer Mail dieser Art, `kern/mail_links.py`; nicht, welche Mail oder welcher Link). Web und App melden beides, die App seit 12/2026 | `user_activity` |
| Womit das Konto angelegt wurde (Browser oder App) | `web_users.signup_client` |

Verarbeiter sind **Resend** (E-Mail-Versand), **Apple/APNs** bzw.
**Google/FCM** (Push-Zustellung) und **Apple** beim „Sign in with Apple" — jeweils
nur, wenn der entsprechende Kanal aktiv ist. Auf dem Gerät liegen Design-Wahl,
in der App das Anmelde-Token und der oben beschriebene Cache für Inhalte.

**Nicht** übernommen werden die **Kontaktdaten der Mandatsträger*innen** aus dem
Ratsinformationssystem (Adresse, Telefon, Beruf auf den Personenseiten) — das
ist eine bewusste Entscheidung der Stammdaten-Auswertung, siehe
[Ratsdokumente & Beschlüsse](/docs/beschluesse/). Auf einer Personen-Seite steht
nur, was die Person selbst dafür geschickt hat.

Die vollständige, verbindliche Fassung steht auf der Datenschutzseite der App:
[ratslotse.de/datenschutz](https://ratslotse.de/datenschutz) (Quelle:
`web/frontend/app/datenschutz/page.tsx`).
