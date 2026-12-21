---
title: 0002 — DSGVO-Provider-Routing
description: Ausschluss von Anbietern aus China und Regeln zur Zero Data Retention.
sidebar:
  order: 2
---

**Status:** Akzeptiert

## Kontext

OpenRouter routet Anfragen dynamisch an wechselnde Upstream-Anbieter. Für ein
deutsches Produkt mit lokalpolitischen Inhalten ist das ein Datenschutzrisiko:
Anfragen könnten an Anbieter außerhalb der DSGVO-Reichweite (z. B. in China)
gehen oder bei Anbietern landen, die Eingaben zum Training speichern.

## Entscheidung

`kern/llm.py` setzt das **Provider-Routing** anhand von
Umgebungsvariablen um.

- `NWZ_OPENROUTER_IGNORE` schließt bestimmte Anbieter-Slugs aus
  (Standardwert `deepseek,baidu,streamlake,siliconflow,alibaba`).
- `NWZ_OPENROUTER_ZDR=1` verlangt **Zero Data Retention** (keine Speicherung/kein
  Training auf den Daten).
- `NWZ_OPENROUTER_ROUTING=off` deaktiviert den gesamten Routing-Block.

## Konsequenzen

- **Plus:** KI-Anfragen gehen nicht an ausgeschlossene Anbieter; ZDR reduziert das
  Risiko, dass Inhalte gespeichert oder zum Training genutzt werden.
- **Plus:** Bei Änderungen auf Anbieterseite lässt sich das Routing
  über Umgebungsvariablen anpassen, ohne neuen Code zu deployen.
- **Minus:** Die Anbieter-Auswahl schrumpft, was Verfügbarkeit/Preis verschlechtern
  kann. Der Ausschluss per Slug muss gepflegt werden, wenn neue Anbieter
  dazukommen.
- **Hinweis:** Die Protokoll-Pipelines verwenden standardmäßig
  DeepSeek-Modelle. OpenRouter leitet diese Anfragen an DSGVO-konforme
  Anbieter weiter. Der Ausschluss von `deepseek` betrifft das direkte
  Hosting. Berücksichtige bei Konfigurationsänderungen sowohl das Modell
  als auch den Anbieter.

## Nachtrag 22.09.2026: ZDR nur, wo Nutzereingaben im Prompt stehen

Bis dahin galt die ZDR-Pflicht für jeden Aufruf. Maßgeblich für die
Entscheidung war der Schutz von Nutzereingaben im Prompt, etwa bei Fragen,
Themen oder Lottis Seitenkontext. Die meisten Cron-Jobs verarbeiten
ausschließlich öffentliche Ratsdokumente.

Anlass war ein gemessener Ausschluss: GPT-6 Luna bieten bisher nur OpenAI
direkt und Amazon Bedrock an, beide ohne ZDR; jeder Aufruf endete mit 404.
Dasselbe gilt für OpenAIs Flex-Tarif.

**Entscheidung (Tim):** Features, die nur öffentliche Daten verarbeiten,
dürfen an Anbieter ohne ZDR. Sie stehen einzeln in
`kern/llm.py::OHNE_NUTZEREINGABE` (dazu alle `cities_*`-Annotatoren). Nur die aufgeführten Features sind von der ZDR-Pflicht ausgenommen.
Für andere Features und für Aufrufe ohne `_feature` bleibt ZDR Pflicht. `data_collection: deny` (kein Training)
und der China-Ausschluss gelten für **alle** Aufrufe unverändert.
`tests/test_llm.py` prüft, dass die Verarbeitung von Nutzereingaben
(KI-Frage, ausführliche Recherche, Lotti, Themenbeschreibung und Prüfung
auf zu allgemeine Themen) von der Freigabe ausgenommen bleibt.

## Nachtrag 22.09.2026: Flex- und Batch-Tarif

Beide Tarife kosten die Hälfte, und **beide vertragen sich nicht mit ZDR**.
Gemessen am 22.09.2026; die Einzelheiten stehen in `docs/modell-batch-flex.md`
im Repo.

- **Flex** (`service_tier: "flex"`): Flex-Endpunkte haben kein ZDR. Mit
  `zdr: true` ignoriert OpenRouter den Tarif still (voller Preis) oder findet
  keinen Endpunkt. `llm.chat_complete(_tarif="flex")` nimmt deshalb **nur**
  `zdr` aus dem Routing-Block. `data_collection: deny` und die China-Liste
  bleiben. Erlaubt ist das nur für Features aus `OHNE_NUTZEREINGABE`; bei allen
  anderen (auch ohne `_feature`) bricht der Aufruf mit einem
  Fehler ab. Nutzerpfade (KI-Frage, Lotti, Themen, Watcher) erreichen den
  Flex-Tarif also nie.
- **Batch** (`/api/v1/batches`): Die Schnittstelle nimmt nur `provider.only`
  an. `data_collection`, `ignore` und `zdr` weist sie mit 400 ab. Die
  China-Sperre ginge also nur als Positivliste. Eingaben und Ergebnisse
  liegen 30 Tage bei OpenRouter (Google Cloud Storage), außer man löscht
  den Stapel. Beim Upstream-Anbieter OpenAI ist das Löschen „unsupported“.
  Deshalb wird Batch derzeit nicht verwendet.

## Nachtrag 23.09.2026: ZDR-Verzicht für Lotti und „Frag den Rat“

**Entscheidung (Tim):** Lotti und die Antwort von „Frag den Rat“ laufen auf
GPT-6 Luna, „auch wenn die kein Zero Data Retention haben — das ist
wenigstens kein chinesischer Anbieter“. Anlass war ein Faktencheck an 14
echten Antworten, Aussage für Aussage gegen Kontext und Datenbank: GPT-6
Luna in 12 von 14 fehlerfrei, Gemini 2.5 Flash (das bisherige Modell, bei
OpenRouter ab 20.10.2026 abgeschaltet) in 5 von 14. GPT-6 Luna bieten nur
OpenAI direkt und Amazon Bedrock an, beide ohne ZDR.

`kern/llm.py::ZDR_VERZICHT` führt die **Ausnahmen** für die Features auf,
die diese beiden Modelle nutzen (`assistant_explain`, `qa_answer`, `qa_simple`, `deep_report`,
`party_opinions`). Alles andere mit Nutzereingabe — die Frage-Analyse vor der
Suche, der Watcher, die Themen-Beschreibung, die Vagheits-Prüfung und jeder
Aufruf ohne `_feature` — behält ZDR. Für die Ausnahme gelten weiter
`data_collection: deny` und der China-Ausschluss, und sie gibt **nicht** den
Flex-Tarif frei (der hängt an `llm.nutzereingabe`, nicht an der ZDR-Pflicht).
`tests/test_llm.py` hält alle drei Punkte fest. Die Datenschutzerklärung nennt
seitdem Lotti ausdrücklich und sagt, dass für dieses Modell keine ZDR-Zusage
besteht.

Dazu kommt eine Schutzschicht, die nicht vom Anbieter abhängt:
`kern/foreign_text.py` nimmt Sätze aus Seiten- und Vorlagentext heraus, die
sich an ein KI-System wenden, bevor Lotti oder die Antwort sie sehen.

## Nachtrag 23.09.2026: erst Azure EU mit ZDR, OpenAI nur als Rückfall

Am selben Tag hat OpenRouter GPT-6 Luna auch bei Microsoft Azure
aufgenommen, darunter den Endpunkt `azure/eu` mit ZDR. Gemessen mit
`zdr: true`, `data_collection: deny` und `only: ["azure/eu"]`: 20 von 20
Aufrufen ok, p50 3,4 s. Ohne die feste Anbietervorgabe kam einmal
„temporarily rate-limited upstream“.

**Entscheidung (Tim):** Für die Features aus `ZDR_VERZICHT` geht der erste
Versuch an `azure/eu`, mit ZDR, Trainingsverbot und China-Liste. Fällt
dieser Weg aus, läuft derselbe Aufruf einmal mit dem Routing aus dem
vorigen Nachtrag, also ohne ZDR (in der Regel OpenAI direkt, USA). Der
Verzicht gilt damit nur noch für den Rückfall.

- **Welche Modelle:** `kern/llm.py::EU_ZUERST` nennt sie, GPT-6 Luna und
  GPT-6 Sol. Beide haben `azure/eu`, geprüft am 23.09. Für ein Modell ohne
  Eintrag bleibt das bisherige Routing. Ein EU-Versuch dort wäre ein
  sicherer 404, und jeder Aufruf würde als Rückfall gezählt.
- **Wann der Fallback greift.** `_is_transient` erkennt vorübergehende
  Fehler (429, 5xx, Netzfehler, 200er ohne `choices`). Der Fallback greift
  auch bei 404 und bei einem Fehler im Stream. Ein Inhaltsfilter-Treffer
  löst keinen Fallback aus, da der betroffene Text sonst in die USA
  übertragen würde. Beim Streaming greift der Fallback nur vor dem ersten
  an den Client gesendeten Token.
- **Was der erste Weg im Fehlerfall kostet:** Er ist das normale `_create`
  mit vier schnellen Anläufen, ohne Geduld. Bei einem vorübergehenden
  Fehler sind das 2 + 2 + 4 = 8 s Pause plus die Anläufe selbst, bei einem
  sofortigen 429 zusammen gut 9 s. Ein 404 fällt ohne Anlauf zurück
  (gemessen 0,1 s).
- **Gezählt:** Ein Rückfall steht in `llm_usage` unter dem Modellnamen mit
  `@fallback-no-zdr`. Im Admin-Panel (*Betrieb → Modellkosten*) steht er damit als
  eigenes Modell des Features, mit Zahl der Aufrufe und Kosten. Dazu kommt
  eine Zeile im Dienst-Log. Wie oft Anfragen die EU
  verlassen haben, zeigt
  `SELECT feature, COUNT(*) FROM llm_usage WHERE model LIKE '%@fallback-no-zdr' GROUP BY feature`.
- **Preis:** `azure/eu` kostet 10 % mehr als OpenAI direkt (0,11 statt
  0,10 $ je Million Eingabe-Tokens).
- **Gemessen** mit der Fakten-Eval (`eval/run_fakten.py`, alle 233 Fälle,
  GPT-6 Luna, 23.09.2026). Beide Läufe liefen gleichzeitig, einer mit dem
  alten Routing, einer mit dem neuen. Qualität gleich: vorher 177 ok und
  34 Modellfehler, nachher 176 ok und 37 Modellfehler. Das liegt in der
  Streuung, ein früherer Lauf mit dem alten Routing hatte ebenfalls 176 und
  37. Es waren dieselben Gewichte und derselbe Denkaufwand. Schneller wurde
  es trotzdem: p50 6,7 s statt 8,7 s, p95 17,7 s statt 28,4 s. Bei Lotti
  sank der p50 von 6,0 auf 4,2 s, bei Frag den Rat von 13,6 auf 9,0 s.
  Rückfälle im Lauf: 0 von 236 Luna-Aufrufen, alle gingen an Azure.

Die Datenschutzerklärung sagt seitdem: im Regelfall EU ohne Speicherung,
bei einer Störung ausnahmsweise OpenAI in den USA ohne diese Zusage.

## Nachtrag 08.11.2026: nur noch EU, kein Rückfall

**Entscheidung (Tim):** Alle KI-Aufrufe mit Nutzereingabe laufen
ausschließlich über Anbieter in der EU — „dass wir wirklich sagen können,
die KI-Anfragen werden ausschließlich auf europäischen Servern verarbeitet“.
Der Rückfall in die USA aus dem vorigen Nachtrag ist aus. Gezählt hatte er
auf dev 0 von rund 620 Antwort-Aufrufen seit dem 23.09.

- **Für welche Features:** jedes, das `kern/llm.py::nutzereingabe` als
  Nutzereingabe kennt (auch Aufrufe ohne `_feature`), nicht mehr nur die aus
  `ZDR_VERZICHT`. Öffentliche Ratsdaten (Crons) bleiben beim bisherigen
  Routing.
- **Welche Endpunkte:** `EU_ZUERST` je Modell, geprüft bei OpenRouter
  (`/api/v1/models/<id>/endpoints`): GPT-6 Luna/Sol und GPT-5.6 Luna über
  `azure/eu`, Gemini 3.1 Flash Lite über `google-vertex/eu`, Claude Haiku
  und Opus 5.5 über `google-vertex/europe` bzw. `amazon-bedrock/eu-west-1`.
  Ein Modell ohne Eintrag ist für Nutzereingaben gesperrt (`KeinEuAnbieter`),
  statt still umzuleiten.
- **Modellwechsel, die das erzwang:** DeepSeek (Themen-Beschreibung,
  Vagheits-Prüfung) und Gemini 3 Flash (Lottis Prüfer) haben keinen
  EU-Anbieter. Die Frage-Analyse lief auf Gemini 3.1 Flash Lite; dessen
  EU-Endpunkt war mit ZDR unzuverlässig. Gemessen am 08.11.2026:

  | Frage-Analyse (30 Gold-Fragen, Analyse + Suchbegriffe) | Fehler | Analyse p50 | Gold-Set |
  |---|---:|---:|---:|
  | Gemini 3.1 Flash Lite, global (bisher) | 2/62 | 2,1 s | 96,7 % |
  | Gemini 3.1 Flash Lite, `google-vertex/eu` | 13/70 | 2,1 s (p95 6,2) | 93,3 % |
  | GPT-6 Luna, `azure/eu` | 0/60 | 3,6 s | 100 % |
  | **GPT-5.6 Luna, `azure/eu`** (neu) | 0/60 | 2,9 s | 100 % |

  Themen-Beschreibung und Vagheits-Prüfung: GPT-5.6 Luna an zehn Themen
  gleichwertig zu DeepSeek, gleiche Einordnung, rund halbe Kosten; die
  Vagheits-Prüfung ist eine Spur strenger („Ausbau der Kita-Plätze“ gilt als
  zu allgemein). Lottis Prüfer: Claude Haiku 5.5 (EU), am Fakten-Lauf vom
  25.09. Fehlalarme 0/29 statt 1/29, Absagen 30/30, halber Preis.
- **Fallback bei längerem Ausfall von Azure EU.**
  `RATSLOTSE_KI_AUSSERHALB_EU=1` stellt das Verhalten des vorigen Nachtrags
  wieder her. Dadurch sind der Fallback und Modelle ohne EU-Anbieter
  wieder zulässig. Bei Aktivierung muss die Datenschutzerklärung die
  Abweichung von der Angabe „KI in der EU“ ausweisen.
- **Was bleibt:** OpenRouter selbst sitzt in den USA und vermittelt jede
  Anfrage. Die Datenschutzerklärung nennt das unter „Drittlandübermittlung“.

## Addendum 21.12.2026: named US exception for topic-page question judgement

**Decision (Tim):** The topic-page question judgement (`qa_topic_decision`) may
run on TypeSafe in the US (`typesafe/jev-1.16` via `typesafe/zdr`) through
OpenRouter's Decisions API — with Zero Data Retention (`zdr: true`), no
training (`data_collection: deny`) and the China exclusion list unchanged.

- **Measured reason:** On 21.12.2026 none of the 48 decision models on
  OpenRouter offered an EU endpoint. `typesafe/jev-1.16` answered 21 of 22 test
  questions right with a median latency of 231–263 ms, compared with ~1.1 s for
  the chat-based analysis (`council/qa.py::analyse_topic_question`).
- **Narrow scope:** `kern/llm.py::ENTSCHEIDUNG_AUSNAHME` names the single
  allowed `(feature, model)` pair (`qa_topic_decision` → `typesafe/jev-1.16` →
  `typesafe/zdr`). `kern/llm.py::decide` rejects any other user-input feature
  or model with `kern/llm.py::KeinEuAnbieter` before sending a request.
- **What leaves the EU, and what stays:** Only the user's question, the last
  turns of the conversation, and the topic page's title and chapter titles — no
  account data. The actual answer generation stays on Azure EU as before.

