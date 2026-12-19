# Empirisches Audit: Stadionakte Maastrichter Straße („Frag den Rat“)

Stand: 19.12.2026 · Datenbasis: `data/council.sqlite` (read-only, `council_matters.built_at = 2026-12-18T17:15:04+00:00`, Sitzungen bis `2026-12-17`, Beschlüsse bis `2026-11-02`, Pressemitteilungen bis `2026-12-08`).
Bezug: [`docs/plan-akte.md`](plan-akte.md), [`eval/run_akten.py`](../eval/run_akten.py), [`eval/cases_stadion_akte.json`](../eval/cases_stadion_akte.json), [`eval/stadion_akte_eval.py`](../eval/stadion_akte_eval.py), [`eval/stadion_akte_kontext.py`](../eval/stadion_akte_kontext.py).

## 1. Kurzbefund

Die Themenakte zum Stadionneubau an der Maastrichter Straße funktioniert heute **nur scheinbar vollständig** und leidet im Bestand vom Dezember 2026 unter drei zusammenhängenden Defekten, die bis in Lottis Prompt-Kontext und die Zeitleiste durchschlagen:

1. **Fragmentierte Projekt-Entitäten + zufälliger Straßenkleber:** Acht thematische Stadion-Entitäten existieren ohne Aliase nebeneinander (`stadion`, `stadionneubau`, `stadionneubau-maastrichter-strasse`, `stadion-maastrichter-strasse`, `stadionplanungsgesellschaft`, `stadionplanung`, `fussballstadion`, `bebauungsplan-831`). Zusammengehalten werden Kernbeschlüsse (Grundsatzbeschluss `19127`, B-Plan 831 `20885`, Vergabe `20947`, Bürgschaft `20949`) nur durch die Orts-Entität **`maastrichter-strasse`** (`n = 51 <= ORT_KLEBT_BIS = 60`). Dieselbe Straße klebt **25 sachfremde Grundakten** (u. a. LzO 2007, Straßenumbenennung 2008, BBS 3, Dreifeldhalle, Beleuchtung Sportgelände 2025) und 4 Straßensperrungs-PMs an die Stadionakte — **und kontaminiert umgekehrt LzO-, Straßenumbenennungs- und Sportgelände-Fragen mit 15/16 Stadionbeschlüssen von 2026**.
2. **Ungefilterte 1-Wort-Variante `'Stadion'` am Slug `stadion`:** Weil `stadion` neben `'Stadion Oldenburg'` auch die Einwort-Variante `'Stadion'` trägt, umgeht es die `ALLGEMEIN_BEITRAEGE = 200`-Sperre in `council/matters.py` und matcht ohne hintere Wortgrenze **713 Wortbeiträge** und **28 Pressemitteilungen** — darunter **7× Stadionsingen** (im Marschwegstadion) und **DFB-Pokal im Marschwegstadion (`p=3453`)**. Im Dezember 2026 verdrängen diese 5 Fremd-PMs in `akte_suche.material` (`PRESSE = 8`) die zentralen Juni-Pressemitteilungen (`p=264` Hellmich-Vertrag, `p=289` 29:18-Ratsbeschluss) aus der Auswahl (`stadion-stand` fällt bei `auswahl` von 9/9 auf 7/9 = 77,8 %).
3. **Verluste in Auswahl, Kontext-Kürzung und Nach-Antwort-Schicht:** Der 16er-Beschlussdeckel (`BESCHLUESSE = 16`) wird von 4 Routine-Jahresabschlüssen (`26/0422`, `26/0423`) und Ausschuss-Vorberatungen gefüllt und schneidet alles vor dem 19.03.2026 ab (`19127`, `19207`, `20733`, Gründungen). In Lottis Prompt kürzt `qa.finde_aktuelle_vorlagen` den zentralen Dezember-Bericht `26/0944` nach 2.200 Zeichen und schneidet Fragen 2–7 komplett ab (75,49 Mio. € EU-Investitionsbeihilfe, Betriebsbeihilfen bis 2039, Mittelabfluss, 991.500 € Fehlbetrag 2027, **OVG-Normenkontrollverfahren gegen B-Plan 831**). Die 400-Zeichen-PM-Kürzung in `akte_suche.zeitleiste` schneidet u. a. die 75 Mio. € und das Kommunalaufsichts-Datum in `p=3112` weg. In `akte_suche.kern` (`Zuletzt:` / UI-Zeitleiste) überlebt **`Ausverkauftes Stadionsingen` (`p=3638`)**, während der **erste Spatenstich (`p=3358`, „Neue Arena nimmt Gestalt an“)** herausgefiltert wird.

Über 20 realistische lokale Testfälle (14 Positivfälle, 1 sachlicher Grenzfall, 5 Negativfälle) erreicht der heutige Stand in Lottis Kontext **64 % Beleg-Abdeckung (48/75)** und **63 % Fakten-Signale (34/54)** bei **26 Positiv-Leaks (14/15 Fälle)** und **nur 2/5 sauberen Negativfällen (13 Negativ-Leaks)**. Ein rein lokaler In-Memory-Prototyp in `eval/stadion_akte_eval.py` hebt die Beleg-Abdeckung auf **81 % (61/75)** (Pflichtbelege 65 % → 83 %, Fakten-Signale 63 % → 74 %) bei **0 Positiv-Leaks** und **5/5 sauberen Negativfällen (0 Leaks)**.

---

## 2. Datenbasis und Referenz-Grundakten (`19127`, `20885`, `20947`)

Alle Messungen laufen ausschließlich read-only gegen `data/council.sqlite` (`23.677` Beschlüsse, `20.494` Grundakten, `168.422` Akten-Einträge, `2.247` Kanten, `2.249` Entitäten, `12.048` Entität-Akten-Paare, `40.516` Erwähnungen). Alle fünf Embedding-Tabellen (`council_embeddings`, `council_speeches_embeddings`, `council_press_embeddings`, `council_template_embeddings`, `council_anlage_embeddings`) enthalten lokal **0 Zeilen**.

### 2.1 Die drei echten Grundakten im Bestand

| Beschluss-ID | Datum & Gremium | Vorlage | Grundakte (`council_matters`) | Einträge in der Grundakte | Vererbte Entitäten (`council_entity_matters`) | Verweiskanten (`council_matter_edges`, von `akte_von` ignoriert) |
|---|---|---|---|---|---|---|
| **`19127`** | 15.04.2024 · Rat | `24/0158` | `m=6384` (`v:24/0158`) Grundsatzbeschluss Stadionneubau | 5 Hauptbeschlüsse, 6 Teilabstimmungen, 229 Wortbeiträge, 5 Beratungen, 5 TOPs, 1 Vorlage | `maastrichter-strasse` (place, n=51), `stadionneubau` (project, n=11), `stadionneubau-maastrichter-strasse` (project, n=16) | `24/0158 → 22/0905`, `24/0283 → 24/0158`, `25/0472 → 24/0158`, `26/0396 → 24/0158` |
| **`20885`** | 13.04.2026 · Rat | `26/0172` | `m=7475` (`v:26/0172`) Bebauungsplan 831 Satzungsbeschluss | 2 Hauptbeschlüsse, 2 Beratungen, 2 TOPs, 1 Vorlage | `maastrichter-strasse` (place, n=51), `stadion-maastrichter-strasse` (project, n=18) | *(keine)* |
| **`20947`** | 01.06.2026 · Rat | `26/0396` | `m=7594` (`v:26/0396`) Vergabe Totalunternehmer | 2 Hauptbeschlüsse, 2 Teilabstimmungen, 52 Wortbeiträge, 2 Beratungen, 2 TOPs, 1 Vorlage | `maastrichter-strasse` (place, n=51), `stadion` (organisation, n=35), `stadionneubau-maastrichter-strasse` (project, n=16) | `26/0396 ↔ 26/0374` (Bürgschaft), `26/0396 ↔ 26/0398` (Grundstücke), `26/0396 → 24/0158`, `26/0396 → 24/0511` (EU-Gutachten), `26/0396 → 22/0905` |

### 2.2 Seed-Vergleich in `council.matters.akte_von`

| Einstieg | Akten | Hauptbeschlüsse | PMs | Wortbeiträge | Pflicht-Sonden (von 12) | Fremd-Leaks (von 8) | Zentrale Verluste dieses Einstiegs |
|---|---:|---:|---:|---:|---:|---:|---|
| **`[19127]`** | 52 | 86 | 9 | 1.018 | **6/12** | **6/8** | verliert `stadion` (EU-PM `3112`, Spatenstich `3358`, `26/0901`, JA/WP, Gründung KG `19120`, Einwohnerbefragung `20733`) & `stadion-maastrichter-strasse` (`24/0511` EU-Gutachten) |
| **`[20885]`** | 46 | 80 | 8 | 902 | **6/12** | **6/8** | verliert `stadion`, `stadionneubau`, `stadionneubau-maastrichter-strasse` → keine EU-PM `3112`, kein Spatenstich `3358`, kein Dez.-Bericht `26/0944` (OVG-Normenkontrolle!), kein `26/0901` |
| **`[20947]`** | 66 | 108 | 34 | 1.438 | **9/12** | **8/8** | verliert `stadion-maastrichter-strasse` → **`24/0511` (EU-Rechtsgutachten trotz direkter Kante!)**, Verkehrsgutachten `26/0200`, B-Plan-Zwischenstationen `25/0547`/`25/0548`; dazu alle 8 Fremd-Leaks |
| **`[19127, 20885, 20947]`** | 78 | 124 | 36 | 1.680 | **10/12** | **8/8** | verliert selbst vereinigt noch `25/0625` (Prä-Notifizierung) und `26/0360` (VfB-Nutzungsvertrag/Mietgarantie) |

### 2.3 Entitäts-Fragmentierung im Bestand

In `council_entity_aliases` existiert im Stadion-Umfeld ausschließlich ein einziger Alias (`marschweg-stadion → marschwegstadion`). Für das Stadion Maastrichter Straße stehen acht Entitäten unverbunden nebeneinander:

| Slug | Name | Art | `n` | Grundakten | Erw. Beiträge | Erw. PM | Varianten in `entity_name_variants` |
|---|---|---|---:|---:|---:|---:|---|
| `stadion` | Stadion Oldenburg | organisation | 35 | 24 | **713** | **28** | `Stadion`, `Stadion Oldenburg`, `Stadion Oldenburg GmbH & Co. KG` |
| `stadion-maastrichter-strasse` | Stadion Maastrichter Straße | project | 18 | 10 | 1 | 3 | `Stadion Maastrichter Straße` |
| `stadionneubau-maastrichter-strasse` | Stadionneubau Maastrichter Straße | project | 16 | 9 | 1 | 2 | `Stadionneubau Maastrichter Straße` |
| `stadionplanungsgesellschaft` | Stadionplanungsgesellschaft | organisation | 12 | 7 | 33 | 0 | `Stadionplanungsgesellschaft` |
| `stadionneubau` | Stadionneubau | project | 11 | 10 | 184 | 2 | `Stadionneubau` |
| `stadionplanung` | Stadionplanung | project | 4 | 5 | 16 | 15 | `Stadionplanung` |
| `fussballstadion` | Fußballstadion | project | 3 | 4 | 32 | 2 | `Fußballstadion` |
| `bebauungsplan-831` | Bebauungsplan 831 | project | 2 | 2 | 2 | 3 | `Bebauungsplan 831` |
| *(Kleber)* `maastrichter-strasse` | Maastrichter Straße | place | **51** | **41** | 176 | 5 | `Maastrichter Straße` |

---

## 3. Fehlende Zuordnungen (False Negatives)

1. **Bürgschaft (`26/0374`, `d=20949`/`21140`) & Grundstücksübertragungen (`26/0398`, `d=20950`/`21141`):** Die Ratsbeschlüsse vom 01.06.2026 tragen nur `stadion` (bzw. bei `20950` zusätzlich `weser-ems-halle`, das wegen `n = 96 > 60` nicht verklebt). Über Seed `19127` oder `20885` landen sie heute **ausschließlich über `maastrichter-strasse`** (aus den AFB-Vorberatungen `21140`/`21141`) in der Akte — ohne die Straße brechen sie dort weg.
2. **Bebauungsplan 831 (`26/0172`, `d=20885`) & FNP-Änderung 82 (`26/0173`, `d=20884`):** Beide Grundakten hängen nur an `maastrichter-strasse` und `stadion-maastrichter-strasse` (nicht einmal an `bebauungsplan-831`, an dem nur `24/0166` und `26/0200` hängen!). Ohne `maastrichter-strasse` verlieren sowohl `20947` als auch `19127` das gesamte Bauleitplanverfahren.
3. **EU-Beihilfeverfahren:**
   - **`24/0511` (`m=6570`, Rat 28.10.2024 `d=19207`, Rechtsgutachten Notifizierungsverfahren & 50,4/55,44 Mio. € Kostengrenze):** trägt nur `stadion-maastrichter-strasse`. Fehlt ab `20947` und `19127` vollständig, **obwohl `council_matter_edges` eine explizite Verweiskante `7594 (26/0396) → 6570 (24/0511)` speichert**.
   - **`25/0625` (`m=7172`, AFB 01.10.2025 `d=19903`, Businessplanung & Prä-Notifizierung):** trägt **keine einzige Entität** (`ents=[]`) und fehlt selbst in der Vereinigung aller drei Seeds.
   - **Antrag Gruppe Für Oldenburg (`m=616`, Rat 01.06.2026 `d=20987`, Vergabe erst nach EU-Rückmeldung):** hängt ausschließlich an `maastrichter-strasse` (keine Stadion-Projektentität) und wird beim Entfernen der Straße verwaist.
4. **Spätere Meldungen (Juli bis Dezember 2026):**
   - **Erster Spatenstich am 01.10.2026 (`p=3358`, 02.10.2026, „Neue Arena nimmt Gestalt an“):** trägt nur `stadion` (nicht `maastrichter-strasse`, da Orts-Erwähnungen bei Presse nur im Titel zählen). Fehlt ab `19127` und `20885` und wird in `akte_suche.kern` wegen „Arena“ ≠ „Stadion“ herausgefiltert.
   - **Dezember-Bericht `26/0944` (`m=7956`, AFB 02.12.2026, `kvonr=30418`, `del=40263`, unprotokolliert):** enthält zentrale neue Fakten (75,489 Mio. € EU-Investitionsbeihilfe, 3,525–3,069 Mio. € Betriebsbeihilfe bis 2039, 2,705 Mio. € abgerufen, 5,483 Mio. € bis 01.07.2027, 991.500 € Fehlbetrag 2027, VfB-Mieterhöhung +3,5 %, 8,7 Mio. € Altlasten-Rückstellung, **OVG-Normenkontrollverfahren gegen B-Plan 831 seit Oktober 2026**). Hängt nur über den Vorlagentitel an `stadionneubau-maastrichter-strasse` → **fehlt ab B-Plan-Seed `20885` komplett**.
   - **Wirtschaftsplan 2027 (`26/0901`, `m=7952`, AFB 02.12.2026, `kvonr=30373`, `del=40233`, unprotokolliert):** hängt nur an `stadion` → fehlt ab `19127` und `20885`.
   - **Einwohnerfragen nach Juni 2026 (`w=130197` AFB 02.09., `w=130440`/`130442`/`130445` AFB 30.09.):** stehen in Sammel-TOPs und erreichen die Akte nur über `council_entity_mentions`.
5. **Nutzungsvertrag & Mietgarantie VfB (`26/0360`, `m=7574`, AFB 06.05.2026, `kvonr=29811`, `del=17775`, unprotokolliert):** hängt isoliert an `fussballstadion` → fehlt in allen drei Seeds und in `union`.
6. **Stadionplanungsgesellschaft mbH & Sachstandsberichte:** `24/0438` (JA 2023), `23/0858` (WP 2024) und `23/0371` (WP 2023) hängen isoliert an `stadionplanungsgesellschaft`. Rund 20 von ~25 `Sachstandsbericht Stadionplanung`-Vorlagen (`23/0273` bis `26/0312`) hängen an `stadionplanung` oder sind entitätslos.

---

## 4. Falsche Zuordnungen (False Positives) & Negativ-Gegenproben

### 4.1 Straßenkleber `maastrichter-strasse` (`n = 51 <= ORT_KLEBT_BIS = 60`)

Weil `council/matters.py` nur Orte mit `n > 60` (`ORT_KLEBT_BIS`) und Stadtteile (`geo.stadtteile()`) vom Verkleben ausschließt, klebt `maastrichter-strasse` alle **41 Grundakten** dieser Straße zusammen — davon **25 sachfremde Grundakten** (u. a.) in die Stadionakte:

- **LzO-Neubau:** `m=13638` (`v:07/0095`, `d=33552`, 08.02.2007): *Neubau LzO Straßburger Straße / Maastrichter Straße* (Baumfällung/Kompensation).
- **Straßenumbenennung:** `m=14464` (`v:08/0223`, `d=32789`, 2008): *Straßenumbenennungen: Berliner Platz, Schlossplatz und Maastrichter Straße*.
- **Bestehendes Sportgelände / Dreifeldhalle / Kunstrasen:** `m=648` (`d=19693`, 04.12.2025, *Beleuchtung Sportgelände Maastrichter Straße*), `m=2466` (`d=17328`, 14.09.2022, *Dreifeldhalle*), `m=10885`/`17758`/`10883`/`8661` (*Kunstrasenplatz / Flutlicht*, 2009–2014).
- **Schul-/Wohn-/Verkehrsbau:** 9 Grundakten *BBS 3 / B-Plan M-736 A / FNP 60* (`27140` u. a., 2011–2013), `m=18328` (*FNP 51 Alter Stadthafen*), `m=18258` (*Vorentwurf Wehdestraße*), `m=17903` (*Vorbehaltsnetz*), `m=14954` (*Freizeitmeile*), `m=14956` (*Gleichbehandlung Fußballvereine*), `m=14814` (*Roll- und Skatersport*).
- **Straßensperrungs-PMs:** `p=154` (30.06.2026), `p=202` (18.06.2026), `p=642` (18.03.2026), `p=751` (25.02.2026).

**Bidirektionale Kontamination (Gegenrichtung):**
Bei Fragen zu **LzO (`33552`)**, **Straßenumbenennung (`32789`)** und **Beleuchtung Sportgelände (`19693`)** klebt `maastrichter-strasse` den gesamten Stadionneubau 2026 in deren Akte — in `akte_suche.material` bestehen **15 von 16 Top-Beschlüssen** bei LzO und Straßenumbenennung aus dem Stadionneubau 2026, und `akte_suche.kern` meldet als `letzte_station` die Straßensperrung `p=154` (30.06.2026).
**Saubere Kontrollprobe:** `24/0515` (`d=19288`, *Anmietung Sporthalle Maastrichter Straße*) trägt eine spezifische Entität (`sporthalle-maastrichter-strasse`) statt `maastrichter-strasse` und hat **0 Stadion-Leaks**.

**Sachlicher Grenzfall (nicht blind verwerfen!):** `p=250` (09.06.2026, *1,2 Millionen Euro Förderung für Klärschlammbeckensanierung an Maastrichter Straße*) hängt heute nur an `maastrichter-strasse`, gehört aber laut `p=3358` (*„im südöstlichen Bereich des Stadiongrundstücks“*) und `26/0944` (*Rückstellung 8,7 Mio. € + NBank-Fördermittel*) sachlich zur Baufeld-Altlastensanierung.

### 4.2 Einwort-Streuung am Slug `stadion` → Stadionsingen & Marschwegstadion

In `council/matters.py` (Zeile 365) greift der Allgemeinwort-Deckel (`ALLGEMEIN_BEITRAEGE = 200`) nur, wenn **alle** Namensvarianten eines Slugs einwortig sind (`all(" " not in n and "-" not in n for n in v)`). Da `stadion` `['Stadion', 'Stadion Oldenburg', 'Stadion Oldenburg GmbH & Co. KG']` trägt, bleibt `'Stadion'` aktiv — und erhält als Einwort-Pattern keine hintere Wortgrenze (`_NICHT_DAHINTER` nur bei Mehrwortnamen). Folgen:

- **7× Stadionsingen (im Marschwegstadion!)** landen in der Stadionneubau-Akte: `p=3638` (30.11.2026), `p=3613` (25.11.2026), `p=3347` (30.09.2026), `p=791` (17.02.2026), `p=1003` (15.12.2025), `p=1043` (04.12.2025), `p=1193` (07.11.2025).
- **Marschwegstadion-Leak:** `p=3453` (22.10.2026, *DFB-Pokal im Marschwegstadion*, wegen *„im Umfeld des Stadions“* im Lead) sowie rund **79 Wortbeiträge**, die nur das Marschwegstadion nennen (ohne Neubau-/Maastrichter-Bezug), landen in `akte_von([20947])`.
- Umgekehrt bleibt `akte_von([20588])` (Marschwegstadion `25/0875`) zwar frei von Stadionneubau-Leaks (`0`), verpasst aber wegen der eigenen Entitätenspaltung (`marschwegstadion` vs. `stadion-marschweg`) den 3,85-Mio.-€-Ausbaubeschluss `22/0668` (`d=17026`).

---

## 5. Verlustkette bis Lottis Kontext

Die Akten-Logik speist **Frag den Rat** (`web/backend/app/routers/council.py` → `council/akte_suche.py` → `council/qa.py` → Prompt `qa_answer` in `kern/prompts.py`). Hinweis zur Abgrenzung: Lottis Bildschirm-Assistentin (`council/assistant.py` / `council/lotti_werkzeuge.py`) importiert `akte_suche` nicht.

| Stufe | Code-Stelle | Empirisch gemessener Verlust / Schaden im Stadion-Fall |
|---|---|---|
| **1. Grundakte** | `council/matters.py::zuordnen` | Nur 9/75 Belege (12 %); Vorlagen-Verweiskanten (`council_matter_edges`) werden gebaut, aber nie genutzt. |
| **2. Themenakte** | `council/matters.py::akte_von` | 57/75 Belege (76 %), aber **53 Positiv-Leaks** (15/15 Fälle) und **13 Negativ-Leaks** (nur 2/5 Negativfälle sauber). Seed-Abhängigkeit: `19127` und `20885` erreichen nur 6/12 Pflicht-Sonden. |
| **3. Auswahl** | `council/akte_suche.py::material` | Fällt auf **46/75 Belege (61 %, −15 Pp)**: (a) **`PRESSE = 8`**: 5 von 8 Plätzen ab `20947` gehen an Stadionsingen (`3638`, `3613`, `3347`), Marschwegstadion (`3453`) und Straßensperrung (`154`) → verdrängen `p=264` (Vertrag 05.06.) & `p=289` (29:18 am 02.06.); im bestehenden Gold-Fall `stadion-stand` (`eval/run_akten.py`) sinkt `auswahl` dadurch von 9/9 auf **7/9 (77,8 %)**. (b) **`BESCHLUESSE = 16`**: 4 Plätze Routine-Jahresabschlüsse (`26/0422`, `26/0423`), 6 Plätze Vorberatungs-Dubletten → alles vor 19.03.2026 fällt weg (`19127`, `19207`, `20733`, `19120`, `17951`). |
| **4. Lottis Prompt-Kontext** | `council/akte_suche.py::zeitleiste`, `council/qa.py::finde_aktuelle_vorlagen`, `qa._build_context`, `web/backend/app/routers/council.py` | 48/75 Belege (64 %), aber nur **34/54 Fakten-Signale (63 %)** überleben die Kürzungen: (a) **`ANGEKÜNDIGT`** in `zeitleiste` liefert für `26/0944` & `26/0901` nur 1 Titelzeile ohne Berichtstext. (b) **`finde_aktuelle_vorlagen`** schneidet `26/0944` nach **2.200 Zeichen** ab → **Fragen 2–7 fehlen im Prompt** (75,49 Mio. € EU-Beihilfe, Betriebsbeihilfen bis 2039, Mittelabfluss 2,70 / 5,48 Mio. €, 991.500 € Fehlbetrag, VfB-Miete +3,5 %, **OVG-Normenkontrollverfahren**); bei `stadion-normenkontrolle-ovg` findet `finde_aktuelle_vorlagen` `26/0944` gar nicht (`0/3` Signale). (c) **PM-Auszug 400 Z.** (in `zeitleiste`, aus `presse_by_ids` 600 Z.): verliert in `p=3112` „75 Mio. €“, Kommunalaufsicht „16.07.2026“ und Baubeginn „01.07.2027“; in `p=3358` Zeitplan & Altlasten/Starkstrom/Entwässerung; in `p=289` „29 zu 18“. |
| **5. Nach-Antwort-Schicht** | `council/akte_suche.py::kern`, `gehoert_zum_vorgang`, `letzte_station` | `gehoert_zum_vorgang` nutzt 7-Zeichen-Präfix `_verwandt`: **`p=3638`/`p=3613` („Stadionsingen“ ↔ „Stadionneubau“)** passieren den Filter und landen in der UI-Zeitleiste, während **`p=3358` („Neue Arena nimmt Gestalt an“ — Spatenstich!)** herausfliegt. Bei LzO, Straßenumbenennung, Sportgelände und `stadion-verkehrskonzept` wird `presse:2026-06-30:Abschnittsweise Sperrungen in der Maastrichter Straße` als `letzte_station` erzeugt. |

---

## 6. Lokale Evaluation & Vergleich (20 Fälle)

Falldatei: [`eval/cases_stadion_akte.json`](../eval/cases_stadion_akte.json) (14 Positivfälle Stadion Maastrichter Straße, 1 sachlicher Grenzfall Altlasten/Klärschlammbecken, 5 Negativfälle: LzO `07/0095`, Straßenumbenennung `08/0223/1`, Marschwegstadion `25/0875`, Beleuchtung Sportgelände `19693`, Sporthalle Maastrichter Straße `24/0515`). Alle Referenzen werden beim Lauf gegen `data/council.sqlite` (read-only) verifiziert.

### 6.1 Vergleichstabelle (IST-Verlustkette vs. Ablationen vs. In-Memory-Prototyp)

| Stufe / Variante | Positiv Belege (15 Fälle) | Pflichtbelege | Fakten-Signale im Prompt | Positiv-Leaks (Fälle) | Negativ sauber (5 Fälle) | Negativ-Leaks |
|---|---:|---:|---:|---:|---:|---:|
| `grundakte` (Phase 1) | 9/75 (**12 %**) | 7/60 (**12 %**) | — | 0 (0/15) | 5/5 | 0 |
| `akte_ist` (`matters.akte_von`) | 57/75 (**76 %**) | 45/60 (**75 %**) | — | **53** (15/15) | **2/5** | **13** |
| `auswahl_ist` (`akte_suche.material`) | 46/75 (**61 %**) | 37/60 (**62 %**) | — | **26** (14/15) | **2/5** | **13** |
| `kontext_ist` (Lottis Prompt IST) | 48/75 (**64 %**) | 39/60 (**65 %**) | 34/54 (**63 %**) | **26** (14/15) | **2/5** | **13** |
| `kern_ist` (`akte_suche.kern`) | 43/75 (**57 %**) | 35/60 (**58 %**) | — | **27** (14/15) | **2/5** | **9** |
| `fts_einstieg` (lokaler FTS-Einstieg, Diagnose) | 37/75 (**49 %**) | 30/60 (**50 %**) | — | 14 (10/15) | 2/5 | 13 |
| `ablation_ohne_strasse` (ohne `maastrichter-strasse`) | 48/75 (**64 %**) | 38/60 (**63 %**) | — | 21 (11/15) | **5/5** | **0** |
| `ablation_ohne_stadion_1wort` (ohne 1-Wort-Streuung) | 57/75 (**76 %**) | 45/60 (**75 %**) | — | 32 (15/15) | 2/5 | 13 |
| **`prototyp_akte`** (Verbund + 1-Hop-Kanten, sauber) | **70/75 (93 %)** | **57/60 (95 %)** | — | **0 (0/15)** | **5/5** | **0** |
| **`prototyp_auswahl`** (+ Dedup/Grundakte, Routine hinten) | **56/75 (75 %)** | **45/60 (75 %)** | — | **0 (0/15)** | **5/5** | **0** |
| **`prototyp_kontext`** (+ 600 Z. PM, `fundstelle`, offene Vorlagen) | **61/75 (81 %)** | **50/60 (83 %)** | **40/54 (74 %)** | **0 (0/15)** | **5/5** | **0** |

### 6.2 Was die Ablationen und verbleibenden Prototyp-Lücken belegen

- **Warum nur `maastrichter-strasse` zu streichen nicht reicht (`ablation_ohne_strasse`):** Die Negativfälle werden sofort 5/5 sauber (`0` Leaks), aber der Positiv-Recall sinkt von 76 % auf 64 %, weil B-Plan 831/FNP 82, Bürgschaft (ab `19127`/`20885`) und `m=616` ihren einzigen Kleber verlieren. Erst die **Kombination** aus Entitäten-Zusammenführung + 1-Hop-Kanten + Entfernen des Straßenklebers + Bereinigung der 1-Wort-Variante `'Stadion'` liefert zugleich hohen Recall (93 % in der Akte) **und** 0 Leaks.
- **Verbleibende Lücken auch im Prototyp (ehrlich abgegrenzt):**
  1. **Entitätslose Vorlagen & isolierte Anträge:** `25/0625` (`d=19903`, Prä-Notifizierung, `ents=[]`) und `m=616` (`d=20987`, nur `maastrichter-strasse`) bleiben ohne Nach-Extraktion bzw. explizite Regel unerreichbar (`prototyp_akte` verfehlt genau 5 von 75 Belegen: `19903`, `20987`, `p=250` als reiner Straßen-Grenzfall, sowie im Marschweg-Negativfall `22/0668` wegen `stadion-marschweg`).
  2. **Historische Rückblicksfragen gegen chronologischen Deckel:** Bei `stadion-gesellschaft-historie` (Gründung 2023/2024, Stefan Orth 01/2025) liegen die Belege in `prototyp_akte`, fallen aber in `prototyp_auswahl` (`BESCHLUESSE = 16`, `PRESSE = 8`, neueste zuerst) heraus → historische Fragen brauchen Relevanz-/Vektor-Auswahl zusätzlich zur Chronologie.
  3. **Späte Detailstellen in langen Dokumenten:** Selbst mit 600-Zeichen-PM-Auszug und `qa.fundstelle` überleben 14/54 Fakten-Signale im Prototyp-Prompt nicht (z. B. Kommunalaufsicht-Datum `16.07.2026` hinter Zeichen 600 in `p=3112`, „Oberverwaltungsgericht“ / „aufschiebende Wirkung“ am Ende von `26/0944` Seite 4/5, „1. Juli 2027“ am Ende von `p=3358`).

### 6.3 Direkte Messung gegen die kuratierte Themenakte (`council/themenakten.py`) — unveränderte 20 Grundfälle (Zwischenstände → Abschlusswert)

Auf der Arbeitskopie `stadion-themenakte` steht `akte_suche.material` / `akte_suche.kern` (`council/themenakten.py`, Schalter `themenakten`) bereit. Die Tabelle trennt die **historischen Zwischenstände** (11:30–11:52 Uhr, noch unmaterialisiert on-the-fly) vom **Abschlusswert (19.12.2026, ~12:22 Uhr)** auf isoliert über `matters.build` materialisierter DB (`--mit-kuratiert`, unveränderte 20 Grundfälle):

| Pfad / Stand | Kontext Positiv-Belege | Pflichtbelege | Fakten-Signale | Positiv-Leaks | Negativ sauber (Leaks) | `kern` Positiv-Belege (`kern` Pos-/Neg-Leaks) |
|---|---:|---:|---:|---:|---:|---:|
| **Standard (`use_curated=False`)** | 48/75 (**64,0 %**) | 39/60 (**65,0 %**) | 34/54 (**63,0 %**) | 26 (14/15) | 2/5 (**13**) | 43/75 (57,3 %) · (27 / 9) |
| *Historischer Zwischenstand 11:30 Uhr* | 60/75 (80,0 %) | 53/60 (88,3 %) | 38/54 (70,4 %) | 1 (1/15) | 2/5 (13) | 62/75 (82,7 %) · (3 / 9) |
| *Historischer Zwischenstand 11:49 Uhr* | 67/75 (89,3 %) | 56/60 (93,3 %) | 45/54 (83,3 %) | 0 (0/15) | 2/5 (13) | 64/75 (85,3 %) · (0 / 9) |
| *Historischer Zwischenstand 11:52 Uhr* | 68/75 (90,7 %) | 56/60 (93,3 %) | 49/54 (90,7 %) | 0 (0/15) | 5/5 (0) | 63/75 (84,0 %) · (0 / 0) |
| **Kuratiert — Abschlusswert (12:22 Uhr, materialisierte DB)** | **68/75 (90,7 %)** | **56/60 (93,3 %)** | **53/54 (98,1 %)** | **0 (0/15)** | **5/5 (0)** | **63/75 (84,0 %)** · (**0** / **0**) |

**Abschlussbilanz auf den unveränderten 20 Grundfällen:**
- Gegenüber dem heutigen Standard (`use_curated=False`) steigen Positiv-Belege von **64,0 % → 90,7 %** (+26,7 Pp), Pflichtbelege von **65,0 % → 93,3 %** (+28,3 Pp) und Fakten-Signale von **63,0 % → 98,1 %** (+35,1 Pp, `53/54`), während sowohl alle 15 Positiv-/Grenzfall-Tests als auch alle **5/5 Negativfälle** im Kontext und in `kern` **0 Leaks** erreichen.

---

## 7. Separate Gegenprobe: Finaler Prompt, Fehlaktivierungen & Abschluss-Verifikation

> [!NOTE]
> **Einordnung Historie vs. Abschlussstand:** Die Abschnitte **7.2** (11:49/11:52 Uhr) und **7.3** (12:03 Uhr) dokumentieren **historische Zwischenstände** während der parallelen Backend-Arbeiten; darin genannte Restbefunde (`H4a`-Fremdvorlagen aus `seltene_vorlagen_fuer`, `H5a`-Tie-Break `20987` vor `20947`, fehlende Haushaltszahlen in `26_0944_a` und `altlast_8_7`-Verlust in `26_0944_c`) sind **überholt und im Abschlussstand (Abschnitt 7.5, ~12:22 Uhr) behoben**. Die 20 Grundfälle in [`eval/cases_stadion_akte.json`](../eval/cases_stadion_akte.json) und alle Sollwerte in [`eval/stadion_akte_kontext.py`](../eval/stadion_akte_kontext.py) blieben unverändert.

### 7.1 Getestete reale Pipeline-Funktionen & Simulationsgrenzen

- **Direkt ausgeführte reale Funktionen (`council/`):** `themenakten.match_dossier`, `themenakten.load_dossier`, `akte_suche.sammlungsfrage`, `akte_suche.material`, `akte_suche.kern`, `akte_suche.letzte_station`, `qa.press_title_ids`, `qa.alte_reden_grenze`, `qa.alte_reden_hinten`, `qa.latest_intent`, `qa.latest_topic_context`, `qa.finde_aktuelle_vorlagen`, `qa.aktuelle_vorlagen_block`, `qa.debatten_diaet`, `vorlagen.excerpt`, `store.subvotes_of` und der produktive Prompt-Builder **`qa._answer_messages`**.
- **Simulationsgrenzen (strikt abzugrenzen):**
  1. **Kein Live-LLM:** Keine `qa.analyse_query`-Expansion, kein LLM-Reranking, keine `nachrecherche_anfragen`, keine generative Antwortqualität.
  2. **Keine lokalen Embeddings (`0` Zeilen in allen 5 Tabellen):** Einstieg erfolgt über lokalen FTS (`store.search_decisions_fts`) bzw. feste verifizierte Beschluss-IDs; Reden-Ranking (`_naechste` / `_select_speeches_budgeted`) läuft im Ohne-Vektor-Fallback; Vorab-Presse (`council.py:6913`) nutzt lokal den realen Titelkanal `qa.press_title_ids`.
  3. **Schichtengrenze `eval` ↛ `app` (`tests/test_schichten.py`):** `eval/stadion_akte_kontext.py` darf `web/backend/app/routers/council.py` nicht importieren und bildet dessen Aufrufreihenfolge (Vorab-Presse, `alte_reden_hinten`, `latest_topic_context` vor kuratierter Promotion, `akte_prompt`, `qa._answer_messages`) nach. Künftige Fixes, die ausschließlich im Router-Klebecode von `council.py` landen (ohne Hilfsfunktion in `council/`), sind beim Nachtest zusätzlich im Router-Code bzw. per Backend-Test gegenzuprüfen.
  4. **Unmaterialisierte `council_curated_dossier_*`-Tabellen:** Die Read-only-DB enthält noch keine materialisierten Kuratier-Tabellen (`{}`); `themenakten` rechnet on-the-fly (inhaltlich äquivalent, aber mit höherer Erstlauf-Latenz pro `CouncilStore`-Instanz, vgl. K2).

### 7.2 *Historischer Zwischenstand:* Gegenprobe vor Router-Fixes (19.12.2026, 11:49 / 11:52 Uhr — überholt durch 7.5)

| Gruppe | Probe (Frage / Fokus) | Flag AUS (`themenakten=False`) | Flag AN (`themenakten=True`) | Status (Zwischenstand) |
|---|---|---|---|---|
| **K1** | **K1a** *Bürgerbegehren Baumschutzsatzung* (FTS `[21871, 35375, 21118, ...]`) | `curated=False`, 0 Stadion-Kernbeschlüsse, `announced=['26/0613','26/0631']`, `kern`: Baumschutzsatzung | **`curated=True` (Hijack!)**, alle 5 Stadion-Kernbeschlüsse `[19127, 20885, 20947, 20949, 20950]`, `announced=['26/0360','26/0901','26/0944']`, `kern`: **`Wirtschaftsplan 2027` Stadion** | **OFFEN (Hijack)** |
| **K1** | **K1b** *Welche Bürgerbegehren gab es in Oldenburg?* | `sammlungsfrage=False`, 0 Stadion-Kernbeschlüsse, `announced` Baumschutz/Bürgerbegehren | **`curated=True` (Hijack!)**, alle 5 Stadion-Kernbeschlüsse + Stadion-`announced` | **OFFEN (Hijack)** |
| **K1** | **K1c** *Was hat der Rat zum EU-Beihilferecht beschlossen?* | Standard-Akte zieht 4 Stadion-Kernbeschlüsse (`20885..20950`), `announced=['26/0901']` | **`curated=True` (Hijack!)**, alle 5 Stadion-Kernbeschlüsse + `26/0360, 26/0901, 26/0944` | **OFFEN (Hijack)** |
| **K1** | **K1d** *Parkplatzeinnahmen der Weser-Ems-Halle* | Standard-Akte zieht 4 Stadion-Kernbeschlüsse über `20952` | **`curated=True` (Hijack!)**, alle 5 Stadion-Kernbeschlüsse + `26/0360, 26/0901, 26/0944` | **OFFEN (Hijack)** |
| **H1** | **H1a** *Aktueller Stand beim Stadion?* (Vorab-Presse → `qa._answer_messages`) | Fremd-PMs `[3638, 3613, 3453, 3162]` in `AKTE DES VORGANGS` | `fremd_pm_in_akte=[]`, **aber alle 4 Fremd-PMs (Stadionsingen + DFB-Pokal Marschweg) bleiben in `AKTUELLES VON DER STADT` im finalen Prompt!** | **OFFEN (Fremd-PM im Prompt)** |
| **H1** | **H1b** *Was kostet das neue Stadion?* (Vorab-Presse → `qa._answer_messages`) | Fremd-PMs `[3638, 3613, 3453, 3162]` in `AKTE DES VORGANGS` | `fremd_pm_in_akte=[]`, **aber `[3638, 3613, 3453]` bleiben in `AKTUELLES VON DER STADT` im finalen Prompt!** | **OFFEN (Fremd-PM im Prompt)** |
| **H2** | **H2a** *Altlasten- & Klärschlammsanierung Stadiongrundstück* (`v:25/0648`, `d=20532`) | `pm250=True`, `25/0648` fehlt (`d20532=False`) | `p=250` im Scope & Prompt, **aber `v:25/0648` (`d=20532`, 1,9 Mio. €) fehlt im Scope und im Prompt** | **OFFEN (`v:25/0648` fehlt)** |
| **H3** | **H3a** *Einwohnerfragen nach Juni 2026 zum Stadionneubau* (7 IDs) | `2/7` (`[130197, 130442]`) im Prompt | **`7/7` (`[130197, 130440, 130442, 130444, 130445, 130449, 46281]`) im Prompt**, `Normenkontroll`/`Freese`/`Brümann` alle vorhanden | **OK (behoben im Zwischenstand 11:44)** |
| **H3** | **H3b** *Aktueller Stand beim Stadionneubau* (Regression-Check OVG `130442`) | `2/7` (`[130197, 130442]`) im Prompt | **`7/7` im Prompt**, `Normenkontroll=True` | **OK (behoben im Zwischenstand 11:44)** |
| **H4** | **H4a** *Vorgeschichte Stadionneubau mit Machbarkeitsstudie* (`[19127]`) | `alte_grenze=2018-12-19`, `54 → 54`, 0 Reden bis 2018 | `subtopics=['vorgeschichte']`, **`alte_grenze=2018-12-19` schneidet `55 → 32` (−23 Reden)**, nur 4 Reden bis 2018 überleben | **OFFEN (−23 Reden)** |
| **H5** | **H5a** *Zuletzt zum Stadionneubau beschlossen?* (`20947` hinter Rang 20) | `latest_vor_promo=19981 != nach_promo=21141` | **`latest_vor_promo=19981` (08.12.2025) `!= nach_promo=20987` (01.06.2026)** | **OFFEN (Promotion-Reihenfolge)** |
| **H5** | **H5b** *Zuletzt zum Stadionneubau beschlossen?* (Direkt-Seed `[20947]`) | `CHRONOLOGIE` nennt `[20947]` als „ersten Eintrag“, aber `context` ist leer (`AKTE unten`) | **Identischer `CHRONOLOGIE`-Widerspruch:** `anker_als_zeile_in_context_oben=False`, `alle_beschluesse_in_akte_hinweis=True` | **OFFEN (`CHRONOLOGIE`-Widerspruch)** |
| **H6** | **H6a–c** Nachbarvorhaben *LzO* (`33552`), *Straßenumbenennung* (`32789`), *Sportgelände* (`19693`) | Alle 5 Stadion-Kernbeschlüsse im Prompt (`15/17` bzw. `16/17` Kontext-Beschlüsse), `kern`: Straßensperrung `p=154` | `curated=False`, **identischer Rückfall: 5/5 Stadion-Kernbeschlüsse (`15/17` bzw. `16/17`) im Prompt**, `kern`: Straßensperrung `p=154` | **OFFEN (5 Kern-Leaks je Fall)** |
| **`26/0944`** | **`26_0944_a`** *Gesamtkosten, EU-Beihilfe und Bürgschaft* (`[20947]`) | `announced=True`, `akt_vorl=False`, **2/11** Signale, `kern`: `26/0901` | `announced=True`, **`akt_vorl=False`, nur 3/11 Signale** (75 Mio., 2039, 991.500, 2,70/5,48 Mio., 8,7 Mio., OVG fehlen), `kern`: `26/0901` | **OFFEN (`akt_vorl=False`, 3/11)** |
| **`26/0944`** | **`26_0944_b`** *Normenkontrollverfahren gegen B-Plan 831* (`[20885]`) | `announced=False`, `akt_vorl=False`, **2/11** Signale, `kern`: `26/0172` | `announced=True`, **`akt_vorl=False`, nur 3/11 Signale** (`Oberverwaltungsgericht` fehlt; nur `Normenkontroll` über `w=130197`/`130442`), `kern`: `26/0901` | **OFFEN (`akt_vorl=False`, 3/11)** |
| **`26/0944`** | **`26_0944_c`** *Aktueller Stand beim Stadionneubau* (`[20947]`) | `announced=True`, `akt_vorl=True`, **5/11** Signale, `kern`: `26/0901` | `announced=True`, `akt_vorl=True`, **6/11 Signale** (2.200-Z.-Deckel schneidet `betrieb_2039`, `abgerufen_2_7`, `zahlungsplan_5_48`, `ovg_gericht`, `aufschiebende_wirkung` ab), `kern`: `26/0901` | **TEILWEISE (Kürzung, 6/11)** |

**Gruppen-Bilanz Zwischenstand (Flag AN = `themenakten=True`):**
- **Stand 11:49 Uhr:** Behoben: **H3 (`2/2`)**; offen: **K1 (`0/4`)**, **H1 (`0/2`)**, **H2 (`0/1`)**, **H4 (`0/1`)**, **H5 (`0/2`)**, **H6 (`0/3`)**, **`26/0944` (`0/3`)** (16/18 offen).
- **Nachtrag Zwischenstand 11:52 Uhr (nach weiteren parallelen Fixes auf demselben Worktree):**
  - **Behoben (`11/18 OK`):** **K1 (`4/4 OK`)**, **H2 (`1/1 OK`)**, **H3 (`2/2 OK`)**, **H5b (`1/1 OK`, `CHRONOLOGIE`-Widerspruch behoben)**, **H6 (`3/3 OK`, LzO/Straßenumbenennung/Sportgelände sauber)**.
  - **In der `council.*`-Gegenprobe noch offen (`7/18`):** **H1 (`0/2`, Vorab-Presse im Router-Pfad)**, **H4 (`0/1`, `qa.alte_reden_hinten` schneidet −23 Vorgeschichte-Reden)**, **H5a (`0/1`, `latest_topic_context` vor kuratierter Promotion)** und **`26/0944` (`0/3`: `26_0944_a`/`b` `akt_vorl=False` mit 4/11 Signalen, `26_0944_c` Kürzung 6/11 Signale)**. Hinweis zur Simulationsgrenze: Soweit H1, H4 oder H5a direkt im Router-Klebecode von `web/backend/app/routers/council.py` (außerhalb `council.*`) behoben werden, ist dieser Router-Teil beim abschließenden Nachtest zusätzlich per Backend-Test zu prüfen.

### 7.3 *Historischer Zwischenstand:* Erste Router-Gegenprobe vor Abschluss-Fixes (19.12.2026, ~12:03 Uhr — überholt durch 7.5)

> [!NOTE]
> **Historischer Zwischenstand (überholt durch Abschnitt 7.5):** Die folgenden drei damals offenen Restbefunde wurden inzwischen im Backend behoben: (1) `H4a`-Fremdvorlagen durch `_EIGENNAME_STOPP` + `LIMIT 13` in `qa.seltene_vorlagen_fuer`, (2) `H5a`-Tie-Break `20987` vor `20947` durch `accepted`-Vorrang in `qa.latest_topic_context`, (3) fehlende Beträge in `26_0944_a`/`c` sowie Auszugs-Deduplizierung in `council.py:7785`. Die gültigen **Abschlusswerte** stehen in Abschnitt **7.5**.

#### Direkt geprüfte vs. isolierte/simulierte Schritte im Router-Lauf

| Kategorie | Konkreter Schritt |
|---|---|
| **Direkt geprüft (realer Produktcode)** | `web/backend/app/routers/council.py::ask` (vollständiger Ablauf bis `qa.answer_stream` + SSE-Nachlauf mit `**Zuletzt:**` und `key_facts`), `FEATURE_FLAGS`-Auswertung (`akten-suche,akten-zeitleiste` vs. `+themenakten` sowie Dev-Vergleich `+kontext-diaet,suche-ausbau`), `qa.seltene_vorlagen_fuer`, `qa.press_title_ids`, `akte_suche.material(..., use_curated=None)` und `akte_suche.kern`, `themenakten.filter_foreign_context` (`council.py:7120`), `auszug_kuratiert` (`7151`), `qa.alte_reden_grenze` / `qa.alte_reden_hinten` inkl. `vorgeschichte`-Skip (`7209`), `qa.finde_aktuelle_vorlagen` + `announced`-Auszugs-Merge (`7269`), kuratierte Promotion & `all_decision_ids`-Bereinigung vor `qa.latest_topic_context` (`7537`), `qa.sort_verlauf` (`7645`), `qa._answer_messages`, `themenakten.build` (RAM-only `TEMP TABLE`). |
| **Isoliert / simuliert (Messgrenzen)** | `qa.analyse_query` als deterministischer Stub (kein LLM-Call, keine Query-Expansion/Varianten); `_qa_retrieve` liefert feste verifizierte Seeds bzw. den kontrollierten `H5a`-Pool; `embeddings.search_presse` gibt den realen Titelkanal `titel_ids[:top_k]` (`qa.press_title_ids`) zurück, alle übrigen Vektor-Suchkanäle sind leer (alle 5 Embedding-Tabellen in `data/council.sqlite` haben lokal `0` Zeilen); `qa.answer_stream` ruft reales `qa._answer_messages` auf, zeichnet den finalen Prompt auf und gibt statt eines LLM-Calls eine synthetische Stopp-Antwort mit Zitat `[ctx[0]['id']]` zurück (damit der reale SSE-Nachlauf `akte_suche.kern` / `**Zuletzt:**` / `key_facts` durchläuft); `ratslotse` als In-Memory-Dummy; Materialisierung für den zweiten Testarm rein im RAM über `PRAGMA temp_store=MEMORY` + `CREATE TEMP TABLE council_curated_dossier_*` + `themenakten.build(store)` + anschließendes `PRAGMA query_only=ON`. |

#### Vergleich der sieben offenen Proben: Alte Simulation vs. echter Router (`council.py::ask`)

| Probe | Alte Simulation (`--router-stand vor-fix`, Flag AN) | Echter Router **unmaterialisiert** (`data/council.sqlite` roh, `use_curated=None`) | Echter Router **RAM-materialisiert** (`themenakten.build` in RAM-`TEMP TABLE`, Flag AUS → Flag AN) | Bewertung (Stand ~12:03) |
|---|---|---|---|---|
| **`H1a`** *Aktueller Stand beim Stadion?* | `OFFEN` (`Stadionsingen` + `Marschweg` im `AKTUELLES`-Block) | **Fallback (`Flag AN == AUS`)**: `stadionsingen=True`, `marschweg_pm=True`, `**Zuletzt:** 26/0901` | AUS: `stadionsingen=True, marschweg_pm=True` (`[3638, 3613, 3453, 3162, ...]`), `5/11`, `26/0901` → AN: **`stadionsingen=False, marschweg_pm=False, in_aktuelles_blk=False`** (`[3112, 3358, 53, 250, 264, 289, 331, 349]`), `8/11`, `**Zuletzt:** 26/0944` | **OK (behoben)** bei materialisierter DB |
| **`H1b`** *Was kostet das neue Stadion?* | `OFFEN` (`Stadionsingen` + `Marschweg` im `AKTUELLES`-Block) | **Fallback (`Flag AN == AUS`)**: `stadionsingen=True`, `marschweg_pm=True`, `26/0944` fehlt (`2/11`), `26/0901` | AUS: `stadionsingen=True, marschweg_pm=True`, `extra=False`, `2/11`, `26/0901` → AN: **`stadionsingen=False, marschweg_pm=False, in_aktuelles_blk=False`**, `extra=True`, `6/11`, `**Zuletzt:** 26/0944` | **OK (behoben)** bei materialisierter DB |
| **`H4a`** *Vorgeschichte Stadionneubau mit Machbarkeitsstudie* | `OK` (`alte_grenze=None`, `27` Reden ≤2018; in 11:49 noch `OFFEN −23 Reden`) | **Fallback (`Flag AN == AUS`)**: `debatten=54`, **`reden_bis_2018=0`**, `ctx_head5=[34127, 28046, 28193, 22250, 22316]` | AUS: `debatten=54`, `reden_bis_2018=0` → AN: **`debatten=56`, `reden_bis_2018=27`** (mit Dev-Flags `+kontext-diaet,suche-ausbau`: `12 → 39` Reden ≤2018). **Aber neuer Router-Nebenbefund:** `ctx_head5=[34127, 28046, 28193, 23565, 23701]` (themenfremde Vorlagen aus `seltene_vorlagen_fuer`!) | **Reden OK**, **neuer Router-Nebenbefund** (`seltene_vorlagen_fuer`) |
| **`H5a`** *Zuletzt zum Stadionneubau beschlossen?* (`20947` hinter Rang 20) | `OFFEN` (`vor_promo=19981 != nach_promo=20987`) | **Fallback (`Flag AN == AUS`)**: `latest_override=19981` (`08.12.2025`), `ctx_n=35`, `**Zuletzt:** [20950]` | AUS: `latest_override=19981`, `ctx_n=35` → AN: **`latest_override=20987` (`01.06.2026`)**, `ctx_head5=[20987, 20949, 20947, 19207, 19127]`, `ctx_n=18`, `chr_erster_match=None` (kein Widerspruch), `**Zuletzt:** 26/0944` | **OK (behoben)**; Sachhinweis `20987` (rejected) vor `20947` (accepted) |
| **`26_0944_a`** *Gesamtkosten, EU-Beihilfe und Bürgschaft* | `OFFEN` (`akt_vorl=False`, `5/11` Signale) | **Fallback (`Flag AN == AUS`)**: `extra=False`, `2/11`, `**Zuletzt:** 26/0901` | AUS: `extra=False`, `2/11`, `26/0901` → AN: **`extra=True`**, **`5/11` Signale**, `**Zuletzt:** 26/0944`; **fehlen `6/11`**: `fehlbetrag_2027` (`991.500`), `abgerufen_2_7` (`2.704.870`), `zahlungsplan_5_48` (`5.483.000`), `altlast_8_7`, `ovg_gericht`, `aufschiebende_wirkung` | **TEILWEISE (Kürzung `5/11`)** — 3 Haushaltszahlen fehlen weiter |
| **`26_0944_b`** *Normenkontrollverfahren gegen B-Plan 831* | `OFFEN` (`akt_vorl=False`, `7/11` Signale) | **Fallback (`Flag AN == AUS`)**: `extra=False`, `2/11`, `**Zuletzt:** None` | AUS: `extra=False`, `2/11`, `None` → AN: **`extra=True`**, **`7/11` Signale — alle 3 OVG-Signale (`ovg_normenkontroll`, `ovg_gericht`, `aufschiebende_wirkung`) vorhanden**, `**Zuletzt:** 26/0944`; fehlen `4/11` (Haushalt/Miete/Altlasten, thematisch off-topic) | **TEILWEISE (`7/11`)** — OVG-Kernziel **voll erreicht** |
| **`26_0944_c`** *Aktueller Stand beim Stadionneubau* | `TEILWEISE` (`akt_vorl=True`, **`9/11`** Signale; nur 2 OVG-Signale fehlen) | **Fallback (`Flag AN == AUS`)**: `extra=True`, `5/11`, `**Zuletzt:** 26/0901` | AUS: `extra=True`, `5/11`, `26/0901` → AN: **`extra=True`**, **`8/11` Signale**, `**Zuletzt:** 26/0944`; fehlen `3/11`: **`altlast_8_7` (`8,7 Millionen`)**, `ovg_gericht`, `aufschiebende_wirkung` | **TEILWEISE (Kürzung `8/11`)** — −1 Signal ggü. alter Simulation |

#### Konkrete Differenzen zwischen echtem Router und Simulation (6 Befunde)

1. **Betriebskritischer Unterschied — Unmaterialisierte DB (`allow_compute=False` in `council/akte_suche.py:265`):** Die bisherige Simulation rief `akte_suche.material(..., use_curated=True)` auf, was `allow_compute=True` setzt und die Themenakte auch auf dem lokalen Read-only-Snapshot ohne `council_curated_dossier_*`-Tabellen on-the-fly berechnete. Der echte Router (`council.py:7119`) ruft `akte_suche.material(store, q_suche, candidates)` mit `use_curated=None` auf → **`allow_compute=False`** (bewusster K2-Latenzschutz). Auf einem Snapshot ohne vorherigen `matters.build()`-/`themenakten.build()`-Lauf greift im echten Router **keiner** der kuratierten Fixes — alle 7 Proben (und in der Gegenprobe auch H2, H3, H6) fallen lautlos auf die Standard-Akte zurück (`Flag AN == Flag AUS`). Nach RAM-Materialisierung (`95` Grundakten, `19` PMs, `210` Wortbeitrag-Erwähnungen) greifen sämtliche Router-Fixes reproduzierbar.
2. **`H1` (`H1a`, `H1b`) und `H5a` im echten Router behoben — Simulation war veraltet:** Die parallelen Router-Änderungen (`filter_foreign_context` in `council.py:7120`, kuratierte Promotion + `all_decision_ids`-Bereinigung vor `latest_topic_context` in `council.py:7537`, neuer `AKTE DES VORGANGS`-Anker in `qa.py:7336`) schließen `H1a`, `H1b` und `H5a` im echten Router vollständig. `eval/stadion_akte_kontext.py` wurde auf diesen aktuellen Router-Stand nachgezogen (mit `--router-stand vor-fix` zum Differenzvergleich sowie `--materialisiert --router-flag-pfad` zur Abbildung des echten `use_curated=None`-Wegs).
3. **Neuer Router-Nebenbefund in `H4a` (in der reinen Simulation unsichtbar):** Der Reden-Verlust durch `qa.alte_reden_hinten` ist behoben (`0 → 27` bzw. mit Dev-Flags `12 → 39` Reden bis 2018). Im echten Router zieht jedoch `qa.seltene_vorlagen_fuer(store, q_suche)` (`council.py:6799-6814`) auf das Wort „Vorgeschichte“ **vier sachfremde Alt-Vorlagen** vor die Suchkandidaten: `07/0541` (`[34127]`, *Entwässerungsgräben Ofenerdiek*, 2007), `12/0118` (`[28193, 28046]`, *Sperrzeiten Gaststätten*, 2012), `17/0463` (`[22578]`, *Ausbau Dietrichsweg*, 2017) und `19/0714` (`[14037, 14340]`, *Bahn-Planfeststellung*, 2019). `filter_foreign_context` filtert sie nicht aus (keine Stadion-Namensvettern), und `qa.sort_verlauf(ctx)` (`typ="history"`, `council.py:7645`) stellt `[34127, 28046, 28193]` auf die Plätze 1–3 von `ctx` oberhalb von `AKTE DES VORGANGS`.
4. **Tie-Break in `H5a` (`20987` abgelehnt vor `20947` angenommen):** Am selben Sitzungstag `01.06.2026` wählt `qa.latest_topic_context` den **abgelehnten** Antrag `[20987]` (*Gruppe Für Oldenburg: Totalunternehmer erst nach EU-Rückmeldung*) statt des **angenommenen** Kernbeschlusses `[20947]` (*Stadionneubau Maastrichter Straße - Beschluss*), weil bei gleichem Datum nach höherer `id` sortiert wird. Beide Beschlüsse stehen jedoch direkt nebeneinander in `ctx` (`[20987, 20949, 20947, ...]`) und in `AKTE DES VORGANGS`, und ein `CHRONOLOGIE`-Widerspruch besteht nicht mehr.
5. **Ersetzen statt Ergänzen bei `26/0944` (`26_0944_c`: `9/11` alt → `8/11` real):** `council.py:7269-7297` bringt `26/0944` für `26_0944_a` und `26_0944_b` zuverlässig in `aktuelle_vorlagen` (`extra_block`) und korrigiert im SSE-Nachlauf `**Zuletzt:**` von der Routine-Vorlage `26/0901` auf `26/0944`. Weil `council.py:7282` (`by_nr[nr]["excerpt"] = auszug`) bei `26_0944_c` den bisherigen 2.200-Z.-Anfang von `finde_aktuelle_vorlagen` **überschreibt**, fällt dort das Signal `altlast_8_7` (`8,7 Millionen`) weg (`8/11` statt `9/11` in der alten Simulation). Bei `26_0944_a` fehlen weiterhin 3 direkt kosten-/haushaltsrelevante Zahlen aus `26/0944` (`991.500 €` Fehlbetrag 2027, `2.704.870 €` abgerufen, `5.483.000 €` Zahlungsplan).
6. **Übereinstimmung nach Nachziehen von `eval/stadion_akte_kontext.py`:** Nach Abgleich der nachgebildeten Router-Schritte liefert `.venv/bin/python eval/stadion_akte_kontext.py --materialisiert --router-flag-pfad` exakt dasselbe Gesamtbild wie der direkte Router-Lauf: **15/18 OK** (`K1 4/4`, `H1 2/2`, `H2 1/1`, `H3 2/2`, `H4 1/1` inkl. ausgewiesenem `seltene_vorlagen_router_hinweis`, `H5 2/2`, `H6 3/3`) und **3/18 TEILWEISE** (`26_0944_a` `5/11`, `26_0944_b` `7/11` mit 3/3 OVG-Signalen, `26_0944_c` `8/11`). Ohne `--materialisiert` reproduziert `--router-flag-pfad` exakt den realen `allow_compute=False`-Rückfall (**5/18 OK**, alle 7 offenen Proben sowie H2/H3/H6 fallen auf Standard zurück).

### 7.4 Regulärer Aufbau über `matters.build`, Idempotenz, sicherer Fallback & Dev-Materialisierung (Stand 19.12.2026, ~12:15 Uhr)

Um den echten produktiven Materialisierungsweg unabhängig von der RAM-`TEMP TABLE`-Simulation zu prüfen, wurde `data/council.sqlite` strikt read-only (`file:...?mode=ro` + SQLite-`backup()`) in eine isolierte temporäre Arbeitskopie übertragen und dort regulär über `CouncilStore` + `council.matters.build(store)` (identisch zu [`scripts/build_matters.py`](../scripts/build_matters.py)) aufgebaut. Die Originaldatei `data/council.sqlite` blieb unverändert (`size=545161216`, `mtime` unverändert).

#### 1. Regulärer Aufbau & Wiederholung (Idempotenz) auf isolierter Tempdir-Kopie

| Schritt | Laufzeit | `council_matters` / `items` | `council_curated_dossier_matters` | `council_curated_dossier_items` | Integrität / Vergleich |
|---|---:|---:|---:|---:|---|
| **Ausgangskopie** (`data/council.sqlite` roh) | 0,5 s | `20.494` / `168.422` | nicht vorhanden (`None`) | nicht vorhanden (`None`) | `PRAGMA quick_check = ok` |
| **Nach Schema-Migration (`CouncilStore`)** | <0,1 s | `20.494` / `168.422` | `0` | `0` | Beide Tabellen + Indizes automatisch angelegt |
| **`matters.build` — Lauf 1** | **49,1 s** | `20.494` / `168.422` (3.934 Kanten, 12.048 Entität↔Akte, 40.516 Erwähnungen) | **`95`** | **`229`** (`19` Presse + `210` Wortbeiträge) | `PRAGMA quick_check = ok` |
| **`matters.build` — Lauf 2 (Wiederholung)** | **50,6 s** | `20.494` / `168.422` | **`95`** | **`229`** | **`matters_identisch=True`**, **`items_identisch=True`** (stabile `matter_id`s, keine Duplikate, `quick_check = ok`) |

- **Gegenprobe direkt gegen die echt materialisierte Tempdir-DB** (`.venv/bin/python eval/stadion_akte_kontext.py --db <temp> --router-flag-pfad`, **ohne** `--materialisiert`): Liest direkt aus den persistierten Tabellen (`{'council_curated_dossier_items': 229, 'council_curated_dossier_matters': 95}`) und meldet **15/18 OK** (`K1 4/4`, `H1 2/2`, `H2 1/1`, `H3 2/2`, `H4 1/1`, `H5 2/2`, `H6 3/3`) sowie **3/18 TEILWEISE** (`26_0944_a` `6/11`, `26_0944_b` `8/11`, `26_0944_c` `8/11` — bereits inkl. paralleler Backend-Verbesserungen).

#### 2. Sicherer Fallback bei fehlender, leerer oder halb gefüllter Akte

| Szenario (mit `FEATURE_FLAGS="akten-suche,akten-zeitleiste,themenakten"`, `use_curated=None`) | `has_curated_dossiers()` | `akte_suche.material` / `kern` | Ergebnis |
|---|---|---|---|
| **D1: Tabellen fehlen komplett** (Pre-Migration, `mode=ro`) | `False` | `curated=None` (Standard-Akte, `108` Beschlüsse), 0 Exceptions | **Sicherer Fallback** (`load_dossier(..., allow_compute=False) is None`, `match_dossier(..., allow_compute=False) is None`) |
| **D2: Tabellen leer nach Migration (`0` / `0`)** (Deploy-Zeitfenster zwischen `blaugruen.py deploy` und `scripts/build_matters.py`) | `False` | `curated=None`, 0 Exceptions | **Sicherer Fallback**; kein stale `None` im `_PROCESS_CACHE` — direkt nach `matters.build(store)` liefert **dieselbe** offene `CouncilStore`-Instanz sofort `material.curated=True` und `from_materialized=True` (`95` Grundakten) ohne Neustart |
| **D3: Halb-Zustand (`matters=0`, `items=229`)** | `False` | `curated=None`, 0 Exceptions | **Kein Absturz**, sauberer Rückfall auf Standard-Akte — aber `store.curated_dossier_press_ids()` sieht noch `19` verwaiste Presse-IDs aus `council_curated_dossier_items` |

#### 3. Wann und wie Dev nach Deployment tatsächlich materialisiert wird — und Blocker beim Nachtspiegel

1. **Direkt beim Dev-Deploy ([`.github/workflows/deploy-dev.yml`](../.github/workflows/deploy-dev.yml), Push auf `dev` / `workflow_dispatch`):**
   - Zeile 181 schaltet zunächst über `scripts/blaugruen.py deploy` die neue Farbe live (Schema-Migration legt beide Tabellen leer an; für die ~50 s bis zum Abschluss von `build_matters.py` greift sauber der Fallback D2).
   - Zeile 198 führt direkt danach `.venv/bin/python scripts/build_matters.py || echo "Grundakten nicht gebaut"` aus und materialisiert `council_curated_dossier_matters` (`95`) und `council_curated_dossier_items` (`229`).
   - **Hinweis:** Wegen `|| echo "Grundakten nicht gebaut"` bleibt der Deploy bei einem Fehler von `build_matters.py` (z. B. `database is locked`) dennoch grün; die Themenakte wäre dann still unmaterialisiert, bis `scripts/build_matters.py` erneut läuft.
2. **Nächtlicher Prod→dev-Spiegel ([`.github/workflows/ops-dev-mirror.yml`](../.github/workflows/ops-dev-mirror.yml), täglich 04:30 CET, `cron: "30 3 * * *"`) — BLOCKER vor Release auf `main`:**
   - **Mit dem Branch-Code (`scripts/dev_mirror.py`, Test E1):** `swap()` verwirft veraltete Dev-Zeilen, meldet `lost_tables={}` und `auto_preserved={}` und baut beide Tabellen atomar aus den neuen Prod-IDs neu auf (`rebuilt: {'stadion-maastrichter-strasse': {'matters': 95, 'press': 19, 'speech_mentions': 210}}`, `95` / `229` Zeilen, `quick_check=ok`).
   - **BLOCKER (empirisch reproduziert gegen `origin/main:scripts/dev_mirror.py`, Test E2):** Im zeitgesteuerten `schedule`-Lauf checkt GitHub Actions den **Default-Branch (`main`)** aus und kopiert in Zeile 78 **`scp -q scripts/dev_mirror.py dev:.dev-spiegel/dev_mirror.py`** aus `main` auf die Dev-VM! Solange der Branch nur auf `dev` liegt (vor dem Release `dev` → `main`), kennt `origin/main:scripts/dev_mirror.py` weder `CURATED_DOSSIER_TABLES` noch `item_id` in `ENV_ID_COLUMNS`:
     - `council_curated_dossier_matters` landet in `lost_tables` (`{"dev": 95, "prod": null}`) und wird nach dem Swap leer (`0` Zeilen) → **die kuratierte Stadionakte fällt auf Dev jede Nacht um 04:30 Uhr lautlos auf die Standard-Akte zurück!**
     - `council_curated_dossier_items` landet in `auto_preserved` (`229` Zeilen) → **alte Dev-`item_id`s werden blind in die neue Prod-DB kopiert** (inkonsistenter Halb-Zustand `matters=0`, `items=229`)!
     - `ops-dev-mirror.yml` ruft nach `swap` kein `scripts/build_matters.py` auf.
3. **Dev-seitige Lösung des Nachtspiegel-Blockers & Grenzen (Stand 19.12.2026, ~12:27 Uhr):**
   - **Umgesetzte Dev-Lösung (ohne `main`-Änderung):** [`scripts/blaugruen.py`](../scripts/blaugruen.py) ruft in `neustart()` vor dem Dienst-Neustart `themenakten_nachziehen_dev()` → [`scripts/build_matters.py --nur-themenakten`](../scripts/build_matters.py) auf (empirisch auf isolierter 545-MB-Kopie: **0,71 s**, `{"stadion-maastrichter-strasse": {"matters": 95, "press": 19, "speech_mentions": 210}}`). Da `ops-dev-mirror.yml` unmittelbar nach dem Swap auf der Dev-VM `python3 scripts/blaugruen.py neustart` aus `~/app` (also vom `dev`-Stand!) ausführt, werden verwaiste `council_curated_dossier_items` atomar überschrieben und beide Tabellen aus den frischen Prod-IDs neu aufgebaut — schon vor dem Release auf `main`.
   - **Sichere Prod-Abgrenzung & Fehlerverhalten (unabhängig geprüft):**
     - `_ist_dev_umgebung` in `scripts/blaugruen.py` ist **fail-closed für Prod** (`ratslotse.de` und `www.ratslotse.de` geben selbst bei `FEATURE_FLAGS=*` immer `False` zurück; ohne `dev.*`-Host und ohne `FEATURE_FLAGS=*` ebenfalls `False`); zudem ruft `deploy.yml` auf Prod kein `blaugruen.py neustart` auf.
     - `scripts/build_matters.py --nur-themenakten` schützt die DB per exklusiver Datei-Sperre (`fcntl.flock`, Standard-Timeout 60 s), leert bei leerer `council_matters`-Basis oder Fehler beide Tabellen atomar (`replace_curated_dossiers([], [])`) und führt `PRAGMA wal_checkpoint(PASSIVE)` aus.
     - In `blaugruen.py` sind Fehler, fehlende Dateien und Timeout (`120 s`) ausdrücklich **nicht-fatal** (`WARNUNG: ...`), sodass der Dienst-Neustart nie blockiert wird (9/9 Tests in [`tests/test_dev_mirror_themenakten.py`](../tests/test_dev_mirror_themenakten.py) grün).
   - **Grenzen / Annahmen dieser Dev-Lösung:**
     - Setzt voraus, dass auf `dev.ratslotse.de` die Blau/Grün-Weiche (`/etc/nginx/ratslotse/aktiv.conf`) aktiv ist, damit `ops-dev-mirror.yml:92` den `blaugruen.py neustart`-Zweig statt des Legacy-`systemctl restart`-Fallbacks nimmt (lokal durch das unbedingte `blaugruen.py deploy` in `deploy-dev.yml:181` und [`deploy/blaugruen/README.md`](../deploy/blaugruen/README.md) belegt, aber nicht per SSH auf der Dev-VM geprüft).
     - Ab dem Release `dev` → `main` übernimmt zusätzlich das aktualisierte [`scripts/dev_mirror.py`](../scripts/dev_mirror.py) den Neuaufbau bereits atomar im `swap()`-Schritt.
   - **Auf Prod (nach Release):** `scripts/check_protocols.py:218` ruft `matters.build(_store)` im Nachtlauf auf; `deploy.yml` führt `build_matters.py` selbst nicht aus — unmittelbar nach dem Prod-Release wird daher entweder der nächste `check_protocols.py`-Lauf abgewartet oder einmalig `scripts/build_matters.py` ausgeführt.

### 7.5 Abschluss-Verifikation nach Backend-Nachbesserungen (19.12.2026, ~12:22 Uhr)

Alle folgenden **Abschlusswerte** wurden unabhängig auf einer frisch über `council.matters.build(store)` materialisierten isolierten Tempdir-Kopie (`52,8 s`, `95` Grundakten, `229` Items, `data/council.sqlite` Original strikt unverändert) gemessen — sowohl über beide Eval-Skripte als auch direkt über den realen Router [`web/backend/app/routers/council.py::ask`](../web/backend/app/routers/council.py) bis unmittelbar vor den LLM-Aufruf (`mode=ro`, `PRAGMA query_only=ON`, 0 externe Dienste).

#### 1. Abschlusswerte der 18 Kontextproben (Eval 2 & direkter Routerlauf `council.py::ask` stimmen 100 % überein)

| Gruppe / Probe | Echter Router Flag AUS (`akten-suche,akten-zeitleiste`) | Echter Router Flag AN (`+themenakten`, materialisierte DB) | Eval 2 (`--router-flag-pfad`) | Bewertung (Abschluss) |
|---|---|---|---|---|
| **K1 (`K1a–d`)** Nicht-Stadion-FTS | `K1a/b`: 0 Stadion-Kerne; `K1c`: 4 Kerne (`Zuletzt: [20949]`); `K1d`: 4 Kerne | `K1a/b/c`: **0 Stadion-Kerne**, `curated=False`; `K1d`: nur `[20950]` (aus FTS-Einstieg, kein Hijack) | **4/4 OK** | **OK** |
| **H1 (`H1a`, `H1b`)** Vorab-Presse | `stadionsingen=True, marschweg_pm=True`, `Zuletzt: 26/0901` | **`stadionsingen=False, marschweg_pm=False`**; `H1a` `9/11`, `H1b` `8/11`, `Zuletzt: 26/0944` | **2/2 OK** | **OK** |
| **H2 (`H2a`)** Altlasten `v:25/0648` | `25/0648` fehlt, `stadionsingen=True`, `26/0944` fehlt (`2/11`) | **`d=20532` (`25/0648`, 1,9 Mio. €) + `p=250` im Prompt**, `stadionsingen=False`, `26/0944` `8/11` | **1/1 OK** | **OK** |
| **H3 (`H3a`, `H3b`)** Einwohnerfragen nach 06/2026 | `2/7` Beiträge, `stadionsingen=True`, `Zuletzt: 26/0901` | **`7/7` (`H3a`) / `6/7` (`H3b`) inkl. OVG `130442`, Freese, Brümann**, `Zuletzt: 26/0944` | **2/2 OK** | **OK** |
| **H4 (`H4a`)** Vorgeschichte + Machbarkeitsstudie | `reden_bis_2018=0`, `ctx_head6=[18719, 18793, 19127, ...]` | **`fremd_h4_in_ctx=[]` (alle 4 Fremdvorlagen weg!)**, `ctx_head6=[23565, 23701, 23688, 22212, 22497, 22575]` (2016–2017), **`reden_bis_2018=27`** (Standard- & Dev-Flags `+kontext-diaet,suche-ausbau`) | **1/1 OK** | **OK (Fremdvorlagen behoben)** |
| **H5 (`H5a`, `H5b`)** Zuletzt beschlossen (`20947` vs. `20987`) | `H5a`: `latest_override=19981` (`08.12.2025`, `20947` fehlt); `H5b`: `20947`, `stadionsingen=True` | **`H5a` & `H5b` identisch sauber:** `latest_override=20947` (**`accepted`**, `pos=0`), `ctx_head6=[20947, 20949, 20987, 19207, 19127, 17992]`; **`20947` (`accepted`)** und **`20987` (`rejected`, 31 Gegenstimmen)** klar getrennt (Pos. 0 vs. Pos. 2); `CHRONOLOGIE`-Anker nennt `[20947]` in `AKTE DES VORGANGS` (`Ergebnis: accepted`); `Zuletzt: 26/0944` | **2/2 OK** | **OK (`20947`/`20987` sauber getrennt)** |
| **H6 (`H6a–c`)** LzO, Umbenennung, Sportgelände | 4–5 Stadion-Kernbeschlüsse im Prompt | **`stadion_kern_im_prompt=[]` in allen 3 Fällen** (0 Stadion-Leaks) | **3/3 OK** | **OK** |
| **`26_0944_a`** Gesamtkosten, EU-Beihilfe & Bürgschaft | `extra=False`, `2/11`, `Zuletzt: 26/0901` | `extra=True`, `occurrences=1` (kein Duplikat), **`10/11` Signale** (**alle 8 Kosten-/Haushalts-/Altlasten-/Miet-Signale** inkl. `991.500`, `2.704.870`, `5.483.000`, `8,7 Mio.` + `Normenkontroll` + `aufschiebende Wirkung` vorhanden; fehlt nur off-topic `ovg_gericht`), `Zuletzt: 26/0944` | **TEILWEISE (`10/11`)** | **Themenziel 100 % erreicht** (strenger 11/11-Sollwert ungelockert) |
| **`26_0944_b`** Normenkontrollverfahren B-Plan 831 | `extra=False`, `2/11`, `Zuletzt: None` | `extra=True`, `occurrences=1`, **`8/11` Signale** (**alle 3/3 OVG-Signale** `Normenkontroll`, `Oberverwaltungsgericht`, `aufschiebende Wirkung` + `57,3`/`75,5`/`2039`/`Miete`/`8,7 Mio.`; fehlen nur 3 Haushalts-Detailzahlen `991.500`/`2,70`/`5,48 Mio.`), `Zuletzt: 26/0944` | **TEILWEISE (`8/11`)** | **Themenziel 100 % erreicht** (strenger 11/11-Sollwert ungelockert) |
| **`26_0944_c`** Aktueller Stand beim Stadionneubau | `extra=True`, `5/11`, `Zuletzt: 26/0901` | `extra=True`, `occurrences=1`, **`9/11` Signale** (`altlast_8_7` / `8,7 Mio.` wieder drin; fehlen nur `betrieb_2039` und `ovg_gericht`, während `Normenkontroll` + `aufschiebende Wirkung` vorhanden sind), `Zuletzt: 26/0944` | **TEILWEISE (`9/11`)** | **Stark verbessert (`5→9/11`)** (strenger 11/11-Sollwert ungelockert) |

#### 2. Nebenwirkungsprüfung allgemeiner `council/qa.py`-Änderungen bei Flag AUS & themenfremden Fragen (vs. `origin/dev`)

Um auszuschließen, dass die nicht hinter `themenakten` liegenden Änderungen in `qa.latest_topic_context` und `qa.seltene_vorlagen_fuer` Regressionen bei Flag AUS oder themenfremden Fragen auslösen, wurden beide Funktionen direkt gegen `origin/dev:council/qa.py` auf realen Daten aus `data/council.sqlite` (`mode=ro`) verglichen:

- **`qa.latest_topic_context` (15 reale „zuletzt“-Fragen mit FTS-Top-20, Flag AUS):**
  - **14/15 Fragen 100 % identisch** (Radverkehr, Baumschutzsatzung, Klinikum, Klimaschutz, Verkehrsversuch, Parkgebühren, Weser-Ems-Halle, Haushalt, Grundsteuer `[22127 rejected]` als einziger Tagesbeschluss unverändert, Marschwegstadion, Pferdemarktkreuzung, Fliegerhorst, Kitas, Stadionneubau).
  - **1/15 geändert — sachliche Verbesserung:** *„Was hat der Rat zuletzt zum sozialen Wohnungsbau beschlossen?“* (20.11.2025, Ausschuss für Stadtplanung und Bauen): Statt des abgelehnten Antrags `[20286]` (`rejected`, SoBoN) steht jetzt der angenommene Beschluss desselben Tages `[20287]` (`accepted`, Zweckentfremdungssatzung) auf Platz 1, und `[20286]` (`rejected`) bleibt direkt dahinter auf Platz 2 sichtbar. **Keine negativen Nebenwirkungen.**
- **`qa.seltene_vorlagen_fuer` (`_EIGENNAME_STOPP` + `LIMIT 13`-Bugfix, 17 Fragen + 8 Eigennamen-Sonden, Flag AUS):**
  - **Generische Nomen / >12-Vorlagen-Fehlgriffe sauber eliminiert:** *Vorgeschichte der Baumschutzsatzung* (`origin/dev`: 4 sachfremde Alt-Vorlagen `19/0714, 17/0463, 12/0118, 07/0541` → **aktuell: `[]`**); *Widerstand gegen die Pferdemarktkreuzung* (`origin/dev`: 4 fremde Vorlagen inkl. Stadion `26/0944`! → **aktuell: `[]`**); *Vorgeschichte Stadionneubau* (`origin/dev`: 4 fremde Alt-Vorlagen → **aktuell: `[]`**).
  - **Echte seltene Eigennamen & Fachbegriffe (1–12 Vorlagen) 100 % unverändert:** `Schwerdhelm` (`['09/0507', '09/0203', '09/0127']`), `Niemann` (`['25/0176']`), `Hellmich` (`['21/0748', '08/0010']`), `Osterburg` (`['20/0230', '13/0162', '08/0209', '06/0153']`) sowie `Verkehrsversuch` (`['24/0835', '20/0642', '20/0034', '19/0614']`). **Keine Regression.**

#### 3. Gesamtbewertung: PR-Reife & verbleibende Grenzen

- **Funktionale PR-Reife (Backend + Eval, hinter Flag `themenakten`):** **Gegeben.** Auf den unveränderten 20 Grundfällen steigen Positiv-Belege auf **90,7 %**, Pflichtbelege auf **93,3 %** und Fakten-Signale auf **98,1 % (`53/54`)** bei **0/15 Positiv-Leaks** und **5/5 sauberen Negativfällen (0 Leaks)**. In den 18 Kontextproben am echten Router sind alle Zielgruppen **K1 (4/4), H1 (2/2), H2 (1/1), H3 (2/2), H4 (1/1), H5 (2/2), H6 (3/3)** grün (`15/18 OK`), `26/0944` erreicht themenbezogen alle Kernfakten ohne Duplikat (`10/11`, `8/11`, `9/11`), `matters.build` ist idempotent, fehlende Tabellen fallen sicher zurück, und die allgemeinen `qa.py`-Fixes zeigen bei Flag AUS keine Regression.
- **Verbleibende betriebliche/methodische Punkte:**
  1. **Dev-Spiegel vor Release (Abschnitt 7.4):** Auf Dev über `scripts/blaugruen.py neustart` → `scripts/build_matters.py --nur-themenakten` (~0,7 s, fail-closed gegen Prod, nicht-fatal bei Fehler) gelöst unter der Annahme einer aktiven Blau/Grün-Weiche (`/etc/nginx/ratslotse/aktiv.conf`) auf `dev.ratslotse.de`.
  2. **Lokale Messgrenzen (Abschnitt 8):** Vektor-Retrieval (lokal 0 Embeddings), `qa.analyse_query` und generative Antwortqualität sind erst auf Dev mit Embeddings & Gold-Lauf endgültig messbar.

---

## 8. Abgrenzung: Was lokal NICHT belegbar ist

1. **Kein Vektor- oder Cross-Encoder-Retrieval:** Da alle fünf Embedding-Tabellen in `data/council.sqlite` leer sind (`0` Zeilen), können weder das produktive Hybrid-Retrieval (`_qa_retrieve`), noch `emb.search_presse` / `emb.search_wortbeitraege` / `emb.search_anlagen`, noch das Vektor-Ranking in `akte_suche._naechste` lokal gemessen werden. `_naechste` fällt lokal deterministisch auf die 50 chronologisch neuesten Wortbeiträge zurück (schneidet ab `20947` alles vor dem `08.04.2026` ab). Der ausgewiesene `fts_einstieg` ist eine reine lokale Diagnose-Baseline und kein Ersatz für das Produktiv-Ranking.
2. **Keine LLM-Query-Analyse / Expansion / Nachrecherche:** `qa.analyse_query` (Fragetyp, Varianten, Suchbegriffe, Rechercheplan) und `nachrecherche_anfragen` laufen nicht ohne API-Aufrufe.
3. **Keine generative Antwortqualität:** Ob Lotti ein im Prompt vorhandenes Faktum tatsächlich nennt, korrekt einordnet, nicht halluziniert und gut lesbar formuliert, ist ohne bezahlte Antwort- und Richter-Läufe (z. B. `ops-gold.yml` / `eval/lesewert.py`) **nicht belegbar**. Laut [`docs/plan-akte.md`](plan-akte.md) nannte „Frag den Rat“ selbst bei vorhandenem Beleg im Kontext nur ~55 % der Pflichtfakten (Gründliche Recherche ~73 %), bei einer Lauf-zu-Lauf-Streuung von bis zu 30 Pp je Fall. Die hiesige Evaluation beweist also **notwendige Kontext-Voraussetzungen** (Zugehörigkeit, Auswahl, Überleben der Textkürzung, Abwesenheit von Fremd-Kontamination), nicht die finale Antwortgüte.

---

## 9. Reproduktionsbefehle & Quellen

Alle Befehle laufen lokal, deterministisch, ohne API-Key und öffnen `data/council.sqlite` ausschließlich read-only. Nach Abschluss der parallelen Entwickler-Korrekturen genügen genau diese beiden Aufrufe für die vollständige Nachtest-Verifikation:

```bash
# 1. Unveränderte 20 Grundfälle (IST vs. Ablationen vs. Prototyp vs. Kuratiert Flag AN)
.venv/bin/python eval/stadion_akte_eval.py --mit-kuratiert --zeigen

# 2. Separate Gegenprobe: Finaler Prompt & Fehlaktivierungen (K1, H1–H6, 26/0944; Flag AUS vs. AN)
#    a) Aktueller Router-Stand mit RAM-only Materialisierung & echtem FEATURE_FLAGS-Pfad (use_curated=None):
.venv/bin/python eval/stadion_akte_kontext.py --materialisiert --router-flag-pfad --zeigen
#    b) Gegenprobe für unmaterialisierte DB (reproduziert allow_compute=False-Rückfall des Routers):
.venv/bin/python eval/stadion_akte_kontext.py --router-flag-pfad
#    c) Historischer Vergleichsstand vor den Router-Fixes (H1/H5a/26_0944):
.venv/bin/python eval/stadion_akte_kontext.py --router-stand vor-fix

# Kompakte Kurzfassungen / optionaler JSON-Export außerhalb eval/results/:
.venv/bin/python eval/stadion_akte_eval.py --mit-kuratiert
.venv/bin/python eval/stadion_akte_kontext.py --materialisiert --router-flag-pfad --json /tmp/stadion_kontext.json

# 3. Sicherer isolierter Tempdir-Aufbau über matters.build (Original data/council.sqlite strikt read-only):
.venv/bin/python - <<'EOF'
import json, sqlite3, subprocess, sys, tempfile
from pathlib import Path
from council import matters
from council.store import CouncilStore

orig = Path("data/council.sqlite").resolve()
with tempfile.TemporaryDirectory(prefix="stadion_matters_repro_") as td:
    tmp_db = Path(td) / "council.sqlite"
    src = sqlite3.connect(f"file:{orig}?mode=ro", uri=True)
    dst = sqlite3.connect(str(tmp_db))
    src.backup(dst); dst.close(); src.close()
    st = CouncilStore(tmp_db)
    try:
        s1 = matters.build(st)
        s2 = matters.build(st)  # Idempotenz-Wiederholung
        st._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        print("Lauf 1:", json.dumps(s1, ensure_ascii=False))
        print("Lauf 2:", json.dumps(s2, ensure_ascii=False))
    finally:
        st.close()
    subprocess.run(
        [sys.executable, "eval/stadion_akte_kontext.py", "--db", str(tmp_db), "--router-flag-pfad"],
        check=True,
    )
EOF
```

> [!TIP]
> **Direktprüfung des echten Routers (`web/backend/app/routers/council.py::ask`):** Wegen der Schichtengrenze `eval` ↛ `app` (`tests/test_schichten.py`) importiert `eval/stadion_akte_kontext.py` den Router nicht direkt. Für die unabhängige Router-Gegenprobe nach weiteren Backend-Änderungen wird `app.routers.council.ask` in einer separaten Python-Sitzung (mit `sys.path.insert(0, "web/backend")`, `file:data/council.sqlite?mode=ro` + RAM-`TEMP TABLE` via `themenakten.build(store)` + `PRAGMA query_only=ON`, Stubs für `qa.analyse_query` / `_qa_retrieve` / `qa.answer_stream` → reales `qa._answer_messages`, Titelkanal `qa.press_title_ids` für `emb.search_presse`, `DummyRatslotse` und `FEATURE_FLAGS="akten-suche,akten-zeitleiste[,themenakten]"`) lokal ohne externe Dienste und ohne Schreibzugriff ausgeführt.

**Geprüfte Code- und Datenquellen:**
- [`council/themenakten.py`](../council/themenakten.py) (`match_dossier`, `load_dossier`, `select_material`, `select_kern`, `exclude_foreign_dossier_items`)
- [`council/matters.py`](../council/matters.py) (`zuordnen`, `entitaeten_verknuepfen`, `akte_von`, `ORT_KLEBT_BIS=60`, `ALLGEMEIN_BEITRAEGE=200`, `_namensmuster`)
- [`council/akte_suche.py`](../council/akte_suche.py) (`sammlungsfrage`, `material`, `BESCHLUESSE=16`, `BEITRAEGE=50`, `PRESSE=8`, `PRESSE_TITEL=4`, `zeitleiste`, `kern`, `gehoert_zum_vorgang`, `letzte_station`)
- [`council/qa.py`](../council/qa.py) (`_answer_messages`, `finde_entitaeten`, `finde_aktuelle_vorlagen`, `press_title_ids`, `alte_reden_grenze`, `alte_reden_hinten`, `latest_intent`, `latest_topic_context`, `_build_context`, `_presse_block`, `debatten_diaet`, `fundstelle`)
- [`council/store_akten.py`](../council/store_akten.py) & [`council/store_presse.py`](../council/store_presse.py) (`entity_name_variants`, `presse_by_ids` 600 Z.)
- [`web/backend/app/routers/council.py`](../web/backend/app/routers/council.py) (Einbau von `akte_suche.material`, Vorab-Presse, `alte_reden_hinten`, `latest_topic_context`, `aktuelle_vorlagen`, `akte_prompt`, `akte_suche.kern`, `letzte_station`, `key_facts`)
- [`docs/plan-akte.md`](plan-akte.md) & [`eval/run_akten.py`](../eval/run_akten.py)
- Neue lokale Evaluation & Gegenprobe: [`eval/cases_stadion_akte.json`](../eval/cases_stadion_akte.json) (unverändert), [`eval/stadion_akte_eval.py`](../eval/stadion_akte_eval.py) & [`eval/stadion_akte_kontext.py`](../eval/stadion_akte_kontext.py)
