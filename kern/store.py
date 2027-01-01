from __future__ import annotations

import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from datetime import date, datetime, timedelta, UTC
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from types import EllipsisType
from typing import Any
from kern import person_lock
from kern.dbfehler import neue_id, tabelle_fehlt
from kern.maintenance import require_database_available
from kern.einrichtung import einmal_einrichten


logger = logging.getLogger("kern.store")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    chat_id    INTEGER PRIMARY KEY,
    username   TEXT NOT NULL DEFAULT '',
    added_at   TEXT NOT NULL
);

-- `owner_id` (= web_users.id) is the canonical owner of topics, matches and
-- subscriptions. A Telegram chat is only a *delivery target* now, resolved via
-- web_users.telegram_chat_id. `topics.chat_id` is kept for backward-compat /
-- rollback; it is no longer used for ownership queries.
CREATE TABLE IF NOT EXISTS topics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id    INTEGER NOT NULL DEFAULT 0,
    chat_id     INTEGER NOT NULL DEFAULT 0,
    name        TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS committee_subscriptions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id       INTEGER NOT NULL,
    committee_name TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    UNIQUE(owner_id, committee_name)
);

-- „Diesen Vorgang verfolgen" (Design 28a/W1). Themen und Ausschuss-Abos sind
-- breite Netze; wer EINE konkrete Vorlage durch die Gremien begleiten will —
-- die Schule im eigenen Viertel, das Stadion — hatte bisher keinen Weg dazu
-- außer regelmäßig selbst nachzusehen. Ein Follow hängt an der kvonr (der
-- stabilen Vorlagen-Id des Ratsinfo); template_number und title sind eine Kopie
-- fürs Anzeigen, weil sie in der anderen Datenbank liegen (kein Join möglich).
-- `stations` hält den zuletzt GEMELDETEN Stand der Beratungsfolge: Der Cron
-- vergleicht dagegen und schickt nur, was wirklich dazugekommen ist.
CREATE TABLE IF NOT EXISTS template_follows (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id    INTEGER NOT NULL,
    kvonr       INTEGER NOT NULL,
    template_number  TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL DEFAULT '',
    stations    TEXT NOT NULL DEFAULT '[]',
    created_at  TEXT NOT NULL,
    notified_at TEXT,
    UNIQUE(owner_id, kvonr)
);
CREATE INDEX IF NOT EXISTS idx_vorlage_follows_kvonr ON template_follows(kvonr);

-- Persönliche Merkliste: eine gemeinsame Ablage für Sitzungen, einzelne TOPs
-- und gefasste Beschlüsse. `target_key` ist die technische Identität beim
-- Merken; die übrigen Felder sind ein Snapshot und erlauben, einen TOP nach
-- einer Nummernverschiebung über kvonr/Vorlage/Titel wiederzufinden.
-- `notify_result` ist bewusst getrennt vom Merken: Eine Ablage ist noch kein
-- Benachrichtigungs-Abo.
CREATE TABLE IF NOT EXISTS bookmarks (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id           INTEGER NOT NULL,
    kind               TEXT NOT NULL,
    target_key         TEXT NOT NULL,
    ksinr              INTEGER,
    item_number        TEXT,
    decision_id        INTEGER,
    kvonr              INTEGER,
    template_number         TEXT NOT NULL DEFAULT '',
    title              TEXT NOT NULL DEFAULT '',
    subtitle           TEXT NOT NULL DEFAULT '',
    notify_result      INTEGER NOT NULL DEFAULT 0,
    result_notified_at TEXT,
    created_at         TEXT NOT NULL,
    UNIQUE(owner_id, target_key)
);
CREATE INDEX IF NOT EXISTS idx_bookmarks_owner ON bookmarks(owner_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_bookmarks_result ON bookmarks(ksinr, notify_result, result_notified_at);

-- Warteschlange für Benachrichtigungen (Design 30a). Alle Anlässe reihen hier
-- ein statt direkt zu senden; kern/notify.py stellt zu und hält dabei die zwei
-- harten Grenzen ein: höchstens zwei am Tag (gebündelt statt gestapelt) und
-- Nachtruhe von 21 bis 7 Uhr. `deliver_after` trägt das Ergebnis der
-- Nachtruhe-Rechnung, `bundled` merkt, dass ein Posten nur als Teil einer
-- Sammelmeldung rausging (für die Statistik, nicht für die Logik).
CREATE TABLE IF NOT EXISTS notification_queue (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id      INTEGER NOT NULL,
    kind          TEXT NOT NULL,
    title         TEXT NOT NULL,
    body_html     TEXT NOT NULL,
    url           TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    deliver_after TEXT NOT NULL,
    sent_at       TEXT,
    bundled       INTEGER NOT NULL DEFAULT 0,
    -- Eigener Kurztext für die Push-Vorschau; NULL = aus body_html ableiten.
    push_text     TEXT,
    -- Fehlgeschlagene Zustellversuche. Solange der Versandweg klemmt (Resend
    -- down, Adresse abgelehnt), bleibt die Meldung mit sent_at IS NULL liegen
    -- und wird erneut versucht — bis MAX_VERSUCHE, damit eine dauerhaft
    -- unzustellbare Adresse die Warteschlange nicht ewig blockiert.
    attempts      INTEGER NOT NULL DEFAULT 0,
    -- 1 = darf an der Tagesgrenze vorbei (Tragweite gemessen), s. kern.notify.einreihen
    wichtig       INTEGER NOT NULL DEFAULT 0,
    -- Reservierung der Zustellung (10/2026): Wer zustellt, setzt beide Felder
    -- in EINEM UPDATE und arbeitet nur, was seine Marke trägt. Sonst lasen zwei
    -- gleichzeitige Läufe (sechs Crons, der Neuigkeiten-Knopf) dieselben
    -- Posten und verschickten sie doppelt. Eine Reservierung älter als
    -- ZUSTELL_RESERVIERUNG_MIN gilt als liegen gelassen (Absturz) und läuft frei.
    claimed_at    TEXT,
    claim_token   TEXT
);
CREATE INDEX IF NOT EXISTS idx_notify_offen ON notification_queue(owner_id, sent_at, deliver_after);

-- N3 „Es ist entschieden" (Design 30a): je Sitzung und Konto einmal. Eigene
-- Tabelle statt council_alerts_sent, weil die in der anderen Datenbank liegt
-- und keine owner-Spalte hat.
CREATE TABLE IF NOT EXISTS council_results_sent (
    ksinr    INTEGER NOT NULL,
    owner_id INTEGER NOT NULL,
    sent_at  TEXT NOT NULL,
    PRIMARY KEY (ksinr, owner_id)
);

-- N5 „Vorabend" und N6 „Wochenüberblick" (council/abendmeldungen.py): je
-- Anlass, Schlüssel und Konto einmal. Schlüssel ist bei N5 die Sitzung
-- (ksinr), bei N6 die Kalenderwoche (2026-W40). Ohne die Marke reihte ein
-- zweiter Lauf am selben Abend (von Hand, nach einem Absturz) alles noch
-- einmal ein — Läufe müssen wiederholbar sein (scripts/CLAUDE.md).
CREATE TABLE IF NOT EXISTS evening_notices_sent (
    kind     TEXT NOT NULL,
    key      TEXT NOT NULL,
    owner_id INTEGER NOT NULL,
    sent_at  TEXT NOT NULL,
    PRIMARY KEY (kind, key, owner_id)
);

-- Semantic matches between a user topic and council decisions (computed offline by
-- scripts/match_topics_decisions.py from the precomputed decision embeddings).
CREATE TABLE IF NOT EXISTS council_topic_matches (
    topic_id    INTEGER NOT NULL,
    owner_id    INTEGER NOT NULL,
    decision_id INTEGER NOT NULL,
    score       REAL NOT NULL,
    matched_at  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (topic_id, decision_id)
);
CREATE INDEX IF NOT EXISTS idx_ctm_topic ON council_topic_matches(topic_id);

-- Was der Matching-Lauf über SEINEN EIGENEN Lauf weiß — je Thema eine Zeile.
-- `gedeckelt` = es gab mehr Beschlüsse über der Relevanzschwelle als der Lauf
-- speichern durfte. Ohne diese Zeile kann die Oberfläche nicht unterscheiden,
-- ob „40 Beschlüsse" das Ergebnis oder der Deckel ist — und genau das hat sie
-- bis zum 15.08.2026 als Tatsache behauptet („25 Beschlüsse insgesamt" bei
-- JEDEM Thema, weil top-k 25 war). `kandidaten` ist die Zahl der geprüften
-- Beschlüsse: nur damit lässt sich ein „0 Treffer" später als „nichts
-- Passendes gefunden" statt „Lauf ist nie gelaufen" lesen.
CREATE TABLE IF NOT EXISTS council_topic_match_meta (
    topic_id   INTEGER NOT NULL PRIMARY KEY,
    owner_id   INTEGER NOT NULL,
    gedeckelt  INTEGER NOT NULL DEFAULT 0,
    kandidaten INTEGER NOT NULL DEFAULT 0,
    matched_at TEXT NOT NULL
);

-- Web frontend accounts. delivery_channel ∈ {email, push, both, off}.
-- 'off' heißt: gar keine Benachrichtigungen. Kein eigenes Feld, weil es
-- dieselbe Frage beantwortet wie die anderen drei — wohin? — nur eben mit
-- „nirgendwohin". kern.notify.gewuenscht() liest den Wert mit, damit bei 'off'
-- nichts erst in der Warteschlange landet.
-- `telegram_chat_id` is a legacy column retained for backward-compatible data
-- (older rows that were once migrated from the removed Telegram bot); it is no
-- longer written to and can be dropped in a future schema migration.
CREATE TABLE IF NOT EXISTS web_users (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    email            TEXT NOT NULL UNIQUE,
    password_hash    TEXT NOT NULL,
    role             TEXT NOT NULL DEFAULT 'user',
    -- Der Zustand des Kontos. Drei Werte, und die Trennung der letzten beiden
    -- ist der Punkt:
    --   pending  = E-Mail noch nicht bestätigt (wartet auf sich selbst)
    --   active   = benutzbar
    --   disabled = von einem Admin abgeschaltet (wartet auf jemand anderen)
    -- Bis 09/2026 trugen die beiden Wartezustände denselben Wert `pending`.
    -- Das war nicht nur unscharf, es war ausnutzbar: Der Apple-
    -- Verknüpfungspfad las `pending` als „unbestätigt" und schaltete das Konto
    -- frei — ein gesperrtes Konto hob damit seine Sperre selbst auf (#1240).
    -- Und die App zeigte einer gesperrten Person „Bestätige deine
    -- E-Mail-Adresse", was sie längst getan hatte.
    status           TEXT NOT NULL DEFAULT 'pending',
    telegram_chat_id INTEGER,
    delivery_channel TEXT NOT NULL DEFAULT 'email',
    -- Wann dieses Konto den Zustellweg SELBST gewählt hat (Konto-Seite, Ja im
    -- Assistenten, Antwort auf die Nachfrage). NULL = nie entschieden: Ein
    -- Browser-Konto startet seit 09/2026 mit „off“, und das heißt dann „noch
    -- nicht gefragt“ oder „im Assistenten weitergeklickt“ — nicht „abbestellt“.
    delivery_decided_at TEXT,
    token_version    INTEGER NOT NULL DEFAULT 0,
    email_verified   INTEGER NOT NULL DEFAULT 0,
    apple_sub        TEXT,                       -- Sign in with Apple: stabile Apple-User-ID (RL-1002)
    password_set     INTEGER NOT NULL DEFAULT 1, -- 0 = Apple-only-Konto ohne selbst gewähltes Passwort
    -- Design 30a: welche der sechs Anlässe gewünscht sind, als JSON
    -- {"n1_tagesordnung": true, …}. NULL = alles auf Vorgabe (NOTIFY_DEFAULTS).
    -- Eigene Spalte statt der onboarding-/badges-JSON, damit sich die drei
    -- nicht gegenseitig überschreiben.
    notify_prefs     TEXT,
    -- Wann die Themen-Übersicht zuletzt offen war. Der Zähler an „Meine
    -- Themen" zeigt nur, was SEITDEM dazukam; NULL = noch nie nachgesehen.
    topics_seen_at   TEXT,
    visit_started_at TEXT,
    visit_previous_at TEXT,
    visit_active_at TEXT,
    -- Womit dieses Konto angelegt wurde: web | ios | android | app. NULL =
    -- vor der Messung registriert. Getrennt von der laufenden Nutzung in
    -- `user_activity`: Woher jemand KOMMT und was er DANN benutzt, sind zwei
    -- Fragen — wer sich im Browser registriert und später nur noch die App
    -- öffnet, wäre sonst nicht von einem reinen Web-Konto zu unterscheiden.
    signup_client    TEXT,
    -- Kalender-Abo (ICS): das Geheimnis in der Abo-Adresse dieses Kontos.
    -- Beim ersten Abruf angelegt, einzeln erneuerbar; NULL = nie abgerufen.
    calendar_token   TEXT,
    -- Which council member this account is, or works for (the person's number in
    -- the council information system). Set by the account under „Werkzeuge" or
    -- by an admin; NULL = nobody has, then name and address decide
    -- (web/backend/app/own_committees.py), 0 = deliberately nobody.
    council_person_id INTEGER,
    -- „Neu bei Ratslotse" (kern/releases.py): die HÖCHSTE weggeklickte
    -- Version, nicht die zuletzt gezeigte. Als Hochwassermarke, damit zwei
    -- verpasste Releases beide erscheinen und ein Wisch alles darunter
    -- erledigt. NULL = noch nie eine Karte weggeklickt.
    news_seen_version TEXT,
    -- Bis zu welcher Version dieses Konto die Ankündigung per Mail/Push
    -- bekommen hat. Getrennt von `news_seen_version`: Gesehen und
    -- angeschrieben sind zwei Dinge, und nur so findet ein zweiter Klick auf
    -- „Verschicken" null Empfänger statt aller.
    news_sent_version TEXT,
    created_at       TEXT NOT NULL
);

-- Die Rollen eines Kontos (n:m). Ein Konto kann mehrere tragen — Ratsmitglied
-- UND Admin ist ein echter Fall, kein Sonderfall.
--
-- Diese Tabelle ist die WAHRHEIT. `web_users.role` daneben ist nur noch ein
-- Schaufenster: die stärkste Rolle, abgeleitet und ausschließlich von
-- `set_web_user_roles()` geschrieben. Die Spalte bleibt, weil die im App Store
-- ausgelieferte iOS-App `role` als Pflichtfeld decodiert (kern.roles erklärt
-- den Rest) — sie zu entfernen hieße, die App beim nächsten Release zu
-- zerlegen. Wer Rechte prüft, prüft NIE gegen diese Spalte.
--
-- `granted_by` ist die id des Admins, der die Rolle vergeben hat (NULL für die
-- Migration und für die Erst-Einrichtung aus WEB_ADMIN_EMAIL).
CREATE TABLE IF NOT EXISTS web_user_roles (
    user_id    INTEGER NOT NULL,
    role       TEXT NOT NULL,
    granted_at TEXT NOT NULL,
    granted_by INTEGER,
    PRIMARY KEY (user_id, role)
);

-- Single-use password-reset tokens (only the sha256 hash is stored) with expiry.
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    used       INTEGER NOT NULL DEFAULT 0
);

-- Single-use email-verification tokens (only the sha256 hash is stored) with expiry.
--
-- `new_email` trägt den ADRESSWECHSEL: NULL = Erstbestätigung (die Adresse
-- steht schon in web_users), gesetzt = die Adresse, auf die dieses Konto
-- wechseln will. Bewusst dieselbe Tabelle und derselbe Endpunkt wie die
-- Erstbestätigung — die im App Store ausgelieferte App kennt den Pfad
-- `/verify-email` und schickt jeden anderen nach Safari; so kann selbst eine
-- alte App-Fassung einen Wechsel abschließen. Nebeneffekt der Regel „ein
-- Token je Konto": Wer nach einem Tippfehler bei der Registrierung die
-- Adresse ändert, macht damit den Link auf die Tippfehler-Adresse ungültig.
CREATE TABLE IF NOT EXISTS email_verification_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    used       INTEGER NOT NULL DEFAULT 0,
    new_email  TEXT,
    code_hash  TEXT,                        -- 6-stelliger Code aus derselben Mail (10/2026)
    code_attempts INTEGER NOT NULL DEFAULT 0 -- Fehlversuche; ab CODE_VERSUCHE gesperrt
);

-- Native-app push device tokens (APNs on iOS, FCM on Android). One row per
-- device; the platform push `token` is the primary key so re-registering the
-- same device is an upsert. owner_id = web_users.id.
CREATE TABLE IF NOT EXISTS push_tokens (
    token      TEXT PRIMARY KEY,
    owner_id   INTEGER NOT NULL,
    platform   TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_seen  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_push_tokens_owner ON push_tokens(owner_id);

-- Persönliche Schlüssel für den MCP-Server (/api/mcp, Recht `mcp`). Ein
-- Konto darf mehrere haben — einen je angeschlossenem Agenten, damit sich
-- einer allein zurückziehen lässt. Gespeichert wird nur der SHA-256 des
-- Schlüssels; der Klartext steht genau einmal in der Antwort beim Anlegen.
-- `prefix` sind die ersten Zeichen, an denen man ihn in der Liste wiedererkennt.
CREATE TABLE IF NOT EXISTS mcp_tokens (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id   INTEGER NOT NULL,
    label      TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    prefix     TEXT NOT NULL,
    created    TEXT NOT NULL,
    last_used  TEXT,
    calls      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_mcp_tokens_owner ON mcp_tokens(owner_id);

-- Jeder Werkzeugaufruf über den MCP-Server, für die Auswertung im Admin-Panel
-- (Statistik → Agenten). Mit Konto (Tims Entscheidung 18.10.2026), dem
-- Suchtext und den Argumentwerten (Tims Wunsch 19.12.2026) — gekürzt,
-- Kontaktdaten maskiert, nach 90 Tagen geleert. Das
-- steht auf der Freigabe-Seite und in der Einstellungskarte, bevor jemand
-- verbindet. `source` ist `key:<id>` (persönlicher Schlüssel) bzw.
-- `oauth:<id>` (Freigabe): Daran hängen die Abfolgen einer Verbindung.
CREATE TABLE IF NOT EXISTS mcp_calls (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    ts           TEXT NOT NULL,
    owner_id     INTEGER NOT NULL,
    source       TEXT NOT NULL,
    client       TEXT NOT NULL,
    tool         TEXT NOT NULL,
    outcome      TEXT NOT NULL,
    duration_ms  INTEGER NOT NULL,
    args         TEXT NOT NULL,
    query        TEXT,
    result_count INTEGER,
    -- Die Werte der gesetzten Argumente als JSON-Objekt, Texte wie der
    -- Suchtext gekürzt und maskiert; nach 90 Tagen geleert wie er.
    arg_values   TEXT
);
CREATE INDEX IF NOT EXISTS idx_mcp_calls_ts ON mcp_calls(ts);
CREATE INDEX IF NOT EXISTS idx_mcp_calls_owner ON mcp_calls(owner_id);

-- OAuth für den MCP-Server (web/backend/app/routers/mcp_oauth.py). ChatGPT
-- kann keinen festen Schlüssel schicken, nur OAuth 2.1 mit PKCE; deshalb ist
-- Ratslotse dafür selbst Autorisierungsserver.
--
-- Clients: per Dynamic Client Registration angelegt (`kind = 'dcr'`, die
-- client_id ist ein Zufallswert) oder als Client ID Metadata Document
-- (`kind = 'cimd'`, die client_id IST die https-Adresse des Dokuments; die
-- Zeile ist dann nur ein Zwischenspeicher). Kein Konto-Bezug — wer sich
-- registriert, ist noch niemand.
CREATE TABLE IF NOT EXISTS mcp_oauth_clients (
    client_id     TEXT PRIMARY KEY,
    kind          TEXT NOT NULL,
    client_name   TEXT NOT NULL,
    redirect_uris TEXT NOT NULL,
    created       TEXT NOT NULL,
    fetched       TEXT
);

-- Eine Freigabe: Konto X lässt Client Y lesen. Sie trägt immer genau EIN
-- Zugangs- und EIN Erneuerungs-Token (nur ihre SHA-256), beide werden bei
-- jeder Erneuerung ersetzt. `token_version` ist der Stand des Kontos bei
-- der Freigabe: „Überall abmelden" und ein neues Passwort machen sie ungültig.
CREATE TABLE IF NOT EXISTS mcp_oauth_grants (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id        INTEGER NOT NULL,
    client_id       TEXT NOT NULL,
    client_name     TEXT NOT NULL,
    redirect_host   TEXT NOT NULL,
    scope           TEXT NOT NULL,
    resource        TEXT NOT NULL,
    token_version   INTEGER NOT NULL,
    created         TEXT NOT NULL,
    last_used       TEXT,
    calls           INTEGER NOT NULL DEFAULT 0,
    access_hash     TEXT UNIQUE,
    access_expires  TEXT,
    refresh_hash    TEXT UNIQUE,
    refresh_expires TEXT
);
CREATE INDEX IF NOT EXISTS idx_mcp_oauth_grants_owner ON mcp_oauth_grants(owner_id);

-- Abgelöste Erneuerungs-Tokens. Taucht eins davon wieder auf, hat es jemand
-- abgegriffen (oder der Client verschluckt sich): Dann fällt die ganze
-- Freigabe, so verlangt es OAuth 2.1 für öffentliche Clients.
CREATE TABLE IF NOT EXISTS mcp_oauth_retired (
    refresh_hash TEXT PRIMARY KEY,
    grant_id     INTEGER NOT NULL,
    owner_id     INTEGER NOT NULL,
    retired      TEXT NOT NULL
);

-- Autorisierungscodes: einmalig, eine Minute gültig, an Client, Redirect,
-- Ressource und PKCE-Challenge gebunden. Ein zweiter Einlöseversuch widerruft
-- die Freigabe (`grant_id`).
CREATE TABLE IF NOT EXISTS mcp_oauth_codes (
    code_hash      TEXT PRIMARY KEY,
    owner_id       INTEGER NOT NULL,
    grant_id       INTEGER NOT NULL,
    client_id      TEXT NOT NULL,
    redirect_uri   TEXT NOT NULL,
    code_challenge TEXT NOT NULL,
    resource       TEXT NOT NULL,
    expires        TEXT NOT NULL,
    used           INTEGER NOT NULL DEFAULT 0
);

-- Quiz-Antworten (Punkte je Konto). Gebiet + Kategorie sind DENORMALISIERT,
-- weil die Fragen in council.sqlite liegen (kein DB-übergreifender Join) — so
-- aggregiert die Statistik ohne Zugriff auf die Fragen-DB.
CREATE TABLE IF NOT EXISTS topic_hits_seen (
  owner_id INTEGER NOT NULL,
  topic_id INTEGER NOT NULL,
  decision_id INTEGER NOT NULL,
  seen_at TEXT NOT NULL,
  PRIMARY KEY (owner_id, topic_id, decision_id)
);
CREATE INDEX IF NOT EXISTS idx_topic_hits_seen_owner ON topic_hits_seen(owner_id, topic_id);

-- Was im Rückblick „Seit deinem letzten Besuch" als gesehen weggeklickt wurde.
-- `item_id` ist die Kennung aus `updates_since` („protocol:123"), `arrived`
-- der Eingang des Eintrags beim Wegklicken: Kommt zu einer Sitzung eine
-- NEUE Tagesordnungsänderung, ist ihr Eingang jünger, und sie erscheint
-- wieder. Zeilen vor dem aktuellen Besuchsfenster räumt das Markieren weg.
CREATE TABLE IF NOT EXISTS today_updates_seen (
  owner_id INTEGER NOT NULL,
  item_id TEXT NOT NULL,
  arrived TEXT NOT NULL,
  seen_at TEXT NOT NULL,
  PRIMARY KEY (owner_id, item_id)
);

-- Treffer der Tagesordnungs-Klassifikation (kommende Sitzungen ↔ eigene
-- Themen) — Grundlage der „n TOPs zu deinen Themen"-Chips (RL-902). Die
-- Sitzungen liegen in council.sqlite (kein DB-übergreifender Join), daher
-- referenziert ksinr nur numerisch.
CREATE TABLE IF NOT EXISTS council_agenda_matches (
  owner_id    INTEGER NOT NULL,
  ksinr       INTEGER NOT NULL,
  topic_id    INTEGER NOT NULL,
  item_number TEXT NOT NULL,
  matched_at  TEXT NOT NULL,
  -- Which item the number meant (since 12/2026): a motion added on the day
  -- moves everything below it by one, and the match has to follow
  -- (council/item_matches.py). Empty: matched before that.
  title           TEXT NOT NULL DEFAULT '',
  template_number TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (owner_id, ksinr, topic_id, item_number)
);
CREATE INDEX IF NOT EXISTS idx_cam_owner ON council_agenda_matches(owner_id, ksinr);

-- Merkt je Nutzer*in + Sitzung, welcher Tagesordnungs-Stand (Hash) schon
-- klassifiziert wurde — die LLM-Klassifikation läuft nur bei Änderungen.
CREATE TABLE IF NOT EXISTS council_agenda_classified (
  owner_id      INTEGER NOT NULL,
  ksinr         INTEGER NOT NULL,
  agenda_hash   TEXT NOT NULL,
  classified_at TEXT NOT NULL,
  PRIMARY KEY (owner_id, ksinr)
);

-- „Meine Gespräche" (5a/I-04 + Design 6a): KI-Verläufe am Konto, nur mit
-- ausdrücklicher Einwilligung (web_users.saves_conversations = 1). user_id steht
-- denormalisiert auch an den Turns, damit die Konto-Löschung über
-- USER_OWNED_TABLES beide Tabellen ohne Waisen abräumt.
CREATE TABLE IF NOT EXISTS qa_conversations (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id  INTEGER NOT NULL,
    title    TEXT NOT NULL,
    created  TEXT NOT NULL,
    updated  TEXT NOT NULL,
    -- Woher das Gespräch stammt: 'ask' = „Frag den Rat", 'lotti' = Lottis
    -- Fenster. EINE Tabelle für beide, weil es dieselbe Sache ist — eine
    -- Unterhaltung, die jemand wiederfinden will — und dieselbe Einwilligung
    -- (`web_users.saves_conversations`) sie deckt. Zwei Tabellen hießen zwei
    -- Löschwege, zwei Listen und zwei Migrationen.
    kind     TEXT NOT NULL DEFAULT 'ask'
);
CREATE INDEX IF NOT EXISTS idx_qa_gespraeche_user ON qa_conversations(user_id, updated DESC);

CREATE TABLE IF NOT EXISTS qa_conversation_turns (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    user_id         INTEGER NOT NULL,
    question        TEXT NOT NULL,
    answer          TEXT NOT NULL,
    sources         TEXT,               -- JSON {sources, cited}
    created         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_qa_turns_gespraech ON qa_conversation_turns(conversation_id);

-- Lottis Selbstprüfung (council/self_check.py, seit 24.09.2026): eine stille
-- Stichprobe — je geprüfter Antwort das Urteil, geprüft NACH der Auslieferung.
-- IMMER gespeichert: Urteil, Stufe, Kategorien, kurze Gründe (ohne Zitat der
-- Frage — der Prüfer darf sie nicht zitieren, und self_check._kurz streicht,
-- was er trotzdem übernimmt), Seite, Modell, Dauer, Kosten. Frage und Antwort
-- NUR mit der Einwilligung in die Gesprächsspeicherung
-- (web_users.saves_conversations = 1) — sonst NULL. user_id NUR zusammen mit
-- Frage und Antwort (seit 03.10.2026): Er ist für die Konto-Löschung da
-- (USER_OWNED_TABLES), und ohne Text gibt es nichts Persönliches zu löschen —
-- ein Urteil samt Seite braucht kein Konto.
CREATE TABLE IF NOT EXISTS assistant_checks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER,
    created      TEXT NOT NULL,
    surface      TEXT NOT NULL DEFAULT 'lotti',
    route        TEXT NOT NULL,
    verdict      TEXT NOT NULL,          -- good | poor | unknown
    stage        TEXT NOT NULL,          -- rules | model
    categories   TEXT NOT NULL DEFAULT '[]',   -- JSON-Liste
    reasons      TEXT NOT NULL DEFAULT '[]',   -- JSON-Liste, je ≤ 160 Zeichen
    model        TEXT,
    duration_ms  INTEGER,
    cost_usd     REAL,
    question     TEXT,
    answer       TEXT
);
CREATE INDEX IF NOT EXISTS idx_assistant_checks_created ON assistant_checks(created);

-- Geteilte „Frag den Rat"-Antworten (Task 31): bewusste Einzel-
-- Veröffentlichung per Klick — unabhängig vom „Gespräche speichern"-Opt-in.
-- token ist der öffentliche Schlüssel (unerratbar); user_id nur intern für
-- die Konto-Löschung (USER_OWNED_TABLES), nie in der öffentlichen Antwort.
CREATE TABLE IF NOT EXISTS qa_shares (
    token    TEXT PRIMARY KEY,
    user_id  INTEGER NOT NULL,
    question TEXT NOT NULL,
    answer   TEXT NOT NULL,
    sources  TEXT,                  -- JSON [{id, title, session_date, committee, outcome}]
    created  TEXT NOT NULL,
    extras   TEXT                   -- JSON {debates, press_releases, attachments, parties}
);

-- Die Antworten der KI-Frage, wie der SERVER sie geliefert hat (10/2026).
-- Teilen nimmt nur noch diese Kopie, nie die des Clients: Bis dahin ließ sich
-- unter ratslotse.de/g beliebiger Text samt erfundener Zitate echter
-- Ratsmitglieder als „Automatische Antwort von Frag den Rat" veröffentlichen
-- (zweite Sicherheitsprüfung, F3). 90 Tage, solange die Antwort in einem
-- gespeicherten Gespräch steht, sonst 24 Stunden (``qa_answer_records_expired``).
CREATE TABLE IF NOT EXISTS qa_answer_records (
    id         TEXT PRIMARY KEY,      -- unerratbares Token, geht im done-Ereignis an den Client
    owner_id   INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    question   TEXT NOT NULL,
    answer     TEXT NOT NULL,
    sources    TEXT NOT NULL,         -- JSON [{id, title, session_date, committee, outcome}]
    extras     TEXT NOT NULL          -- JSON {debates, press_releases, attachments, chart, parties}
);
CREATE INDEX IF NOT EXISTS idx_qa_answer_records_created ON qa_answer_records(created_at);

-- „Gründliche Recherche" (RG-10): server-seitige Recherche-Jobs. Der Job
-- läuft im Backend-Thread weiter, wenn der Client die Verbindung verliert
-- (Tab-Wechsel, App-Navigation); diese Zeile ist die persistente Wahrheit —
-- der fertige Bericht ist so auch nach App- oder Server-Neustart abrufbar.
-- Kontingent (5/Tag je Konto) zählt nur laeuft+fertig: Abbruch, Teilbericht
-- und Fehler kosten laut Design nichts.
CREATE TABLE IF NOT EXISTS deep_research_jobs (
    id       TEXT PRIMARY KEY,      -- unerratbares Token
    user_id  INTEGER NOT NULL,
    question TEXT NOT NULL,
    status   TEXT NOT NULL,         -- laeuft | fertig | teilbericht | gestoppt | abgebrochen | fehler
    report   TEXT,                  -- fertiger Berichtstext (Markdown mit [id]-Fußnoten)
    sources  TEXT,                  -- JSON {sources, presse, debatten, planungen, cited, facetten, gelesen, zeitraum}
    seen     INTEGER NOT NULL DEFAULT 0,  -- Client hat den fertigen Bericht gerendert
    created  TEXT NOT NULL,
    updated  TEXT NOT NULL,
    model    TEXT,                  -- Modell des Berichts, beim Einreichen gewählt (NULL = vor 09/2026)
    premium  INTEGER NOT NULL DEFAULT 0, -- 1 = mit dem Recht premium_models eingereicht
    counts_against_quota INTEGER NOT NULL DEFAULT 0  -- 1 = Berichtstext ging schon raus (zählt, auch gestoppt)
);
CREATE INDEX IF NOT EXISTS idx_deep_jobs_user ON deep_research_jobs(user_id, created DESC);

CREATE TABLE IF NOT EXISTS quiz_answers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id    INTEGER NOT NULL,
    question_id INTEGER NOT NULL,
    area_type   TEXT NOT NULL,
    area_key    TEXT NOT NULL,
    category    TEXT NOT NULL,
    correct     INTEGER NOT NULL,
    points      INTEGER NOT NULL,
    answered_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_quiz_answers_owner ON quiz_answers(owner_id, area_type, area_key);
CREATE INDEX IF NOT EXISTS idx_quiz_answers_question ON quiz_answers(question_id, owner_id);

-- Nutzer-Bewertung einer Frage (Qualitäts-Kreislauf → schlechte ausmustern).
CREATE TABLE IF NOT EXISTS quiz_ratings (
    owner_id    INTEGER NOT NULL,
    question_id INTEGER NOT NULL,
    verdict     TEXT NOT NULL,          -- gut | schlecht
    comment     TEXT,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (owner_id, question_id)
);

-- Abgeschlossene Tages-Challenge je Nutzer & Tag (für Ergebnis + Serie).
CREATE TABLE IF NOT EXISTS quiz_daily (
    owner_id     INTEGER NOT NULL,
    day          TEXT NOT NULL,          -- YYYY-MM-DD (UTC)
    correct      INTEGER NOT NULL,
    total        INTEGER NOT NULL,
    points       INTEGER NOT NULL,
    completed_at TEXT NOT NULL,
    PRIMARY KEY (owner_id, day)
);

-- Blitzrunde (Plan Q6): 60 Sekunden, je Lauf eine Zeile — die Bestmarke ist
-- das MAX darüber. Einzelantworten stehen wie immer in quiz_answers.
CREATE TABLE IF NOT EXISTS quiz_blitz (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id    INTEGER NOT NULL,
    day         TEXT NOT NULL,          -- YYYY-MM-DD (UTC)
    correct     INTEGER NOT NULL,
    answered    INTEGER NOT NULL,
    finished_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_quiz_blitz_owner ON quiz_blitz(owner_id, correct);
-- Duell (Plan Q9): eine gespielte Runde als Herausforderung. Der Code steht
-- im geteilten Link; nach DUEL_DAYS Tagen verfällt er.
CREATE TABLE IF NOT EXISTS quiz_duels (
    code          TEXT PRIMARY KEY,
    owner_id      INTEGER NOT NULL,
    question_ids  TEXT NOT NULL,        -- JSON-Liste
    owner_correct INTEGER NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quiz_duel_players (
    code        TEXT NOT NULL,
    owner_id    INTEGER NOT NULL,
    correct     INTEGER NOT NULL,
    finished_at TEXT NOT NULL,
    PRIMARY KEY (code, owner_id)
);

-- Eigene Quizfragen (RL-U14): privat je Konto, zum Üben — geben bewusst
-- KEINE Punkte und fließen nicht in Statistik/Abzeichen ein. Der Übungs-
-- Fortschritt lebt als Zähler direkt an der Frage („3× geübt, 100 %").
CREATE TABLE IF NOT EXISTS user_quiz_questions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id      INTEGER NOT NULL,
    question      TEXT NOT NULL,
    options       TEXT NOT NULL,         -- JSON-Array, 2–4 Einträge (leer bei estimate)
    correct_index INTEGER NOT NULL,
    district      TEXT,                  -- NULL = stadtweit
    category      TEXT NOT NULL,
    explanation   TEXT,
    qtype         TEXT NOT NULL DEFAULT 'mc',  -- mc | estimate (Schätzfrage-Slider)
    answer_value  REAL,                  -- estimate: richtige Zahl
    answer_unit   TEXT,                  -- estimate: Einheit (optional)
    range_min     REAL,                  -- estimate: Slider-Untergrenze
    range_max     REAL,                  -- estimate: Slider-Obergrenze
    practiced     INTEGER NOT NULL DEFAULT 0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_user_quiz_owner ON user_quiz_questions(owner_id);

-- Aktivitäts-Log für die Admin-Statistik (Design 20a): ein Eintrag je
-- Konto/Tag/Feature mit Zähler — kompakt (max. 1 Zeile pro Nutzer/Tag/Feature),
-- speist WAU (DISTINCT owner je Woche), „zuletzt aktiv“ (MAX day) und die
-- Feature-Nutzung im Nutzer-Detail. Nur eigene App-Aktivität, kein Tracking
-- darüber hinaus.
CREATE TABLE IF NOT EXISTS user_activity (
    owner_id INTEGER NOT NULL,
    day      TEXT NOT NULL,           -- YYYY-MM-DD
    -- Was gezählt wird. `session` schreibt jede angemeldete Anfrage
    -- (deps.py) und trägt `last_seen` und die WAU; die übrigen sind die
    -- Funktionen, die das Admin-Panel je Konto zeigt. Neue Werte
    -- englisch. `quiz` steht nicht dabei: Das zählt beantwortete Fragen
    -- aus `quiz_answers`, nicht Aufrufe. Two prefixed families sit next to
    -- them: `area:<bereich>` (kern/activity_areas.py) and, since 12/2026,
    -- `mail:<anlass>` — the account came through a link in a mail of that
    -- kind (kern/mail_links.py).
    feature  TEXT NOT NULL,           -- session | ai_question | research | search | analysis | map
    -- Womit zugegriffen wurde: web | ios | android | app | unknown. `app` ist
    -- der Altwert der Capacitor-Hülle, die sich nicht genauer ausweist;
    -- `unknown` tragen die Zeilen von vor dieser Messung. Teil des Primär-
    -- schlüssels, weil dieselbe Person am selben Tag beides benutzt haben kann
    -- — sonst gewänne der Client, der zufällig zuerst kam.
    client   TEXT NOT NULL DEFAULT 'unknown',
    count    INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (owner_id, day, feature, client)
);
CREATE INDEX IF NOT EXISTS idx_user_activity_day ON user_activity(day);

-- Wie oft welche Seite aufgerufen wurde — OHNE zu wissen, von wem.
-- Das Gegenstück zu `user_activity`: die zählt, was ANGEMELDETE Konten tun,
-- diese hier zählt auch die anonyme Nutzung, die bis 09/2026 vollständig
-- unbeobachtet war (kein Zugriffslog, keine Analytik).
--
-- Keine Kennung, kein Cookie, keine IP, kein Referrer, keine Query — die
-- Begründung je Feld steht in kern/seitenaufrufe.py. `route` kann nur einen
-- Wert aus der dortigen Positivliste tragen; alles Unbekannte fällt in die
-- Sammelzeile `/andere`, damit ein fremder Browser die Tabelle weder mit
-- erfundenen Pfaden aufblähen noch einen Suchbegriff hineinschreiben kann.
--
-- `sessions` zählt den ERSTEN Aufruf je Browser-Tab (Marke im sessionStorage,
-- verschwindet mit dem Tab). Das ist so nah an „Besuche", wie man ohne
-- Wiedererkennung kommt — und bewusst nicht „Besucher".
CREATE TABLE IF NOT EXISTS page_views (
    day       TEXT NOT NULL,
    route     TEXT NOT NULL,
    client    TEXT NOT NULL DEFAULT 'web',
    logged_in INTEGER NOT NULL DEFAULT 0,
    count     INTEGER NOT NULL DEFAULT 0,
    sessions  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, route, client, logged_in)
);
CREATE INDEX IF NOT EXISTS idx_page_views_day ON page_views(day);

-- Wie oft eine Registrierung ABGEWIESEN wurde — das Gegenstück zu `web_users`.
-- Bis 09/2026 war nur sichtbar, wer durchkam: Ein Skript, das an der Bremse
-- oder am Wegwerf-Riegel hängenblieb, hinterließ nirgends eine Spur, und
-- „es hat niemand versucht" war von „es haben 500 versucht" nicht zu
-- unterscheiden.
--
-- Wie bei `page_views`: keine Adresse, keine Domain, keine IP, kein Konto —
-- nur Tag, Grund und Anzahl. Der Grund kommt aus einer Positivliste
-- (`SIGNUP_REJECTION_REASONS`), die Tabelle kann also nur diese Zeilen
-- enthalten. Wer die Domain im Einzelfall braucht, findet sie im Server-Log;
-- hier geht es um die Menge, nicht um den Fall.
CREATE TABLE IF NOT EXISTS signup_rejections (
    day    TEXT NOT NULL,
    reason TEXT NOT NULL,   -- siehe SIGNUP_REJECTION_REASONS
    count  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, reason)
);

-- Was der Einrichtungs-Assistent anbietet und was davon angeklickt wird — die
-- Zahlen hinter der Frage „warum wählen alle nur Stadtteile?" (30.09.2026).
-- Vorher gab es nur, WAS angelegt wurde (`topics`), nie, was angeboten war:
-- Ein Thema, das niemand nimmt, ist von einem, das nie angezeigt wurde, nicht
-- zu unterscheiden.
--
-- Wie `page_views`: je Tag und Chip eine Zeile, KEIN Konto, keine Sitzung, kein
-- Gerät. `chip` kommt aus einer Positivliste (`city_topic:<key>` aus
-- council/city_topics.py plus die Arten `district`, `district_suggestion`, `own`);
-- Namen von Stadtteilen, Straßen oder selbst getippten Themen stehen hier nie.
-- Der Zähler `shown` zählt Anzeigen des Chips im Assistenten, `picked` die
-- Anlage über ihn.
CREATE TABLE IF NOT EXISTS onboarding_chip_stats (
    day    TEXT NOT NULL,
    chip   TEXT NOT NULL,
    shown  INTEGER NOT NULL DEFAULT 0,
    picked INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, chip)
);

-- Was tatsächlich als E-Mail rausging — je verschickter Mail EINE Zeile.
--
-- Bis 09/2026 gab es dafür keine Quelle im Haus: `notification_queue` sagt,
-- welche Ratsmeldungen eingereiht wurden (und `bundled`, ob eine davon als
-- eigene Mail rausging oder nur als Posten in einer Sammelmeldung) — aber
-- Bestätigungslink, Passwort-Reset, Adresswechsel, Setup-Erinnerung und
-- Feedback-Antwort gehen direkt über `kern/email.py` und hinterließen gar
-- nichts. Die Frage „welche Mails hat diese Person bekommen?" war nur im
-- Resend-Dashboard zu beantworten, also außerhalb des eigenen Systems.
--
-- Was NICHT gespeichert wird: keine Empfängeradresse (das Konto steht schon
-- in `owner_id`), kein Mailtext, kein Öffnen, kein Klick. `message_id` ist
-- die Resend-Kennung — sie hilft beim Nachschlagen eines Einzelfalls und
-- sagt für sich genommen nichts über eine Person.
--
-- `owner_id` darf NULL sein: Betriebsalarme gehen an eine Adresse, hinter der
-- kein Konto steht. Der Anlass kommt aus der Positivliste MAIL_ANLAESSE.
CREATE TABLE IF NOT EXISTS email_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id   INTEGER,
    anlass     TEXT NOT NULL,            -- siehe MAIL_ANLAESSE
    subject    TEXT NOT NULL,
    sent_at    TEXT NOT NULL,
    ok         INTEGER NOT NULL DEFAULT 1,
    message_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_email_log_owner ON email_log(owner_id, sent_at DESC);
CREATE INDEX IF NOT EXISTS idx_email_log_sent ON email_log(sent_at);

-- Wie viele Leute über einen Link AUS EINER MAIL zurückkamen — je Tag und
-- Anlass, ohne zu wissen, wer. Das Gegenstück zu `email_log`: die eine
-- Tabelle sagt, was rausging, diese, was zurückkam.
--
-- Die Mail-Links tragen dafür `?von=<anlass>` (kern/mail_links.py). Das ist
-- für alle Empfänger*innen derselben Mailsorte derselbe Wert — also kein
-- Erkennungsmerkmal, anders als die üblichen Klick-Zähler, die je Empfänger
-- eine eigene Umleitungs-URL bauen. Genau deshalb steht hier auch kein Konto:
-- „hat DIESE Person geklickt" ließe sich nur mit so einer Kennung
-- beantworten, und die wollen wir nicht (siehe kern/seitenaufrufe.py).
CREATE TABLE IF NOT EXISTS mail_returns (
    day       TEXT NOT NULL,
    anlass    TEXT NOT NULL,             -- siehe MAIL_ANLAESSE
    logged_in INTEGER NOT NULL DEFAULT 0,
    count     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, anlass, logged_in)
);
CREATE INDEX IF NOT EXISTS idx_mail_returns_day ON mail_returns(day);

-- Where a visit came from, as a category (kern/traffic.py) — counted once per
-- tab, on its first page. No host, no address, no account, no IP: the browser
-- sends the referrer host, the server maps it and keeps only the category.
CREATE TABLE IF NOT EXISTS visit_sources (
    day    TEXT NOT NULL,
    source TEXT NOT NULL,             -- see kern/traffic.py::SOURCES
    route  TEXT NOT NULL,             -- landing page pattern (kern/seitenaufrufe.py)
    count  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, source, route)
);
CREATE INDEX IF NOT EXISTS idx_visit_sources_day ON visit_sources(day);

-- Did a visit go on to a second page? Counted per day, without an account:
-- `visits` is the first page of a tab, `continued` the tabs that then opened
-- a different page. `entry` is 'direct' (no referrer, no campaign tag, no
-- mail link) or 'other'. A visit of exactly one page with no referrer is
-- what a person with a bookmark and an unrecognised program both look like —
-- the admin overview shows that share next to the guest count instead of
-- removing it (Tim's decision, 19.12.2026).
CREATE TABLE IF NOT EXISTS visit_depth (
    day       TEXT NOT NULL,
    entry     TEXT NOT NULL,              -- 'direct' | 'other'
    logged_in INTEGER NOT NULL DEFAULT 0, -- at the first page of the tab
    visits    INTEGER NOT NULL DEFAULT 0,
    continued INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, entry, logged_in)
);

-- Which topic page people without an account open, and where they come from —
-- the numbers behind "do the topic pages bring people to Ratslotse, and which
-- topic is worth a curated page next?" (12/2026). Counted only WITHOUT an
-- account: with one, a day with a single view could tell what that person
-- read. `topic` is the slug of a topic that exists (the caller checks), never
-- what a foreign browser sends; `source` as in `visit_sources`, `internal`
-- for a view that came from another page of ours. `continued` and `signup`
-- belong to visits that STARTED on the page: a second page was opened, the
-- registration page was opened.
CREATE TABLE IF NOT EXISTS topic_page_visits (
    day       TEXT NOT NULL,
    topic     TEXT NOT NULL,              -- council_entities.slug or page_slug of a dossier
    source    TEXT NOT NULL,              -- see kern/traffic.py::SOURCES
    curated   INTEGER NOT NULL DEFAULT 0, -- a curated topic page on that day
    views     INTEGER NOT NULL DEFAULT 0,
    continued INTEGER NOT NULL DEFAULT 0,
    signup    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, topic, source)
);

-- From which network and with which browser family visits WITHOUT an account
-- and WITHOUT a referrer come (since 12/2026) — the group programs hide in.
-- `network` is the operator's name from a local list (kern/ip_networks.py);
-- the address is looked up and dropped, the user agent becomes a family
-- (kern/traffic.py::BROWSERS). An operator with fewer than
-- `NETWORK_MIN_VISITS` visits on a day loses its name the next day
-- (`network` = ''), so that no small company network stays in the table.
CREATE TABLE IF NOT EXISTS visit_networks (
    day     TEXT NOT NULL,
    network TEXT NOT NULL,             -- operator, '' = not named
    kind    TEXT NOT NULL,             -- see kern/ip_networks.py::KINDS
    browser TEXT NOT NULL,             -- see kern/traffic.py::BROWSERS
    count   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, network, kind, browser)
);

-- Crawler requests per day, crawler category and page kind (kern/traffic.py).
-- Crawlers run no JavaScript, so the page view counter never sees them; the
-- Next.js proxy reports them. The user agent itself is not stored.
CREATE TABLE IF NOT EXISTS bot_hits (
    day   TEXT NOT NULL,
    bot   TEXT NOT NULL,              -- see kern/traffic.py::BOT_CATEGORIES
    page  TEXT NOT NULL,              -- see kern/traffic.py::BOT_PAGES
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, bot, page)
);
CREATE INDEX IF NOT EXISTS idx_bot_hits_day ON bot_hits(day);

CREATE INDEX IF NOT EXISTS idx_user_activity_owner ON user_activity(owner_id);

-- Ein Eintrag je Cron-Lauf, geschrieben von run_guarded (kern/alerts.py).
-- Bis hierhin war der einzige Ops-Blick ins System die Fehler-Mail und die
-- Logdateien auf dem Server; damit sieht das Admin-Panel, ob ein Job läuft,
-- wie lange er braucht und was er verarbeitet hat. `stats` ist ein JSON-Objekt,
-- das der Job selbst zurückgibt (sprechende Schlüssel → direkt anzeigbar).
CREATE TABLE IF NOT EXISTS job_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    job         TEXT NOT NULL,
    started_at  TEXT NOT NULL,           -- ISO, UTC
    finished_at TEXT,
    status      TEXT NOT NULL,           -- ok | error
    duration_s  REAL,
    stats       TEXT,                    -- JSON-Objekt oder NULL
    error       TEXT,
    max_rss_mb  REAL,
    cpu_s       REAL
);
CREATE INDEX IF NOT EXISTS idx_job_runs_job ON job_runs(job, started_at DESC);

-- System-Ressourcen-Zeitreihe (Host, Cgroup, Prozessgruppen, API-Interna).
-- Geschrieben vom Hintergrund-Sammler in web/backend/app/system_monitor.py
-- (1x pro Minute) oder scripts/system_diagnose.py --record. Keine Nutzerdaten.
CREATE TABLE IF NOT EXISTS system_samples (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    ts                   TEXT NOT NULL,   -- ISO, UTC
    host                 TEXT,
    role                 TEXT,            -- blau | gruen | standalone
    pid                  INTEGER,
    mem_total_mb         REAL,
    mem_used_mb          REAL,
    mem_available_mb     REAL,
    mem_cached_mb        REAL,
    swap_total_mb        REAL,
    swap_used_mb         REAL,
    cgroup_mem_mb        REAL,
    cgroup_mem_max_mb    REAL,
    cgroup_swap_mb       REAL,
    cpu_pct              REAL,
    cpu_user_pct         REAL,
    cpu_sys_pct          REAL,
    iowait_pct           REAL,
    steal_pct            REAL,
    load_1m              REAL,
    load_5m              REAL,
    load_15m             REAL,
    psi_mem_some         REAL,
    psi_mem_full         REAL,
    psi_cpu_some         REAL,
    psi_io_some          REAL,
    psi_io_full          REAL,
    disk_used_gb         REAL,
    disk_total_gb        REAL,
    disk_free_pct        REAL,
    api_rss_mb           REAL,
    api_pss_mb           REAL,
    api_count            INTEGER,
    frontend_rss_mb      REAL,
    frontend_count       INTEGER,
    cron_rss_mb          REAL,
    cron_count           INTEGER,
    active_crons         TEXT,            -- JSON list[str]
    dev_rss_mb           REAL,
    self_rss_mb          REAL,
    self_pss_mb          REAL,
    self_private_dirty_mb REAL,
    self_swap_mb         REAL,
    self_hwm_mb          REAL,
    self_open_fds        INTEGER,
    self_threads         INTEGER,
    emb_vectors_mb       REAL,
    emb_texts_mb         REAL,
    caches_entries       INTEGER,
    inflight_peak        INTEGER,
    sse_peak             INTEGER,
    req_count            INTEGER,
    req_p95_ms           REAL,
    io_read_mb           REAL,
    io_write_mb          REAL,
    detail_json          TEXT             -- kompaktes JSON: top_processes, databases, api_internals
);
CREATE INDEX IF NOT EXISTS idx_system_samples_ts ON system_samples(ts DESC);

-- Stündliche Routen-Histogramme (nur parametrisierte Routen, keine rohen URLs/PII).
CREATE TABLE IF NOT EXISTS request_metrics_hourly (
    hour           TEXT NOT NULL,         -- YYYY-MM-DDTHH (UTC)
    method         TEXT NOT NULL,
    route          TEXT NOT NULL,
    count          INTEGER NOT NULL DEFAULT 0,
    status_2xx     INTEGER NOT NULL DEFAULT 0,
    status_4xx     INTEGER NOT NULL DEFAULT 0,
    status_5xx     INTEGER NOT NULL DEFAULT 0,
    sum_ms         REAL NOT NULL DEFAULT 0,
    max_ms         REAL NOT NULL DEFAULT 0,
    sum_cpu_ms     REAL NOT NULL DEFAULT 0,
    cpu_count      INTEGER NOT NULL DEFAULT 0,
    sum_bytes_out  INTEGER NOT NULL DEFAULT 0,
    buckets        TEXT NOT NULL,         -- JSON list[int], 16 feste ms-Buckets
    PRIMARY KEY (hour, method, route)
);

-- Einzelne langsame Anfragen (>= 500 ms; SSE bei TTFB >= 2000 ms), gedeckelt.
CREATE TABLE IF NOT EXISTS slow_requests (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    ts           TEXT NOT NULL,           -- ISO, UTC
    method       TEXT NOT NULL,
    route        TEXT NOT NULL,
    status       INTEGER NOT NULL,
    duration_ms  REAL NOT NULL,
    ttfb_ms      REAL,
    cpu_ms       REAL,
    rss_mb       REAL,
    rss_delta_mb REAL,
    is_stream    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_slow_requests_ts ON slow_requests(ts DESC);

-- Ein Eintrag je FEHLERART im Web-Backend, geschrieben vom Ausnahme-Handler
-- (web/backend/app/main.py). Das Gegenstück zu `job_runs`: Cron-Abstürze
-- melden sich seit je per Mail, ein 500er im Request ging bis 09/2026 ins
-- journalctl und sonst nirgendwohin.
--
-- GRUPPIERT, nicht protokolliert: `fingerprint` fasst Ausnahmetyp, letzte
-- Zeile im eigenen Code und Route zusammen (kern/fehler.py). Ein Ausfall
-- erzeugt damit EINE Zeile mit hohem `count` statt tausend Zeilen — sonst
-- wäre die Liste nach dem ersten Vorfall unlesbar und die Datenbank voll.
--
-- Was hier NICHT steht: Anfragekörper, Kopfzeilen, Cookies, roher Pfad,
-- Variablenwerte. Die Begründung steht in kern/fehler.py.
CREATE TABLE IF NOT EXISTS request_errors (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT NOT NULL UNIQUE,
    exc_type    TEXT NOT NULL,
    message     TEXT,
    route       TEXT NOT NULL,
    method      TEXT NOT NULL,
    trace       TEXT,
    first_seen  TEXT NOT NULL,           -- ISO, UTC
    last_seen   TEXT NOT NULL,
    count       INTEGER NOT NULL DEFAULT 1,
    -- Woher der Fehler kam: `server` (unbehandelte Ausnahme im Backend) oder
    -- `browser` (gemeldet vom Frontend). Beide teilen sich die Tabelle, weil
    -- sie dieselbe Frage beantworten — „was ist kaputt?" — und dieselbe
    -- Behandlung brauchen (gruppieren, melden, abhaken).
    quelle      TEXT NOT NULL DEFAULT 'server',
    -- Tagesverlauf als JSON-Objekt {"2026-09-04": 37, …}, auf 30 Tage
    -- begrenzt. Ein eigener Ereignis-Tisch wäre genauer und würde bei einem
    -- Ausfall in Minuten volllaufen; dies hier bleibt klein und reicht für
    -- die einzige Frage, die man an den Verlauf stellt: seit wann, und wird
    -- es mehr oder weniger?
    daily       TEXT,
    -- Abgehakt heißt „angesehen und behandelt". Taucht der Fehler danach
    -- WIEDER auf, wird es zurückgesetzt: Ein Haken auf etwas, das weiter
    -- passiert, wäre eine Lüge.
    resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_request_errors_last
    ON request_errors(last_seen DESC);

-- Nutzer-Feedback. Ging bisher nur per Mail raus; die Kopie hier macht es im
-- Admin-Panel sicht- und abarbeitbar. `read_at` ist absichtlich global (nicht
-- je Admin): Es geht um „ist das erledigt?", nicht um „habe ich das gesehen?".
CREATE TABLE IF NOT EXISTS feedback (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id   INTEGER NOT NULL,
    email      TEXT,                  -- Adresse zum Zeitpunkt des Absendens
    kind       TEXT NOT NULL,         -- feature | bug | other
    message    TEXT NOT NULL,
    created_at TEXT NOT NULL,
    read_at    TEXT,                  -- NULL = ungelesen
    -- Wann die absendende Person eine Rückmeldung bekommen hat („dein
    -- Vorschlag ist umgesetzt"). NULL = noch keine. Eigene Spalte und nicht
    -- aus `read_at` abgeleitet: Abhaken und Bescheid geben sind zwei
    -- Entscheidungen — vieles wird erledigt, ohne dass es etwas zu berichten
    -- gäbe, und eine gemeldete Share-Verletzung bekommt gar nie Post. Sie ist
    -- zugleich die Sperre gegen ein zweites Mal: „Wieder öffnen" und erneut
    -- „Erledigt" darf niemandem dieselbe Mail ein zweites Mal schicken.
    notified_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_feedback_created ON feedback(created_at DESC);

-- Tippspiel (docs/plan-tippspiel-ratswahl.md). Eine Runde je Zeile.
--
-- **Zwei Arten mitzuspielen, seit 09/2026.** Die Runden zur Ratswahl sind
-- bewusst KONTENLOS: Identität ist der Cookie-Token, damit ein QR-Code auf
-- einer Leinwand reicht. Eine Runde mit `visibility = 'konto'` verlangt
-- dagegen eine Anmeldung und hängt an `web_users.id` — ein Tipp je Konto,
-- auf jedem Gerät derselbe. Welche Art gilt, steht in `visibility`.
CREATE TABLE IF NOT EXISTS prediction_game (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    slug          TEXT NOT NULL UNIQUE,  -- die Runde: 'ratswahl' (Hauptrunde), 'vally', …
    title         TEXT NOT NULL,
    phase         TEXT NOT NULL,      -- open | locked | final
    locked_at     TEXT,               -- Tipp-Schluss (1. Hochrechnung oder Admin)
    locked_reason TEXT,               -- 'admin' | 'projection'
    late_scored   INTEGER NOT NULL DEFAULT 0,  -- Spätstarter mitgewertet? (0/1)
    shared_device INTEGER NOT NULL DEFAULT 0,  -- ein Gerät, mehrere Personen: nach dem Speichern „nächste Person" (0/1)
    -- Auf WELCHE Wahl getippt wird (Slug aus kommunalwahl/wahlen/). NULL heißt
    -- „die Wahl, die die Runde in der Registry nennt" — so bleibt `kern/` frei
    -- von Wahl-Wissen, und eine gewachsene Datenbank braucht keinen Literal-
    -- Nachtrag. Ohne diese Spalte verglich das Spiel gegen „den Wahlabend",
    -- und der ist beim nächsten Mal ein anderer.
    election_slug TEXT,
    -- Wer mitspielen darf: 'oeffentlich' (jede*r mit dem Link, ohne Konto),
    -- 'konto' (nur angemeldet, ein Tipp je Konto). Die Vorgabe hier gilt nur
    -- für Zeilen aus der Zeit davor — sie waren alle für jede*n offen, und
    -- eine Migration darf niemandem etwas wegnehmen. Neue Runden bekommen
    -- ihren Wert beim Anlegen aus der Runden-Registry.
    visibility    TEXT NOT NULL DEFAULT 'oeffentlich',
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prediction_players (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id     INTEGER NOT NULL DEFAULT 1,  -- die Runde (prediction_game.id)
    name        TEXT NOT NULL,        -- Anzeigename; Doppelte werden „Merle (2)" — je Runde
    -- Nur in einer Konto-Runde gesetzt (`prediction_game.visibility='konto'`):
    -- DANN ist es die Identität, und der Token daneben wird nie gelesen. Er
    -- bleibt trotzdem befüllt, weil die Spalte NOT NULL UNIQUE ist — eine
    -- Tabelle umzubauen wäre teurer als ein Zufallswert, den niemand anfasst.
    owner_id    INTEGER REFERENCES web_users(id),
    token_hash  TEXT NOT NULL UNIQUE, -- sha256 des Cookie-Geheimnisses
    created_at  TEXT NOT NULL,
    late_at     TEXT,                 -- gesetzt, wenn nach dem Tipp-Schluss (neu) getippt
    hidden_at   TEXT,                 -- Moderation im Admin: NULL = sichtbar
    -- Parteizugehörigkeit, FREIWILLIG beim Beitritt gewählt (Slug einer
    -- Wahlliste, z. B. 'volt') — steht sichtbar neben dem Namen in der
    -- Rangliste. NULL = keine Angabe. Welche zur Wahl stehen, sagt
    -- `prediction/service.py::party_options` (ohne AfD, Tims Entscheidung
    -- 19.09.2026); die Spalte hält nur, was die Person selbst gewählt hat.
    party       TEXT
);
CREATE TABLE IF NOT EXISTS prediction_tips (
    player_id   INTEGER PRIMARY KEY REFERENCES prediction_players(id),
    seats_json  TEXT NOT NULL,        -- {"gruene": 14, …} alle Slugs der Wahl, Summe = Sitze; 'null' bei einer Prozentwahl
    mayor_json  TEXT,                 -- {"rohr": 31.5, …} oder NULL (nicht mitgetippt)
    turnout_pct REAL,                 -- getippte Wahlbeteiligung in %, NULL = nicht mitgetippt (seit 19.09.2026)
    updated_at  TEXT NOT NULL
);
-- Das Ergebnis je Zeile: eine Liste ('gruene') oder eine OB-Kandidatur
-- ('ob:rohr'). ZWEI Stände je Zeile, nicht einer mit einem Flag — sonst ließe
-- sich „Entwurf verwerfen" nicht auf den zuletzt veröffentlichten Stand
-- zurücksetzen, der wäre beim Überschreiben schon weg. `seats`/`pct`/`source`
-- ist der ENTWURF (Admin bearbeitet oder „Jetzt abfragen" füllt ihn);
-- `published_*` ist, was die öffentliche Tafel zeigt. „Veröffentlichen"
-- kopiert Entwurf → published, „Verwerfen" kopiert published → Entwurf.
CREATE TABLE IF NOT EXISTS prediction_result (
    game_id          INTEGER NOT NULL DEFAULT 1,
    slug             TEXT NOT NULL,
    seats            INTEGER,         -- Entwurf: Sitze (Listen) — NULL bei OB-Zeilen
    pct              REAL,            -- Entwurf: Prozent (OB) bzw. Stimmenanteil
    source           TEXT NOT NULL DEFAULT 'manuell',  -- 'votemanager' | 'manuell'
    updated_at       TEXT NOT NULL,
    published_seats  INTEGER,
    published_pct    REAL,
    published_source TEXT,
    published_at     TEXT,
    PRIMARY KEY (game_id, slug)
);
-- Ein Rang je Person je veröffentlichtem Stand — Grundlage der ▲▼-Chips
-- (Vergleich mit dem VORHERIGEN Stand, nicht mit „vor 20 Sekunden").
CREATE TABLE IF NOT EXISTS prediction_standings (
    game_id     INTEGER NOT NULL DEFAULT 1,
    stand_at    TEXT NOT NULL,
    player_id   INTEGER NOT NULL,
    rank        INTEGER NOT NULL,
    points      INTEGER NOT NULL,
    PRIMARY KEY (stand_at, player_id)
);
-- Das Protokoll im Admin-Panel (1h): jede Abfrage, jede Veröffentlichung,
-- jede Handkorrektur — damit am Wahlabend nachvollziehbar bleibt, was wann
-- eingetragen wurde.
CREATE TABLE IF NOT EXISTS prediction_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id    INTEGER NOT NULL DEFAULT 1,
    at         TEXT NOT NULL,
    text       TEXT NOT NULL
);
-- Notizen, auf dem Gerät verschlüsselt (docs/plan-notizen-verschluesselt.md).
-- Der Server kennt weder Schlüssel noch Klartext: `note_keys` hält den
-- Datenschlüssel nur VERPACKT — einmal mit der Notiz-Passphrase, einmal mit
-- dem Wiederherstellungscode (AES-KW, Base64). `user_notes` hält je Notiz
-- IV und Geheimtext (AES-GCM); sichtbar bleibt nur, zu welchem Punkt es eine
-- gibt, wann sie geändert wurde und wie lang sie ungefähr ist. `version`
-- zählt hoch: Wer eine ältere schickt, bekommt 409 statt still zu
-- überschreiben (zwei Geräte, eine Notiz).
CREATE TABLE IF NOT EXISTS note_keys (
    owner_id           INTEGER PRIMARY KEY,
    key_version        INTEGER NOT NULL DEFAULT 1,
    kdf                TEXT NOT NULL,
    iterations         INTEGER NOT NULL,
    salt               TEXT NOT NULL,
    wrapped_passphrase TEXT NOT NULL,
    wrapped_recovery   TEXT NOT NULL,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);
-- The last `key_version` an account ever used (since 12/2026). „Neu anfangen"
-- deletes `note_keys`; without this row the next key was version 1 again, and
-- a device that still held the old data key wrote notes nobody can open.
CREATE TABLE IF NOT EXISTS note_key_versions (
    owner_id     INTEGER PRIMARY KEY,
    last_version INTEGER NOT NULL
);
-- Passkeys als Schlüssel zu den Notizen (seit 11/2026, Tims Wunsch: keine
-- Passphrase merken müssen). Der Passkey meldet sich nicht an — er liefert
-- über die WebAuthn-Erweiterung PRF ein Geheimnis, das nur er zu `prf_salt`
-- erzeugen kann; daraus entsteht auf dem Gerät der Schlüssel, der den
-- Datenschlüssel verpackt (`wrapped_key`, AES-KW). Der Server kennt weder das
-- Geheimnis noch den Datenschlüssel. In `note_keys` steht eine leere
-- Zeichenkette, wo es keine Passphrase oder keinen Code gibt.
CREATE TABLE IF NOT EXISTS note_passkeys (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id      INTEGER NOT NULL,
    credential_id TEXT NOT NULL,
    prf_salt      TEXT NOT NULL,
    wrapped_key   TEXT NOT NULL,
    label         TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL,
    UNIQUE(owner_id, credential_id)
);
-- Passkeys zum ANMELDEN (seit 11/2026). Anders als `note_passkeys` kennt der
-- Server hier den öffentlichen Schlüssel (COSE, Base64url) und prüft jede
-- Anmeldung gegen ihn — Signatur, Zähler, einmalige Challenge
-- (`web/backend/app/passkeys.py`). Derselbe Passkey kann zugleich die Notizen
-- aufschließen; dann steht er mit derselben `credential_id` auch in
-- `note_passkeys`. `user_handle` ist die Kennung, die der Passkey beim
-- Anmelden zurückgibt — je Konto dieselbe, damit ein Gerät nicht zwei
-- Ratslotse-Passkeys für ein Konto stapelt.
CREATE TABLE IF NOT EXISTS web_passkeys (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id      INTEGER NOT NULL,
    credential_id TEXT NOT NULL UNIQUE,
    public_key    TEXT NOT NULL,
    sign_count    INTEGER NOT NULL DEFAULT 0,
    user_handle   TEXT NOT NULL,
    transports    TEXT NOT NULL DEFAULT '',
    backed_up     INTEGER NOT NULL DEFAULT 0,
    label         TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL,
    last_used_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_web_passkeys_owner ON web_passkeys(owner_id);
-- Offene WebAuthn-Challenges: fünf Minuten gültig, genau einmal einlösbar
-- (`take_webauthn_challenge` löscht beim Lesen). Bei der Registrierung mit
-- Passkey trägt `payload` Adresse und Namen, bis das Konto entsteht.
CREATE TABLE IF NOT EXISTS webauthn_challenges (
    challenge   TEXT PRIMARY KEY,
    purpose     TEXT NOT NULL,
    owner_id    INTEGER,
    payload     TEXT NOT NULL DEFAULT '{}',
    expires_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id    INTEGER NOT NULL,
    target_kind TEXT NOT NULL,
    target_key  TEXT NOT NULL,
    kind        TEXT NOT NULL,
    iv          TEXT NOT NULL,
    ciphertext  TEXT NOT NULL,
    key_version INTEGER NOT NULL,
    version     INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    -- `target_key` is where the item stands today, `sealed_key` the key the
    -- text was encrypted for (AES-GCM binds it; '' = the same). Title and
    -- template say which item is meant when the agenda is renumbered
    -- (council/item_place.py, since 12/2026) — public data, nothing of the note.
    sealed_key      TEXT NOT NULL DEFAULT '',
    title           TEXT NOT NULL DEFAULT '',
    template_number TEXT NOT NULL DEFAULT '',
    UNIQUE(owner_id, target_kind, target_key, kind)
);
-- Gemeinsame Notizen (Schalter `notizen-teilen`, seit 11/2026): mehrere Konten
-- schreiben live an einer Notiz. Ende-zu-Ende verschlüsselt wie die eigenen:
-- Jede gemeinsame Notiz hat einen eigenen Notizschlüssel; jedes Mitglied hält
-- ihn verpackt mit SEINEM Datenschlüssel (`shared_note_members.key_*`). Der
-- Inhalt ist ein Yjs-Dokument: ein verschlüsselter Stand (`snapshot`) plus die
-- verschlüsselten Änderungen danach (`shared_note_updates`, fortlaufend
-- nummeriert). Eingeladen wird per Link: Der Notizschlüssel liegt verpackt
-- mit einem Geheimnis, das nur im Link-Anker steht (`shared_note_invites`) —
-- den Anker bekommt der Server nie zu sehen.
CREATE TABLE IF NOT EXISTS shared_notes (
    id           TEXT PRIMARY KEY,
    owner_id     INTEGER NOT NULL,
    target_kind  TEXT NOT NULL,
    target_key   TEXT NOT NULL,
    snapshot_iv  TEXT,
    snapshot     TEXT,
    snapshot_seq INTEGER NOT NULL DEFAULT 0,
    next_seq     INTEGER NOT NULL DEFAULT 1,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    -- Which item is meant, as in `user_notes`. The content is not bound to it.
    title           TEXT NOT NULL DEFAULT '',
    template_number TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_shared_notes_target ON shared_notes(target_kind, target_key);
CREATE TABLE IF NOT EXISTS shared_note_members (
    note_id     TEXT NOT NULL,
    user_id     INTEGER NOT NULL,
    role        TEXT NOT NULL DEFAULT 'editor',
    key_iv      TEXT NOT NULL,
    key_ct      TEXT NOT NULL,
    key_version INTEGER NOT NULL,
    joined_at   TEXT NOT NULL,
    PRIMARY KEY (note_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_shared_note_members_user ON shared_note_members(user_id);
CREATE TABLE IF NOT EXISTS shared_note_updates (
    note_id    TEXT NOT NULL,
    seq        INTEGER NOT NULL,
    author_id  INTEGER,
    iv         TEXT NOT NULL,
    ciphertext TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (note_id, seq)
);
CREATE TABLE IF NOT EXISTS shared_note_invites (
    id         TEXT PRIMARY KEY,
    note_id    TEXT NOT NULL,
    owner_id   INTEGER NOT NULL,
    iv         TEXT NOT NULL,
    ciphertext TEXT NOT NULL,
    -- SHA-256 eines Nachweises, den nur das Link-Geheimnis ergibt (HKDF mit
    -- eigener Kennung): Beitreten verlangt ihn, die Kennung allein reicht nicht.
    verifier_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_shared_note_invites_note ON shared_note_invites(note_id);
-- Schlüsselpaar je Konto für Einladungen per Adresse (seit 11/2026): Der
-- öffentliche Teil (P-256, roh, 65 Byte) liegt offen, damit ein Mitglied den
-- Notizschlüssel für dieses Konto verpacken kann; der private ist mit dem
-- eigenen Datenschlüssel verpackt, wie die Notizen. „Neu anfangen" nimmt ihn mit.
CREATE TABLE IF NOT EXISTS note_identities (
    owner_id    INTEGER PRIMARY KEY,
    public_key  TEXT NOT NULL,
    private_iv  TEXT NOT NULL,
    private_ct  TEXT NOT NULL,
    key_version INTEGER NOT NULL,
    created_at  TEXT NOT NULL
);
-- Einladungen an ein Konto (per Adresse). Eine Zeile entsteht nur, wenn es
-- das Konto gibt; die Antwort an die einladende Person ist in beiden Fällen
-- dieselbe. `owner_id` lädt ein, `user_id` ist eingeladen. Nach dem Annehmen
-- verpackt der Browser eines Mitglieds den Notizschlüssel für den
-- öffentlichen Schlüssel des Eingeladenen (ECDH, `grant_*`); der packt ihn
-- aus, verpackt ihn mit dem eigenen Datenschlüssel und tritt bei.
CREATE TABLE IF NOT EXISTS shared_note_address_invites (
    id          TEXT PRIMARY KEY,
    note_id     TEXT NOT NULL,
    owner_id    INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    accepted_at TEXT,
    grant_epk   TEXT,
    grant_iv    TEXT,
    grant_ct    TEXT,
    granted_by  INTEGER,
    granted_key TEXT,
    -- Zufallskennung aus dem Browser der einladenden Person. Sie steht auch
    -- VERSCHLÜSSELT in der Notiz selbst; ein Mitglied übergibt den Schlüssel
    -- nur an Einladungen, deren Kennung es dort findet. So kann der Server
    -- keine Einladung erfinden, um an den Notizschlüssel zu kommen.
    token       TEXT NOT NULL DEFAULT ''
);
-- Je Notiz und Konto höchstens eine — das hält `create_address_invite`, kein
-- UNIQUE: Die Löschprobe legt je Kontospalte eine Zeile mit denselben Werten an.
CREATE INDEX IF NOT EXISTS idx_shared_note_address_invites_user ON shared_note_address_invites(user_id);
CREATE INDEX IF NOT EXISTS idx_shared_note_address_invites_note ON shared_note_address_invites(note_id);

-- What a council member or an official wrote about themselves for their public
-- page (`/council/person`), and how they want to be reached. Entered with
-- `scripts/person_statement.py` after the person sent it in by mail. Not in
-- the repo: it is public, and the contacts would stand there for every bot.
-- In this database and not in council.sqlite on purpose: the council data is
-- mirrored to dev every night and copied to laptops, these contacts are not.
-- `text` is a little Markdown. `contacts` is a JSON list of {"kind": "email"|"phone"|"web", "value"}.
CREATE TABLE IF NOT EXISTS person_statements (
    slug       TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    text       TEXT NOT NULL DEFAULT '',
    contacts   TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

# Alle Tabellen, die an einem Konto hängen — Grundlage von `delete_web_user`
# (DSGVO Art. 17, Recht auf Löschung). Die Liste steht bewusst explizit hier
# statt zur Laufzeit aus dem Schema geraten zu werden; damit sie vollständig
# BLEIBT, prüft `test_delete_web_user_covers_every_user_table` sie gegen das
# Schema. Wer eine neue nutzerbezogene Tabelle anlegt, trägt sie hier ein —
# sonst schlägt der Test fehl und nennt die fehlende Tabelle.
#: Warum eine Registrierung abgewiesen wurde — die Positivliste zur Tabelle
#: ``signup_rejections``. Was hier nicht steht, wird nicht gezählt.
#:
#: ``duplicate_email`` ist bewusst dabei, löst aber **keinen Alarm** aus: Wer
#: sein Konto vergessen hat, landet genauso hier wie jemand, der Adressen
#: durchprobiert. Als Zahl neben den anderen beiden ist der Unterschied
#: sichtbar, als Alarm wäre er nur Lärm.
SIGNUP_REJECTION_REASONS: frozenset[str] = frozenset({
    "rate_limit",        # die Bremse hat gegriffen (5 je IP in 5 Minuten)
    "disposable_email",  # Wegwerf-Anbieter (kern/disposable_email.py)
    "duplicate_email",   # Adresse hat schon ein Konto
})


#: Die Anlässe, aus denen Ratslotse eine E-Mail verschickt — die Positivliste
#: zu ``email_log`` und ``mail_returns``. Was hier nicht steht, wird als
#: ``andere`` protokolliert statt eine eigene Zeile zu erfinden: Der Anlass
#: steht in Mail-Links in der Adresszeile (``?von=…``) und kommt damit aus
#: einem fremden Browser zurück.
#:
#: Die sechs ``n…``-Anlässe sind die Ratsmeldungen aus ``kern/notify.py``;
#: ``bundel`` ist die Sammelmeldung, die mehrere davon in EINER Mail
#: zusammenfasst. Der Rest sind die Mails, die an keiner Warteschlange hängen.
MAIL_ANLAESSE: frozenset[str] = frozenset({
    # Ratsmeldungen (kern/notify.py) — `tests/test_mail_protokoll.py` hält
    # fest, dass hier jede Sorte steht, die es dort gibt.
    "n1_tagesordnung", "n1_aenderung", "n2_thema", "n3_result",
    "n4_vorgang", "n5_vorabend", "n6_woche", "n7_news", "n8_note_invite",
    "n9_session_report", "bundel",
    # Dienst-Mails rund ums Konto
    "verify_email",      # Bestätigungslink nach der Registrierung
    "password_reset",    # Link zum Zurücksetzen
    "email_change",      # Bestätigung an die NEUE Adresse
    "email_change_info",  # Hinweis an die alte Adresse
    "passkey_added",     # Hinweis: neuer Passkey zum Anmelden im Konto
    "duplicate_signup",  # Registrierung auf eine vorhandene Adresse versucht
    "follow_confirm",    # „Verfolgen“ nur mit E-Mail: bitte bestätigen (oft noch ohne Konto)
    "setup_reminder",    # scripts/remind_setup.py
    "feedback_reply",    # Antwort auf eine Rückmeldung
    "probe",             # Testmail aus den Kontoeinstellungen und der Neuigkeiten-Probe
    # Mails, hinter denen kein Konto steht
    "account_activated",  # Konto im Panel freigeschaltet
    "account_deleted",   # Quittung nach dem Löschen (Konto gibt es dann nicht mehr)
    "admin_fyi",         # FYI an die Admins (neue Registrierung, Feedback)
    "alarm",             # Betriebsalarm (kern/alerts.py)
    "andere",
})

#: Der Anlass für alles, was nicht in ``MAIL_ANLAESSE`` steht.
MAIL_ANLASS_ANDERE = "andere"

#: Links with a sum of their own in ``mail_returns``: the value in the address
#: → the kind of mail it stands in. ONLY the anonymous sum knows the link; for
#: the account it is the kind of mail (:func:`mail_anlass`), because the
#: privacy policy says "nicht über welchen Link".
MAIL_LINKS_EIGENS: dict[str, str] = {
    # The link to the switch in the box of an account's first evening report
    # (council/session_highlight_mail.py): how many go to switch it off?
    "n9_session_report_off": "n9_session_report",
}


def mail_anlass(wert: str | None) -> str:
    """Ein gemeldeter Anlass → ein Wert aus ``MAIL_ANLAESSE``, sonst ``andere``."""
    w = (wert or "").strip().lower()
    w = MAIL_LINKS_EIGENS.get(w, w)
    return w if w in MAIL_ANLAESSE else MAIL_ANLASS_ANDERE


USER_OWNED_TABLES: tuple[tuple[str, str], ...] = (
    ("topics", "owner_id"),
    ("email_log", "owner_id"),
    ("committee_subscriptions", "owner_id"),
    ("template_follows", "owner_id"),
    ("bookmarks", "owner_id"),
    ("notification_queue", "owner_id"),
    ("council_results_sent", "owner_id"),
    ("evening_notices_sent", "owner_id"),
    ("topic_hits_seen", "owner_id"),
    ("today_updates_seen", "owner_id"),
    ("council_topic_matches", "owner_id"),
    ("council_topic_match_meta", "owner_id"),
    ("council_agenda_matches", "owner_id"),
    ("council_agenda_classified", "owner_id"),
    ("push_tokens", "owner_id"),
    # Nur Konto-Runden; Cookie-Zeilen tragen NULL und bleiben stehen.
    ("prediction_players", "owner_id"),
    ("qa_conversations", "user_id"),
    ("qa_conversation_turns", "user_id"),
    ("assistant_checks", "user_id"),
    ("qa_shares", "user_id"),
    ("qa_answer_records", "owner_id"),
    ("deep_research_jobs", "user_id"),
    ("quiz_answers", "owner_id"),
    ("quiz_ratings", "owner_id"),
    ("quiz_daily", "owner_id"),
    ("quiz_blitz", "owner_id"),
    ("quiz_duels", "owner_id"),
    ("quiz_duel_players", "owner_id"),
    ("user_quiz_questions", "owner_id"),
    ("user_activity", "owner_id"),
    # Feedback wird mitgelöscht: Es ist eine Nachricht dieser Person. Die
    # Betreiber-Kopie liegt ohnehin als E-Mail außerhalb der Datenbank, es
    # geht also keine Erkenntnis verloren.
    ("feedback", "owner_id"),
    ("password_reset_tokens", "user_id"),
    ("email_verification_tokens", "user_id"),
    ("web_user_roles", "user_id"),
    ("mcp_tokens", "owner_id"),
    ("mcp_oauth_grants", "owner_id"),
    ("mcp_oauth_retired", "owner_id"),
    ("mcp_oauth_codes", "owner_id"),
    ("mcp_calls", "owner_id"),
    # Verschlüsselte Notizen: ohne diese beiden bliebe nach der Löschung ein
    # Rest stehen, den niemand mehr lesen kann — aber eben doch ein Rest.
    ("note_keys", "owner_id"),
    ("note_key_versions", "owner_id"),
    ("note_passkeys", "owner_id"),
    # Passkeys zum Anmelden samt offener Challenges (die einer laufenden
    # Registrierung tragen Adresse und Namen).
    ("web_passkeys", "owner_id"),
    ("webauthn_challenges", "owner_id"),
    ("user_notes", "owner_id"),
    # Gemeinsame Notizen: Die Mitgliedschaft und die eigenen Einladungen gehen
    # mit. Eine Notiz, die das Konto leitet, gibt `delete_web_user` VORHER an
    # das älteste übrige Mitglied ab (oder löscht sie, wenn keins da ist) —
    # sonst verschwände sie für alle, die noch daran schreiben.
    ("shared_note_members", "user_id"),
    ("shared_note_invites", "owner_id"),
    ("shared_notes", "owner_id"),
    # Einladungen per Adresse: die eigenen und die an das Konto; dazu das
    # Schlüsselpaar, für das andere den Notizschlüssel verpacken.
    ("shared_note_address_invites", "owner_id"),
    ("shared_note_address_invites", "user_id"),
    ("note_identities", "owner_id"),
)


@dataclass
class TopicRow:
    id: int
    owner_id: int
    chat_id: int
    name: str
    description: str
    created_at: str



def today_utc() -> date:
    """Der heutige Tag im Kalender der gespeicherten Zeitstempel — UTC.

    ``created_at``, ``created`` und die Tageszähler werden über
    ``datetime.utcnow()`` geschrieben. Wer eine Tagesreihe dagegen mit
    ``date.today()`` (Ortszeit) bildet, hat zwischen 22 und 24 Uhr CEST einen
    Tag Versatz: Der jüngste Eintrag liegt dann im „morgen" der Reihe und
    fehlt im „heute". Genau so scheiterten zwei Tests abends reproduzierbar
    und in der CI (UTC) nie.
    """
    return datetime.now(UTC).date()


def _tagesbeginn_utc() -> str:
    """Beginn des heutigen Tages in Oldenburg, als UTC-Zeitstempel im Format
    der gespeicherten `created`-Spalte (datetime.utcnow().isoformat())."""
    try:
        from zoneinfo import ZoneInfo
        jetzt = datetime.now(ZoneInfo("Europe/Berlin"))
    except Exception:  # noqa: BLE001 — ohne tzdata bleibt es beim UTC-Tag
        jetzt = datetime.now(UTC)
    start = jetzt.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(UTC).replace(tzinfo=None).isoformat(timespec="seconds")


def _begleitdateien_entfernen(pfad: Path) -> None:
    """Entfernt entbehrliche WAL-/SHM-Reste nach einem vollständigen Checkpoint.

    Ein nicht leerer WAL ist kein Rest: Er kann noch Daten tragen, die in der
    Hauptdatei fehlen. In diesem Fall darf der Start nicht mit der umbenannten
    Hauptdatei fortfahren.
    """
    wal = pfad.with_name(pfad.name + "-wal")
    shm = pfad.with_name(pfad.name + "-shm")
    if wal.exists() and wal.stat().st_size:
        raise RuntimeError(f"{wal} ist nach dem WAL-Checkpoint nicht leer")
    for rest in (wal, shm):
        rest.unlink(missing_ok=True)


def _umzug_von_nwz(ziel: Path) -> None:
    """Benennt eine noch vorhandene ``nwz.sqlite`` einmalig in ``ratslotse.sqlite`` um.

    Vor dem Umbenennen wird der WAL vollständig eingecheckt. Jeder Fehler lässt
    den Start bewusst scheitern: Ein vermeintlicher Fallback auf den alten Pfad
    wäre keiner, solange :class:`Store` danach den neuen Pfad öffnet, und könnte
    dadurch unbemerkt eine leere Konten-Datenbank anlegen.
    """
    # Nur der echte Nachfolgername darf eine benachbarte `nwz.sqlite` beanspruchen.
    if ziel.name != "ratslotse.sqlite":
        return
    alt = ziel.with_name("nwz.sqlite")

    try:
        if ziel.exists() and ziel.stat().st_size:
            if alt.exists() and alt.stat().st_size:
                # Beide gefüllt — das kann keine Maschine entscheiden. Weder
                # überschreiben wir eine davon, noch starten wir mit womöglich
                # veralteten Konten. Der Preflight muss diesen Zustand klären.
                raise RuntimeError(
                    "Zwei gefüllte Datenbanken nebeneinander: "
                    f"{ziel} ({ziel.stat().st_size} Bytes) und "
                    f"{alt} ({alt.stat().st_size} Bytes)")
            else:
                # Ein vorheriger Lauf kann nach dem erfolgreichen Rename beim
                # Entfernen der Begleitdateien abgebrochen sein. Erst wenn die
                # Bereinigung gelingt, darf Store das bereits gefüllte Ziel öffnen.
                # Das gilt auch für eine alte 0-Byte-Hauptdatei: Ihr WAL könnte
                # trotzdem noch nicht eingecheckte Daten enthalten.
                _begleitdateien_entfernen(alt)
            return

        if not alt.exists():
            # Auch ohne Hauptdatei kann ein alter WAL Daten enthalten. Ihn zu
            # ignorieren und eine frische Zieldatei anzulegen wäre Datenverlust.
            _begleitdateien_entfernen(alt)
            if ziel.exists():
                _begleitdateien_entfernen(ziel)
            return
        if not alt.stat().st_size:
            _begleitdateien_entfernen(alt)
            if ziel.exists():
                _begleitdateien_entfernen(ziel)
            return

        conn = sqlite3.connect(alt.resolve().as_uri() + "?mode=rw", uri=True, timeout=15)
        try:
            ergebnis = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if ergebnis is None or len(ergebnis) < 3:
                raise RuntimeError("wal_checkpoint(TRUNCATE) lieferte kein gültiges Ergebnis")
            busy, wal_seiten, eingecheckte_seiten = map(int, ergebnis[:3])
            if busy or wal_seiten != eingecheckte_seiten:
                raise RuntimeError(
                    "WAL-Checkpoint unvollständig "
                    f"(busy={busy}, wal={wal_seiten}, eingecheckt={eingecheckte_seiten})")

            # Ein erfolgreicher Checkpoint allein reicht nicht: Eine andere,
            # gerade untätige WAL-Verbindung blockiert ihn nicht und könnte nach
            # dem Rename weiter unter dem alten Namen schreiben. Der Wechsel in
            # den DELETE-Modus verlangt exklusiven Zugriff auf den WAL-Zustand
            # und scheitert schon bei einer solchen Fremdverbindung. Die danach
            # gehaltene EXCLUSIVE-Transaktion schließt das Fenster bis zum Rename.
            modus = conn.execute("PRAGMA journal_mode=DELETE").fetchone()
            if not modus or str(modus[0]).lower() != "delete":
                raise RuntimeError(f"Journal-Modus konnte nicht exklusiv beendet werden: {modus}")
            conn.execute("BEGIN EXCLUSIVE")

            if ziel.exists():
                # Eine LEERE Zieldatei ist kein Umzug, sondern ein Stolperstein. Sie
                # wird erst nach dem erfolgreichen Checkpoint entfernt. Falls sie
                # inzwischen gefüllt wurde, brechen wir ab statt sie zu überschreiben.
                if ziel.stat().st_size:
                    raise RuntimeError(f"{ziel} wurde während des Umzugs befüllt")
                _begleitdateien_entfernen(ziel)
                ziel.unlink()
                logger.warning(
                    "Leere %s entfernt — sie hätte den Umzug von %s blockiert.",
                    ziel.name, alt.name)

            alt.rename(ziel)
        finally:
            conn.close()
        # Die Hauptdatei ist jetzt vollständig am Ziel. Reste unter dem alten
        # Namen bleiben trotzdem ein harter Fehler; der nächste Start versucht
        # ihre Bereinigung erneut, bevor er das Ziel öffnet.
        _begleitdateien_entfernen(alt)
        logger.warning("Datenbank umgezogen: %s → %s", alt.name, ziel.name)
    except Exception as exc:  # noqa: BLE001 — jeder Fehler muss den Start stoppen
        logger.exception(
            "Umzug von %s nach %s fehlgeschlagen — Start wird zum Schutz der Daten abgebrochen",
            alt, ziel)
        raise RuntimeError(f"Sicherer Datenbank-Umzug von {alt} nach {ziel} fehlgeschlagen") from exc


#: Die vier deutschen Tabellennamen der Konten-Datenbank und ihre Nachfolger
#: (01.09.2026). Nach Länge sortiert: `qa_conversation_turns` vor `qa_conversations`.
TABELLEN_UMBENANNT: list[tuple[str, str]] = [
    ("qa_gespraech_turns", "qa_conversation_turns"),
    ("qa_gespraeche", "qa_conversations"),
    ("migrationsmarken", "migration_marks"),
    ("vorlage_follows", "template_follows"),
]

#: So viele Tage Verlauf werden je Fehlerart aufgehoben. Mehr zeigt keine
#: Grafik, und jeder weitere Tag ist Text in einer Spalte.
VERLAUF_TAGE = 30


def _verlauf_lesen(roh: str | None) -> dict[str, int]:
    """Den Tagesverlauf aus der Spalte holen. Kaputtes gilt als leer."""
    try:
        d = json.loads(roh) if roh else {}
        return {str(k): int(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except (ValueError, TypeError):
        return {}


def _verlauf_plus(roh: str | None, tag: str) -> dict[str, int]:
    """Einen Tag hochzählen und auf die letzten Tage beschneiden."""
    d = _verlauf_lesen(roh)
    d[tag] = d.get(tag, 0) + 1
    if len(d) > VERLAUF_TAGE:
        for alt in sorted(d)[:-VERLAUF_TAGE]:
            del d[alt]
    return d


def vorhandene_werte(conn: sqlite3.Connection, tabelle: str, spalte: str,
                     werte: list[str]) -> set[str]:
    """Welche dieser Werte stehen in ``tabelle.spalte`` noch? — eine Leseabfrage.

    Die Vorfrage jeder Werte-Migration: Sie kostet einen Durchlauf der
    Tabelle, aber keine Schreibsperre. Ein ``UPDATE`` je Wert kostete bis
    09/2026 beides, und zwar je HTTP-Anfrage (s. ``Store._werte_umschreiben``).
    """
    if not werte:
        return set()
    platzhalter = ", ".join("?" for _ in werte)
    return {r[0] for r in conn.execute(
        f"SELECT DISTINCT {spalte} FROM {tabelle} WHERE {spalte} IN ({platzhalter})",
        werte)}


#: An answer that rests on an attachment cites it as [A4] (``council/qa.py``).
_CITED_ATTACHMENT = re.compile(r"\[A\d+\]")


def _without_locked(question: str, answer: str, *rest: Any) -> tuple[Any, ...]:
    """A question with its answer and what belongs to it, as it may be stored
    and shown: without the names of locked people (``kern/person_lock.py``).
    Who gave up a mandate may be named in the answer to exactly that."""
    mandate = person_lock.about_mandate(question or "")
    return person_lock.mask_tree((question, answer, *rest), mandate=mandate)


def _without_source(answer: str | None, sources: str | None) -> bool | None:
    """Does a stored answer name no source? ``None`` where the question does
    not arise: Lotti's explanations of a page carry no ``cited`` at all, and a
    counter-question has not searched yet."""
    try:
        stored = json.loads(sources or "{}") or {}
    except (ValueError, TypeError):
        return True
    if stored and ("cited" not in stored or stored.get("unclear")):
        return None
    return not stored.get("cited") and not _CITED_ATTACHMENT.search(answer or "")


class Store:
    def __init__(self, path: str | Path, *, einmal: bool = False):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        require_database_available(self.path)
        _umzug_von_nwz(self.path)
        self._conn = sqlite3.connect(self.path, timeout=15, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        # SQLites eingebautes lower() kennt nur ASCII — „Cäcilienbrücke" bliebe
        # damit groß-A-Ä-blind. Für Titel-Suchen (qa_conversations) rechnet Python.
        self._conn.create_function("unicode_lower", 1,
                                   lambda t: t.lower() if isinstance(t, str) else t)
        # WAL allows concurrent readers/writer (bot + cron + web API share this
        # file); busy_timeout lets writers wait instead of failing immediately.
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        # VOR dem Schema — sonst legt `CREATE TABLE IF NOT EXISTS` die neue
        # Tabelle leer an und die Umbenennung unterbleibt für immer
        # (s. `_web_users_spalten_nachziehen`, derselbe Fehler spaltenweise).
        # Einmal je Prozess und Schema-Stand, s. kern/einrichtung.py.
        def _einrichten() -> None:
            self._tabellen_umbenennen()
            self._conn.executescript(SCHEMA)
            self._conn.commit()
            self._migrate()
            self._zeitungsreste_entfernen()
        einmal_einrichten(self._conn, self.path, _einrichten, einmal=einmal)

    def _werte_umschreiben(self, tabelle: str, spalte: str,
                           paare: list[tuple[str, str]]) -> None:
        """Schreibt gespeicherte WERTE um — idempotent, und ohne Schreibsperre,
        solange es nichts zu tun gibt.

        Das Gegenstück zu :meth:`_spalten_umbenennen`: Manche Begriffe stehen
        nicht als Spaltenname, sondern als Inhalt einer Zeile
        (``quiz_answers.category = 'geschichte'``). Wird nur die Spalte
        migriert, findet jede Abfrage danach nichts mehr.

        **Erst lesen, dann schreiben.** Der Store entsteht je HTTP-Anfrage,
        und ein ``UPDATE`` ohne Treffer holt sich trotzdem die Schreibsperre
        der Datei. Bis 09/2026 waren das 41 Sperren je Anfrage an
        ``ratslotse.sqlite``, 23 davon Durchläufe der indexlosen ``llm_usage``
        (73 ms) — jede Leseanfrage war damit ein Schreiber, und ein Schwung
        gleichzeitiger Anfragen (Startseite plus Admin-Panel) lief sich in
        „database is locked" fest, zwölfmal in sieben Tagen. Dieselbe Falle
        beschreibt :meth:`_marke_gesetzt` für die Marken; der Wächter ist
        ``tests/test_store_start_neben_schreiber.py``. Eine Leseabfrage je
        Tabelle sagt, welche alten Werte noch da sind; nur für die wird
        geschrieben.
        """
        vorhanden = {r[1] for r in self._conn.execute(f"PRAGMA table_info({tabelle})")}
        if spalte not in vorhanden:
            return
        alte = vorhandene_werte(self._conn, tabelle, spalte, [alt for alt, _ in paare])
        for alt, neu in paare:
            if alt not in alte:
                continue
            cur = self._conn.execute(
                f"UPDATE {tabelle} SET {spalte} = ? WHERE {spalte} = ?", (neu, alt))
            if cur.rowcount:
                self._conn.commit()
                logging.getLogger("kern.store").warning(
                    "Werte umgeschrieben: %s.%s %r → %r (%d Zeilen)",
                    tabelle, spalte, alt, neu, cur.rowcount)

    #: Zwei Spalten, die der Umbau auf englische Bezeichner (01.09.2026)
    #: im CODE umbenannt hat, ohne eine Migration mitzuliefern.
    _WEB_USERS_UMBENANNT = [("qa_speichern", "saves_conversations"),
                            ("limits_frei", "limits_unlocked")]

    def _web_users_spalten_nachziehen(self) -> None:
        """`qa_speichern`/`limits_frei` auf ihre englischen Namen bringen.

        Zwei Fälle, und der zweite ist der unangenehme:

        * **Nur die alte Spalte da** — schlichtes Umbenennen.
        * **Beide da, die neue leer.** So sah dev nach dem Deploy aus: Der
          `ALTER TABLE`-Block prüfte auf den NEUEN Namen, fand ihn nicht und
          legte die Spalte leer an; die Daten blieben in der alten. Dann muss
          erst der Inhalt hinüber und die alte weg, sonst benennt sich nichts
          mehr um (der Zielname ist ja belegt) und die Werte bleiben
          unsichtbar.

        Idempotent: Nach dem ersten Lauf sind es zwei PRAGMA-Abfragen.
        """
        vorhanden = {r[1] for r in self._conn.execute("PRAGMA table_info(web_users)")}
        if not vorhanden:
            return
        log = logging.getLogger("kern.store")
        for alt, neu in self._WEB_USERS_UMBENANNT:
            if alt not in vorhanden:
                continue
            if neu in vorhanden:
                # Die leer danebengelegte Spalte: Inhalt retten, dann weg.
                with self._conn:
                    self._conn.execute(
                        f"UPDATE web_users SET {neu} = {alt} WHERE {neu} IS NULL")
                    self._conn.execute(f"ALTER TABLE web_users DROP COLUMN {alt}")
                log.warning("web_users.%s in %s übernommen und entfernt", alt, neu)
            else:
                with self._conn:
                    self._conn.execute(
                        f"ALTER TABLE web_users RENAME COLUMN {alt} TO {neu}")
                log.warning("Spalte umbenannt: web_users.%s → %s", alt, neu)

    def _spalten_umbenennen(self, tabelle: str, paare: list[tuple[str, str]]) -> None:
        """Benennt Spalten um, sofern sie noch alt heißen — idempotent.

        SQLite zieht Indizes und Fremdschlüssel dabei selbst nach (geprüft:
        ``idx_qa_turns_gespraech`` zeigt nach dem Lauf auf die neue Spalte).
        Läuft bei jedem Start; nach dem ersten Mal ist es ein PRAGMA und sonst
        nichts.
        """
        vorhanden = {r[1] for r in self._conn.execute(f"PRAGMA table_info({tabelle})")}
        if not vorhanden:                      # Tabelle gibt es (noch) nicht
            return
        for alt, neu in paare:
            if alt in vorhanden and neu not in vorhanden:
                with self._conn:
                    self._conn.execute(
                        f"ALTER TABLE {tabelle} RENAME COLUMN {alt} TO {neu}")
                logging.getLogger("kern.store").warning(
                    "Spalte umbenannt: %s.%s → %s", tabelle, alt, neu)

    def _tote_spalten_entfernen(self, tabelle: str, spalten: list[str]) -> None:
        """Entfernt Spalten, die nirgends mehr gelesen werden — idempotent.

        Braucht SQLite ≥ 3.35 (Prod und Dev: 3.45). Eine Spalte, die noch in
        einem Index steckt, ließe sich nicht entfernen — diese drei tun das
        nicht (geprüft).
        """
        vorhanden = {r[1] for r in self._conn.execute(f"PRAGMA table_info({tabelle})")}
        for spalte in spalten:
            if spalte in vorhanden:
                with self._conn:
                    self._conn.execute(f"ALTER TABLE {tabelle} DROP COLUMN {spalte}")
                logging.getLogger("kern.store").warning(
                    "Tote Spalte entfernt: %s.%s", tabelle, spalte)

    def _prompts_tabelle_entfernen(self) -> None:
        """Die Tabelle der Prompt-Overrides fallen lassen — mit Protokoll."""
        vorhanden = self._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='prompts'").fetchone()
        if not vorhanden:
            return
        log = logging.getLogger("kern.store")
        for key, content in self._conn.execute("SELECT key, content FROM prompts"):
            log.warning("Prompt-Override wird verworfen: %s — %r", key, (content or "")[:400])
        with self._conn:
            self._conn.execute("DROP TABLE prompts")
        log.warning("Tabelle `prompts` entfernt (Prompt-Overrides ausgebaut).")

    #: JSON-Schlüssel, die in gespeicherten Blobs mit umgezogen sind. NUR
    #: diese — `haltung`, `einig`, `auszug`, `top`, `art` und die Blocknamen
    #: (`debatten`, `presse`, `anlagen`, `parteien`) bleiben, wie sie sind.
    _JSON_SCHLUESSEL = {
        "sprecher": "speaker", "partei": "party", "datum": "date", "titel": "title",
        "hinweis": "note", "quellen": "sources", "bericht": "report",
        "frage": "question", "antwort": "answer", "wert": "value",
        "einheit": "unit", "grund": "reason", "stand": "as_of",
        "gremium": "committee", "fassung": "version", "schluessel": "key",
    }

    #: Die BLOCKNAMEN derselben Nutzlast — der zweite Schnitt (01.09.2026).
    #:
    #: Der erste Lauf hat sie bewusst stehen lassen. Sie stehen nicht nur auf
    #: der Leitung, sondern als JSON-Blob in `qa_conversation_turns.sources`:
    #: Ohne diesen Umzug fänden gespeicherte Gespräche ihre Presse-, Debatten-
    #: und Anlagen-Blöcke nicht wieder und zeigten sie leer.
    #:
    #: Bewusst NICHT drin: `art`, `nr`, `top` und `auszug` — sie sitzen eine
    #: Ebene tiefer und sind zu allgemein, um sie über den ganzen Baum zu
    #: ersetzen. `kvonr` und `ksinr` sind RIS-Kürzel wie `ris` oder `lsn`.
    _QA_QUELLEN_SCHLUESSEL = {
        "presse": "press_releases", "debatten": "debates",
        "anlagen": "attachments", "planungen": "planning_procedures",
        "parteien": "parties", "sitzungen": "sessions", "grafik": "chart",
        "gelesen": "documents_read", "zeitraum": "period", "kontext": "context",
        "recherche": "research", "geld": "money", "beleglage": "evidence_level",
        "facetten": "facets", "facetten_fertig": "facets_done",
        "facetten_namen": "facet_names", "facetten_gesamt": "facets_total",
        "ohne_beitraege": "without_speeches",
        # `nachkomma` und `mehr` stehen BEWUSST nicht hier: Sie sind keine
        # Namen dieser Nutzlast, sondern Props der ganzen Grafik-Familie
        # (`components/grafik/*`), die sich der Haushalt mit der KI-Antwort
        # teilt. Sie umzubenennen hieße, zwanzig Dateien quer durch den
        # Haushalt anzufassen — ein eigener Schnitt, nicht dieser.
    }

    #: Eine Ebene TIEFER als die Blocknamen: die Felder der Zeilen.
    #:
    #: In #913 hatte ich sie als „zu allgemein für einen Lauf über den ganzen
    #: Baum" liegen gelassen. Sie stehen damit aber als letzte deutsche FELDER
    #: in der OpenAPI-Doku — und die soll durchgehend englisch sein. Die
    #: Pfad-Auszählung der 113 echten Prod-Blöcke zeigt, dass jeder dieser
    #: Namen dort GENAU EINE Bedeutung hat: `art` nur in `debatten[]` und
    #: `planungen[]` (beide „Art"), `top` und `protokoll_*` nur in
    #: `debatten[]`, `nr` nur in `anlagen[]`, `auszug` in `debatten[]` und
    #: `anlagen[]`. Damit ist der Lauf über den Baum hier belegbar sicher.
    #:
    #: EIGENE Karte und EIGENE Marke, nicht `_QA_QUELLEN_SCHLUESSEL` erweitert:
    #: Dessen Marke ist auf `dev` seit #913 gesetzt, eine Erweiterung liefe dort
    #: nie wieder an.
    _QA_ZEILEN_SCHLUESSEL = {
        "art": "kind", "top": "agenda_item", "auszug": "excerpt",
        "protokoll_url": "minutes_url", "protokoll_seite": "minutes_page",
        "nr": "number", "haltung": "stance", "einig": "unanimous",
    }

    #: Vierter Blob-Lauf (01.09.2026): der Ortsbereich in `location_matches`.
    #: Eigene Karte, eigene Marke — die drei früheren sind auf dev gesetzt.
    _QA_ORTE_SCHLUESSEL = {"ortsbereich_id": "local_area_id"}

    def _marke_gesetzt(self, marke: str) -> bool:
        """Ist dieser Migrationsschritt schon gelaufen? — OHNE zu schreiben.

        Der Punkt ist das „ohne". ``_migrate()`` läuft bei jedem Store-Aufbau,
        und der passiert je HTTP-Request (``Depends(get_store)``). Wer die
        Marken-Tabelle mit ``CREATE TABLE IF NOT EXISTS`` in einem
        ``with self._conn:`` anlegt, BEVOR er die Marke liest, versucht bei
        jeder einzelnen Anfrage eine Schreibtransaktion auf einer Datenbank, an
        der ein Dienst hängt — und bekommt unter Gleichlauf „database is
        locked". Gemessen: zwölf solche Versuche je Request, allein aus
        ``_json_schluessel_umbenennen``.

        Existiert die Tabelle noch nicht, gilt der Schritt als nicht gelaufen;
        angelegt wird sie erst von dem, der wirklich etwas zu schreiben hat.
        """
        if not self._table_cols("migration_marks"):
            return False
        return bool(self._conn.execute(
            "SELECT 1 FROM migration_marks WHERE marke = ?", (marke,)).fetchone())

    def _kontostand_disabled_nachziehen(self) -> None:
        """Abgeschaltete Konten von ``pending`` auf ``disabled`` heben — einmalig.

        Der Bestand kennt nur zwei Werte, und ``pending`` trägt beide
        Wartezustände. Auseinanderhalten lassen sie sich rückwirkend genau an
        einem Merkmal: Wer die Adresse **bestätigt** hat und trotzdem nicht
        aktiv ist, wurde von einem Admin abgeschaltet. Wer sie nicht bestätigt
        hat, wartet auf sich selbst.

        **Warum mit Marke und nicht bei jedem Start.** ``verify_email`` setzt
        erst ``email_verified``, dann den Status — dazwischen liegt ein Moment,
        in dem eine völlig normale Bestätigung wie ein abgeschaltetes Konto
        aussieht. Liefe dieser Schritt bei jedem Öffnen des Stores, könnte ein
        paralleler Prozess genau dort zuschlagen und das Konto auf ``disabled``
        festnageln. Einmal je Datenbank ist zudem das, was der Schritt
        inhaltlich ist: das Nachziehen einer Modelländerung, kein Dauerzustand.

        ``blocked`` wird gleich mit eingesammelt: Der Wert stand seit jeher im
        API-Vertrag, geschrieben hat ihn nie eine Zeile Produktivcode.
        """
        marke = "kontostand_disabled_2026_09"
        if self._marke_gesetzt(marke):
            return
        spalten = self._table_cols("web_users")
        if not spalten or "email_verified" not in spalten:
            return
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS migration_marks ("
                "marke TEXT PRIMARY KEY, gesetzt_am TEXT NOT NULL)")
            cur = self._conn.execute(
                "UPDATE web_users SET status = 'disabled' "
                "WHERE status = 'pending' AND email_verified = 1")
            abgeschaltet = cur.rowcount
            cur = self._conn.execute(
                "UPDATE web_users SET status = 'disabled' WHERE status = 'blocked'")
            blockiert = cur.rowcount
            self._conn.execute(
                "INSERT OR REPLACE INTO migration_marks (marke, gesetzt_am) "
                "VALUES (?, datetime('now'))", (marke,))
        if abgeschaltet or blockiert:
            logging.getLogger("kern.store").warning(
                "Kontostand nachgezogen: %d abgeschaltet, %d aus 'blocked' → 'disabled'",
                abgeschaltet, blockiert)

    def _json_schluessel_umbenennen(self, tabelle: str, spalte: str, marke: str,
                                    karte: dict[str, str] | None = None) -> None:
        """Die Schlüssel INNERHALB eines JSON-Blobs nachziehen — einmalig.

        Die Spalten sind längst englisch, ihr INHALT nicht: Ein gespeicherter
        Gesprächsverlauf trägt seine Debattenzeilen mit `sprecher`/`partei`/
        `datum`. Die Oberfläche liest sie neuerdings englisch und zeigte
        deshalb leere Namen. Eine Marke sorgt dafür, dass der Umbau genau
        einmal läuft und frisch geschriebene Zeilen nicht noch einmal trifft.

        `karte` sagt, WELCHE Schlüssel umziehen; ohne Angabe die alte
        Feld-Karte. Sie gehört zum Aufruf und nicht in die Methode, weil der
        Umbau in Schnitten passiert: Der erste Lauf ließ die Blocknamen
        (`presse`, `debatten`, `anlagen`, `parteien`) bewusst stehen, der
        zweite zieht genau die nach. Eine gemeinsame Karte hätte beim zweiten
        Lauf auch Schlüssel getroffen, die der erste absichtlich verschont
        hat — und die Marke des ersten Laufs hätte den zweiten verschluckt.
        """
        import json as _js
        if self._marke_gesetzt(marke):
            return
        spalten = {r[1] for r in self._conn.execute(f"PRAGMA table_info({tabelle})")}
        if spalte not in spalten:
            return

        paare = self._JSON_SCHLUESSEL if karte is None else karte

        def um(x):
            if isinstance(x, dict):
                return {paare.get(k, k): um(v) for k, v in x.items()}
            if isinstance(x, list):
                return [um(v) for v in x]
            return x

        geaendert = []
        for rid, roh in self._conn.execute(f"SELECT rowid, {spalte} FROM {tabelle} "
                                           f"WHERE {spalte} IS NOT NULL"):
            try:
                daten = _js.loads(roh)
            except (ValueError, TypeError):
                continue
            neu = _js.dumps(um(daten), ensure_ascii=False)
            if neu != roh:
                geaendert.append((neu, rid))
        with self._conn:
            # Die Marken-Tabelle entsteht HIER, im schreibenden Zweig — nicht
            # oben beim Lesen (siehe `_marke_gesetzt`).
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS migration_marks ("
                "marke TEXT PRIMARY KEY, gesetzt_am TEXT NOT NULL)")
            if geaendert:
                self._conn.executemany(
                    f"UPDATE {tabelle} SET {spalte} = ? WHERE rowid = ?", geaendert)
            self._conn.execute(
                "INSERT OR REPLACE INTO migration_marks (marke, gesetzt_am) "
                "VALUES (?, datetime('now'))",
                (marke,))
        if geaendert:
            logging.getLogger("kern.store").warning(
                "JSON-Schlüssel nachgezogen: %s.%s (%d Zeilen)", tabelle, spalte, len(geaendert))

    def _tabellen_umbenennen(self) -> None:
        """Die vier deutschen Tabellennamen umziehen — einmalig, VOR dem Schema.

        Drei Fälle wie in `council/store.py::_tabellen_umbenennen`: nur alt →
        umbenennen; beide da, neue leer → leere weg, dann umbenennen; beide
        gefüllt → nichts anfassen, beide Zeilenzahlen ins Log.
        """
        log = logging.getLogger("kern.store")
        vorhanden = {r[0] for r in self._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not vorhanden:
            return

        def zeilen(t: str) -> int:
            try:
                return self._conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            except sqlite3.OperationalError as fehler:
                if not tabelle_fehlt(fehler):
                    raise
                return 0

        for alt, neu in TABELLEN_UMBENANNT:
            if alt not in vorhanden:
                continue
            if neu in vorhanden:
                if zeilen(neu):
                    log.warning("Zwei gefüllte Tabellen nebeneinander: %s (%d) und %s (%d) — "
                                "bitte von Hand prüfen, es wird nichts angefasst.",
                                alt, zeilen(alt), neu, zeilen(neu))
                    continue
                with self._conn:
                    self._conn.execute(f"DROP TABLE {neu}")
                log.warning("Leere %s entfernt — sie hätte den Umzug blockiert.", neu)
            with self._conn:
                self._conn.execute(f"ALTER TABLE {alt} RENAME TO {neu}")
            vorhanden.discard(alt); vorhanden.add(neu)
            log.warning("Tabelle umbenannt: %s → %s", alt, neu)

    def _rollen_aus_spalte_uebernehmen(self) -> None:
        """Einmalig: `web_users.role` → Zeilen in `web_user_roles`.

        Läuft genau einmal je Datenbank (Marke). Danach schreibt nur noch
        `set_web_user_roles()` beide Seiten, und die Spalte ist ein abgeleitetes
        Schaufenster (Begründung am Tabellen-Schema).

        Konten mit der Standardrolle bekommen bewusst KEINE Zeile: „user" ist
        die Abwesenheit besonderer Rechte, und eine Zeile je Konto wäre eine
        Behauptung, die beim nächsten Rollen-Umbau gepflegt werden müsste.
        """
        marke = "rollen_n_m_2026_09"
        log = logging.getLogger("kern.store")
        # ERST LESEN, DANN SCHREIBEN. `_migrate()` läuft bei jedem
        # Store-Aufbau, und der passiert je HTTP-Request (`Depends(get_store)`).
        # Ein `CREATE TABLE IF NOT EXISTS` in einem `with self._conn:` versucht
        # dort bei JEDEM Request eine Schreibtransaktion — auf einer Datenbank,
        # an der schon ein Dienst hängt. Ist die Marke gesetzt, schreibt dieser
        # Schritt jetzt gar nichts mehr.
        if self._marke_gesetzt(marke):
            return
        if not self._table_cols("web_users"):
            return
        from kern import roles as _roles
        now = datetime.utcnow().isoformat(timespec="seconds")
        zeilen = self._conn.execute(
            "SELECT id, role FROM web_users WHERE role IS NOT NULL AND role != ?",
            (_roles.DEFAULT_ROLE,)).fetchall()
        uebernommen = [(r["id"], r["role"], now) for r in zeilen
                       if r["role"] in _roles.ROLES]
        # Eine unbekannte Rolle in einer gewachsenen Datenbank wird gemeldet,
        # nicht stillschweigend geschluckt: Sie ist entweder ein Tippfehler von
        # `grant_admin.py` oder eine Rolle, die jemand ausgebaut hat — beides
        # will man sehen, bevor jemand seine Rechte verliert.
        for r in zeilen:
            if r["role"] not in _roles.ROLES:
                log.warning("Konto %s trägt die unbekannte Rolle %r — nicht übernommen.",
                            r["id"], r["role"])
        try:
            with self._conn:
                self._conn.execute(
                    "CREATE TABLE IF NOT EXISTS migration_marks ("
                    "marke TEXT PRIMARY KEY, gesetzt_am TEXT NOT NULL)")
                self._conn.executemany(
                    "INSERT OR IGNORE INTO web_user_roles (user_id, role, granted_at) "
                    "VALUES (?, ?, ?)", uebernommen)
                self._conn.execute(
                    "INSERT OR REPLACE INTO migration_marks (marke, gesetzt_am) VALUES (?, ?)",
                    (marke, now))
        except sqlite3.OperationalError as exc:
            # „database is locked": Ein anderer Request ist gerade beim selben
            # Schritt. Das darf DIESEN Request nicht mit 500 abbrechen — genau
            # das passiert sonst im Gedränge direkt nach einem Neustart, wenn
            # mehrere Anfragen gleichzeitig auf eine noch nicht migrierte
            # Datenbank treffen. Der Schritt ist idempotent und durch die Marke
            # gedeckelt; der nächste Request holt ihn nach.
            #
            # Die Ausnahme ist bewusst eng: Alles außer einer Sperre fliegt
            # weiter. Eine kaputte Migration soll laut sein.
            if "locked" not in str(exc) and "busy" not in str(exc).lower():
                raise
            log.warning("Rollen-Übernahme verschoben (Datenbank belegt): %s", exc)
            return
        if uebernommen:
            log.info("Rollen übernommen: %d Konten aus web_users.role", len(uebernommen))

    def _migrate(self) -> None:
        # 08/2026: Die Prompt-Overrides sind ausgebaut — die Prompt-Texte leben
        # nur noch als Code in `kern/prompts.py` (Tims Entscheidung,
        # 31.08.2026). Die Tabelle darf mit; gemessen war sie auf dev leer und
        # auf Prod gar nicht angelegt. Sollte in einer unbekannten Umgebung
        # doch etwas darin stehen, landet es vorher im Log — ein stillschweigend
        # gelöschter, von Hand geschriebener Prompttext wäre ein schlechter Tausch.
        self._prompts_tabelle_entfernen()
        for tabelle, spalte in (("qa_conversation_turns", "sources"),
                                ("qa_shares", "extras"),
                                ("deep_research_jobs", "sources")):
            self._json_schluessel_umbenennen(tabelle, spalte, f"json_englisch_{tabelle}_{spalte}")
            # Zweiter Schnitt: die Blocknamen, die der erste stehen ließ.
            # EIGENE Marke — sonst verschluckt die des ersten Laufs diesen.
            self._json_schluessel_umbenennen(
                tabelle, spalte, f"json_bloecke_{tabelle}_{spalte}",
                self._QA_QUELLEN_SCHLUESSEL)
            # Dritter Schnitt: die Feldnamen IN den Zeilen der Blöcke.
            self._json_schluessel_umbenennen(
                tabelle, spalte, f"json_zeilen_{tabelle}_{spalte}",
                self._QA_ZEILEN_SCHLUESSEL)
            self._json_schluessel_umbenennen(
                tabelle, spalte, f"json_ortsbereich_{tabelle}_{spalte}",
                self._QA_ORTE_SCHLUESSEL)
        # 08/2026: Reste der NWZ-Abo-Prüfung. Seit der Ausgliederung des
        # Zeitungs-Scrapers liest sie kein Code mehr; auf Tims Anweisung
        # (30.08.2026) verschwinden sie samt Inhalt. Backup lag vor.
        self._tote_spalten_entfernen("web_users", [
            "nwz_username", "nwz_verified_at", "nwz_fulltext_allowed"])
        # Die Schnittstelle spricht Englisch, die Spalten ziehen nach.
        self._spalten_umbenennen("qa_conversations", [("titel", "title")])
        # Der ALTE Name ist die Quelle der Migration — in #859 hatte ein
        # Suchen-und-Ersetzen ihn mitgenommen und den Schritt wirkungslos
        # gemacht. Bestehende Datenbanken wären deutsch geblieben.
        self._spalten_umbenennen("user_quiz_questions", [("stadtteil", "district")])
        self._spalten_umbenennen("qa_shares", [
            ("frage", "question"), ("antwort", "answer"), ("quellen", "sources")])
        self._spalten_umbenennen("deep_research_jobs", [
            ("frage", "question"), ("bericht", "report"),
            ("quellen", "sources"), ("gesehen", "seen")])
        for tabelle in ("template_follows", "bookmarks"):
            self._spalten_umbenennen(tabelle, [("vorlage_nr", "template_number")])
        self._spalten_umbenennen("qa_conversation_turns", [
            ("gespraech_id", "conversation_id"), ("frage", "question"),
            ("antwort", "answer"), ("quellen", "sources")])
        # Die Quiz-Kategorien stehen als Daten in den Zeilen, in der
        # Antwort-Historie wie in den selbst gestellten Fragen.
        QUIZ_KATEGORIEN = [
            ("geschichte", "history"), ("orte", "places"), ("menschen", "people"),
            ("ratspolitik", "council_politics"), ("schaetzen", "estimation"),
        ]
        self._werte_umschreiben("quiz_answers", "category", QUIZ_KATEGORIEN)
        self._werte_umschreiben("user_quiz_questions", "category", QUIZ_KATEGORIEN)

        # Die Namen der LLM-Aufrufe, wie sie das Kosten-Tracking je Feature
        # zählt (`llm_usage.feature`, gesetzt über `_feature=` in `kern/llm.py`).
        #
        # ACHTUNG, zwei Namensräume mit denselben Wörtern: `qa_antwort`,
        # `deep_bericht`, `partei_meinungen` und vier weitere sind AUCH
        # Schlüssel in `kern/prompts.py::DEFAULTS`. Die bleiben stehen — ein
        # Suchen-und-Ersetzen über den blossen String hätte `prompts.get(…)`
        # ins Leere laufen lassen, ohne dass ein Test rot wird.
        self._werte_umschreiben("llm_usage", "feature", [
            ("anlagen_ocr", "attachment_ocr"), ("beschluss_orte", "decision_places"),
            ("deep_bericht", "deep_report"), ("deep_zerlegung", "deep_decomposition"),
            ("entitaeten_beschreibung", "entity_description"), ("entitaeten_ner", "entity_ner"),
            ("entity_dubletten", "entity_duplicates"), ("fundstueck_story", "daily_find_story"),
            ("livestream_transkript", "livestream_transcript"), ("partei_meinungen", "party_opinions"),
            ("protokoll_extraktion", "minutes_extraction"), ("qa_analyse", "qa_analysis"),
            ("qa_antwort", "qa_answer"), ("qa_einfach", "qa_simple"),
            ("social_kartentext", "social_card_text"), ("social_kritiker", "social_critic"),
            ("themen_klassifikation", "topic_classification"), ("themenfeld_rueckblick", "field_recap"),
            ("topic_auto_beschreibung", "topic_auto_description"), ("video_ergebnisse", "video_results"),
            ("wortbeitraege", "speeches"), ("ziel_bewertung", "goal_rating"),
            # Ein Experiment, das es im Code nicht mehr gibt — die 259 Zeilen
            # auf dev stehen aber weiter in der Kostenstatistik.
            ("exp_sitzungsklassifikation", "exp_session_classification"),
        ])
        # Dasselbe für die Nutzungszählung. `session` ist schon englisch; der
        # BLOCKNAME der Admin-Antwort heisst weiter `ki_frage` (API-Feldnamen
        # sind ein eigener Schnitt), s. `get_web_user_detail`.
        self._werte_umschreiben("user_activity", "feature", [
            ("recherche", "research"), ("ki_frage", "ai_question"),
        ])
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(topics)").fetchall()}
        if "chat_id" not in cols:
            admin = int(os.environ.get("TELEGRAM_CHAT_ID", 0))
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE topics ADD COLUMN chat_id INTEGER NOT NULL DEFAULT 0"
                )
                if admin:
                    self._conn.execute("UPDATE topics SET chat_id = ?", (admin,))
                    now = datetime.utcnow().isoformat(timespec="seconds")
                    self._conn.execute(
                        "INSERT OR IGNORE INTO users (chat_id, username, added_at) VALUES (?, ?, ?)",
                        (admin, "admin", now),
                    )
        # Reassign orphaned topics (chat_id=0) to admin — covers topics added
        # before chat_id was properly set in add_topic().
        orphan_count = self._conn.execute(
            "SELECT COUNT(*) FROM topics WHERE chat_id = 0"
        ).fetchone()[0]
        if orphan_count > 0:
            admin = int(os.environ.get("TELEGRAM_CHAT_ID", 0))
            if admin:
                with self._conn:
                    self._conn.execute(
                        "UPDATE topics SET chat_id = ? WHERE chat_id = 0", (admin,)
                    )
        # web_users gained status / NWZ-verification columns after the first cut.
        # Zuerst umbenennen, DANN die Spaltenliste lesen: Sonst hält der
        # nächste Block eine gewachsene Datenbank für unvollständig und legt
        # die neue Spalte LEER daneben, während die Daten in der alten liegen
        # bleiben. Genau das ist am 01.09.2026 auf dev passiert — die
        # Einwilligung „Gespräche speichern" stand danach für alle auf „nie
        # gefragt", obwohl sie in `qa_speichern` weiter da war.
        self._web_users_spalten_nachziehen()
        wu_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(web_users)").fetchall()}
        if wu_cols:
            for column in ("visit_started_at", "visit_previous_at", "visit_active_at"):
                if column not in wu_cols:
                    self._conn.execute(f"ALTER TABLE web_users ADD COLUMN {column} TEXT")
            with self._conn:
                if "status" not in wu_cols:
                    # Existing accounts predate approval — treat them as active.
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN status TEXT NOT NULL DEFAULT 'active'")
                if "token_version" not in wu_cols:
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0")
                if "topics_seen_at" not in wu_cols:
                    # NULL heißt „noch nie nachgesehen" — bestehende Konten
                    # behalten ihre Bubble, bis sie die Übersicht öffnen.
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN topics_seen_at TEXT")
                if "email_verified" not in wu_cols:
                    # Existing accounts predate email verification — treat them as
                    # verified so the new gate never locks anyone out.
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0")
                    self._conn.execute("UPDATE web_users SET email_verified = 1")
                if "onboarding" not in wu_cols:
                    # Onboarding-Fortschritt geräteübergreifend am Konto
                    # (JSON: {"steps": [...], "celebrated": bool}).
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN onboarding TEXT")
                # Sign in with Apple (RL-1002): stabile Apple-User-ID +
                # Kennzeichen, ob je ein eigenes Passwort gesetzt wurde.
                if "apple_sub" not in wu_cols:
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN apple_sub TEXT")
                if "display_name" not in wu_cols:
                    # Anzeigename für die persönliche Ansprache (Dashboard, Mails).
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN display_name TEXT")
                if "badges" not in wu_cols:
                    # Lotsen-Abzeichen (RL-U12): JSON {"earned": [...],
                    # "map_places": [...], "flags": [...]} — eigene Spalte
                    # neben dem Onboarding, damit sich beide nicht überschreiben.
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN badges TEXT")
                if "password_set" not in wu_cols:
                    self._conn.execute(
                        "ALTER TABLE web_users ADD COLUMN password_set INTEGER NOT NULL DEFAULT 1"
                    )
                if "notify_prefs" not in wu_cols:
                    # Design 30a: die sechs Anlass-Schalter als JSON.
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN notify_prefs TEXT")
                if "calendar_token" not in wu_cols:
                    # Kalender-Abo (ICS): das Geheimnis in der Abo-Adresse,
                    # beim ersten Abruf angelegt, einzeln erneuerbar.
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN calendar_token TEXT")
                if "council_person_id" not in wu_cols:
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN council_person_id INTEGER")
                if "saves_conversations" not in wu_cols:
                    # 6a①②: NULL = noch nie gefragt (Erstnutzungs-Karte),
                    # 1 = Gespräche speichern, 0 = bewusst aus.
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN saves_conversations INTEGER")
                # Admin-steuerbare Frage-Limits je Konto (10.08.26):
                # deep_limit = Recherchen/Tag (NULL = Standard, 0 = unbegrenzt,
                # N = eigenes Limit); limits_unlocked = 1 überspringt die
                # Rate-Limiter der Frage-Endpoints.
                #
                # JEDE Spalte prüft sich SELBST. Vorher hingen beide an
                # `deep_limit` — als `limits_frei` zu `limits_unlocked` wurde,
                # war `deep_limit` längst da, der Zweig lief nie, und die
                # Spalte fehlte auf jeder gewachsenen Datenbank. Aufgefallen
                # ist das nicht, weil `SELECT *` nicht wirft: `get()` lieferte
                # None, der Rate-Limiter griff stillschweigend immer.
                if "deep_limit" not in wu_cols:
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN deep_limit INTEGER")
                if "limits_unlocked" not in wu_cols:
                    self._conn.execute(
                        "ALTER TABLE web_users ADD COLUMN limits_unlocked INTEGER NOT NULL DEFAULT 0")
                # Einrichtungs-Assistent (Design 26a): welcher Schritt zuletzt
                # erreicht wurde. Eigene Spalten statt der onboarding-JSON —
                # die gehört der „Erste Schritte"-Tour, und der Erinnerungs-Cron
                # will ohnehin per SQL filtern statt JSON zu parsen.
                # Auch hier prüft jede Spalte sich selbst. Bisher hingen alle
                # fünf an `setup_step`; das ging gut, weil sie zusammen
                # eingeführt wurden — eine sechste hätte auf jeder gewachsenen
                # Datenbank gefehlt. `setup_reminded_at` verhindert, dass
                # jemand die Erinnerungsmail zweimal bekommt.
                for spalte, typ in (("setup_step", "INTEGER"), ("setup_started_at", "TEXT"),
                                    ("setup_updated_at", "TEXT"), ("setup_done_at", "TEXT"),
                                    ("setup_reminded_at", "TEXT")):
                    if spalte not in wu_cols:
                        self._conn.execute(
                            f"ALTER TABLE web_users ADD COLUMN {spalte} {typ}")
                # Ob der Zustellweg eine eigene Entscheidung ist (s. SCHEMA).
                # Bestandskonten bleiben NULL: Wer mit „off“ dasteht, wurde
                # entweder nie gefragt oder hat es selbst abgeschaltet — das
                # lässt sich nachträglich nicht unterscheiden, und eine
                # einzige Nachfrage ist der kleinere Fehler.
                if "delivery_decided_at" not in wu_cols:
                    self._conn.execute(
                        "ALTER TABLE web_users ADD COLUMN delivery_decided_at TEXT")
                # Womit das Konto angelegt wurde (Admin: „App oder Web?").
                # Bestandskonten bleiben NULL — sie sind vor der Messung
                # entstanden, und ein geratenes „web" wäre eine Behauptung.
                if "signup_client" not in wu_cols:
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN signup_client TEXT")
                # „Neu bei Ratslotse" (kern/releases.py). Bestandskonten
                # bleiben NULL — sie haben noch nie eine Karte weggeklickt und
                # sollen die des laufenden Releases sehen. Jede Spalte prüft
                # sich selbst (s. tests/test_web_users_spalten.py).
                if "news_seen_version" not in wu_cols:
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN news_seen_version TEXT")
                if "news_sent_version" not in wu_cols:
                    self._conn.execute("ALTER TABLE web_users ADD COLUMN news_sent_version TEXT")
        # Adresswechsel (09/2026): derselbe Bestätigungs-Token trägt jetzt
        # optional die neue Adresse. Die Spalte prüft sich SELBST — sie an
        # einer fremden Bedingung aufzuhängen ist genau der Fehler, den
        # `tests/test_web_users_spalten.py` festhält. Bestandszeilen bleiben
        # NULL und sind damit weiterhin Erstbestätigungen.
        evt_cols = self._table_cols("email_verification_tokens")
        if evt_cols and "new_email" not in evt_cols:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE email_verification_tokens ADD COLUMN new_email TEXT")
        # Bestätigungscode (10/2026): Dieselbe Mail trägt neben dem Link einen
        # sechsstelligen Code, den man dort eintippt, wo man angemeldet ist.
        # Beide Spalten prüfen sich selbst. Bestandszeilen bleiben ohne Code
        # (NULL) — ihr Link gilt weiter.
        evt_cols = self._table_cols("email_verification_tokens")
        if evt_cols and "code_hash" not in evt_cols:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE email_verification_tokens ADD COLUMN code_hash TEXT")
        if evt_cols and "code_attempts" not in evt_cols:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE email_verification_tokens "
                    "ADD COLUMN code_attempts INTEGER NOT NULL DEFAULT 0")
        # Rückmeldung an die absendende Person (09/2026). Die Spalte prüft sich
        # SELBST — s. tests/test_web_users_spalten.py. Bestandszeilen bleiben
        # NULL: Für alles, was vor dieser Möglichkeit erledigt wurde, ist
        # nichts rausgegangen, und das ist die richtige Auskunft.
        fb_cols = self._table_cols("feedback")
        if fb_cols and "notified_at" not in fb_cols:
            with self._conn:
                self._conn.execute("ALTER TABLE feedback ADD COLUMN notified_at TEXT")
        mcp_cols = self._table_cols("mcp_calls")
        if mcp_cols and "arg_values" not in mcp_cols:
            with self._conn:
                self._conn.execute("ALTER TABLE mcp_calls ADD COLUMN arg_values TEXT")
        for table, columns in (("council_agenda_matches", ("title", "template_number")),
                               ("user_notes", ("sealed_key", "title", "template_number")),
                               ("shared_notes", ("title", "template_number"))):
            there = self._table_cols(table)
            for column in columns:
                if there and column not in there:
                    with self._conn:
                        self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
        self._kontostand_disabled_nachziehen()
        # Die Rollen ziehen aus der Spalte in die Tabelle um (09/2026).
        # `web_user_roles` legt das SCHEMA selbst an (CREATE TABLE IF NOT
        # EXISTS läuft bei jedem Öffnen) — hier fehlt nur der Inhalt.
        self._rollen_aus_spalte_uebernehmen()
        # Aktivität trägt seit 09/2026 den Client (Admin: „App oder Web?").
        # Die Spalte gehört in den PRIMÄRSCHLÜSSEL — dieselbe Person kann am
        # selben Tag beides benutzen —, und den kann SQLite nicht ändern: also
        # Tabelle neu bauen und umkopieren. Die Altzeilen bekommen `unknown`
        # statt `web`: Sie stammen aus der Zeit vor der Messung, und ein
        # geratenes „web" wäre in der Statistik nicht von einer echten Messung
        # zu unterscheiden.
        ua_cols = self._table_cols("user_activity")
        if ua_cols and "client" not in ua_cols:
            with self._conn:
                self._conn.execute("""CREATE TABLE user_activity_neu (
                    owner_id INTEGER NOT NULL,
                    day      TEXT NOT NULL,
                    feature  TEXT NOT NULL,
                    client   TEXT NOT NULL DEFAULT 'unknown',
                    count    INTEGER NOT NULL DEFAULT 1,
                    PRIMARY KEY (owner_id, day, feature, client)
                )""")
                self._conn.execute(
                    "INSERT INTO user_activity_neu (owner_id, day, feature, client, count) "
                    "SELECT owner_id, day, feature, 'unknown', count FROM user_activity")
                self._conn.execute("DROP TABLE user_activity")
                self._conn.execute("ALTER TABLE user_activity_neu RENAME TO user_activity")
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_user_activity_day ON user_activity(day)")
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_user_activity_owner ON user_activity(owner_id)")
        self._migrate_assistant_checks_ohne_konto()
        # Schätzfrage-Slider für eigene Fragen (RL-U14-Erweiterung): Zahl-Felder
        # zur seit RL-U14 bestehenden Tabelle nachziehen.
        uq_cols = self._table_cols("user_quiz_questions")
        if uq_cols:
            with self._conn:
                for col, ddl in (("qtype", "TEXT NOT NULL DEFAULT 'mc'"), ("answer_value", "REAL"),
                                 ("answer_unit", "TEXT"), ("range_min", "REAL"), ("range_max", "REAL")):
                    if col not in uq_cols:
                        self._conn.execute(f"ALTER TABLE user_quiz_questions ADD COLUMN {col} {ddl}")
        # Geteilte Antworten tragen seit dem Bausteine-Nachtrag auch Debatten,
        # Presse, Anlagen und Parteien-Positionen — alte Zeilen bleiben ohne.
        # Lottis Gespräche teilen sich die Tabelle mit „Frag den Rat" — sie
        # brauchen nur ein Kennzeichen, welcher Fläche ein Gespräch gehört.
        qc_cols = self._table_cols("qa_conversations")
        if qc_cols and "kind" not in qc_cols:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE qa_conversations ADD COLUMN kind TEXT NOT NULL DEFAULT 'ask'")
        # Recherche Plus (23.09.2026): Welches Modell den Bericht schrieb und
        # ob das Recht `premium_models` den Ausschlag gab — beim Einreichen
        # festgehalten. Alte Zeilen bleiben ohne Modell und ohne Plus.
        dj_cols = self._table_cols("deep_research_jobs")
        if dj_cols and "model" not in dj_cols:
            with self._conn:
                self._conn.execute("ALTER TABLE deep_research_jobs ADD COLUMN model TEXT")
        if dj_cols and "premium" not in dj_cols:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE deep_research_jobs ADD COLUMN premium INTEGER NOT NULL DEFAULT 0")
        # Kontingent ab dem ersten Berichtstext (10/2026): Die Spalte prüft
        # sich selbst; Bestandszeilen bleiben 0 und zählen wie bisher.
        if dj_cols and "counts_against_quota" not in dj_cols:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE deep_research_jobs "
                    "ADD COLUMN counts_against_quota INTEGER NOT NULL DEFAULT 0")
        qs_cols = self._table_cols("qa_shares")
        if qs_cols and "extras" not in qs_cols:
            with self._conn:
                self._conn.execute("ALTER TABLE qa_shares ADD COLUMN extras TEXT")
        # Zustellversuche der Warteschlange (30a-Nachtrag): bestehende
        # Installationen haben die Spalte noch nicht.
        nq_cols = self._table_cols("notification_queue")
        if nq_cols and "attempts" not in nq_cols:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE notification_queue ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0"
                )
        # Eigener Kurztext für die Push-Vorschau (Tims Wunsch 18.08.): Der
        # plattgeklopfte Mail-Text taugt dort nicht (Datum, Ort, dann erst
        # die Sache). NULL = wie bisher aus body_html ableiten.
        if nq_cols and "push_text" not in nq_cols:
            with self._conn:
                self._conn.execute("ALTER TABLE notification_queue ADD COLUMN push_text TEXT")
        # Wichtig-Marke (06.09.2026): darf an der Tagesgrenze vorbei.
        if nq_cols and "wichtig" not in nq_cols:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE notification_queue ADD COLUMN wichtig INTEGER NOT NULL DEFAULT 0"
                )
        # Reservierung gegen Doppelversand (10/2026), s. claim_due_notifications.
        if nq_cols and "claimed_at" not in nq_cols:
            with self._conn:
                self._conn.execute("ALTER TABLE notification_queue ADD COLUMN claimed_at TEXT")
        if nq_cols and "claim_token" not in nq_cols:
            with self._conn:
                self._conn.execute("ALTER TABLE notification_queue ADD COLUMN claim_token TEXT")
        self._notify_vorgaben_einfrieren()
        # Der Fehler-Sammler kam zuerst nur mit Server-Fehlern; Herkunft und
        # Tagesverlauf sind nachgezogen. Ohne diesen Schritt scheitert das
        # Festhalten auf einer bestehenden Datei — und zwar still, weil
        # `merke_request_fehler` bewusst nie wirft.
        re_cols = self._table_cols("request_errors")
        if re_cols:
            with self._conn:
                if "quelle" not in re_cols:
                    self._conn.execute(
                        "ALTER TABLE request_errors ADD COLUMN "
                        "quelle TEXT NOT NULL DEFAULT 'server'")
                if "daily" not in re_cols:
                    self._conn.execute("ALTER TABLE request_errors ADD COLUMN daily TEXT")
        # Ressourcen-Spitzen je Cron-Lauf (kern/alerts.py + kern/system_metrics.py).
        jr_cols = self._table_cols("job_runs")
        if jr_cols:
            with self._conn:
                if "max_rss_mb" not in jr_cols:
                    self._conn.execute("ALTER TABLE job_runs ADD COLUMN max_rss_mb REAL")
                if "cpu_s" not in jr_cols:
                    self._conn.execute("ALTER TABLE job_runs ADD COLUMN cpu_s REAL")
        ss_cols = self._table_cols("system_samples")
        if ss_cols and "dev_rss_mb" not in ss_cols:
            with self._conn:
                self._conn.execute("ALTER TABLE system_samples ADD COLUMN dev_rss_mb REAL")
        rm_cols = self._table_cols("request_metrics_hourly")
        if rm_cols and "cpu_count" not in rm_cols:
            with self._conn:
                self._conn.execute(
                    "ALTER TABLE request_metrics_hourly ADD COLUMN cpu_count INTEGER NOT NULL DEFAULT 0"
                )
        self._conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_web_users_apple_sub "
            "ON web_users(apple_sub) WHERE apple_sub IS NOT NULL"
        )
        # Erst hier, nach der Spalten-Migration: Im SCHEMA würde der Index auf
        # einer gewachsenen Datenbank vor dem ALTER TABLE laufen und scheitern.
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_web_users_calendar_token "
            "ON web_users(calendar_token)"
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_topics_chat ON topics(chat_id)"
        )
        self._conn.commit()
        self._migrate_tippspiel_runden()
        self._migrate_tippspiel_geteiltes_geraet()
        self._migrate_tippspiel_wahl()
        self._migrate_tippspiel_konto()
        self._migrate_tippspiel_partei_beteiligung()
        self._migrate_owner_id()
        self._treffer_datum_reparieren()

    def _migrate_tippspiel_runden(self) -> None:
        """Tippspiel: aus EINEM Spiel werden Runden (12.09.2026).

        Bis dahin hielt ``prediction_game`` genau eine Zeile (``CHECK (id =
        1)``), und Spieler*innen, Ergebnisse, Ränge und Protokoll hingen an
        nichts — es gab ja nur das eine Spiel. Jetzt trägt jede Runde ihre
        Zeile (``slug``), und die vier anderen Tabellen tragen ``game_id``.
        Alles Vorhandene gehört zur Hauptrunde: ``id 1``, ``slug
        'ratswahl'`` — deshalb ist ``DEFAULT 1`` die richtige Vorgabe.

        Zwei Tabellen müssen neu gebaut werden, weil SQLite weder eine
        CHECK-Klausel entfernt noch einen Primärschlüssel erweitert:
        ``prediction_game`` (CHECK weg, ``slug`` dazu) und
        ``prediction_result`` (Schlüssel ``slug`` → ``(game_id, slug)``).
        Idempotent: Jeder Schritt prüft die Spalte, die er selbst anlegt."""
        pg_cols = self._table_cols("prediction_game")
        if pg_cols and "slug" not in pg_cols:
            with self._conn:
                self._conn.execute("""CREATE TABLE prediction_game_neu (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    slug          TEXT NOT NULL UNIQUE,
                    title         TEXT NOT NULL,
                    phase         TEXT NOT NULL,
                    locked_at     TEXT,
                    locked_reason TEXT,
                    late_scored   INTEGER NOT NULL DEFAULT 0,
                    created_at    TEXT NOT NULL
                )""")
                self._conn.execute(
                    "INSERT INTO prediction_game_neu "
                    "(id, slug, title, phase, locked_at, locked_reason, late_scored, created_at) "
                    "SELECT id, 'ratswahl', title, phase, locked_at, locked_reason, late_scored, created_at "
                    "FROM prediction_game WHERE id = 1")
                self._conn.execute("DROP TABLE prediction_game")
                self._conn.execute("ALTER TABLE prediction_game_neu RENAME TO prediction_game")
        for tabelle in ("prediction_players", "prediction_standings", "prediction_log"):
            cols = self._table_cols(tabelle)
            if cols and "game_id" not in cols:
                with self._conn:
                    self._conn.execute(f"ALTER TABLE {tabelle} ADD COLUMN game_id INTEGER NOT NULL DEFAULT 1")
        pr_cols = self._table_cols("prediction_result")
        if pr_cols and "game_id" not in pr_cols:
            with self._conn:
                self._conn.execute("""CREATE TABLE prediction_result_neu (
                    game_id          INTEGER NOT NULL DEFAULT 1,
                    slug             TEXT NOT NULL,
                    seats            INTEGER,
                    pct              REAL,
                    source           TEXT NOT NULL DEFAULT 'manuell',
                    updated_at       TEXT NOT NULL,
                    published_seats  INTEGER,
                    published_pct    REAL,
                    published_source TEXT,
                    published_at     TEXT,
                    PRIMARY KEY (game_id, slug)
                )""")
                self._conn.execute(
                    "INSERT INTO prediction_result_neu (game_id, slug, seats, pct, source, updated_at, "
                    "published_seats, published_pct, published_source, published_at) "
                    "SELECT 1, slug, seats, pct, source, updated_at, published_seats, published_pct, "
                    "published_source, published_at FROM prediction_result")
                self._conn.execute("DROP TABLE prediction_result")
                self._conn.execute("ALTER TABLE prediction_result_neu RENAME TO prediction_result")

    def _migrate_tippspiel_konto(self) -> None:
        """Tippspiel: ``visibility`` und ``prediction_players.owner_id`` (09/2026).

        Bestehende Runden werden ``oeffentlich`` — sie WAREN es: jede*r mit dem
        Link konnte ohne Konto mittippen. Eine Migration, die daraus stillen
        Konto-Zwang macht, nähme Leuten ihren laufenden Tipp weg.
        """
        spiel = {r[1] for r in self._conn.execute("PRAGMA table_info(prediction_game)")}
        if "visibility" not in spiel:
            with self._conn:
                self._conn.execute("ALTER TABLE prediction_game ADD COLUMN visibility TEXT "
                                   "NOT NULL DEFAULT 'oeffentlich'")
        spieler = {r[1] for r in self._conn.execute("PRAGMA table_info(prediction_players)")}
        if "owner_id" not in spieler:
            with self._conn:
                self._conn.execute("ALTER TABLE prediction_players ADD COLUMN owner_id INTEGER "
                                   "REFERENCES web_users(id)")
        # Der Index steht HIER und nicht im Schema-Block: Der läuft auch gegen
        # eine Datenbank von vor dem Runden-Umbau, in der `prediction_players`
        # noch gar kein `game_id` hat — `CREATE TABLE IF NOT EXISTS` überspringt
        # die Tabelle stillschweigend, `CREATE INDEX` scheitert laut.
        with self._conn:
            self._conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_prediction_player_owner "
                "ON prediction_players(game_id, owner_id) WHERE owner_id IS NOT NULL")

    def _migrate_tippspiel_wahl(self) -> None:
        """Tippspiel: ``prediction_game.election_slug`` (14.09.2026).

        Bewusst NULLbar und ohne Vorgabewert: Welche Wahl gemeint ist, weiß
        die Registry in ``web/backend``, nicht diese Schicht — und eine
        Migration, die hier „ratswahl-2026" hinschreibt, wäre genau das
        Wahl-Wissen an der falschen Stelle. Bestehende Runden bleiben NULL
        und meinen damit weiter die Wahl ihrer Runde."""
        vorhanden = {r[1] for r in self._conn.execute("PRAGMA table_info(prediction_game)")}
        if "election_slug" not in vorhanden:
            with self._conn:
                self._conn.execute("ALTER TABLE prediction_game ADD COLUMN election_slug TEXT")

    def _migrate_tippspiel_geteiltes_geraet(self) -> None:
        """Tippspiel: ``prediction_game.shared_device`` (13.09.2026, Wahltag).

        Vallys Kreis wollte von EINEM Gerät aus tippen — mehrere Personen,
        ein Handy. Der Schalter je Runde steht in der Spielzeile; eine
        Datenbank von vorher bekommt die Spalte hier nachgezogen (Vorgabe
        aus, wie in der Hauptrunde)."""
        vorhanden = {r[1] for r in self._conn.execute("PRAGMA table_info(prediction_game)")}
        if "shared_device" not in vorhanden:
            with self._conn:
                self._conn.execute("ALTER TABLE prediction_game ADD COLUMN shared_device INTEGER NOT NULL DEFAULT 0")

    def _migrate_tippspiel_partei_beteiligung(self) -> None:
        """Tippspiel: ``prediction_players.party`` und ``prediction_tips.turnout_pct``
        (19.09.2026, vor der OB-Stichwahl am 27.09.).

        Beides freiwillig und NULLbar: Wer schon mitgespielt hat, hat weder
        eine Partei genannt noch die Wahlbeteiligung getippt — und soll
        dadurch weder einen Punkt verlieren noch ein Etikett bekommen."""
        spieler = {r[1] for r in self._conn.execute("PRAGMA table_info(prediction_players)")}
        if "party" not in spieler:
            with self._conn:
                self._conn.execute("ALTER TABLE prediction_players ADD COLUMN party TEXT")
        tipps = {r[1] for r in self._conn.execute("PRAGMA table_info(prediction_tips)")}
        if "turnout_pct" not in tipps:
            with self._conn:
                self._conn.execute("ALTER TABLE prediction_tips ADD COLUMN turnout_pct REAL")

    def _treffer_datum_reparieren(self) -> None:
        """Einmalige Reparatur: ``council_topic_matches.matched_at`` im Bestand.

        Bis zum 17.08.2026 löschte ``save_topic_decision_matches`` vor jedem
        Lauf alle Treffer eines Themas und legte sie neu an — im Bestand trägt
        deshalb JEDE Zeile das Datum des letzten wöchentlichen Matchings (am
        17.08. gemessen: alle 919 Zeilen der Prod-DB auf denselben Tag). Ohne
        diese Reparatur meldete der nächste Wochenüberblick denselben
        vollständigen Bestand noch einmal als Neuigkeit der Woche — der Fehler
        wäre behoben und die Meldung käme trotzdem.

        Leeres ``matched_at`` ist der Vorgabewert der Spalte und heißt „schon
        bekannt": Genau das ist der Bestand. ``PRAGMA user_version`` merkt sich,
        dass es erledigt ist — sonst liefe die Reparatur bei jedem Start und
        machte echte neue Treffer wieder unsichtbar.
        """
        if self._conn.execute("PRAGMA user_version").fetchone()[0] >= 1:
            return
        with self._conn:
            self._conn.execute("UPDATE council_topic_matches SET matched_at = ''")
        self._conn.execute("PRAGMA user_version = 1")
        self._conn.commit()

    def _notify_vorgaben_einfrieren(self) -> None:
        """Bestandskonten behalten die alten Benachrichtigungs-Vorgaben.

        Am 06.09.2026 drehten sich zwei Vorgaben (``kern.notify``): Die
        Tagesordnung je Gremium ist für neue Konten aus, der Wochenüberblick
        an. Tims Entscheidung dazu: „Bestandskonten so lassen, wie sie sind."
        Ein Konto, das nie einen Schalter angefasst hat, trägt eine leere
        ``notify_prefs``-Spalte — und bekäme mit der neuen Vorgabe ab dem
        Deploy still keine Tagesordnungen mehr. Deshalb schreibt dieser eine
        Lauf jedem bestehenden Konto die **alte** Vorgabe ausdrücklich in die
        Spalte, nur für die zwei Schalter, die sich gedreht haben, und nur wo
        noch nichts steht. Wer selbst etwas gesetzt hatte, bleibt unberührt.

        Die Marke in ``migration_marks`` merkt sich den Lauf — sonst würde
        jeder Start neue Konten auf den alten Stand stempeln. (Nicht
        ``PRAGMA user_version``: Die hält der Treffer-Entstempler, und wer sie
        hochsetzt, schaltet ihn ab.) Erst lesen, dann schreiben — siehe
        ``_marke_gesetzt``.
        """
        import json as _json

        from kern.notify import NOTIFY_DEFAULTS_BIS_2026_09

        marke = "notify_vorgaben_2026_09"
        if self._marke_gesetzt(marke):
            return
        if "notify_prefs" not in self._table_cols("web_users"):
            return
        rows = self._conn.execute("SELECT id, notify_prefs FROM web_users").fetchall()
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS migration_marks ("
                "marke TEXT PRIMARY KEY, gesetzt_am TEXT NOT NULL)")
            for row in rows:
                try:
                    prefs = _json.loads(row["notify_prefs"] or "{}")
                except (ValueError, TypeError):
                    prefs = {}
                if not isinstance(prefs, dict):
                    prefs = {}
                neu = dict(prefs)
                for k, v in NOTIFY_DEFAULTS_BIS_2026_09.items():
                    neu.setdefault(k, v)
                if neu != prefs:
                    self._conn.execute("UPDATE web_users SET notify_prefs = ? WHERE id = ?",
                                       (_json.dumps(neu), row["id"]))
            self._conn.execute(
                "INSERT OR REPLACE INTO migration_marks (marke, gesetzt_am) "
                "VALUES (?, datetime('now'))", (marke,))

    def _migrate_assistant_checks_ohne_konto(self) -> None:
        """``assistant_checks.user_id`` nullbar machen und leeren, wo kein Text ist.

        **Warum (03.10.2026).** Die Selbstprüfung legte zu JEDER geprüften
        Antwort die Konto-Kennung ab — auch ohne Einwilligung, also auch dann,
        wenn Frage und Antwort gar nicht gespeichert werden. Gebraucht wird
        sie nur, um gespeicherte Texte mit dem Konto zu löschen. Ohne Text
        bleibt ein Urteil über eine Seite, und das gehört niemandem.

        SQLite kann ``NOT NULL`` nicht abnehmen — also Tabelle neu bauen und
        umkopieren (dieselbe Bauform wie bei ``user_activity``). Die Altzeilen
        ohne Text verlieren dabei ihre Kennung. Läuft nur, solange die Spalte
        noch ``NOT NULL`` trägt; danach ist der Schritt ein ``PRAGMA``.
        """
        spalten = {r[1]: r for r in self._conn.execute("PRAGMA table_info(assistant_checks)")}
        user_id = spalten.get("user_id")
        if user_id is None or not user_id[3]:  # [3] = notnull
            return
        with self._conn:
            self._conn.execute("""CREATE TABLE assistant_checks_neu (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER,
    created      TEXT NOT NULL,
    surface      TEXT NOT NULL DEFAULT 'lotti',
    route        TEXT NOT NULL,
    verdict      TEXT NOT NULL,          -- good | poor | unknown
    stage        TEXT NOT NULL,          -- rules | model
    categories   TEXT NOT NULL DEFAULT '[]',   -- JSON-Liste
    reasons      TEXT NOT NULL DEFAULT '[]',   -- JSON-Liste, je ≤ 160 Zeichen
    model        TEXT,
    duration_ms  INTEGER,
    cost_usd     REAL,
    question     TEXT,
    answer       TEXT
)""")
            self._conn.execute(
                "INSERT INTO assistant_checks_neu (id, user_id, created, surface, route, verdict, "
                "stage, categories, reasons, model, duration_ms, cost_usd, question, answer) "
                "SELECT id, CASE WHEN question IS NULL AND answer IS NULL THEN NULL "
                "ELSE user_id END, created, surface, route, verdict, stage, categories, reasons, "
                "model, duration_ms, cost_usd, question, answer FROM assistant_checks")
            self._conn.execute("DROP TABLE assistant_checks")
            self._conn.execute("ALTER TABLE assistant_checks_neu RENAME TO assistant_checks")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_assistant_checks_created "
                               "ON assistant_checks(created)")

    def _table_cols(self, table: str) -> set[str]:
        return {r[1] for r in self._conn.execute(f"PRAGMA table_info({table})").fetchall()}

    def _migrate_owner_id(self) -> None:
        """Move ownership from Telegram chat_id to a canonical owner_id (=web_users.id).

        Idempotent: each step is guarded on whether its target column exists.
        Telegram-only chat_ids (no web account) get a synthetic web_users row so
        every owner has a stable id. The chat_id stays only as a delivery target
        (web_users.telegram_chat_id) and on topics for rollback.
        """
        wu_cols = self._table_cols("web_users")
        if not wu_cols:
            return  # web_users not created yet (shouldn't happen — SCHEMA runs first)

        with self._conn:
            # 1. delivery_channel column on web_users.
            if "delivery_channel" not in wu_cols:
                self._conn.execute(
                    "ALTER TABLE web_users ADD COLUMN delivery_channel TEXT NOT NULL DEFAULT 'email'"
                )

            # 2. Synthetic web_users for every chat_id that owns something but has
            #    no web account yet (incl. the admin from TELEGRAM_CHAT_ID).
            now = datetime.utcnow().isoformat(timespec="seconds")
            linked = {
                r[0] for r in self._conn.execute(
                    "SELECT telegram_chat_id FROM web_users WHERE telegram_chat_id IS NOT NULL"
                ).fetchall()
            }
            # Only chat_ids that actually own something need a synthetic owner.
            # The admin (TELEGRAM_CHAT_ID) is covered implicitly via users/topics
            # once they own data; a fresh DB creates no synthetic accounts.
            chat_ids: set[int] = set()
            chat_ids.update(r[0] for r in self._conn.execute("SELECT DISTINCT chat_id FROM users").fetchall())
            chat_ids.update(r[0] for r in self._conn.execute("SELECT DISTINCT chat_id FROM topics").fetchall())
            if "chat_id" in self._table_cols("committee_subscriptions"):
                chat_ids.update(r[0] for r in self._conn.execute(
                    "SELECT DISTINCT chat_id FROM committee_subscriptions").fetchall())
            chat_ids.discard(0)  # 0 = orphan / no owner
            for cid in sorted(chat_ids - linked):
                # password_hash '!' can never match a bcrypt verify → no login.
                self._conn.execute(
                    "INSERT OR IGNORE INTO web_users "
                    "(email, password_hash, role, status, telegram_chat_id, delivery_channel, created_at) "
                    "VALUES (?, '!', 'user', 'active', ?, 'telegram', ?)",
                    (f"tg-{cid}@local", cid, now),
                )

            # 3. topics.owner_id (ADD COLUMN — no constraint change needed).
            if "owner_id" not in self._table_cols("topics"):
                self._conn.execute("ALTER TABLE topics ADD COLUMN owner_id INTEGER NOT NULL DEFAULT 0")
            # Erst lesen: Ohne Waise bleibt das UPDATE aus — es holte sich
            # sonst bei jedem Store-Start die Schreibsperre (s. _werte_umschreiben).
            if self._conn.execute("SELECT 1 FROM topics WHERE owner_id = 0 LIMIT 1").fetchone():
                self._conn.execute(
                    "UPDATE topics SET owner_id = COALESCE("
                    "  (SELECT id FROM web_users WHERE telegram_chat_id = topics.chat_id), 0) "
                    "WHERE owner_id = 0"
                )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_topics_owner ON topics(owner_id)")

            # 4. Rebuild the constrained tables so their PK/UNIQUE is on owner_id.
            #    (chat_id is dropped here; it is recoverable via web_users.)
            if "owner_id" not in self._table_cols("committee_subscriptions"):
                self._conn.execute(
                    "CREATE TABLE committee_subscriptions_new ("
                    " id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL,"
                    " committee_name TEXT NOT NULL, created_at TEXT NOT NULL,"
                    " UNIQUE(owner_id, committee_name))"
                )
                self._conn.execute(
                    "INSERT OR IGNORE INTO committee_subscriptions_new (id, owner_id, committee_name, created_at) "
                    "SELECT cs.id, wu.id, cs.committee_name, cs.created_at FROM committee_subscriptions cs "
                    "JOIN web_users wu ON wu.telegram_chat_id = cs.chat_id"
                )
                self._conn.execute("DROP TABLE committee_subscriptions")
                self._conn.execute("ALTER TABLE committee_subscriptions_new RENAME TO committee_subscriptions")

            # Die beiden Zeitungs-Tabellen (article_topic_matches,
            # topic_classified_editions) hatten hier ebenfalls eine
            # chat_id→owner_id-Migration. Sie sind mit dem NWZ-Ausbau
            # entfallen; _zeitungsreste_entfernen räumt die leeren Hüllen weg.

    #: Tabellen aus der Zeitungs-Zeit. Der Scraper ist mit der NWZ-Ausgliederung
    #: entfallen, die Inhalte hat scripts/purge_nwz_data.py gelöscht — die leeren
    #: Hüllen wurden aber bei JEDEM Start neu angelegt und schleppten drei
    #: Alt-Migrationen mit sich.
    _ZEITUNGSRESTE = ("articles_fts", "articles", "editions",
                      "article_topic_matches", "topic_classified_editions")

    def _zeitungsreste_entfernen(self) -> None:
        """Leere Zeitungs-Tabellen aus Bestands-Datenbanken werfen.

        Nur LEERE: Fände sich wider Erwarten noch eine Zeile, bleibt die Tabelle
        stehen und meldet sich im Log. Löschen wäre hier der teurere Irrtum —
        die Hülle kostet nichts, verlorene Daten wären weg. Neue Datenbanken
        legen sie ohnehin nicht mehr an.
        """
        for tabelle in self._ZEITUNGSRESTE:
            try:
                da = self._conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name = ?", (tabelle,)).fetchone()
                if not da:
                    continue
                n = self._conn.execute(f"SELECT count(*) FROM {tabelle}").fetchone()[0]
                if n:
                    logger.warning("Zeitungs-Tabelle %s hat noch %d Zeile(n) — bleibt stehen. "
                                   "Erst scripts/purge_nwz_data.py laufen lassen.", tabelle, n)
                    continue
                with self._conn:
                    self._conn.execute(f"DROP TABLE IF EXISTS {tabelle}")
                logger.info("leere Zeitungs-Tabelle %s entfernt", tabelle)
            except sqlite3.Error:  # noqa: PERF203 — Aufräumen darf nie den Start kippen
                logger.warning("Zeitungs-Tabelle %s ließ sich nicht prüfen/entfernen",
                               tabelle, exc_info=True)

    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def _write_lock(self) -> Iterator[None]:
        """A transaction that holds the write lock before its first read —
        ``with self._conn`` alone takes it with the first write, and two
        requests then decide on the same old row."""
        if self._conn.in_transaction:
            self._conn.commit()
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            yield

    # ---- web accounts ----

    def create_web_user(self, email: str, password_hash: str, role: str = "user",
                        status: str = "pending", email_verified: bool = False,
                        display_name: str | None = None,
                        signup_client: str | None = None) -> int:
        """``signup_client`` hält fest, WOMIT das Konto entstanden ist (web |
        ios | android | app). ``None`` bleibt None statt „web" zu raten — so
        bleiben Bestandskonten in der Statistik als ungemessen erkennbar."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO web_users (email, password_hash, role, status, email_verified, created_at, "
                "display_name, signup_client) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (email.lower().strip(), password_hash, role, status, 1 if email_verified else 0, now,
                 (display_name or "").strip()[:60] or None, signup_client),
            )
        # Die Rollen-Zeile entsteht HIER und nicht beim Aufrufer: Sonst gäbe es
        # einen Weg, ein Konto mit `role='admin'` in der Spalte anzulegen, dem
        # in `web_user_roles` nichts entspricht — die Rechteprüfung sähe einen
        # gewöhnlichen Nutzer, das Admin-Panel einen Admin. Genau ein Aufrufer
        # macht das (der Apple-Weg für die konfigurierte Admin-Adresse).
        from kern import roles as _roles
        user_id = neue_id(cur)
        if role in _roles.ROLES and role != _roles.DEFAULT_ROLE:
            with self._conn:
                self._conn.execute(
                    "INSERT OR IGNORE INTO web_user_roles (user_id, role, granted_at) "
                    "VALUES (?, ?, ?)", (user_id, role, now))
        return user_id

    def set_display_name(self, user_id: int, display_name: str | None) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET display_name = ? WHERE id = ?",
                ((display_name or "").strip()[:60] or None, user_id),
            )

    def set_council_person(self, user_id: int, person_id: int | None) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET council_person_id = ? WHERE id = ?", (person_id, user_id))

    def get_web_user_by_apple_sub(self, apple_sub: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM web_users WHERE apple_sub = ?", (apple_sub,)
        ).fetchone()
        return self._mit_rollen(row)

    def link_apple_sub(self, user_id: int, apple_sub: str, *, password_set: bool | None = None) -> None:
        """Apple-ID mit einem Konto verknüpfen (RL-1002). password_set=False
        markiert frisch per Apple erstellte Konten ohne eigenes Passwort."""
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET apple_sub = ? WHERE id = ?", (apple_sub, user_id)
            )
            if password_set is not None:
                self._conn.execute(
                    "UPDATE web_users SET password_set = ? WHERE id = ?",
                    (1 if password_set else 0, user_id),
                )

    def set_web_user_status(self, user_id: int, status: str) -> None:
        with self._conn:
            self._conn.execute("UPDATE web_users SET status = ? WHERE id = ?", (status, user_id))

    def set_delivery_channel(self, owner_id: int, channel: str) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET delivery_channel = ? WHERE id = ?", (channel, owner_id)
            )

    def mark_delivery_decided(self, owner_id: int) -> None:
        """Der Zustellweg ist ab jetzt eine eigene Entscheidung dieses Kontos.

        Getrennt von ``set_delivery_channel``, weil die Registrierung denselben
        Schreibweg nimmt, um „off“ VORZUBELEGEN — das ist gerade keine
        Entscheidung (s. ``routers/auth.py``).
        """
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET delivery_decided_at = ? WHERE id = ?",
                (datetime.utcnow().isoformat(timespec="seconds"), owner_id))

    #: So lange nach der Einrichtung bleibt die Nachfrage still. Wer im
    #: Assistenten gerade ohne Meldungen weitergegangen ist, soll auf „Heute“
    #: nicht dieselbe Frage noch einmal vorfinden.
    DELIVERY_ASK_RUHE_H = 24

    def delivery_ask(self, owner_id: int) -> dict:
        """Soll die App nachfragen, ob Meldungen per E-Mail kommen dürfen?

        Am 07.12.2026 stand bei 13 von 40 Konten mit Themen oder Abos der
        Zustellweg auf „off“, darunter drei Ratsmitglieder — sie hatten
        eingerichtet, worüber sie Bescheid wissen wollen, und bekamen nie eine
        Meldung. Die Regel steht hier, damit Web und App dieselbe Antwort
        bekommen (wie ``get_setup``):

        * Zustellweg „off“ **und** nie selbst entschieden,
        * es gibt etwas, woran eine Meldung hinge (Thema oder Abo),
        * der Assistent läuft nicht gerade — er fragt selbst —,
        * und seine letzte Frage ist mindestens einen Tag her.

        ``missed`` sind die Treffer seit dem letzten Blick auf die
        Themen-Übersicht: das, was eine Meldung angekündigt hätte.
        """
        row = self._conn.execute(
            "SELECT delivery_channel, delivery_decided_at, setup_step, setup_done_at, created_at "
            "FROM web_users WHERE id = ?", (owner_id,)).fetchone()
        topics = self._conn.execute(
            "SELECT COUNT(*) FROM topics WHERE owner_id = ?", (owner_id,)).fetchone()[0]
        committees = self._conn.execute(
            "SELECT COUNT(*) FROM committee_subscriptions WHERE owner_id = ?",
            (owner_id,)).fetchone()[0]
        ask = False
        if row and row["delivery_channel"] == "off" and not row["delivery_decided_at"] \
                and (topics or committees):
            laeuft = (row["setup_step"] or 0) >= 1 and not row["setup_done_at"]
            seit = row["setup_done_at"] or row["created_at"] or ""
            grenze = (datetime.utcnow() - timedelta(hours=self.DELIVERY_ASK_RUHE_H)
                      ).isoformat(timespec="seconds")
            ask = not laeuft and seit[:19] <= grenze
        return {"ask": ask, "topics": topics, "committees": committees,
                "missed": self.neue_treffer_seit_uebersicht(owner_id) if ask else 0}

    def is_owner_active(self, owner_id: int) -> bool:
        """Darf dieses Konto Post bekommen? Nur ``status = 'active'`` — ein
        gesperrtes, ein unbestätigtes oder ein gelöschtes Konto nicht."""
        row = self._conn.execute(
            "SELECT 1 FROM web_users WHERE id = ? AND status = 'active'", (owner_id,)).fetchone()
        return row is not None

    def get_delivery_channel(self, owner_id: int) -> str:
        """Der Zustellweg eines Kontos — ``email`` | ``push`` | ``both`` | ``off``.

        Schlanker als ``get_web_user_by_id``, weil ``kern.notify.gewuenscht()``
        das bei jedem einzelnen Einreihen wissen muss. Ein unbekanntes Konto
        gilt als ``email`` (die Vorgabe der Spalte) — nie als ``off``: Ein
        Lesefehler darf niemanden stillschweigend abmelden.
        """
        row = self._conn.execute(
            "SELECT delivery_channel FROM web_users WHERE id = ?", (owner_id,)).fetchone()
        return (row[0] if row and row[0] else "email")

    def get_onboarding(self, user_id: int) -> dict:
        """Onboarding-Fortschritt des Kontos: {"steps": [...], "celebrated": bool}.
        Am Konto statt im localStorage, damit er auf jedem Gerät derselbe ist."""
        row = self._conn.execute(
            "SELECT onboarding FROM web_users WHERE id = ?", (user_id,)
        ).fetchone()
        raw = row[0] if row else None
        if raw:
            try:
                data = json.loads(raw)
                steps = [s for s in data.get("steps", []) if isinstance(s, str)]
                return {"steps": steps, "celebrated": bool(data.get("celebrated"))}
            except (TypeError, ValueError):
                pass
        return {"steps": [], "celebrated": False}

    def get_badge_state(self, user_id: int) -> dict:
        """Roh-Zustand der Lotsen-Abzeichen (RL-U12): {"earned": [ids],
        "map_places": [slugs], "flags": ["sitzung", "tour", "frage", ...]}."""
        row = self._conn.execute(
            "SELECT badges FROM web_users WHERE id = ?", (user_id,)
        ).fetchone()
        raw = row[0] if row else None
        if raw:
            try:
                data = json.loads(raw)
                return {
                    "earned": [s for s in data.get("earned", []) if isinstance(s, str)],
                    "map_places": [s for s in data.get("map_places", []) if isinstance(s, str)],
                    "flags": [s for s in data.get("flags", []) if isinstance(s, str)],
                }
            except (TypeError, ValueError):
                pass
        return {"earned": [], "map_places": [], "flags": []}

    def save_badge_state(self, user_id: int, state: dict) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET badges = ? WHERE id = ?",
                (json.dumps(state, ensure_ascii=False), user_id),
            )

    def update_onboarding(
        self, user_id: int, steps: list[str] | None = None, celebrated: bool | None = None
    ) -> dict:
        """Schritte idempotent dazumergen und/oder das Abschluss-Flag setzen."""
        cur = self.get_onboarding(user_id)
        for s in steps or []:
            if s not in cur["steps"]:
                cur["steps"].append(s)
        if celebrated is not None:
            cur["celebrated"] = bool(celebrated)
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET onboarding = ? WHERE id = ?",
                (json.dumps(cur, ensure_ascii=False), user_id),
            )
        return cur

    # ---- Einrichtungs-Assistent (Design 26a) -------------------------------
    def set_setup_step(self, user_id: int, step: int, done: bool = False) -> None:
        """Erreichten Schritt am Konto festhalten.

        Am Konto statt nur im Gerät: So überlebt der Stand eine Neuinstallation,
        gilt auf jedem Gerät — und der Erinnerungs-Cron kann überhaupt erst
        erkennen, wer angefangen und nicht zu Ende gebracht hat.
        """
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET setup_step = ?, "
                "setup_started_at = COALESCE(setup_started_at, ?), "
                "setup_updated_at = ?, "
                "setup_done_at = CASE WHEN ? THEN ? ELSE setup_done_at END "
                "WHERE id = ?",
                (step, now, now, 1 if done else 0, now, user_id),
            )

    def get_setup(self, user_id: int) -> dict:
        """Stand des Einrichtungs-Assistenten — samt der Frage, ob er dran ist.

        ``pending`` beantwortet „soll diese Person den Assistenten sehen?", und
        zwar **serverseitig**: Web und App sollen dieselbe Antwort bekommen, und
        die Regel hängt an Daten (Themen, Abos), die das Frontend sonst erst in
        zwei zusätzlichen Requests holen müsste, bevor es überhaupt weiß, ob es
        etwas anzeigen soll.

        Drei Fälle:

        * **abgeschlossen** (``done_at``) → nie wieder. „Überspringen" zählt als
          abgeschlossen; ein weggeklickter Assistent, der wiederkommt, wäre
          keiner.
        * **angefangen** (``setup_step ≥ 1``) → weitermachen, wo aufgehört wurde.
        * **nie angefangen** → nur, wenn das Konto noch leer ist. Wer längst
          Themen oder Abos hat, hat sich erkennbar selbst eingerichtet und wird
          nicht nachträglich durch einen Assistenten geschickt.
        """
        row = self._conn.execute(
            "SELECT setup_step, setup_started_at, setup_done_at FROM web_users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return {"step": 0, "started_at": None, "done_at": None, "pending": False}
        step = row["setup_step"] or 0
        if row["setup_done_at"]:
            pending = False
        elif step >= 1:
            pending = True
        else:
            pending = not self._hat_eingerichtet(user_id)
        return {"step": step, "started_at": row["setup_started_at"],
                "done_at": row["setup_done_at"], "pending": pending}

    def _hat_eingerichtet(self, user_id: int) -> bool:
        """Hat dieses Konto schon irgendetwas eingerichtet (Thema oder Abo)?

        Zwei ``EXISTS`` statt ``COUNT``: Es geht um „irgendwas" — SQLite hört
        beim ersten Treffer auf zu suchen.
        """
        row = self._conn.execute(
            "SELECT EXISTS(SELECT 1 FROM topics WHERE owner_id = ?) "
            "    OR EXISTS(SELECT 1 FROM committee_subscriptions WHERE owner_id = ?)",
            (user_id, user_id)).fetchone()
        return bool(row[0])

    def setups_to_remind(self, older_than_hours: int = 48, limit: int = 200) -> list[dict]:
        """Konten, die die Einrichtung angefangen und liegen gelassen haben.

        Bedingungen bewusst streng — die Mail geht genau einmal und nur an
        Menschen, die sie einordnen können: mindestens Schritt 1 erreicht (wer
        beim Gruß abbricht, hat nichts angefangen), nichts abgeschlossen, seit
        ``older_than_hours`` keine Bewegung, noch nie erinnert, Konto aktiv,
        E-Mail bestätigt.

        **Der Zustellweg zählt hier nicht.** Bis zum 03.09.2026 stand hier
        ``delivery_channel <> 'off'``, und das war richtig, solange die
        Registrierung ``email`` vorbelegte: ``off`` konnte nur eine bewusste
        Abbestellung sein. Seit ein neues Browser-Konto ohne Zustellweg
        startet (der Assistent fragt danach, s. ``routers/auth.py``), heißt
        ``off`` bei genau dieser Gruppe „noch nicht gefragt" — die Bedingung
        hätte also die halbfertigen Einrichtungen ausgeschlossen, um die es
        hier geht. Das ist keine Ratsmeldung, sondern eine einmalige
        Service-Mail zum eigenen, unfertigen Konto; die laufenden
        Benachrichtigungen bleiben aus, bis jemand zustimmt (Tims
        Entscheidung, 03.09.2026).
        """
        cutoff = (datetime.utcnow() - timedelta(hours=older_than_hours)).isoformat(timespec="seconds")
        rows = self._conn.execute(
            "SELECT id, email, display_name, setup_step, setup_started_at FROM web_users "
            "WHERE setup_started_at IS NOT NULL "
            "  AND COALESCE(setup_updated_at, setup_started_at) <= ? "
            "  AND setup_done_at IS NULL AND setup_reminded_at IS NULL "
            "  AND COALESCE(setup_step, 0) >= 1 "
            "  AND status = 'active' AND email_verified = 1 "
            "ORDER BY setup_started_at LIMIT ?",
            (cutoff, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def accounts_without_hook(self, older_than_hours: int = 48, limit: int = 200) -> list[dict]:
        """Bestätigte Konten, die WEDER ein Thema NOCH ein Gremium haben.

        Die Lücke, die ``setups_to_remind`` offen lässt. Jene Abfrage verlangt
        ein **begonnenes** Setup (``setup_step >= 1``) — und genau daran ging
        die Gruppe vorbei, um die es hier geht: Am 08.09.2026 hatten sieben von
        neun neuen Konten den Assistenten nie angefangen, fünf standen am Ende
        ohne jeden Haken da. Für die gab es keinen einzigen Anlass, sich je
        wieder bei ihnen zu melden — auch keine Erinnerung.

        **Gezählt wird der Haken, nicht der Schritt.** Wer Themen oder Abos
        hat, bekommt nichts, egal wie weit der Assistent kam; wer keine hat,
        bekommt die Mail, auch wenn er formal „fertig" ist. Das ist der
        Unterschied zwischen „hat aufgehört zu klicken" und „hat nichts,
        worüber wir ihn informieren könnten".

        Dieselbe Zurückhaltung wie bei der Setup-Erinnerung, und dieselbe
        Marke: ``setup_reminded_at``. Wer schon eine bekommen hat, bekommt
        keine zweite — die beiden Anlässe teilen sich das eine Mal.
        """
        cutoff = (datetime.utcnow() - timedelta(hours=older_than_hours)).isoformat(timespec="seconds")
        rows = self._conn.execute(
            "SELECT id, email, display_name, setup_step, created_at FROM web_users u "
            "WHERE u.created_at <= ? "
            "  AND u.setup_reminded_at IS NULL "
            "  AND u.status = 'active' AND u.email_verified = 1 "
            "  AND NOT EXISTS (SELECT 1 FROM topics t WHERE t.owner_id = u.id) "
            "  AND NOT EXISTS (SELECT 1 FROM committee_subscriptions s WHERE s.owner_id = u.id) "
            "ORDER BY u.created_at LIMIT ?",
            (cutoff, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def mark_setup_reminded(self, user_id: int) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET setup_reminded_at = ? WHERE id = ?",
                (datetime.utcnow().isoformat(timespec="seconds"), user_id),
            )

    # ---- „Neu bei Ratslotse" (kern/releases.py) ----------------------------

    def set_news_seen(self, user_id: int, version: str) -> str | None:
        """Die Hochwassermarke setzen — sie steigt nur.

        Gibt die Marke zurück, die danach gilt. Sie **sinkt nie**: Die
        Oberfläche meldet die Version, die sie gerade gezeigt hat, nicht „die
        neueste laut Server". Kommt zwischen Laden und Wegklicken ein Deploy,
        bliebe das neue Release sonst nicht nur offen, sondern würde von einem
        alten Wisch mit erledigt.

        Ein unbekanntes Format lässt die Marke unberührt statt zu werfen: Das
        ist eine Wisch-Geste, kein Formular — sie darf nichts kaputt machen.
        """
        from kern import releases

        row = self._conn.execute(
            "SELECT news_seen_version FROM web_users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            return None
        aktuell = row[0]
        try:
            neu_key = releases.version_key(version)
        except ValueError:
            return aktuell
        if aktuell:
            try:
                if releases.version_key(aktuell) >= neu_key:
                    return aktuell
            except ValueError:
                pass  # Unlesbare Altmarke: überschreiben ist besser als bleiben
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET news_seen_version = ? WHERE id = ?", (version, user_id))
        return version

    def news_candidates(self) -> list[dict]:
        """Alle Konten, die eine Release-Ankündigung überhaupt bekommen dürfen.

        Aktiv und mit bestätigter Adresse — mehr filtert SQL hier bewusst
        nicht. **Welche Version wer noch nicht hat, entscheidet Python**
        (``kern.releases.version_key``): Als Zeichenkette verglichen stünde
        ``"2.10.0"`` vor ``"2.9.0"``, und ein ``ORDER BY`` über Versionen wäre
        genau die Sorte stiller Fehler, die erst beim zehnten Minor auffällt.

        Der Zustellweg zählt hier nicht mit: Ob jemand Mail, Push oder gar
        nichts will, entscheidet ``kern.notify`` beim Einreihen — an einer
        Stelle für alle Anlässe.
        """
        rows = self._conn.execute(
            "SELECT id, created_at, news_seen_version, news_sent_version "
            "FROM web_users WHERE status = 'active' AND email_verified = 1 "
            "ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]

    def mark_news_sent(self, user_ids: list[int], version: str) -> None:
        """Vermerken, dass die Ankündigung dieser Version raus ist.

        Auch für Konten, bei denen ``notify.einreihen`` nichts eingereiht hat
        (Anlass abgeschaltet, Zustellung aus): Sonst fasst sie jeder weitere
        Lauf erneut an, und aus „will das nicht" würde eine tägliche Frage.
        """
        if not user_ids:
            return
        ph = ",".join("?" * len(user_ids))
        with self._conn:
            self._conn.execute(
                f"UPDATE web_users SET news_sent_version = ? WHERE id IN ({ph})",
                (version, *user_ids),
            )

    # ---- Quiz: Antworten (Punkte je Gebiet) + Bewertungen ----

    def record_quiz_answer(self, owner_id: int, question_id: int, area_type: str,
                           area_key: str, category: str, correct: bool, points: int) -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO quiz_answers (owner_id, question_id, area_type, area_key, "
                "category, correct, points, answered_at) VALUES (?,?,?,?,?,?,?,?)",
                (owner_id, question_id, area_type, area_key, category, int(correct), points, now),
            )

    def quiz_others_result(self, question_id: int, owner_id: int) -> tuple[int, int]:
        """(Mitspielende, davon richtig) bei einer Frage — ohne ``owner_id``,
        und je Konto nur die ERSTE Antwort: Wer eine Frage im Fehler-Stapel
        dreimal übt, lag am Ende richtig, wusste es aber beim ersten Mal nicht."""
        row = self._conn.execute(
            "SELECT COUNT(*) n, COALESCE(SUM(a.correct), 0) ok FROM quiz_answers a "
            "WHERE a.question_id = ? AND a.owner_id != ? AND a.id = ("
            "  SELECT MIN(b.id) FROM quiz_answers b "
            "  WHERE b.question_id = a.question_id AND b.owner_id = a.owner_id)",
            (question_id, owner_id)).fetchone()
        return int(row["n"]), int(row["ok"])

    def quiz_area_totals(self) -> list[dict]:
        """Beantwortet/richtig je Gebiet über ALLE Konten — ohne Kontobezug,
        für „Wie gut kennt Oldenburg …" auf der Stadtkarte (Plan Q11)."""
        return [dict(r) for r in self._conn.execute(
            "SELECT area_type, area_key, COUNT(*) answered, COALESCE(SUM(correct), 0) correct "
            "FROM quiz_answers GROUP BY area_type, area_key").fetchall()]
    def record_quiz_blitz(self, owner_id: int, day: str, correct: int, answered: int) -> dict:
        """Einen Blitz-Lauf buchen; zurück: Bestmarke gesamt und heute, und ob
        dieser Lauf sie gerade gesetzt hat."""
        before = self._conn.execute(
            "SELECT COALESCE(MAX(correct), 0) FROM quiz_blitz WHERE owner_id = ?", (owner_id,)).fetchone()[0]
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO quiz_blitz (owner_id, day, correct, answered, finished_at) VALUES (?,?,?,?,?)",
                (owner_id, day, correct, answered, now))
        today = self._conn.execute(
            "SELECT MAX(correct) FROM quiz_blitz WHERE owner_id = ? AND day = ?", (owner_id, day)).fetchone()[0]
        return {"best": max(before, correct), "today_best": today or 0,
                "new_best": correct > before}

    def quiz_blitz_best(self, owner_id: int) -> int:
        return self._conn.execute(
            "SELECT COALESCE(MAX(correct), 0) FROM quiz_blitz WHERE owner_id = ?", (owner_id,)).fetchone()[0]
    def create_quiz_duel(self, owner_id: int, question_ids: list[int], owner_correct: int) -> str:
        """Ein Duell anlegen; zurück der Code für den Link (10 Zeichen aus
        einem Alphabet ohne verwechselbare Zeichen)."""
        alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
        now = datetime.utcnow().isoformat(timespec="seconds")
        for _ in range(5):
            code = "".join(secrets.choice(alphabet) for _ in range(10))
            try:
                with self._conn:
                    self._conn.execute(
                        "INSERT INTO quiz_duels (code, owner_id, question_ids, owner_correct, created_at) "
                        "VALUES (?,?,?,?,?)", (code, owner_id, json.dumps(question_ids), owner_correct, now))
                return code
            except sqlite3.IntegrityError:
                continue
        raise RuntimeError("Kein freier Duell-Code")

    def quiz_duel(self, code: str) -> dict | None:
        """Das Duell samt Anzeigename des Herausforderers und allen, die es
        gespielt haben (Anzeigename, Treffer)."""
        r = self._conn.execute(
            "SELECT d.*, u.display_name FROM quiz_duels d LEFT JOIN web_users u ON u.id = d.owner_id "
            "WHERE d.code = ?", (code,)).fetchone()
        if not r:
            return None
        players = [dict(p) for p in self._conn.execute(
            "SELECT p.owner_id, p.correct, u.display_name FROM quiz_duel_players p "
            "LEFT JOIN web_users u ON u.id = p.owner_id WHERE p.code = ? ORDER BY p.finished_at",
            (code,)).fetchall()]
        return {"code": r["code"], "owner_id": r["owner_id"], "owner_name": r["display_name"],
                "question_ids": json.loads(r["question_ids"]), "owner_correct": r["owner_correct"],
                "created_at": r["created_at"], "players": players}

    def record_quiz_duel_play(self, code: str, owner_id: int, correct: int) -> None:
        """Einmal je Konto: Das erste Ergebnis zählt, wie bei „wie lagen die anderen"."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO quiz_duel_players (code, owner_id, correct, finished_at) "
                "VALUES (?,?,?,?)", (code, owner_id, correct, now))

    def quiz_answered_ids(self, owner_id: int) -> list[int]:
        return [r[0] for r in self._conn.execute(
            "SELECT DISTINCT question_id FROM quiz_answers WHERE owner_id = ?", (owner_id,)).fetchall()]

    def quiz_stats(self, owner_id: int) -> dict:
        """Fortschritt je Gebiet: Punkte, beantwortet, richtig, zuletzt gespielt —
        plus Gesamtsumme. Grundlage des „meine Schwächen"-Dashboards."""
        rows = self._conn.execute(
            "SELECT area_type, area_key, "
            "  SUM(points) points, COUNT(*) answered, SUM(correct) correct, "
            "  MAX(answered_at) last_at "
            "FROM quiz_answers WHERE owner_id = ? GROUP BY area_type, area_key", (owner_id,)).fetchall()
        by_area = [{"area_type": r["area_type"], "area_key": r["area_key"],
                    "points": r["points"] or 0, "answered": r["answered"],
                    "correct": r["correct"] or 0, "last_at": r["last_at"]} for r in rows]
        tot = self._conn.execute(
            "SELECT COALESCE(SUM(points),0) points, COUNT(*) answered, COALESCE(SUM(correct),0) correct "
            "FROM quiz_answers WHERE owner_id = ?", (owner_id,)).fetchone()
        return {"by_area": by_area,
                "total": {"points": tot["points"], "answered": tot["answered"], "correct": tot["correct"]}}

    def quiz_points_by_area(self, owner_id: int) -> dict:
        """{(area_type, area_key): points} — für die Gebiets-Kacheln der Auswahl."""
        return {(r["area_type"], r["area_key"]): r["points"] or 0 for r in self._conn.execute(
            "SELECT area_type, area_key, SUM(points) points FROM quiz_answers "
            "WHERE owner_id = ? GROUP BY area_type, area_key", (owner_id,)).fetchall()}

    def quiz_wrong_question_ids(self, owner_id: int) -> list[int]:
        """Der „Meine Fehler"-Stapel: Fragen, deren JÜNGSTE Antwort dieses
        Nutzers falsch war. Wird die Frage später richtig beantwortet, fällt sie
        raus (id = letzter Versuch). Für den Wiederhol-/Lernmodus."""
        return [r[0] for r in self._conn.execute(
            "SELECT question_id FROM quiz_answers a "
            "WHERE owner_id = ? AND correct = 0 AND question_id > 0 AND id = ("
            "  SELECT MAX(id) FROM quiz_answers "
            "  WHERE owner_id = a.owner_id AND question_id = a.question_id) "
            "ORDER BY id DESC", (owner_id,)).fetchall()]

    def quiz_streak(self, owner_id: int) -> int:
        """Aktuelle Serie: aufeinanderfolgende Kalendertage (UTC) mit mindestens
        einer beantworteten Frage, die heute oder gestern endet (sonst 0)."""
        days = [r[0] for r in self._conn.execute(
            "SELECT DISTINCT substr(answered_at,1,10) d FROM quiz_answers "
            "WHERE owner_id = ? ORDER BY d DESC", (owner_id,)).fetchall()]
        if not days:
            return 0
        from datetime import date
        today = datetime.utcnow().date()
        cur = date.fromisoformat(days[0])
        if (today - cur).days > 1:      # letzte Aktivität älter als gestern → Serie gerissen
            return 0
        streak = 1
        for prev in days[1:]:
            p = date.fromisoformat(prev)
            if (cur - p).days == 1:
                streak += 1
                cur = p
            else:
                break
        return streak

    def record_quiz_daily(self, owner_id: int, day: str, correct: int, total: int,
                          points: int) -> None:
        """Ergebnis der Tages-Challenge festhalten (idempotent, eins je Tag)."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO quiz_daily (owner_id, day, correct, total, points, completed_at) "
                "VALUES (?,?,?,?,?,?) ON CONFLICT(owner_id, day) DO UPDATE SET "
                "correct=excluded.correct, total=excluded.total, points=excluded.points, "
                "completed_at=excluded.completed_at",
                (owner_id, day, correct, total, points, now))

    def quiz_answers_of_day(self, owner_id: int, day: str, question_ids: list[int]) -> list[dict]:
        """How far the daily challenge got: the first answer of the day to each
        of ``question_ids``, in their order, up to the first one still open.
        Without it a reload started the round again, and every answer and its
        points counted twice."""
        if not question_ids:
            return []
        first: dict[int, sqlite3.Row] = {}
        for r in self._conn.execute(
                "SELECT question_id, correct, points FROM quiz_answers WHERE owner_id = ? "
                f"AND question_id IN ({','.join('?' * len(question_ids))}) AND answered_at >= ? "
                "ORDER BY id", (owner_id, *question_ids, day)):
            first.setdefault(r["question_id"], r)
        done = []
        for qid in question_ids:
            if qid not in first:
                break
            done.append({"correct": bool(first[qid]["correct"]), "points": first[qid]["points"]})
        return done

    def quiz_daily_result(self, owner_id: int, day: str) -> dict | None:
        """Mein Ergebnis der Tages-Challenge eines Tages (oder None)."""
        r = self._conn.execute(
            "SELECT day, correct, total, points, completed_at FROM quiz_daily "
            "WHERE owner_id = ? AND day = ?", (owner_id, day)).fetchone()
        return {"day": r["day"], "correct": r["correct"], "total": r["total"],
                "points": r["points"], "completed_at": r["completed_at"]} if r else None

    def rate_quiz_question(self, owner_id: int, question_id: int, verdict: str,
                           comment: str | None = None) -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO quiz_ratings (owner_id, question_id, verdict, comment, created_at) "
                "VALUES (?,?,?,?,?) ON CONFLICT(owner_id, question_id) DO UPDATE SET "
                "verdict=excluded.verdict, comment=excluded.comment, created_at=excluded.created_at",
                (owner_id, question_id, verdict, comment, now),
            )

    def quiz_flagged_questions(self, min_bad: int = 1) -> list[dict]:
        """Fragen mit mindestens ``min_bad`` Schlecht-Bewertungen, schlechteste
        zuerst — für die Admin-Sichtung. Cross-DB: liefert Ids + Zähler + die
        (optionalen) Begründungen; die Fragentexte holt der Router aus
        council.sqlite."""
        rows = self._conn.execute(
            "SELECT question_id, "
            "  SUM(verdict='schlecht') bad, SUM(verdict='gut') good, "
            "  group_concat(CASE WHEN verdict='schlecht' AND comment IS NOT NULL "
            "    AND trim(comment) != '' THEN comment END, ' • ') comments "
            "FROM quiz_ratings GROUP BY question_id "
            "HAVING bad >= ? ORDER BY bad DESC, good ASC", (min_bad,)).fetchall()
        return [{"question_id": r["question_id"], "bad": r["bad"], "good": r["good"],
                 "comments": r["comments"]} for r in rows]

    def quiz_admin_kennzahlen(self) -> dict:
        """Admin-Quiz-Kennzahlen (Design 21a): ⌀ Trefferquote über alle
        gespielten Antworten (%).

        Reported questions are counted in the admin router instead: whether a
        question is still active is only known in the council store, and a
        retired question must not stay "reported" forever."""
        row = self._conn.execute(
            "SELECT COUNT(*) n, COALESCE(AVG(correct), 0) acc FROM quiz_answers"
        ).fetchone()
        return {"antworten": row["n"], "avg_accuracy": round(row["acc"] * 100)}

    # ---- Quiz: eigene Fragen (RL-U14, privat je Konto) ----

    @staticmethod
    def _user_quiz_row(r) -> dict:
        keys = r.keys()
        return {"id": r["id"], "question": r["question"],
                "options": json.loads(r["options"]), "correct_index": r["correct_index"],
                "district": r["district"], "category": r["category"],
                "explanation": r["explanation"], "practiced": r["practiced"],
                "correct_count": r["correct_count"], "created_at": r["created_at"],
                "qtype": (r["qtype"] if "qtype" in keys else None) or "mc",
                "answer_value": r["answer_value"] if "answer_value" in keys else None,
                "unit": r["answer_unit"] if "answer_unit" in keys else None,
                "range_min": r["range_min"] if "range_min" in keys else None,
                "range_max": r["range_max"] if "range_max" in keys else None}

    def list_user_quiz_questions(self, owner_id: int) -> list[dict]:
        """Alle eigenen Fragen eines Kontos, neueste zuerst — samt Übungs-
        Zählern („3× geübt, 100 %")."""
        rows = self._conn.execute(
            "SELECT * FROM user_quiz_questions WHERE owner_id = ? ORDER BY id DESC",
            (owner_id,)).fetchall()
        return [self._user_quiz_row(r) for r in rows]

    def get_user_quiz_question(self, owner_id: int, question_id: int) -> dict | None:
        r = self._conn.execute(
            "SELECT * FROM user_quiz_questions WHERE owner_id = ? AND id = ?",
            (owner_id, question_id)).fetchone()
        return self._user_quiz_row(r) if r else None

    def save_user_quiz_question(self, owner_id: int, data: dict,
                                question_id: int | None = None) -> int | None:
        """Eigene Frage anlegen (``question_id=None``) oder aktualisieren.
        Beim Bearbeiten werden die Übungs-Zähler zurückgesetzt — die Frage ist
        dann inhaltlich eine andere. Gibt die id zurück (None, wenn die zu
        bearbeitende Frage nicht dem Konto gehört)."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        opts = json.dumps(data["options"], ensure_ascii=False)
        est = (data.get("qtype", "mc"), data.get("answer_value"), data.get("unit"),
               data.get("range_min"), data.get("range_max"))
        with self._conn:
            if question_id is None:
                cur = self._conn.execute(
                    "INSERT INTO user_quiz_questions (owner_id, question, options, "
                    "correct_index, district, category, explanation, qtype, answer_value, "
                    "answer_unit, range_min, range_max, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (owner_id, data["question"], opts, data["correct_index"],
                     data.get("district"), data["category"], data.get("explanation"),
                     *est, now))
                return neue_id(cur)
            cur = self._conn.execute(
                "UPDATE user_quiz_questions SET question=?, options=?, correct_index=?, "
                "district=?, category=?, explanation=?, qtype=?, answer_value=?, "
                "answer_unit=?, range_min=?, range_max=?, practiced=0, correct_count=0 "
                "WHERE owner_id = ? AND id = ?",
                (data["question"], opts, data["correct_index"], data.get("district"),
                 data["category"], data.get("explanation"), *est, owner_id, question_id))
            return question_id if cur.rowcount else None

    def delete_user_quiz_question(self, owner_id: int, question_id: int) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM user_quiz_questions WHERE owner_id = ? AND id = ?",
                (owner_id, question_id))
        return cur.rowcount > 0

    def user_quiz_round(self, owner_id: int, n: int) -> list[dict]:
        """Übungsrunde: nie geübte zuerst, dann die mit der schwächsten
        Trefferquote — innerhalb der Gruppen zufällig gemischt."""
        rows = self._conn.execute(
            "SELECT * FROM user_quiz_questions WHERE owner_id = ? "
            "ORDER BY (practiced = 0) DESC, "
            "  CAST(correct_count AS REAL) / MAX(practiced, 1) ASC, RANDOM() LIMIT ?",
            (owner_id, n)).fetchall()
        return [self._user_quiz_row(r) for r in rows]

    def record_user_quiz_practice(self, owner_id: int, question_id: int, correct: bool) -> None:
        """Übungs-Zähler fortschreiben — bewusst OHNE quiz_answers-Eintrag
        (eigene Fragen geben keine Punkte und zählen nicht für Abzeichen)."""
        with self._conn:
            self._conn.execute(
                "UPDATE user_quiz_questions SET practiced = practiced + 1, "
                "correct_count = correct_count + ? WHERE owner_id = ? AND id = ?",
                (1 if correct else 0, owner_id, question_id))

    # ---- native-app push device tokens ----

    def add_push_token(self, owner_id: int, token: str, platform: str) -> None:
        """Register (or refresh) a device push token for an owner. Re-registering
        the same token upserts owner/platform/last_seen — covers OS token rotation
        and a device being handed to a different account."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO push_tokens (token, owner_id, platform, created_at, last_seen) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(token) DO UPDATE SET owner_id = excluded.owner_id, "
                "platform = excluded.platform, last_seen = excluded.last_seen",
                (token, owner_id, platform, now, now),
            )

    def remove_push_token(self, token: str) -> None:
        """Drop a device token (logout on device, or APNs/FCM reported it stale)."""
        with self._conn:
            self._conn.execute("DELETE FROM push_tokens WHERE token = ?", (token,))

    def get_push_tokens_for_owner(self, owner_id: int) -> list[dict]:
        """Return [{token, platform}] for all of an owner's registered devices."""
        rows = self._conn.execute(
            "SELECT token, platform FROM push_tokens WHERE owner_id = ?", (owner_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def _attach_push_tokens(self, by_owner: dict[int, dict]) -> None:
        """Fill each owner dict's ``push_tokens`` list in a single query. Used by
        the digest/subscription delivery-target helpers so ``kern.delivery`` can
        reach registered devices without its own DB handle."""
        for o in by_owner.values():
            o.setdefault("push_tokens", [])
        if not by_owner:
            return
        placeholders = ",".join("?" * len(by_owner))
        for pr in self._conn.execute(
            f"SELECT owner_id, token, platform FROM push_tokens WHERE owner_id IN ({placeholders})",
            tuple(by_owner.keys()),
        ).fetchall():
            o = by_owner.get(pr["owner_id"])
            if o is not None:
                o["push_tokens"].append({"token": pr["token"], "platform": pr["platform"]})

    # ---- Ergebnis-Meldung N3 (Design 30a) ----

    def owners_with_agenda_match(self, ksinr: int) -> list[int]:
        """Konten, denen zu dieser Sitzung schon ein TOP gemeldet wurde.

        Genau die bekommen später das Ergebnis: Der Vorgang, den sie kennen,
        bekommt seinen Abschluss — wer nie etwas dazu gehört hat, wird nicht
        nachträglich behelligt.
        """
        return [r[0] for r in self._conn.execute(
            "SELECT DISTINCT owner_id FROM council_agenda_matches WHERE ksinr = ? ORDER BY owner_id",
            (ksinr,))]

    def owners_subscribed_to(self, committee: str) -> list[int]:
        """Konten mit Abo auf dieses Gremium (Design 30a, N5)."""
        return [r[0] for r in self._conn.execute(
            "SELECT owner_id FROM committee_subscriptions WHERE committee_name = ? ORDER BY owner_id",
            (committee,))]

    def owners_with_topic_matches_since(self, seit: str) -> list[int]:
        """Konten mit neuen Beschluss-Treffern seit ``seit`` (Design 30a, N6).
        JOIN topics wie überall: Treffer eines gelöschten Themas zählen nicht."""
        return [r[0] for r in self._conn.execute(
            """SELECT DISTINCT m.owner_id FROM council_topic_matches m
               JOIN topics t ON t.id = m.topic_id AND t.owner_id = m.owner_id
               WHERE m.matched_at >= ? ORDER BY m.owner_id""", (seit,))]

    def topic_matches_since(self, owner_id: int, seit: str) -> list[tuple[str, int]]:
        """``[(topic name, decision id)]`` matched since ``seit``; a decision two
        topics share comes twice."""
        return [(r[0], r[1]) for r in self._conn.execute(
            """SELECT DISTINCT t.name, m.decision_id FROM council_topic_matches m
               JOIN topics t ON t.id = m.topic_id AND t.owner_id = m.owner_id
               WHERE m.owner_id = ? AND m.matched_at >= ?
               ORDER BY t.id, m.decision_id""", (owner_id, seit))]

    def result_already_sent(self, ksinr: int, owner_id: int, since: str = "") -> bool:
        """``since`` (UTC, ISO) leaves out markers that are older."""
        return self._conn.execute(
            "SELECT 1 FROM council_results_sent WHERE ksinr = ? AND owner_id = ? AND sent_at >= ?",
            (ksinr, owner_id, since)).fetchone() is not None

    def mark_result_sent(self, ksinr: int, owner_id: int) -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO council_results_sent (ksinr, owner_id, sent_at) VALUES (?,?,?)",
                (ksinr, owner_id, now))

    def evening_notice_sent(self, kind: str, key: str, owner_id: int) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM evening_notices_sent WHERE kind = ? AND key = ? AND owner_id = ?",
            (kind, key, owner_id)).fetchone() is not None

    def evening_notice_ever(self, kind: str, owner_id: int) -> bool:
        """Whether this account has had a notice of ``kind`` before, whatever
        its key — the first one may introduce itself."""
        return self._conn.execute(
            "SELECT 1 FROM evening_notices_sent WHERE kind = ? AND owner_id = ? LIMIT 1",
            (kind, owner_id)).fetchone() is not None

    def mark_evening_notice(self, kind: str, key: str, owner_id: int) -> None:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO evening_notices_sent (kind, key, owner_id, sent_at) "
                "VALUES (?,?,?,?)", (kind, key, owner_id, now))

    # ---- Anlass-Schalter (Design 30a/E) ----

    def get_notify_prefs(self, owner_id: int) -> dict:
        """Die gespeicherten Schalter eines Kontos. Leeres dict = alles auf
        Vorgabe; kern.notify.gewuenscht() legt die Vorgabewerte darüber."""
        import json as _json

        row = self._conn.execute(
            "SELECT notify_prefs FROM web_users WHERE id = ?", (owner_id,)).fetchone()
        if not row or not row[0]:
            return {}
        try:
            value = _json.loads(row[0])
            return value if isinstance(value, dict) else {}
        except (ValueError, TypeError):
            return {}

    def set_notify_prefs(self, owner_id: int, prefs: dict) -> dict:
        """Schalter setzen. Gespeichert wird nur, was bekannt ist — so wächst
        die Spalte nicht mit Müll, wenn jemand am Client herumreicht."""
        import json as _json

        from kern.notify import NOTIFY_DEFAULTS

        sauber = {k: bool(v) for k, v in prefs.items() if k in NOTIFY_DEFAULTS}
        with self._conn:
            self._conn.execute("UPDATE web_users SET notify_prefs = ? WHERE id = ?",
                               (_json.dumps(sauber), owner_id))
        return sauber

    # ---- Benachrichtigungs-Warteschlange (Design 30a) ----

    def enqueue_notification(self, owner_id: int, kind: str, title: str, body_html: str,
                             url: str, created_at: str, deliver_after: str,
                             push_text: str | None = None, wichtig: bool = False) -> int:
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO notification_queue "
                "(owner_id, kind, title, body_html, url, created_at, deliver_after, push_text, "
                "wichtig) VALUES (?,?,?,?,?,?,?,?,?)",
                (owner_id, kind, title, body_html, url, created_at, deliver_after, push_text,
                 1 if wichtig else 0),
            )
        return neue_id(cur)

    #: Nach so vielen erfolglosen Anläufen gilt eine Meldung als unzustellbar.
    #: Sie bleibt als Beleg in der Tabelle stehen (``sent_at`` bleibt NULL),
    #: wird aber nicht mehr ausgewählt — sonst würde eine tote Adresse jeden
    #: Lauf aufs Neue beschäftigen.
    MAX_ZUSTELLVERSUCHE = 3

    def owners_with_due_notifications(self, jetzt_iso: str) -> list[int]:
        return [r[0] for r in self._conn.execute(
            "SELECT DISTINCT owner_id FROM notification_queue "
            "WHERE sent_at IS NULL AND attempts < ? AND deliver_after <= ? ORDER BY owner_id",
            (self.MAX_ZUSTELLVERSUCHE, jetzt_iso))]

    def due_notifications(self, owner_id: int, jetzt_iso: str) -> list[dict]:
        """Offene, fällige Posten — älteste zuerst, damit das Bündel am Ende die
        jüngsten trägt und die wichtigste Einzelmeldung vorne bleibt."""
        return [dict(r) for r in self._conn.execute(
            "SELECT id, kind, title, body_html, url, created_at, push_text, wichtig "
            "FROM notification_queue "
            "WHERE owner_id = ? AND sent_at IS NULL AND attempts < ? AND deliver_after <= ? "
            "ORDER BY id",
            (owner_id, self.MAX_ZUSTELLVERSUCHE, jetzt_iso))]

    #: Wie lange eine Reservierung hält. Ein Konto ist in Sekunden bedient;
    #: eine ältere Marke stammt von einem Lauf, der mittendrin gestorben ist,
    #: und darf die Posten nicht für immer festhalten.
    ZUSTELL_RESERVIERUNG_MIN = 15

    def claim_due_notifications(self, owner_id: int, jetzt_iso: str, token: str) -> list[dict]:
        """Die fälligen Posten eines Kontos für GENAU einen Zustell-Lauf reservieren.

        Vorher lasen ``due_notifications`` und ``mark_notification_sent`` ohne
        Sperre dazwischen: Liefen zwei Zustellungen gleichzeitig (sechs Crons
        stoßen sie an, dazu der Neuigkeiten-Knopf, der minutenlang zustellt),
        bekamen beide dieselben Posten zu sehen und verschickten sie doppelt.

        Jetzt nimmt ``BEGIN IMMEDIATE`` die Schreibsperre, BEVOR gelesen wird.
        Hält schon ein anderer Lauf eine frische Reservierung für dieses Konto,
        kommt eine leere Liste zurück — das Konto wird dann ganz von dem
        anderen Lauf bedient, damit auch die Tagesgrenze nur einmal gezählt
        wird. Sonst tragen alle fälligen Posten danach ``token``.

        Die Uhr ist die echte, nicht ``jetzt_iso``: Ein langer Lauf hält
        ``jetzt_iso`` vom Start fest, und eine damit gestempelte Reservierung
        wäre für einen zweiten Lauf schon abgelaufen, bevor sie beginnt.
        """
        echt = datetime.now(UTC)
        jetzt_echt = echt.isoformat(timespec="seconds")
        frist = (echt - timedelta(minutes=self.ZUSTELL_RESERVIERUNG_MIN)).isoformat(
            timespec="seconds")
        conn = self._conn
        if conn.in_transaction:
            conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            besetzt = conn.execute(
                "SELECT 1 FROM notification_queue WHERE owner_id = ? AND sent_at IS NULL "
                "AND claimed_at IS NOT NULL AND claimed_at >= ? AND claim_token != ? LIMIT 1",
                (owner_id, frist, token)).fetchone()
            if besetzt:
                conn.commit()
                return []
            conn.execute(
                "UPDATE notification_queue SET claimed_at = ?, claim_token = ? "
                "WHERE owner_id = ? AND sent_at IS NULL AND attempts < ? AND deliver_after <= ? "
                "AND (claimed_at IS NULL OR claimed_at < ? OR claim_token = ?)",
                (jetzt_echt, token, owner_id, self.MAX_ZUSTELLVERSUCHE, jetzt_iso, frist, token))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        return [dict(r) for r in conn.execute(
            "SELECT id, kind, title, body_html, url, created_at, push_text, wichtig "
            "FROM notification_queue WHERE claim_token = ? AND owner_id = ? AND sent_at IS NULL "
            "ORDER BY id",
            (token, owner_id))]

    def release_notification_claim(self, token: str) -> None:
        """Was ein Lauf reserviert, aber nicht verschickt hat, wieder freigeben —
        etwa, weil die Tagesgrenze erreicht war. Zugestelltes behält seine Marke
        als Beleg, an ``sent_at`` ändert das nichts."""
        with self._conn:
            self._conn.execute(
                "UPDATE notification_queue SET claimed_at = NULL, claim_token = NULL "
                "WHERE claim_token = ? AND sent_at IS NULL", (token,))

    def bump_notification_attempts(self, ids: list[int]) -> None:
        """Einen erfolglosen Zustellversuch vermerken.

        ``sent_at`` bleibt bewusst NULL: Die Meldung ist nicht zugestellt, also
        soll sie beim nächsten Lauf wieder drankommen. Erst
        ``MAX_ZUSTELLVERSUCHE`` beendet die Wiederholung.
        """
        if not ids:
            return
        ph = ",".join("?" * len(ids))
        with self._conn:
            self._conn.execute(
                f"UPDATE notification_queue SET attempts = attempts + 1 WHERE id IN ({ph})",
                tuple(ids),
            )

    def pending_notification_kinds(self, owner_id: int) -> list[str]:
        return [r[0] for r in self._conn.execute(
            "SELECT DISTINCT kind FROM notification_queue WHERE owner_id = ? AND sent_at IS NULL",
            (owner_id,))]

    def drop_pending_notifications(self, owner_id: int, ausser: tuple[str, ...] = (),
                                   kinds: tuple[str, ...] = ()) -> int:
        """Alles Unzugestellte dieses Kontos verwerfen. Gibt die Anzahl zurück.

        Gedacht für den Moment, in dem jemand Benachrichtigungen abschaltet:
        Was noch wartet, war für ein Einverständnis gedacht, das gerade
        widerrufen wurde. Bliebe es liegen, käme es beim Wiedereinschalten als
        Nachlieferung aus der Zeit, in der ausdrücklich nichts gewollt war.

        Bereits Zugestelltes (``sent_at`` gesetzt) bleibt unangetastet — das ist
        die Historie, keine offene Post.

        ``ausser``: Anlässe, die trotzdem bleiben (die Release-Ankündigung
        geht auch bei ausgeschalteter Zustellung per Mail raus).
        ``kinds``: only these kinds.
        """
        bedingung = f" AND kind NOT IN ({','.join('?' * len(ausser))})" if ausser else ""
        bedingung += f" AND kind IN ({','.join('?' * len(kinds))})" if kinds else ""
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM notification_queue WHERE owner_id = ? AND sent_at IS NULL"
                + bedingung, (owner_id, *ausser, *kinds))
        return cur.rowcount or 0

    def undeliverable_notifications(self, limit: int = 50) -> list[dict]:
        """Aufgegebene Meldungen — fürs Admin-Panel und die Fehlersuche."""
        return [dict(r) for r in self._conn.execute(
            "SELECT id, owner_id, kind, title, created_at, attempts FROM notification_queue "
            "WHERE sent_at IS NULL AND attempts >= ? ORDER BY id DESC LIMIT ?",
            (self.MAX_ZUSTELLVERSUCHE, limit))]

    def notifications_sent_on(self, owner_id: int, tag: str,
                              kinds: Iterable[str] | None = None, *,
                              ohne: bool = False) -> int:
        """Wie viele Zustellungen dieses Konto an diesem Kalendertag schon hatte.

        Ein Bündel zählt als EINE Zustellung, nicht als seine Einzelposten —
        sonst wäre die Grenze nach dem ersten Bündel sofort erschöpft.

        ``kinds`` zählt nur diese Anlässe, mit ``ohne=True`` alles außer ihnen.
        Damit haben die termingebundenen Anlässe ihr eigenes Tageskontingent
        (``kern.notify.TERMINGEBUNDEN``). Tragfähig ist der Filter nur, weil
        ``notify._zustellen_fuer`` je Sorte bündelt: Ein gemischtes Bündel wäre
        in beiden Kontingenten eine Zustellung.
        """
        filt, args = "", ()
        if kinds:
            kinds = sorted(kinds)
            ph = ",".join("?" * len(kinds))
            filt = f" AND kind {'NOT ' if ohne else ''}IN ({ph})"
            args = tuple(kinds)
        einzeln = self._conn.execute(
            "SELECT COUNT(*) FROM notification_queue "
            f"WHERE owner_id = ? AND bundled = 0 AND sent_at LIKE ?{filt}",
            (owner_id, f"{tag}%", *args)
        ).fetchone()[0]
        buendel = self._conn.execute(
            "SELECT COUNT(DISTINCT sent_at) FROM notification_queue "
            f"WHERE owner_id = ? AND bundled = 1 AND sent_at LIKE ?{filt}",
            (owner_id, f"{tag}%", *args)
        ).fetchone()[0]
        return einzeln + buendel

    def mark_notification_sent(self, ids: list[int], jetzt_iso: str, bundled: bool = False) -> None:
        if not ids:
            return
        ph = ",".join("?" * len(ids))
        with self._conn:
            self._conn.execute(
                f"UPDATE notification_queue SET sent_at = ?, bundled = ? WHERE id IN ({ph})",
                (jetzt_iso, 1 if bundled else 0, *ids),
            )

    def get_owner_delivery(self, owner_id: int) -> dict | None:
        """Zustell-Ziele eines Kontos: Kanal, Adresse, Geräte — das, was
        kern.delivery braucht, ohne Themen oder Abos drumherum."""
        r = self._conn.execute(
            "SELECT id AS owner_id, delivery_channel, email, display_name "
            "FROM web_users WHERE id = ? AND status = 'active'", (owner_id,)).fetchone()
        if not r:
            return None
        owner = dict(r)
        by = {owner_id: owner}
        self._attach_push_tokens(by)
        return owner

    def _mit_rollen(self, row) -> dict | None:
        """Ein geladenes Konto um seine Rollen ergänzen.

        Jeder Weg, auf dem ein Konto in den Code kommt, geht hier durch — sonst
        gäbe es einen Ladeweg, auf dem `user["roles"]` fehlt, und die
        Rechteprüfung dahinter wäre ein KeyError oder, schlimmer, ein stilles
        „hat keine Rechte".
        """
        if not row:
            return None
        konto = dict(row)
        konto["roles"] = self.get_web_user_roles(konto["id"])
        return konto

    def get_web_user_by_email(self, email: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM web_users WHERE email = ?", (email.lower().strip(),)
        ).fetchone()
        return self._mit_rollen(row)

    def get_web_user_by_id(self, user_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM web_users WHERE id = ?", (user_id,)
        ).fetchone()
        return self._mit_rollen(row)

    def set_web_user_limits(self, user_id: int, deep_limit: int | None,
                            limits_unlocked: bool) -> None:
        """Admin-steuerbare Frage-Limits je Konto: Recherche-Tageslimit
        (None = Standard, 0 = unbegrenzt) + Rate-Limit-Befreiung."""
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET deep_limit = ?, limits_unlocked = ? WHERE id = ?",
                (deep_limit, 1 if limits_unlocked else 0, user_id))

    def list_web_users(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, email, role, status, email_verified, created_at "
            "FROM web_users ORDER BY created_at"
        ).fetchall()
        karte = self.web_user_roles_map()
        return [dict(r, roles=karte.get(r["id"], [])) for r in rows]

    # ---- Rollen (n:m, siehe kern/roles.py) ----

    def get_web_user_roles(self, user_id: int) -> list[str]:
        """Die vergebenen Rollen eines Kontos, in fester Reihenfolge.

        Die Standardrolle steht NICHT in der Tabelle und wird hier auch nicht
        erfunden — `kern.roles.permissions_for` kommt mit einer leeren Liste
        zurecht, sie trägt ohnehin keine Rechte.
        """
        from kern import roles as _roles
        try:
            rows = self._conn.execute(
                "SELECT role FROM web_user_roles WHERE user_id = ?", (user_id,)).fetchall()
        except sqlite3.OperationalError as exc:
            # Eine Datenbank, die noch nicht migriert ist, soll niemanden
            # aussperren — sie fällt auf die Alt-Spalte zurück.
            if not tabelle_fehlt(exc):
                raise
            row = self._conn.execute(
                "SELECT role FROM web_users WHERE id = ?", (user_id,)).fetchone()
            return _roles.known_roles([row["role"]] if row else [])
        return _roles.known_roles([r["role"] for r in rows])

    def set_web_user_roles(self, user_id: int, roles, granted_by: int | None = None) -> list[str]:
        """Die Rollen eines Kontos setzen — die EINZIGE Stelle, die schreibt.

        Schreibt beides in einer Transaktion: die Zeilen in `web_user_roles`
        (die Wahrheit) und die abgeleitete Spalte `web_users.role` (das
        Schaufenster für die ausgelieferte iOS-App). Zwei Wahrheiten wären hier
        genau die stille Sorte Fehler, die niemandem auffällt, bis jemand
        aussperrt ist — deshalb gibt es nur diesen einen Schreiber.

        Gibt die tatsächlich gesetzten (bekannten) Rollen zurück.
        """
        from kern import roles as _roles
        gewuenscht = _roles.known_roles(roles)
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute("DELETE FROM web_user_roles WHERE user_id = ?", (user_id,))
            self._conn.executemany(
                "INSERT INTO web_user_roles (user_id, role, granted_at, granted_by) "
                "VALUES (?, ?, ?, ?)",
                [(user_id, r, now, granted_by) for r in gewuenscht])
            self._conn.execute(
                "UPDATE web_users SET role = ? WHERE id = ?",
                (_roles.primary_role(gewuenscht), user_id))
        return gewuenscht

    def web_user_roles_map(self, user_ids=None) -> dict[int, list[str]]:
        """Rollen für viele Konten auf einmal — für die Admin-Liste.

        Eine Abfrage je Zeile wäre bei mehreren hundert Konten das übliche
        N+1-Problem; `user_ids=None` holt alles, was überhaupt eine Rolle hat
        (die Tabelle enthält nur die Nicht-Standard-Fälle und ist damit klein).
        """
        from kern import roles as _roles
        sql = "SELECT user_id, role FROM web_user_roles"
        args: tuple = ()
        if user_ids is not None:
            ids = list(user_ids)
            if not ids:
                return {}
            sql += f" WHERE user_id IN ({','.join('?' * len(ids))})"
            args = tuple(ids)
        try:
            rows = self._conn.execute(sql, args).fetchall()
        except sqlite3.OperationalError as exc:
            if not tabelle_fehlt(exc):
                raise
            return {}
        roh: dict[int, list[str]] = {}
        for r in rows:
            roh.setdefault(r["user_id"], []).append(r["role"])
        return {uid: _roles.known_roles(rs) for uid, rs in roh.items()}

    def add_web_user_role(self, user_id: int, role: str, granted_by: int | None = None) -> list[str]:
        """Eine Rolle ERGÄNZEN, ohne die anderen anzufassen.

        Der Unterschied zu `set_web_user_roles` ist der Grund, warum es beides
        gibt: `grant_admin.py` soll jemanden zum Admin machen, ihm dabei aber
        nicht sein Ratsmandat wegnehmen.
        """
        return self.set_web_user_roles(
            user_id, [*self.get_web_user_roles(user_id), role], granted_by)

    def remove_web_user_role(self, user_id: int, role: str, granted_by: int | None = None) -> list[str]:
        """Eine Rolle entziehen, die anderen behalten."""
        return self.set_web_user_roles(
            user_id, [r for r in self.get_web_user_roles(user_id) if r != role], granted_by)

    def set_web_user_role(self, user_id: int, role: str) -> None:
        """Alt-Weg: genau EINE Rolle setzen.

        Bleibt, weil die ausgelieferte iOS-App `PUT /admin/users/{id}/role`
        aufruft (`AdminView.swift`) — ein entfernter Weg hieße dort ein stiller
        Fehlschlag. Er ist bewusst kein Sonderpfad, sondern schreibt über
        `set_web_user_roles`; sonst hätte er die Tabelle nicht mitgezogen.
        """
        from kern import roles as _roles
        self.set_web_user_roles(user_id, [] if role == _roles.DEFAULT_ROLE else [role])

    def increment_token_version(self, user_id: int) -> int:
        """Bump token_version so all existing JWTs for this user become invalid.

        **Verwirft dabei einen schwebenden Adresswechsel.** Beide Aufrufer
        (Passwort-Reset und Passwortwechsel) heißen „das Konto war womöglich in
        fremder Hand". Die Warnmail zum Adresswechsel verspricht genau das:
        „ändere jetzt dein Passwort — damit wird der Wechsel hinfällig". Bis
        10/2026 stimmte das nicht: Der Link im Postfach des Angreifers blieb
        gültig, und mit der übernommenen Adresse holte er sich das Konto über
        „Passwort vergessen" zurück. Erstbestätigungs-Tokens (``new_email IS
        NULL``) bleiben, wie bei ``cancel_email_change``.

        **Und alles andere, was eine fremde Sitzung hinterlassen haben kann**
        (Sicherheitsprüfung 10/2026, F14/F20/F21/F22). Ein JWT ist nicht der
        einzige Zugang, den man sich mit einer übernommenen Sitzung anlegt:

        * **Push-Geräte** — ein eingetragenes Fremdgerät bekam sonst nach dem
          Reset weiter jede Meldung des Kontos. Die eigene App trägt sich beim
          nächsten Start von selbst wieder ein.
        * **Offene Reset-Links** — ein vor dem Absichern angeforderter Link
          setzte das Passwort sonst eine Stunde lang zurück, über das neue
          hinweg.
        * **Die Kalender-Adresse** — sie ist ein eigenes Geheimnis und lief
          sonst einfach weiter. Sie wird geleert und beim nächsten Abruf der
          Abo-Seite neu angelegt; ein abonnierter Kalender muss die neue
          Adresse dann einmal neu bekommen.
        """
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET token_version = token_version + 1, "
                "calendar_token = NULL WHERE id = ?", (user_id,)
            )
            self._conn.execute(
                "DELETE FROM email_verification_tokens WHERE user_id = ? AND new_email IS NOT NULL",
                (user_id,),
            )
            self._conn.execute("DELETE FROM password_reset_tokens WHERE user_id = ?", (user_id,))
            self._conn.execute("DELETE FROM push_tokens WHERE owner_id = ?", (user_id,))
        row = self._conn.execute("SELECT token_version FROM web_users WHERE id = ?", (user_id,)).fetchone()
        return row[0] if row else 0

    def update_password_hash(self, user_id: int, password_hash: str) -> None:
        with self._conn:
            self._conn.execute(
                # Wer ein Passwort setzt (auch per Reset-Link), hat danach eines —
                # relevant für Apple-only-Konten (password_set war dort 0).
                "UPDATE web_users SET password_hash = ?, password_set = 1 WHERE id = ?",
                (password_hash, user_id),
            )

    def create_password_reset(self, user_id: int, token_hash: str, expires_at: str) -> None:
        """Store a single-use password-reset token (only its sha256 hash). Drops the
        user's prior unused tokens so requesting a new link invalidates old ones."""
        with self._conn:
            self._conn.execute("DELETE FROM password_reset_tokens WHERE user_id = ?", (user_id,))
            self._conn.execute(
                "INSERT INTO password_reset_tokens(token_hash, user_id, expires_at, used) VALUES (?,?,?,0)",
                (token_hash, user_id, expires_at),
            )

    def consume_password_reset(self, token_hash: str, now: str) -> int | None:
        """Validate + burn a reset token: returns the user_id if it exists, is unused and
        not expired (then marks it used); otherwise None."""
        # In EINER Anweisung prüfen und verbrennen: Zwei gleichzeitige
        # Einlösungen desselben Links kamen vorher beide durch die Prüfung.
        with self._conn:
            cur = self._conn.execute(
                "UPDATE password_reset_tokens SET used = 1 "
                "WHERE token_hash = ? AND used = 0 AND expires_at > ?",
                (token_hash, now),
            )
        if cur.rowcount != 1:
            return None
        row = self._conn.execute(
            "SELECT user_id FROM password_reset_tokens WHERE token_hash = ?", (token_hash,)
        ).fetchone()
        return int(row["user_id"]) if row else None

    def peek_password_reset(self, token_hash: str, now: str) -> int | None:
        """Wem ein Reset-Link gehört — ohne ihn zu verbrennen; ``None`` wenn ungültig."""
        row = self._conn.execute(
            "SELECT user_id FROM password_reset_tokens "
            "WHERE token_hash = ? AND used = 0 AND expires_at > ?",
            (token_hash, now),
        ).fetchone()
        return int(row["user_id"]) if row else None

    def set_email_verified(self, user_id: int, verified: bool = True) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET email_verified = ? WHERE id = ?",
                (1 if verified else 0, user_id),
            )

    def create_email_verification(self, user_id: int, token_hash: str, expires_at: str,
                                  new_email: str | None = None,
                                  code_hash: str | None = None) -> None:
        """Store a single-use email-verification token (only its sha256 hash). Drops the
        user's prior unused tokens so requesting a new link invalidates old ones.

        ``new_email`` gesetzt heißt ADRESSWECHSEL: Erst der Klick auf den Link
        schreibt die Adresse um. Bis dahin bleibt alles beim Alten — Anmeldung,
        Benachrichtigungen und „Passwort vergessen" laufen weiter über die
        bisherige Adresse.
        """
        with self._conn:
            self._conn.execute("DELETE FROM email_verification_tokens WHERE user_id = ?", (user_id,))
            self._conn.execute(
                "INSERT INTO email_verification_tokens"
                "(token_hash, user_id, expires_at, used, new_email, code_hash) "
                "VALUES (?,?,?,0,?,?)",
                (token_hash, user_id, expires_at, (new_email or "").lower().strip() or None,
                 code_hash),
            )

    def consume_email_verification(self, token_hash: str, now: str) -> dict | None:
        """Validate + burn a verification token: returns ``{"user_id", "new_email"}``
        if it exists, is unused and not expired (then marks it used); otherwise None.

        Gibt bewusst ein dict und nicht mehr nur die id zurück: Ob ein Token
        eine Erstbestätigung oder einen Adresswechsel abschließt, steht IM
        TOKEN und nirgends sonst — ein Aufrufer, der das aus der URL oder aus
        dem Kontostand ableiten müsste, läge irgendwann falsch.
        """
        treffer = self.peek_email_verification(token_hash, now)
        if treffer is None:
            return None
        with self._conn:
            cur = self._conn.execute(
                "UPDATE email_verification_tokens SET used = 1 "
                "WHERE token_hash = ? AND used = 0", (token_hash,)
            )
        return treffer if cur.rowcount == 1 else None

    def consume_email_code(self, user_id: int, code_hash: str, now: str,
                           max_versuche: int) -> dict | str:
        """Den Bestätigungscode eines Kontos einlösen.

        Gibt ``{"user_id", "new_email"}`` zurück, wenn er passt (der Token ist
        danach verbraucht, der Link aus derselben Mail also auch). Sonst einen
        Grund: ``"keiner"`` (kein offener Code), ``"falsch"`` oder
        ``"gesperrt"`` — nach ``max_versuche`` Fehlversuchen gilt der Code
        nicht mehr, sonst ließen sich sechs Ziffern durchprobieren.

        Zähler-Prüfung und Erhöhung laufen in einem einzigen atomaren UPDATE
        innerhalb der Transaktion: Parallele Requests können sich so nicht an
        der Obergrenze vorbeischleichen (F8/F33).
        """
        with self._conn:
            row = self._conn.execute(
                "UPDATE email_verification_tokens "
                "SET code_attempts = code_attempts + 1 "
                "WHERE user_id = ? AND used = 0 AND expires_at > ? "
                "  AND code_hash IS NOT NULL AND code_attempts < ? "
                "RETURNING token_hash, code_hash, code_attempts, new_email",
                (user_id, now, max_versuche),
            ).fetchone()
            if not row:
                gesperrt = self._conn.execute(
                    "SELECT 1 FROM email_verification_tokens "
                    "WHERE user_id = ? AND used = 0 AND expires_at > ? "
                    "  AND code_hash IS NOT NULL AND code_attempts >= ?",
                    (user_id, now, max_versuche),
                ).fetchone()
                return "gesperrt" if gesperrt else "keiner"

            if not hmac.compare_digest(str(row["code_hash"]), code_hash):
                return "gesperrt" if int(row["code_attempts"]) >= max_versuche else "falsch"

            cur = self._conn.execute(
                "UPDATE email_verification_tokens SET used = 1 "
                "WHERE token_hash = ? AND used = 0",
                (row["token_hash"],),
            )
            if cur.rowcount != 1:
                return "keiner"
            return {"user_id": user_id, "new_email": row["new_email"]}

    def has_other_pending_email_change(self, new_email: str, exclude_user_id: int, now: str) -> bool:
        """Läuft für ``new_email`` bereits ein echter, code-gesicherter
        Adresswechsel auf einem ANDEREN Konto?

        Schein-Zeilen (``token_hash LIKE 'gesperrt:%'``,
        ``code_hash LIKE 'unbestaetigbar:%'``) und reine Link-Wechsel
        unbestätigter Konten (``code_hash IS NULL``) zählen nicht mit:
        Link-Wechsel tragen keinen ratbaren 6-stelligen Code (ein Wettlauf
        beim Einlösen wird ohnehin über ``IntegrityError`` abgefangen), und
        ein unbestätigtes Wegwerf-Konto darf kein bestätigtes Konto still
        blockieren.
        """
        ziel = new_email.lower().strip()
        row = self._conn.execute(
            "SELECT 1 FROM email_verification_tokens "
            "WHERE new_email = ? AND user_id != ? AND used = 0 AND expires_at > ? "
            "  AND token_hash NOT LIKE 'gesperrt:%' "
            "  AND code_hash IS NOT NULL AND code_hash NOT LIKE 'unbestaetigbar:%' "
            "LIMIT 1",
            (ziel, exclude_user_id, now),
        ).fetchone()
        return row is not None

    def pending_email_code_info(self, user_id: int, now: str) -> dict | None:
        """Aktiver Bestätigungs-Token eines Kontos: ``{"new_email", "hat_echten_code", "schein"}``.

        Unterscheidet echte prüfbare Codes von Schein-Zeilen
        (``code_hash LIKE 'unbestaetigbar:%'``) und reinen Link-Tokens
        (``code_hash IS NULL``), damit Schein-Versuche fremder Konten nicht
        das Zieladressen-Limit der echten Besitzerin füllen.
        """
        row = self._conn.execute(
            "SELECT new_email, code_hash FROM email_verification_tokens "
            "WHERE user_id = ? AND used = 0 AND expires_at > ? "
            "LIMIT 1",
            (user_id, now),
        ).fetchone()
        if not row:
            return None
        code_hash = row["code_hash"]
        schein = bool(code_hash and str(code_hash).startswith("unbestaetigbar:"))
        return {
            "new_email": row["new_email"],
            "hat_echten_code": code_hash is not None and not schein,
            "schein": schein,
        }

    def peek_email_verification(self, token_hash: str, now: str) -> dict | None:
        """Wie ``consume_email_verification``, aber ohne den Token zu verbrennen.

        Für die Prüfung VOR dem Einlösen: Wer den Link öffnet, ohne als das
        Konto angemeldet zu sein, dem er gehört, bekommt eine Ablehnung — und
        der Link muss danach noch funktionieren.
        """
        row = self._conn.execute(
            "SELECT user_id, new_email FROM email_verification_tokens "
            "WHERE token_hash = ? AND used = 0 AND expires_at > ?",
            (token_hash, now),
        ).fetchone()
        if not row:
            return None
        return {"user_id": int(row["user_id"]), "new_email": row["new_email"]}

    def pending_email_change(self, user_id: int, now: str) -> str | None:
        """Die Adresse eines SCHWEBENDEN Wechsels — sonst ``None``.

        Schwebend heißt: Token da, nicht verbraucht, nicht abgelaufen. Ein
        abgelaufener Token ist kein Wechsel mehr; die Oberfläche soll dann
        wieder das normale Formular zeigen und nicht auf eine Bestätigung
        warten, die nicht mehr kommen kann.
        """
        row = self._conn.execute(
            "SELECT new_email FROM email_verification_tokens "
            "WHERE user_id = ? AND used = 0 AND new_email IS NOT NULL AND expires_at > ?",
            (user_id, now),
        ).fetchone()
        return row["new_email"] if row else None

    def cancel_email_change(self, user_id: int) -> None:
        """Einen schwebenden Adresswechsel verwerfen (der Link wird ungültig).

        Rührt Erstbestätigungs-Tokens (``new_email IS NULL``) nicht an: Sonst
        nähme „Wechsel abbrechen" einem unbestätigten Konto den Link, mit dem
        es sich überhaupt erst freischalten kann.
        """
        with self._conn:
            self._conn.execute(
                "DELETE FROM email_verification_tokens WHERE user_id = ? AND new_email IS NOT NULL",
                (user_id,),
            )

    def update_email(self, user_id: int, new_email: str) -> None:
        """Die Adresse eines Kontos umschreiben — und sie damit als bestätigt
        führen (den Weg hierher gibt es nur über einen Link an genau diese
        Adresse).

        Wirft ``sqlite3.IntegrityError``, wenn die Adresse inzwischen vergeben
        ist; das ist ein echter Wettlauf (jemand registriert sie zwischen
        Anstoßen und Klick) und gehört als 409 an den Client, nicht geschluckt.
        """
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET email = ?, email_verified = 1 WHERE id = ?",
                (new_email.lower().strip(), user_id),
            )
            # Ein offener Reset-Link ging an die ALTE Adresse. Er darf das
            # Konto nach dem Umzug nicht mehr zurückholen (F22).
            self._conn.execute("DELETE FROM password_reset_tokens WHERE user_id = ?", (user_id,))

    def delete_web_user(self, user_id: int) -> None:
        """Hard-delete a web account and everything keyed to it (GDPR: right to erasure).

        Räumt jede Tabelle aus ``USER_OWNED_TABLES`` ab — die Liste wird von
        einem Test gegen das Schema geprüft, damit hier nichts liegen bleibt,
        wenn später eine nutzerbezogene Tabelle dazukommt.
        """
        with self._conn:
            # Was am Spieler hängt, hängt nicht am Konto — und bliebe sonst als
            # Waise stehen: Tipp und Rangzeilen zeigen auf `player_id`, nicht
            # auf `owner_id`. Deshalb VOR der Liste, solange die Zeile noch da ist.
            self._conn.execute(
                "DELETE FROM prediction_tips WHERE player_id IN "
                "(SELECT id FROM prediction_players WHERE owner_id = ?)", (user_id,))
            self._conn.execute(
                "DELETE FROM prediction_standings WHERE player_id IN "
                "(SELECT id FROM prediction_players WHERE owner_id = ?)", (user_id,))
            self._shared_notes_hand_over(user_id)
            for table, column in USER_OWNED_TABLES:
                self._conn.execute(f"DELETE FROM {table} WHERE {column} = ?", (user_id,))
            self._conn.execute("DELETE FROM web_users WHERE id = ?", (user_id,))

    # ---- „Meine Gespräche" (5a/I-04 + Design 6a) ---------------------------

    def get_qa_speichern(self, user_id: int) -> int | None:
        """Einwilligung: None = nie gefragt, 1 = speichern, 0 = bewusst aus."""
        row = self._conn.execute(
            "SELECT saves_conversations FROM web_users WHERE id = ?", (user_id,)).fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def set_qa_speichern(self, user_id: int, an: bool) -> None:
        """Schalter umlegen. Löscht bewusst NICHTS — was mit bestehenden
        Gesprächen passiert, entscheidet der Ausschalt-Dialog getrennt."""
        with self._conn:
            self._conn.execute("UPDATE web_users SET saves_conversations = ? WHERE id = ?",
                               (1 if an else 0, user_id))

    def qa_share_anlegen(self, user_id: int, question: str, answer: str,
                         quellen: list[dict] | None,
                         extras: dict | None = None) -> str:
        """Snapshot einer geteilten Antwort (Task 31) → öffentliches Token.
        Bewusste Einzel-Veröffentlichung — unabhängig vom Gespräche-Opt-in.
        `extras` hält die Bausteine neben den Beschlüssen (Debatten, Presse,
        Anlagen, Parteien-Positionen, Grafik, Geschäftsordnung), damit die geteilte Seite dieselbe
        Antwort zeigt wie das Gespräch — und nicht nur deren Textkern."""
        import secrets

        token = secrets.token_urlsafe(16)
        question, answer, quellen, extras = _without_locked(question, answer, quellen, extras)
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO qa_shares (token, user_id, question, answer, sources, created, extras) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (token, user_id, question[:300], answer[:8000],
                 json.dumps(quellen or [], ensure_ascii=False), now,
                 json.dumps(extras, ensure_ascii=False) if extras else None))
        return token

    #: So lange lässt sich eine Antwort aus einem gespeicherten Gespräch teilen.
    QA_ANSWER_RECORD_DAYS = 90
    #: … and so long one that belongs to no saved conversation: the account
    #: declined saving, or has deleted the conversation. Enough for the share
    #: button and the thumbs right below the answer.
    QA_ANSWER_RECORD_HOURS_UNSAVED = 24

    def qa_answer_record_save(self, owner_id: int, question: str, answer: str,
                              sources: list[dict], extras: dict) -> str:
        """Eine gelieferte Antwort festhalten → Kennung für das done-Ereignis."""
        import secrets

        record_id = secrets.token_urlsafe(16)
        question, answer, sources, extras = _without_locked(question, answer, sources, extras)
        now = datetime.utcnow()
        self.qa_answer_records_expired()
        with self._conn:
            self._conn.execute(
                "INSERT INTO qa_answer_records (id, owner_id, created_at, question, answer, "
                "sources, extras) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (record_id, owner_id, now.isoformat(timespec="seconds"), question[:300],
                 answer[:8000], json.dumps(sources, ensure_ascii=False),
                 json.dumps(extras, ensure_ascii=False)))
        return record_id

    def qa_answer_records_expired(self) -> int:
        """Delete the copies whose time is up — with every new answer, daily
        (``scripts/speicherfristen.py``) and at every start.

        Until 24.12.2026 every copy stayed for 90 days, question and answer
        with the account, although the consent card says that nothing is kept
        without saving, and deleting a conversation left its copies behind.

        The copies to keep are listed once (``NOT IN``). Looked up per copy, the
        query read every saved turn for each of them: 10 s for 1000 and 1000,
        with the write lock held and somebody waiting for an answer."""
        now = datetime.utcnow()
        old = (now - timedelta(days=self.QA_ANSWER_RECORD_DAYS)).isoformat(timespec="seconds")
        unsaved = (now - timedelta(hours=self.QA_ANSWER_RECORD_HOURS_UNSAVED)).isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM qa_answer_records WHERE created_at < ? OR (created_at < ? AND (id, owner_id) NOT IN "
                f"(SELECT record_id, user_id FROM ({self._RECORDS_IN_TURNS}) WHERE record_id IS NOT NULL))",
                (old, unsaved))
            return cur.rowcount or 0

    #: Which copy belongs to which saved turn (``answer_id`` in its snapshot).
    _RECORDS_IN_TURNS = (
        "SELECT user_id, conversation_id, json_extract(sources, '$.answer_id') AS record_id "
        "FROM qa_conversation_turns WHERE json_valid(sources)")

    def qa_answer_record_get(self, record_id: str, owner_id: int) -> dict | None:
        """Eine gelieferte Antwort — nur für das Konto, dem sie geliefert wurde."""
        row = self._conn.execute(
            "SELECT question, answer, sources, extras FROM qa_answer_records "
            "WHERE id = ? AND owner_id = ?", (record_id, owner_id)).fetchone()
        if not row:
            return None
        question, answer, sources, extras = _without_locked(
            row["question"], row["answer"], row["sources"], row["extras"])
        try:
            return {"question": question, "answer": answer,
                    "sources": json.loads(sources or "[]"),
                    "extras": json.loads(extras or "{}")}
        except (ValueError, TypeError):
            return None

    def qa_answer_record_set_parties(self, record_id: str, owner_id: int,
                                     parties: list[dict]) -> None:
        """Den Parteien-Baustein nachtragen — er kommt aus eigenem Endpunkt."""
        rec = self.qa_answer_record_get(record_id, owner_id)
        if rec is None:
            return
        extras = {**rec["extras"], "parties": person_lock.mask_tree(parties)}
        with self._conn:
            self._conn.execute(
                "UPDATE qa_answer_records SET extras = ? WHERE id = ? AND owner_id = ?",
                (json.dumps(extras, ensure_ascii=False), record_id, owner_id))

    def qa_share_get(self, token: str) -> dict | None:
        """Öffentliche Sicht eines Snapshots — OHNE user_id."""
        row = self._conn.execute(
            "SELECT question, answer, sources, created, extras FROM qa_shares WHERE token = ?",
            (token,)).fetchone()
        if not row:
            return None
        question, answer, sources, raw_extras = _without_locked(
            row["question"], row["answer"], row["sources"], row["extras"])
        try:
            quellen = json.loads(sources or "[]")
        except (ValueError, TypeError):
            quellen = []
        # Vor dem Bausteine-Nachtrag geteilte Antworten haben keine extras —
        # die Seite zeigt sie dann wie bisher nur mit den Beschlüssen.
        try:
            extras = json.loads(raw_extras or "{}")
        except (ValueError, TypeError):
            extras = {}
        return {"question": question, "answer": answer,
                "sources": quellen, "created": row["created"],
                "debates": extras.get("debates") or [],
                "press_releases": extras.get("press_releases") or [],
                "attachments": extras.get("attachments") or [],
                "parties": extras.get("parties") or [],
                # Die Grafik zur Antwort — vor diesem Nachtrag geteilte
                # Antworten haben keine; die Seite zeigt dann keine.
                "chart": extras.get("chart"),
                # Die Karte „Aus der Geschäftsordnung" — ebenso erst später
                # dazugekommen; ältere Snapshots zeigen sie nicht.
                "rules_of_procedure": extras.get("rules_of_procedure"),
                # Seit 12/2026 die ganze Antwort (``_antwort_festhalten``):
                # übrige Treffer, Fragetyp und was unter der Antwort steht.
                # Ältere Snapshots haben nichts davon — leer bzw. None.
                "more_sources": extras.get("more_sources") or [],
                "qtype": extras.get("qtype"),
                "evidence_level": extras.get("evidence_level"),
                "planning_procedures": extras.get("planning_procedures") or [],
                "sessions": extras.get("sessions") or [],
                "records_state": extras.get("records_state"),
                "timeline": extras.get("timeline"),
                "key_facts": extras.get("key_facts"),
                "steckbriefe": extras.get("steckbriefe") or [],
                # Ein geteilter Recherche-Bericht: seine Bausteine.
                "research": bool(extras.get("research")),
                "bausteine": extras.get("bausteine") or []}

    def qa_share_owner_id(self, token: str) -> int | None:
        """Interne Zuordnung für Moderation; nie Teil der öffentlichen API."""
        row = self._conn.execute(
            "SELECT user_id FROM qa_shares WHERE token = ?", (token,)
        ).fetchone()
        return int(row[0]) if row else None

    def qa_share_delete(self, token: str) -> bool:
        """Einen gemeldeten öffentlichen Snapshot sofort unzugänglich machen."""
        with self._conn:
            cur = self._conn.execute("DELETE FROM qa_shares WHERE token = ?", (token,))
        return (cur.rowcount or 0) > 0

    # ---- „Gründliche Recherche" (RG-10, Task 34) ---------------------------

    def deep_job_anlegen(self, user_id: int, question: str, model: str | None = None,
                         premium: bool = False) -> str:
        """Neuen Recherche-Job registrieren → unerratbare Job-ID.

        ``model`` und ``premium`` halten fest, womit der Bericht geschrieben
        wird — entschieden beim Einreichen aus den Rechten des Kontos, damit
        die Kosten je Bericht nachvollziehbar bleiben und der Client den
        Hinweis „mit erweitertem Modell“ auch nach einem Neustart zeigt.
        """
        import secrets

        job_id = secrets.token_urlsafe(12)
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO deep_research_jobs "
                "(id, user_id, question, status, created, updated, model, premium) "
                "VALUES (?, ?, ?, 'laeuft', ?, ?, ?, ?)",
                (job_id, user_id, question[:300], now, now, model, 1 if premium else 0))
        return job_id

    def deep_job_update(self, job_id: str, status: str, bericht: str | None = None,
                        quellen_json: str | None = None) -> None:
        """Endzustand (oder Statuswechsel) des Jobs persistieren."""
        bericht, quellen_json = person_lock.mask_tree((bericht, quellen_json))
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "UPDATE deep_research_jobs SET status = ?, "
                "report = COALESCE(?, report), sources = COALESCE(?, sources), "
                "updated = ? WHERE id = ?", (status, bericht, quellen_json, now, job_id))

    def deep_job_resume(self, job_id: str) -> None:
        """A stopped job goes on writing its partial report — from now on.

        ``created`` moves along because both daily caps count by it: a job
        stopped yesterday can still be continued (the registry keeps it in
        memory), and its report was counted neither yesterday nor today."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "UPDATE deep_research_jobs SET status = 'laeuft', created = ?, updated = ? "
                "WHERE id = ?", (now, now, job_id))

    def deep_job_get(self, job_id: str, user_id: int) -> dict | None:
        """Job-Zeile — nur für den Eigentümer."""
        row = self._conn.execute(
            "SELECT id, question, status, report, sources, seen, created, updated, "
            "premium AS premium_model "
            "FROM deep_research_jobs WHERE id = ? AND user_id = ?",
            (job_id, user_id)).fetchone()
        if not row:
            return None
        aus = person_lock.mask_tree(dict(row))
        aus["premium_model"] = bool(aus["premium_model"])
        return aus

    def deep_job_aktuell(self, user_id: int) -> dict | None:
        """Der jüngste Job des Kontos — damit der Client nach Navigation oder
        App-Neustart einen laufenden Job (oder frisch fertigen Bericht)
        wiederfindet, ohne sich die ID gemerkt haben zu müssen."""
        row = self._conn.execute(
            "SELECT id, question, status, seen, created, updated "
            "FROM deep_research_jobs WHERE user_id = ? ORDER BY created DESC, id LIMIT 1",
            (user_id,)).fetchone()
        return dict(row) if row else None

    def deep_jobs_heute(self, user_id: int) -> int:
        """Kontingent-Zählung: heutige Jobs, die zählen (laeuft + fertig).
        Gestoppte, abgebrochene und fehlgeschlagene kosten nichts (RG-10).

        „Heute" ist der Tag in OLDENBURG, nicht in UTC. Vorher verglich die
        Abfrage `date(created) = date('now')` — beides UTC —, das Kontingent
        sprang also im Sommer erst um 2 Uhr nachts um. Die Oberfläche sagt
        „ab Mitternacht wieder"; damit das stimmt, beginnt der Tag hier an
        der lokalen Mitternacht (als UTC-Zeitstempel gerechnet, denn genau so
        liegt `created` in der Tabelle).
        """
        # Ein gestoppter Job zählt, sobald sein Bericht schon beim Client war
        # (``counts_against_quota``): Wer kurz vor Schluss stoppte, hatte den
        # Text bereits — und der Job kostete nichts (zweite Prüfung 10/2026,
        # F1). Ein Fehler kostet weiterhin nichts.
        row = self._conn.execute(
            "SELECT COUNT(*) FROM deep_research_jobs WHERE user_id = ? "
            "AND (status IN ('laeuft', 'fertig') "
            "     OR (counts_against_quota = 1 AND status != 'fehler')) AND created >= ?",
            (user_id, _tagesbeginn_utc())).fetchone()
        return int(row[0])

    def deep_partial_reports_today(self, user_id: int) -> int:
        """Today's partial reports that cost no quota. They are full report
        runs all the same, so they get a cap of their own."""
        row = self._conn.execute(
            "SELECT COUNT(*) FROM deep_research_jobs WHERE user_id = ? "
            "AND status = 'teilbericht' AND counts_against_quota = 0 AND created >= ?",
            (user_id, _tagesbeginn_utc())).fetchone()
        return int(row[0])

    def deep_job_mark_counted(self, job_id: str) -> None:
        """Ab jetzt zählt der Job zum Kontingent — der Bericht ist unterwegs."""
        with self._conn:
            self._conn.execute(
                "UPDATE deep_research_jobs SET counts_against_quota = 1 WHERE id = ?", (job_id,))

    def deep_job_gesehen(self, job_id: str, user_id: int) -> None:
        """Bericht wurde gerendert — nicht erneut ungefragt einblenden."""
        with self._conn:
            self._conn.execute(
                "UPDATE deep_research_jobs SET seen = 1 WHERE id = ? AND user_id = ?",
                (job_id, user_id))

    def deep_jobs_verwaiste_beenden(self) -> int:
        """Beim Backend-Start: Jobs, die laut DB noch laufen, deren Thread aber
        mit dem alten Prozess gestorben ist, ehrlich als Fehler markieren —
        der Client bietet dann „Fortsetzen" an (kostet kein Kontingent)."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "UPDATE deep_research_jobs SET status = 'fehler', updated = ? "
                "WHERE status = 'laeuft'", (now,))
            return cur.rowcount

    def deep_jobs_als_fehler(self, job_ids: list[str]) -> int:
        """Beim Backend-Stopp: nur die GENANNTEN Jobs, und nur solange sie
        laufen, als Fehler markieren — die eigenen des stoppenden Prozesses.

        Bei Blau/Grün (deploy/blaugruen/README.md) läuft der nächste Prozess
        schon, wenn dieser stoppt; ein pauschales „alles, was läuft" träfe
        dessen frisch gestartete Recherchen."""
        if not job_ids:
            return 0
        now = datetime.utcnow().isoformat(timespec="seconds")
        ph = ",".join("?" * len(job_ids))
        with self._conn:
            cur = self._conn.execute(
                "UPDATE deep_research_jobs SET status = 'fehler', updated = ? "
                f"WHERE status = 'laeuft' AND id IN ({ph})", (now, *job_ids))
            return cur.rowcount

    def deep_jobs_inhalt_loeschen(self, user_id: int) -> int:
        """„Alle Gespräche löschen" erfasst auch die Recherchen des Kontos.

        Bis 10/2026 blieben Frage und Bericht in ``deep_research_jobs`` liegen,
        und der Dialog meldete „0 gelöscht". Ältere Jobs fallen ganz weg; die
        von HEUTE verlieren nur Frage, Bericht und Quellen — die leere Zeile
        zählt weiter fürs Tageskontingent, sonst gäbe Löschen die fünf
        Recherchen des Tages zurück. Ein laufender Job bleibt unberührt (sein
        Thread schreibt gleich noch hinein); ihn räumt die Frist ab
        (:meth:`deep_jobs_frist_abgelaufen`)."""
        heute = _tagesbeginn_utc()
        with self._conn:
            weg = self._conn.execute(
                "DELETE FROM deep_research_jobs WHERE user_id = ? AND status != 'laeuft' "
                "AND created < ?", (user_id, heute)).rowcount or 0
            geleert = self._conn.execute(
                "UPDATE deep_research_jobs SET question = '', report = NULL, sources = NULL, "
                "seen = 1 WHERE user_id = ? AND status != 'laeuft' "
                "AND (question != '' OR report IS NOT NULL OR sources IS NOT NULL)",
                (user_id,)).rowcount or 0
        return weg + geleert

    #: Wie lange eine Recherche OHNE Einwilligung ins Speichern
    #: (``saves_conversations`` ≠ 1) nach ihrem letzten Stand liegen bleibt.
    #: Sieben Tage, weil der Bericht im Hintergrund entsteht und per Mail/Push
    #: gemeldet wird: Wer die App ein paar Tage nicht öffnet, findet ihn über
    #: ``/deep-research/current`` und den Link der Meldung noch wieder — länger
    #: braucht der Abruf nicht. Mit Einwilligung steht der Bericht ohnehin als
    #: Gespräch da (``_gespraech_anhaengen``).
    DEEP_JOB_FRIST_TAGE = 7

    #: The research jobs a saved conversation points at. The id sits in the
    #: turn's ``sources`` (``deepresearch._gespraech_anhaengen``).
    _DEEP_JOBS_IN_TURNS = (
        "SELECT user_id, conversation_id, json_extract(sources, '$.deep_job_id') AS job_id "
        "FROM qa_conversation_turns WHERE json_valid(sources)")

    def deep_jobs_frist_abgelaufen(self, tage: int | None = None) -> int:
        """Delete finished research past its time limit (daily through
        ``scripts/speicherfristen.py`` and at every start).

        Without consent every job goes. With consent a job stays exactly as
        long as a conversation of the account shows it: sharing a reopened
        report reads the server copy. One without a turn was deleted together
        with its conversation, or its conversation was gone before the report
        was ready, and nobody can reach it any more."""
        tage = self.DEEP_JOB_FRIST_TAGE if tage is None else tage
        grenze = (datetime.utcnow() - timedelta(days=tage)).isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM deep_research_jobs WHERE status != 'laeuft' AND updated < ? "
                "AND (user_id NOT IN (SELECT id FROM web_users WHERE saves_conversations = 1) "
                f"     OR id NOT IN (SELECT job_id FROM ({self._DEEP_JOBS_IN_TURNS}) t "
                "                   WHERE job_id IS NOT NULL AND t.user_id = deep_research_jobs.user_id))",
                (grenze,))
            return cur.rowcount or 0

    def qa_gespraech_start(self, user_id: int, title: str, kind: str = "ask") -> int | None:
        """None, wenn es das Konto (nicht mehr) gibt — schließt das Fenster,
        in dem eine Konto-Löschung zwischen Einwilligungs-Check und Insert
        verwaiste Gesprächsdaten hinterließe (Review-Befund B3)."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            if not self._conn.execute("SELECT 1 FROM web_users WHERE id = ?", (user_id,)).fetchone():
                return None
            cur = self._conn.execute(
                "INSERT INTO qa_conversations (user_id, title, created, updated, kind) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, person_lock.mask(title or "Gespräch").strip()[:120], now, now,
                 kind if kind in self.QA_GESPRAECHS_ARTEN else "ask"))
            return neue_id(cur)

    def qa_turn_speichern(self, conversation_id: int, user_id: int, question: str,
                          answer: str, quellen_json: str | None) -> bool:
        """Turn anhängen — nur ins eigene Gespräch (user_id doppelt geprüft)."""
        question, answer, quellen_json, _ = _without_locked(question, answer, quellen_json, None)
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            ok = self._conn.execute(
                "SELECT 1 FROM qa_conversations WHERE id = ? AND user_id = ?",
                (conversation_id, user_id)).fetchone()
            if not ok:
                return False
            self._conn.execute(
                "INSERT INTO qa_conversation_turns (conversation_id, user_id, question, answer, sources, created) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (conversation_id, user_id, question[:600], answer[:8000], quellen_json, now))
            self._conn.execute("UPDATE qa_conversations SET updated = ? WHERE id = ?",
                               (now, conversation_id))
            return True

    def assistant_check_speichern(self, user_id: int, *, route: str, verdict: str,
                                  stage: str, categories: list[str], reasons: list[str],
                                  model: str | None, duration_ms: int | None,
                                  cost_usd: float | None, question: str | None = None,
                                  answer: str | None = None) -> None:
        """Ein Urteil der Selbstprüfung ablegen.

        Frage und Antwort nur mit Einwilligung — die prüft HIER der Store,
        nicht der Aufrufer: Eine Stelle, die das vergisst, legte sonst Fragen
        von Konten ab, die ausdrücklich nichts speichern wollen.
        """
        mit_text = self.get_qa_speichern(user_id) == 1
        frage = person_lock.mask(question)[:600] if mit_text and question else None
        antwort = person_lock.mask(answer)[:8000] if mit_text and answer else None
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO assistant_checks (user_id, created, route, verdict, stage, "
                "categories, reasons, model, duration_ms, cost_usd, question, answer) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                # Das Konto NUR mit Text — es ist für die Löschung da, und ohne
                # Text gibt es nichts zu löschen (s. SCHEMA).
                (user_id if (frage or antwort) else None, now, route[:200], verdict, stage,
                 json.dumps(categories[:6], ensure_ascii=False),
                 json.dumps([r[:160] for r in reasons[:3]], ensure_ascii=False),
                 model, duration_ms, cost_usd, frage, antwort))

    def selbstpruefung_tag(self, tag: str) -> dict:
        """Die Prüfer-Urteile eines UTC-Tages: wie viele, wie viele „unknown“.

        Für den Herzschlag. Nur ``stage = 'model'`` — die Regel-Stufe urteilt
        nie „unknown“; zählte sie mit, verdünnte sie genau das Signal, auf das
        es ankommt: Fällt das Prüfer-Modell weg (``self_check.judge`` liefert
        dann still „unknown“), prüft die Selbstprüfung nichts mehr.
        """
        r = self._conn.execute(
            "SELECT COUNT(*) n, SUM(CASE WHEN verdict = 'unknown' THEN 1 ELSE 0 END) unk "
            "FROM assistant_checks WHERE stage = 'model' AND substr(created, 1, 10) = ?",
            (tag,)).fetchone()
        return {"model": int(r[0] or 0), "unknown": int(r[1] or 0)}

    def selbstpruefung_auswertung(self, seit: str) -> dict:
        """Die Zahlen für den Admin-Reiter „Lotti“ — ab dem Tag ``seit``."""
        zeilen = self._conn.execute(
            "SELECT route, verdict, stage, categories, duration_ms, cost_usd "
            "FROM assistant_checks WHERE created >= ?", (seit,)).fetchall()
        seiten: dict[str, dict] = {}
        gruende: dict[str, int] = {}
        dauer = sorted(r["duration_ms"] for r in zeilen if r["duration_ms"] is not None)
        for r in zeilen:
            s = seiten.setdefault(r["route"], {"route": r["route"], "checked": 0, "poor": 0})
            s["checked"] += 1
            if r["verdict"] == "poor":
                s["poor"] += 1
            try:
                kategorien = json.loads(r["categories"] or "[]")
            except (ValueError, TypeError):
                kategorien = []
            for k in kategorien:
                gruende[k] = gruende.get(k, 0) + 1
        return {
            "checked": len(zeilen),
            "poor": sum(1 for r in zeilen if r["verdict"] == "poor"),
            "unknown": sum(1 for r in zeilen if r["verdict"] == "unknown"),
            "by_rules": sum(1 for r in zeilen if r["stage"] == "rules" and r["verdict"] == "poor"),
            "cost_usd": round(sum(r["cost_usd"] or 0 for r in zeilen), 4),
            "p50_ms": dauer[len(dauer) // 2] if dauer else None,
            "pages": sorted(seiten.values(), key=lambda x: (-x["poor"], -x["checked"]))[:15],
            "reasons": [{"key": k, "n": n} for k, n in
                        sorted(gruende.items(), key=lambda p: -p[1])[:10]],
        }

    @staticmethod
    def _titel_muster(suche: str | None) -> str | None:
        """LIKE-Muster für die Titel-Suche — oder None, wenn nicht gesucht wird.
        `%` und `_` im Suchwort sind Text, keine Platzhalter (ESCAPE-Zeichen
        ist der Backslash, s. Aufrufer)."""
        begriff = (suche or "").strip().lower()
        if not begriff:
            return None
        for zeichen in ("\\", "%", "_"):
            begriff = begriff.replace(zeichen, "\\" + zeichen)
        return f"%{begriff}%"

    def qa_conversations(self, user_id: int, limit: int = 30, offset: int = 0,
                      suche: str | None = None) -> list[dict]:
        """Eine Seite der Gesprächsliste, neueste zuerst.

        Bis 08/2026 lieferte diese Abfrage hart die letzten 50 Zeilen — wer
        mehr Gespräche hatte, kam an die älteren gar nicht mehr heran (Tims
        Befund 30.08.). Jetzt blättert der Aufrufer; die Gesamtzahl steht in
        `qa_gespraeche_anzahl`, damit die Anzeige nicht die Seitenlänge zählt.

        Sortiert wird nach `updated` UND `id`: `updated` hat nur
        Sekundenauflösung, zwei Gespräche derselben Sekunde stünden sonst in
        beliebiger Reihenfolge — beim Blättern über OFFSET erschiene eines
        doppelt und eines gar nicht.
        """
        muster = self._titel_muster(suche)
        filt = " AND unicode_lower(g.title) LIKE ? ESCAPE '\\'" if muster else ""
        werte: list = [user_id] + ([muster] if muster else []) + [max(0, limit), max(0, offset)]
        rows = self._conn.execute(
            f"""SELECT g.id, g.title, g.updated, g.kind,
                      (SELECT COUNT(*) FROM qa_conversation_turns t WHERE t.conversation_id = g.id) AS n_turns
               FROM qa_conversations g WHERE g.user_id = ?{filt}
               ORDER BY g.updated DESC, g.id DESC LIMIT ? OFFSET ?""", werte).fetchall()
        return [person_lock.mask_tree(dict(r)) for r in rows]

    def qa_gespraeche_anzahl(self, user_id: int, suche: str | None = None) -> int:
        """Wie viele Gespräche das Konto hat (optional: passend zur Suche)."""
        muster = self._titel_muster(suche)
        filt = " AND unicode_lower(title) LIKE ? ESCAPE '\\'" if muster else ""
        werte: list = [user_id] + ([muster] if muster else [])
        return self._conn.execute(
            f"SELECT COUNT(*) FROM qa_conversations WHERE user_id = ?{filt}",
            werte).fetchone()[0]

    def qa_gespraech(self, conversation_id: int, user_id: int) -> dict | None:
        g = self._conn.execute(
            "SELECT id, title, updated, kind FROM qa_conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id)).fetchone()
        if not g:
            return None
        turns = self._conn.execute(
            "SELECT question, answer, sources FROM qa_conversation_turns "
            "WHERE conversation_id = ? ORDER BY id",
            (conversation_id,)).fetchall()
        return {**person_lock.mask_tree(dict(g)),
                "turns": [dict(zip(("question", "answer", "sources"), _without_locked(*t), strict=True))
                          for t in turns]}

    def qa_gespraech_umbenennen(self, conversation_id: int, user_id: int, title: str) -> bool:
        """Titel ändern — nur am eigenen Gespräch (Design 9a②: Wisch links →
        Umbenennen). ``updated`` bleibt unberührt: Umbenennen ist Pflege, kein
        Gesprächsfortschritt, und soll die Liste nicht umsortieren."""
        title = " ".join((title or "").split())[:120]
        if not title:
            return False
        with self._conn:
            cur = self._conn.execute(
                "UPDATE qa_conversations SET title = ? WHERE id = ? AND user_id = ?",
                (title, conversation_id, user_id))
            return (cur.rowcount or 0) > 0

    def qa_gespraech_loeschen(self, conversation_id: int, user_id: int) -> bool:
        """Delete one conversation, and with it the research reports it shows.

        Until 12/2026 question and report stayed in ``deep_research_jobs`` for
        good. Today's jobs are only emptied, as in
        :meth:`deep_jobs_inhalt_loeschen`: the row still counts for the quota."""
        with self._conn:
            jobs = [r[0] for r in self._conn.execute(
                f"SELECT job_id FROM ({self._DEEP_JOBS_IN_TURNS}) "
                "WHERE conversation_id = ? AND user_id = ? AND job_id IS NOT NULL",
                (conversation_id, user_id))]
            for job_id in jobs:
                self._conn.execute(
                    "DELETE FROM deep_research_jobs WHERE id = ? AND user_id = ? AND created < ?",
                    (job_id, user_id, _tagesbeginn_utc()))
                self._conn.execute(
                    "UPDATE deep_research_jobs SET question = '', report = NULL, sources = NULL, "
                    "seen = 1 WHERE id = ? AND user_id = ?", (job_id, user_id))
            self._conn.execute(
                "DELETE FROM qa_answer_records WHERE owner_id = ? AND id IN "
                f"(SELECT record_id FROM ({self._RECORDS_IN_TURNS}) "
                " WHERE conversation_id = ? AND user_id = ?)",
                (user_id, conversation_id, user_id))
            self._conn.execute(
                "DELETE FROM qa_conversation_turns WHERE conversation_id = ? AND user_id = ?",
                (conversation_id, user_id))
            cur = self._conn.execute(
                "DELETE FROM qa_conversations WHERE id = ? AND user_id = ?",
                (conversation_id, user_id))
            return (cur.rowcount or 0) > 0

    def qa_gespraeche_loeschen(self, user_id: int) -> int:
        """Alle Gespräche eines Kontos löschen (Ausschalt-Dialog „Alle löschen")."""
        with self._conn:
            self._conn.execute("DELETE FROM qa_answer_records WHERE owner_id = ?", (user_id,))
            self._conn.execute("DELETE FROM qa_conversation_turns WHERE user_id = ?", (user_id,))
            cur = self._conn.execute("DELETE FROM qa_conversations WHERE user_id = ?", (user_id,))
            return cur.rowcount or 0

    # ---- Feedback ----------------------------------------------------------

    def add_feedback(self, owner_id: int, email: str | None, kind: str, message: str) -> int:
        """Nutzer-Feedback ablegen. Gibt die id zurück."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO feedback (owner_id, email, kind, message, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (owner_id, email, kind, message, now),
            )
        return neue_id(cur)

    def list_feedback(self, limit: int = 100, only_unread: bool = False) -> list[dict]:
        """Neueste zuerst — so steht Unerledigtes oben."""
        where = "WHERE read_at IS NULL" if only_unread else ""
        rows = self._conn.execute(
            f"SELECT id, owner_id, email, kind, message, created_at, read_at, notified_at"
            f" FROM feedback {where} ORDER BY created_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def count_unread_feedback(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) FROM feedback WHERE read_at IS NULL").fetchone()
        return int(row[0]) if row else 0

    def get_feedback(self, feedback_id: int) -> dict | None:
        """Eine einzelne Rückmeldung — für den Versand der Antwort."""
        row = self._conn.execute(
            "SELECT id, owner_id, email, kind, message, created_at, read_at, notified_at"
            " FROM feedback WHERE id = ?", (feedback_id,)).fetchone()
        return dict(row) if row else None

    def mark_feedback_notified(self, feedback_id: int) -> None:
        """Festhalten, dass eine Rückmeldung rausgegangen ist.

        Wird **nach** dem erfolgreichen Versand gesetzt, nicht davor: Ein
        Vermerk ohne Mail wäre die schlechtere Lüge — er nähme der Person die
        Antwort und uns die Möglichkeit, es noch einmal zu versuchen.
        """
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "UPDATE feedback SET notified_at = ? WHERE id = ?", (now, feedback_id))

    def set_feedback_read(self, feedback_id: int, read: bool) -> bool:
        """Als erledigt markieren (oder zurücksetzen). False = es gab die id nicht."""
        now = datetime.utcnow().isoformat(timespec="seconds") if read else None
        with self._conn:
            cur = self._conn.execute(
                "UPDATE feedback SET read_at = ? WHERE id = ?", (now, feedback_id))
        return cur.rowcount > 0

    def get_topic_for_owner(self, owner_id: int, topic_id: int) -> TopicRow | None:
        """Fetch a single topic belonging to owner_id — O(1) vs scanning all topics."""
        row = self._conn.execute(
            "SELECT id, owner_id, chat_id, name, description, created_at FROM topics WHERE id = ? AND owner_id = ?",
            (topic_id, owner_id),
        ).fetchone()
        return TopicRow(**dict(row)) if row else None

    # ---- Cron-Läufe ----
    def record_job_run(
        self, job: str, started_at: str, finished_at: str, status: str,
        duration_s: float, stats: dict | None = None, error: str | None = None,
        *, max_rss_mb: float | None = None, cpu_s: float | None = None,
    ) -> None:
        """Einen Cron-Lauf protokollieren (aus run_guarded). Best-effort: ein
        Schreibfehler darf den Job selbst nie zum Scheitern bringen."""
        import json
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO job_runs "
                    "(job, started_at, finished_at, status, duration_s, stats, error, max_rss_mb, cpu_s)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (job, started_at, finished_at, status, duration_s,
                     json.dumps(stats, ensure_ascii=False) if stats else None, error,
                     max_rss_mb, cpu_s),
                )
        except Exception:  # noqa: BLE001 — Protokollierung ist Beiwerk
            pass

    def merke_request_fehler(self, daten: dict) -> bool:
        """Eine Fehlerart festhalten. Gibt True, wenn sie NEU ist.

        „Neu" heißt: erstmals gesehen, oder nach einem Haken wieder aufgetaucht.
        Nur dann wird alarmiert — sonst flutete ein Ausfall mit tausend
        Anfragen das Postfach mit tausend Mails, und die eine wichtige ginge
        darin unter.

        Wirft nie: Ein Sammler, der die Antwort mit umbringt, ist schlimmer
        als kein Sammler.
        """
        jetzt = datetime.utcnow().isoformat(timespec="seconds")
        try:
            with self._conn:
                vorher = self._conn.execute(
                    "SELECT id, resolved_at, daily FROM request_errors WHERE fingerprint = ?",
                    (daten["fingerprint"],)).fetchone()
                heute = jetzt[:10]
                if vorher is None:
                    self._conn.execute(
                        "INSERT INTO request_errors (fingerprint, exc_type, message, "
                        " route, method, trace, quelle, first_seen, last_seen, count, daily) "
                        "VALUES (?,?,?,?,?,?,?,?,?,1,?)",
                        (daten["fingerprint"], daten["exc_type"], daten["message"],
                         daten["route"], daten["method"], daten["trace"],
                         daten.get("quelle", "server"), jetzt, jetzt,
                         json.dumps({heute: 1})))
                    return True
                war_abgehakt = vorher["resolved_at"] is not None
                self._conn.execute(
                    "UPDATE request_errors SET last_seen = ?, count = count + 1, "
                    " message = ?, trace = ?, daily = ?, resolved_at = NULL WHERE id = ?",
                    (jetzt, daten["message"], daten["trace"],
                     json.dumps(_verlauf_plus(vorher["daily"], heute)), vorher["id"]))
                return war_abgehakt
        except sqlite3.Error:
            logger.exception("Fehler ließ sich nicht festhalten")
            return False

    def request_fehler(self, limit: int = 100, nur_offen: bool = False) -> list[dict]:
        """Die Fehlerarten, zuletzt gesehene zuerst."""
        where = "WHERE resolved_at IS NULL" if nur_offen else ""
        rows = self._conn.execute(
            f"SELECT * FROM request_errors {where} ORDER BY last_seen DESC LIMIT ?",
            (limit,)).fetchall()
        aus = []
        for r in rows:
            z = dict(r)
            # Als Liste von Paaren statt als Objekt: Die Grafik braucht eine
            # Reihenfolge, und ein JSON-Objekt hat keine.
            verlauf = _verlauf_lesen(z.pop("daily", None))
            z["daily"] = [{"tag": t, "n": n} for t, n in sorted(verlauf.items())]
            aus.append(z)
        return aus

    def request_fehler_offen(self) -> int:
        """Wie viele Fehlerarten sind unerledigt? Für das Abzeichen im Panel."""
        r = self._conn.execute(
            "SELECT COUNT(*) FROM request_errors WHERE resolved_at IS NULL").fetchone()
        return int(r[0])

    def request_fehler_abhaken(self, fehler_id: int, abgehakt: bool = True) -> bool:
        """Einen Haken setzen oder wegnehmen."""
        jetzt = datetime.utcnow().isoformat(timespec="seconds") if abgehakt else None
        with self._conn:
            cur = self._conn.execute(
                "UPDATE request_errors SET resolved_at = ? WHERE id = ?",
                (jetzt, fehler_id))
        return cur.rowcount > 0

    def request_fehler_ablegen(self, zuletzt_vor: str) -> int:
        """Check off every open error kind last seen before ``zuletzt_vor``
        (ISO, UTC) — the "file the old ones" action on the operations page.
        A kind that occurs again is open again (``merke_request_fehler``)."""
        jetzt = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "UPDATE request_errors SET resolved_at = ? "
                "WHERE resolved_at IS NULL AND last_seen < ?", (jetzt, zuletzt_vor))
        return cur.rowcount

    def job_runs(self, job: str | None = None, limit: int = 200) -> list[dict]:
        """Cron-Läufe, neueste zuerst; `stats` bereits als dict."""
        import json
        sql = "SELECT * FROM job_runs"
        params: tuple = ()
        if job:
            sql += " WHERE job = ?"
            params = (job,)
        # id als zweites Kriterium: started_at hat Sekunden-Auflösung, zwei
        # Läufe in derselben Sekunde sortierten sonst beliebig.
        sql += " ORDER BY started_at DESC, id DESC LIMIT ?"
        rows = self._conn.execute(sql, (*params, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["stats"] = json.loads(d["stats"]) if d["stats"] else None
            except (ValueError, TypeError):
                d["stats"] = None
            out.append(d)
        return out

    # ---- Aktivitäts-Tracking + Wachstum (Admin 20a) ----
    def record_visit(self, owner_id: int, now: datetime | None = None) -> None:
        """Ein Besuch endet nach 30 Minuten ohne sichtbare Nutzung.

        Ein einziges UPDATE hält parallele Tabs/Geräte zusammen. Der Beginn
        des vorherigen Besuchs bleibt die Untergrenze, damit Ergänzungen
        WÄHREND jenes Besuchs nicht verloren gehen. Keine Verlaufstabelle.
        """
        now = now or datetime.now(UTC)
        stamp = now.astimezone(UTC).isoformat(timespec="microseconds")
        cutoff = (now - timedelta(minutes=30)).isoformat()
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET "
                "visit_previous_at = CASE WHEN visit_active_at IS NULL OR "
                "julianday(visit_active_at) <= julianday(?) THEN visit_started_at ELSE visit_previous_at END, "
                "visit_started_at = CASE WHEN visit_active_at IS NULL OR "
                "julianday(visit_active_at) <= julianday(?) THEN ? ELSE visit_started_at END, "
                "visit_active_at = ? WHERE id = ?",
                (cutoff, cutoff, stamp, stamp, owner_id),
            )

    def visit_window(self, owner_id: int, now: datetime | None = None) -> dict:
        """Lesen verschiebt weder Besuch noch Zeitraum."""
        now = now or datetime.now(UTC)
        row = self._conn.execute(
            "SELECT visit_started_at, visit_previous_at FROM web_users WHERE id = ?",
            (owner_id,),
        ).fetchone()
        until = row["visit_started_at"] if row and row["visit_started_at"] else now.isoformat()
        previous = row["visit_previous_at"] if row else None
        return {
            "since": (previous or (datetime.fromisoformat(until) - timedelta(days=7)).isoformat()).replace("+00:00", "Z"),
            "until": until.replace("+00:00", "Z"),
            "first_visit": previous is None,
        }

    def seen_updates(self, owner_id: int) -> dict[str, str]:
        """Im Rückblick weggeklickte Einträge: Kennung → Eingang beim Wegklicken."""
        return {r["item_id"]: r["arrived"] for r in self._conn.execute(
            "SELECT item_id, arrived FROM today_updates_seen WHERE owner_id = ?", (owner_id,))}

    def mark_updates_seen(self, owner_id: int, items: list[tuple[str, str]], before: str) -> None:
        """Einträge des Rückblicks als gesehen markieren.

        ``items`` sind Paare (Kennung, Eingang) aus ``updates_since`` — den
        Eingang liest der Server, er kommt nie vom Client. Derselbe Eintrag mit
        jüngerem Eingang (eine neue Tagesordnungsänderung) rückt die Marke nach.

        ``before`` ist der Anfang des aktuellen Besuchsfensters. Was davor
        eingegangen ist, zeigt der Rückblick nie wieder — die Fenster folgen
        lückenlos aufeinander und überlappen nicht —, die Zeile ist also
        nutzlos und fliegt raus. Die Tabelle bleibt so je Konto so klein wie
        ein Fenster.
        """
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "DELETE FROM today_updates_seen WHERE owner_id = ? AND julianday(arrived) <= julianday(?)",
                (owner_id, before))
            self._conn.executemany(
                "INSERT INTO today_updates_seen (owner_id, item_id, arrived, seen_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(owner_id, item_id) DO UPDATE SET "
                "arrived = MAX(arrived, excluded.arrived), seen_at = excluded.seen_at",
                [(owner_id, item_id, arrived, now) for item_id, arrived in items])

    def unmark_updates_seen(self, owner_id: int, item_ids: list[str]) -> None:
        """Weggeklickte Einträge wieder einblenden."""
        with self._conn:
            self._conn.executemany(
                "DELETE FROM today_updates_seen WHERE owner_id = ? AND item_id = ?",
                [(owner_id, item_id) for item_id in item_ids])

    def record_activity(self, owner_id: int, feature: str = "session",
                        client: str = "unknown", *, anzahl: int = 1,
                        warten: bool = True) -> bool:
        """Ein Feature-Nutzungsereignis je Konto/Tag/Client zählen (best-effort,
        nie load-bearing). ‚session‘ wird bei jedem eingeloggten Request gesetzt
        (throttled durch den Tages-PK).

        ``client`` ist eines von web | ios | android | app | unknown und kommt
        aus dem ``X-Client``-Header (siehe ``app.clients``). Er steht im PK, weil
        dieselbe Person am selben Tag am Rechner und am Telefon arbeiten kann.

        ``anzahl`` trägt mehrere gesammelte Ereignisse auf einmal nach;
        ``warten=False`` gibt bei einer Schreibsperre sofort auf, statt den
        busy_timeout abzuwarten (der Sitzungs-Zähler in ``app.deps``). Gibt
        zurück, ob geschrieben wurde.
        """
        from datetime import date
        if not warten:
            self._conn.execute("PRAGMA busy_timeout=0")
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO user_activity (owner_id, day, feature, client, count) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(owner_id, day, feature, client) DO UPDATE SET count = count + excluded.count",
                    (owner_id, date.today().isoformat(), feature, client, anzahl),
                )
            return True
        except Exception:  # noqa: BLE001 — Aktivitäts-Log darf nie einen Request brechen
            return False
        finally:
            if not warten:
                self._conn.execute("PRAGMA busy_timeout=5000")

    def take_back_activity(self, owner_id: int, feature: str) -> None:
        """One event of today less, never below zero — for a switch that goes
        off again. On, off and on again is one decision, not two; the count of
        a day is what was left of it in the evening. Best-effort like
        ``record_activity``."""
        from datetime import date
        key = (owner_id, date.today().isoformat(), feature)
        try:
            with self._conn:
                self._conn.execute(
                    "UPDATE user_activity SET count = count - 1 WHERE rowid = ("
                    "SELECT rowid FROM user_activity WHERE owner_id = ? AND day = ? AND feature = ? "
                    "AND count > 0 LIMIT 1)", key)
                # The measurements count accounts by their rows.
                self._conn.execute(
                    "DELETE FROM user_activity WHERE owner_id = ? AND day = ? AND feature = ? "
                    "AND count <= 0", key)
        except Exception:  # noqa: BLE001 — the activity log must never break a request
            return

    def aktivitaet_heute(self, owner_id: int, feature: str) -> int:
        """Wie oft dieses Konto ``feature`` heute benutzt hat — über alle Clients.

        Das Tageskontingent von Lottis Erklärungen zählt hier
        (``council.assistant.TAGES_KONTINGENT``). „Heute“ ist derselbe Tag,
        unter dem ``record_activity`` zählt.
        """
        from datetime import date
        row = self._conn.execute(
            "SELECT COALESCE(SUM(count), 0) FROM user_activity "
            "WHERE owner_id = ? AND day = ? AND feature = ?",
            (owner_id, date.today().isoformat(), feature)).fetchone()
        return int(row[0] or 0)

    def client_usage(self, owner_id: int) -> dict[str, int]:
        """Wie oft dieses Konto von welchem Client aus zugegriffen hat.

        Nur ``session`` wird gezählt: Das ist der Request-Takt und damit das
        einzige Signal, das JEDER Client gleich erzeugt. Zählte man alle
        Features mit, hinge das Bild daran, welche Funktion wo beliebter ist.
        """
        return {r["client"]: r["c"] for r in self._conn.execute(
            "SELECT client, SUM(count) c FROM user_activity "
            "WHERE owner_id = ? AND feature = 'session' GROUP BY client", (owner_id,)).fetchall()}

    def client_split(self, days: int = 30) -> dict:
        """Womit die Leute arbeiten — für die Admin-Statistik.

        Je Client zwei Zahlen: ``n`` (Zugriffe) und ``users`` (Konten, für die
        DIESER Client der meistgenutzte ist). Die zweite ist die, die man
        anzeigt, und sie zählt **jedes Konto genau einmal**.

        Das ist der Punkt, an dem die naheliegende Fassung falsch ist: Zählte
        man je Client die verschiedenen Konten, stünde ein Konto, das App und
        Web benutzt, in beiden Zahlen — die Summe wäre größer als der Bestand,
        und ein Balken daraus behauptete eine Aufteilung, die keine ist.
        Deshalb entscheidet je Konto der Client mit den meisten Zugriffen; wie
        viele Konten überhaupt mehrere benutzen, steht separat in ``both``.

        ``unknown`` (Zeilen von vor der Messung) nimmt an der Kür des
        meistgenutzten Clients nicht teil — ungemessen ist keine Plattform.
        """
        from datetime import date, timedelta
        seit = (date.today() - timedelta(days=max(1, days) - 1)).isoformat()
        rows = self._conn.execute(
            "SELECT owner_id, client, SUM(count) n FROM user_activity "
            "WHERE feature = 'session' AND day >= ? AND client <> 'unknown' "
            "GROUP BY owner_id, client", (seit,)).fetchall()

        zugriffe: dict[str, int] = {}
        je_konto: dict[int, list[tuple[str, int]]] = {}
        for r in rows:
            zugriffe[r["client"]] = zugriffe.get(r["client"], 0) + r["n"]
            je_konto.setdefault(r["owner_id"], []).append((r["client"], r["n"]))

        konten: dict[str, int] = {}
        both = 0
        for eintraege in je_konto.values():
            if len(eintraege) > 1:
                both += 1
            # Bei Gleichstand entscheidet der Name — irgendein Client muss
            # gewinnen, und ein stabiles Ergebnis ist besser als ein zufälliges.
            fuehrend = sorted(eintraege, key=lambda e: (-e[1], e[0]))[0][0]
            konten[fuehrend] = konten.get(fuehrend, 0) + 1

        clients = [{"client": c, "n": zugriffe[c], "users": konten.get(c, 0)}
                   for c in sorted(zugriffe, key=lambda c: -zugriffe[c])]
        return {"clients": clients, "both": both}

    def signup_client_split(self) -> list[dict]:
        """Womit die vorhandenen Konten angelegt wurden. NULL (vor der Messung
        registriert) kommt als ``unknown`` heraus, damit die Summe stimmt."""
        rows = self._conn.execute(
            "SELECT COALESCE(signup_client, 'unknown') client, COUNT(*) n "
            "FROM web_users GROUP BY 1 ORDER BY n DESC").fetchall()
        return [{"client": r["client"], "n": r["n"]} for r in rows]

    def wau_series(self, weeks: int = 8) -> list[dict]:
        """Aktive Konten je Woche (DISTINCT owner_id), älteste zuerst — 20a-WAU.
        Je Woche ``{"day": Enddatum, "n": Konten}``; das Datum beschriftet die
        x-Achse im Frontend (Serverdatum, damit die Achse nicht clientseitig
        geraten wird)."""
        from datetime import date, timedelta
        today = date.today()
        out: list[dict] = []
        for w in range(weeks):
            end = today - timedelta(days=(weeks - 1 - w) * 7)
            start = end - timedelta(days=6)
            n = self._conn.execute(
                "SELECT COUNT(DISTINCT owner_id) FROM user_activity WHERE day BETWEEN ? AND ?",
                (start.isoformat(), end.isoformat())).fetchone()[0]
            out.append({"day": end.isoformat(), "n": n})
        return out

    # ---- Kohorten-Trichter (Plan „Sehen und Zurückholen", Teil A) ----
    #: Die Stufen des Trichters, in der Reihenfolge, in der man sie durchläuft.
    #: `fenster` (Tage) heißt: Die Stufe braucht Zeit, um erreicht zu werden —
    #: ein Konto von gestern KANN „Tag 30" noch nicht geschafft haben. Solche
    #: Stufen weisen deshalb neben der erreichten Zahl aus, wie viele Konten
    #: überhaupt schon so alt sind (``eligible``). Ohne diese Unterscheidung
    #: liest sich jede frische Woche als Totalausfall, und genau das war die
    #: Fehllesart in der ersten Auswertung („0 von 9 heute noch aktiv" —
    #: bei Konten, die drei Tage alt waren).
    KOHORTEN_STUFEN: tuple[tuple[str, str, int | None], ...] = (
        ("registriert", "registriert", None),
        ("bestaetigt", "E-Mail bestätigt", None),
        ("setup_begonnen", "Einrichtung begonnen", None),
        ("setup_fertig", "Einrichtung fertig", None),
        ("haken", "Thema oder Gremium (24 h)", 1),
        ("frage", "erste Frage gestellt", None),
        # „Kam wieder", nicht „ist noch da": gezählt wird, wer im Fenster an
        # IRGENDEINEM weiteren Tag aktiv war. Das ist die Frage, die sich bei
        # zweistelligen Kontozahlen überhaupt beantworten lässt — echtes
        # Verbleiben („war an Tag 30 aktiv") träfe fast nie jemanden und sagte
        # nichts. Die Stufen sind dadurch sauber ineinander enthalten.
        ("tag2", "kam wieder (2. Tag)", 2),
        ("tag7", "kam wieder (7 Tage)", 7),
        ("tag30", "kam wieder (30 Tage)", 30),
    )

    def _stats_ausschluss(self, domains: Iterable[str] = ()) -> set[int]:
        """Konten, die in der Nutzungsstatistik nichts verloren haben.

        Betreiber- und Testkonten sind in einem Bestand dieser Größe nicht
        Rauschen, sondern die Mehrheit: Am 08.09.2026 stammten 15.209 von
        23.888 Zugriffen aus EINEM Konto — dem des Betreibers. Eine Statistik,
        die das mitzählt, misst das eigene Klicken.

        Ausgeschlossen wird, wer das Recht ``admin`` hat (Betreiber und
        Entwickler*innen) oder dessen Adresse auf einer der genannten Domänen
        liegt (``STATS_EXCLUDE_DOMAINS``, kommagetrennt).

        **Gegen das Recht, nicht gegen „hat überhaupt eine Rolle".** Die erste
        Fassung warf jedes Konto mit einer Rollenzeile hinaus und traf damit
        die Ratsmitglieder mit — also ausgerechnet die aufmerksamsten echten
        Nutzer*innen. Am Prod-Bestand gemessen (08.09.2026) waren das fünf von
        fünfzehn ausgeschlossenen Konten. Dieselbe Regel wie überall sonst:
        geprüft wird ein RECHT, nie ein Rollenname (``kern/roles.py``).
        """
        from kern import roles as rollen

        endungen = tuple(
            "@" + d.strip().lstrip("@").lower() for d in domains if d and d.strip())
        raus: set[int] = set()
        for r in self._conn.execute("SELECT id, email, role FROM web_users").fetchall():
            mail = (r["email"] or "").lower()
            if endungen and mail.endswith(endungen):
                raus.add(r["id"])
            # `web_users.role` ist nur ein abgeleitetes Schaufenster — für
            # Konten aus der Zeit vor `web_user_roles` aber das einzige Signal.
            elif "admin" in rollen.permissions_for([r["role"]]):
                raus.add(r["id"])
        rollen_je_konto = self.web_user_roles_map()
        for uid, ihre in rollen_je_konto.items():
            if "admin" in rollen.permissions_for(ihre):
                raus.add(uid)
        return raus

    def admin_wochen(self, wochen: int = 8, ausschluss_domains: Iterable[str] = ()) -> dict:
        """Week-over-week numbers for the admin overview.

        ``wochen`` rolling windows of seven days; the newest ends today, so
        "this week" is the last seven days and every window before it is
        directly comparable. Operator and test accounts are left out of every
        number that belongs to an account (``_stats_ausschluss``); page views
        have no account; visits of one page without a referrer are left out of
        ``guest_views`` and ``guest_visits`` (``_single_page_direct``).

        Returns the window ends, one series per figure (oldest first) and what
        the overview says about guests: how many visits had exactly one page
        and no referrer (``visit_depth``, ``None`` before the first counted
        day) and the days on which visits without a referrer jumped.
        """
        from datetime import date, timedelta
        from statistics import median

        raus = self._stats_ausschluss(ausschluss_domains)
        ph = ",".join(str(int(i)) for i in sorted(raus)) or "0"
        heute = date.today()

        def eins(sql: str, *p: object) -> int:
            r = self._conn.execute(sql, p).fetchone()
            return int(r[0] or 0)

        enden: list[str] = []
        reihen: dict[str, list[int]] = {k: [] for k in (
            "active_accounts", "new_accounts", "guest_views", "questions",
            "answers_without_source", "mails")}
        for i in range(wochen - 1, -1, -1):
            ende = heute - timedelta(days=7 * i)
            a, b = (ende - timedelta(days=6)).isoformat(), ende.isoformat()
            b1 = (ende + timedelta(days=1)).isoformat()
            enden.append(b)

            def akt(feature: str, spalte: str = "SUM(count)", a: str = a, b: str = b) -> int:
                return eins(f"SELECT {spalte} FROM user_activity WHERE feature = ? "
                            f"AND day BETWEEN ? AND ? AND owner_id NOT IN ({ph})", feature, a, b)

            reihen["active_accounts"].append(akt("session", "COUNT(DISTINCT owner_id)"))
            reihen["new_accounts"].append(eins(
                f"SELECT COUNT(*) FROM web_users WHERE created_at >= ? AND created_at < ? "
                f"AND id NOT IN ({ph})", a, b1))
            reihen["guest_views"].append(max(0, eins(
                "SELECT SUM(count) FROM page_views WHERE logged_in = 0 AND day BETWEEN ? AND ?", a, b)
                - sum(self._single_page_direct(a, b).values())))
            reihen["questions"].append(akt("ai_question"))
            reihen["answers_without_source"].append(akt("ai_answer_empty"))
            reihen["mails"].append(eins(
                "SELECT COUNT(*) FROM email_log WHERE ok = 1 AND sent_at >= ? AND sent_at < ?", a, b1))

        woche_ab = (heute - timedelta(days=6)).isoformat()
        tiefe = self._single_page_direct(woche_ab)
        einseitig = sum(tiefe.values()) if tiefe else None

        # A day jumps when its visits without a referrer are at least three
        # times the median of the fourteen days before it — and at least 50,
        # so that 2 → 7 on a quiet weekend is no finding.
        ab = (heute - timedelta(days=21)).isoformat()
        je_tag = {r[0]: int(r[1]) for r in self._conn.execute(
            "SELECT day, SUM(count) FROM visit_sources WHERE source = 'direct' AND day >= ? "
            "GROUP BY day", (ab,))}
        spruenge: list[dict] = []
        for i in range(6, -1, -1):
            tag = heute - timedelta(days=i)
            n = je_tag.get(tag.isoformat(), 0)
            ueblich = int(median(
                je_tag.get((tag - timedelta(days=j)).isoformat(), 0) for j in range(1, 15)))
            if n >= 50 and n >= 3 * max(ueblich, 1):
                oben = self._conn.execute(
                    "SELECT route, SUM(count) n FROM visit_sources WHERE source = 'direct' "
                    "AND day = ? GROUP BY route ORDER BY n DESC LIMIT 1", (tag.isoformat(),)).fetchone()
                spruenge.append({"day": tag.isoformat(), "count": n, "usual": ueblich,
                                 "route": oben[0] if oben else None,
                                 "route_count": int(oben[1]) if oben else None})
        return {
            "week_ends": enden,
            "series": reihen,
            "guest_visits": max(0, eins(
                "SELECT SUM(sessions) FROM page_views WHERE logged_in = 0 AND day >= ?", woche_ab)
                - (einseitig or 0)),
            "single_page_direct": einseitig,
            "direct_spikes": spruenge,
            "mails_failed": eins(
                "SELECT COUNT(*) FROM email_log WHERE ok = 0 AND sent_at >= ?", woche_ab),
            "new_error_kinds": eins(
                "SELECT COUNT(*) FROM request_errors WHERE resolved_at IS NULL AND first_seen >= ?",
                woche_ab),
        }

    #: The features the usage page lists per account, in display order.
    #: Keys are ``user_activity.feature`` values (``EREIGNISSE``).
    NUTZUNG_FUNKTIONEN: tuple[tuple[str, str], ...] = (
        ("ai_question", "Frag den Rat"),
        ("topic_created", "Angelegte Themen"),
        ("search", "Suche"),
        ("research", "Gründliche Recherche"),
        ("analysis", "Auswertungen"),
        ("map", "Karte"),
        ("assistant_explain", "Lotti"),
    )

    #: From this many active days in the window on, an account counts as
    #: regular; below it as occasional.
    REGELMAESSIG_AB_TAGEN = 4

    def admin_konten_nutzung(self, tage: int = 30, ausschluss_domains: Iterable[str] = ()) -> dict:
        """Accounts by activity, functions by accounts, and the most viewed pages.

        For the usage page of the admin area. Operator and test accounts are
        left out (``_stats_ausschluss``); page views have no account and are
        counted as they are. An account is active on a day with at least one
        row in ``user_activity``; "regular" means ``REGELMAESSIG_AB_TAGEN``
        active days or more. The group "Rat und Fraktionen" is every account
        with the permission ``mandate`` (``kern/roles.py``), not a role name.
        """
        from datetime import date, timedelta

        from kern import roles as rollen

        raus = self._stats_ausschluss(ausschluss_domains)
        seit = (date.today() - timedelta(days=max(1, tage) - 1)).isoformat()
        rollen_je_konto = self.web_user_roles_map()
        konten = [r for r in self._conn.execute("SELECT id, role FROM web_users").fetchall()
                  if r["id"] not in raus]
        tage_je_konto = {r[0]: int(r[1]) for r in self._conn.execute(
            "SELECT owner_id, COUNT(DISTINCT day) FROM user_activity WHERE day >= ? "
            "GROUP BY owner_id", (seit,))}

        def mandat(r: sqlite3.Row) -> bool:
            ihre = rollen_je_konto.get(r["id"]) or [r["role"]]
            return "mandate" in rollen.permissions_for(ihre)

        gruppen = {"mandate": {"key": "mandate", "label": "Rat und Fraktionen",
                               "accounts": 0, "active": 0, "regular": 0},
                   "citizens": {"key": "citizens", "label": "Bürger*innen",
                                "accounts": 0, "active": 0, "regular": 0}}
        stufen = {"regular": 0, "occasional": 0, "inactive": 0}
        for r in konten:
            n = tage_je_konto.get(r["id"], 0)
            stufe = ("regular" if n >= self.REGELMAESSIG_AB_TAGEN
                     else "occasional" if n else "inactive")
            stufen[stufe] += 1
            g = gruppen["mandate" if mandat(r) else "citizens"]
            g["accounts"] += 1
            g["active"] += 1 if n else 0
            g["regular"] += 1 if stufe == "regular" else 0

        ph = ",".join(str(int(i)) for i in sorted(raus)) or "0"
        je_funktion = {r[0]: int(r[1]) for r in self._conn.execute(
            f"SELECT feature, COUNT(DISTINCT owner_id) FROM user_activity "
            f"WHERE day >= ? AND owner_id NOT IN ({ph}) GROUP BY feature", (seit,))}
        funktionen = sorted(
            ({"key": k, "label": label, "accounts": je_funktion.get(k, 0)}
             for k, label in self.NUTZUNG_FUNKTIONEN),
            key=lambda f: -f["accounts"])

        seiten = [{"route": r[0], "views": int(r[1]), "guest_views": int(r[2])}
                  for r in self._conn.execute(
                      "SELECT route, SUM(count) n, SUM(CASE WHEN logged_in = 0 THEN count ELSE 0 END) "
                      "FROM page_views WHERE day >= ? GROUP BY route ORDER BY n DESC LIMIT 6",
                      (seit,))]
        fragen, fragende = self._ereignis_konten("ai_question", seit, None, raus)
        ohne_quelle, ohne_quelle_konten = self._ereignis_konten("ai_answer_empty", seit, None, raus)
        return {
            "days": tage,
            "accounts": len(konten),
            "levels": stufen,
            "regular_from_days": self.REGELMAESSIG_AB_TAGEN,
            "groups": list(gruppen.values()),
            "functions": funktionen,
            "pages": seiten,
            "page_views": max(0, int(self._conn.execute(
                "SELECT COALESCE(SUM(count), 0) FROM page_views WHERE day >= ?", (seit,)).fetchone()[0])
                - sum(self._single_page_direct(seit).values())),
            "questions": fragen,
            "accounts_asking": fragende,
            "answers_without_source": ohne_quelle,
            "accounts_without_source": ohne_quelle_konten,
        }

    def admin_kohorten(self, wochen: int = 8, ausschluss_domains: Iterable[str] = ()) -> dict:
        """Der Trichter je Registrierungswoche — und die vier Kennzahlen.

        Beantwortet die Frage, an der die Auswertung vom 08.09.2026 hängen
        blieb: Von den Leuten, die sich anmelden, wie viele richten etwas ein,
        und wie viele kommen wieder? Die Zahlen dafür lagen längst in den
        Tabellen; es fehlte nur die Auswertung.

        Alles ohne Betreiber- und Testkonten (``_stats_ausschluss``). Wie viele
        das waren, steht als ``excluded`` in der Antwort — eine Statistik, die
        stillschweigend Zeilen wegwirft, ist selbst eine Falle.

        „Heute" ist der UTC-Tag (``today_utc``): ``created_at`` steht in UTC,
        und die Frage „ist die Kohorte schon 30 Tage alt?" darf abends nicht
        anders ausfallen als morgens.
        """
        heute = today_utc()
        raus = self._stats_ausschluss(ausschluss_domains)

        # Ein Query je Tabelle statt eines Unterausdrucks je Konto: Der Bestand
        # ist klein, die Zahl der Konten wächst aber, und das hier bleibt so
        # linear wie es aussieht.
        konten = [dict(r) for r in self._conn.execute(
            "SELECT id, created_at, email_verified, setup_started_at, setup_done_at "
            "FROM web_users WHERE created_at IS NOT NULL ORDER BY created_at").fetchall()
            if r["id"] not in raus]

        erste_aktivitaet: dict[int, list[str]] = {}
        for r in self._conn.execute(
                "SELECT owner_id, day FROM user_activity ORDER BY day").fetchall():
            erste_aktivitaet.setdefault(r["owner_id"], []).append(r["day"])
        frage_gestellt = {r["owner_id"] for r in self._conn.execute(
            "SELECT DISTINCT owner_id FROM user_activity WHERE feature = 'ai_question'").fetchall()}
        haken_am: dict[int, str] = {}
        for sql in ("SELECT owner_id, MIN(created_at) a FROM topics GROUP BY owner_id",
                    "SELECT owner_id, MIN(created_at) a FROM committee_subscriptions GROUP BY owner_id"):
            for r in self._conn.execute(sql).fetchall():
                frueher = haken_am.get(r["owner_id"])
                if r["a"] and (frueher is None or r["a"] < frueher):
                    haken_am[r["owner_id"]] = r["a"]

        def montag(tag: date) -> date:
            return tag - timedelta(days=tag.weekday())

        eimer: dict[str, list[dict]] = {}
        grenze = montag(heute) - timedelta(days=7 * (max(1, wochen) - 1))
        # Der Vorzeitraum: dieselbe Spanne unmittelbar davor. Ohne ihn ist jede
        # Zahl nur ein Stand — erst der Vergleich sagt, ob eine Maßnahme etwas
        # bewegt hat, und genau dafür wurde der Trichter gebaut.
        vor_grenze = grenze - timedelta(days=7 * max(1, wochen))
        vorher: list[dict] = []
        for k in konten:
            reg = date.fromisoformat(k["created_at"][:10])
            if reg < vor_grenze:
                continue
            if reg < grenze:
                vorher.append(k)
                continue
            eimer.setdefault(montag(reg).isoformat(), []).append(k)

        def stufen_fuer(gruppe: list[dict]) -> list[dict]:
            out: list[dict] = []
            for key, label, fenster in self.KOHORTEN_STUFEN:
                erreicht = 0
                moeglich = 0
                for k in gruppe:
                    reg = date.fromisoformat(k["created_at"][:10])
                    reif = fenster is None or (heute - reg).days >= fenster
                    if reif:
                        moeglich += 1
                    if not reif:
                        continue
                    if key == "registriert":
                        erreicht += 1
                    elif key == "bestaetigt":
                        erreicht += 1 if k["email_verified"] else 0
                    elif key == "setup_begonnen":
                        erreicht += 1 if k["setup_started_at"] else 0
                    elif key == "setup_fertig":
                        erreicht += 1 if k["setup_done_at"] else 0
                    elif key == "haken":
                        a = haken_am.get(k["id"])
                        erreicht += 1 if a and a[:10] <= (reg + timedelta(days=1)).isoformat() else 0
                    elif key == "frage":
                        erreicht += 1 if k["id"] in frage_gestellt else 0
                    else:  # tagN — ein WEITERER Tag, der Anmeldetag zählt nicht
                        tage = erste_aktivitaet.get(k["id"], [])
                        bis = (reg + timedelta(days=fenster or 0)).isoformat()
                        erreicht += 1 if any(
                            reg.isoformat() < t <= bis for t in tage) else 0
                out.append({"key": key, "label": label, "n": erreicht,
                            "eligible": moeglich, "window_days": fenster})
            return out

        kohorten = [{"week": woche, "n": len(gruppe), "stages": stufen_fuer(gruppe)}
                    for woche, gruppe in sorted(eimer.items())]
        alle = [k for g in eimer.values() for k in g]
        gesamt = stufen_fuer(alle)
        davor = stufen_fuer(vorher)

        def quote(stufen: list[dict], key: str) -> float | None:
            s = next((x for x in stufen if x["key"] == key), None)
            return round(s["n"] / s["eligible"], 3) if s and s["eligible"] else None

        def basis(key: str) -> tuple[int, int]:
            s = next((x for x in gesamt if x["key"] == key), None)
            return (s["n"], s["eligible"]) if s else (0, 0)

        tage_sack = 90
        return {
            "weeks": wochen,
            "excluded": len(raus),
            "cohorts": kohorten,
            "total": gesamt,
            "kennzahlen": {
                "haken_quote": quote(gesamt, "haken"),
                "tag2": quote(gesamt, "tag2"),
                "tag7": quote(gesamt, "tag7"),
                "tag30": quote(gesamt, "tag30"),
                "sackgassen_quote": self.sackgassen_quote(tage_sack),
                "fragen_median": self.fragen_median_je_konto(),
            },
            # Dieselben Zahlen für den Zeitraum davor — die Oberfläche zeigt
            # daraus die Veränderung. `None`, wo es nichts zu vergleichen gibt.
            "previous": {
                "haken_quote": quote(davor, "haken"),
                "tag2": quote(davor, "tag2"),
                "tag7": quote(davor, "tag7"),
                "tag30": quote(davor, "tag30"),
                "sackgassen_quote": self.sackgassen_quote(tage_sack, versatz=tage_sack),
                "fragen_median": self.fragen_median_je_konto(versatz=7),
            },
            # Zähler und Nenner hinter den Quoten: „43 %" allein sagt nicht,
            # ob es 3 von 7 oder 43 von 100 sind.
            "basis": {
                "haken": basis("haken"), "tag2": basis("tag2"),
                "tag7": basis("tag7"), "tag30": basis("tag30"),
                "sackgassen": self.sackgassen_basis(tage_sack),
                "vorher_n": len(vorher),
            },
        }

    def sackgassen_basis(self, tage: int = 90, versatz: int = 0) -> tuple[int, int]:
        """(Antworten ohne Quelle, Antworten gesamt) im Fenster — ``versatz``
        Tage zurückgeschoben für den Vorzeitraum."""
        ende = datetime.now(UTC) - timedelta(days=versatz)
        seit = (ende - timedelta(days=tage)).date().isoformat()
        bis = ende.date().isoformat()
        ohne = [v for r in self._conn.execute(
            "SELECT answer, sources FROM qa_conversation_turns WHERE created >= ? AND created < ?",
            (seit, bis + "T99")) if (v := _without_source(r["answer"], r["sources"])) is not None]
        return (sum(ohne), len(ohne))

    def sackgassen_quote(self, tage: int = 90, versatz: int = 0) -> float | None:
        """Anteil der Antworten, die keine einzige Quelle nennen.

        Gerechnet auf den GESPEICHERTEN Gesprächen — das ist die einzige
        Quelle, die es heute gibt, und sie deckt nur Konten mit eingeschaltetem
        Speichern ab (am 08.09.2026: 124 von 169 Fragen). Der vollständige
        Zähler kommt mit ``ai_answer_empty`` in ``user_activity``; bis dahin ist
        diese Zahl eine Untergrenze der Wahrheit, keine Schätzung.
        """
        leer, gesamt = self.sackgassen_basis(tage, versatz)
        return round(leer / gesamt, 3) if gesamt else None

    def fragen_median_je_konto(self, tage: int = 7, versatz: int = 0) -> float | None:
        """Median der Fragen je Konto, das im Zeitraum überhaupt aktiv war.

        Der Median und nicht der Mittelwert: Ein einzelnes Konto mit 108 Fragen
        (das des Betreibers) verschöbe jeden Mittelwert so weit, dass er über
        niemanden mehr etwas sagt.
        """
        from datetime import date
        bis = date.today() - timedelta(days=versatz)
        seit = (bis - timedelta(days=tage - 1)).isoformat()
        aktiv = {r["owner_id"] for r in self._conn.execute(
            "SELECT DISTINCT owner_id FROM user_activity WHERE day >= ? AND day <= ?",
            (seit, bis.isoformat())).fetchall()}
        if not aktiv:
            return None
        fragen = {r["owner_id"]: r["c"] for r in self._conn.execute(
            "SELECT owner_id, SUM(count) c FROM user_activity "
            "WHERE day >= ? AND day <= ? AND feature = 'ai_question' GROUP BY owner_id",
            (seit, bis.isoformat())).fetchall()}
        werte = sorted(fragen.get(o, 0) for o in aktiv)
        mitte = len(werte) // 2
        if len(werte) % 2:
            return float(werte[mitte])
        return round((werte[mitte - 1] + werte[mitte]) / 2, 1)

    # ---- Mail-Protokoll (siehe email_log im Schema) ----
    def protokolliere_mail(self, owner_id: int | None, anlass: str, subject: str,
                           ok: bool = True, message_id: str | None = None,
                           jetzt: str | None = None) -> None:
        """Eine verschickte Mail festhalten — best-effort, nie load-bearing.

        Wie ``record_activity``: Ein Protokoll, das den Versand scheitern
        lässt, wäre schlimmer als kein Protokoll. Deshalb schluckt diese
        Methode ihre Fehler; die Mail ist zu diesem Zeitpunkt ohnehin schon
        raus, und ein fehlender Eintrag ist eine Lücke in der Statistik, kein
        Schaden am Konto.

        ``ok=False`` ist ausdrücklich vorgesehen: Ein gescheiterter Versand ist
        die interessantere Zeile von beiden — er erklärt, warum jemand nichts
        bekommen hat, und genau das war bisher nur im Log zu sehen.
        """
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO email_log (owner_id, anlass, subject, sent_at, ok, message_id) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (owner_id, mail_anlass(anlass), (subject or "")[:300],
                     jetzt or datetime.now(UTC).isoformat(timespec="seconds"),
                     1 if ok else 0, message_id))
        except Exception:  # noqa: BLE001 — s. Docstring
            logger.exception("Mail-Protokoll fehlgeschlagen (owner=%s, anlass=%s)",
                             owner_id, anlass)

    def failed_mail_count(self, owner_id: int, anlass: str) -> int:
        """Wie oft eine Mail dieses Anlasses an dieses Konto gescheitert ist
        (``ok = 0`` im Protokoll) — die Obergrenze für Wiederholungen."""
        return int(self._conn.execute(
            "SELECT COUNT(*) FROM email_log WHERE owner_id = ? AND anlass = ? AND ok = 0",
            (owner_id, mail_anlass(anlass))).fetchone()[0])

    def mails_fuer_konto(self, owner_id: int, limit: int = 200, offset: int = 0) -> list[dict]:
        """Die Mails eines Kontos, neueste zuerst.

        Jede Zeile bekommt ``besuch_am_tag``: War das Konto an dem Tag, an dem
        die Mail rausging, überhaupt in der App? Das ist bewusst KEIN
        Klick-Nachweis — ein solcher bräuchte eine Kennung je Empfänger*in im
        Link, und die gibt es hier nicht (siehe ``mail_returns``). Es ist der
        grobe, ehrliche Hinweis: Mail ging raus, an diesem Tag war jemand da.
        """
        rows = self._conn.execute(
            "SELECT id, anlass, subject, sent_at, ok, message_id FROM email_log "
            "WHERE owner_id = ? ORDER BY sent_at DESC, id DESC LIMIT ? OFFSET ?",
            (owner_id, max(1, min(limit, 500)), max(0, offset))).fetchall()
        tage = {r["day"] for r in self._conn.execute(
            "SELECT DISTINCT day FROM user_activity WHERE owner_id = ?", (owner_id,)).fetchall()}
        return [{
            "id": r["id"],
            "anlass": r["anlass"],
            "subject": r["subject"],
            "sent_at": r["sent_at"],
            "ok": bool(r["ok"]),
            "besuch_am_tag": (r["sent_at"] or "")[:10] in tage,
        } for r in rows]

    def mail_zusammenfassung(self, owner_id: int, tage: int = 30) -> dict:
        """Wie viele Mails das Konto bekommen hat — gesamt, im Zeitraum, je Anlass."""
        seit = (datetime.now(UTC) - timedelta(days=tage)).isoformat(timespec="seconds")
        gesamt = self._conn.execute(
            "SELECT COUNT(*) c FROM email_log WHERE owner_id = ? AND ok = 1",
            (owner_id,)).fetchone()["c"]
        zeitraum = self._conn.execute(
            "SELECT COUNT(*) c FROM email_log WHERE owner_id = ? AND ok = 1 AND sent_at >= ?",
            (owner_id, seit)).fetchone()["c"]
        je_anlass = {r["anlass"]: r["c"] for r in self._conn.execute(
            "SELECT anlass, COUNT(*) c FROM email_log WHERE owner_id = ? AND ok = 1 "
            "AND sent_at >= ? GROUP BY anlass ORDER BY c DESC", (owner_id, seit)).fetchall()}
        gescheitert = self._conn.execute(
            "SELECT COUNT(*) c FROM email_log WHERE owner_id = ? AND ok = 0 AND sent_at >= ?",
            (owner_id, seit)).fetchone()["c"]
        return {
            "gesamt": gesamt,
            "zeitraum": zeitraum,
            "tage": tage,
            "je_woche": round(zeitraum * 7 / tage, 1) if tage else 0.0,
            "je_anlass": je_anlass,
            "gescheitert": gescheitert,
        }

    def mail_vielempfaenger(self, tage: int = 30, limit: int = 20) -> list[dict]:
        """Wer die meisten Mails bekommt — die Frage „müssen wir irgendwo kürzen?".

        Sortiert nach Mails je Woche, nicht nach Gesamtzahl: Ein Konto, das es
        seit einem Jahr gibt, stünde sonst immer oben, ohne dass daraus etwas
        folgte.
        """
        seit = (datetime.now(UTC) - timedelta(days=tage)).isoformat(timespec="seconds")
        rows = self._conn.execute(
            "SELECT e.owner_id, COUNT(*) c, MAX(e.sent_at) letzte, "
            "  u.email, u.display_name, u.delivery_channel "
            "FROM email_log e JOIN web_users u ON u.id = e.owner_id "
            "WHERE e.ok = 1 AND e.sent_at >= ? AND e.owner_id IS NOT NULL "
            "GROUP BY e.owner_id ORDER BY c DESC LIMIT ?",
            (seit, max(1, min(limit, 100)))).fetchall()
        ergebnis: list[dict] = []
        for r in rows:
            haeufigster = self._conn.execute(
                "SELECT anlass, COUNT(*) c FROM email_log WHERE owner_id = ? AND ok = 1 "
                "AND sent_at >= ? GROUP BY anlass ORDER BY c DESC LIMIT 1",
                (r["owner_id"], seit)).fetchone()
            ergebnis.append({
                "owner_id": r["owner_id"],
                "email": r["email"],
                "display_name": r["display_name"],
                "delivery_channel": r["delivery_channel"],
                "mails": r["c"],
                "je_woche": round(r["c"] * 7 / tage, 1) if tage else 0.0,
                "letzte": r["letzte"],
                "haeufigster_anlass": haeufigster["anlass"] if haeufigster else None,
            })
        return ergebnis

    def mail_statistik(self, tage: int = 30) -> dict:
        """Mailaufkommen insgesamt: je Anlass, je Tag, und was zurückkam."""
        from datetime import date
        seit = (datetime.now(UTC) - timedelta(days=tage)).isoformat(timespec="seconds")
        seit_tag = (date.today() - timedelta(days=tage)).isoformat()
        je_anlass = [{"anlass": r["anlass"], "mails": r["c"],
                      "konten": r["k"], "gescheitert": r["f"]}
                     for r in self._conn.execute(
                         "SELECT anlass, SUM(ok) c, COUNT(DISTINCT owner_id) k, "
                         "  SUM(1 - ok) f FROM email_log WHERE sent_at >= ? "
                         "GROUP BY anlass ORDER BY c DESC", (seit,)).fetchall()]
        je_tag = [{"tag": r["t"], "mails": r["c"]} for r in self._conn.execute(
            "SELECT substr(sent_at, 1, 10) t, COUNT(*) c FROM email_log "
            "WHERE sent_at >= ? AND ok = 1 GROUP BY t ORDER BY t", (seit,)).fetchall()]
        rueck = [{"anlass": r["anlass"], "rueckkehr": r["c"]} for r in self._conn.execute(
            "SELECT anlass, SUM(count) c FROM mail_returns WHERE day >= ? "
            "GROUP BY anlass ORDER BY c DESC", (seit_tag,)).fetchall()]
        verschickt = sum(a["mails"] or 0 for a in je_anlass)
        zurueck = sum(r["rueckkehr"] or 0 for r in rueck)
        return {
            "tage": tage,
            "verschickt": verschickt,
            "gescheitert": sum(a["gescheitert"] or 0 for a in je_anlass),
            "rueckkehr": zurueck,
            "je_anlass": je_anlass,
            "je_tag": je_tag,
            "rueckkehr_je_anlass": rueck,
        }

    def merke_mail_rueckkehr(self, anlass: str, angemeldet: bool = False) -> None:
        """Einen Aufruf über einen Mail-Link zählen — anonym, aggregiert.

        Gegenstück zu ``merke_seitenaufruf`` und mit derselben Haltung: Tag,
        Anlass, angemeldet ja/nein. Kein Konto, keine Kennung — der Anlass im
        Link ist für alle Empfänger*innen derselben Mail gleich. A link from
        ``MAIL_LINKS_EIGENS`` gets a row of its own instead of counting for
        its mail.
        """
        from datetime import date
        eigens = (anlass or "").strip().lower()
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO mail_returns (day, anlass, logged_in, count) VALUES (?, ?, ?, 1) "
                    "ON CONFLICT(day, anlass, logged_in) DO UPDATE SET count = count + 1",
                    (date.today().isoformat(),
                     eigens if eigens in MAIL_LINKS_EIGENS else mail_anlass(anlass),
                     1 if angemeldet else 0))
        except Exception:  # noqa: BLE001 — eine Zählung darf nichts kosten
            logger.exception("Mail-Rückkehr ließ sich nicht zählen")

    # ---- Seitenaufrufe (anonym, siehe kern/seitenaufrufe.py) ----
    def merke_seitenaufruf(self, route: str, client: str = "web",
                           angemeldet: bool = False, erster: bool = False) -> None:
        """Einen Seitenaufruf zählen — best-effort, nie load-bearing.

        Wie ``record_activity``: Ein Zähler, der einen Request scheitern lässt,
        ist schlimmer als kein Zähler. Der Aufrufer normalisiert Route und
        Client vorher über ``kern.seitenaufrufe``; hier wird nur addiert.
        """
        from datetime import date
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO page_views (day, route, client, logged_in, count, sessions) "
                    "VALUES (?, ?, ?, ?, 1, ?) "
                    "ON CONFLICT(day, route, client, logged_in) DO UPDATE SET "
                    "count = count + 1, sessions = sessions + ?",
                    (date.today().isoformat(), route, client, 1 if angemeldet else 0,
                     1 if erster else 0, 1 if erster else 0),
                )
        except Exception:  # noqa: BLE001 — Zählung darf nie einen Request brechen
            pass

    def count_visit_source(self, source: str, route: str) -> None:
        """Count where a visit came from — best effort, like the page views.

        The caller maps both values first (``kern.traffic.classify_source``,
        ``kern.seitenaufrufe.normalisieren``); an unknown category is dropped
        here rather than stored as a row of its own.
        """
        from datetime import date

        from kern.traffic import SOURCES
        if source not in SOURCES:
            return
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO visit_sources (day, source, route, count) VALUES (?, ?, ?, 1) "
                    "ON CONFLICT(day, source, route) DO UPDATE SET count = count + 1",
                    (date.today().isoformat(), source, route))
        except Exception:  # noqa: BLE001 — counting must never break a request
            pass

    def count_visit_depth(self, entry: str, angemeldet: bool = False,
                          second: bool = False) -> None:
        """Count the first page of a tab, or that the tab went on to a second
        one — best effort, like the page views. ``entry`` comes from the
        browser and is checked here: anything but the two known kinds is
        dropped."""
        from datetime import date
        if entry not in ("direct", "other"):
            return
        spalte = "continued" if second else "visits"
        try:
            with self._conn:
                self._conn.execute(
                    f"INSERT INTO visit_depth (day, entry, logged_in, {spalte}) VALUES (?, ?, ?, 1) "
                    f"ON CONFLICT(day, entry, logged_in) DO UPDATE SET {spalte} = {spalte} + 1",
                    (date.today().isoformat(), entry, 1 if angemeldet else 0))
        except Exception:  # noqa: BLE001 — counting must never break a request
            pass

    #: Below this many visits a day an operator is not named — neither in the
    #: panel nor, from the next day on, in the table.
    NETWORK_MIN_VISITS = 10

    def count_visit_network(self, network: str, kind: str, browser: str) -> None:
        """Count the network and browser family of one visit without account
        and referrer — best effort, like the page views. The first visit of a
        day removes the names of small networks from the days before."""
        from datetime import date

        from kern.ip_networks import KINDS
        from kern.traffic import BROWSERS
        if kind not in KINDS or browser not in BROWSERS:
            return
        today = date.today().isoformat()
        try:
            with self._conn:
                if not self._conn.execute(
                        "SELECT 1 FROM visit_networks WHERE day = ? LIMIT 1", (today,)).fetchone():
                    self._forget_small_networks(today)
                self._conn.execute(
                    "INSERT INTO visit_networks (day, network, kind, browser, count) VALUES (?, ?, ?, ?, 1) "
                    "ON CONFLICT(day, network, kind, browser) DO UPDATE SET count = count + 1",
                    (today, network[:100], kind, browser))
        except Exception:  # noqa: BLE001 — counting must never break a request
            pass

    def _forget_small_networks(self, before: str) -> None:
        """Move the counts of small networks to the nameless row of their day."""
        small = self._conn.execute(
            "SELECT day, network FROM visit_networks WHERE day < ? AND network != '' "
            "GROUP BY day, network HAVING SUM(count) < ?", (before, self.NETWORK_MIN_VISITS)).fetchall()
        for day, network in small:
            self._conn.execute(
                "INSERT INTO visit_networks (day, network, kind, browser, count) "
                "SELECT day, '', kind, browser, count FROM visit_networks WHERE day = ? AND network = ? "
                "ON CONFLICT(day, network, kind, browser) DO UPDATE SET count = count + excluded.count",
                (day, network))
            self._conn.execute("DELETE FROM visit_networks WHERE day = ? AND network = ?", (day, network))

    def visit_network_stats(self, since: str) -> dict:
        """Networks and browsers of visits without account and referrer since
        ``since``. Named are only operators with ``NETWORK_MIN_VISITS`` visits
        on a day; the rest is one row per kind."""
        from kern.ip_networks import KINDS, display
        from kern.traffic import BROWSERS
        per_day: dict[tuple[str, str], int] = {}
        rows = self._conn.execute(
            "SELECT day, network, kind, browser, count FROM visit_networks WHERE day >= ?", (since,)).fetchall()
        for r in rows:
            per_day[r["day"], r["network"]] = per_day.get((r["day"], r["network"]), 0) + r["count"]
        networks: dict[tuple[str, str], dict[str, int]] = {}
        for r in rows:
            named = r["network"] and per_day[r["day"], r["network"]] >= self.NETWORK_MIN_VISITS
            browsers = networks.setdefault((r["network"] if named else "", r["kind"]), {})
            browsers[r["browser"]] = browsers.get(r["browser"], 0) + r["count"]
        result = [{
            "network": display(name) or None, "kind": kind, "kind_label": KINDS.get(kind, kind), "n": sum(b.values()),
            "browsers": [{"label": BROWSERS.get(k, k), "n": n}
                         for k, n in sorted(b.items(), key=lambda x: -x[1])],
        } for (name, kind), b in networks.items()]
        result.sort(key=lambda x: -x["n"])
        return {
            "since": min((r["day"] for r in rows), default=None),
            "visits": sum(x["n"] for x in result),
            "min_visits": self.NETWORK_MIN_VISITS,
            "networks": result[:15],
        }

    def _single_page_direct(self, since: str, until: str = "9999") -> dict[str, int]:
        """Per day: visits without account and referrer that opened exactly
        one page. Programs look like this, and so does a person with a
        bookmark; the admin panel keeps them out of its main figures and shows
        them next to those (Tim's decision, 23.12.2026). Each is exactly one
        page view. Days before the first counted one (19.12.2026) are missing.
        """
        return {r["day"]: max(0, r["visits"] - r["continued"]) for r in self._conn.execute(
            "SELECT day, visits, continued FROM visit_depth "
            "WHERE entry = 'direct' AND logged_in = 0 AND day BETWEEN ? AND ?", (since, until))}

    def count_topic_page(self, topic: str, source: str, curated: bool = False,
                         step: str = "views") -> None:
        """Count one view of a topic page without an account (``views``), or
        that a visit which started there opened a second page (``continued``)
        or the registration page (``signup``) — best effort, like the page
        views. The caller passes only slugs of topics that exist; an unknown
        source or step is dropped here."""
        from datetime import date

        from kern.traffic import SOURCES
        if source not in SOURCES or step not in ("views", "continued", "signup") or not topic:
            return
        try:
            with self._conn:
                self._conn.execute(
                    f"INSERT INTO topic_page_visits (day, topic, source, curated, {step}) "
                    f"VALUES (?, ?, ?, ?, 1) ON CONFLICT(day, topic, source) DO UPDATE SET "
                    f"{step} = {step} + 1, curated = MAX(curated, excluded.curated)",
                    (date.today().isoformat(), topic, source, 1 if curated else 0))
        except Exception:  # noqa: BLE001 — counting must never break a request
            pass

    def topic_page_stats(self, days: int = 30) -> dict:
        """Views of the topic pages without an account over the last ``days``
        days, per topic and against the span before.

        ``visits`` are views from outside (every source but ``internal``),
        ``internal`` those from another page of ours; ``continued`` and
        ``signup`` are the visits from outside that opened a second page or
        the registration page. ``since`` is the first day anything was
        counted, ``None`` before that; ``previous`` stays ``None`` until the
        whole span before was counted — half a span reads like a rise."""
        from datetime import date

        from kern.traffic import SOURCES
        days = max(1, days)
        today = date.today()
        since = (today - timedelta(days=days - 1)).isoformat()
        before = (today - timedelta(days=2 * days - 1)).isoformat()
        erster = self._conn.execute("SELECT MIN(day) FROM topic_page_visits").fetchone()[0]
        davor = 0 if erster and erster <= before else None
        topics: dict[str, dict] = {}

        def row(topic: str) -> dict:
            return topics.setdefault(topic, {
                "topic": topic, "visits": 0, "previous": davor, "internal": 0,
                "continued": 0, "signup": 0, "sources": []})

        for r in self._conn.execute(
                "SELECT topic, source, SUM(views) v, SUM(continued) c, SUM(signup) s "
                "FROM topic_page_visits WHERE day >= ? GROUP BY topic, source ORDER BY v DESC",
                (since,)).fetchall():
            t = row(r["topic"])
            if r["source"] == "internal":
                t["internal"] += int(r["v"])
            else:
                t["visits"] += int(r["v"])
                t["continued"] += int(r["c"])
                t["signup"] += int(r["s"])
                if r["v"]:
                    t["sources"].append({"key": r["source"], "label": SOURCES[r["source"]], "n": int(r["v"])})
        if davor is not None:
            for r in self._conn.execute(
                    "SELECT topic, SUM(views) v FROM topic_page_visits "
                    "WHERE day >= ? AND day < ? AND source != 'internal' GROUP BY topic",
                    (before, since)).fetchall():
                row(r["topic"])["previous"] = int(r["v"])
        return {"days": days, "since": erster, "compared": davor is not None,
                "topics": sorted(topics.values(), key=lambda t: (-t["visits"], -t["internal"], t["topic"]))}

    def count_bot_hits(self, hits: list[tuple[str, str, int]]) -> int:
        """Add ``(bot, page, n)`` rows for today; returns how many requests were
        counted. Unknown categories are dropped (see ``kern.traffic``)."""
        from datetime import date

        from kern.traffic import BOT_CATEGORIES, BOT_PAGES
        day = date.today().isoformat()
        rows = [(day, bot, page, n) for bot, page, n in hits
                if bot in BOT_CATEGORIES and page in BOT_PAGES and n > 0]
        if not rows:
            return 0
        with self._conn:
            self._conn.executemany(
                "INSERT INTO bot_hits (day, bot, page, count) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(day, bot, page) DO UPDATE SET count = count + excluded.count",
                rows)
        return sum(r[3] for r in rows)

    def traffic_stats(self, days: int = 30) -> dict:
        """Sources of visits and crawler requests over the last ``days`` days,
        with the labels from ``kern.traffic`` — the admin panel shows them as
        they come."""
        from datetime import date

        from kern.traffic import BOT_CATEGORIES, BOT_GROUPS, BOT_PAGES, SOURCES
        days = max(1, days)
        since = (date.today() - timedelta(days=days - 1)).isoformat()
        sources = [{"source": r["source"], "label": SOURCES.get(r["source"], r["source"]), "n": r["n"]}
                   for r in self._conn.execute(
                       "SELECT source, SUM(count) n FROM visit_sources WHERE day >= ? "
                       "GROUP BY source ORDER BY n DESC", (since,)).fetchall()]
        # One page without a referrer: shown on its own, not as a source.
        auto = sum(self._single_page_direct(since).values())
        for s in sources:
            if s["source"] == "direct":
                s["n"] = max(0, s["n"] - auto)
        sources = sorted((s for s in sources if s["n"]), key=lambda s: -s["n"])
        pages_by_bot: dict[str, list[dict]] = {}
        for r in self._conn.execute(
                "SELECT bot, page, SUM(count) n FROM bot_hits WHERE day >= ? "
                "GROUP BY bot, page ORDER BY n DESC", (since,)).fetchall():
            pages_by_bot.setdefault(r["bot"], []).append(
                {"page": r["page"], "label": BOT_PAGES.get(r["page"], r["page"]), "n": r["n"]})
        bots = []
        for r in self._conn.execute(
                "SELECT bot, SUM(count) n, MAX(day) last_day FROM bot_hits WHERE day >= ? "
                "GROUP BY bot ORDER BY n DESC", (since,)).fetchall():
            label, group = BOT_CATEGORIES.get(r["bot"], (r["bot"], "other"))
            bots.append({"bot": r["bot"], "label": label, "group": group,
                         "group_label": BOT_GROUPS.get(group, group), "n": r["n"],
                         "last_day": r["last_day"], "pages": pages_by_bot.get(r["bot"], [])})
        ai = {c for c, (_, g) in BOT_CATEGORIES.items() if g in ("ai_search", "ai_user")}
        series: dict[str, dict] = {}
        for r in self._conn.execute(
                "SELECT day, bot, SUM(count) n FROM bot_hits WHERE day >= ? "
                "GROUP BY day, bot ORDER BY day", (since,)).fetchall():
            row = series.setdefault(r["day"], {"day": r["day"], "n": 0, "ai": 0})
            row["n"] += r["n"]
            if r["bot"] in ai:
                row["ai"] += r["n"]
        return {
            "days": days,
            "visits": sum(s["n"] for s in sources),
            "single_page_direct": auto,
            "networks": self.visit_network_stats(since),
            "sources": sources,
            "bot_requests": sum(b["n"] for b in bots),
            "bots": bots,
            "bot_series": list(series.values()),
        }

    def record_signup_rejection(self, reason: str) -> None:
        """Eine abgewiesene Registrierung zählen (best-effort, nie load-bearing).

        Ein unbekannter Grund wird **verworfen**, nicht gespeichert: Die
        Tabelle soll nur Zeilen aus ``SIGNUP_REJECTION_REASONS`` enthalten
        können, damit ein Tippfehler nicht als eigene Kategorie weiterlebt.
        """
        if reason not in SIGNUP_REJECTION_REASONS:
            return
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO signup_rejections (day, reason, count) VALUES (?, ?, 1) "
                    "ON CONFLICT(day, reason) DO UPDATE SET count = count + 1",
                    (today_utc().isoformat(), reason),
                )
        except Exception:  # noqa: BLE001 — Zählung darf nie einen Request brechen
            pass

    def record_onboarding_chips(self, shown: list[str], picked: list[str]) -> None:
        """Anzeigen und Wahlen im Einrichtungs-Assistenten zählen (best-effort).

        Der Aufrufer (``routers/onboarding.py``) hat die Namen schon gegen die
        Positivliste geprüft; hier wird nur addiert. Ein Zähler, der den Request
        scheitern lässt, wäre schlimmer als keiner.
        """
        if not shown and not picked:
            return
        tag = today_utc().isoformat()
        try:
            with self._conn:
                for chip in dict.fromkeys(shown):
                    self._conn.execute(
                        "INSERT INTO onboarding_chip_stats (day, chip, shown) VALUES (?, ?, 1) "
                        "ON CONFLICT(day, chip) DO UPDATE SET shown = shown + 1", (tag, chip))
                for chip in dict.fromkeys(picked):
                    self._conn.execute(
                        "INSERT INTO onboarding_chip_stats (day, chip, picked) VALUES (?, ?, 1) "
                        "ON CONFLICT(day, chip) DO UPDATE SET picked = picked + 1", (tag, chip))
        except Exception:  # noqa: BLE001 — Zählung darf nie einen Request brechen
            pass

    def onboarding_chip_stats_since(self, day: str) -> list[dict]:
        """Je Chip: wie oft angezeigt, wie oft gewählt — ab diesem Tag."""
        return [dict(r) for r in self._conn.execute(
            "SELECT chip, SUM(shown) shown, SUM(picked) picked FROM onboarding_chip_stats "
            "WHERE day >= ? GROUP BY chip ORDER BY chip", (day,)).fetchall()]

    def signup_rejections_since(self, day: str) -> dict[str, int]:
        """Abgewiesene Registrierungen ab diesem Tag (einschließlich), je Grund."""
        return {r["reason"]: r["n"] for r in self._conn.execute(
            "SELECT reason, SUM(count) n FROM signup_rejections WHERE day >= ? "
            "GROUP BY reason", (day,)).fetchall()}

    def signup_recent(self, hours: int = 24) -> dict[str, int]:
        """Neue Konten der letzten ``hours`` Stunden — angelegt und davon unbestätigt.

        Für den Herzschlag. Bewusst über ``created_at`` und nicht über die
        Tagesgrenze: Eine Welle um 23 Uhr soll am nächsten Morgen noch in
        derselben Zahl stehen und nicht auf zwei Tage zerfallen.
        """
        seit = (datetime.utcnow() - timedelta(hours=max(1, hours))).isoformat(timespec="seconds")
        row = self._conn.execute(
            "SELECT COUNT(*) n, SUM(CASE WHEN email_verified = 0 THEN 1 ELSE 0 END) offen "
            "FROM web_users WHERE created_at >= ?", (seit,)).fetchone()
        return {"created": int(row["n"] or 0), "unverified": int(row["offen"] or 0)}

    def signup_signals(self, tage: int = 30) -> dict:
        """Was bei der Registrierung ankam und was abgewiesen wurde.

        Ein Schnitt für das Admin-Panel: je Tag die angelegten Konten (davon
        bestätigt) und die Abweisungen, dazu die Summen und die Aufteilung nach
        Grund. Beide Seiten gehören in **ein** Bild — die Zahl der neuen Konten
        allein sagt nicht, ob gerade jemand anklopft und abprallt.

        Die Tagesreihe läuft in UTC (``today_utc``), weil ``created_at`` und
        ``signup_rejections.day`` so geschrieben werden.
        """
        heute = today_utc()
        seit = (heute - timedelta(days=max(1, tage) - 1)).isoformat()
        je_tag: dict[str, dict[str, int]] = {}
        for r in self._conn.execute(
                "SELECT substr(created_at, 1, 10) d, COUNT(*) n, "
                "       SUM(CASE WHEN email_verified = 1 THEN 1 ELSE 0 END) v "
                "FROM web_users WHERE created_at >= ? GROUP BY d", (seit,)).fetchall():
            je_tag.setdefault(r["d"], {})["created"] = int(r["n"] or 0)
            je_tag[r["d"]]["verified"] = int(r["v"] or 0)
        for r in self._conn.execute(
                "SELECT day d, SUM(count) n FROM signup_rejections WHERE day >= ? "
                "GROUP BY d", (seit,)).fetchall():
            je_tag.setdefault(r["d"], {})["rejected"] = int(r["n"] or 0)

        tage_liste = [(heute - timedelta(days=i)).isoformat() for i in range(max(1, tage) - 1, -1, -1)]
        series = [{"day": d,
                   "created": je_tag.get(d, {}).get("created", 0),
                   "verified": je_tag.get(d, {}).get("verified", 0),
                   "rejected": je_tag.get(d, {}).get("rejected", 0)}
                  for d in tage_liste]
        gruende = self.signup_rejections_since(seit)
        return {
            "days": max(1, tage),
            "created": sum(t["created"] for t in series),
            "verified": sum(t["verified"] for t in series),
            "rejected": sum(gruende.values()),
            "series": series,
            "reasons": [{"reason": g, "n": gruende[g]}
                        for g in sorted(gruende, key=lambda k: -gruende[k])],
        }

    def seitenaufrufe(self, tage: int = 30) -> dict:
        """Was in den letzten ``tage`` Tagen aufgerufen wurde.

        Drei Schnitte auf denselben Zeilen: der Verlauf je Tag, die
        meistgesehenen Seiten und die Aufteilung angemeldet/anonym samt
        Client. Mehr Schnitte wären am Bestand billiger als eine zweite
        Tabelle — die Zeilenzahl ist durch die Positivliste gedeckelt.
        """
        from datetime import date
        seit = (date.today() - timedelta(days=max(1, tage) - 1)).isoformat()
        # Each of these visits is one page view on the web, without an account.
        automatic = self._single_page_direct(seit)
        auto = sum(automatic.values())
        verlauf = [{"day": r["day"], "n": max(0, r["n"] - automatic.get(r["day"], 0)),
                    "sessions": max(0, r["s"] - automatic.get(r["day"], 0))}
                   for r in self._conn.execute(
                       "SELECT day, SUM(count) n, SUM(sessions) s FROM page_views "
                       "WHERE day >= ? GROUP BY day ORDER BY day", (seit,)).fetchall()]
        seiten = [{"route": r["route"], "n": r["n"], "sessions": r["s"]}
                  for r in self._conn.execute(
                      "SELECT route, SUM(count) n, SUM(sessions) s FROM page_views "
                      "WHERE day >= ? GROUP BY route ORDER BY n DESC LIMIT 12",
                      (seit,)).fetchall()]
        clients = [{"client": r["client"], "n": max(0, r["n"] - (auto if r["client"] == "web" else 0))} for r in self._conn.execute(
            "SELECT client, SUM(count) n FROM page_views WHERE day >= ? "
            "GROUP BY client ORDER BY n DESC", (seit,)).fetchall()]
        summe = self._conn.execute(
            "SELECT COALESCE(SUM(count), 0) n, COALESCE(SUM(sessions), 0) s, "
            "COALESCE(SUM(CASE WHEN logged_in = 0 THEN count ELSE 0 END), 0) anon "
            "FROM page_views WHERE day >= ?", (seit,)).fetchone()
        # Dieselbe Spanne unmittelbar davor — sonst ist jede Zahl nur ein Stand.
        vor_seit = (date.today() - timedelta(days=2 * max(1, tage) - 1)).isoformat()
        davor = self._conn.execute(
            "SELECT COALESCE(SUM(count), 0) n, COALESCE(SUM(sessions), 0) s "
            "FROM page_views WHERE day >= ? AND day < ?", (vor_seit, seit)).fetchone()
        auto_davor = sum(n for day, n in self._single_page_direct(vor_seit, seit).items() if day < seit)
        return {
            "days": tage,
            "total": max(0, summe["n"] - auto),
            "sessions": max(0, summe["s"] - auto),
            "anonymous": max(0, summe["anon"] - auto),
            "single_page_direct": auto,
            "previous_total": max(0, davor["n"] - auto_davor),
            "previous_sessions": max(0, davor["s"] - auto_davor),
            "series": verlauf,
            "pages": seiten,
            "clients": clients,
        }

    #: Die Flächen, aus denen ein gespeichertes Gespräch stammen kann.
    #: Ein unbekannter Wert wird beim Anlegen zu ``ask`` — sonst entstünde aus
    #: einem Tippfehler eine dritte Art, die keine Liste je zeigt.
    QA_GESPRAECHS_ARTEN: frozenset[str] = frozenset({"ask", "lotti"})

    #: Was der Zähler ``user_activity.feature`` kennt — und wie es auf Deutsch
    #: heißt. Die Liste steht hier, damit ein neuer Wert nicht als stille Null
    #: irgendwo auftaucht: ``tests/test_ereignisse.py`` hält sie gegen die
    #: ``record_activity``-Aufrufe im Backend.
    EREIGNISSE: tuple[tuple[str, str], ...] = (
        ("session", "Zugriffe"),
        # Seit 11/2026: höchstens eins je Minute (``app.deps._sitzung_zaehlen``)
        # — die Dauer eines Besuchs, die „Zugriffe" nicht sagen. Daneben stehen
        # Bereiche als ``area:<bereich>`` (``kern/activity_areas.py``); sie
        # sind keine Ereignisse, sondern Orte, und fehlen hier deshalb. The
        # same holds for ``mail:<anlass>`` (``kern/mail_links.py``): where an
        # account came from, shown per day in the account detail.
        ("minutes", "Minuten mit Aktivität"),
        ("ai_question", "Fragen gestellt"),
        ("ai_question_chip", "davon aus einem Vorschlag"),
        ("ai_answer_empty", "Antworten ohne Quelle"),
        ("ai_question_unclear", "Rückfragen statt Antwort"),
        ("ai_self_question", "Fragen an Ratslotse selbst (Selbstauskunft)"),
        # Schalter ``antwort-tabellen``: Wie oft schreibt das Modell eine
        # Tabelle, wenn es darf? Gezählt, wenn die fertige Antwort eine hat.
        ("ai_answer_table", "Antworten mit Tabelle"),
        ("ai_lookup", "Vor der Antwort nachgeschlagen"),
        # Schalter ``themenseiten``: Fragen an „Frag den Rat“, die direkt von
        # einer kuratierten Themenseite gestellt wurden (mit festem Aktenkontext).
        ("themenakte_question", "Fragen von einer Themenseite"),
        # Asked in the page's question block, about another subject: sent on
        # to the open question page instead of answered there.
        ("themenakte_question_other", "davon zu einem anderen Thema"),
        # Asked in the box on the page of an agenda item or a decision, and
        # whether the answer rests on a document of that very item.
        ("item_question", "Fragen von einem Punkt oder Beschluss"),
        ("item_question_own", "davon mit seinen Unterlagen belegt"),
        ("assistant_explain", "Lotti: erklärt"),
        ("assistant_deterministic", "Lotti: ohne Modell beantwortet"),
        ("assistant_open", "Lotti: Fenster geöffnet"),
        ("assistant_to_ask", "Lotti: ins Ratsarchiv gegangen"),
        # Seit 22.09.2026 geht Lotti von selbst ins Archiv, statt einen Knopf
        # „Den Rat fragen" hinzustellen. Der Zähler daneben sagt, wie oft —
        # die Differenz zu `assistant_to_ask` ist, wie oft jemand den stillen
        # Textlink „Im Ratsarchiv nachsehen" selbst gedrückt hat.
        ("assistant_to_ask_auto", "Lotti: davon von selbst"),
        ("assistant_nudge_shown", "Lotti: angeklopft"),
        ("assistant_nudge_accepted", "Lotti: Anklopfen angenommen"),
        ("assistant_nudge_dismissed", "Lotti: Anklopfen weggeklickt"),
        ("search", "Suchbegriffe eingegeben"),
        ("research", "Tiefen-Recherchen"),
        # Unter der Antwort eines langen Vorgangs (akte_suche.research_offer):
        # wie oft angeboten, wie oft angenommen — die Messung zur Idee vom
        # 03.10.2026, dass die Recherche dort mehr herausholt.
        ("research_offer_shown", "Recherche angeboten"),
        ("research_offer_taken", "davon angenommen"),
        ("analysis", "Auswertungen geöffnet"),
        ("map", "Karte geöffnet"),
        ("topic_created", "Themen angelegt"),
        # Seit 12/2026: ein Thema von einer öffentlichen Seite aus verfolgt, nur
        # mit der E-Mail-Adresse und dem Klick in der Mail (Messung
        # ``folgen-per-mail``).
        ("follow_by_mail", "davon nur mit E-Mail-Adresse"),
        # Seit 12/2026: der letzte Schritt des Assistenten und die Nachfrage
        # in der App. Bis dahin ließ sich nicht sagen, ob jemand die Frage
        # nach E-Mails abgelehnt, übersprungen oder nie gesehen hat.
        ("setup_mail_shown", "Einrichtung: nach E-Mail gefragt"),
        ("setup_mail_yes", "Einrichtung: E-Mail eingeschaltet"),
        ("setup_mail_no", "Einrichtung: ohne Meldungen weiter"),
        ("mail_ask_shown", "Nachfrage E-Mail: gezeigt"),
        ("mail_ask_yes", "Nachfrage E-Mail: eingeschaltet"),
        ("mail_ask_no", "Nachfrage E-Mail: abgelehnt"),
        ("passkey_ask_shown", "Frage nach Passkey: gezeigt"),
        ("passkey_ask_yes", "Frage nach Passkey: angelegt"),
        ("passkey_ask_no", "Frage nach Passkey: abgelehnt"),
        ("search_question_shown", "Suche: Frage-Hinweis gezeigt"),
        ("search_question_taken", "Suche: an „Frag den Rat“ übergeben"),
        ("search_hit_opened", "Suche: Treffer geöffnet"),
        ("agenda_changes_shown", "Tagesordnung: „Zuletzt geändert“ gezeigt"),
        ("agenda_change_jump", "Tagesordnung: zum geänderten Punkt gesprungen"),
        ("agenda_change_attachment", "Tagesordnung: neue Anlage geöffnet"),
        ("app_session_shown", "App: Sitzung geöffnet"),
        ("app_session_item", "App: aus der Sitzung einen Punkt geöffnet"),
        ("app_follow_shown", "App: Mitlesen geöffnet"),
        ("app_transcript_saved", "App: beim Mitlesen etwas mitgeschrieben"),
        # Seit 12/2026: Vorgeschichte, nächste Stationen, genannte Vorlagen und
        # Themenseite am Punkt (Messung ``sitzung-vorbereitung``).
        ("item_path_shown", "Punkt-Seite: Vorgeschichte oder nächste Station gezeigt"),
        ("item_path_opened", "Punkt-Seite: Station, Vorlage oder Thema daraus geöffnet"),
        # Seit 12/2026: Tagesordnung als Liste (Messung ``tagesordnung-liste``).
        ("agenda_list_shown", "Sitzung: Tagesordnung als Liste gezeigt"),
        ("agenda_list_opened", "Sitzung: Punkt aus der Liste geöffnet"),
        ("agenda_searched", "Sitzung: in der Tagesordnung gesucht"),
        # Seit 12/2026: „Heute" (Messung ``heute-neu``) — die Seite, die Zeile
        # mit neuen Treffern, und was man von dort öffnet.
        ("today_shown", "Heute: Seite gezeigt"),
        ("today_opened", "Heute: etwas geöffnet"),
        ("today_hits_shown", "Heute: neue Treffer gezeigt"),
        ("today_hits_opened", "Heute: neuen Treffer geöffnet"),
        ("today_question_asked", "Heute: Frage gestellt"),
        ("today_topic_opened", "Heute: großes Thema geöffnet"),
        # Seit 12/2026: „Steht an" auf den Themenkarten (Messung
        # ``themen-steht-an``) — gezeigt, und ein Punkt daraus geöffnet.
        ("topic_upcoming_shown", "Meine Themen: „Steht an“ gezeigt"),
        ("topic_upcoming_opened", "Meine Themen: Punkt aus „Steht an“ geöffnet"),
        # Seit 12/2026: Startfragen zu den eigenen Themen auf der leeren
        # Fragen-Seite (Messung ``themen-fragen``).
        ("topic_question_shown", "Frag den Rat: Frage zu eigenem Thema gezeigt"),
        ("topic_question_taken", "Frag den Rat: Frage zu eigenem Thema angetippt"),
        # Seit 12/2026: die Liste „Mehr dazu“ unter der Antwort (Messung
        # ``antwort-aufgeraeumt``) — gezeigt, und welcher Baustein aufging.
        ("answer_more_shown", "Frag den Rat: „Mehr dazu“ gezeigt"),
        ("answer_more_timeline", "Frag den Rat: „Verlauf“ aufgeklappt"),
        ("answer_more_parties", "Frag den Rat: „Parteien“ aufgeklappt"),
        ("answer_more_chart", "Frag den Rat: „Grafik“ aufgeklappt"),
        ("answer_more_money", "Frag den Rat: „Beträge“ aufgeklappt"),
        ("answer_more_outlook", "Frag den Rat: „Wie es weitergeht“ aufgeklappt"),
        ("answer_more_map", "Frag den Rat: „Karte“ aufgeklappt"),
        ("answer_more_speeches", "Frag den Rat: „Wortbeiträge“ aufgeklappt"),
        ("answer_more_attachments", "Frag den Rat: „Anlagen“ aufgeklappt"),
        ("answer_more_press", "Frag den Rat: „Presse“ aufgeklappt"),
        # Seit 12/2026: die neue Parteien-Seite (Messung ``parteien-seite``).
        ("faction_opened", "Parteien: Anträge einer Fraktion geöffnet"),
        ("programme_dispute_opened", "Parteien: Programmstellen geöffnet"),
        # Seit 12/2026: die neue Trends-Seite (Messung ``trends-seite``). Ein
        # eigener Zähler statt ``analysis``, der sonst die Parteien mitzählte.
        ("trends", "Trends geöffnet"),
        ("trend_topic_opened", "Trends: anderes Thema gewählt"),
        ("trend_word_counted", "Trends: anderes Wort gezählt"),
        ("trend_decision_opened", "Trends: Beschluss vom Stapel geöffnet"),
        ("trend_example_opened", "Trends: Beschluss oder Punkt aus einer Grafik geöffnet"),
        # Seit 12/2026: der Rat als Namensschilder (Messung ``personen-uebersicht``).
        ("roster", "Personen geöffnet"),
        ("roster_regrouped", "Personen: anders sortiert"),
        ("roster_topic_chosen", "Personen: Thema gewählt"),
        ("roster_person_opened", "Personen: Seite einer Person geöffnet"),
        # Seit 12/2026: die Pläne der Stadt (Messung ``plaene``).
        ("plans", "Pläne geöffnet"),
        ("plan_row_opened", "Pläne: Zeile aufgeklappt"),
        ("plan_mark_opened", "Pläne: Beschluss aus dem Zeitband geöffnet"),
        ("plan_question_taken", "Pläne: „Den Rat fragen“ angetippt"),
        ("plan_opened", "Pläne: Seite eines Plans geöffnet"),
        ("bookmark", "Lesezeichen gesetzt"),
        ("template_follow", "Vorgängen gefolgt"),
        # Seit 12/2026: der Ergebnis-Hinweis an einem gemerkten Punkt und der
        # Knopf „Bescheid“ (Messung ``bescheid``). Der Hinweis zählt auf dem
        # Server und nur beim Einschalten, auch ohne den Schalter — sonst
        # fehlte der Vergleich mit vorher.
        ("result_hint", "Ergebnis-Hinweis eingeschaltet"),
        ("bescheid_shown", "Knopf „Bescheid“ gezeigt"),
        ("bescheid_on", "Knopf „Bescheid“: Meldung eingeschaltet"),
        # Beschluss-Seite mit Reitern (Messung ``beschluss-kopf``), je Aufruf einmal.
        ("decision_page_shown", "Beschluss-Seite geöffnet"),
        ("decision_page_more", "Beschluss-Seite: weiterer Reiter oder Quelle geöffnet"),
        ("decision_page_source", "Beschluss-Seite: Quelle geöffnet"),
        # Seit 11/2026 (Tims Frage 22.11.: „die wird von keinem genutzt"). Zwei
        # Zeilen, weil die Palette zwei Eingänge hat: ⌘K bzw. der Knopf neben
        # dem Logo, und die Lupe in der Kopfzeile des Telefons — die tippt an,
        # wer schlicht suchen will (``UI_EVENTS`` im Feedback-Router).
        ("command_palette_desktop", "Befehlspalette geöffnet (⌘K oder Knopf)"),
        ("command_palette_mobile", "Befehlspalette geöffnet (Lupe am Telefon)"),
    )

    def lotti_auswertung(self, tage: int = 30, council_db: str | None = None) -> dict:
        """Wird Lotti angenommen — und wofür?

        **Die eine Frage, die der Reiter beantworten soll** (Tim, 21.09.2026):
        „ob das Feature angenommen wird und welche Fragen gestellt werden".
        Dafür braucht es einen Trichter, keine Einzelzahlen: Wie viele aktive
        Konten öffnen das Fenster, wie viele davon fragen, und wie viele
        speichern ihre Gespräche.

        **Die Fragen kommen nur aus gespeicherten Gesprächen**, also von den
        Konten mit Einwilligung — ein Ausschnitt, und der Reiter sagt das
        auch. Das anonyme Fragenprotokoll aus dem Plan hat Tim am 21.09.2026
        gestrichen: „lass das anonyme Fragenprotokoll weg".
        """
        from datetime import date
        seit = (date.today() - timedelta(days=max(1, tage) - 1)).isoformat()

        def zahl(feature: str) -> tuple[int, int]:
            r = self._conn.execute(
                "SELECT COALESCE(SUM(count), 0) n, COUNT(DISTINCT owner_id) k "
                "FROM user_activity WHERE day >= ? AND feature = ?",
                (seit, feature)).fetchone()
            return (r["n"] or 0, r["k"] or 0)

        aktiv = zahl("session")[1]
        geoeffnet = zahl("assistant_open")
        mit_modell = zahl("assistant_explain")
        ohne_modell = zahl("assistant_deterministic")
        weitergereicht = zahl("assistant_to_ask")
        von_selbst = zahl("assistant_to_ask_auto")
        gefragt_konten = self._conn.execute(
            "SELECT COUNT(DISTINCT owner_id) k FROM user_activity WHERE day >= ? "
            "AND feature IN ('assistant_explain', 'assistant_deterministic')",
            (seit,)).fetchone()["k"] or 0
        speichernd = self._conn.execute(
            "SELECT COUNT(DISTINCT user_id) k FROM qa_conversations "
            "WHERE kind = 'lotti' AND updated >= ?", (seit,)).fetchone()["k"] or 0

        verlauf = [dict(r) for r in self._conn.execute(
            "SELECT day, client, SUM(count) n FROM user_activity WHERE day >= ? "
            "AND feature IN ('assistant_explain', 'assistant_deterministic') "
            "GROUP BY day, client ORDER BY day", (seit,)).fetchall()]

        # Wo und wonach gefragt wurde — aus den gespeicherten Lotti-Turns.
        seiten: dict[str, int] = {}
        elemente: dict[str, int] = {}
        fragen: dict[str, dict] = {}
        for r in self._conn.execute(
                "SELECT t.question, t.sources FROM qa_conversation_turns t "
                "JOIN qa_conversations g ON g.id = t.conversation_id "
                "WHERE g.kind = 'lotti' AND t.created >= ? ORDER BY t.id DESC LIMIT 2000",
                (seit,)).fetchall():
            try:
                quelle = json.loads(r["sources"] or "{}")
            except (ValueError, TypeError):
                quelle = {}
            route = quelle.get("route")
            if route:
                seiten[route] = seiten.get(route, 0) + 1
            key = quelle.get("element_key")
            if key:
                elemente[key] = elemente.get(key, 0) + 1
            frage = " ".join((r["question"] or "").split())
            if frage:
                schluessel = frage.lower()
                eintrag = fragen.setdefault(schluessel, {"question": frage, "n": 0})
                eintrag["n"] += 1

        def oben(d: dict[str, int], n: int) -> list[dict]:
            return [{"key": k, "n": v} for k, v in
                    sorted(d.items(), key=lambda p: -p[1])[:n]]

        daumen = {"up": 0, "down": 0, "reasons": []}
        if council_db:
            try:
                import sqlite3
                conn = sqlite3.connect(f"file:{council_db}?mode=ro", uri=True, timeout=5)
                conn.row_factory = sqlite3.Row
                for r in conn.execute(
                        "SELECT rating, COUNT(*) n FROM council_qa_feedback "
                        "WHERE source = 'lotti' AND created >= ? GROUP BY rating", (seit,)):
                    daumen[r["rating"]] = r["n"]
                daumen["reasons"] = [r["reason"] for r in conn.execute(
                    "SELECT reason FROM council_qa_feedback WHERE source = 'lotti' "
                    "AND reason IS NOT NULL AND reason != '' AND created >= ? "
                    "ORDER BY id DESC LIMIT 20", (seit,))]
                conn.close()
            except Exception:  # noqa: BLE001 — der Daumen ist Zusatz, nie Blocker
                pass

        return {
            "days": max(1, tage),
            "funnel": {
                "active": aktiv,
                "opened": geoeffnet[1],
                "asked": gefragt_konten,
                "saving": speichernd,
            },
            "calls": {
                "with_model": mit_modell[0],
                "without_model": ohne_modell[0],
                "handed_over": weitergereicht[0],
                # Davon ohne Zutun der Person (seit 22.09.2026 der
                # Normalfall); die Differenz ist der stille Textlink
                # „Im Ratsarchiv nachsehen" unter einer Erklärung.
                "handed_over_auto": von_selbst[0],
                "opened": geoeffnet[0],
            },
            "timeline": verlauf,
            "pages": oben(seiten, 15),
            "elements": oben(elemente, 15),
            "questions": sorted(fragen.values(), key=lambda f: -f["n"])[:50],
            "feedback": daumen,
            # Lottis Selbstprüfung (council/self_check.py): eine stille
            # Stichprobe — wie oft beanstandet, je Seite und Grund.
            "self_check": self.selbstpruefung_auswertung(seit),
            # Der Anstupser ist noch nicht gebaut; die drei Zahlen stehen
            # deshalb auf 0 und die Oberfläche sagt das. Sie hier schon zu
            # lesen kostet nichts und erspart später eine Vertragsänderung.
            "nudge": {
                "shown": zahl("assistant_nudge_shown")[0],
                "accepted": zahl("assistant_nudge_accepted")[0],
                "dismissed": zahl("assistant_nudge_dismissed")[0],
            },
        }

    def ereignisse(self, tage: int = 30) -> dict:
        """Was in den letzten ``tage`` Tagen wie oft passiert ist.

        Der Zweck sind die beiden Anteile darunter: Wie viele Fragen kommen aus
        einem Vorschlags-Chip statt aus dem Eingabefeld, und wie viele
        Antworten nennen keine einzige Quelle. Beides ließ sich vorher nur
        schätzen — die Chip-Frage gar nicht, die Sackgassen nur an den
        gespeicherten Gesprächen, also an rund drei Vierteln.
        """
        from datetime import date
        seit = (date.today() - timedelta(days=max(1, tage) - 1)).isoformat()
        roh = {r["feature"]: (r["n"], r["k"]) for r in self._conn.execute(
            "SELECT feature, SUM(count) n, COUNT(DISTINCT owner_id) k FROM user_activity "
            "WHERE day >= ? GROUP BY feature", (seit,)).fetchall()}
        vor_seit = (date.today() - timedelta(days=2 * max(1, tage) - 1)).isoformat()
        davor = {r["feature"]: r["n"] for r in self._conn.execute(
            "SELECT feature, SUM(count) n FROM user_activity "
            "WHERE day >= ? AND day < ? GROUP BY feature", (vor_seit, seit)).fetchall()}
        zeilen = [{"key": key, "label": label,
                   "n": roh.get(key, (0, 0))[0], "users": roh.get(key, (0, 0))[1],
                   "previous": davor.get(key, 0)}
                  for key, label in self.EREIGNISSE]

        def anteil(quelle: dict, zaehler: str, nenner: str) -> float | None:
            o = quelle.get(zaehler, (0, 0)); u = quelle.get(nenner, (0, 0))
            oben = o[0] if isinstance(o, tuple) else o
            unten = u[0] if isinstance(u, tuple) else u
            return round(oben / unten, 3) if unten else None

        return {
            "days": tage,
            "events": zeilen,
            "chip_share": anteil(roh, "ai_question_chip", "ai_question"),
            "empty_share": anteil(roh, "ai_answer_empty", "ai_question"),
            "previous_chip_share": anteil(davor, "ai_question_chip", "ai_question"),
            "previous_empty_share": anteil(davor, "ai_answer_empty", "ai_question"),
        }

    # ---- Wirkung: bringt ein Feature, wofür es gebaut wurde? (kern/wirkung.py)

    #: Ratsmeldungen im Mail-Protokoll — das, was eine Zusage zur E-Mail
    #: auslöst. Nicht dabei: Ankündigungen (n7), Einladungen, Konto-Mails.
    _RATSMELDUNGEN = ("n1_tagesordnung", "n1_aenderung", "n2_thema", "n3_result",
                      "n4_vorgang", "n5_vorabend", "n6_woche", "n9_session_report", "bundel")

    def _ereignis_konten(self, feature: str, von: str, bis: str | None,
                         raus: set[int]) -> tuple[int, int]:
        """(Anzahl, Konten) eines Ereignisses von ``von`` bis vor ``bis``,
        ohne die ausgeschlossenen Konten."""
        sql = ("SELECT owner_id, SUM(count) n FROM user_activity "
               "WHERE feature = ? AND day >= ?")
        params: list = [feature, von]
        if bis:
            sql += " AND day < ?"
            params.append(bis)
        zeilen = [r for r in self._conn.execute(sql + " GROUP BY owner_id", params)
                  if r["owner_id"] not in raus]
        return sum(r["n"] or 0 for r in zeilen), len(zeilen)

    def stumme_konten(self, ausschluss_domains: Iterable[str] = ()) -> tuple[int, int]:
        """(stumm, mit Anlass): aktive Konten mit Thema oder Abo, und wie viele
        davon keinen Zustellweg haben — also nie eine Meldung bekommen.

        Der Herzschlag schreibt beide Zahlen täglich in ``job_runs``; daraus
        kommt der Vergleichswert in der Wirkungsmessung (``zustellweg-frage``).
        """
        raus = self._stats_ausschluss(ausschluss_domains)
        zeilen = [r for r in self._conn.execute(
            "SELECT u.id, u.delivery_channel FROM web_users u WHERE u.status = 'active' "
            "AND (EXISTS (SELECT 1 FROM topics t WHERE t.owner_id = u.id) "
            "  OR EXISTS (SELECT 1 FROM committee_subscriptions s WHERE s.owner_id = u.id))")
            if r["id"] not in raus]
        return sum(1 for r in zeilen if r["delivery_channel"] == "off"), len(zeilen)

    def _herzschlag_wert(self, schluessel: str, am: date) -> float | None:
        """Eine Kennzahl, wie sie der Herzschlag an einem Tag festgehalten hat
        (sein jüngster erfolgreicher Lauf bis zu diesem Tag, höchstens drei
        Tage davor). ``None``, wenn es sie damals noch nicht gab."""
        row = self._conn.execute(
            "SELECT stats FROM job_runs WHERE job = 'check_herzschlag' AND status = 'ok' "
            "AND started_at >= ? AND started_at < ? ORDER BY started_at DESC LIMIT 1",
            ((am - timedelta(days=3)).isoformat(), (am + timedelta(days=1)).isoformat()),
        ).fetchone()
        if not row:
            return None
        try:
            wert = json.loads(row["stats"] or "{}").get(schluessel)
        except (ValueError, TypeError):
            return None
        return float(wert) if isinstance(wert, (int, float)) else None

    def _ergebnis_stumme_konten(self, tage: int, raus: set[int], heute: date,
                                ausschluss_domains: Iterable[str]) -> list[dict]:
        """Die Wirkung der Frage nach E-Mail-Meldungen, in drei Zahlen:
        wie viele Konten mit Themen oder Abos stumm sind (Bestand), wie viele
        NEUE Browser-Konten Meldungen bekommen (Kohorte gegen die Spanne davor),
        und ob bei denen, die Ja gesagt haben, etwas ankommt."""
        stumm, mit_anlass = self.stumme_konten(ausschluss_domains)
        damals = heute - timedelta(days=tage)
        stumm_vorher = self._herzschlag_wert("stumme_konten", damals)
        anlass_vorher = self._herzschlag_wert("konten_mit_anlass", damals)
        anteil_vorher = (stumm_vorher / anlass_vorher
                         if stumm_vorher is not None and anlass_vorher else None)

        seit = (heute - timedelta(days=tage - 1)).isoformat()
        vor_seit = (heute - timedelta(days=2 * tage - 1)).isoformat()
        neue = [r for r in self._conn.execute(
            "SELECT u.id, u.delivery_channel, substr(u.created_at, 1, 10) tag FROM web_users u "
            "WHERE u.status = 'active' AND u.signup_client = 'web' AND u.created_at >= ? "
            "AND (EXISTS (SELECT 1 FROM topics t WHERE t.owner_id = u.id) "
            "  OR EXISTS (SELECT 1 FROM committee_subscriptions s WHERE s.owner_id = u.id))",
            (vor_seit,)) if r["id"] not in raus]
        jetzt = [r for r in neue if r["tag"] >= seit]
        davor = [r for r in neue if r["tag"] < seit]
        mit_jetzt = sum(1 for r in jetzt if r["delivery_channel"] != "off")
        mit_davor = sum(1 for r in davor if r["delivery_channel"] != "off")

        zusagen: dict[int, str] = {}
        for r in self._conn.execute(
                "SELECT owner_id, MIN(day) tag FROM user_activity WHERE day >= ? "
                "AND feature IN ('setup_mail_yes', 'mail_ask_yes') GROUP BY owner_id", (seit,)):
            if r["owner_id"] not in raus:
                zusagen[r["owner_id"]] = r["tag"]
        anlaesse = ",".join("?" * len(self._RATSMELDUNGEN))
        erreicht = wieder = 0
        for owner, tag in zusagen.items():
            naechster = (date.fromisoformat(tag) + timedelta(days=1)).isoformat()
            if self._conn.execute(
                    f"SELECT 1 FROM email_log WHERE owner_id = ? AND ok = 1 AND sent_at >= ? "
                    f"AND anlass IN ({anlaesse}) LIMIT 1",
                    (owner, tag, *self._RATSMELDUNGEN)).fetchone():
                erreicht += 1
            if self._conn.execute(
                    "SELECT 1 FROM user_activity WHERE owner_id = ? AND feature = 'session' "
                    "AND day >= ? LIMIT 1", (owner, naechster)).fetchone():
                wieder += 1

        def anteil(n: int, von: int) -> float | None:
            return round(n / von, 3) if von else None

        return [
            {"key": "stumm", "label": "Stumme Konten",
             "hint": "Konten mit Themen oder Abos, die keine Meldung bekommen — heute.",
             "value": anteil(stumm, mit_anlass), "previous": anteil_vorher,
             "base": [stumm, mit_anlass], "is_share": True, "lower_is_better": True},
            {"key": "neue_mit_meldungen", "label": "Neue Konten mit Meldungen",
             "hint": f"Browser-Konten der letzten {tage} Tage mit Themen oder Abos.",
             "value": anteil(mit_jetzt, len(jetzt)),
             # Zwei, drei Konten davor sind kein Vergleich, sondern Rauschen.
             "previous": anteil(mit_davor, len(davor)) if len(davor) >= 5 else None,
             "base": [mit_jetzt, len(jetzt)], "is_share": True, "lower_is_better": False},
            {"key": "zusagen_erreicht", "label": "Zusagen mit Ratsmeldung",
             "hint": "Wer Ja gesagt hat und seitdem mindestens eine Meldung bekam.",
             "value": anteil(erreicht, len(zusagen)), "previous": None,
             "base": [erreicht, len(zusagen)], "is_share": True, "lower_is_better": False},
            {"key": "zusagen_wieder", "label": "Zusagen, später wieder da",
             "hint": "An einem späteren Tag angemeldet — ein Zusammentreffen, kein Beleg für die Mail.",
             "value": anteil(wieder, len(zusagen)), "previous": None,
             "base": [wieder, len(zusagen)], "is_share": True, "lower_is_better": False},
        ]

    def _ergebnis_personenseiten_texte(self, tage: int, raus: set[int], heute: date,
                                       ausschluss_domains: Iterable[str]) -> list[dict]:
        """How many people wrote something for their own page, and how many of
        them left a way to reach them."""
        seit = (heute - timedelta(days=tage)).isoformat()
        rows = self._conn.execute(
            "SELECT contacts, created_at FROM person_statements").fetchall()
        mit_kontakt = sum(1 for r in rows if r["contacts"] not in ("", "[]"))
        return [
            {"key": "eigene_texte", "label": "Seiten mit eigenen Angaben",
             "hint": "Personen, die einen Text oder Kontaktwege geschickt haben — heute.",
             "value": len(rows),
             "previous": sum(1 for r in rows if r["created_at"] < seit),
             "base": None, "is_share": False, "lower_is_better": False},
            {"key": "eigene_kontakte", "label": "Davon mit Kontaktweg",
             "hint": "E-Mail, Telefon oder Website.",
             "value": (mit_kontakt / len(rows)) if rows else None, "previous": None,
             "base": [mit_kontakt, len(rows)], "is_share": True, "lower_is_better": False},
        ]

    def _ergebnis_gaeste_zweite_seite(self, tage: int, raus: set[int], heute: date,
                                      ausschluss_domains: Iterable[str]) -> list[dict]:
        """Visits without an account that came from somewhere (search, link,
        mail): how many went on to a second page, and how many searches ended
        on a decision. The counters hold no account, so nothing is excluded."""
        from kern.traffic import SEARCH_SOURCES

        seit = (heute - timedelta(days=tage - 1)).isoformat()
        vor_seit = (heute - timedelta(days=2 * tage - 1)).isoformat()

        def tiefe(von: str, bis: str) -> tuple[int, int]:
            r = self._conn.execute(
                "SELECT COALESCE(SUM(continued), 0), COALESCE(SUM(visits), 0) FROM visit_depth "
                "WHERE entry = 'other' AND logged_in = 0 AND day >= ? AND day < ?", (von, bis)).fetchone()
            return int(r[0]), int(r[1])

        def suche(von: str, bis: str) -> int:
            quellen = sorted(SEARCH_SOURCES)
            return int(self._conn.execute(
                f"SELECT COALESCE(SUM(count), 0) FROM visit_sources WHERE route = '/council/decision' "
                f"AND source IN ({','.join('?' * len(quellen))}) AND day >= ? AND day < ?",
                (*quellen, von, bis)).fetchone()[0])

        ende = (heute + timedelta(days=1)).isoformat()
        weiter, besuche = tiefe(seit, ende)
        weiter_vor, besuche_vor = tiefe(vor_seit, seit)
        return [
            {"key": "gaeste_zweite_seite", "label": "Gäste mit einer zweiten Seite",
             "hint": "Besuche ohne Konto, die über Suche, Link oder Mail kamen und danach eine weitere "
                     "Seite öffneten. Gezählt seit dem 19.12.2026.",
             "value": weiter / besuche if besuche else None,
             "previous": weiter_vor / besuche_vor if besuche_vor else None,
             "base": [weiter, besuche], "is_share": True, "lower_is_better": False},
            {"key": "suche_auf_beschluss", "label": "Von der Suche auf einen Beschluss",
             "hint": "Besuche aus einer Suchmaschine, die auf einer Beschluss-Seite begannen.",
             "value": suche(seit, ende), "previous": suche(vor_seit, seit),
             "base": None, "is_share": False, "lower_is_better": False},
        ]

    def _ergebnis_folgen_per_mail(self, tage: int, raus: set[int], heute: date,
                                  ausschluss_domains: Iterable[str]) -> list[dict]:
        """Following with nothing but an address (``routers/follow.py``): mails
        asked for, how many were confirmed, and who still gets mail without a
        sign-in. The log holds no address, so test requests stay in the first."""
        del ausschluss_domains
        seit = (heute - timedelta(days=tage - 1)).isoformat()
        vor_seit = (heute - timedelta(days=2 * tage - 1)).isoformat()

        def gefragt(von: str, bis: str) -> int:
            return int(self._conn.execute(
                "SELECT COUNT(*) FROM email_log WHERE anlass = 'follow_confirm' AND ok = 1 "
                "AND sent_at >= ? AND sent_at < ?", (von, bis)).fetchone()[0])

        bestaetigt, konten = self._ereignis_konten("follow_by_mail", seit, None, raus)
        bestaetigt_vor, _ = self._ereignis_konten("follow_by_mail", vor_seit, seit, raus)
        mails = gefragt(seit, (heute + timedelta(days=1)).isoformat())
        mails_vor = gefragt(vor_seit, seit)
        nur_mail = [r["id"] for r in self._conn.execute(
            "SELECT id FROM web_users u WHERE status = 'active' AND delivery_channel != 'off' "
            "AND COALESCE(password_set, 1) = 0 AND apple_sub IS NULL "
            "AND NOT EXISTS (SELECT 1 FROM web_passkeys WHERE owner_id = u.id) "
            "AND EXISTS (SELECT 1 FROM topics WHERE owner_id = u.id)") if r["id"] not in raus]
        return [
            {"key": "folgen_bestaetigt", "label": "Themen per E-Mail-Adresse verfolgt",
             "hint": f"Nach dem Klick in der Mail, von {konten} Konten. Wer alles abbestellt, "
                     "wird gelöscht und fällt heraus.",
             "value": bestaetigt, "previous": bestaetigt_vor,
             "base": None, "is_share": False, "lower_is_better": False},
            {"key": "folgen_quote", "label": "Bestätigt von den verschickten Mails",
             "hint": "Der Rest hat nicht geklickt, sich vertippt oder war nicht gemeint.",
             "value": bestaetigt / mails if mails else None,
             "previous": bestaetigt_vor / mails_vor if mails_vor else None,
             "base": [bestaetigt, mails], "is_share": True, "lower_is_better": False},
            {"key": "folgen_nur_mail", "label": "Bekommen Mails ohne Anmeldung",
             "hint": "Aktive Konten ohne Passwort, Apple-ID und Passkey, die ein Thema verfolgen. Stand jetzt.",
             "value": len(nur_mail), "previous": None,
             "base": None, "is_share": False, "lower_is_better": False},
        ]

    # ---- Eigene Angaben auf der Personen-Seite --------------------------------

    def person_statements(self) -> dict[str, dict]:
        """Every person's own words, by the slug they were saved under. A
        handful of rows — the router folds the slug (name variants)."""
        return {r["slug"]: {"text": r["text"], "contacts": json.loads(r["contacts"]),
                            "updated_at": r["updated_at"]}
                for r in self._conn.execute(
                    "SELECT slug, text, contacts, updated_at FROM person_statements")}

    def save_person_statement(self, slug: str, name: str, text: str,
                              contacts: list[dict[str, str]]) -> None:
        now = datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO person_statements (slug, name, text, contacts, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(slug) DO UPDATE SET name = excluded.name, "
                "text = excluded.text, contacts = excluded.contacts, updated_at = excluded.updated_at",
                (slug, name, text, json.dumps(contacts, ensure_ascii=False), now, now))

    def delete_person_statement(self, slug: str) -> bool:
        with self._conn:
            return self._conn.execute(
                "DELETE FROM person_statements WHERE slug = ?", (slug,)).rowcount > 0

    def _wirkung_seiten(self, routen: tuple[str, ...], seit: str, vor_seit: str) -> list[dict]:
        """Aufrufe einer Seite ohne und mit Konto (``page_views``), je gegen die
        Spanne davor. Anonym und aggregiert wie die Tabelle selbst."""
        out: list[dict] = []
        def summe(route: str, von: str, bis: str | None, angemeldet: int) -> int:
            sql = ("SELECT COALESCE(SUM(count), 0) FROM page_views "
                   "WHERE route = ? AND logged_in = ? AND day >= ?")
            params: list = [route, angemeldet, von]
            if bis:
                sql += " AND day < ?"
                params.append(bis)
            return int(self._conn.execute(sql, params).fetchone()[0] or 0)

        for route in routen:
            # Bei mehreren Seiten sagt der Name, welche gemeint ist — sonst
            # standen zwei Karten „Aufrufe ohne Konto“ nebeneinander.
            wo = f" · {route}" if len(routen) > 1 else ""
            for angemeldet, label in ((0, "ohne Konto"), (1, "mit Konto")):
                out.append({
                    "key": f"seite:{route}:{angemeldet}", "label": f"Aufrufe {label}{wo}",
                    "hint": f"Seitenaufrufe von {route} (gemeldet aus dem Browser).",
                    "value": summe(route, seit, None, angemeldet),
                    "previous": summe(route, vor_seit, seit, angemeldet),
                    "base": None, "is_share": False, "lower_is_better": False})
        return out

    def _wirkung_crawler(self, seiten: tuple[str, ...], seit: str, vor_seit: str,
                         tage: int) -> list[dict]:
        """Abrufe einer Seitenart durch Crawler und Feedreader (``bot_hits``):
        die Menge gegen die Spanne davor und an wie vielen Tagen überhaupt —
        regelmäßige Abrufe sind das Zeichen eines Abos oder eines Index."""
        from kern.traffic import BOT_CATEGORIES, BOT_PAGES

        out: list[dict] = []
        for seite in seiten:
            jetzt = self._conn.execute(
                "SELECT bot, SUM(count) n, COUNT(DISTINCT day) t FROM bot_hits "
                "WHERE page = ? AND day >= ? GROUP BY bot ORDER BY n DESC", (seite, seit)).fetchall()
            davor = self._conn.execute(
                "SELECT COALESCE(SUM(count), 0) FROM bot_hits WHERE page = ? AND day >= ? AND day < ?",
                (seite, vor_seit, seit)).fetchone()[0] or 0
            tage_mit = self._conn.execute(
                "SELECT COUNT(DISTINCT day) FROM bot_hits WHERE page = ? AND day >= ?",
                (seite, seit)).fetchone()[0] or 0
            wer = ", ".join(f"{BOT_CATEGORIES.get(r['bot'], (r['bot'], ''))[0]} {r['n']}"
                            for r in jetzt[:3])
            name = BOT_PAGES.get(seite, seite)
            out.append({
                "key": f"crawler:{seite}", "label": f"Maschinelle Abrufe: {name}",
                "hint": f"Am meisten: {wer}." if wer else "Noch kein Abruf gezählt.",
                "value": sum(int(r["n"] or 0) for r in jetzt), "previous": int(davor),
                "base": None, "is_share": False, "lower_is_better": False})
            out.append({
                "key": f"crawler-tage:{seite}", "label": f"Tage mit Abruf: {name}",
                "hint": f"An wie vielen der letzten {tage} Tage abgerufen wurde.",
                "value": round(tage_mit / tage, 3) if tage else None, "previous": None,
                "base": [int(tage_mit), int(tage)], "is_share": True, "lower_is_better": False})
        return out

    def _mail_oeffnungen(self, anlaesse: tuple[str, ...], key: str, name: str,
                         tage: int, raus: set[int], heute: date) -> list[dict]:
        """Do readers come back from these kinds of mail more often than in the
        previous window? Two readings: accounts reached → accounts that used a
        link, and anonymous returns per mail sent."""
        seit = (heute - timedelta(days=tage - 1)).isoformat()
        vor_seit = (heute - timedelta(days=2 * tage - 1)).isoformat()
        platz = ",".join("?" * len(anlaesse))

        def anteil(n: int, von: int) -> float | None:
            return round(n / von, 3) if von else None

        def spanne(von: str, bis: str | None) -> tuple[int, int, int, int]:
            # (accounts_clicked, accounts_reached, anonymous_returns, mails_sent)
            zeit: list[str] = [von, *([bis] if bis else [])]
            bis_sent = " AND substr(sent_at, 1, 10) < ?" if bis else ""
            bis_day = " AND day < ?" if bis else ""
            erreicht = {
                int(r["owner_id"]) for r in self._conn.execute(
                    f"SELECT DISTINCT owner_id FROM email_log WHERE anlass IN ({platz}) "
                    f"AND ok = 1 AND owner_id IS NOT NULL AND substr(sent_at, 1, 10) >= ?{bis_sent}",
                    [*anlaesse, *zeit])
                if int(r["owner_id"]) not in raus
            }
            klick_konten = {
                int(r["owner_id"]) for r in self._conn.execute(
                    f"SELECT DISTINCT owner_id FROM user_activity WHERE feature IN ({platz}) "
                    f"AND day >= ?{bis_day}", [*(f"mail:{a}" for a in anlaesse), *zeit])
                if int(r["owner_id"]) in erreicht
            }
            mails = int(self._conn.execute(
                f"SELECT COUNT(*) FROM email_log WHERE anlass IN ({platz}) AND ok = 1 "
                f"AND substr(sent_at, 1, 10) >= ?{bis_sent}", [*anlaesse, *zeit]).fetchone()[0] or 0)
            klicks = int(self._conn.execute(
                f"SELECT COALESCE(SUM(count), 0) FROM mail_returns WHERE anlass IN ({platz}) "
                f"AND day >= ?{bis_day}", [*anlaesse, *zeit]).fetchone()[0] or 0)
            return len(klick_konten), len(erreicht), klicks, mails

        kl_j, err_j, ret_j, mail_j = spanne(seit, None)
        kl_v, err_v, ret_v, mail_v = spanne(vor_seit, seit)

        return [
            {"key": f"{key}_konten_klick", "label": f"Konten mit Öffnung aus {name}",
             "hint": "Anteil der erreichten Konten, die über den Mail-Link zurückkamen.",
             "value": anteil(kl_j, err_j),
             "previous": anteil(kl_v, err_v) if err_v >= 5 else None,
             "base": [kl_j, err_j], "is_share": True, "lower_is_better": False},
            {"key": f"{key}_klicks_je_mail", "label": f"Aufrufe je Mail: {name}",
             "hint": "Anonyme Rückkehrer (?von=…) je verschickter Mail.",
             "value": anteil(ret_j, mail_j),
             "previous": anteil(ret_v, mail_v) if mail_v >= 5 else None,
             "base": [ret_j, mail_j], "is_share": False, "lower_is_better": False},
        ]

    def _ergebnis_sitzungsbericht(self, tage: int, raus: set[int], heute: date,
                                  ausschluss_domains: Iterable[str]) -> list[dict]:
        """Der Bericht nach der Ratssitzung in vier Zahlen: wie viele Mails
        hinausgingen, wie viele Aufrufe über ihre Links zurückkamen
        (``mail_returns`` zählt anonym, also ohne Abzug der Betreiberkonten),
        wie viele davon getrennt auf den Link zum Abschalten gingen, und wie
        viele Konten den Bericht abgeschaltet haben."""
        import json as _json

        anlass = "n9_session_report"
        seit = (heute - timedelta(days=tage - 1)).isoformat()
        vor_seit = (heute - timedelta(days=2 * tage - 1)).isoformat()

        def mails(von: str, bis: str | None) -> int:
            rows = self._conn.execute(
                "SELECT owner_id FROM email_log WHERE anlass = ? AND ok = 1 AND sent_at >= ?"
                + (" AND sent_at < ?" if bis else ""), (anlass, von, *([bis] if bis else []))).fetchall()
            return sum(1 for r in rows if r["owner_id"] not in raus)

        def zurueck(von: str, bis: str | None, link: str = anlass) -> int:
            return int(self._conn.execute(
                "SELECT COALESCE(SUM(count), 0) FROM mail_returns WHERE anlass = ? AND day >= ?"
                + (" AND day < ?" if bis else ""), (link, von, *([bis] if bis else []))).fetchone()[0] or 0)

        def abgeschaltet() -> int:
            """Accounts whose own setting says no — the default is on."""
            anzahl = 0
            for r in self._conn.execute("SELECT id, notify_prefs FROM web_users "
                                        "WHERE status = 'active' AND notify_prefs IS NOT NULL").fetchall():
                try:
                    prefs = _json.loads(r["notify_prefs"] or "{}")
                except ValueError:
                    continue
                if r["id"] not in raus and isinstance(prefs, dict) and prefs.get(anlass) is False:
                    anzahl += 1
            return anzahl

        verschickt, davor = mails(seit, None), mails(vor_seit, seit)
        aufrufe, aufrufe_davor = zurueck(seit, None), zurueck(vor_seit, seit)
        return [
            {"key": "bericht_mails", "label": "Berichte per Mail",
             "hint": f"In den letzten {tage} Tagen verschickt, ohne Betreiberkonten.",
             "value": verschickt, "previous": davor, "base": None,
             "is_share": False, "lower_is_better": False},
            {"key": "bericht_rueckkehr", "label": "Aufrufe über die Mail je Bericht",
             "hint": ("Aufrufe über einen Link der Mail, geteilt durch die verschickten Mails; "
                      "der Link zum Abschalten zählt nicht mit."),
             "value": round(aufrufe / verschickt, 3) if verschickt else None,
             "previous": round(aufrufe_davor / davor, 3) if davor else None,
             # A ratio, not a share: one mail can bring several visits.
             "base": [aufrufe, verschickt], "is_share": False, "lower_is_better": False},
            {"key": "bericht_abschalt_link", "label": "Klicks auf den Link zum Abschalten",
             "hint": "Anonyme Summe. Der Link steht nur in der ersten Berichtsmail eines Kontos.",
             "value": zurueck(seit, None, anlass + "_off"),
             "previous": zurueck(vor_seit, seit, anlass + "_off"),
             "base": None, "is_share": False, "lower_is_better": True},
            {"key": "bericht_abgeschaltet", "label": "Konten, die den Bericht abgeschaltet haben",
             "hint": "Heutiger Stand der Einstellungen, ohne Betreiberkonten.",
             "value": abgeschaltet(), "previous": None,
             "base": None, "is_share": False, "lower_is_better": True},
        ]

    def _ergebnis_themenseiten(self, tage: int, raus: set[int], heute: date,
                               ausschluss_domains: Iterable[str]) -> list[dict]:
        """The curated topic pages in three numbers (``topic_page_visits``,
        only without an account): visits from outside, how many of them came
        from a search engine or an AI service, and how many went on to a
        second page."""
        del raus, ausschluss_domains
        from kern.traffic import AI_SOURCES, SEARCH_SOURCES
        seit = (heute - timedelta(days=tage - 1)).isoformat()
        vor_seit = (heute - timedelta(days=2 * tage - 1)).isoformat()
        gesucht = SEARCH_SOURCES | AI_SOURCES
        ph = ",".join("?" * len(gesucht))

        def zahlen(von: str, bis: str | None) -> tuple[int, int, int]:
            r = self._conn.execute(
                f"SELECT COALESCE(SUM(views), 0), "
                f"COALESCE(SUM(CASE WHEN source IN ({ph}) THEN views ELSE 0 END), 0), "
                f"COALESCE(SUM(continued), 0) FROM topic_page_visits "
                f"WHERE curated = 1 AND source != 'internal' AND day >= ?" + (" AND day < ?" if bis else ""),
                (*sorted(gesucht), von, *([bis] if bis else []))).fetchone()
            return int(r[0]), int(r[1]), int(r[2])

        (besuche, suche, weiter), (davor, suche_davor, weiter_davor) = zahlen(seit, None), zahlen(vor_seit, seit)
        return [
            {"key": "themenseiten_besuche", "label": "Besuche von außen, ohne Konto",
             "hint": f"Kuratierte Themenseiten als Einstieg, in den letzten {tage} Tagen.",
             "value": besuche, "previous": davor, "base": None,
             "is_share": False, "lower_is_better": False},
            {"key": "themenseiten_suche", "label": "Davon über Suchmaschine oder KI-Dienst",
             "hint": "Google, Bing, ChatGPT und andere, nach dem Verweis des Browsers.",
             "value": suche, "previous": suche_davor, "base": None,
             "is_share": False, "lower_is_better": False},
            {"key": "themenseiten_weiter", "label": "Besuche mit zweiter Seite",
             "hint": "Anteil der Besuche von außen, die auf Ratslotse weitergelesen haben.",
             "value": round(weiter / besuche, 3) if besuche else None,
             "previous": round(weiter_davor / davor, 3) if davor else None,
             "base": [weiter, besuche], "is_share": True, "lower_is_better": False},
        ]

    def _ergebnis_live_faktencheck(self, tage: int, raus: set[int], heute: date,
                                   ausschluss_domains: Iterable[str]) -> list[dict]:
        """Count checked live claims, differs, reviews and false alarms from
        ``council.sqlite::council_live_claims`` (``kern/wirkung.py::live-faktencheck``)."""
        del raus, ausschluss_domains
        seit = (heute - timedelta(days=tage - 1)).isoformat()
        vor_seit = (heute - timedelta(days=2 * tage - 1)).isoformat()

        env_db = (os.environ.get("COUNCIL_DB") or "").strip()
        council_path = Path(env_db) if env_db else (self.path.parent / "council.sqlite")

        def _counts(conn: sqlite3.Connection, von: str, bis: str | None) -> tuple[int, int, int, int, int, int]:
            params: list[str] = [von, *([bis] if bis else [])]
            bis_sql = " AND substr(created_at, 1, 10) < ?" if bis else ""
            row = conn.execute(
                "SELECT "
                "  COUNT(*) AS total, "
                "  COALESCE(SUM(CASE WHEN verdict = 'differs' THEN 1 ELSE 0 END), 0) AS differs, "
                "  COALESCE(SUM(CASE WHEN review IS NOT NULL THEN 1 ELSE 0 END), 0) AS reviewed, "
                "  COALESCE(SUM(CASE WHEN review = 'false_alarm' THEN 1 ELSE 0 END), 0) AS false_alarms, "
                "  COALESCE(SUM(CASE WHEN verdict = 'differs' AND review IS NOT NULL THEN 1 ELSE 0 END), 0) AS differs_reviewed, "
                "  COALESCE(SUM(CASE WHEN verdict = 'differs' AND review = 'false_alarm' THEN 1 ELSE 0 END), 0) AS differs_false_alarms "
                f"FROM council_live_claims WHERE substr(created_at, 1, 10) >= ?{bis_sql}",
                params,
            ).fetchone()
            if row is None:
                return (0, 0, 0, 0, 0, 0)
            return (
                int(row[0] or 0),
                int(row[1] or 0),
                int(row[2] or 0),
                int(row[3] or 0),
                int(row[4] or 0),
                int(row[5] or 0),
            )

        if not council_path.is_file():
            logger.warning("Wirkung live-faktencheck: Rats-Datenbank nicht gefunden (%s)", council_path)
            return []
        try:
            conn = sqlite3.connect(f"file:{council_path}?mode=ro", uri=True, timeout=5)
            try:
                cur = _counts(conn, seit, None)
                prev = _counts(conn, vor_seit, seit)
            finally:
                conn.close()
        except sqlite3.Error:
            logger.warning(
                "Wirkung live-faktencheck: council_live_claims nicht lesbar (%s)",
                council_path,
                exc_info=True,
            )
            return []

        total, differs, reviewed, false_alarms, diff_rev, diff_fa = cur
        p_total, p_differs, p_reviewed, p_false_alarms, _, _ = prev
        return [
            {"key": "live_claims_total", "label": "Geprüfte Aussagen",
             "hint": f"Einträge in council_live_claims der letzten {tage} Tage.",
             "value": total, "previous": p_total,
             "base": None, "is_share": False, "lower_is_better": False},
            {"key": "live_claims_differs", "label": "Gemeldete Abweichungen",
             "hint": "Aussagen mit Urteil differs nach Zweitprüfung.",
             "value": differs, "previous": p_differs,
             "base": None, "is_share": False, "lower_is_better": False},
            {"key": "live_claims_reviewed", "label": "Von Hand gesichtet",
             "hint": f"Mit Admin-Urteil ok oder false_alarm (davon {diff_rev} Abweichungen).",
             "value": reviewed, "previous": p_reviewed,
             "base": None, "is_share": False, "lower_is_better": False},
            {"key": "live_claims_false_alarms", "label": "Fehlalarme",
             "hint": f"Als false_alarm markiert (bei Abweichungen: {diff_fa} von {diff_rev} gesichteten).",
             "value": false_alarms, "previous": p_false_alarms,
             "base": None, "is_share": False, "lower_is_better": True},
        ]

    def _ergebnis_themen_mail_oeffnungen(self, tage: int, raus: set[int], heute: date,
                                         ausschluss_domains: Iterable[str]) -> list[dict]:
        """N2 topic mails on their own, without bundles
        (``kern/wirkung.py::themen-mail-kontext``)."""
        del ausschluss_domains
        return self._mail_oeffnungen(("n2_thema",), "n2", "Themen-Mail", tage, raus, heute)

    def _ergebnis_rats_mail_oeffnungen(self, tage: int, raus: set[int], heute: date,
                                       ausschluss_domains: Iterable[str]) -> list[dict]:
        """The other mails about the council, bundles included
        (``kern/wirkung.py::mails-neu-gestaltet``)."""
        del ausschluss_domains
        return self._mail_oeffnungen(
            tuple(a for a in self._RATSMELDUNGEN if a != "n2_thema"),
            "ratsmails", "Rats-Mails", tage, raus, heute)

    def _ergebnis_bescheid(self, tage: int, raus: set[int], heute: date,
                           ausschluss_domains: Iterable[str]) -> list[dict]:
        """New follows and result hints per week (``kern/wirkung.py::bescheid``).

        Both are counted where the server writes them, whichever button was
        used — so the span before the bell compares like with like, and one tap
        never counts twice (the bell's own events stay in the funnel). What
        goes off again on the same day is taken back (``take_back_activity``):
        a switch played with is not three follows."""
        del ausschluss_domains
        seit = (heute - timedelta(days=tage - 1)).isoformat()
        vor_seit = (heute - timedelta(days=2 * tage - 1)).isoformat()

        def je_woche(von: str, bis: str | None) -> tuple[float, int]:
            follows, _ = self._ereignis_konten("template_follow", von, bis, raus)
            hints, _ = self._ereignis_konten("result_hint", von, bis, raus)
            return round((follows + hints) * 7 / tage, 1), follows

        jetzt, follows = je_woche(seit, None)
        return [
            {"key": "bescheid_je_woche", "label": "Einschaltungen je Woche",
             "hint": f"Verfolgte Vorgänge und Ergebnis-Hinweise zusammen, egal über welchen Knopf; "
                     f"{follows} davon in der ganzen Spanne sind Vorgänge. Am selben Tag wieder "
                     f"Ausgeschaltetes ist abgezogen. Hinweise zählen erst seit 12/2026.",
             "value": jetzt, "previous": je_woche(vor_seit, seit)[0],
             "base": None, "is_share": False, "lower_is_better": False},
        ]

    def _ergebnis_notizen(self, tage: int, raus: set[int], heute: date,
                          ausschluss_domains: Iterable[str]) -> list[dict]:
        """Who really keeps notes: accounts with notes on two or more items, and
        shared notes that more than one person is in. Only rows are counted — the
        content is encrypted and nobody but the members can read it."""
        del ausschluss_domains
        vor = (heute - timedelta(days=tage - 1)).isoformat()
        bis = (heute + timedelta(days=1)).isoformat()

        def konten(stichtag: str) -> tuple[int, int]:
            ziele: dict[int, set[tuple[str, str]]] = {}
            for r in self._conn.execute(
                    "SELECT owner_id AS konto, target_kind, target_key FROM user_notes "
                    "WHERE created_at < ? UNION "
                    "SELECT m.user_id, n.target_kind, n.target_key FROM shared_note_members m "
                    "JOIN shared_notes n ON n.id = m.note_id WHERE m.joined_at < ?",
                    (stichtag, stichtag)):
                if r["konto"] not in raus:
                    ziele.setdefault(r["konto"], set()).add((r["target_kind"], r["target_key"]))
            return sum(len(z) >= 2 for z in ziele.values()), len(ziele)

        def gemeinsam(stichtag: str) -> int:
            mitglieder: dict[str, int] = {}
            for r in self._conn.execute(
                    "SELECT note_id, user_id FROM shared_note_members WHERE joined_at < ?",
                    (stichtag,)):
                if r["user_id"] not in raus:
                    mitglieder[r["note_id"]] = mitglieder.get(r["note_id"], 0) + 1
            return sum(n >= 2 for n in mitglieder.values())

        mehrere, alle = konten(bis)
        return [
            {"key": "notizen_konten", "label": "Konten mit Notizen an mindestens zwei Stellen",
             "hint": f"{alle} Konten haben überhaupt eine Notiz, eigene und gemeinsame zusammen. "
                     f"Gezählt wird der Bestand, verglichen mit dem Beginn der Spanne.",
             "value": mehrere, "previous": konten(vor)[0],
             "base": None, "is_share": False, "lower_is_better": False},
            {"key": "notizen_gemeinsam", "label": "Gemeinsame Notizen mit mindestens zwei Leuten",
             "hint": "Ohne Betreiber- und Testkonten.",
             "value": gemeinsam(bis), "previous": gemeinsam(vor),
             "base": None, "is_share": False, "lower_is_better": False},
        ]

    #: Ergebnis-Abfragen, auf die ``kern/wirkung.py`` mit ``ergebnis=`` zeigt.
    #: ``tests/test_wirkung.py`` hält beide Seiten gegeneinander.
    WIRKUNG_ERGEBNISSE = {
        "stumme_konten": _ergebnis_stumme_konten,
        "themen_mail_oeffnungen": _ergebnis_themen_mail_oeffnungen,
        "sitzungsbericht": _ergebnis_sitzungsbericht,
        "live_faktencheck": _ergebnis_live_faktencheck,
        "themenseiten": _ergebnis_themenseiten,
        "rats_mail_oeffnungen": _ergebnis_rats_mail_oeffnungen,
        "personenseiten_texte": _ergebnis_personenseiten_texte,
        "gaeste_zweite_seite": _ergebnis_gaeste_zweite_seite,
        "folgen_per_mail": _ergebnis_folgen_per_mail,
        "bescheid": _ergebnis_bescheid,
        "notizen": _ergebnis_notizen,
    }

    def wirkung(self, tage: int = 30, ausschluss_domains: Iterable[str] = (),
                heute: date | None = None) -> dict:
        """Jede laufende Messung aus ``kern/wirkung.py`` mit ihren Zahlen.

        Ohne Betreiber- und Testkonten (``_stats_ausschluss``): Wer ein Feature
        baut, klickt es auch durch — und wäre sonst seine eigene beste Kundin.
        Ein Trichter zählt Konten, nicht Klicks; jeder Schritt steht als Anteil
        des ersten da, für diese und für die Spanne davor.
        """
        from kern import wirkung as w

        heute = heute or today_utc()
        tage = max(1, tage)
        seit = (heute - timedelta(days=tage - 1)).isoformat()
        vor_seit = (heute - timedelta(days=2 * tage - 1)).isoformat()
        domains = list(ausschluss_domains)
        raus = self._stats_ausschluss(domains)
        labels = dict(self.EREIGNISSE)

        def anteil(n: int, von: int) -> float | None:
            return round(n / von, 3) if von else None

        messungen = []
        for m in w.MESSUNGEN.values():
            trichter = []
            for t in m.trichter:
                zahlen = [(key, self._ereignis_konten(key, seit, None, raus),
                           self._ereignis_konten(key, vor_seit, seit, raus)) for key in t.schritte]
                basis_jetzt, basis_davor = zahlen[0][1][1], zahlen[0][2][1]
                trichter.append({"title": t.titel, "steps": [
                    {"key": key, "label": labels.get(key, key), "n": jetzt[0], "users": jetzt[1],
                     "share": anteil(jetzt[1], basis_jetzt) if i else None,
                     "previous_users": davor[1],
                     "previous_share": anteil(davor[1], basis_davor) if i else None}
                    for i, (key, jetzt, davor) in enumerate(zahlen)]})
            # „Gemessen seit“: der erste Tag eines Ereignisses, das das Feature
            # selbst erzeugt. Der Nenner eines Trichters ist oft ein älteres
            # Ereignis („Fragen gestellt“ seit 07/2026) und sagte nichts darüber,
            # wann die Messung begann.
            alle = ([key for t in m.trichter for key in t.schritte[1:]]
                    or [key for t in m.trichter for key in t.schritte])
            erster = None
            if alle:
                erster = self._conn.execute(
                    f"SELECT MIN(day) FROM user_activity WHERE feature IN ({','.join('?' * len(alle))})",
                    alle).fetchone()[0]
            kennzahlen = (self.WIRKUNG_ERGEBNISSE[m.ergebnis](self, tage, raus, heute, domains)
                          if m.ergebnis else [])
            kennzahlen += self._wirkung_seiten(m.seiten, seit, vor_seit)
            kennzahlen += self._wirkung_crawler(m.crawler_seiten, seit, vor_seit, tage)
            messungen.append({
                "key": m.key, "title": m.titel, "question": m.frage, "target": m.ziel,
                "review_on": m.pruefen_am, "due": w.faellig(m, heute),
                "live_since": erster, "reviews": list(m.geprueft),
                "funnels": trichter, "results": kennzahlen,
            })
        return {"days": tage, "excluded": len(raus), "measurements": messungen}

    def sackgassen(self, tage: int = 30, limit: int = 40) -> list[dict]:
        """Fragen, deren Antwort keine einzige Quelle nennen konnte.

        **Nur aus gespeicherten Gesprächen**, und das ist keine Einschränkung,
        die man wegkonfigurieren sollte: Wer das Speichern nicht eingeschaltet
        hat, dessen Fragen liegen nicht vor — sie sollen es auch nicht. Die
        vollständige ZAHL steht daneben im Ereignis-Zähler
        (``ai_answer_empty``); diese Liste zeigt nur die Fälle, die ohnehin in
        der Datenbank stehen, und beantwortet die andere Frage: *woran* ist es
        gescheitert.

        Das Konto steht bewusst NICHT dabei. Für „welche Frage fand nichts?"
        ist es ohne Belang, und eine Liste mit Kontokennung neben der Frage
        wäre ein Leseprotokoll.
        """
        seit = (today_utc() - timedelta(days=max(1, tage) - 1)).isoformat()
        raus: list[dict] = []
        for r in self._conn.execute(
                "SELECT question, answer, sources, created FROM qa_conversation_turns "
                "WHERE created >= ? ORDER BY created DESC", (seit,)).fetchall():
            if not _without_source(r["answer"], r["sources"]):
                continue
            raus.append({"question": r["question"][:300],
                         "answer": (r["answer"] or "")[:400],
                         "created": r["created"]})
            if len(raus) >= max(1, limit):
                break
        return raus

    def admin_growth(self, days: int | None = 90) -> dict:
        """Wachstums-Daten für den Statistik-Tab (20a): kumulierte Verläufe für
        registrierte Konten und angelegte Themen + Δ im Zeitraum + WAU. Jede
        Serie führt ihre Datumsachse (``days``) mit — bei „Alles“ ist die Spanne
        je Serie unterschiedlich lang."""
        from datetime import date, timedelta

        def dates_of(table: str) -> list[str]:
            return [r[0][:10] for r in self._conn.execute(
                f"SELECT created_at FROM {table} WHERE created_at IS NOT NULL ORDER BY created_at").fetchall()]

        def series(ds: list[str]) -> tuple[list[int], int, list[str]]:
            today = date.today()
            span = days
            if span is None:
                first = date.fromisoformat(ds[0]) if ds else today
                span = max((today - first).days + 1, 1)
            span = max(1, min(span, 366))  # Sparkline-Punkte deckeln
            axis = [(today - timedelta(days=span - 1 - i)).isoformat() for i in range(span)]
            out = [sum(1 for x in ds if x <= day) for day in axis]
            delta = sum(1 for x in ds if x >= axis[0])
            return out, delta, axis

        u = dates_of("web_users")
        t = dates_of("topics")
        u_series, u_delta, u_days = series(u)
        t_series, t_delta, t_days = series(t)
        wau = self.wau_series(8)
        return {
            "users": {"total": len(u), "series": u_series, "delta": u_delta, "days": u_days},
            "topics": {"total": len(t), "series": t_series, "delta": t_delta, "days": t_days},
            "wau": [w["n"] for w in wau],
            "wau_days": [w["day"] for w in wau],
            # „App oder Web?" — die Nutzung der letzten 30 Tage bewusst fest,
            # nicht am Zeitraum-Umschalter: Die Frage ist „womit arbeiten die
            # Leute GERADE", nicht „womit über alle Zeit".
            "clients": (aufteilung := self.client_split(30))["clients"],
               "clients_both": aufteilung["both"],
            "signup_clients": [{**r, "users": 0} for r in self.signup_client_split()],
        }

    def admin_user_rows(self) -> list[dict]:
        """Nutzer-Liste mit Nutzung je Konto und aktiven Tagen für die Sortierung.

        Ein Tag zählt auch bei mehreren Anfragen und Clients nur einmal. So
        wird die Aktivität nicht durch häufige Hintergrund-Requests verzerrt.
        """
        cutoff = (datetime.now().date() - timedelta(days=29)).isoformat()
        rows = self._conn.execute(
            """SELECT u.id, u.email, u.display_name, u.role, u.status, u.created_at, u.apple_sub, u.signup_client,
                      (SELECT COUNT(*) FROM topics t WHERE t.owner_id = u.id) n_topics,
                      (SELECT COUNT(*) FROM committee_subscriptions s WHERE s.owner_id = u.id) n_subscriptions,
                      (SELECT COUNT(DISTINCT question_id) FROM quiz_answers q WHERE q.owner_id = u.id) n_quiz,
                      -- Der gespeicherte Wert heißt seit dem Werte-Umbau
                      -- `ai_question`; die Spalte der Antwort weiter `n_ki`.
                      (SELECT COALESCE(SUM(count), 0) FROM user_activity a
                         WHERE a.owner_id = u.id AND a.feature = 'ai_question') n_ki,
                      (SELECT MAX(day) FROM user_activity a WHERE a.owner_id = u.id) last_seen,
                      (SELECT COUNT(DISTINCT day) FROM user_activity a
                         WHERE a.owner_id = u.id AND a.day >= ?) active_days_30,
                      (SELECT COUNT(DISTINCT day) FROM user_activity a
                         WHERE a.owner_id = u.id) active_days_total
               FROM web_users u ORDER BY u.created_at DESC""",
            (cutoff,),
        ).fetchall()
        # Ein zweiter Query statt eines Unterausdrucks je Client: Die Liste
        # zeigt die AUFTEILUNG, nicht eine Zahl — und welche Clients es gibt,
        # steht in den Daten, nicht im SQL.
        nutzung: dict[int, dict[str, int]] = {}
        for r in self._conn.execute(
            "SELECT owner_id, client, SUM(count) c FROM user_activity "
            "WHERE feature = 'session' GROUP BY owner_id, client"
        ).fetchall():
            nutzung.setdefault(r["owner_id"], {})[r["client"]] = r["c"]
        rollen = self.web_user_roles_map()
        return [{"id": r["id"], "email": r["email"], "display_name": r["display_name"],
                 "role": r["role"], "status": r["status"],
                 "roles": rollen.get(r["id"], []),
                 "created_at": r["created_at"], "apple_linked": bool(r["apple_sub"]),
                 "n_topics": r["n_topics"], "n_subscriptions": r["n_subscriptions"],
                 "n_quiz": r["n_quiz"], "n_ki": r["n_ki"], "last_seen": r["last_seen"],
                 "active_days_30": r["active_days_30"],
                 "active_days_total": r["active_days_total"],
                 "signup_client": r["signup_client"],
                 "clients": nutzung.get(r["id"], {})} for r in rows]

    #: Columns of the account matrix: response key → ``user_activity.feature``.
    _MATRIX_FUNKTIONEN = {"questions": "ai_question", "research": "research", "search": "search",
                          "topics": "topic_created", "lotti": "assistant_explain"}

    def admin_konten_matrix(self, tage: int = 30) -> dict:
        """What every account did in the last ``tage`` days — one row each,
        for the account list of the admin area (since 12/2026).

        Tim's finding (19.12.2026): the list is the admin page used most, and
        it did not show how and with what an account was active. So per
        account: the active days as offsets from ``start`` (for the strip),
        active minutes, the counted functions, agent calls (``mcp_calls``),
        delivered notifications (``notification_queue.sent_at``) and the
        areas visited, most frequent first. ``mandate`` marks accounts with
        the permission of the same name (``kern/roles.py``), not a role name.
        """
        from datetime import date

        from kern import activity_areas, roles as rollen

        tage = max(1, tage)
        ende = date.today()
        start = ende - timedelta(days=tage - 1)
        seit = start.isoformat()
        bereichsname = {key: label for key, label, _ in activity_areas.AREAS}

        aktiv: dict[int, set[int]] = {}
        zaehler: dict[int, dict[str, int]] = {}
        bereiche: dict[int, dict[str, int]] = {}
        for r in self._conn.execute(
                "SELECT owner_id, day, feature, SUM(count) c FROM user_activity "
                "WHERE day >= ? GROUP BY owner_id, day, feature", (seit,)):
            uid = r["owner_id"]
            aktiv.setdefault(uid, set()).add((date.fromisoformat(r["day"]) - start).days)
            f = r["feature"]
            if f.startswith(activity_areas.PREFIX):
                key = f[len(activity_areas.PREFIX):]
                if key in bereichsname:
                    tage_je = bereiche.setdefault(uid, {})
                    tage_je[key] = tage_je.get(key, 0) + 1
            else:
                z = zaehler.setdefault(uid, {})
                z[f] = z.get(f, 0) + int(r["c"] or 0)
        agent = {r[0]: int(r[1]) for r in self._conn.execute(
            "SELECT owner_id, COUNT(*) FROM mcp_calls WHERE ts >= ? GROUP BY owner_id", (seit,))}
        zugestellt = {r[0]: int(r[1]) for r in self._conn.execute(
            "SELECT owner_id, COUNT(*) FROM notification_queue WHERE sent_at >= ? "
            "GROUP BY owner_id", (seit,))}
        rollen_je_konto = self.web_user_roles_map()

        zeilen = []
        for r in self._conn.execute("SELECT id, role FROM web_users ORDER BY id"):
            uid = r["id"]
            z = zaehler.get(uid, {})
            reihenfolge = list(bereichsname)
            zeilen.append({
                "id": uid,
                "active": sorted(aktiv.get(uid, ())),
                "minutes": z.get("minutes", 0),
                **{key: z.get(feature, 0) for key, feature in self._MATRIX_FUNKTIONEN.items()},
                "agent": agent.get(uid, 0),
                "delivered": zugestellt.get(uid, 0),
                "areas": [bereichsname[k] for k, _ in sorted(
                    bereiche.get(uid, {}).items(), key=lambda p: (-p[1], reihenfolge.index(p[0])))],
                "mandate": "mandate" in rollen.permissions_for(
                    rollen_je_konto.get(uid) or [r["role"]]),
            })
        return {"days": tage, "start": seit, "end": ende.isoformat(), "accounts": zeilen}

    #: Funktionen je Tag im Admin-Panel: API-Name → Feature in ``user_activity``.
    #: Dieselben Namen wie ``features`` im Nutzer-Detail, damit das Panel eine
    #: Beschriftung für beide hat.
    _TAG_FUNKTIONEN = {"ki_frage": "ai_question", "research": "research", "suche": "search",
                       "analyse": "analysis", "karte": "map"}

    def _besuchstage(self, uid: int, since: str) -> list[dict]:
        """Die Tage mit Aktivität seit ``since``, neueste zuerst: aktive
        Minuten, genutzte Funktionen und besuchte Bereiche.

        Bis 11/2026 zeigte das Panel nur die Summe aller Zähler je Tag — im
        Wesentlichen die Zahl der API-Anfragen, aus der sich weder Dauer noch
        Tun lesen ließ. ``minutes`` ist ``None`` für Tage vor der Minuten-
        zählung (an ihnen gibt es nur ``session``). ``mail`` lists the kinds
        of mail the account came through that day (since 12/2026)."""
        from kern import activity_areas, mail_links

        tage: dict[str, dict[str, int]] = {}
        for r in self._conn.execute(
                "SELECT day, feature, SUM(count) c FROM user_activity "
                "WHERE owner_id = ? AND day >= ? GROUP BY day, feature", (uid, since)):
            tage.setdefault(r["day"], {})[r["feature"]] = r["c"]
        quiz = {r["d"]: r["c"] for r in self._conn.execute(
            "SELECT substr(answered_at, 1, 10) d, COUNT(*) c FROM quiz_answers "
            "WHERE owner_id = ? AND answered_at >= ? GROUP BY d", (uid, since))}
        aus = []
        for tag in sorted(set(tage) | set(quiz), reverse=True):
            f = tage.get(tag, {})
            aktionen = [{"key": name, "count": f[feature]}
                        for name, feature in self._TAG_FUNKTIONEN.items() if f.get(feature)]
            if quiz.get(tag):
                aktionen.append({"key": "quiz", "count": quiz[tag]})
            bereiche = {k[len(activity_areas.PREFIX):] for k in f if k.startswith(activity_areas.PREFIX)}
            mail = [{"anlass": k[len(mail_links.ACTIVITY_PREFIX):], "count": f[k]}
                    for k in sorted(f) if k.startswith(mail_links.ACTIVITY_PREFIX)]
            aus.append({"day": tag, "minutes": f.get("minutes"),
                        "actions": aktionen, "areas": activity_areas.ordered(bereiche), "mail": mail})
        return aus

    def admin_user_detail(self, uid: int) -> dict | None:
        """Nutzer-Detail (Design 20a): Feature-Nutzung, Angelegtes, 30-Tage-
        Aktivitätsverlauf. Nur eigene App-Aktivität, kein Dritt-Tracking."""
        from datetime import date, timedelta
        u = self.get_web_user_by_id(uid)
        if not u:
            return None
        feats = {r["feature"]: r["c"] for r in self._conn.execute(
            "SELECT feature, SUM(count) c FROM user_activity WHERE owner_id = ? GROUP BY feature", (uid,))}
        n_quiz = self._conn.execute(
            "SELECT COUNT(DISTINCT question_id) FROM quiz_answers WHERE owner_id = ?", (uid,)).fetchone()[0]
        topics = [r["name"] for r in self._conn.execute(
            "SELECT name FROM topics WHERE owner_id = ? ORDER BY created_at DESC", (uid,)).fetchall()]
        # Alphabetisch, nicht in Einfüge-Reihenfolge: Das Panel zeigt die Liste
        # seit 09/2026 vollständig, und fünfzehn Ausschüsse in der Reihenfolge
        # ihrer Klicks liest niemand.
        abos = [r["committee_name"] for r in self._conn.execute(
            "SELECT committee_name FROM committee_subscriptions WHERE owner_id = ? ORDER BY committee_name",
            (uid,)).fetchall()]
        since = (date.today() - timedelta(days=29)).isoformat()
        by_day = {r["day"]: r["c"] for r in self._conn.execute(
            "SELECT day, SUM(count) c FROM user_activity WHERE owner_id = ? AND day >= ? GROUP BY day",
            (uid, since)).fetchall()}
        history_days = [(date.today() - timedelta(days=29 - i)).isoformat() for i in range(30)]
        verlauf = [by_day.get(d, 0) for d in history_days]
        return {
            "visit_days": self._besuchstage(uid, since),
            "id": u["id"], "email": u["email"], "display_name": u.get("display_name"),
            "role": u["role"], "status": u["status"],
            # `roles` ist die Wahrheit, `role` daneben nur die stärkste davon —
            # das Admin-Panel bearbeitet die Liste, nicht die Spalte.
            "roles": u.get("roles", []),
            "created_at": u["created_at"],
            "last_seen": self._conn.execute(
                "SELECT MAX(day) FROM user_activity WHERE owner_id = ?", (uid,)).fetchone()[0],
            "apple_linked": bool(u.get("apple_sub")), "has_password": bool(u.get("password_set", 1)),
            "delivery_channel": u.get("delivery_channel", "email"),
            # Womit angemeldet und womit gearbeitet — zwei verschiedene Fragen.
            "signup_client": u.get("signup_client"),
            "clients": self.client_usage(uid),
            # Einwilligung „Gespräche speichern": None = nie gefragt, 1 = an, 0 = aus.
            "saves_conversations": u.get("saves_conversations"),
            # Admin-steuerbare Frage-Limits (10.08.26) — fürs Formular im Detail.
            "deep_limit": u.get("deep_limit"), "limits_unlocked": bool(u.get("limits_unlocked")),
            # Links der API-Feldname, rechts der GESPEICHERTE Wert. Die beiden
            # fallen auseinander, seit die Werte englisch heißen und die
            # Feldnamen dieses Blocks als einzige noch deutsch sind (s. die
            # Begründung zu `ki_frage` in `scripts/pruefe_alte_werte.py`).
            # `suche`, `analyse` und `karte` standen bis zum 01.09.2026
            # dauerhaft auf 0: Die Zähler gab es seit Design 20a, die
            # `record_activity`-Aufrufe dazu nie. `quiz` kommt nicht aus
            # `user_activity`, sondern zählt beantwortete Fragen.
            "features": {"ki_frage": feats.get("ai_question", 0),
                         "research": feats.get("research", 0),
                         "suche": feats.get("search", 0),
                         "quiz": n_quiz,
                         "analyse": feats.get("analysis", 0),
                         "karte": feats.get("map", 0)},
            "topics": topics, "subscriptions": abos, "history": verlauf, "history_days": history_days,
        }

    # ---- topics ----

    def get_topics(self, owner_id: int) -> list[TopicRow]:
        rows = self._conn.execute(
            "SELECT id, owner_id, chat_id, name, description, created_at FROM topics WHERE owner_id = ? ORDER BY id",
            (owner_id,),
        ).fetchall()
        return [TopicRow(**dict(r)) for r in rows]

    def save_topic_decision_matches(self, topic_id: int, owner_id: int, matches: list[tuple],
                                    *, gedeckelt: bool = False, kandidaten: int = 0,
                                    als_neu: bool = True) -> int:
        """Replace a topic's matched council decisions. ``matches`` = [(decision_id, score)].

        Was ein Treffer ist, entscheidet ``council.topic_intel.treffer`` — die
        eine Definition, an der auch das Bearbeiten-Blatt im Web rechnet. Hier
        wird sie nur noch abgelegt.

        **Bestehende Treffer behalten ihr ``matched_at``.** Nur die Zeilen, die
        es vorher nicht gab, tragen den Zeitpunkt dieses Laufs; weggefallene
        verschwinden. Vorher warf der Lauf erst alles weg und legte es neu an —
        damit trug nach jedem wöchentlichen Matching (sonntags 3 Uhr) JEDER
        Treffer das Datum von heute, und der Wochenüberblick am selben Abend
        meldete den kompletten Bestand als Neuigkeit der Woche („Diese Woche:
        119 Beschlüsse zu deinen Themen", Tims Befund 17.08.2026 — am Bestand
        gemessen trugen alle 919 Zeilen dasselbe Datum).

        ``als_neu=False`` ist für Reparaturläufe (``--ohne-meldungen``): Nach
        einer Neu-Extraktion tragen dieselben Beschlüsse neue IDs, also sind
        formal ALLE Treffer neu. Die frischen Zeilen bekommen dann ein leeres
        ``matched_at`` (der Vorgabewert der Spalte) und gelten damit nirgends
        als Neuigkeit.

        ``gedeckelt`` sagt, ob der Lauf mehr relevante Beschlüsse gefunden als
        gespeichert hat, ``kandidaten``, wie viele er geprüft hat. Beides
        wandert nach ``council_topic_match_meta`` — die Oberfläche kann eine
        gedeckelte Liste dann als „40+" ausweisen, statt den Deckel als
        Ergebnis auszugeben. Dieses „+" gehört an JEDE Stelle, die die Zahl
        zeigt: Karte, Trefferliste, Bearbeiten-Blatt.
        """
        now = datetime.utcnow().isoformat(timespec="seconds")
        stempel = now if als_neu else ""
        neu = {int(did): float(sc) for did, sc in matches}
        with self._conn:
            if neu:
                ph = ",".join("?" * len(neu))
                self._conn.execute(
                    f"DELETE FROM council_topic_matches WHERE topic_id = ? "
                    f"AND decision_id NOT IN ({ph})", (topic_id, *neu))
            else:
                self._conn.execute("DELETE FROM council_topic_matches WHERE topic_id = ?",
                                   (topic_id,))
            # DO UPDATE fasst matched_at bewusst nicht an — das ist der Kern
            # der Sache: „seit wann gehört dieser Beschluss zu diesem Thema".
            self._conn.executemany(
                "INSERT INTO council_topic_matches(topic_id, owner_id, decision_id, score, matched_at) "
                "VALUES (?,?,?,?,?) ON CONFLICT(topic_id, decision_id) DO UPDATE SET "
                "owner_id = excluded.owner_id, score = excluded.score",
                [(topic_id, owner_id, did, sc, stempel) for did, sc in neu.items()],
            )
            self._conn.execute(
                "INSERT OR REPLACE INTO council_topic_match_meta "
                "(topic_id, owner_id, gedeckelt, kandidaten, matched_at) VALUES (?,?,?,?,?)",
                (topic_id, owner_id, 1 if gedeckelt else 0, int(kandidaten), now),
            )
        return len(matches)

    def topic_match_caps(self, owner_id: int) -> dict[int, bool]:
        """{topic_id: True, wenn die gespeicherte Trefferliste gedeckelt ist}."""
        return {r["topic_id"]: bool(r["gedeckelt"]) for r in self._conn.execute(
            "SELECT topic_id, gedeckelt FROM council_topic_match_meta WHERE owner_id = ?",
            (owner_id,))}

    def topics_mit_gelesen_stand(self) -> set[int]:
        """Themen, deren Trefferliste schon mal jemand angesehen hat.

        Braucht der Reparaturlauf (``--ohne-meldungen``): Nach einer
        Neu-Extraktion tragen dieselben Beschlüsse neue IDs, der Gelesen-Stand
        hängt aber an der alten ID. Ohne diese Unterscheidung stünde nach jedem
        technischen Lauf bei JEDEM Thema wieder „n neu" — eine Neuigkeit, die
        keine ist (Tims Befund 15.08.2026: „warum sind hier überall 25 neu?").
        """
        return {r[0] for r in self._conn.execute(
            "SELECT DISTINCT topic_id FROM topic_hits_seen")}

    def get_topic_decision_matches(self, topic_id: int) -> list[dict]:
        """Matched council decisions for a topic — {decision_id, score}, best first."""
        return [dict(r) for r in self._conn.execute(
            "SELECT decision_id, score FROM council_topic_matches WHERE topic_id = ? ORDER BY score DESC",
            (topic_id,))]

    def unseen_hit_counts(self, owner_id: int) -> dict[int, int]:
        """RL-903: {topic_id: Anzahl noch nicht gesehener Beschluss-Treffer}
        für alle Themen des Kontos. Was davon „neu" heißen darf, entscheidet das
        Backend (``topics._is_news``)."""
        # JOIN topics ist Absicht, nicht Zierde: Ohne ihn zählen Treffer eines
        # gelöschten Themas mit, und weil der Zähler in der Seitenleiste über
        # ALLE Themen summiert, stünde dort eine Zahl, die durch nichts mehr
        # kleiner wird — das Thema taucht ja in keiner Liste mehr auf.
        # agenda_matches_for_owner macht es seit jeher richtig.
        rows = self._conn.execute(
            """SELECT m.topic_id, COUNT(*) AS n
               FROM council_topic_matches m
               JOIN topics t ON t.id = m.topic_id AND t.owner_id = m.owner_id
               LEFT JOIN topic_hits_seen s
                 ON s.owner_id = m.owner_id AND s.topic_id = m.topic_id
                    AND s.decision_id = m.decision_id
               WHERE m.owner_id = ? AND s.decision_id IS NULL
               GROUP BY m.topic_id""",
            (owner_id,),
        ).fetchall()
        return {r["topic_id"]: r["n"] for r in rows}

    def unseen_hit_ids(self, owner_id: int) -> dict[int, set[int]]:
        """{topic_id: {decision_id, …}} der noch nicht gesehenen Treffer.

        Dieselbe Menge, die ``unseen_hit_counts`` zählt — nur eben aufgelöst.
        Die Themen-Karte zeigt seit dem Umbau vom 28.08.2026 ihre jüngsten
        Treffer einzeln und setzt vor die neuen einen Punkt; dafür reicht eine
        Zahl nicht mehr. Bewusst dieselbe Abfrage inklusive ``JOIN topics``:
        Ohne ihn zählten Treffer eines gelöschten Themas mit, und die beiden
        Ansichten (Abzeichen „2 neue" und die Punkte davor) gingen auseinander.
        """
        rows = self._conn.execute(
            """SELECT m.topic_id, m.decision_id
               FROM council_topic_matches m
               JOIN topics t ON t.id = m.topic_id AND t.owner_id = m.owner_id
               LEFT JOIN topic_hits_seen s
                 ON s.owner_id = m.owner_id AND s.topic_id = m.topic_id
                    AND s.decision_id = m.decision_id
               WHERE m.owner_id = ? AND s.decision_id IS NULL""",
            (owner_id,),
        ).fetchall()
        out: dict[int, set[int]] = {}
        for r in rows:
            out.setdefault(r["topic_id"], set()).add(r["decision_id"])
        return out

    def neue_treffer_seit_uebersicht(self, owner_id: int) -> int:
        """Zahl der Treffer, die seit dem letzten Besuch der Themen-Übersicht
        dazugekommen sind — der Zähler an „Meine Themen" (Seitenleiste und
        Punkt in der Tab-Leiste).

        Bewusst NICHT dieselbe Zahl wie ``unseen_hit_counts``: Die Bubble ist
        eine Ankündigung („da ist was Neues"), kein Aufgaben-Zähler. Sie
        verstummt, sobald man einmal nachgesehen hat (Tims Wunsch 18.08.);
        WELCHES Thema neue Treffer hat, sagt weiterhin das „n neu" auf der
        Übersicht — das hängt am Öffnen des Themas und bleibt unberührt.

        Ein leeres ``matched_at`` ist der Vorgabewert der Spalte und heißt
        „schon lange bekannt" (s. ``_reparatur_matched_at``); nach dem ersten
        Besuch zählen solche Zeilen deshalb nicht mehr mit.

        Dieser Store kennt die Beschlüsse nicht: Das Menü und „Heute" lassen
        verschwundene und alte weg (``topics.new_topic_decisions`` im Backend).
        """
        return len(self.new_hits_since_overview(owner_id))

    def new_hits_since_overview(self, owner_id: int) -> list[tuple[int, int]]:
        """The hits behind ``neue_treffer_seit_uebersicht`` as (topic_id,
        decision_id)."""
        as_of = self._conn.execute(
            "SELECT topics_seen_at FROM web_users WHERE id = ?", (owner_id,)).fetchone()
        seit = as_of["topics_seen_at"] if as_of else None
        sql = """SELECT m.topic_id, m.decision_id FROM council_topic_matches m
                 JOIN topics t ON t.id = m.topic_id AND t.owner_id = m.owner_id
                 LEFT JOIN topic_hits_seen s
                   ON s.owner_id = m.owner_id AND s.topic_id = m.topic_id
                      AND s.decision_id = m.decision_id
                 WHERE m.owner_id = ? AND s.decision_id IS NULL"""
        params: list = [owner_id]
        if seit:
            sql += " AND m.matched_at > ?"
            params.append(seit)
        return [(r["topic_id"], r["decision_id"]) for r in self._conn.execute(sql, params)]

    def topics_uebersicht_gesehen(self, owner_id: int) -> str | None:
        """Merkt sich, dass die Themen-Übersicht gerade offen war — ab hier
        zählt für die Bubble nur noch, was danach dazukommt. Rückgabe: der
        Zeitpunkt davor, für ``topics_overview_unseen``."""
        from datetime import datetime
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._conn:
            row = self._conn.execute("SELECT topics_seen_at FROM web_users WHERE id = ?",
                                     (owner_id,)).fetchone()
            self._conn.execute("UPDATE web_users SET topics_seen_at = ? WHERE id = ?",
                               (now, owner_id))
        return row["topics_seen_at"] if row else None

    def topics_overview_unseen(self, owner_id: int, previous: str | None) -> None:
        """Takes ``topics_uebersicht_gesehen`` back („Wieder einblenden" on
        „Heute"). Only ever backwards: a later look at the overview from another
        device stays, and nobody can silence what is still to come."""
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET topics_seen_at = ? WHERE id = ? AND topics_seen_at > ?",
                (previous, owner_id, previous or ""))

    def mark_topic_hits_seen(self, owner_id: int, topic_id: int) -> int:
        """Alle aktuellen Treffer eines Themas als gesehen markieren (RL-903).
        Idempotent (INSERT OR IGNORE); Rückgabe = neu markierte Zeilen."""
        from datetime import datetime
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                """INSERT OR IGNORE INTO topic_hits_seen (owner_id, topic_id, decision_id, seen_at)
                   SELECT ?, m.topic_id, m.decision_id, ?
                   FROM council_topic_matches m
                   WHERE m.topic_id = ? AND m.owner_id = ?""",
                (owner_id, now, topic_id, owner_id),
            )
        return cur.rowcount

    def mark_topic_hit_seen(self, owner_id: int, topic_id: int, decision_id: int) -> bool:
        """EINEN Treffer als gesehen markieren — Rückgabe: war er es noch nicht?

        Seit dem 28.08.2026 stehen die Treffer direkt auf der Karte, man klickt
        also einzelne an. Aus „2 neue" soll dann „1 neuer" werden, nicht
        „gelesen" für alles (Tims Wunsch). Idempotent wie
        ``mark_topic_hits_seen`` — nur eben punktuell.

        Das ``SELECT`` aus ``council_topic_matches`` ist die Zugangsprüfung:
        Nur was wirklich ein Treffer DIESES Themas DIESER Nutzer:in ist, darf
        eine Zeile bekommen. Ohne den Umweg ließe sich die Tabelle über einen
        direkten API-Aufruf mit beliebigen decision_ids füllen.
        """
        from datetime import datetime
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                """INSERT OR IGNORE INTO topic_hits_seen (owner_id, topic_id, decision_id, seen_at)
                   SELECT ?, m.topic_id, m.decision_id, ?
                   FROM council_topic_matches m
                   WHERE m.topic_id = ? AND m.owner_id = ? AND m.decision_id = ?""",
                (owner_id, now, topic_id, owner_id, decision_id),
            )
        return cur.rowcount > 0

    def mark_decision_hits_seen(self, owner_id: int, decision_id: int) -> int:
        """Einen Beschluss in allen passenden eigenen Themen lesen.

        Nur vorhandene Treffer eigener Themen werden markiert. Wiederholte
        Aufrufe sind wirkungslos; fremde Themen bleiben unverändert.
        """
        from datetime import datetime
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                """INSERT OR IGNORE INTO topic_hits_seen (owner_id, topic_id, decision_id, seen_at)
                   SELECT m.owner_id, m.topic_id, m.decision_id, ?
                   FROM council_topic_matches m
                   JOIN topics t ON t.id = m.topic_id AND t.owner_id = m.owner_id
                   WHERE m.owner_id = ? AND m.decision_id = ?""",
                (now, owner_id, decision_id),
            )
        return cur.rowcount

    def agenda_classified_hash(self, owner_id: int, ksinr: int) -> str | None:
        """Hash des zuletzt für diese Nutzer*in klassifizierten
        Tagesordnungs-Stands — None, wenn noch nie klassifiziert (RL-902)."""
        row = self._conn.execute(
            "SELECT agenda_hash FROM council_agenda_classified WHERE owner_id = ? AND ksinr = ?",
            (owner_id, ksinr),
        ).fetchone()
        return row["agenda_hash"] if row else None

    def replace_agenda_matches(
        self, owner_id: int, ksinr: int, agenda_hash: str, matches: dict[int, list[str]],
        items: dict[str, dict] | None = None,
    ) -> None:
        """Treffer einer Sitzung für eine Nutzer*in komplett ersetzen und den
        klassifizierten Stand festhalten. matches: {topic_id: [item_numbers]}.
        Voller Austausch, damit bei geänderter Tagesordnung keine veralteten
        Treffer stehen bleiben (RL-902).

        ``items``: number → ``title`` and ``template_number`` of the agenda the
        matches were made for, so that they can follow their item later
        (``council/item_matches.py``)."""
        from datetime import datetime
        now = datetime.now(UTC).isoformat(timespec="seconds")
        items = items or {}
        with self._conn:
            self._conn.execute(
                "DELETE FROM council_agenda_matches WHERE owner_id = ? AND ksinr = ?",
                (owner_id, ksinr),
            )
            self._conn.executemany(
                """INSERT OR IGNORE INTO council_agenda_matches
                   (owner_id, ksinr, topic_id, item_number, matched_at, title, template_number)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (owner_id, ksinr, topic_id, item_number, now,
                     items.get(item_number, {}).get("title") or "",
                     items.get(item_number, {}).get("template_number") or "")
                    for topic_id, item_numbers in matches.items()
                    for item_number in item_numbers
                ],
            )
            self._conn.execute(
                """INSERT OR REPLACE INTO council_agenda_classified
                   (owner_id, ksinr, agenda_hash, classified_at) VALUES (?, ?, ?, ?)""",
                (owner_id, ksinr, agenda_hash, now),
            )

    def agenda_match_rows(self) -> list[dict]:
        """Every agenda match with the item it was made for — for
        ``council/item_matches.py``."""
        return [dict(r) for r in self._conn.execute(
            "SELECT m.*, c.agenda_hash FROM council_agenda_matches m LEFT JOIN council_agenda_classified c "
            "ON c.owner_id = m.owner_id AND c.ksinr = m.ksinr ORDER BY m.ksinr, m.owner_id")]

    def replace_match_rows(self, old: list[dict], new: list[dict]) -> None:
        """Put matches on another item: ``old`` goes, ``new`` comes, in one
        transaction — „Ö 7.1" → „Ö 8.1" while „Ö 8.1" → „Ö 9.1"."""
        with self._conn:
            self._conn.executemany(
                "DELETE FROM council_agenda_matches WHERE owner_id = ? AND ksinr = ? AND topic_id = ? "
                "AND item_number = ?", [(r["owner_id"], r["ksinr"], r["topic_id"], r["item_number"]) for r in old])
            self._conn.executemany(
                "INSERT OR IGNORE INTO council_agenda_matches (owner_id, ksinr, topic_id, item_number, matched_at, "
                "title, template_number) VALUES (:owner_id, :ksinr, :topic_id, :item_number, :matched_at, :title, "
                ":template_number)", new)

    def _classify_agendas_again(self, owner_id: int) -> None:
        """A new or changed topic: the watcher only looks at an agenda again
        when it changes, so its marks of this account go. It never looks at a
        past session, those marks have no reader.

        The matches stay until the watcher replaces them: "the agenda is out",
        the evening reminder and the result notice ask whether there is one.
        Deleted here, everybody who edited a topic got "the agenda is out" for
        sessions they knew, and no result of a session on the same day."""
        self._conn.execute("DELETE FROM council_agenda_classified WHERE owner_id = ?", (owner_id,))

    def has_agenda_match(self, owner_id: int, ksinr: int) -> bool:
        """Hat diese Nutzer*in für diese Sitzung schon einen Themen-Treffer?

        Design 30a: „Themen-Treffer gewinnt" — wer bereits gehört hat, WELCHER
        Tagesordnungspunkt ihn betrifft, braucht daneben nicht die Meldung, dass
        das Gremium überhaupt tagt.
        """
        return self._conn.execute(
            "SELECT 1 FROM council_agenda_matches WHERE owner_id = ? AND ksinr = ? LIMIT 1",
            (owner_id, ksinr),
        ).fetchone() is not None

    def agenda_matches_for_owner(self, owner_id: int, ksinrs: list[int]) -> dict[int, list[dict]]:
        """{ksinr: [{item_number, topic_name}]} für die „n TOPs zu deinen
        Themen"-Chips — nur eigene Themen, sortiert nach TOP-Nummer."""
        if not ksinrs:
            return {}
        placeholders = ",".join("?" for _ in ksinrs)
        rows = self._conn.execute(
            f"""SELECT m.ksinr, m.item_number, t.name AS topic_name
                FROM council_agenda_matches m
                JOIN topics t ON t.id = m.topic_id AND t.owner_id = m.owner_id
                WHERE m.owner_id = ? AND m.ksinr IN ({placeholders})
                ORDER BY m.ksinr, m.item_number""",
            (owner_id, *ksinrs),
        ).fetchall()
        out: dict[int, list[dict]] = {}
        for r in rows:
            out.setdefault(r["ksinr"], []).append(
                {"item_number": r["item_number"], "topic_name": r["topic_name"]}
            )
        return out

    def agenda_matches_by_topic(self, owner_id: int) -> dict[int, list[tuple[int, str]]]:
        """{topic_id: [(ksinr, item_number)]} — every agenda match of this
        account, per topic, for "Steht an" on the topic cards.

        Past sessions come along: which session is still ahead is only known to
        the council store. The table holds a few rows per session and account,
        so filtering there is cheaper than a second round trip here."""
        rows = self._conn.execute(
            """SELECT m.topic_id, m.ksinr, m.item_number
               FROM council_agenda_matches m
               JOIN topics t ON t.id = m.topic_id AND t.owner_id = m.owner_id
               WHERE m.owner_id = ?""",
            (owner_id,),
        ).fetchall()
        out: dict[int, list[tuple[int, str]]] = {}
        for r in rows:
            out.setdefault(r["topic_id"], []).append((r["ksinr"], r["item_number"]))
        return out

    def purge_stale_topic_matches(self, gueltige_ids: set[int]) -> int:
        """Treffer UND Gelesen-Marken wegräumen, deren Beschluss es nicht mehr gibt.

        Beschlüsse bekommen bei einer Neu-Extraktion neue IDs; die hier
        gespeicherten Verweise zeigen danach ins Leere. Auf Prod waren am
        15.08.2026 ALLE gespeicherten Treffer tot — der Zähler zeigte acht,
        die Suche fand null. Aufgeräumt wird beim Matching-Lauf, der ohnehin
        beide Datenbanken offen hat.

        `topic_hits_seen` muss mit: Diese Tabelle wurde nie aufgeräumt, also
        sammelte sie Marken auf gelöschte IDs — sie wuchs unbegrenzt und
        markierte nichts mehr. Wer sie stehen lässt, räumt nur die eine Hälfte
        des Problems weg und wundert sich, dass der „neu"-Zähler trotzdem
        springt.
        """
        alle = {r[0] for r in self._conn.execute(
            "SELECT DISTINCT decision_id FROM council_topic_matches")}
        alle |= {r[0] for r in self._conn.execute(
            "SELECT DISTINCT decision_id FROM topic_hits_seen")}
        tot = [d for d in alle if d not in gueltige_ids]
        if not tot:
            return 0
        with self._conn:
            for i in range(0, len(tot), 500):
                part = tot[i : i + 500]
                ph = ",".join("?" * len(part))
                self._conn.execute(
                    f"DELETE FROM council_topic_matches WHERE decision_id IN ({ph})", part)
                self._conn.execute(
                    f"DELETE FROM topic_hits_seen WHERE decision_id IN ({ph})", part)
        return len(tot)

    def topic_decision_counts(self, owner_id: int) -> dict[int, int]:
        """{topic_id: number of matched council decisions} for an owner's topics."""
        rows = self._conn.execute(
            "SELECT topic_id, COUNT(*) AS n FROM council_topic_matches WHERE owner_id = ? GROUP BY topic_id",
            (owner_id,)).fetchall()
        return {r["topic_id"]: r["n"] for r in rows}

    def get_all_owner_topics(self) -> dict[int, list[TopicRow]]:
        """Return {owner_id: [topics]} for all owners that have at least one topic."""
        rows = self._conn.execute(
            "SELECT id, owner_id, chat_id, name, description, created_at FROM topics ORDER BY owner_id, id"
        ).fetchall()
        result: dict[int, list[TopicRow]] = {}
        for r in rows:
            t = TopicRow(**dict(r))
            result.setdefault(t.owner_id, []).append(t)
        return result

    def get_all_owner_digests(self) -> list[dict]:
        """Zustell-Ziele für den Sitzungs-Cron: je Konto ein dict mit Kanal,
        Adressen und Themen.

        [{owner_id, delivery_channel, telegram_chat_id, email, display_name,
          push_tokens: [{token, platform}], topics: [TopicRow]}]

        Gremien-Abos stehen bewusst NICHT hier: Die bedient
        ``scripts/check_committees.py`` mit eigener Entprellung. Zwei Leser für
        dieselbe Sache hießen zwei Meldungen zur selben Sitzung.

        ``status = 'active'``: Ein gesperrtes oder noch unbestätigtes Konto
        bekommt keine Post — vorher lief die Zustellung auch dorthin.
        """
        rows = self._conn.execute(
            """SELECT wu.id AS owner_id, wu.delivery_channel, wu.telegram_chat_id,
                      wu.email, wu.display_name,
                      t.id, t.owner_id AS t_owner, t.chat_id, t.name, t.description, t.created_at
               FROM web_users wu
               JOIN topics t ON t.owner_id = wu.id
               WHERE wu.status = 'active'
               ORDER BY wu.id, t.id"""
        ).fetchall()
        owners: dict[int, dict] = {}
        for r in rows:
            o = owners.get(r["owner_id"])
            if o is None:
                o = {
                    "owner_id": r["owner_id"],
                    "delivery_channel": r["delivery_channel"],
                    "telegram_chat_id": r["telegram_chat_id"],
                    "email": r["email"],
                    "display_name": r["display_name"],
                    "push_tokens": [],
                    "topics": [],
                }
                owners[r["owner_id"]] = o
            o["topics"].append(TopicRow(
                id=r["id"], owner_id=r["t_owner"], chat_id=r["chat_id"],
                name=r["name"], description=r["description"], created_at=r["created_at"],
            ))
        self._attach_push_tokens(owners)  # each owner's registered push devices
        return list(owners.values())

    def add_topic(self, owner_id: int, name: str, description: str) -> TopicRow:
        now = datetime.utcnow().isoformat(timespec="seconds")
        # chat_id kept in sync as the owner's current Telegram target (0 if none),
        # purely for backward-compat; ownership is via owner_id.
        chat_row = self._conn.execute(
            "SELECT telegram_chat_id FROM web_users WHERE id = ?", (owner_id,)
        ).fetchone()
        chat_id = (chat_row[0] if chat_row and chat_row[0] is not None else 0)
        cur = self._conn.execute(
            "INSERT INTO topics (owner_id, chat_id, name, description, created_at) VALUES (?, ?, ?, ?, ?)",
            (owner_id, chat_id, name.strip(), description.strip(), now),
        )
        self._classify_agendas_again(owner_id)
        self._conn.commit()
        return TopicRow(id=neue_id(cur), owner_id=owner_id, chat_id=chat_id,
                        name=name, description=description, created_at=now)

    # Alles, was an EINEM Thema hängt. Wird ein Thema gelöscht, muss das hier
    # mit weg — sonst zählt der ungelesen-Zähler in der Seitenleiste Treffer
    # eines Themas weiter, das in keiner Liste mehr steht: Es gibt dann keine
    # Oberfläche mehr, über die man sie als gesehen markieren könnte, und die
    # Zahl bleibt für immer stehen. (Die Konto-Löschung war nie betroffen, die
    # geht über USER_OWNED_TABLES.)
    TOPIC_OWNED_TABLES: tuple[str, ...] = (
        "council_topic_matches",
        "council_topic_match_meta",
        "topic_hits_seen",
        "council_agenda_matches",
    )

    def delete_topic(self, topic_id: int) -> None:
        with self._conn:
            for table in self.TOPIC_OWNED_TABLES:
                self._conn.execute(f"DELETE FROM {table} WHERE topic_id = ?", (topic_id,))
            self._conn.execute("DELETE FROM topics WHERE id = ?", (topic_id,))

    def purge_orphaned_topic_rows(self) -> dict[str, int]:
        """Zeilen aufräumen, deren Thema es nicht mehr gibt — Altlast aus der
        Zeit, als `delete_topic` nur die Themenzeile entfernte. Idempotent."""
        weg: dict[str, int] = {}
        with self._conn:
            for table in self.TOPIC_OWNED_TABLES:
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE topic_id NOT IN (SELECT id FROM topics)"
                )
                if cur.rowcount:
                    weg[table] = cur.rowcount
        return weg

    def update_topic(self, topic_id: int, name: str, description: str) -> None:
        before = self._conn.execute(
            "SELECT owner_id, name, description FROM topics WHERE id = ?", (topic_id,)).fetchone()
        self._conn.execute(
            "UPDATE topics SET name = ?, description = ? WHERE id = ?",
            (name.strip(), description.strip(), topic_id),
        )
        if before and (before["name"], before["description"]) != (name.strip(), description.strip()):
            self._classify_agendas_again(before["owner_id"])
        self._conn.commit()

    # ---- committee subscriptions ----

    def subscribe(self, owner_id: int, committee_name: str) -> bool:
        now = datetime.utcnow().isoformat(timespec="seconds")
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO committee_subscriptions (owner_id, committee_name, created_at) VALUES (?, ?, ?)",
                    (owner_id, committee_name, now),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def unsubscribe(self, owner_id: int, committee_name: str) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM committee_subscriptions WHERE owner_id = ? AND committee_name = ?",
                (owner_id, committee_name),
            )
        return cur.rowcount > 0

    def move_subscriptions(self, renamed: dict[str, str]) -> int:
        """Carry subscriptions of a renamed committee over to its new name.

        Everything downstream compares committee names, so a subscription to
        the old name never matches a session again. ``renamed`` maps former
        name → today's; whoever already has the new one keeps a single row.
        Returns how many old rows were replaced."""
        moved = 0
        with self._conn:
            for old, new in renamed.items():
                self._conn.execute(
                    "INSERT OR IGNORE INTO committee_subscriptions (owner_id, committee_name, created_at) "
                    "SELECT owner_id, ?, created_at FROM committee_subscriptions WHERE committee_name = ?",
                    (new, old))
                moved += self._conn.execute(
                    "DELETE FROM committee_subscriptions WHERE committee_name = ?", (old,)).rowcount
        return moved

    def get_subscriptions(self, owner_id: int) -> list[str]:
        rows = self._conn.execute(
            "SELECT committee_name FROM committee_subscriptions WHERE owner_id = ? ORDER BY committee_name",
            (owner_id,),
        ).fetchall()
        return [r[0] for r in rows]

    # ---- Kalender-Abo (ICS) -------------------------------------------------

    def calendar_token(self, owner_id: int, create: bool = True) -> str | None:
        """Das Geheimnis hinter der Kalender-Adresse eines Kontos — beim ersten
        Abruf angelegt. Ein eigenes Token und kein Sitzungs-Token: Es steht in
        einer Adresse, die Kalender-Apps alle paar Stunden abrufen und die man
        auch mal weitergibt; erneuern darf es sich, ohne jemanden abzumelden."""
        row = self._conn.execute(
            "SELECT calendar_token FROM web_users WHERE id = ?", (owner_id,)
        ).fetchone()
        if row is None:
            return None
        if row[0]:
            return row[0]
        if not create:
            return None
        return self.rotate_calendar_token(owner_id)

    def rotate_calendar_token(self, owner_id: int) -> str:
        """Neue Adresse; die alte ist ab sofort ungültig."""
        token = secrets.token_urlsafe(24)
        with self._conn:
            self._conn.execute(
                "UPDATE web_users SET calendar_token = ? WHERE id = ?", (token, owner_id)
            )
        return token

    def user_by_calendar_token(self, token: str) -> dict | None:
        if not token:
            return None
        row = self._conn.execute(
            "SELECT * FROM web_users WHERE calendar_token = ?", (token,)
        ).fetchone()
        return dict(row) if row else None

    # ---- MCP-Schlüssel ------------------------------------------------------

    #: So viele Schlüssel darf ein Konto gleichzeitig haben. Einer je Agent
    #: reicht; mehr sind meist vergessene.
    MCP_TOKENS_MAX = 5
    #: Erkennungszeichen vorn am Schlüssel — wer ihn in einer Konfigdatei
    #: findet, weiß, wozu er gehört (und ein Geheimnis-Scanner auch).
    MCP_TOKEN_PRAEFIX = "rlmcp_"

    @staticmethod
    def _mcp_hash(token: str) -> str:
        import hashlib
        return hashlib.sha256(token.encode()).hexdigest()

    def list_mcp_tokens(self, owner_id: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, label, prefix, created, last_used, calls FROM mcp_tokens "
            "WHERE owner_id = ? ORDER BY id", (owner_id,)).fetchall()
        return [dict(r) for r in rows]

    def create_mcp_token(self, owner_id: int, label: str) -> tuple[dict, str] | None:
        """Legt einen Schlüssel an und gibt ``(zeile, klartext)`` zurück — oder
        ``None``, wenn das Konto schon ``MCP_TOKENS_MAX`` hat. Der Klartext
        existiert danach nirgends mehr."""
        token = self.MCP_TOKEN_PRAEFIX + secrets.token_urlsafe(32)
        jetzt = datetime.now(UTC).isoformat(timespec="seconds")
        with self._conn:
            n = self._conn.execute(
                "SELECT COUNT(*) FROM mcp_tokens WHERE owner_id = ?", (owner_id,)).fetchone()[0]
            if n >= self.MCP_TOKENS_MAX:
                return None
            cur = self._conn.execute(
                "INSERT INTO mcp_tokens (owner_id, label, token_hash, prefix, created) "
                "VALUES (?, ?, ?, ?, ?)",
                (owner_id, label, self._mcp_hash(token), token[:len(self.MCP_TOKEN_PRAEFIX) + 4],
                 jetzt))
        zeile = {"id": cur.lastrowid, "label": label,
                 "prefix": token[:len(self.MCP_TOKEN_PRAEFIX) + 4],
                 "created": jetzt, "last_used": None, "calls": 0}
        return zeile, token

    def delete_mcp_token(self, owner_id: int, token_id: int) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM mcp_tokens WHERE id = ? AND owner_id = ?", (token_id, owner_id))
        return cur.rowcount > 0

    def mcp_token_owner(self, token: str) -> tuple[int, int] | None:
        """``(token_id, owner_id)`` zu einem Klartext-Schlüssel, sonst ``None``.
        Verglichen wird über den Hash; ein Schlüssel ohne Präfix wird gar
        nicht erst gesucht."""
        if not token or not token.startswith(self.MCP_TOKEN_PRAEFIX) or len(token) > 200:
            return None
        row = self._conn.execute(
            "SELECT id, owner_id FROM mcp_tokens WHERE token_hash = ?",
            (self._mcp_hash(token),)).fetchone()
        return (int(row[0]), int(row[1])) if row else None

    def mcp_token_label(self, token_id: int) -> str:
        row = self._conn.execute("SELECT label FROM mcp_tokens WHERE id = ?", (token_id,)).fetchone()
        return str(row[0]) if row else "Schlüssel"

    def touch_mcp_token(self, token_id: int, anzahl: int = 1) -> bool:
        """Zählt Aufrufe und setzt ``last_used`` — best-effort und ohne auf
        eine Schreibsperre zu warten (dieselbe Begründung wie beim
        Sitzungs-Zähler in ``app.deps``). Gibt zurück, ob geschrieben wurde."""
        self._conn.execute("PRAGMA busy_timeout=0")
        try:
            with self._conn:
                self._conn.execute(
                    "UPDATE mcp_tokens SET calls = calls + ?, last_used = ? WHERE id = ?",
                    (anzahl, datetime.now(UTC).isoformat(timespec="seconds"), token_id))
            return True
        except sqlite3.Error:
            return False
        finally:
            self._conn.execute("PRAGMA busy_timeout=5000")

    # ---- MCP-Aufrufe (Auswertung) -------------------------------------------

    #: So lange bleibt der Suchtext stehen; die Zeile selbst ein Jahr.
    MCP_QUERY_TAGE = 90
    MCP_CALL_TAGE = 365

    def record_mcp_calls(self, zeilen: list[dict]) -> bool:
        """Einen Stapel Aufrufe schreiben — ohne auf eine Schreibsperre zu
        warten (wie ``touch_mcp_token``). ``False`` heißt: nichts geschrieben,
        der Aufrufer behält den Stapel und versucht es später."""
        if not zeilen:
            return True
        self._conn.execute("PRAGMA busy_timeout=0")
        try:
            with self._conn:
                self._conn.executemany(
                    # Calls wait in memory; an account may be gone by now, and
                    # its search text must not come back after the deletion.
                    "INSERT INTO mcp_calls (ts, owner_id, source, client, tool, outcome, "
                    "duration_ms, args, arg_values, query, result_count) SELECT :ts, :owner_id, "
                    ":source, :client, :tool, :outcome, :duration_ms, :args, :arg_values, :query, "
                    ":result_count WHERE :owner_id IS NULL "
                    "OR EXISTS (SELECT 1 FROM web_users WHERE id = :owner_id)",
                    [{"arg_values": None, **z} for z in zeilen])
            return True
        except sqlite3.Error:
            return False
        finally:
            self._conn.execute("PRAGMA busy_timeout=5000")

    def purge_mcp_calls(self, jetzt: datetime | None = None) -> None:
        """Suchtexte und Argumentwerte nach 90 Tagen leeren, Zeilen nach einem
        Jahr löschen."""
        jetzt = jetzt or datetime.now(UTC)
        with self._conn:
            self._conn.execute(
                "UPDATE mcp_calls SET query = NULL, arg_values = NULL "
                "WHERE (query IS NOT NULL OR arg_values IS NOT NULL) AND ts < ?",
                (self._iso(jetzt - timedelta(days=self.MCP_QUERY_TAGE)),))
            self._conn.execute("DELETE FROM mcp_calls WHERE ts < ?",
                               (self._iso(jetzt - timedelta(days=self.MCP_CALL_TAGE)),))

    def mcp_auswertung(self, tage: int = 30) -> dict:
        """Wie Agenten den MCP-Server benutzen — für das Admin-Panel.

        Eine **Sitzung** ist eine Folge von Aufrufen derselben Verbindung
        (``source``) ohne Pause über 30 Minuten; Abfolgen werden innerhalb
        einer Sitzung gezählt, nie über ihre Grenze hinweg."""
        seit = self._iso(datetime.now(UTC) - timedelta(days=tage))
        rows = [dict(r) for r in self._conn.execute(
            "SELECT c.ts, c.owner_id, c.source, c.client, c.tool, c.outcome, c.duration_ms, "
            "c.args, c.query, c.result_count FROM mcp_calls c WHERE c.ts >= ? ORDER BY c.ts",
            (seit,))]

        def median(werte: list[int]) -> int | None:
            if not werte:
                return None
            w = sorted(werte)
            return w[len(w) // 2]

        def rangliste(zaehler: dict[str, int], n: int) -> list[dict]:
            return [{"key": k, "n": v} for k, v in
                    sorted(zaehler.items(), key=lambda kv: (-kv[1], kv[0]))[:n]]

        tage_n: dict[str, int] = {}
        werkzeuge: dict[str, dict] = {}
        clients: dict[str, int] = {}
        konten: dict[int, dict] = {}
        anfragen: dict[str, dict] = {}
        filter_n: dict[str, int] = {}
        uebergaenge: dict[str, int] = {}
        einstiege: dict[str, int] = {}
        letzte: dict[str, tuple[datetime, str]] = {}
        sitzungen = 0
        sitzungslaengen: list[int] = []
        laenge: dict[str, int] = {}
        for r in rows:
            zeit = datetime.fromisoformat(r["ts"])
            tage_n[r["ts"][:10]] = tage_n.get(r["ts"][:10], 0) + 1
            w = werkzeuge.setdefault(r["tool"], {"key": r["tool"], "n": 0, "errors": 0,
                                                 "empty": 0, "ms": []})
            w["n"] += 1
            w["ms"].append(int(r["duration_ms"]))
            if r["outcome"] != "ok":
                w["errors"] += 1
            if r["result_count"] == 0:
                w["empty"] += 1
            clients[r["client"]] = clients.get(r["client"], 0) + 1
            k = konten.setdefault(r["owner_id"], {"owner_id": r["owner_id"], "n": 0,
                                                  "last": r["ts"], "clients": set()})
            k["n"] += 1
            k["last"] = r["ts"]
            k["clients"].add(r["client"])
            for name in json.loads(r["args"] or "[]"):
                filter_n[f"{r['tool']}.{name}"] = filter_n.get(f"{r['tool']}.{name}", 0) + 1
            if r["query"]:
                a = anfragen.setdefault(r["query"].lower(), {"query": r["query"], "n": 0,
                                                             "empty": 0})
                a["n"] += 1
                if r["result_count"] == 0:
                    a["empty"] += 1
            vorher = letzte.get(r["source"])
            if vorher is None or zeit - vorher[0] > timedelta(minutes=30):
                if vorher is not None:
                    sitzungslaengen.append(laenge[r["source"]])
                sitzungen += 1
                laenge[r["source"]] = 0
                einstiege[r["tool"]] = einstiege.get(r["tool"], 0) + 1
            else:
                schritt = f"{vorher[1]} → {r['tool']}"
                uebergaenge[schritt] = uebergaenge.get(schritt, 0) + 1
            laenge[r["source"]] += 1
            letzte[r["source"]] = (zeit, r["tool"])
        sitzungslaengen.extend(laenge.values())

        namen: dict[int, dict] = {}
        if konten:
            platz = ",".join("?" * len(konten))
            for z in self._conn.execute(
                    f"SELECT id, email, display_name FROM web_users WHERE id IN ({platz})",
                    list(konten)):
                namen[int(z["id"])] = dict(z)
        suchen = [r for r in rows if r["tool"] == "search_decisions"]
        return {
            "days": tage,
            "calls": len(rows),
            "accounts": len(konten),
            "sessions": sitzungen,
            "calls_per_session": median(sitzungslaengen),
            "errors": sum(1 for r in rows if r["outcome"] != "ok"),
            "searches": len(suchen),
            "empty_searches": sum(1 for r in suchen if r["result_count"] == 0),
            "p50_ms": median([int(r["duration_ms"]) for r in rows]),
            "per_day": [{"day": d, "n": n} for d, n in sorted(tage_n.items())],
            "tools": [{"key": w["key"], "n": w["n"], "errors": w["errors"], "empty": w["empty"],
                       "p50_ms": median(w["ms"])}
                      for w in sorted(werkzeuge.values(), key=lambda w: -w["n"])],
            "clients": rangliste(clients, 20),
            "accounts_list": [
                {"owner_id": k["owner_id"],
                 "email": namen.get(k["owner_id"], {}).get("email"),
                 "display_name": namen.get(k["owner_id"], {}).get("display_name"),
                 "n": k["n"], "last": k["last"], "clients": sorted(k["clients"])}
                for k in sorted(konten.values(), key=lambda k: -k["n"])[:50]],
            "entries": rangliste(einstiege, 10),
            "transitions": rangliste(uebergaenge, 15),
            "arguments": rangliste(filter_n, 20),
            "queries": [{"query": a["query"], "n": a["n"], "empty": a["empty"]}
                        for a in sorted(anfragen.values(), key=lambda a: (-a["n"], a["query"]))[:50]],
            "empty_queries": [{"query": a["query"], "n": a["empty"], "empty": a["empty"]}
                              for a in sorted(anfragen.values(), key=lambda a: (-a["empty"], a["query"]))
                              if a["empty"] > 0][:30],
        }

    # ---- MCP über OAuth ---------------------------------------------------
    #
    # Die Protokoll-Regeln (was gültig ist, wie lange, wer darf) stehen im
    # Router ``web/backend/app/routers/mcp_oauth.py``. Hier nur das Speichern:
    # Jedes Geheimnis liegt als SHA-256, nie im Klartext.

    #: So viele verbundene Agenten darf ein Konto gleichzeitig haben.
    MCP_GRANTS_MAX = 10
    #: So viele nicht freigegebene CIMD-Steckbriefe hält der Zwischenspeicher
    #: höchstens vor — sonst könnte jeder anonyme Aufruf die Tabelle endlos füllen.
    MCP_CIMD_CACHE_MAX = 500
    MCP_ACCESS_PRAEFIX = "rloat_"
    MCP_REFRESH_PRAEFIX = "rlort_"

    @staticmethod
    def _iso(zeit: datetime) -> str:
        return zeit.astimezone(UTC).isoformat(timespec="seconds")

    def get_mcp_oauth_client(self, client_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM mcp_oauth_clients WHERE client_id = ?", (client_id,)).fetchone()
        if not row:
            return None
        zeile = dict(row)
        zeile["redirect_uris"] = json.loads(zeile["redirect_uris"])
        return zeile

    def _pflege_cimd_cache(self, jetzt: datetime, *, cimd_ttl: timedelta,
                           behalten: str | None = None) -> None:
        """Ohne eigene Transaktion — der Aufrufer hält sie.

        Räumt abgelaufene ungenutzte CIMD-Steckbriefe weg und kappt die Zahl
        der nicht freigegebenen CIMD-Einträge hart auf ``MCP_CIMD_CACHE_MAX``
        (älteste zuerst raus). Clients mit aktiver Freigabe oder offenem Code
        bleiben immer stehen.
        """
        self._conn.execute(
            "DELETE FROM mcp_oauth_clients "
            "WHERE kind = 'cimd' AND COALESCE(fetched, created) < ? "
            "AND client_id NOT IN (SELECT client_id FROM mcp_oauth_grants) "
            "AND client_id NOT IN (SELECT client_id FROM mcp_oauth_codes)",
            (self._iso(jetzt - cimd_ttl),),
        )
        self._conn.execute(
            "DELETE FROM mcp_oauth_clients WHERE client_id IN ("
            "  SELECT client_id FROM mcp_oauth_clients "
            "  WHERE kind = 'cimd' "
            "    AND client_id NOT IN (SELECT client_id FROM mcp_oauth_grants) "
            "    AND client_id NOT IN (SELECT client_id FROM mcp_oauth_codes) "
            "  ORDER BY (client_id = ?) DESC, COALESCE(fetched, created) DESC, rowid DESC "
            "  LIMIT -1 OFFSET ?"
            ")",
            (behalten or "", max(0, self.MCP_CIMD_CACHE_MAX)),
        )

    def save_mcp_oauth_client(self, client_id: str, kind: str, client_name: str,
                              redirect_uris: list[str], *, fetched: bool = False,
                              cimd_ttl: timedelta = timedelta(hours=24)) -> None:
        """Legt einen Client an oder ersetzt ihn (CIMD: frisch abgerufen)."""
        now = datetime.now(UTC)
        jetzt = self._iso(now)
        with self._conn:
            self._conn.execute(
                "INSERT INTO mcp_oauth_clients (client_id, kind, client_name, redirect_uris, "
                "created, fetched) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(client_id) DO UPDATE SET client_name = excluded.client_name, "
                "redirect_uris = excluded.redirect_uris, fetched = excluded.fetched",
                (client_id, kind, client_name, json.dumps(redirect_uris), jetzt,
                 jetzt if fetched else None))
            if kind == "cimd":
                self._pflege_cimd_cache(now, cimd_ttl=cimd_ttl, behalten=client_id)

    def count_mcp_oauth_clients_since(self, seit: datetime) -> int:
        return int(self._conn.execute(
            "SELECT COUNT(*) FROM mcp_oauth_clients WHERE kind = 'dcr' AND created >= ?",
            (self._iso(seit),)).fetchone()[0])

    def purge_mcp_oauth(self, jetzt: datetime | None = None, *,
                        cimd_ttl: timedelta = timedelta(hours=24)) -> None:
        """Räumt auf: abgelaufene Codes, verfallene Freigaben, sowie ungenutzte
        DCR- und CIMD-Clients nach Ablauf ihrer Lebensdauer (und kappt den
        CIMD-Zwischenspeicher auf ``MCP_CIMD_CACHE_MAX``)."""
        jetzt = jetzt or datetime.now(UTC)
        j = self._iso(jetzt)
        with self._conn:
            self._conn.execute("DELETE FROM mcp_oauth_codes WHERE expires < ?",
                               (self._iso(jetzt - timedelta(hours=1)),))
            # Verfallen — oder freigegeben, aber der Code nie eingelöst.
            alte = [r[0] for r in self._conn.execute(
                "SELECT id FROM mcp_oauth_grants WHERE refresh_expires < ? "
                "OR (refresh_hash IS NULL AND created < ?)",
                (j, self._iso(jetzt - timedelta(hours=1))))]
            for gid in alte:
                self._loesche_grant(gid)
            self._conn.execute(
                "DELETE FROM mcp_oauth_clients WHERE kind = 'dcr' AND created < ? "
                "AND client_id NOT IN (SELECT client_id FROM mcp_oauth_grants) "
                "AND client_id NOT IN (SELECT client_id FROM mcp_oauth_codes)",
                (self._iso(jetzt - timedelta(days=1)),))
            self._pflege_cimd_cache(jetzt, cimd_ttl=cimd_ttl)

    def _loesche_grant(self, grant_id: int) -> None:
        """Ohne eigene Transaktion — der Aufrufer hält sie."""
        self._conn.execute("DELETE FROM mcp_oauth_grants WHERE id = ?", (grant_id,))
        self._conn.execute("DELETE FROM mcp_oauth_retired WHERE grant_id = ?", (grant_id,))
        self._conn.execute("DELETE FROM mcp_oauth_codes WHERE grant_id = ?", (grant_id,))

    def count_mcp_oauth_grants(self, owner_id: int, ohne_client: str | None = None) -> int:
        return int(self._conn.execute(
            "SELECT COUNT(*) FROM mcp_oauth_grants WHERE owner_id = ? AND client_id IS NOT ?",
            (owner_id, ohne_client)).fetchone()[0])

    def create_mcp_oauth_code(self, *, owner_id: int, client_id: str, client_name: str,
                              redirect_uri: str, redirect_host: str, code_challenge: str,
                              scope: str, resource: str, token_version: int,
                              gueltig: timedelta) -> str:
        """Legt die Freigabe an und gibt den Autorisierungscode zurück.

        Eine frühere Freigabe desselben Kontos für denselben Client fällt dabei
        weg — wer neu verbindet, will nicht zwei Einträge in der Liste, und die
        alten Tokens sollen nicht weiterleben."""
        code = secrets.token_urlsafe(32)
        jetzt = datetime.now(UTC)
        with self._conn:
            for (gid,) in self._conn.execute(
                    "SELECT id FROM mcp_oauth_grants WHERE owner_id = ? AND client_id = ?",
                    (owner_id, client_id)).fetchall():
                self._loesche_grant(gid)
            cur = self._conn.execute(
                "INSERT INTO mcp_oauth_grants (owner_id, client_id, client_name, redirect_host, "
                "scope, resource, token_version, created) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (owner_id, client_id, client_name, redirect_host, scope, resource, token_version,
                 self._iso(jetzt)))
            self._conn.execute(
                "INSERT INTO mcp_oauth_codes (code_hash, owner_id, grant_id, client_id, "
                "redirect_uri, code_challenge, resource, expires) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (self._mcp_hash(code), owner_id, cur.lastrowid, client_id, redirect_uri,
                 code_challenge, resource, self._iso(jetzt + gueltig)))
        return code

    def take_mcp_oauth_code(self, code: str) -> dict | None:
        """Den Code einlösen: gibt seine Zeile zurück und markiert ihn als
        benutzt — in EINER Transaktion, damit zwei gleichzeitige Einlösungen
        nicht beide durchgehen. ``used`` in der Rückgabe sagt, ob er vorher
        schon benutzt war."""
        if not code or len(code) > 200:
            return None
        with self._write_lock():
            row = self._conn.execute(
                "SELECT * FROM mcp_oauth_codes WHERE code_hash = ?",
                (self._mcp_hash(code),)).fetchone()
            if not row:
                return None
            self._conn.execute("UPDATE mcp_oauth_codes SET used = 1 WHERE code_hash = ?",
                               (row["code_hash"],))
        return dict(row)

    def revoke_mcp_oauth_grant(self, grant_id: int, owner_id: int | None = None) -> bool:
        with self._conn:
            row = self._conn.execute(
                "SELECT owner_id FROM mcp_oauth_grants WHERE id = ?", (grant_id,)).fetchone()
            if not row or (owner_id is not None and row[0] != owner_id):
                return False
            self._loesche_grant(grant_id)
        return True

    def get_mcp_oauth_grant(self, grant_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM mcp_oauth_grants WHERE id = ?", (grant_id,)).fetchone()
        return dict(row) if row else None

    def issue_mcp_oauth_tokens(self, grant_id: int, *, access_ttl: timedelta,
                               refresh_ttl: timedelta,
                               alter_refresh: str | None = None) -> tuple[str, str] | None:
        """Neues Token-Paar für eine Freigabe; das alte gilt ab sofort nicht
        mehr, sein Erneuerungs-Token wandert zu den abgelösten.

        Mit ``alter_refresh`` nur dann, wenn das noch das aktuelle ist — so
        gewinnt von zwei gleichzeitigen Erneuerungen genau eine."""
        access = self.MCP_ACCESS_PRAEFIX + secrets.token_urlsafe(32)
        refresh = self.MCP_REFRESH_PRAEFIX + secrets.token_urlsafe(32)
        jetzt = datetime.now(UTC)
        with self._write_lock():
            row = self._conn.execute(
                "SELECT owner_id, refresh_hash FROM mcp_oauth_grants WHERE id = ?",
                (grant_id,)).fetchone()
            if not row:
                return None
            if alter_refresh is not None and row["refresh_hash"] != self._mcp_hash(alter_refresh):
                return None
            if row["refresh_hash"]:
                self._conn.execute(
                    "INSERT OR IGNORE INTO mcp_oauth_retired (refresh_hash, grant_id, owner_id, "
                    "retired) VALUES (?, ?, ?, ?)",
                    (row["refresh_hash"], grant_id, row["owner_id"], self._iso(jetzt)))
            self._conn.execute(
                "UPDATE mcp_oauth_grants SET access_hash = ?, access_expires = ?, "
                "refresh_hash = ?, refresh_expires = ? WHERE id = ?",
                (self._mcp_hash(access), self._iso(jetzt + access_ttl), self._mcp_hash(refresh),
                 self._iso(jetzt + refresh_ttl), grant_id))
        return access, refresh

    def mcp_oauth_grant_by_refresh(self, token: str) -> tuple[dict | None, int | None]:
        """``(freigabe, None)`` für ein gültiges Erneuerungs-Token,
        ``(None, grant_id)`` für ein schon abgelöstes, sonst ``(None, None)``."""
        if not token or not token.startswith(self.MCP_REFRESH_PRAEFIX) or len(token) > 200:
            return None, None
        h = self._mcp_hash(token)
        row = self._conn.execute(
            "SELECT * FROM mcp_oauth_grants WHERE refresh_hash = ?", (h,)).fetchone()
        if row:
            return dict(row), None
        alt = self._conn.execute(
            "SELECT grant_id FROM mcp_oauth_retired WHERE refresh_hash = ?", (h,)).fetchone()
        return None, (int(alt[0]) if alt else None)

    def mcp_oauth_grant_by_access(self, token: str) -> dict | None:
        """Die Freigabe zu einem Zugangs-Token — ob es abgelaufen ist, prüft
        der Aufrufer (``access_expires``)."""
        if not token or not token.startswith(self.MCP_ACCESS_PRAEFIX) or len(token) > 200:
            return None
        row = self._conn.execute(
            "SELECT * FROM mcp_oauth_grants WHERE access_hash = ?",
            (self._mcp_hash(token),)).fetchone()
        return dict(row) if row else None

    def revoke_mcp_oauth_token(self, token: str) -> bool:
        """RFC 7009: Zugangs- oder Erneuerungs-Token → die Freigabe fällt."""
        g = self.mcp_oauth_grant_by_access(token)
        if g is None:
            g, _ = self.mcp_oauth_grant_by_refresh(token)
        return g is not None and self.revoke_mcp_oauth_grant(int(g["id"]))

    def list_mcp_oauth_grants(self, owner_id: int) -> list[dict]:
        """Verbundene Agenten. Eine Freigabe, deren Code nie eingelöst wurde,
        steht nicht in der Liste — da ist (noch) nichts verbunden."""
        rows = self._conn.execute(
            "SELECT id, client_name, client_id, redirect_host, created, last_used, calls "
            "FROM mcp_oauth_grants WHERE owner_id = ? AND refresh_hash IS NOT NULL ORDER BY id",
            (owner_id,)).fetchall()
        return [dict(r) for r in rows]

    def touch_mcp_oauth_grant(self, grant_id: int, anzahl: int = 1) -> bool:
        """Wie ``touch_mcp_token``: best-effort, ohne auf die Sperre zu warten."""
        self._conn.execute("PRAGMA busy_timeout=0")
        try:
            with self._conn:
                self._conn.execute(
                    "UPDATE mcp_oauth_grants SET calls = calls + ?, last_used = ? WHERE id = ?",
                    (anzahl, datetime.now(UTC).isoformat(timespec="seconds"), grant_id))
            return True
        except sqlite3.Error:
            return False
        finally:
            self._conn.execute("PRAGMA busy_timeout=5000")

    def get_all_subscriptions(self) -> dict[int, list[str]]:
        """Return {owner_id: [committee_name]} for all owners with subscriptions."""
        rows = self._conn.execute(
            "SELECT owner_id, committee_name FROM committee_subscriptions ORDER BY owner_id, committee_name"
        ).fetchall()
        result: dict[int, list[str]] = {}
        for r in rows:
            result.setdefault(r[0], []).append(r[1])
        return result

    def get_subscription_targets(self) -> dict[int, dict]:
        """Return {owner_id: {delivery_channel, telegram_chat_id, email, push_tokens}}
        for all owners that have ≥1 committee subscription — delivery info for the crons.

        Nur aktive Konten (wie ``get_topic_owners``): Für ein gesperrtes oder
        unbestätigtes Konto reihte der Gremien-Cron sonst Meldungen ein, die
        nie jemand zustellen durfte — sie lagen ohne Versuchszähler für immer
        in der Warteschlange."""
        rows = self._conn.execute(
            """SELECT DISTINCT wu.id AS owner_id, wu.delivery_channel,
                      wu.telegram_chat_id, wu.email
               FROM committee_subscriptions cs JOIN web_users wu ON wu.id = cs.owner_id
               WHERE wu.status = 'active'"""
        ).fetchall()
        targets = {r["owner_id"]: dict(r) for r in rows}
        self._attach_push_tokens(targets)
        return targets

    # ---- Passkeys zum Anmelden (WebAuthn) ------------------------------------
    # Geprüft wird in web/backend/app/passkeys.py; hier liegen nur Schlüssel,
    # Zähler und die offenen Challenges.

    def put_webauthn_challenge(self, challenge: str, purpose: str, expires_at: str,
                               owner_id: int | None = None, payload: dict | None = None) -> None:
        """Eine Challenge merken — und dabei die abgelaufenen wegräumen, damit
        die Tabelle ohne eigenen Cron klein bleibt."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute("DELETE FROM webauthn_challenges WHERE expires_at < ?", (now,))
            self._conn.execute(
                "INSERT INTO webauthn_challenges (challenge, purpose, owner_id, payload, expires_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (challenge, purpose, owner_id, json.dumps(payload or {}), expires_at))

    def take_webauthn_challenge(self, challenge: str, purpose: str, now: str) -> dict | None:
        """Genau einmal einlösbar: Gelesen wird beim Löschen. Abgelaufen oder
        für einen anderen Zweck ausgestellt heißt ``None`` — und auch dann ist
        sie weg, ein zweiter Versuch mit derselben Challenge scheitert ebenso."""
        with self._conn:
            row = self._conn.execute(
                "SELECT purpose, owner_id, payload, expires_at FROM webauthn_challenges WHERE challenge = ?",
                (challenge,)).fetchone()
            # Nur wer die Zeile tatsächlich löscht, hat sie eingelöst — zwei
            # gleichzeitige Versuche können sie beide lesen, aber nur einer löschen.
            weg = self._conn.execute("DELETE FROM webauthn_challenges WHERE challenge = ?",
                                     (challenge,)).rowcount
        if not row or weg != 1 or row["purpose"] != purpose or row["expires_at"] < now:
            return None
        return {"owner_id": row["owner_id"], "payload": json.loads(row["payload"] or "{}")}

    def add_web_passkey(self, owner_id: int, credential_id: str, public_key: str, sign_count: int,
                        user_handle: str, transports: list[str] | None = None, backed_up: bool = False,
                        label: str = "") -> int:
        """``sqlite3.IntegrityError``, wenn es den Passkey schon gibt (bei
        einem Konto, gleich welchem)."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO web_passkeys (owner_id, credential_id, public_key, sign_count, user_handle, "
                "transports, backed_up, label, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (owner_id, credential_id, public_key, int(sign_count), user_handle,
                 ",".join(transports or []), 1 if backed_up else 0, (label or "")[:60], now))
        return neue_id(cur)

    def get_web_passkey(self, credential_id: str) -> dict | None:
        row = self._conn.execute("SELECT * FROM web_passkeys WHERE credential_id = ?",
                                 (credential_id,)).fetchone()
        return dict(row) if row else None

    def list_web_passkeys(self, owner_id: int) -> list[dict]:
        return [dict(r) for r in self._conn.execute(
            "SELECT * FROM web_passkeys WHERE owner_id = ? ORDER BY id", (owner_id,))]

    def passkey_user_handle(self, owner_id: int) -> str:
        """Die Kennung, unter der ein Gerät die Passkeys dieses Kontos ablegt
        (Base64url). Hat das Konto schon einen, dieselbe wie dort; sonst die,
        die auch die Notiz-Passkeys benutzen (``lib/notiz-passkey.ts``,
        ``nutzerKennung``) — so ersetzt ein neuer Passkey auf einem Gerät nie
        still einen alten, sondern das Gerät meldet ihn als schon vorhanden."""
        import base64
        import hashlib
        row = self._conn.execute("SELECT user_handle FROM web_passkeys WHERE owner_id = ? ORDER BY id LIMIT 1",
                                 (owner_id,)).fetchone()
        if row:
            return row["user_handle"]
        roh = hashlib.sha256(f"ratslotse-notizen|{int(owner_id)}".encode()).digest()[:16]
        return base64.urlsafe_b64encode(roh).rstrip(b"=").decode()

    def touch_web_passkey(self, passkey_id: int, sign_count: int, backed_up: bool) -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "UPDATE web_passkeys SET sign_count = ?, backed_up = ?, last_used_at = ? WHERE id = ?",
                (int(sign_count), 1 if backed_up else 0, now, passkey_id))

    def delete_web_passkey(self, owner_id: int, passkey_id: int) -> str:
        """``ok``, ``fehlt`` oder ``letzter``: Ohne Passwort und ohne Apple ist
        der letzte Passkey der einzige Weg ins Konto — der bleibt."""
        with self._conn:
            if not self._conn.execute("SELECT 1 FROM web_passkeys WHERE owner_id = ? AND id = ?",
                                      (owner_id, passkey_id)).fetchone():
                return "fehlt"
            u = self._conn.execute("SELECT password_set, apple_sub FROM web_users WHERE id = ?",
                                   (owner_id,)).fetchone()
            andere = self._conn.execute("SELECT COUNT(*) FROM web_passkeys WHERE owner_id = ? AND id != ?",
                                        (owner_id, passkey_id)).fetchone()[0]
            if not andere and u and not u["password_set"] and not u["apple_sub"]:
                return "letzter"
            self._conn.execute("DELETE FROM web_passkeys WHERE owner_id = ? AND id = ?", (owner_id, passkey_id))
        return "ok"

    def delete_web_passkeys(self, owner_id: int) -> int:
        """Alle Passkeys eines Kontos — wenn die Besitzerin der Adresse ein
        unbestätigtes Konto zurückholt, das ein Fremder angelegt hat."""
        with self._conn:
            return self._conn.execute("DELETE FROM web_passkeys WHERE owner_id = ?", (owner_id,)).rowcount

    def set_password_set(self, user_id: int, gesetzt: bool) -> None:
        """``password_set = 0``: Das Konto hat kein selbst gewähltes Passwort
        (Apple oder Passkey); im Hash steht ein Zufallswert."""
        with self._conn:
            self._conn.execute("UPDATE web_users SET password_set = ? WHERE id = ?",
                               (1 if gesetzt else 0, user_id))

    def has_sign_in(self, user_id: int) -> bool:
        """Can anybody sign in to this account? ``False`` for one that only
        follows topics by mail (``routers/follow.py``): no password, no Apple
        ID, no passkey. Resetting the password turns it into an ordinary one."""
        row = self._conn.execute(
            "SELECT COALESCE(password_set, 1) = 1 OR apple_sub IS NOT NULL OR EXISTS("
            "  SELECT 1 FROM web_passkeys WHERE owner_id = web_users.id) "
            "FROM web_users WHERE id = ?", (user_id,)).fetchone()
        return bool(row and row[0])

    # ---- verschlüsselte Notizen ---------------------------------------------
    # Der Server speichert und liefert nur Blobs (docs/plan-notizen-verschluesselt.md).

    def get_note_keys(self, owner_id: int) -> dict | None:
        row = self._conn.execute("SELECT * FROM note_keys WHERE owner_id = ?", (owner_id,)).fetchone()
        return dict(row) if row else None

    def create_note_keys(self, owner_id: int, keys: dict, passkey: dict | None = None) -> bool:
        """Beim Einrichten — mit Passphrase, mit Passkey oder beidem; fehlende
        Verpackungen stehen als leere Zeichenkette. ``False``, wenn schon
        Schlüssel da sind — die überschreibt nur, wer vorher ausdrücklich neu
        anfängt. Schlüssel und erster Passkey entstehen zusammen oder gar nicht.
        Die ``key_version`` vergibt der Server: höher als jede frühere."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            r = self._conn.execute("SELECT last_version FROM note_key_versions WHERE owner_id = ?",
                                   (owner_id,)).fetchone()
            version = max(int(keys["key_version"]), (r[0] if r else 0) + 1)
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO note_keys (owner_id, key_version, kdf, iterations, salt, "
                "wrapped_passphrase, wrapped_recovery, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (owner_id, version, keys["kdf"], keys["iterations"], keys["salt"],
                 keys.get("wrapped_passphrase") or "", keys.get("wrapped_recovery") or "", now, now))
            if cur.rowcount != 1:
                return False
            self._conn.execute(
                "INSERT INTO note_key_versions (owner_id, last_version) VALUES (?, ?) "
                "ON CONFLICT(owner_id) DO UPDATE SET last_version = excluded.last_version", (owner_id, version))
            if passkey:
                self._passkey_einfuegen(owner_id, passkey, now)
        return True

    def _passkey_einfuegen(self, owner_id: int, pk: dict, now: str) -> None:
        self._conn.execute(
            "INSERT INTO note_passkeys (owner_id, credential_id, prf_salt, wrapped_key, label, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(owner_id, credential_id) DO UPDATE SET "
            "prf_salt = excluded.prf_salt, wrapped_key = excluded.wrapped_key, label = excluded.label",
            (owner_id, pk["credential_id"], pk["prf_salt"], pk["wrapped_key"], pk.get("label") or "", now))

    def get_note_passkeys(self, owner_id: int) -> list[dict]:
        return [dict(r) for r in self._conn.execute(
            "SELECT id, credential_id, prf_salt, wrapped_key, label, created_at FROM note_passkeys "
            "WHERE owner_id = ? ORDER BY id", (owner_id,))]

    def add_note_passkey(self, owner_id: int, passkey: dict) -> bool:
        """Ein weiterer Passkey für denselben Datenschlüssel. ``False`` ohne
        eingerichtete Schlüssel. Derselbe Passkey ein zweites Mal ersetzt
        seine alte Verpackung."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            if not self._conn.execute("SELECT 1 FROM note_keys WHERE owner_id = ?", (owner_id,)).fetchone():
                return False
            self._passkey_einfuegen(owner_id, passkey, now)
        return True

    def delete_note_passkey(self, owner_id: int, passkey_id: int) -> str:
        """``ok``, ``fehlt`` oder ``letzter``: Der letzte Weg zu den Notizen
        wird nicht gelöscht — ohne ihn wären sie für immer verschlossen."""
        with self._conn:
            if not self._conn.execute("SELECT 1 FROM note_passkeys WHERE owner_id = ? AND id = ?",
                                      (owner_id, passkey_id)).fetchone():
                return "fehlt"
            k = self._conn.execute("SELECT wrapped_passphrase, wrapped_recovery FROM note_keys WHERE owner_id = ?",
                                   (owner_id,)).fetchone()
            andere = self._conn.execute("SELECT COUNT(*) FROM note_passkeys WHERE owner_id = ? AND id != ?",
                                        (owner_id, passkey_id)).fetchone()[0]
            if not andere and not (k and (k["wrapped_passphrase"] or k["wrapped_recovery"])):
                return "letzter"
            self._conn.execute("DELETE FROM note_passkeys WHERE owner_id = ? AND id = ?", (owner_id, passkey_id))
        return "ok"

    def set_note_recovery(self, owner_id: int, key_version: int, wrapped_recovery: str) -> bool:
        """Notfall-Code nachträglich (oder neu): nur die Verpackung wechselt."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "UPDATE note_keys SET wrapped_recovery = ?, updated_at = ? WHERE owner_id = ? AND key_version = ?",
                (wrapped_recovery, now, owner_id, key_version))
        return cur.rowcount == 1

    def rewrap_note_keys(self, owner_id: int, key_version: int, *, kdf: str, iterations: int, salt: str,
                         wrapped_passphrase: str) -> bool:
        """Neue Passphrase: Nur die Verpackung wechselt, der Datenschlüssel und
        damit jede Notiz bleibt, wie sie ist. ``False`` bei fremder Version."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "UPDATE note_keys SET kdf = ?, iterations = ?, salt = ?, wrapped_passphrase = ?, updated_at = ? "
                "WHERE owner_id = ? AND key_version = ?",
                (kdf, iterations, salt, wrapped_passphrase, now, owner_id, key_version))
        return cur.rowcount == 1

    def delete_all_notes(self, owner_id: int) -> int:
        """Neu anfangen: Schlüssel UND Notizen weg (ohne Schlüssel sind sie
        ohnehin nicht mehr zu lesen). Aus gemeinsamen Notizen geht das Konto
        hinaus: Den Notizschlüssel könnte es nicht mehr auspacken, und als
        Mitglied ließe es sich nicht noch einmal einladen. Einladungen per
        Adresse, die schon übergeben waren, fallen weg (die Übergabe öffnet
        niemand mehr, eine neue Einladung ist gleich gemacht); angenommene
        ohne Übergabe stehen wieder offen da."""
        with self._conn:
            for (note_id,) in self._conn.execute(
                    "SELECT note_id FROM shared_note_members WHERE user_id = ?", (owner_id,)).fetchall():
                self._leave_shared_note(note_id, owner_id)
            # Handed over: the member's device has already dropped the invite
            # from the note, nobody would hand it over a second time.
            self._conn.execute(
                "DELETE FROM shared_note_address_invites WHERE user_id = ? AND grant_ct IS NOT NULL", (owner_id,))
            self._conn.execute("UPDATE shared_note_address_invites SET accepted_at = NULL WHERE user_id = ?",
                               (owner_id,))
            # Grown accounts have no row yet: keep the version for the next key.
            self._conn.execute(
                "INSERT INTO note_key_versions (owner_id, last_version) "
                "SELECT owner_id, key_version FROM note_keys WHERE owner_id = ? "
                "ON CONFLICT(owner_id) DO UPDATE SET last_version = MAX(last_version, excluded.last_version)",
                (owner_id,))
            n = self._conn.execute("DELETE FROM user_notes WHERE owner_id = ?", (owner_id,)).rowcount
            self._conn.execute("DELETE FROM note_keys WHERE owner_id = ?", (owner_id,))
            self._conn.execute("DELETE FROM note_passkeys WHERE owner_id = ?", (owner_id,))
            # Der private Schlüssel lag mit dem alten Datenschlüssel verpackt —
            # ohne ihn ist er wertlos, und ein neuer entsteht beim nächsten Öffnen.
            self._conn.execute("DELETE FROM note_identities WHERE owner_id = ?", (owner_id,))
        return n

    def get_notes(self, owner_id: int, target_kind: str | None = None, target_key: str | None = None) -> list[dict]:
        sql = "SELECT * FROM user_notes WHERE owner_id = ?"
        args: list[object] = [owner_id]
        if target_kind:
            sql += " AND target_kind = ?"
            args.append(target_kind)
        if target_key:
            sql += " AND target_key = ?"
            args.append(target_key)
        return [dict(r) for r in self._conn.execute(sql + " ORDER BY updated_at DESC, id DESC", args)]

    def count_notes(self, owner_id: int) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM user_notes WHERE owner_id = ?", (owner_id,)).fetchone()[0]

    def item_note_rows(self, ksinr: int | None = None) -> list[dict]:
        """Every note that hangs on an agenda item (of one session), own and
        shared — without its content. For ``council/item_place.py``."""
        return [{"table": table, **dict(r)} for table in ("user_notes", "shared_notes") for r in self._conn.execute(
            f"SELECT id, target_key, title, template_number FROM {table} WHERE target_kind = 'agenda_item' "
            "AND target_key LIKE ? ORDER BY id", ("%" if ksinr is None else f"{ksinr}|%",))]

    def move_item_notes(self, rows: list[dict]) -> None:
        """Put notes on the place their item has today, in two steps: „8.7" →
        „8.8" while „8.8" → „8.9". An own note that finds its place taken gets
        „ (2)" behind it instead of replacing the other one."""
        with self._conn:
            own = [r for r in rows if r["table"] == "user_notes"]
            for r in own:
                self._conn.execute("UPDATE user_notes SET sealed_key = CASE sealed_key WHEN '' THEN target_key "
                                   "ELSE sealed_key END, target_key = '→' || id WHERE id = ?", (r["id"],))
            for r in own:
                key, n = r["target_key"], 1
                while self._conn.execute(
                        "SELECT 1 FROM user_notes a JOIN user_notes b ON b.id = ? WHERE a.owner_id = b.owner_id AND "
                        "a.target_kind = b.target_kind AND a.kind = b.kind AND a.target_key = ?", (r["id"], key)).fetchone():
                    n += 1
                    key = f"{r['target_key']} ({n})"
                self._conn.execute("UPDATE user_notes SET target_key = ?, title = ?, template_number = ? WHERE id = ?",
                                   (key, r["title"], r["template_number"], r["id"]))
            for r in rows:
                if r["table"] == "shared_notes":
                    self._conn.execute(
                        "UPDATE shared_notes SET target_key = ?, title = ?, template_number = ? WHERE id = ?",
                        (r["target_key"], r["title"], r["template_number"], r["id"]))

    def put_note(self, owner_id: int, target_kind: str, target_key: str, kind: str, *, iv: str,
                 ciphertext: str, key_version: int, base_version: int, place: str | None = None,
                 item: dict | None = None) -> tuple[bool, dict | None]:
        """Schreibt eine Notiz, wenn ``base_version`` die gespeicherte ist (0 =
        neu). Sonst ``(False, gespeicherter Stand)`` — der Client fragt, statt
        still zu überschreiben.

        ``target_key`` is the key the text was encrypted for. ``place``: where
        that item stands today, if the writer's page is older than the agenda;
        ``item``: its ``title`` and ``template_number``.

        A new note starts at the current time in milliseconds, not at 1: after
        „deleted here, written again there" version 1 came back, and a tab that
        still held the old version 1 overwrote the new note without asking."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            alt = self._note_row(owner_id, target_kind, place or target_key, kind, target_key, base_version)
            if alt is None:
                if base_version != 0:
                    return False, None
                item = item or {}
                self._conn.execute(
                    "INSERT INTO user_notes (owner_id, target_kind, target_key, kind, iv, ciphertext, key_version, "
                    "version, created_at, updated_at, sealed_key, title, template_number) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (owner_id, target_kind, place or target_key, kind, iv, ciphertext, key_version,
                     time.time_ns() // 1_000_000, now, now, target_key, item.get("title") or "",
                     item.get("template_number") or ""))
            else:
                # The version belongs in the UPDATE as well: reading takes no
                # lock, so another request may have written since.
                if alt["version"] != base_version or self._conn.execute(
                        "UPDATE user_notes SET iv = ?, ciphertext = ?, key_version = ?, version = version + 1, "
                        "updated_at = ?, sealed_key = ? WHERE id = ? AND version = ?",
                        (iv, ciphertext, key_version, now, target_key, alt["id"], base_version)).rowcount != 1:
                    return False, self._note_row(owner_id, target_kind, place or target_key, kind)
                return True, dict(self._conn.execute("SELECT * FROM user_notes WHERE id = ?", (alt["id"],)).fetchone())
        return True, self._note_row(owner_id, target_kind, place or target_key, kind)

    def _note_row(self, owner_id: int, target_kind: str, target_key: str, kind: str,
                  sealed_key: str | None = None, version: int | None = None) -> dict | None:
        """The note at this place. A page opened before the agenda was
        renumbered still names the old number: with ``version`` the note counts
        that was encrypted for ``sealed_key`` and carries exactly this version."""
        where = "SELECT * FROM user_notes WHERE owner_id = ? AND target_kind = ? AND kind = ? AND "
        r = None
        if version:
            r = self._conn.execute(where + "sealed_key = ? AND version = ?",
                                   (owner_id, target_kind, kind, sealed_key or target_key, version)).fetchone()
        r = r or self._conn.execute(where + "target_key = ?", (owner_id, target_kind, kind, target_key)).fetchone()
        return dict(r) if r else None

    def delete_note(self, owner_id: int, target_kind: str, target_key: str, kind: str,
                    base_version: int | None = None) -> tuple[bool, dict | None]:
        """Löscht eine Notiz. Mit ``base_version`` nur genau diese Fassung —
        sonst ``(False, gespeicherter Stand)`` wie bei ``put_note``: Wer hier
        den Text leert, löscht nicht, was woanders inzwischen dazukam."""
        with self._conn:
            alt = self._note_row(owner_id, target_kind, target_key, kind, None, base_version)
            if alt is None:
                return True, None
            if base_version is None:
                self._conn.execute("DELETE FROM user_notes WHERE id = ?", (alt["id"],))
            elif alt["version"] != base_version or self._conn.execute(
                    "DELETE FROM user_notes WHERE id = ? AND version = ?", (alt["id"], base_version)).rowcount != 1:
                da = self._note_row(owner_id, target_kind, target_key, kind)
                return da is None, da
        return True, None

    # ---- Gemeinsame Notizen (Schalter `notizen-teilen`) -------------------
    # Der Server hält nur Blobs: verpackte Notizschlüssel, verschlüsselte
    # Yjs-Stände und -Änderungen. Wer was darf, prüft der Router; hier stehen
    # die Abfragen und die Reihenfolge der Änderungen (`next_seq`).

    #: Grenzen gegen ein Skript, das Tabellen füllt — und gegen eine Notiz,
    #: deren Änderungsliste nie zu einem Stand zusammengefasst wird.
    SHARED_MAX_MEMBERS = 25
    SHARED_MAX_NOTES = 200
    SHARED_MAX_UPDATES = 5000

    def _shared_notes_hand_over(self, user_id: int) -> None:
        """Vor dem Löschen eines Kontos (in dessen Transaktion): Es geht aus
        jeder gemeinsamen Notiz hinaus wie über „Verlassen" — samt Übergabe der
        Leitung und dem Ende aller offenen Links. Eigene Änderungen verlieren
        ihren Urheber — sie sind Teil des gemeinsamen Texts, nicht des Kontos."""
        for (note_id,) in self._conn.execute(
                "SELECT note_id FROM shared_note_members WHERE user_id = ? UNION "
                "SELECT id FROM shared_notes WHERE owner_id = ?", (user_id, user_id)).fetchall():
            self._leave_shared_note(note_id, user_id)
        self._conn.execute("UPDATE shared_note_updates SET author_id = NULL WHERE author_id = ?", (user_id,))

    def _delete_shared_note_rows(self, note_id: str) -> None:
        for table, column in (("shared_note_updates", "note_id"), ("shared_note_invites", "note_id"),
                              ("shared_note_address_invites", "note_id"),
                              ("shared_note_members", "note_id"), ("shared_notes", "id")):
            self._conn.execute(f"DELETE FROM {table} WHERE {column} = ?", (note_id,))

    def create_shared_note(self, owner_id: int, target_kind: str, target_key: str, *, key_iv: str, key_ct: str,
                           key_version: int, snapshot_iv: str | None = None, snapshot: str | None = None,
                           item: dict | None = None) -> str | None:
        """Neue gemeinsame Notiz, das Konto als erstes Mitglied. ``None`` über
        der Grenze."""
        if self._conn.execute("SELECT COUNT(*) FROM shared_note_members WHERE user_id = ?",
                              (owner_id,)).fetchone()[0] >= self.SHARED_MAX_NOTES:
            return None
        note_id = secrets.token_hex(16)
        now = datetime.utcnow().isoformat(timespec="seconds")
        item = item or {}
        with self._conn:
            self._conn.execute(
                "INSERT INTO shared_notes (id, owner_id, target_kind, target_key, snapshot_iv, snapshot, "
                "created_at, updated_at, title, template_number) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (note_id, owner_id, target_kind, target_key, snapshot_iv, snapshot, now, now,
                 item.get("title") or "", item.get("template_number") or ""))
            self._conn.execute(
                "INSERT INTO shared_note_members (note_id, user_id, role, key_iv, key_ct, key_version, joined_at) "
                "VALUES (?, ?, 'owner', ?, ?, ?, ?)", (note_id, owner_id, key_iv, key_ct, key_version, now))
        return note_id

    def get_shared_note(self, note_id: str) -> dict | None:
        r = self._conn.execute("SELECT * FROM shared_notes WHERE id = ?", (note_id,)).fetchone()
        return dict(r) if r else None

    def shared_note_member(self, note_id: str, user_id: int) -> dict | None:
        r = self._conn.execute("SELECT * FROM shared_note_members WHERE note_id = ? AND user_id = ?",
                               (note_id, user_id)).fetchone()
        return dict(r) if r else None

    def shared_note_members(self, note_id: str) -> list[dict]:
        return [dict(r) for r in self._conn.execute(
            "SELECT m.user_id, m.role, m.joined_at, COALESCE(NULLIF(u.display_name, ''), 'Mitglied') AS display_name "
            "FROM shared_note_members m LEFT JOIN web_users u ON u.id = m.user_id "
            "WHERE m.note_id = ? ORDER BY m.joined_at, m.user_id", (note_id,))]

    def shared_notes_for(self, user_id: int, target_kind: str | None = None,
                         target_key: str | None = None) -> list[dict]:
        """Die gemeinsamen Notizen, in denen das Konto Mitglied ist — mit dem
        eigenen verpackten Notizschlüssel und den Mitgliedern."""
        sql = ("SELECT n.id, n.owner_id, n.target_kind, n.target_key, n.title, n.created_at, n.updated_at, "
               "m.role, m.key_iv, m.key_ct, m.key_version FROM shared_notes n "
               "JOIN shared_note_members m ON m.note_id = n.id AND m.user_id = ?")
        args: list[object] = [user_id]
        if target_kind:
            sql += " WHERE n.target_kind = ?"
            args.append(target_kind)
            if target_key:
                sql += " AND n.target_key = ?"
                args.append(target_key)
        out = [dict(r) for r in self._conn.execute(sql + " ORDER BY n.updated_at DESC", args)]
        for n in out:
            n["members"] = self.shared_note_members(n["id"])
        return out

    def add_shared_note_update(self, note_id: str, author_id: int, iv: str, ciphertext: str) -> int | None:
        """Eine verschlüsselte Änderung anhängen; liefert ihre Nummer. ``None``,
        wenn die Liste voll ist — dann muss erst ein Stand her."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._write_lock():
            r = self._conn.execute("SELECT next_seq, snapshot_seq FROM shared_notes WHERE id = ?",
                                   (note_id,)).fetchone()
            if not r or r["next_seq"] - 1 - r["snapshot_seq"] >= self.SHARED_MAX_UPDATES:
                return None
            seq = int(r["next_seq"])
            self._conn.execute(
                "INSERT INTO shared_note_updates (note_id, seq, author_id, iv, ciphertext, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)", (note_id, seq, author_id, iv, ciphertext, now))
            self._conn.execute("UPDATE shared_notes SET next_seq = ?, updated_at = ? WHERE id = ?",
                               (seq + 1, now, note_id))
        return seq

    def shared_note_state(self, note_id: str, since: int = 0) -> dict:
        """Was ein Client braucht, der bis ``since`` alles hat: den Stand (wenn
        er hinter ihm liegt) und die Änderungen danach."""
        n = self.get_shared_note(note_id)
        if not n:
            return {"snapshot": None, "updates": [], "next_seq": 1}
        snap = None
        ab = since
        # `since == 0`: Wer neu kommt, braucht auch einen Stand vom Anlegen (Nummer 0).
        if n["snapshot"] and (since < n["snapshot_seq"] or since == 0):
            snap = {"seq": n["snapshot_seq"], "iv": n["snapshot_iv"], "ct": n["snapshot"]}
            ab = n["snapshot_seq"]
        updates = [{"seq": r["seq"], "iv": r["iv"], "ct": r["ciphertext"]} for r in self._conn.execute(
            "SELECT seq, iv, ciphertext FROM shared_note_updates WHERE note_id = ? AND seq > ? ORDER BY seq",
            (note_id, ab))]
        return {"snapshot": snap, "updates": updates, "next_seq": n["next_seq"]}

    def save_shared_note_snapshot(self, note_id: str, upto: int, iv: str, ciphertext: str) -> bool:
        """Ein Stand, der alle Änderungen bis ``upto`` enthält, ersetzt sie.
        Nur vorwärts: Ein älterer Stand als der gespeicherte zählt nicht."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._write_lock():
            r = self._conn.execute("SELECT next_seq, snapshot_seq FROM shared_notes WHERE id = ?",
                                   (note_id,)).fetchone()
            if not r or not (r["snapshot_seq"] < upto < r["next_seq"]):
                return False
            self._conn.execute("UPDATE shared_notes SET snapshot_iv = ?, snapshot = ?, snapshot_seq = ?, "
                               "updated_at = ? WHERE id = ?", (iv, ciphertext, upto, now, note_id))
            self._conn.execute("DELETE FROM shared_note_updates WHERE note_id = ? AND seq <= ?", (note_id, upto))
        return True

    def create_shared_note_invite(self, note_id: str, owner_id: int, iv: str, ciphertext: str,
                                  expires_at: str, verifier_hash: str) -> str:
        invite_id = secrets.token_urlsafe(16)
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            # Abgelaufene räumen sich beim Anlegen einer neuen mit weg.
            self._conn.execute("DELETE FROM shared_note_invites WHERE expires_at < ?", (now,))
            self._conn.execute(
                "INSERT INTO shared_note_invites (id, note_id, owner_id, iv, ciphertext, verifier_hash, expires_at, "
                "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (invite_id, note_id, owner_id, iv, ciphertext, verifier_hash, expires_at, now))
        return invite_id

    def get_shared_note_invite(self, invite_id: str) -> dict | None:
        """Eine gültige Einladung — abgelaufene gibt es nicht."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        r = self._conn.execute(
            "SELECT i.*, COALESCE(NULLIF(u.display_name, ''), 'Jemand') AS inviter_name FROM shared_note_invites i "
            "LEFT JOIN web_users u ON u.id = i.owner_id WHERE i.id = ? AND i.expires_at >= ?",
            (invite_id, now)).fetchone()
        return dict(r) if r else None

    def shared_note_invites(self, note_id: str, owner_id: int | None = None) -> list[dict]:
        """Offene Einladungen — mit ``owner_id`` nur die dieses Kontos."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        sql = "SELECT id, owner_id, expires_at, created_at FROM shared_note_invites WHERE note_id = ? AND expires_at >= ?"
        args: list[object] = [note_id, now]
        if owner_id is not None:
            sql += " AND owner_id = ?"
            args.append(owner_id)
        return [dict(r) for r in self._conn.execute(sql + " ORDER BY created_at DESC", args)]

    def delete_shared_note_invite(self, note_id: str, invite_id: str, owner_id: int | None = None) -> bool:
        """Zurückziehen — mit ``owner_id`` nur eine eigene."""
        sql = "DELETE FROM shared_note_invites WHERE id = ? AND note_id = ?"
        args: list[object] = [invite_id, note_id]
        if owner_id is not None:
            sql += " AND owner_id = ?"
            args.append(owner_id)
        with self._conn:
            return self._conn.execute(sql, args).rowcount == 1

    def join_shared_note(self, note_id: str, user_id: int, *, key_iv: str, key_ct: str, key_version: int) -> str:
        """Beitreten oder den eigenen Schlüssel erneuern. ``ok``, ``full``."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            schon = self._conn.execute("SELECT role FROM shared_note_members WHERE note_id = ? AND user_id = ?",
                                       (note_id, user_id)).fetchone()
            if schon:
                self._conn.execute("UPDATE shared_note_members SET key_iv = ?, key_ct = ?, key_version = ? "
                                   "WHERE note_id = ? AND user_id = ?",
                                   (key_iv, key_ct, key_version, note_id, user_id))
                return "ok"
            if self._conn.execute("SELECT COUNT(*) FROM shared_note_members WHERE note_id = ?",
                                  (note_id,)).fetchone()[0] >= self.SHARED_MAX_MEMBERS:
                return "full"
            self._conn.execute(
                "INSERT INTO shared_note_members (note_id, user_id, role, key_iv, key_ct, key_version, joined_at) "
                "VALUES (?, ?, 'editor', ?, ?, ?, ?)", (note_id, user_id, key_iv, key_ct, key_version, now))
            # Dabei, gleich auf welchem Weg: Eine offene Einladung per Adresse
            # an dieses Konto bliebe sonst liegen — und brächte es nach einem
            # Entfernen wieder herein.
            self._conn.execute("DELETE FROM shared_note_address_invites WHERE note_id = ? AND user_id = ?",
                               (note_id, user_id))
        return "ok"

    def leave_shared_note(self, note_id: str, user_id: int) -> None:
        """Ein Mitglied geht (oder wird entfernt). Geht die Leitung, übernimmt
        das älteste übrige Mitglied; ist niemand mehr da, verschwindet die Notiz."""
        with self._conn:
            self._leave_shared_note(note_id, user_id)

    def _leave_shared_note(self, note_id: str, user_id: int) -> None:
        """Dasselbe innerhalb einer laufenden Transaktion."""
        n = self._conn.execute("SELECT owner_id FROM shared_notes WHERE id = ?", (note_id,)).fetchone()
        if not n:
            return
        self._conn.execute("DELETE FROM shared_note_members WHERE note_id = ? AND user_id = ?", (note_id, user_id))
        # ALLE offenen Einladungen fallen weg, nicht nur die eigenen: Wer
        # geht, kennt die Links der anderen womöglich — und den alten
        # Notizschlüssel. Mit einem Link wäre er sonst gleich wieder drin.
        self._conn.execute("DELETE FROM shared_note_invites WHERE note_id = ?", (note_id,))
        # Einladungen per Adresse gelten nur dem genannten Konto — die der
        # anderen bleiben stehen; die des Gehenden fallen weg, und die AN
        # ihn auch (sonst käme ein Entfernter über sie zurück).
        self._conn.execute("DELETE FROM shared_note_address_invites WHERE note_id = ? AND (owner_id = ? "
                           "OR user_id = ?)", (note_id, user_id, user_id))
        if n["owner_id"] != user_id:
            return
        nach = self._conn.execute("SELECT user_id FROM shared_note_members WHERE note_id = ? "
                                  "ORDER BY joined_at, user_id LIMIT 1", (note_id,)).fetchone()
        if nach:
            self._conn.execute("UPDATE shared_notes SET owner_id = ? WHERE id = ?", (nach[0], note_id))
            self._conn.execute("UPDATE shared_note_members SET role = 'owner' WHERE note_id = ? AND user_id = ?",
                               (note_id, nach[0]))
        else:
            self._delete_shared_note_rows(note_id)

    def delete_shared_note(self, note_id: str) -> None:
        with self._conn:
            self._delete_shared_note_rows(note_id)

    # ---- Einladungen per Adresse --------------------------------------------

    def get_note_identity(self, owner_id: int) -> dict | None:
        r = self._conn.execute("SELECT * FROM note_identities WHERE owner_id = ?", (owner_id,)).fetchone()
        return dict(r) if r else None

    def set_note_identity(self, owner_id: int, *, public_key: str, private_iv: str, private_ct: str,
                          key_version: int) -> None:
        """Anlegen oder ersetzen (etwa wenn sich der alte nicht mehr öffnen ließ).
        Übergaben an den alten Schlüssel öffnet dann niemand mehr. Die
        Einladung fällt mit ihnen weg: Die Notiz kennt sie nach der Übergabe
        nicht mehr, ein zweites Mal übergäbe sie keiner."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            alt = self._conn.execute("SELECT public_key FROM note_identities WHERE owner_id = ?",
                                     (owner_id,)).fetchone()
            self._conn.execute(
                "INSERT INTO note_identities (owner_id, public_key, private_iv, private_ct, key_version, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(owner_id) DO UPDATE SET public_key = excluded.public_key, "
                "private_iv = excluded.private_iv, private_ct = excluded.private_ct, "
                "key_version = excluded.key_version, created_at = excluded.created_at",
                (owner_id, public_key, private_iv, private_ct, key_version, now))
            if alt and alt[0] != public_key:
                self._conn.execute("DELETE FROM shared_note_address_invites WHERE user_id = ? AND "
                                   "grant_ct IS NOT NULL", (owner_id,))

    _ADRESSE_SPALTEN = (
        "a.id, a.note_id, a.owner_id, a.user_id, a.created_at, a.expires_at, a.accepted_at, a.grant_epk, "
        "a.grant_iv, a.grant_ct, a.granted_key, n.target_kind, n.target_key, "
        "COALESCE(NULLIF(u.display_name, ''), 'Jemand') AS inviter_name "
        "FROM shared_note_address_invites a JOIN shared_notes n ON n.id = a.note_id "
        "LEFT JOIN web_users u ON u.id = a.owner_id")

    def create_address_invite(self, note_id: str, owner_id: int, user_id: int, expires_at: str,
                              token: str) -> tuple[str, bool]:
        """(Kennung, neu?) — eine zweite Einladung an dasselbe Konto verlängert
        nur die erste (mit der neuen Kennung aus dem Browser), sie schickt
        keine zweite Meldung."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute("DELETE FROM shared_note_address_invites WHERE expires_at < ?", (now,))
            alt = self._conn.execute("SELECT id FROM shared_note_address_invites WHERE note_id = ? AND user_id = ?",
                                     (note_id, user_id)).fetchone()
            if alt:
                self._conn.execute("UPDATE shared_note_address_invites SET expires_at = ?, token = ? WHERE id = ?",
                                   (expires_at, token, alt[0]))
                return alt[0], False
            invite_id = secrets.token_urlsafe(16)
            self._conn.execute(
                "INSERT INTO shared_note_address_invites (id, note_id, owner_id, user_id, created_at, expires_at, "
                "token) VALUES (?, ?, ?, ?, ?, ?, ?)", (invite_id, note_id, owner_id, user_id, now, expires_at, token))
        return invite_id, True

    def get_address_invite(self, invite_id: str) -> dict | None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        r = self._conn.execute(f"SELECT {self._ADRESSE_SPALTEN} WHERE a.id = ? AND a.expires_at >= ?",
                               (invite_id, now)).fetchone()
        return dict(r) if r else None

    def address_invites_for(self, user_id: int, target_kind: str | None = None,
                            target_key: str | None = None) -> list[dict]:
        """Offene Einladungen AN dieses Konto."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        sql = f"SELECT {self._ADRESSE_SPALTEN} WHERE a.user_id = ? AND a.expires_at >= ?"
        args: list[object] = [user_id, now]
        if target_kind:
            sql += " AND n.target_kind = ?"
            args.append(target_kind)
            if target_key:
                sql += " AND n.target_key = ?"
                args.append(target_key)
        return [dict(r) for r in self._conn.execute(sql + " ORDER BY a.created_at DESC", args)]

    def pending_grants(self, note_id: str) -> list[dict]:
        """Angenommen, aber noch ohne Schlüssel — und das Konto hat ein
        Schlüsselpaar, für das sich verpacken lässt."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        return [dict(r) for r in self._conn.execute(
            "SELECT a.id AS invite_id, a.user_id, a.token, i.public_key, "
            "COALESCE(NULLIF(u.display_name, ''), 'Jemand') AS display_name "
            "FROM shared_note_address_invites a JOIN note_identities i ON i.owner_id = a.user_id "
            "LEFT JOIN web_users u ON u.id = a.user_id "
            "WHERE a.note_id = ? AND a.accepted_at IS NOT NULL AND a.grant_ct IS NULL AND a.expires_at >= ? "
            "ORDER BY a.accepted_at", (note_id, now))]

    def accept_address_invite(self, invite_id: str, user_id: int) -> bool:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            return self._conn.execute(
                "UPDATE shared_note_address_invites SET accepted_at = COALESCE(accepted_at, ?) "
                "WHERE id = ? AND user_id = ? AND expires_at >= ?", (now, invite_id, user_id, now)).rowcount == 1

    def grant_address_invite(self, invite_id: str, note_id: str, granted_by: int, *, epk: str, iv: str, ct: str,
                             for_key: str) -> bool:
        """Die Übergabe ablegen — nur für eine angenommene Einladung, deren
        Konto noch genau den Schlüssel hat, für den verpackt wurde."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            return self._conn.execute(
                "UPDATE shared_note_address_invites SET grant_epk = ?, grant_iv = ?, grant_ct = ?, granted_by = ?, "
                "granted_key = ? WHERE id = ? AND note_id = ? AND accepted_at IS NOT NULL AND grant_ct IS NULL "
                "AND expires_at >= ? AND (SELECT public_key FROM note_identities WHERE owner_id = user_id) = ?",
                (epk, iv, ct, granted_by, for_key, invite_id, note_id, now, for_key)).rowcount == 1

    def delete_address_invite(self, invite_id: str, *, user_id: int | None = None) -> bool:
        sql = "DELETE FROM shared_note_address_invites WHERE id = ?"
        args: list[object] = [invite_id]
        if user_id is not None:
            sql += " AND user_id = ?"
            args.append(user_id)
        with self._conn:
            return self._conn.execute(sql, args).rowcount == 1

    # ---- persönliche Merkliste --------------------------------------------

    def add_bookmark(self, owner_id: int, *, kind: str, target_key: str,
                     ksinr: int | None = None, item_number: str | None = None,
                     decision_id: int | None = None, kvonr: int | None = None,
                     template_number: str = "", title: str = "", subtitle: str = "") -> dict:
        """Einen öffentlichen Ratsinhalt merken und den aktuellen Snapshot ablegen.

        Ein erneuter Klick ist idempotent. Anzeige-Felder werden dabei
        nachgezogen, ``created_at`` und ein bereits gesetzter Ergebnis-Schalter
        bleiben erhalten.
        """
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                """INSERT INTO bookmarks
                   (owner_id, kind, target_key, ksinr, item_number, decision_id,
                    kvonr, template_number, title, subtitle, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(owner_id, target_key) DO UPDATE SET
                     kind=excluded.kind, ksinr=excluded.ksinr,
                     item_number=excluded.item_number,
                     decision_id=COALESCE(excluded.decision_id, bookmarks.decision_id),
                     kvonr=COALESCE(excluded.kvonr, bookmarks.kvonr),
                     template_number=excluded.template_number, title=excluded.title,
                     subtitle=excluded.subtitle""",
                (owner_id, kind, target_key, ksinr, item_number, decision_id,
                 kvonr, template_number or "", title or "", subtitle or "", now),
            )
        row = self._conn.execute(
            "SELECT * FROM bookmarks WHERE owner_id = ? AND target_key = ?",
            (owner_id, target_key),
        ).fetchone()
        return dict(row)

    def get_bookmarks(self, owner_id: int) -> list[dict]:
        return [dict(r) for r in self._conn.execute(
            "SELECT * FROM bookmarks WHERE owner_id = ? ORDER BY created_at DESC, id DESC",
            (owner_id,),
        ).fetchall()]

    def get_bookmark_for_owner(self, owner_id: int, bookmark_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM bookmarks WHERE id = ? AND owner_id = ?",
            (bookmark_id, owner_id),
        ).fetchone()
        return dict(row) if row else None

    def delete_bookmark(self, owner_id: int, bookmark_id: int) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM bookmarks WHERE id = ? AND owner_id = ?",
                (bookmark_id, owner_id),
            )
        return cur.rowcount > 0

    def set_bookmark_result_notification(self, owner_id: int, bookmark_id: int,
                                         enabled: bool) -> dict | None:
        """Ergebnis-Hinweis separat vom Merken schalten.

        Nur TOPs akzeptiert der Router dafür; die Store-Schicht hält die
        Operation absichtlich allgemein und eigentümergesichert.
        """
        with self._conn:
            cur = self._conn.execute(
                "UPDATE bookmarks SET notify_result = ? WHERE id = ? AND owner_id = ?",
                (1 if enabled else 0, bookmark_id, owner_id),
            )
        return self.get_bookmark_for_owner(owner_id, bookmark_id) if cur.rowcount else None

    def update_bookmark_snapshot(self, bookmark_id: int, *, item_number: str | None,
                                 decision_id: int | None, kvonr: int | None,
                                 template_number: str, title: str, subtitle: str) -> None:
        """Aufgelöste aktuelle Kennungen zurückschreiben.

        So muss eine spätere Nummernverschiebung nur einmal über Titel/Vorlage
        erkannt werden; danach zeigt der Snapshot wieder auf den aktuellen TOP.
        """
        with self._conn:
            self._conn.execute(
                """UPDATE bookmarks SET item_number=?, decision_id=?,
                   kvonr=COALESCE(?, kvonr), template_number=?, title=?, subtitle=?
                   WHERE id=?""",
                (item_number, decision_id, kvonr, template_number or "", title or "",
                 subtitle or "", bookmark_id),
            )

    def bookmarks_notified(self, owner_id: int, ksinr: int) -> list[dict]:
        """The account's bookmarked items of this session whose result was announced."""
        return [dict(r) for r in self._conn.execute(
            "SELECT * FROM bookmarks WHERE owner_id = ? AND ksinr = ? "
            "AND kind = 'agenda_item' AND result_notified_at IS NOT NULL ORDER BY id",
            (owner_id, ksinr))]

    def bookmark_result_targets(self, ksinr: int) -> list[dict]:
        """Noch nicht abgeschlossene, ausdrücklich abonnierte TOP-Merker."""
        return [dict(r) for r in self._conn.execute(
            """SELECT b.* FROM bookmarks b
               JOIN web_users u ON u.id = b.owner_id
               WHERE b.kind = 'agenda_item' AND b.ksinr = ?
                 AND b.notify_result = 1 AND b.result_notified_at IS NULL
                 AND u.status = 'active'
               ORDER BY b.owner_id, b.id""",
            (ksinr,),
        ).fetchall()]

    def pending_bookmark_ksinrs(self) -> list[int]:
        """Sitzungen mit noch offenem Ergebnis-Abo — auch jenseits des
        normalen Protokollfensters."""
        return [r[0] for r in self._conn.execute(
            """SELECT DISTINCT ksinr FROM bookmarks
               WHERE kind = 'agenda_item' AND notify_result = 1
                 AND result_notified_at IS NULL AND ksinr IS NOT NULL"""
        ).fetchall()]

    def mark_bookmark_results_notified(self, bookmark_ids: list[int]) -> None:
        if not bookmark_ids:
            return
        now = datetime.utcnow().isoformat(timespec="seconds")
        ph = ",".join("?" * len(bookmark_ids))
        with self._conn:
            self._conn.execute(
                f"UPDATE bookmarks SET result_notified_at = ? WHERE id IN ({ph})",
                (now, *bookmark_ids),
            )

    # ---- verfolgte Vorgänge (Design 28a/W1) ----

    def follow_vorlage(self, owner_id: int, kvonr: int, *, template_number: str = "",
                       title: str = "", stations: str = "[]") -> bool:
        """Vorgang abonnieren. True = neu angelegt, False = folgte schon.

        `stations` ist der Stand BEIM ABONNIEREN: Was heute schon in der
        Beratungsfolge steht, ist keine Neuigkeit — sonst käme direkt nach dem
        Klick eine Meldung über Stationen, die man gerade selbst gelesen hat.
        """
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO template_follows "
                "(owner_id, kvonr, template_number, title, stations, created_at) VALUES (?,?,?,?,?,?)",
                (owner_id, kvonr, template_number or "", title or "", stations, now),
            )
        return cur.rowcount > 0

    def unfollow_vorlage(self, owner_id: int, kvonr: int) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM template_follows WHERE owner_id = ? AND kvonr = ?", (owner_id, kvonr)
            )
        return cur.rowcount > 0

    def get_vorlage_follows(self, owner_id: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, kvonr, template_number, title, created_at, notified_at "
            "FROM template_follows WHERE owner_id = ? ORDER BY created_at DESC",
            (owner_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def is_following_vorlage(self, owner_id: int, kvonr: int) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM template_follows WHERE owner_id = ? AND kvonr = ?", (owner_id, kvonr)
        ).fetchone() is not None

    def get_vorlage_follow_targets(self) -> list[dict]:
        """Alle Follows samt Zustellinfo — Grundlage von check_vorlage_follows.py.

        Eine Zeile je Follow (nicht je Konto): Der Cron holt die Beratungsfolge
        einmal je kvonr und meldet dann jedem folgenden Konto einzeln. Gesperrte
        Konten bleiben draußen — sie sollen keine Post bekommen.
        """
        rows = self._conn.execute(
            """SELECT f.id, f.owner_id, f.kvonr, f.template_number, f.title, f.stations,
                      wu.delivery_channel, wu.email, wu.display_name
               FROM template_follows f JOIN web_users wu ON wu.id = f.owner_id
               WHERE wu.status = 'active'
               ORDER BY f.kvonr"""
        ).fetchall()
        out = [dict(r) for r in rows]
        owners: dict[int, dict] = {o["owner_id"]: {} for o in out}
        self._attach_push_tokens(owners)
        for o in out:
            o["push_tokens"] = owners[o["owner_id"]].get("push_tokens", [])
        return out

    def mark_vorlage_follow_notified(self, follow_id: int, stations: str) -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "UPDATE template_follows SET stations = ?, notified_at = ? WHERE id = ?",
                (stations, now, follow_id),
            )

    # ------------------------------------------------------------------ Tippspiel
    # docs/plan-tippspiel-ratswahl.md — kein Konto, aber seit 12.09.2026
    # mehrere RUNDEN: Jede Runde ist eine Zeile in ``prediction_game``
    # (``slug``), alles andere trägt ihr ``game_id``. Welche Runden es gibt,
    # steht als Registry in ``web/backend/app/prediction/rounds.py``; hier nur
    # die Speichermethoden. Was daraus ein Ergebnis macht, steht in
    # ``web/backend/app/prediction/service.py``.

    def prediction_game_by_slug(self, slug: str, title: str, election: str | None = None,
                                visibility: str = "oeffentlich") -> dict:
        """Die Spielzeile einer Runde — wird beim ersten Zugriff angelegt
        (Phase 'open'). ``title``, ``election`` und ``visibility`` gelten nur
        beim Anlegen; danach zählt, was in der Zeile steht (der Admin kann
        umbenennen und freischalten, und die Wahl einer laufenden Runde zu
        wechseln wäre ohnehin falsch)."""
        row = self._conn.execute("SELECT * FROM prediction_game WHERE slug = ?", (slug,)).fetchone()
        if row is None:
            now = datetime.utcnow().isoformat(timespec="seconds")
            with self._conn:
                self._conn.execute(
                    "INSERT OR IGNORE INTO prediction_game (slug, title, phase, late_scored, "
                    "election_slug, visibility, created_at) VALUES (?, ?, 'open', 0, ?, ?, ?)",
                    (slug, title, election, visibility, now),
                )
            row = self._conn.execute("SELECT * FROM prediction_game WHERE slug = ?", (slug,)).fetchone()
        return dict(row)

    def prediction_spiel_zeile(self, slug: str) -> dict | None:
        """Die Spielzeile einer Runde, falls es sie schon gibt — **ohne sie
        anzulegen**. ``prediction_game_by_slug`` legt an; das ist für eine
        Übersicht, die nur nachsieht, die falsche Nebenwirkung."""
        row = self._conn.execute("SELECT * FROM prediction_game WHERE slug = ?", (slug,)).fetchone()
        return dict(row) if row else None

    def prediction_game(self, game_id: int) -> dict:
        """Die Spielzeile zu einer Runde, die es schon gibt."""
        row = self._conn.execute("SELECT * FROM prediction_game WHERE id = ?", (game_id,)).fetchone()
        if row is None:
            raise KeyError(f"Tippspiel-Runde {game_id} gibt es nicht")
        return dict(row)

    def prediction_games(self) -> list[dict]:
        """Alle angelegten Runden, älteste zuerst."""
        return [dict(r) for r in self._conn.execute("SELECT * FROM prediction_game ORDER BY id").fetchall()]

    #: Spalten, die ``prediction_game_set`` schreiben darf — eine Positivliste,
    #: damit ein Tippfehler im Feldnamen nicht zu beliebigem SQL wird.
    _PREDICTION_GAME_FELDER = ("title", "phase", "locked_at", "locked_reason", "late_scored",
                               "shared_device", "visibility")

    def prediction_game_set(self, game_id: int, **felder: object) -> None:
        """Einzelne Spalten der Spielzeile setzen."""
        setzen = {k: v for k, v in felder.items() if k in self._PREDICTION_GAME_FELDER}
        if not setzen:
            return
        spalten = ", ".join(f"{k} = ?" for k in setzen)
        with self._conn:
            self._conn.execute(f"UPDATE prediction_game SET {spalten} WHERE id = ?", (*setzen.values(), game_id))

    def prediction_name_frei(self, game_id: int, name: str) -> str:
        """``name`` — oder ``name (2)``, ``name (3)`` …, falls in DIESER Runde
        schon vergeben. Auch ausgeblendete Namen zählen als vergeben, sonst
        könnte sich ein ausgeblendeter Störer denselben Namen sofort
        zurückholen."""
        vorhandene = {r[0].lower() for r in self._conn.execute(
            "SELECT name FROM prediction_players WHERE game_id = ?", (game_id,)).fetchall()}
        if name.lower() not in vorhandene:
            return name
        n = 2
        while f"{name} ({n})".lower() in vorhandene:
            n += 1
        return f"{name} ({n})"

    def prediction_player_add(self, game_id: int, name: str, token_hash: str, late_at: str | None,
                              owner_id: int | None = None, party: str | None = None) -> dict:
        """Eine Person in einer Runde. ``owner_id`` nur in einer Konto-Runde;
        ein zweiter Versuch desselben Kontos scheitert am Teil-Index.
        ``party`` ist die freiwillige Parteizugehörigkeit (Listen-Slug)."""
        endgueltig = self.prediction_name_frei(game_id, name)
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO prediction_players (game_id, name, token_hash, owner_id, created_at, late_at, party) "
                "VALUES (?,?,?,?,?,?,?)",
                (game_id, endgueltig, token_hash, owner_id, now, late_at, party),
            )
        return {"id": cur.lastrowid, "game_id": game_id, "name": endgueltig, "token_hash": token_hash,
                "created_at": now, "late_at": late_at, "hidden_at": None, "party": party}

    _PLAYER_SPALTEN = ("SELECT p.id, p.game_id, p.name, p.token_hash, p.owner_id, p.created_at, p.late_at, p.hidden_at, "
                       "       p.party, t.seats_json, t.mayor_json, t.turnout_pct, t.updated_at AS tip_updated_at "
                       "FROM prediction_players p LEFT JOIN prediction_tips t ON t.player_id = p.id ")

    def prediction_player_by_token(self, token_hash: str, game_id: int) -> dict | None:
        """Wie ``prediction_players()``, aber EINE Zeile über den Token —
        MIT demselben LEFT JOIN auf den Tipp, sonst sähe „meins" nie den
        eigenen Tipp. Der Token ist global eindeutig; ``game_id`` steht
        trotzdem in der Bedingung, damit ein Cookie der einen Runde in der
        anderen nie eine Person ergibt."""
        row = self._conn.execute(
            self._PLAYER_SPALTEN + "WHERE p.token_hash = ? AND p.game_id = ?", (token_hash, game_id)).fetchone()
        return dict(row) if row else None

    def prediction_player_by_owner(self, owner_id: int, game_id: int) -> dict | None:
        """Dieselbe Zeile über das KONTO statt über den Cookie — die Identität
        einer Konto-Runde. Auf jedem Gerät dasselbe Ergebnis; genau dafür ist
        sie da."""
        row = self._conn.execute(
            self._PLAYER_SPALTEN + "WHERE p.owner_id = ? AND p.game_id = ?", (owner_id, game_id)).fetchone()
        return dict(row) if row else None

    def prediction_player_update(self, player_id: int, *, name: str | None = None, hidden: bool | None = None,
                                 party: str | None | EllipsisType = ...) -> None:
        """``party=None`` nimmt die Angabe zurück; ``...`` (Vorgabe) lässt sie stehen —
        ``None`` kann hier nicht zugleich „unverändert" und „keine" heißen."""
        felder: dict[str, object] = {}
        if name is not None:
            felder["name"] = name
        if hidden is not None:
            felder["hidden_at"] = datetime.utcnow().isoformat(timespec="seconds") if hidden else None
        if party is not ...:
            felder["party"] = party
        if not felder:
            return
        spalten = ", ".join(f"{k} = ?" for k in felder)
        with self._conn:
            self._conn.execute(f"UPDATE prediction_players SET {spalten} WHERE id = ?",
                               (*felder.values(), player_id))

    def prediction_player_delete_own(self, player_id: int) -> None:
        """Selbstlöschung (``DELETE /api/tipp/me``) — keine FK-Erzwingung in
        SQLite hier, also von Hand in der richtigen Reihenfolge."""
        with self._conn:
            self._conn.execute("DELETE FROM prediction_tips WHERE player_id = ?", (player_id,))
            self._conn.execute("DELETE FROM prediction_standings WHERE player_id = ?", (player_id,))
            self._conn.execute("DELETE FROM prediction_players WHERE id = ?", (player_id,))

    def prediction_players(self, game_id: int, include_hidden: bool = False) -> list[dict]:
        """Alle Spieler*innen einer Runde mit ihrem Tipp (falls vorhanden), nach Namen sortiert."""
        where = "WHERE p.game_id = ?" + ("" if include_hidden else " AND p.hidden_at IS NULL")
        rows = self._conn.execute(
            self._PLAYER_SPALTEN + where + " ORDER BY p.name COLLATE NOCASE", (game_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def prediction_player_count(self, game_id: int) -> int:
        return self._conn.execute(
            "SELECT COUNT(*) FROM prediction_players WHERE game_id = ? AND hidden_at IS NULL", (game_id,)).fetchone()[0]

    def prediction_tip_set(self, player_id: int, seats_json: str, mayor_json: str | None,
                           turnout_pct: float | None = None) -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO prediction_tips (player_id, seats_json, mayor_json, turnout_pct, updated_at) "
                "VALUES (?,?,?,?,?) "
                "ON CONFLICT(player_id) DO UPDATE SET seats_json = excluded.seats_json, "
                "mayor_json = excluded.mayor_json, turnout_pct = excluded.turnout_pct, "
                "updated_at = excluded.updated_at",
                (player_id, seats_json, mayor_json, turnout_pct, now),
            )

    def prediction_result(self, game_id: int) -> list[dict]:
        """Jede Zeile einer Runde mit Entwurf UND veröffentlichtem Stand nebeneinander."""
        return [dict(r) for r in self._conn.execute(
            "SELECT * FROM prediction_result WHERE game_id = ?", (game_id,)).fetchall()]

    def prediction_result_set(self, game_id: int, rows: list[dict], *, source: str) -> None:
        """Zeilen in den ENTWURF schreiben — der veröffentlichte Stand bleibt
        unberührt, bis ``prediction_result_publish`` ihn übernimmt."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            for r in rows:
                self._conn.execute(
                    "INSERT INTO prediction_result (game_id, slug, seats, pct, source, updated_at) VALUES (?,?,?,?,?,?) "
                    "ON CONFLICT(game_id, slug) DO UPDATE SET seats = excluded.seats, pct = excluded.pct, "
                    "source = excluded.source, updated_at = excluded.updated_at",
                    (game_id, r["slug"], r.get("seats"), r.get("pct"), source, now),
                )

    def prediction_result_publish(self, game_id: int) -> int:
        """Entwurf → veröffentlicht, für ALLE Zeilen der Runde. Gibt die Zahl
        der Zeilen zurück, die dabei tatsächlich einen Entwurf trugen."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            cur = self._conn.execute(
                "UPDATE prediction_result SET published_seats = seats, published_pct = pct, "
                "published_source = source, published_at = ? "
                "WHERE game_id = ? AND (seats IS NOT NULL OR pct IS NOT NULL)",
                (now, game_id),
            )
        return cur.rowcount

    def prediction_result_discard(self, game_id: int) -> None:
        """Veröffentlicht → Entwurf: einen unveröffentlichten Tippfehler
        zurücknehmen, ohne den öffentlichen Stand anzutasten."""
        with self._conn:
            self._conn.execute(
                "UPDATE prediction_result SET seats = published_seats, pct = published_pct, "
                "source = COALESCE(published_source, 'manuell') WHERE game_id = ?", (game_id,)
            )

    def prediction_standings_record(self, game_id: int, stand_at: str, rows: list[tuple[int, int, int]]) -> None:
        """``[(player_id, rank, points), …]`` unter ``stand_at`` ablegen —
        ``INSERT OR IGNORE``, ein Stand wird nie zweimal geschrieben."""
        with self._conn:
            self._conn.executemany(
                "INSERT OR IGNORE INTO prediction_standings (game_id, stand_at, player_id, rank, points) "
                "VALUES (?,?,?,?,?)",
                [(game_id, stand_at, pid, rank, points) for pid, rank, points in rows],
            )

    def prediction_standings_previous(self, game_id: int, before: str) -> dict[int, int]:
        """``{player_id: rank}`` des letzten Standes der Runde VOR ``before`` —
        leer, wenn es noch keinen gibt (dann bleibt ``rank_before`` ``None``)."""
        letzter = self._conn.execute(
            "SELECT stand_at FROM prediction_standings WHERE game_id = ? AND stand_at < ? "
            "ORDER BY stand_at DESC LIMIT 1",
            (game_id, before),
        ).fetchone()
        if letzter is None:
            return {}
        rows = self._conn.execute(
            "SELECT player_id, rank FROM prediction_standings WHERE game_id = ? AND stand_at = ?",
            (game_id, letzter[0]),
        ).fetchall()
        return {r[0]: r[1] for r in rows}

    def prediction_log_add(self, game_id: int, text: str) -> None:
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute("INSERT INTO prediction_log (game_id, at, text) VALUES (?, ?, ?)", (game_id, now, text))

    def prediction_log(self, game_id: int, limit: int = 20) -> list[dict]:
        rows = self._conn.execute(
            "SELECT at, text FROM prediction_log WHERE game_id = ? ORDER BY id DESC LIMIT ?", (game_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    # ---- System-Ressourcen & Anfrage-Telemetrie ----

    SYSTEM_LATENCY_BUCKETS_MS: tuple[int, ...] = (
        10, 25, 50, 100, 200, 350, 500, 750, 1000, 1500, 2500, 5000, 10000, 20000, 45000,
    )

    @staticmethod
    def _histogram_percentile(
        buckets: list[int], q: float, max_ms: float | None = None
    ) -> float | None:
        total = sum(buckets)
        if total <= 0:
            return None
        bounds = Store.SYSTEM_LATENCY_BUCKETS_MS
        target = total * q
        cum = 0
        for idx, count in enumerate(buckets):
            if count <= 0:
                continue
            prev_cum = cum
            cum += count
            if cum >= target:
                if idx >= len(bounds):
                    if max_ms is not None and max_ms > 0:
                        return round(max(float(bounds[-1]), float(max_ms)), 1)
                    return float(bounds[-1])
                lo = float(bounds[idx - 1]) if idx > 0 else 0.0
                hi = float(bounds[idx])
                frac = (target - prev_cum) / count
                val = round(lo + (hi - lo) * frac, 1)
                if max_ms is not None and max_ms > 0:
                    return round(min(val, float(max_ms)), 1)
                return val
        if max_ms is not None and max_ms > 0:
            return round(max(float(bounds[-1]), float(max_ms)), 1)
        return float(bounds[-1])

    def record_system_sample(
        self,
        sample: dict | None,
        route_deltas: list[dict] | None = None,
        slow_reqs: list[dict] | None = None,
        *,
        prune: bool = False,
    ) -> None:
        """Persist one resource snapshot plus aggregated route histograms and slow requests."""
        n_buckets = len(self.SYSTEM_LATENCY_BUCKETS_MS) + 1
        with self._conn:
            if sample is not None:
                cols = (
                    "ts", "host", "role", "pid",
                    "mem_total_mb", "mem_used_mb", "mem_available_mb", "mem_cached_mb",
                    "swap_total_mb", "swap_used_mb",
                    "cgroup_mem_mb", "cgroup_mem_max_mb", "cgroup_swap_mb",
                    "cpu_pct", "cpu_user_pct", "cpu_sys_pct", "iowait_pct", "steal_pct",
                    "load_1m", "load_5m", "load_15m",
                    "psi_mem_some", "psi_mem_full", "psi_cpu_some", "psi_io_some", "psi_io_full",
                    "disk_used_gb", "disk_total_gb", "disk_free_pct",
                    "api_rss_mb", "api_pss_mb", "api_count",
                    "frontend_rss_mb", "frontend_count",
                    "cron_rss_mb", "cron_count", "active_crons", "dev_rss_mb",
                    "self_rss_mb", "self_pss_mb", "self_private_dirty_mb",
                    "self_swap_mb", "self_hwm_mb", "self_open_fds", "self_threads",
                    "emb_vectors_mb", "emb_texts_mb", "caches_entries",
                    "inflight_peak", "sse_peak", "req_count", "req_p95_ms",
                    "io_read_mb", "io_write_mb", "detail_json",
                )
                vals = []
                for c in cols:
                    v = sample.get(c)
                    if c in ("active_crons", "detail_json") and v is not None and not isinstance(v, str):
                        v = json.dumps(v, ensure_ascii=False)
                    vals.append(v)
                placeholders = ",".join("?" * len(cols))
                self._conn.execute(
                    f"INSERT INTO system_samples ({','.join(cols)}) VALUES ({placeholders})",
                    vals,
                )

            for rd in route_deltas or ():
                hour = str(rd["hour"])
                method = str(rd["method"])
                route = str(rd["route"])
                delta_b = list(rd.get("buckets") or [])
                if len(delta_b) != n_buckets:
                    delta_b = (delta_b + [0] * n_buckets)[:n_buckets]
                row = self._conn.execute(
                    "SELECT count, status_2xx, status_4xx, status_5xx, sum_ms, max_ms, "
                    "sum_cpu_ms, cpu_count, sum_bytes_out, buckets "
                    "FROM request_metrics_hourly WHERE hour = ? AND method = ? AND route = ?",
                    (hour, method, route),
                ).fetchone()
                if row is None:
                    self._conn.execute(
                        "INSERT INTO request_metrics_hourly "
                        "(hour, method, route, count, status_2xx, status_4xx, status_5xx, "
                        "sum_ms, max_ms, sum_cpu_ms, cpu_count, sum_bytes_out, buckets) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            hour, method, route,
                            int(rd.get("count", 0)),
                            int(rd.get("status_2xx", 0)),
                            int(rd.get("status_4xx", 0)),
                            int(rd.get("status_5xx", 0)),
                            float(rd.get("sum_ms", 0.0)),
                            float(rd.get("max_ms", 0.0)),
                            float(rd.get("sum_cpu_ms", 0.0)),
                            int(rd.get("cpu_count", 0)),
                            int(rd.get("sum_bytes_out", 0)),
                            json.dumps(delta_b),
                        ),
                    )
                else:
                    try:
                        prev_b = json.loads(row["buckets"])
                        if not isinstance(prev_b, list) or len(prev_b) != n_buckets:
                            prev_b = [0] * n_buckets
                    except (ValueError, TypeError):
                        prev_b = [0] * n_buckets
                    merged_b = [int(prev_b[i]) + int(delta_b[i]) for i in range(n_buckets)]
                    self._conn.execute(
                        "UPDATE request_metrics_hourly SET "
                        "count = ?, status_2xx = ?, status_4xx = ?, status_5xx = ?, "
                        "sum_ms = ?, max_ms = ?, sum_cpu_ms = ?, cpu_count = ?, sum_bytes_out = ?, buckets = ? "
                        "WHERE hour = ? AND method = ? AND route = ?",
                        (
                            int(row["count"]) + int(rd.get("count", 0)),
                            int(row["status_2xx"]) + int(rd.get("status_2xx", 0)),
                            int(row["status_4xx"]) + int(rd.get("status_4xx", 0)),
                            int(row["status_5xx"]) + int(rd.get("status_5xx", 0)),
                            float(row["sum_ms"]) + float(rd.get("sum_ms", 0.0)),
                            max(float(row["max_ms"]), float(rd.get("max_ms", 0.0))),
                            float(row["sum_cpu_ms"]) + float(rd.get("sum_cpu_ms", 0.0)),
                            int(row["cpu_count"]) + int(rd.get("cpu_count", 0)),
                            int(row["sum_bytes_out"]) + int(rd.get("sum_bytes_out", 0)),
                            json.dumps(merged_b),
                            hour, method, route,
                        ),
                    )

            for sr in slow_reqs or ():
                self._conn.execute(
                    "INSERT INTO slow_requests "
                    "(ts, method, route, status, duration_ms, ttfb_ms, cpu_ms, rss_mb, rss_delta_mb, is_stream) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        str(sr["ts"]),
                        str(sr["method"]),
                        str(sr["route"]),
                        int(sr["status"]),
                        round(float(sr["duration_ms"]), 1),
                        round(float(sr["ttfb_ms"]), 1) if sr.get("ttfb_ms") is not None else None,
                        round(float(sr["cpu_ms"]), 1) if sr.get("cpu_ms") is not None else None,
                        round(float(sr["rss_mb"]), 1) if sr.get("rss_mb") is not None else None,
                        round(float(sr["rss_delta_mb"]), 2) if sr.get("rss_delta_mb") is not None else None,
                        1 if sr.get("is_stream") else 0,
                    ),
                )

            if prune:
                now = datetime.utcnow()
                cut_14d = (now - timedelta(days=14)).isoformat(timespec="seconds")
                cut_30d_h = (now - timedelta(days=30)).strftime("%Y-%m-%dT%H")
                self._conn.execute("DELETE FROM system_samples WHERE ts < ?", (cut_14d,))
                self._conn.execute("DELETE FROM slow_requests WHERE ts < ?", (cut_14d,))
                self._conn.execute("DELETE FROM request_metrics_hourly WHERE hour < ?", (cut_30d_h,))

    def cron_resources(self, days: int = 30) -> list[dict]:
        """Aggregate cron duration, CPU seconds, and peak RSS from ``job_runs``."""
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat(timespec="seconds")
        rows = self._conn.execute(
            "SELECT job, COUNT(*) AS runs, "
            "SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) AS errors, "
            "AVG(duration_s) AS avg_duration_s, MAX(duration_s) AS max_duration_s, "
            "AVG(cpu_s) AS avg_cpu_s, MAX(cpu_s) AS max_cpu_s, "
            "MAX(max_rss_mb) AS max_rss_mb, MAX(started_at) AS last_started_at "
            "FROM job_runs WHERE started_at >= ? "
            "GROUP BY job ORDER BY COALESCE(max_rss_mb, 0) DESC, COALESCE(max_duration_s, 0) DESC",
            (cutoff,),
        ).fetchall()
        out = []
        for r in rows:
            out.append({
                "job": str(r["job"]),
                "runs": int(r["runs"]),
                "errors": int(r["errors"] or 0),
                "avg_duration_s": round(float(r["avg_duration_s"]), 1) if r["avg_duration_s"] is not None else None,
                "max_duration_s": round(float(r["max_duration_s"]), 1) if r["max_duration_s"] is not None else None,
                "avg_cpu_s": round(float(r["avg_cpu_s"]), 2) if r["avg_cpu_s"] is not None else None,
                "max_cpu_s": round(float(r["max_cpu_s"]), 2) if r["max_cpu_s"] is not None else None,
                "max_rss_mb": round(float(r["max_rss_mb"]), 1) if r["max_rss_mb"] is not None else None,
                "last_started_at": str(r["last_started_at"]),
            })
        return out

    def admin_system_series(self, hours: int = 24, max_points: int = 240) -> dict:
        """Query stored system series, peaks, route histograms, slow requests, and cron usage."""
        now = datetime.utcnow()
        cutoff = (now - timedelta(hours=hours)).isoformat(timespec="seconds")
        cutoff_hour = (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H")
        # Deliberately omit detail_json here; load it only for the <=20 chosen peak rows.
        raw_rows = [
            dict(r)
            for r in self._conn.execute(
                "SELECT id, ts, role, "
                "mem_total_mb, mem_used_mb, swap_used_mb, "
                "cgroup_mem_mb, cgroup_mem_max_mb, "
                "cpu_pct, iowait_pct, steal_pct, load_1m, "
                "psi_mem_some, psi_mem_full, psi_cpu_some, psi_io_some, "
                "api_rss_mb, api_pss_mb, api_count, "
                "frontend_rss_mb, cron_rss_mb, cron_count, active_crons, dev_rss_mb, "
                "self_rss_mb, self_pss_mb, self_private_dirty_mb, self_swap_mb, "
                "emb_vectors_mb, emb_texts_mb, "
                "inflight_peak, sse_peak, req_count, req_p95_ms, "
                "io_read_mb, io_write_mb "
                "FROM system_samples WHERE ts >= ? ORDER BY ts ASC, id ASC",
                (cutoff,),
            ).fetchall()
        ]

        def _parse_list(val: object) -> list[str]:
            if not val:
                return []
            if isinstance(val, list):
                return [str(x) for x in val]
            try:
                parsed = json.loads(str(val))
                return [str(x) for x in parsed] if isinstance(parsed, list) else []
            except (ValueError, TypeError):
                return []

        def _parse_detail(val: object) -> dict:
            if not val:
                return {}
            try:
                parsed = json.loads(str(val))
                return parsed if isinstance(parsed, dict) else {}
            except (ValueError, TypeError):
                return {}

        def _max_opt(items: list[dict], key: str) -> float | None:
            vals = [float(x[key]) for x in items if x.get(key) is not None]
            return round(max(vals), 2) if vals else None

        def _max_int(items: list[dict], key: str) -> int | None:
            vals = [int(x[key]) for x in items if x.get(key) is not None]
            return max(vals) if vals else None

        def _row_to_point(group: list[dict]) -> dict:
            crons: list[str] = []
            seen_c: set[str] = set()
            for g in group:
                for c in _parse_list(g.get("active_crons")):
                    if c not in seen_c:
                        seen_c.add(c)
                        crons.append(c)
            req_vals = [int(g["req_count"]) for g in group if g.get("req_count") is not None]
            return {
                "ts": str(group[-1]["ts"]),
                "mem_used_mb": _max_opt(group, "mem_used_mb"),
                "mem_total_mb": _max_opt(group, "mem_total_mb"),
                "swap_used_mb": _max_opt(group, "swap_used_mb"),
                "cgroup_mem_mb": _max_opt(group, "cgroup_mem_mb"),
                "cgroup_mem_max_mb": _max_opt(group, "cgroup_mem_max_mb"),
                "cpu_pct": _max_opt(group, "cpu_pct"),
                "iowait_pct": _max_opt(group, "iowait_pct"),
                "steal_pct": _max_opt(group, "steal_pct"),
                "load_1m": _max_opt(group, "load_1m"),
                "psi_mem_some": _max_opt(group, "psi_mem_some"),
                "psi_mem_full": _max_opt(group, "psi_mem_full"),
                "psi_cpu_some": _max_opt(group, "psi_cpu_some"),
                "psi_io_some": _max_opt(group, "psi_io_some"),
                "api_rss_mb": _max_opt(group, "api_rss_mb"),
                "api_pss_mb": _max_opt(group, "api_pss_mb"),
                "api_count": _max_int(group, "api_count"),
                "frontend_rss_mb": _max_opt(group, "frontend_rss_mb"),
                "cron_rss_mb": _max_opt(group, "cron_rss_mb"),
                "cron_count": _max_int(group, "cron_count"),
                "active_crons": crons,
                "dev_rss_mb": _max_opt(group, "dev_rss_mb"),
                "self_rss_mb": _max_opt(group, "self_rss_mb"),
                "self_pss_mb": _max_opt(group, "self_pss_mb"),
                "self_private_dirty_mb": _max_opt(group, "self_private_dirty_mb"),
                "self_swap_mb": _max_opt(group, "self_swap_mb"),
                "emb_vectors_mb": _max_opt(group, "emb_vectors_mb"),
                "emb_texts_mb": _max_opt(group, "emb_texts_mb"),
                "inflight_peak": _max_int(group, "inflight_peak"),
                "sse_peak": _max_int(group, "sse_peak"),
                "req_count": sum(req_vals) if req_vals else 0,
                "req_p95_ms": _max_opt(group, "req_p95_ms"),
                "io_read_mb": round(sum(float(g["io_read_mb"]) for g in group if g.get("io_read_mb") is not None), 2)
                if any(g.get("io_read_mb") is not None for g in group) else None,
                "io_write_mb": round(sum(float(g["io_write_mb"]) for g in group if g.get("io_write_mb") is not None), 2)
                if any(g.get("io_write_mb") is not None for g in group) else None,
            }

        if len(raw_rows) <= max_points:
            points = [_row_to_point([r]) for r in raw_rows]
        else:
            step = len(raw_rows) / max_points
            points = []
            for i in range(max_points):
                start = int(i * step)
                end = int((i + 1) * step)
                if end > start:
                    points.append(_row_to_point(raw_rows[start:end]))

        cpu_vals = [float(r["cpu_pct"]) for r in raw_rows if r.get("cpu_pct") is not None]
        total_req = sum(int(r["req_count"]) for r in raw_rows if r.get("req_count") is not None)
        summary = {
            "sample_count": len(raw_rows),
            "peak_mem_used_mb": _max_opt(raw_rows, "mem_used_mb"),
            "peak_swap_used_mb": _max_opt(raw_rows, "swap_used_mb"),
            "peak_cgroup_mem_mb": _max_opt(raw_rows, "cgroup_mem_mb"),
            "peak_api_rss_mb": _max_opt(raw_rows, "api_rss_mb"),
            "peak_frontend_rss_mb": _max_opt(raw_rows, "frontend_rss_mb"),
            "peak_cron_rss_mb": _max_opt(raw_rows, "cron_rss_mb"),
            "peak_dev_rss_mb": _max_opt(raw_rows, "dev_rss_mb"),
            "peak_cpu_pct": _max_opt(raw_rows, "cpu_pct"),
            "avg_cpu_pct": round(sum(cpu_vals) / len(cpu_vals), 1) if cpu_vals else None,
            "peak_load_1m": _max_opt(raw_rows, "load_1m"),
            "peak_psi_mem_full": _max_opt(raw_rows, "psi_mem_full"),
            "peak_psi_io_some": _max_opt(raw_rows, "psi_io_some"),
            "max_api_count": _max_int(raw_rows, "api_count"),
            "total_requests": total_req,
        }

        def _pick_deduped_peaks(
            candidates: list[tuple[float, dict]], limit: int = 10, min_gap_s: float = 900.0
        ) -> list[tuple[float, dict]]:
            def _parse_ts(ts_str: object) -> float | None:
                try:
                    return datetime.fromisoformat(str(ts_str).replace("Z", "+00:00")).timestamp()
                except ValueError:
                    return None

            ordered = sorted(candidates, key=lambda pair: pair[0], reverse=True)
            chosen: list[tuple[float, dict]] = []
            chosen_ts: list[float] = []
            for val, row in ordered:
                t = _parse_ts(row.get("ts"))
                if t is not None and any(abs(t - prev) < min_gap_s for prev in chosen_ts):
                    continue
                chosen.append((val, row))
                if t is not None:
                    chosen_ts.append(t)
                if len(chosen) >= limit:
                    break
            return chosen

        ram_candidates = [
            (float(r["mem_used_mb"] if r.get("mem_used_mb") is not None else (r["cgroup_mem_mb"] if r.get("cgroup_mem_mb") is not None else (r.get("self_rss_mb") or 0.0))), r)
            for r in raw_rows
            if any(r.get(k) is not None for k in ("mem_used_mb", "cgroup_mem_mb", "self_rss_mb"))
        ]
        ram_picked = _pick_deduped_peaks(ram_candidates, limit=10, min_gap_s=900.0)

        cpu_candidates = [
            (float(r["cpu_pct"] if r.get("cpu_pct") is not None else (r.get("load_1m") or 0.0)), r)
            for r in raw_rows
            if r.get("cpu_pct") is not None or r.get("load_1m") is not None
        ]
        cpu_picked = _pick_deduped_peaks(cpu_candidates, limit=10, min_gap_s=900.0)

        peak_ids = sorted({int(r["id"]) for _, r in ram_picked + cpu_picked if r.get("id") is not None})
        detail_by_id: dict[int, object] = {}
        if peak_ids:
            placeholders = ",".join("?" * len(peak_ids))
            for dr in self._conn.execute(
                f"SELECT id, detail_json FROM system_samples WHERE id IN ({placeholders})",
                peak_ids,
            ).fetchall():
                detail_by_id[int(dr["id"])] = dr["detail_json"]
            for _, r in ram_picked + cpu_picked:
                rid = r.get("id")
                if rid is None or detail_by_id.get(int(rid)) is not None:
                    continue
                try:
                    pt = datetime.fromisoformat(str(r["ts"]).replace("Z", "+00:00"))
                except ValueError:
                    continue
                lo_ts = (pt - timedelta(minutes=10)).isoformat(timespec="seconds")
                hi_ts = (pt + timedelta(minutes=10)).isoformat(timespec="seconds")
                near = self._conn.execute(
                    "SELECT detail_json FROM system_samples "
                    "WHERE detail_json IS NOT NULL AND ts BETWEEN ? AND ? "
                    "ORDER BY ABS(strftime('%s', ts) - strftime('%s', ?)) ASC LIMIT 1",
                    (lo_ts, hi_ts, str(r["ts"])),
                ).fetchone()
                if near is not None:
                    detail_by_id[int(rid)] = near["detail_json"]

        def _to_peak(r: dict, kind: str, metric: float) -> dict:
            detail = _parse_detail(detail_by_id.get(int(r["id"])) if r.get("id") is not None else None)
            top_procs = detail.get("top_processes") if isinstance(detail.get("top_processes"), list) else []
            top_p = None
            if top_procs:
                if kind == "cpu":
                    cand = max(top_procs, key=lambda p: float(p.get("cpu_pct") or 0.0))
                    top_p = f"{cand.get('label', '?')} ({float(cand.get('cpu_pct') or 0.0):.1f} % CPU, {float(cand.get('rss_mb') or 0.0):.0f} MB)"
                else:
                    cand = max(top_procs, key=lambda p: float(p.get("rss_mb") or 0.0))
                    top_p = f"{cand.get('label', '?')} ({float(cand.get('rss_mb') or 0.0):.0f} MB)"
            return {
                "kind": kind,
                "ts": str(r["ts"]),
                "value": round(metric, 2),
                "mem_used_mb": round(float(r["mem_used_mb"]), 1) if r.get("mem_used_mb") is not None else None,
                "cgroup_mem_mb": round(float(r["cgroup_mem_mb"]), 1) if r.get("cgroup_mem_mb") is not None else None,
                "swap_used_mb": round(float(r["swap_used_mb"]), 1) if r.get("swap_used_mb") is not None else None,
                "cpu_pct": round(float(r["cpu_pct"]), 1) if r.get("cpu_pct") is not None else None,
                "load_1m": round(float(r["load_1m"]), 2) if r.get("load_1m") is not None else None,
                "api_count": int(r["api_count"]) if r.get("api_count") is not None else None,
                "inflight_peak": int(r["inflight_peak"]) if r.get("inflight_peak") is not None else None,
                "active_crons": _parse_list(r.get("active_crons")),
                "top_process": top_p,
            }

        ram_peaks = [_to_peak(r, "ram", v) for v, r in ram_picked]
        cpu_peaks = [_to_peak(r, "cpu", v) for v, r in cpu_picked]

        # Aggregate hourly route histograms over the requested window.
        n_buckets = len(self.SYSTEM_LATENCY_BUCKETS_MS) + 1
        route_rows = self._conn.execute(
            "SELECT method, route, count, status_2xx, status_4xx, status_5xx, "
            "sum_ms, max_ms, sum_cpu_ms, cpu_count, sum_bytes_out, buckets "
            "FROM request_metrics_hourly WHERE hour >= ?",
            (cutoff_hour,),
        ).fetchall()
        by_route: dict[tuple[str, str], dict] = {}
        for r in route_rows:
            key = (str(r["method"]), str(r["route"]))
            agg = by_route.get(key)
            try:
                rb = json.loads(r["buckets"])
                if not isinstance(rb, list) or len(rb) != n_buckets:
                    rb = [0] * n_buckets
            except (ValueError, TypeError):
                rb = [0] * n_buckets
            if agg is None:
                agg = {
                    "method": key[0],
                    "route": key[1],
                    "count": 0,
                    "status_2xx": 0,
                    "status_4xx": 0,
                    "status_5xx": 0,
                    "sum_ms": 0.0,
                    "max_ms": 0.0,
                    "sum_cpu_ms": 0.0,
                    "cpu_count": 0,
                    "sum_bytes_out": 0,
                    "buckets": [0] * n_buckets,
                }
                by_route[key] = agg
            agg["count"] += int(r["count"])
            agg["status_2xx"] += int(r["status_2xx"])
            agg["status_4xx"] += int(r["status_4xx"])
            agg["status_5xx"] += int(r["status_5xx"])
            agg["sum_ms"] += float(r["sum_ms"])
            agg["max_ms"] = max(agg["max_ms"], float(r["max_ms"]))
            agg["sum_cpu_ms"] += float(r["sum_cpu_ms"])
            agg["cpu_count"] += int(r["cpu_count"])
            agg["sum_bytes_out"] += int(r["sum_bytes_out"])
            agg["buckets"] = [agg["buckets"][i] + int(rb[i]) for i in range(n_buckets)]

        routes = []
        for agg in by_route.values():
            cnt = agg["count"]
            cpu_cnt = agg["cpu_count"]
            max_ms = round(agg["max_ms"], 1)
            p50 = self._histogram_percentile(agg["buckets"], 0.50, max_ms=max_ms)
            p95 = self._histogram_percentile(agg["buckets"], 0.95, max_ms=max_ms)
            routes.append({
                "method": agg["method"],
                "route": agg["route"],
                "count": cnt,
                "status_2xx": agg["status_2xx"],
                "status_4xx": agg["status_4xx"],
                "status_5xx": agg["status_5xx"],
                "avg_ms": round(agg["sum_ms"] / cnt, 1) if cnt > 0 else 0.0,
                "p50_ms": p50,
                "p95_ms": p95,
                "max_ms": max_ms,
                "sum_ms": round(agg["sum_ms"], 1),
                "avg_cpu_ms": round(agg["sum_cpu_ms"] / cpu_cnt, 1) if cpu_cnt > 0 else None,
                "avg_bytes_out": int(agg["sum_bytes_out"] / cnt) if cnt > 0 else 0,
            })
        routes.sort(key=lambda x: x["sum_ms"], reverse=True)

        slow_rows = self._conn.execute(
            "SELECT ts, method, route, status, duration_ms, ttfb_ms, cpu_ms, rss_mb, rss_delta_mb, is_stream "
            "FROM slow_requests WHERE ts >= ? ORDER BY duration_ms DESC LIMIT 40",
            (cutoff,),
        ).fetchall()
        slow_requests = [
            {
                "ts": str(r["ts"]),
                "method": str(r["method"]),
                "route": str(r["route"]),
                "status": int(r["status"]),
                "duration_ms": float(r["duration_ms"]),
                "ttfb_ms": float(r["ttfb_ms"]) if r["ttfb_ms"] is not None else None,
                "cpu_ms": float(r["cpu_ms"]) if r["cpu_ms"] is not None else None,
                "rss_mb": float(r["rss_mb"]) if r["rss_mb"] is not None else None,
                "rss_delta_mb": float(r["rss_delta_mb"]) if r["rss_delta_mb"] is not None else None,
                "is_stream": bool(r["is_stream"]),
            }
            for r in slow_rows
        ]

        return {
            "hours": hours,
            "summary": summary,
            "points": points,
            "ram_peaks": ram_peaks,
            "cpu_peaks": cpu_peaks,
            "routes": routes[:60],
            "slow_requests": slow_requests,
            "cron_resources": self.cron_resources(days=30),
        }
