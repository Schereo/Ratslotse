"""Shared test setup — keep the suite from ever touching external services.

The registration flow emails the admin via Resend. With a real ``RESEND_API_KEY``
in the developer's ``.env``, running the suite would send real mail to the test
admin address (``admin@test.de``) and burn the Resend quota. Forcing the key empty
here — before any app/config import — makes ``send_email()`` short-circuit to a
no-op in tests. Imported by pytest before test modules, so it wins over ``.env``.

Seit Design 26a gilt dasselbe für den LLM-Schlüssel: Die Themen-Vorschläge
prüfen jeden neuen Kandidaten einmal auf Vagheit, und dieser Aufruf steckt jetzt
in einem *Web-Endpunkt* statt nur in Cron-Jobs. Mit einem echten
``OPENROUTER_API_KEY`` in der ``.env`` würde die Suite dabei Geld ausgeben und
je nach Modell-Laune wackeln. Leer erzwungen schlägt der Aufruf sofort fehl und
die Aufrufer nehmen ihren Fallback — genau der Pfad, den Produktion bei einer
LLM-Störung auch geht. Tests, die eine Modellantwort brauchen, mocken sie.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

os.environ["RESEND_API_KEY"] = ""
os.environ["OPENROUTER_API_KEY"] = ""

# --- Wegwerf-Datenbanken: ein Satz Pfade je Prozess -------------------------
# Bis 09/2026 verabredete jedes Backend-Testmodul seine Datenbank selbst:
#
#     _TMP = tempfile.mkdtemp()
#     os.environ.setdefault("COUNCIL_DB", str(Path(_TMP) / "council.sqlite"))
#
# `setdefault` heißt „nimm, was schon da ist". Welche Datei am Ende galt, hing
# damit an der Import-Reihenfolge — seriell trug das, weil pytest die Module in
# fester Reihenfolge importiert. Unter `pytest -n auto` importiert jeder Worker
# eine ANDERE Teilmenge in anderer Reihenfolge; ein Modul schrieb seine Zeilen
# dann in eine andere Datei, als die App las. Gemessen am 07.09.2026 fiel
# `test_stadtquellen.py::test_tafel_traegt_sperrungen_und_presse` daran um,
# reproduzierbar und auch mit `--dist loadfile`.
#
# Erschwerend: `web/backend/app/main.py` ruft `get_settings()` schon beim
# Import, und `get_settings` ist `lru_cache`. Die Bindung an die Datei passiert
# also EINMAL je Prozess — ein Modul, das die Variable danach umsetzt, ändert
# nur seine eigene Sicht, nicht die der App. Genau das taten die Module, die
# statt `setdefault` hart zuwiesen.
#
# Deshalb steht die Verabredung hier: conftest.py wird vor jedem Testmodul
# importiert, das Verzeichnis ist je Prozess (und damit je xdist-Worker)
# eindeutig, und kein Testmodul setzt die Variablen mehr selbst. Wer eine
# eigene Datenbank je Test braucht, legt sie unter `tmp_path` an und hängt sie
# über `app.dependency_overrides` ein — nicht über die Umgebung.
_TMP = Path(tempfile.mkdtemp(prefix="ratslotse-tests-"))
RATSLOTSE_DB = str(_TMP / "ratslotse.sqlite")
COUNCIL_DB = str(_TMP / "council.sqlite")

os.environ["RATSLOTSE_DB"] = RATSLOTSE_DB
os.environ["COUNCIL_DB"] = COUNCIL_DB
# Die LLM-Kosten (kern/usage.py) lesen eine EIGENE Variable und fallen ohne sie
# auf data/ratslotse.sqlite des Checkouts zurück. Jeder Test, der
# `chat_complete` mit `_feature` ruft und `_record_usage` nicht stubbt, schrieb
# dorthin — am 23.09.2026 waren es acht erfundene Zeilen je Lauf (Modell „m“,
# „openai/gpt-6-luna“ impact_rating …), die im Admin-Panel unter LLM-Kosten
# standen. Tests mit eigener Kostendatei setzen sie per `monkeypatch.setenv`.
os.environ["RATSLOTSE_SQLITE"] = RATSLOTSE_DB
# Der Städte-Speicher (council/cities, Backend `get_cities_store`) ebenso: Die
# KI-Frage öffnet ihn bei jeder Frage — ohne diese Zeilen beschreibbar in data/.
os.environ["CITIES_DB"] = str(_TMP / "cities.sqlite")
os.environ["CITIES_FILES_DIR"] = str(_TMP / "cities-files")
os.environ["CITIES_RAW_DIR"] = str(_TMP / "cities-raw")
# Der Verlauf des Wahlabends gehört in den tmp-Ordner, nie nach data/.
os.environ["WAHLABEND_HISTORY_FILE"] = str(_TMP / "wahlabend-verlauf.json")
# Dieselbe Isolation für die STT-Aufbewahrung (council/stt_retain.py): ohne
# das hier würde ein Test, der den Livestream-Mitschnitt durchspielt, echte
# Dateien nach ~/.cache/ratslotse/stt schreiben.
os.environ["RATSLOTSE_STT_AUDIO"] = str(_TMP / "stt")
os.environ["WEB_JWT_SECRET"] = "test-secret"
os.environ["WEB_ADMIN_EMAIL"] = "admin@test.de"
os.environ["COOKIE_SECURE"] = "false"   # TestClient spricht http://testserver
os.environ["DISABLE_RATE_LIMIT"] = "1"  # sonst blutet der Zähler über Tests
# Der Herzschlag fragt das Ratsinformationssystem der Stadt — in der Suite nie.
os.environ["RATSLOTSE_RIS_PROBE"] = "0"
# … und holt keine Wegwerf-Liste aus dem Netz (scripts/check_herzschlag.py).
os.environ["RATSLOTSE_WEGWERF_NACHZIEHEN"] = "0"

# Und dann liest die .env doch jemand ein. Fast jedes Skript ruft beim Import
# `load_dotenv(ROOT / ".env")`; das überschreibt zwar nichts, was oben schon
# leer gesetzt wurde — aber ein Test, der einen Schlüssel per
# `monkeypatch.delenv` ENTFERNT, macht den Platz wieder frei, und der nächste
# Modul-Import füllt ihn aus der Entwickler-.env mit einem ECHTEN Wert. Genau
# so verschickte `tests/test_remind_setup.py` lokal echte Mail an eine
# erfundene Adresse (in CI fiel es nie auf: dort gibt es keine .env).
# Deshalb liest die Suite die .env grundsätzlich nicht.
try:
    import dotenv

    dotenv.load_dotenv = lambda *a, **k: False
except ImportError:  # dotenv ist nur eine Laufzeit-Abhängigkeit der Skripte
    pass

# --- Wächter: kein Test öffnet eine Datenbank unter data/ --------------------
# Die Umgebungsvariablen oben decken die Wege ab, die wir kennen. Ein neuer
# Rückfall auf `data/…` (wie der in kern/usage.py) fiele sonst wieder erst im
# Admin-Panel auf. Deshalb weist die Suite jedes `sqlite3.connect` auf eine
# Datei im data/-Ordner des Checkouts ab — laut, im Test, der es auslöst.
# Ausgenommen ist, was nur LIEST (`file:…?mode=ro`): Die Messtests gegen den
# echten Bestand (test_geld_*, test_fakten_rat_faelle) tun genau das.
# `tests/test_keine_echte_db.py` hält fest, dass der Wächter greift.
import sqlite3  # noqa: E402

DATA_DIR = (Path(__file__).resolve().parent.parent / "data").resolve()
_echtes_connect = sqlite3.connect


def _ziel_in_data(database) -> bool:
    if not isinstance(database, (str, os.PathLike)):
        return False
    pfad = os.fsdecode(database)
    if pfad == ":memory:" or pfad.startswith("file::memory:"):
        return False
    if pfad.startswith("file:"):
        pfad, _, query = pfad[len("file:"):].partition("?")
        if "mode=ro" in query.split("&"):
            return False
    try:
        return Path(pfad).resolve().is_relative_to(DATA_DIR)
    except (OSError, ValueError):
        return False


def _ist_nur_lesend(database) -> bool:
    if not isinstance(database, (str, os.PathLike)):
        return False
    pfad = os.fsdecode(database)
    if pfad.startswith("file:"):
        _, _, query = pfad[len("file:"):].partition("?")
        return "mode=ro" in query.split("&")
    return False


def _connect_ohne_data(database, *args, **kwargs):
    if _ziel_in_data(database):
        raise RuntimeError(
            f"Test öffnet die echte Datenbank {database!r} — Pfad über die "
            "Umgebung (tests/conftest.py) oder tmp_path umlenken.")
    conn = _echtes_connect(database, *args, **kwargs)
    if not _ist_nur_lesend(database):
        try:
            conn.execute("PRAGMA synchronous = OFF")
            conn.execute("PRAGMA temp_store = MEMORY")
        except sqlite3.Error:
            pass
    return conn


sqlite3.connect = _connect_ohne_data

# --- Schnelles scrypt nur in der Testsuite ----------------------------------
# In Produktion bleibt N=16384 unangetastet; hier kostet es ~45 ms je
# Registrierung/Anmeldung. `test_dummy_password_hash_tracks_real_scrypt_parameters`
# und `test_login_unknown_email_still_runs_scrypt` prüfen weiter das echte scrypt.
_BACKEND_DIR = str(Path(__file__).resolve().parent.parent / "web" / "backend")
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)
try:
    from app import security as _security

    _security._SCRYPT_N = 16
    _security.DUMMY_PASSWORD_HASH = _security.hash_password(os.urandom(32).hex())
except ImportError:
    pass

# --- Vorlagen-Datenbanken für API-Tests -------------------------------------
# Einmal je Worker-Prozess leere, vollständig migrierte Datenbanken anlegen und
# vor jedem Test kopieren (~1 ms statt ~50 ms DDL je Test).
_VORLAGE_DIR = _TMP / "_vorlage"
_VORLAGE_BEREIT = False


def _vorlagen_bauen() -> None:
    global _VORLAGE_BEREIT
    if _VORLAGE_BEREIT:
        return
    _VORLAGE_DIR.mkdir(parents=True, exist_ok=True)
    r_tpl = _VORLAGE_DIR / "ratslotse.sqlite"
    c_tpl = _VORLAGE_DIR / "council.sqlite"
    from council.store import CouncilStore
    from kern.store import Store

    r_store = Store(r_tpl)
    r_store._conn.execute("PRAGMA journal_mode = DELETE")
    r_store.close()
    c_store = CouncilStore(c_tpl)
    c_store._conn.execute("PRAGMA journal_mode = DELETE")
    c_store.close()
    _VORLAGE_BEREIT = True


def frische_datenbanken(ratslotse_db: str | os.PathLike,
                        council_db: str | os.PathLike | None = None) -> None:
    """Ersetzt die Wegwerf-Datenbanken durch Kopien der leeren Vorlagen."""
    _vorlagen_bauen()
    paare = [(Path(ratslotse_db), _VORLAGE_DIR / "ratslotse.sqlite")]
    if council_db is not None:
        paare.append((Path(council_db), _VORLAGE_DIR / "council.sqlite"))
    for ziel, vorlage in paare:
        for suffix in ("", "-wal", "-shm", "-journal"):
            Path(f"{ziel}{suffix}").unlink(missing_ok=True)
        shutil.copyfile(vorlage, ziel)


@pytest.fixture
def source():
    """Eine kurze :class:`council.herkunft.Herkunft` für Speicher-Tests.

    Die Finanz-``save_*``-Methoden verlangen seit 08/2026 eine Herkunft statt
    loser Label/URL-Strings — Tests, die nur das Speichern prüfen, sollen
    deswegen nicht jedes Mal sieben Felder ausschreiben. Wo die Herkunft
    selbst zur Sache gehört, wird sie im Test direkt gebaut."""
    from council.herkunft import Herkunft

    def bauen(label: str = "Testdokument", url: str | None = "https://example.org/d.pdf",
              probe: str = "structure_check", **rest):
        return Herkunft(kind="ris", probe=probe, label=label, url=url, **rest)

    return bauen


def pytest_addoption(parser):
    parser.addoption(
        "--shard", default=None, metavar="I/N",
        help="Nur Teil I von N der Testdateien laufen lassen (CI, s. tests/ci_shards.py).")


_TESTS_DIR = Path(__file__).resolve().parent


def pytest_ignore_collect(collection_path, config):
    """``--shard i/n``: fremde Testdateien schon VOR dem Import überspringen."""
    spec = config.getoption("--shard")
    if not spec:
        return None
    pfad = Path(collection_path)
    if pfad.parent != _TESTS_DIR or not pfad.name.startswith("test_") or pfad.suffix != ".py":
        return None
    from tests.ci_shards import parse_shard, shard_of

    index, total = parse_shard(spec)
    if shard_of(f"tests/{pfad.name}", total) != index:
        return True
    return None


def pytest_collection_modifyitems(config, items):
    """``--shard i/n``: nur die Dateien dieses Teils behalten.

    Läuft in jedem xdist-Arbeiter gleich — die Zuordnung hängt allein am
    Dateinamen, also schneiden alle dieselbe Menge.
    """
    spec = config.getoption("--shard")
    if not spec:
        return
    from tests.ci_shards import parse_shard, shard_of

    index, total = parse_shard(spec)
    keep, drop = [], []
    for item in items:
        test_file = item.nodeid.split("::", 1)[0]
        (keep if shard_of(test_file, total) == index else drop).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep


def pytest_configure(config):
    """Eigene Marker anmelden — sonst warnt pytest bei jedem Lauf.

    ``einwilligung(wert)`` setzt für einen Test, was
    ``web_users.saves_conversations`` liefert: ``None`` = nie gefragt,
    ``1`` = ja, ``0`` = nein. Der Wert entscheidet, ob ein Gespräch überhaupt
    gespeichert wird (``tests/test_assistant.py``).
    """
    config.addinivalue_line(
        "markers",
        "einwilligung(wert): saves_conversations dieses Kontos (None | 0 | 1)")


@pytest.fixture(autouse=True)
def _prozess_gedaechtnis_leeren():
    """Was der Web-Dienst sich je Prozess merkt, gilt in der Suite je Test.

    Der Dienst richtet das Schema nur beim ersten Öffnen je Prozess ein
    (``kern/einrichtung.py``) und zählt Sitzungen gedrosselt (``app.deps``).
    Ein Test, der eine Zeile auf einen Altwert setzt und dann eine Anfrage
    schickt, erwartet aber die Migration — und ein Test, der zwei Anfragen
    zählt, zwei Ereignisse. Ohne das hier hinge beides an der Reihenfolge.
    """
    from kern import einrichtung
    einrichtung.vergessen()
    try:
        from app import deps
    except ImportError:  # Suite-Teile ohne Backend auf dem Pfad
        deps = None
    if deps is not None:
        deps.sitzungen_vergessen()
        # Ungedrosselt wie vor 10/2026: Tests zählen Anfragen genau. Die
        # Drosselung selbst prüft tests/test_sitzungszaehler.py.
        alt, deps._SITZUNG_TAKT_S = deps._SITZUNG_TAKT_S, 0.0
        # Der Antwort-Zwischenspeicher (app/response_cache.py) erkennt jeden
        # Commit, aber keinen Ersatz per monkeypatch — und seine Wächter
        # hielten je Test-Datenbank drei Dateien offen. Also je Test frisch,
        # davor und danach.
        from app import response_cache
        response_cache.reset()
    yield
    if deps is not None:
        deps._SITZUNG_TAKT_S = alt
        response_cache.reset()
