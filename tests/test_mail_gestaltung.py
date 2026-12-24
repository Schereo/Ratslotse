"""Wie eine Benachrichtigung aussieht und wohin sie führt.

Gemeldet am 05.08.2026: „Das Mailtemplate ist hässlich ohne Logo, der Body ist
nicht gut strukturiert, und der Hauptlink sollte zu Ratslotse führen."

Beim Nachsehen kam ein dritter, unsichtbarer Fehler dazu: Die Adresse, die an
die Warteschlange ging, war die des Ratsinformationssystems — und
``lib/push.ts`` springt nur bei einem führenden „/". Das Antippen einer
Mitteilung tat also nichts. Genau diese Regel hält der erste Test fest.
"""
from __future__ import annotations

from dataclasses import dataclass

from council import themen_mail, watcher
from kern import digest_email


@dataclass
class _Item:
    item_number: str
    title: str
    template_number: str = ""
    kvonr: int | None = None
    is_public: bool = True


@dataclass
class _Sitzung:
    ksinr: int
    committee: str
    session_date: str
    session_time: str
    url: str
    agenda_items: list


def _sitzung(*tops: tuple[str, str]) -> _Sitzung:
    return _Sitzung(
        ksinr=4711,
        committee="Ausschuss für Stadtgrün, Umwelt und Klima",
        session_date="2026-08-13",
        session_time="17:00",
        url="https://buergerinfo.oldenburg.de/si0057.php?__ksinr=4711",
        agenda_items=[_Item(n, t) for n, t in tops],
    )


# --- wohin die Meldung führt ------------------------------------------------

def test_absolut_macht_aus_dem_pfad_eine_mailtaugliche_adresse():
    """In einer E-Mail gibt es keine Basis, gegen die ein relativer Link
    aufgelöst werden könnte — der Pfad der Warteschlange muss vollständig
    werden. (Das Tap-Ziel selbst bleibt ein Pfad, siehe test_notify.)"""
    assert digest_email.absolut("/council?x=1") == f"{digest_email.APP_BASE_URL}/council?x=1"
    # Ein Ratsinfo-Link ist schon vollständig und bleibt unangetastet.
    fremd = "https://buergerinfo.oldenburg.de/si0057.php?__ksinr=1"
    assert digest_email.absolut(fremd) == fremd
    assert digest_email.absolut("") == digest_email.APP_BASE_URL


def test_hauptweg_fuehrt_in_die_app_ratsinfo_bleibt_nebenlink():
    s = _sitzung(("Ö 6", "Baumschutzsatzung"))
    html = watcher._format_alert(s, {0: ["Ö 6"]}, [{"name": "Bäume"}])

    assert f"{digest_email.APP_BASE_URL}/council?tab=sessions&ksinr=4711" in html
    assert "si0057.php?__ksinr=4711" in html          # Quelle bleibt erreichbar
    # …aber als Nebenlink NACH dem Knopf, nicht als Hauptweg.
    assert html.index("Tagesordnung ansehen") < html.index("Ratsinformationssystem")


# --- wie sie aussieht -------------------------------------------------------

def test_tagesordnungspunkte_stehen_als_liste():
    """Vorher waren sie mit „; " zu einem Absatz verkettet — bei einem halben
    Dutzend Treffern fand man den eigenen Punkt darin nicht wieder."""
    s = _sitzung(("Ö 6", "Baumschutzsatzung"), ("Ö 9", "Kompensation"), ("Ö 13", "Windkraft"))
    html = watcher._format_alert(s, {0: ["Ö 6", "Ö 9", "Ö 13"]}, [{"name": "Bäume"}])

    assert html.count("<li") == 3
    kopf = html.split("<ul")[0]
    assert "; " not in kopf
    assert "Ausschuss für Stadtgrün, Umwelt und Klima" in kopf and "13. August" in kopf


def test_huelle_traegt_das_logo_als_absolute_adresse():
    """Mail-Programme laden nur absolute HTTPS-Bilder — ein Pfad bliebe leer."""
    html = digest_email.render_html_email("Betreff", "<p>Text</p>", greeting_name="Tim")
    assert digest_email.LOGO_URL.startswith("https://")
    assert digest_email.LOGO_URL in html
    assert "Moin Tim," in html


def test_kopfzeile_ist_eine_tabelle():
    """Outlook rendert mit der Word-Engine und kennt kein flex/gap — Logo und
    Schriftzug lägen dort untereinander."""
    html = digest_email.kopfzeile("Unterzeile")
    assert "<table role='presentation'" in html
    assert "display:flex" not in html


# --- was Nutzertext anrichten darf -----------------------------------------

def test_top_titel_wird_entschaerft():
    s = _sitzung(("Ö 6", "Kompensation <script>alert(1)</script>"))
    html = watcher._format_alert(s, {0: ["Ö 6"]}, [{"name": "x"}])
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_betreff_bleibt_einzeilig_und_gekappt():
    """Themennamen kommen von Nutzer*innen. Ein Zeilenumbruch hat in einer
    Betreffzeile nichts zu suchen — Mail-Header sind zeilenbasiert."""
    assert "\n" not in watcher._einzeilig("Zeile eins\nZeile zwei")
    assert watcher._einzeilig("Zeile eins\nZeile zwei") == "Zeile eins Zeile zwei"

    lang = watcher._einzeilig("x" * 200)
    assert len(lang) <= 90 and lang.endswith("…")

    title = watcher._titel_themen(["Bäume\nund\tGrünflächen"])
    assert title == "„Bäume und Grünflächen“ kommt auf den Tisch"


# --- angereicherte Themen-Mail (N2): Schutz vor stillen Fehlern ------------

class _FakeStore:
    def __init__(self, *, social=None, summaries=None, vorlage=None, beratungen=None,
                 decisions=None, args_view=None, course_items=None):
        self._social = social or {}
        self._summaries = summaries or {}
        self._vorlage = vorlage
        self._beratungen = beratungen or []
        self._decisions = decisions or []
        self._args_view = args_view
        self._course_items = course_items or {}

    def agenda_social_texts(self, ksinr):
        return dict(self._social)

    def agenda_summaries_for(self, ksinr):
        return dict(self._summaries)

    def session_course(self, ksinr):
        return {"items": dict(self._course_items)} if self._course_items else None

    def get_decisions(self, ksinr):
        return list(self._decisions)

    def get_vorlage_by_nr(self, tn):
        return self._vorlage

    def get_vorlage(self, kvonr):
        return self._vorlage

    def get_beratungen(self, kvonr):
        return list(self._beratungen)

    def _vorlagen_wege(self, vorlagen):
        return {}

    def item_arguments_view(self, ksinr, item_number):
        return self._args_view


def test_themen_mail_entschaerft_alle_angereicherten_felder(monkeypatch):
    monkeypatch.setenv("FEATURE_FLAGS", "punkt-seite")
    s = _sitzung(("Ö 6", "Umgestaltung <script>t()</script>"))
    store = _FakeStore(
        social={"Ö 6": "Vorgesehen sind 12.500 Euro und <img src=x onerror=alert(1)> im Park."},
        args_view={
            "show_arguments": True,
            "issues": [{
                "question": "Soll <b>gebaut</b> werden?",
                "pro": [{"party": "SPD<script>", "text": "Gut für <b>alle</b>.", "source": {"kind": "speech"}}],
                "contra": [{"party": "CDU", "text": "Zu teuer <script>c()</script>.", "source": {"kind": "speech"}}],
            }],
            "further": {"pro": [], "contra": []},
        },
    )
    html = watcher._format_alert(s, {0: ["Ö 6"]}, [{"name": "Park"}], store=store)

    assert "<script>" not in html and "<img " not in html
    assert "&lt;script&gt;t()&lt;/script&gt;" in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "12.500 €" in html
    assert "/council/punkt?ksinr=4711&amp;top=%C3%96%206" in html
    assert "\n" not in html


def test_themen_mail_kennt_ergebnis_und_faellt_bei_fehler_zurueck(monkeypatch):
    # Flag off: never link to /council/punkt (would hit the redirect notice).
    monkeypatch.setenv("FEATURE_FLAGS", "")
    s = _sitzung(("Ö 6", "Hebesatz Grundsteuer B - Beschluss"))
    s.agenda_items[0].template_number = "26/0001"
    s.agenda_items[0].kvonr = 99
    store = _FakeStore(
        social={"Ö 6": "Der Hebesatz wird auf 490 Prozent angehoben."},
        vorlage={"kvonr": 99, "kind": "Beschlussvorlage"},
        decisions=[{"item_number": "6", "kind": "decision", "outcome": "rejected"}],
    )
    html = watcher._format_alert(s, {0: ["Ö 6"]}, [{"name": "Steuern"}], store=store)
    assert "Abgelehnter Vorschlag:" in html
    assert "Hier wird entschieden." not in html
    assert "abgelehnt" in html.lower()
    assert "/council/punkt" not in html
    assert "/council?tab=sessions&amp;ksinr=4711&amp;top=%C3%96%206" in html

    # Enrichment failure must fall back to the plain alert without raising.
    class _Kaputt:
        def __getattr__(self, _name):
            raise RuntimeError("db weg")

    monkeypatch.setattr(themen_mail, "kontext_laden", lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("boom")))
    rueckfall = watcher._format_alert(s, {0: ["Ö 6"]}, [{"name": "Steuern"}], store=_Kaputt())
    assert "TOP Ö 6" in rueckfall and "Tagesordnung ansehen" in rueckfall

    # Push preview stays short regardless of enriched HTML length.
    push = themen_mail.push_kurz(s, ["Ö 6"])
    assert len(push) <= 180 and "Hebesatz Grundsteuer B" in push

    # Contradiction between title suffix ("- Beschluss") and deliberation ("Kenntnisnahme"):
    # stay silent about what happens that evening, keep the stations.
    spaeter = [{"date": "2026-12-21", "committee": "Rat", "result": "Kenntnisnahme", "is_public": 1}]
    heute, ergebnis, has_next = themen_mail.klartext_zeile(
        title="Winterquartier prüfen - Beschluss",
        committee="Ausschuss für Allgemeine Angelegenheiten",
        session_date="2026-12-21",
        item_type="report",
        template_kind="Berichtsvorlage",
        this_delib="Kenntnisnahme",
        later=spaeter,
        this_outcome=None,
    )
    assert has_next is True and heute is None and ergebnis is None
    assert themen_mail.stationen_zeilen(
        committee="Ausschuss für Allgemeine Angelegenheiten", session_date="2026-12-21",
        heute=heute, earlier=[], later=spaeter,
    ) == [("Ausschuss Allgemeine Angelegenheiten", "21. Dez.", "jetzt"), ("Rat", "21. Dez.", "kommt")]

    # Glossary: never truncate mid-sentence; skip entries > 220 chars for the next match.
    begriff, text = themen_mail._glossar_begriff(["Ausfallbürgschaft im Teilhaushalt 09"]) or ("", "")
    assert begriff == "Teilhaushalt" and text.endswith("Ressort.")
