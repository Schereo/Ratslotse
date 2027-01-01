"""Simple in-memory sliding-window rate limiter — no external deps.

Every call keeps its own timestamp; a bucket counts the calls of the last
``window_seconds``. There is no fixed window that resets at a boundary.
The buckets live in process memory, so two processes (blue/green cutover)
count separately for a moment."""
from __future__ import annotations

import ipaddress
import os
import threading
import time
from collections import defaultdict

from fastapi import HTTPException, Request, status

_CLEANUP_INTERVAL = 300  # seconds between expired-entry sweeps


class RateLimiter:
    def __init__(self, max_calls: int, window_seconds: int) -> None:
        self.max_calls = max_calls
        self.window = window_seconds
        self._calls: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()
        self._last_cleanup = time.monotonic()

    def _key(self, request: Request) -> str:
        # Trust request.client.host — set to the real client IP by
        # ProxyHeadersMiddleware (which only trusts 127.0.0.1/::1).
        host = request.client.host if request.client else "unknown"
        # IPv6 je /64 zählen: Ein Anschluss bekommt meist ein ganzes /64, und
        # je Adresse gezählt hätte jede Bremse dort Millionen eigene Eimer
        # (zweite Prüfung 10/2026, F13).
        if ":" in host:
            try:
                return str(ipaddress.ip_network(f"{host}/64", strict=False))
            except ValueError:
                return host
        return host

    def _cleanup(self, now: float) -> None:
        """Evict expired buckets to prevent unbounded memory growth."""
        expired = [k for k, calls in self._calls.items() if not any(now - t < self.window for t in calls)]
        for k in expired:
            del self._calls[k]
        self._last_cleanup = now

    def ist_voll(self, *, subject: str | int) -> bool:
        """Ist der Eimer dieses Kontos voll? Zählt selbst NICHT mit — für
        Bremsen, die nur Fehlversuche zählen (``zaehlen``)."""
        if os.environ.get("DISABLE_RATE_LIMIT") == "1":
            return False
        now = time.monotonic()
        with self._lock:
            calls = [t for t in self._calls.get(f"account:{subject}", []) if now - t < self.window]
            return len(calls) >= self.max_calls

    def zaehlen(self, *, subject: str | int) -> None:
        """Einen Fehlversuch für dieses Konto vermerken."""
        if os.environ.get("DISABLE_RATE_LIMIT") == "1":
            return
        now = time.monotonic()
        key = f"account:{subject}"
        with self._lock:
            if now - self._last_cleanup > _CLEANUP_INTERVAL:
                self._cleanup(now)
            self._calls[key] = [t for t in self._calls[key] if now - t < self.window] + [now]

    def check(self, request: Request, *, subject: str | int | None = None, count: int = 1) -> None:
        """Count a request (or ``count`` items in a batch) in a sliding-window bucket.

        Authenticated, expensive endpoints can pass a stable account id as
        ``subject``. Anonymous endpoints deliberately keep using the network
        address. Prefixes prevent an account id from ever sharing a bucket
        with an equal-looking IP address.
        """
        if os.environ.get("DISABLE_RATE_LIMIT") == "1":
            return
        n = max(1, count)
        key = f"account:{subject}" if subject is not None else f"ip:{self._key(request)}"
        now = time.monotonic()
        with self._lock:
            if now - self._last_cleanup > _CLEANUP_INTERVAL:
                self._cleanup(now)
            calls = [t for t in self._calls[key] if now - t < self.window]
            if len(calls) + n > self.max_calls:
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "Zu viele Anfragen. Bitte warte einen Moment.",
                    headers={"Retry-After": str(self.window)},
                )
            calls.extend([now] * n)
            self._calls[key] = calls


# Themen-Beschreibung (RL-U17): jeder Aufruf ist eine LLM-Anfrage. Großzügig
# genug fürs Ausprobieren beim Anlegen („neu generieren"), eng genug, dass
# niemand damit Kosten treiben kann.
topic_describe_limiter = RateLimiter(max_calls=20, window_seconds=300)
# Vorschlagsfragen (council/vorschlagsfragen.py): jede noch nicht gespeicherte
# Seite ist ein Modellaufruf. Wer schneller blättert als dreißig neue Seiten in
# fünf Minuten, bekommt die festen Fragen statt eines Fehlers.
page_questions_limiter = RateLimiter(max_calls=30, window_seconds=300)
# Seitenbilder (council/page_images.py): das erste Bild einer Unterlage holt
# das ganze PDF vom Ratsinfo. Wer in der Auswahl blättert, braucht ein paar
# Dutzend; die Grenze hält jemanden ab, den Server als PDF-Renderer zu nutzen.
page_image_limiter = RateLimiter(max_calls=150, window_seconds=300)
# Themen anlegen und ändern rechnen den Beschluss-Abgleich sofort mit — das
# sind rund 3 s Cross-Encoder auf der CPU je Aufruf, auf derselben Maschine,
# die die Website ausliefert. Ohne Bremse wären das die einzigen teuren
# Endpunkte ganz ohne eine; eine Anlege-Schleife legte damit die ganze Seite
# lahm. Zwölf in fünf Minuten ist weit mehr, als ein Mensch je braucht.
topic_match_limiter = RateLimiter(max_calls=12, window_seconds=300)
# Browser-Fehlermeldungen (`/api/client-errors`). Der Endpunkt ist OFFEN —
# ein Fehler kann jeden treffen, auch jemanden ohne Konto, und gerade der
# Anmeldebildschirm ist eine Stelle, an der etwas kaputtgehen kann.
#
# Damit ist er fremde Eingabe, und die Bremse ist Pflicht: Ohne sie schriebe
# uns eine kaputte Seite in einer Endlosschleife (oder jemand mit einer
# Schleife von Hand) die Tabelle voll. 20 in fünf Minuten reichen für einen
# echten Fehlerfall und für eine Seite, die mehrere Fehler auf einmal wirft.
client_error_limiter = RateLimiter(max_calls=20, window_seconds=300)
# The public search (`/api/council/public-search`, page `/suche`): open to
# everyone, agents included, and each call is a full-text query on the
# machine that serves the website. An agent researching one question fires
# ten or twenty searches; sixty in five minutes leaves room for that and none
# for a loop. The page forwards the reader's address (X-Forwarded-For) —
# without it every guest would share the bucket of the Next server.
public_search_limiter = RateLimiter(max_calls=60, window_seconds=300)
#: E-mail and phone on the person page: plenty for somebody who looks up a few
#: council members, too few to collect everybody's.
person_contact_limiter = RateLimiter(max_calls=10, window_seconds=3600)
login_limiter = RateLimiter(max_calls=10, window_seconds=60)
#: The request for a passkey, not yet an attempt: the sign-in page asks for one
#: on every visit, so that the browser can suggest passkeys in the e-mail
#: field. In the bucket of ``login_limiter`` a household reloading the page a
#: few times would lock itself out of signing in.
passkey_options_limiter = RateLimiter(max_calls=30, window_seconds=60)
#: Following a topic by mail (``routers/follow.py``): each request sends a mail
#: to an address nobody has proven to be theirs. Per connection; per address,
#: whoever asks; and all together, so that a flood from many connections ends
#: before it hurts the mail delivery of everybody else.
follow_limiter = RateLimiter(max_calls=5, window_seconds=600)
follow_target_limiter = RateLimiter(max_calls=3, window_seconds=24 * 3600)
follow_total_limiter = RateLimiter(max_calls=60, window_seconds=3600)
#: Opening and confirming the link sends nothing.
follow_link_limiter = RateLimiter(max_calls=30, window_seconds=300)
#: The unsubscribe page (``routers/unsubscribe.py``): a link opened a few times
#: over, not a search for a valid signature.
unsubscribe_limiter = RateLimiter(max_calls=30, window_seconds=300)
# Fehlgeschlagene Anmeldungen je KONTO (die Adresse aus dem Formular). Die
# Bremse oben zählt je Netzadresse; wer von vielen Adressen aus gegen EIN
# Konto rät, lief an ihr vorbei (zweite Prüfung 10/2026, F13). Zwanzig in
# einer Viertelstunde: genug für jeden Vertipper, zu wenig zum Raten. Der
# Preis: Wer es darauf anlegt, kann ein Konto für eine Viertelstunde von der
# Passwort-Anmeldung aussperren — „Passwort vergessen" und Apple gehen weiter.
login_fail_limiter = RateLimiter(max_calls=20, window_seconds=900)
register_limiter = RateLimiter(max_calls=5, window_seconds=300)
# Registrierungsversuche auf eine SCHON VORHANDENE Adresse — das ist der Weg,
# auf dem man abfragt, wer ein Konto hat. Strenger als oben: drei je Stunde
# und Netzadresse (zweite Prüfung 10/2026, F16).
register_duplicate_limiter = RateLimiter(max_calls=3, window_seconds=3600)
# Der Hinweis an die Besitzerin der Adresse geht höchstens einmal je Stunde.
register_notice_limiter = RateLimiter(max_calls=1, window_seconds=3600)
forgot_password_limiter = RateLimiter(max_calls=5, window_seconds=900)
verify_email_limiter = RateLimiter(max_calls=5, window_seconds=900)
# Bestätigungscode eintippen: pro Konto, pro IP und pro Zieladresse. Die
# Sperre nach fünf Fehlversuchen je Code sitzt atomar im Store; die drei
# Bremsen verhindern, dass viele Wegwerf-Konten parallel gegen dieselbe
# fremde Adresse raten (F8/F33).
verify_code_limiter = RateLimiter(max_calls=10, window_seconds=900)
verify_code_ip_limiter = RateLimiter(max_calls=15, window_seconds=900)
verify_code_target_limiter = RateLimiter(max_calls=10, window_seconds=3600)
# Adresswechsel: angemeldet, verschickt aber Mails an eine frei gewählte
# Adresse. Pro KONTO (5/15 min), pro IP (10/h) und pro Zieladresse über alle
# Konten hinweg (3/h, geteilt mit erneut-senden) gebremst (F8/F14).
change_email_limiter = RateLimiter(max_calls=5, window_seconds=900)
change_email_ip_limiter = RateLimiter(max_calls=10, window_seconds=3600)
email_code_issue_target_limiter = RateLimiter(max_calls=3, window_seconds=3600)
# Hinweis an eine bereits registrierte Adresse bei fremdem Adresswechsel:
# höchstens einmal je Stunde (wie register_notice_limiter, F14).
change_email_notice_limiter = RateLimiter(max_calls=1, window_seconds=3600)
# Jede Prüfung des AKTUELLEN Passworts aus einer laufenden Sitzung heraus
# (Passwort ändern, Adresse ändern, Konto löschen). Das Passwort ist die
# Schwelle, die eine gestohlene Sitzung NICHT überspringen soll — ohne Bremse
# war jeder dieser Endpunkte ein unbegrenztes Rate-Orakel dafür
# (Sicherheitsprüfung 10/2026, F15). Pro Konto, aus demselben Grund wie oben.
reauth_limiter = RateLimiter(max_calls=10, window_seconds=900)
# „Frag den Rat" ist der einzige Endpoint, der pro Aufruf LLM-Kosten erzeugt —
# großzügig genug für echtes Nachfragen, aber kein offener Geldhahn.
qa_limiter = RateLimiter(max_calls=10, window_seconds=600)
# Lottis Erklärung: ein Zehntel einer KI-Frage je Aufruf (kein Retrieval, kein
# Reranker, 350 Tokens Antwort) — und drei Wege kommen ganz ohne Modell aus.
# Dafür kommen die Klicks im Sekundentakt, wenn jemand eine Seite erkundet;
# die zehn der KI-Frage wären nach einer Minute Stöbern aufgebraucht.
# 30 in zehn Minuten deckt das, darüber ist es kein Mensch mehr.
assistant_limiter = RateLimiter(max_calls=30, window_seconds=600)
# Die Ereignis-Meldungen aus Lottis Fenster kosten nichts (ein INSERT je
# Konto und Tag) und kommen häufiger: Öffnen, Anstupser gezeigt, Ja, Nein.
# 60 in zehn Minuten deckt jede ehrliche Sitzung.
assistant_event_limiter = RateLimiter(max_calls=60, window_seconds=600)
# Dieselbe Sorte aus der übrigen Oberfläche (``POST /api/activity/event``): ein
# INSERT je Konto und Tag, ausgelöst von Hand. Gleiches Maß wie bei Lotti.
ui_event_limiter = RateLimiter(max_calls=60, window_seconds=600)
# Daumen-Feedback ist anonym beschreibbar — ohne Limit ließe sich die Tabelle
# (und mit ihr Backups + Off-Site-Mirror) per Skript um Gigabytes aufblähen.
# 20 pro 10 Minuten deckt jedes ehrliche Gespräch, auch mit Grund-Nachträgen.
qa_feedback_limiter = RateLimiter(max_calls=20, window_seconds=600)
# Seitenaufrufe: offen und häufig — jeder Routenwechsel meldet einen. 120 in
# zehn Minuten deckt auch hektisches Stöbern (alle fünf Sekunden eine Seite);
# darüber ist es kein Mensch mehr. Die Tabelle ist ohnehin durch die
# Positivliste in kern/seitenaufrufe.py gedeckelt — die Bremse schützt die
# Schreiblast, nicht den Inhalt.
page_view_limiter = RateLimiter(max_calls=120, window_seconds=600)
# „Stimmt das?" an den Städte-Urteilen (Ideen und Bewegungen): je Konto, nicht
# je Adresse. Ein Klick je Karte, umentscheiden erlaubt — 60 in zehn Minuten
# deckt eine Durchsicht ganzer Themenfelder; ein Skript, das Freitext in die
# Tabelle schüttet, nicht.
cities_feedback_limiter = RateLimiter(max_calls=60, window_seconds=600)
partei_meinungen_limiter = RateLimiter(max_calls=15, window_seconds=600)
#: Nachladen des Debatten-Bausteins: je Antwort einmal, automatisch.
debatten_limiter = RateLimiter(max_calls=30, window_seconds=600)
#: The word search of the page "Trends" reads every debate (up to 0.5 s).
trend_word_limiter = RateLimiter(max_calls=60, window_seconds=600)
#: The same search without an account (page ``/analyse``). Guests are counted per
#: address, and one address of a mobile network stands for many phones.
trend_word_guest_limiter = RateLimiter(max_calls=240, window_seconds=600)
qa_share_limiter = RateLimiter(max_calls=10, window_seconds=600)
# Öffentliche Share-Links brauchen nach App-Store-Richtlinie 1.2 einen
# Meldeweg ohne Konto. Drei Meldungen in zehn Minuten reichen für einen
# Menschen; das enge Limit verhindert, dass Bots das Moderations-Postfach
# fluten oder fremde Shares automatisiert markieren.
qa_share_report_limiter = RateLimiter(max_calls=3, window_seconds=600)
# „Gehört nicht hierher" in Mein Viertel: je Konto gezählt. Die erste Meldung
# zu einem Vorhaben schickt eine Mail an die Redaktion — ohne Bremse ließe
# sich das Postfach mit einem Konto und 199 Vorhaben fluten. The hour is the
# finding of the security check of 08.10.2026 (F19); a second definition with
# ten minutes further down had overridden it until 12/2026.
district_report_limiter = RateLimiter(max_calls=10, window_seconds=3600)
# Das Kontaktformular auf /hilfe ist der einzige Schreib-Endpoint ganz ohne
# Konto — also der einzige, den ein Bot ohne Vorleistung findet. Eng wie
# „Passwort vergessen": Wer ehrlich schreibt, braucht keinen zweiten Versuch
# in derselben Viertelstunde; ein Skript kann so weder die Tabelle aufblähen
# noch unser Resend-Kontingent leerlaufen lassen.
support_limiter = RateLimiter(max_calls=5, window_seconds=900)
# Der Feedback-Dialog (angemeldet) schickt je Einreichung eine Mail an den
# Betrieb und legt eine Zeile an — bis 10/2026 ohne jede Bremse: Ein Konto
# hätte das Postfach und das Resend-Kontingent in einer Schleife leeren
# können. Je Konto gezählt; zehn in einer Stunde deckt jede ehrliche Runde
# „noch was vergessen".
feedback_limiter = RateLimiter(max_calls=10, window_seconds=3600)

# Tippspiel zur Ratswahl (docs/plan-tippspiel-ratswahl.md). Öffentlich, ohne
# Konto — die IP ist alles, was sich zählen lässt, und genau da liegt die
# Falle: Eine Wahlparty hinter einem WLAN ist EINE Adresse, hinter der
# 20–30 Leute gleichzeitig beitreten und tippen. Die Grenzen liegen deshalb
# bewusst hoch — sie sollen ein Skript bremsen, nicht die Runde im Zimmer.
prediction_join_limiter = RateLimiter(max_calls=60, window_seconds=600)
prediction_tip_limiter = RateLimiter(max_calls=240, window_seconds=600)
