"""Mirror-Guard für abgeleitete Tabellen der kuratierten Themenakten (scripts/dev_mirror.py).

Hält fest, was beim nächtlichen Spiegel Prod → dev nicht still brechen darf:
- Umgebungseigene ``item_id``-Tabellen (wie ``council_curated_dossier_items``)
  werden niemals blind aus dev übernommen.
- Fehlen die beiden kuratierten Tabellen auf Prod oder tragen sie veraltete
  IDs, baut ``swap()`` beide atomar aus dem neuen Prod-Bestand neu auf
  (inkl. WAL-Checkpoint vor dem Dateitausch).
- Ist ``council_matters`` leer oder schlägt der Aufbau fehl, werden **beide**
  Tabellen gemeinsam invalidiert — kein halb gefüllter Zustand, keine
  veralteten dev-IDs.
"""
from __future__ import annotations

import fcntl
import importlib.util
import sqlite3
import sys
from pathlib import Path

from council import matters, themenakten
from council.store import COUNCIL_USER_OWNED_TABLES, CouncilStore
from scripts import blaugruen, build_matters

WURZEL = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("dev_mirror", WURZEL / "scripts" / "dev_mirror.py")
assert _spec and _spec.loader
mirror = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mirror)

NUTZER = [t for t, _ in COUNCIL_USER_OWNED_TABLES]


def _stadion_bestand(
    pfad: Path,
    *,
    id_offset: int,
    with_matters: bool = True,
    drop_curated_tables: bool = False,
) -> str:
    """Legt eine realistische Datenbank mit eigenem ID-Raum (``id_offset``) an."""
    cs = CouncilStore(str(pfad))
    c = cs._conn
    ks = 1000 + id_offset
    c.execute(
        "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, "
        "location, fetched_at) VALUES (?, 'Rat', '2026-06-01', '17:00', 'Rathaus', '2026-12-01')",
        (ks,),
    )
    # 10 Beschlüsse (davon 2 Stadion-Meilensteine), damit MIN_DECISION_RATIO trägt.
    decs = [
        (1 + id_offset, ks, 1, "1", "Stadionneubau Maastrichter Straße - Beschluss", "24/0158"),
        (2 + id_offset, ks, 2, "2", "Stadion Oldenburg GmbH & Co. KG: Stadionneubau Maastrichter Straße", "26/0396"),
    ]
    for i in range(3, 11):
        decs.append((i + id_offset, ks, i, str(i), f"Sonstiger Punkt {i}", f"26/{100 + i:04d}"))
    c.executemany(
        "INSERT INTO council_decisions (id, ksinr, position, item_number, title, "
        "template_number, kind, outcome) VALUES (?, ?, ?, ?, ?, ?, 'decision', 'accepted')",
        decs,
    )
    c.execute(
        "INSERT INTO council_press (id, url, title, date, text, fetched_at) "
        "VALUES (?, ?, 'Stadion-Neubau: EU und Kommunalaufsicht geben endgültig grünes Licht', "
        "'2026-08-12', 'Die EU-Kommission hat die Beihilfe genehmigt.', '2026-12-01')",
        (500 + id_offset, f"https://example.org/press/{500 + id_offset}"),
    )
    c.execute(
        "INSERT INTO council_speeches (id, ksinr, position, top, speaker, party, kind, text, answer, extracted_at) "
        "VALUES (?, ?, 1, '99', 'Freese', '', 'citizen_question', "
        "'Fragt zum Stadionneubau nach dem aktuellen Stand.', 'Verwaltung antwortet.', '2026-12-01')",
        (700 + id_offset, ks),
    )
    c.commit()
    if with_matters:
        matters.build(cs)
    cs.close()
    if drop_curated_tables:
        con = sqlite3.connect(str(pfad))
        with con:
            con.execute("DROP TABLE IF EXISTS council_curated_dossier_matters")
            con.execute("DROP TABLE IF EXISTS council_curated_dossier_items")
        con.close()
    return str(pfad)


def _sql(pfad: str, sql: str, *args):
    con = sqlite3.connect(pfad)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def test_env_id_columns_schuetzt_item_id_und_kanten_tabellen(tmp_path):
    """Jede Tabelle mit umgebungseigener item_id- oder matter-Kanten-Spalte
    wird von ENV_ID_COLUMNS erfasst und nie automatisch aus dev kopiert."""
    pfad = _stadion_bestand(tmp_path / "schema.sqlite", id_offset=0, with_matters=False)
    con = sqlite3.connect(pfad)
    try:
        for tabelle in (
            "council_curated_dossier_matters",
            "council_curated_dossier_items",
            "council_entity_mentions",
            "council_matter_items",
            "council_matter_edges",
        ):
            spalten = {r[1] for r in con.execute(f'PRAGMA table_info("{tabelle}")')}
            assert spalten & mirror.ENV_ID_COLUMNS, (
                f"{tabelle} trägt umgebungseigene Nummern, steht aber nicht über "
                f"ENV_ID_COLUMNS geschützt: {spalten}"
            )
    finally:
        con.close()


def test_swap_baut_fehlende_prod_tabellen_konsistent_mit_prod_ids_neu(tmp_path):
    """Fehlen beide kuratierten Tabellen auf Prod (Stand vor Release), werden
    keine dev-IDs übernommen und keine lost_tables gemeldet; beide Tabellen
    entstehen frisch aus den Prod-IDs."""
    dev = _stadion_bestand(tmp_path / "dev.sqlite", id_offset=100, with_matters=True)
    prod = _stadion_bestand(
        tmp_path / "prod.sqlite", id_offset=5000, with_matters=True, drop_curated_tables=True,
    )
    dev_press_id = 600   # 500 + 100
    dev_speech_id = 800  # 700 + 100
    prod_press_id = 5500   # 500 + 5000
    prod_speech_id = 5700  # 700 + 5000

    kopie = str(tmp_path / "kopie.sqlite")
    mirror.snapshot(prod, kopie, NUTZER)
    bericht = mirror.swap(kopie, dev, NUTZER)

    assert bericht["swapped"] is True
    assert bericht["invalidated"] == {}
    for t in mirror.CURATED_DOSSIER_TABLES:
        assert t not in bericht["preserved"]
        assert t not in bericht["auto_preserved"]
        assert t not in bericht["lost_tables"]
    assert bericht["rebuilt"][themenakten.STADION_KEY] == {
        "matters": 2,
        "press": 1,
        "speech_mentions": 1,
    }
    assert "Abgeleitete Tabellen (neu berechnet)" in mirror.markdown(bericht)

    # Nach dem Tausch: ausschließlich Prod-IDs, sofort materialisiert, Indizes da.
    item_rows = _sql(
        dev, "SELECT item_type, item_id FROM council_curated_dossier_items ORDER BY item_type, item_id",
    )
    assert item_rows == [("press", prod_press_id), ("speech", prod_speech_id)]
    assert (dev_press_id,) not in [(i,) for _, i in item_rows]
    assert (dev_speech_id,) not in [(i,) for _, i in item_rows]

    # matter_ids verweisen wirklich auf die beiden Prod-Grundakten (nicht dev).
    matter_keys = _sql(
        dev,
        "SELECT cm.key FROM council_curated_dossier_matters m "
        "JOIN council_matters cm ON cm.id = m.matter_id ORDER BY cm.key",
    )
    assert matter_keys == [("v:24/0158",), ("v:26/0396",)]
    idx_names = {
        r[0] for r in _sql(dev, "SELECT name FROM sqlite_master WHERE type = 'index'")
    }
    assert {"idx_curated_dossier_matters_matter", "idx_curated_dossier_items_item"} <= idx_names

    store = CouncilStore(dev)
    try:
        scope = themenakten.load_dossier(store, themenakten.STADION_KEY)
        assert scope is not None
        assert scope.from_materialized is True
    finally:
        store.close()


def test_swap_ersetzt_veraltete_prod_tabellen_atomar(tmp_path):
    """Existieren die Tabellen auf Prod mit veralteten/fremden IDs, ersetzt
    swap() beide atomar durch den aktuellen Stand des Prod-Bestands."""
    dev = _stadion_bestand(tmp_path / "dev.sqlite", id_offset=100, with_matters=True)
    prod = _stadion_bestand(tmp_path / "prod.sqlite", id_offset=5000, with_matters=True)
    con = sqlite3.connect(prod)
    with con:
        con.execute("DELETE FROM council_curated_dossier_matters")
        con.execute(
            "INSERT INTO council_curated_dossier_matters VALUES (?, 999999, 'grundsatz_vergabe', 'stale', 'alt')",
            (themenakten.STADION_KEY,),
        )
        con.execute(
            "INSERT INTO council_curated_dossier_items VALUES (?, 'press', 888888, 'grundsatz_vergabe', 'stale', 'alt')",
            (themenakten.STADION_KEY,),
        )
    con.close()

    kopie = str(tmp_path / "kopie.sqlite")
    mirror.snapshot(prod, kopie, NUTZER)
    bericht = mirror.swap(kopie, dev, NUTZER)

    assert bericht["rebuilt"][themenakten.STADION_KEY]["matters"] == 2
    assert _sql(dev, "SELECT matter_id FROM council_curated_dossier_matters WHERE matter_id = 999999") == []
    assert _sql(dev, "SELECT item_id FROM council_curated_dossier_items WHERE item_id = 888888") == []
    assert _sql(dev, "SELECT item_type, item_id FROM council_curated_dossier_items ORDER BY item_type") == [
        ("press", 5500),
        ("speech", 5700),
    ]


def test_swap_invalidiert_beide_tabellen_bei_leeren_grundakten(tmp_path):
    """Ist council_matters auf Prod leer, werden beide abgeleiteten Tabellen
    gemeinsam geleert — keine verwaisten items ohne matters, keine dev-IDs."""
    dev = _stadion_bestand(tmp_path / "dev.sqlite", id_offset=100, with_matters=True)
    prod = _stadion_bestand(tmp_path / "prod.sqlite", id_offset=5000, with_matters=False)
    # Veraltete Einzelzeile in Prod simulieren (halb gefüllter Zustand).
    con = sqlite3.connect(prod)
    with con:
        con.execute(
            "INSERT INTO council_curated_dossier_items VALUES (?, 'press', 5500, 'finanzierung_beihilfe', 'stale', 'alt')",
            (themenakten.STADION_KEY,),
        )
    con.close()

    kopie = str(tmp_path / "kopie.sqlite")
    mirror.snapshot(prod, kopie, NUTZER)
    bericht = mirror.swap(kopie, dev, NUTZER)

    assert bericht["swapped"] is True
    assert bericht["rebuilt"] == {}
    assert set(bericht["invalidated"]) == set(mirror.CURATED_DOSSIER_TABLES)
    assert bericht["invalidated"]["council_curated_dossier_items"]["cleared"] == 1
    assert _sql(dev, "SELECT count(*) FROM council_curated_dossier_matters") == [(0,)]
    assert _sql(dev, "SELECT count(*) FROM council_curated_dossier_items") == [(0,)]
    assert "Abgeleitete Tabellen (invalidiert)" in mirror.markdown(bericht)


def test_swap_invalidiert_beide_tabellen_bei_aufbaufehler(tmp_path, monkeypatch):
    """Scheitert themenakten.build() beim Spiegel, bleiben keine veralteten
    Zeilen in einer der beiden Tabellen stehen."""
    dev = _stadion_bestand(tmp_path / "dev.sqlite", id_offset=100, with_matters=True)
    prod = _stadion_bestand(tmp_path / "prod.sqlite", id_offset=5000, with_matters=True)
    monkeypatch.setattr(themenakten, "build", lambda _store: (_ for _ in ()).throw(RuntimeError("kaputt")))

    kopie = str(tmp_path / "kopie.sqlite")
    mirror.snapshot(prod, kopie, NUTZER)
    bericht = mirror.swap(kopie, dev, NUTZER)

    assert bericht["swapped"] is True
    assert bericht["rebuilt"] == {}
    assert set(bericht["invalidated"]) == set(mirror.CURATED_DOSSIER_TABLES)
    assert "kaputt" in bericht["invalidated"]["council_curated_dossier_matters"]["reason"]
    assert _sql(dev, "SELECT count(*) FROM council_curated_dossier_matters") == [(0,)]
    assert _sql(dev, "SELECT count(*) FROM council_curated_dossier_items") == [(0,)]


def _setup_blaugruen_umgebung(
    tmp_path: Path, monkeypatch, *, env_inhalt: str, db_quelle: str
) -> Path:
    """Richtet ein isoliertes App-Verzeichnis mit Weiche, .env und DB ein."""
    app_root = tmp_path / "app"
    (app_root / "data").mkdir(parents=True)
    (app_root / "scripts").mkdir(parents=True)
    (app_root / ".venv").symlink_to(Path(sys.executable).parents[1])
    (app_root / "scripts" / "build_matters.py").symlink_to(WURZEL / "scripts" / "build_matters.py")
    if env_inhalt:
        (app_root / ".env").write_text(env_inhalt, encoding="utf-8")

    db_ziel = app_root / "data" / "council.sqlite"
    src = sqlite3.connect(db_quelle)
    dst = sqlite3.connect(str(db_ziel))
    src.backup(dst)
    dst.close()
    src.close()

    konfig = tmp_path / "etc"
    konfig.mkdir()
    (konfig / "blau.env").write_text(
        "RATSLOTSE_FARBE=blau\nAPI_PORT=8001\nWEB_PORT=3001\nRATSLOTSE_NEXT_DIR=.next-blau\n",
        encoding="utf-8",
    )
    weiche = tmp_path / "aktiv.conf"
    weiche.symlink_to("upstream-blau.conf")

    monkeypatch.setattr(blaugruen, "ROOT", app_root)
    monkeypatch.setattr(blaugruen, "WEICHE", weiche)
    monkeypatch.setattr(blaugruen, "KONFIG", konfig)
    return db_ziel


def test_blaugruen_neustart_dev_repariert_main_spiegel_halbzustand(tmp_path, monkeypatch):
    """Vor dem Release hinterlässt main:scripts/dev_mirror.py fehlende matters
    und auto-übernommene alte dev-item_ids. blaugruen.py neustart zieht auf dev
    beide Tabellen VOR dem Dienst-Neustart sauber auf Prod-IDs nach."""
    # Nachbilden des kaputten main-Spiegel-Zustands: Prod-Daten ohne
    # council_curated_dossier_matters, aber mit veralteten dev-Zeilen in items.
    prod = _stadion_bestand(
        tmp_path / "prod_nach_main_swap.sqlite",
        id_offset=5000,
        with_matters=True,
        drop_curated_tables=True,
    )
    con = sqlite3.connect(prod)
    with con:
        con.execute(
            "CREATE TABLE council_curated_dossier_items ("
            "dossier_key TEXT NOT NULL, item_type TEXT NOT NULL, item_id INTEGER NOT NULL, "
            "subtopic TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', "
            "reason TEXT NOT NULL DEFAULT '', PRIMARY KEY (dossier_key, item_type, item_id))"
        )
        con.execute(
            "INSERT INTO council_curated_dossier_items VALUES (?, 'press', 600, 'finanzierung_beihilfe', 'stale', 'dev-alt')",
            (themenakten.STADION_KEY,),
        )
        con.execute(
            "INSERT INTO council_curated_dossier_items VALUES (?, 'speech', 800, 'aktueller_stand', 'stale', 'dev-alt')",
            (themenakten.STADION_KEY,),
        )
    con.close()

    db_ziel = _setup_blaugruen_umgebung(
        tmp_path,
        monkeypatch,
        env_inhalt="APP_BASE_URL=https://dev.ratslotse.de\nFEATURE_FLAGS=*\n",
        db_quelle=prod,
    )
    zustand_bei_restart: dict[str, int] = {}

    def fake_dienste(aktion: str, _farbe) -> None:
        assert aktion == "restart"
        # Zu diesem Zeitpunkt müssen die Tabellen bereits frisch materialisiert sein.
        zustand_bei_restart["matters"] = _sql(
            str(db_ziel), "SELECT count(*) FROM council_curated_dossier_matters"
        )[0][0]
        zustand_bei_restart["stale_items"] = _sql(
            str(db_ziel),
            "SELECT count(*) FROM council_curated_dossier_items WHERE item_id IN (600, 800)",
        )[0][0]

    monkeypatch.setattr(blaugruen, "dienste", fake_dienste)
    monkeypatch.setattr(blaugruen, "warte_auf", lambda *_a, **_kw: True)

    assert blaugruen.neustart() == 0
    assert zustand_bei_restart == {"matters": 2, "stale_items": 0}
    assert _sql(str(db_ziel), "SELECT item_type, item_id FROM council_curated_dossier_items ORDER BY item_type") == [
        ("press", 5500),
        ("speech", 5700),
    ]
    store = CouncilStore(db_ziel)
    try:
        scope = themenakten.load_dossier(store, themenakten.STADION_KEY, allow_compute=False)
        assert scope is not None and scope.from_materialized is True
        assert {m["key"] for m in scope.matters.values()} == {"v:24/0158", "v:26/0396"}
    finally:
        store.close()


def test_blaugruen_neustart_prod_fasst_datenbank_nicht_an(tmp_path, monkeypatch):
    """Auf Prod (ratslotse.de oder ohne dev-Kennung) darf blaugruen.py neustart
    weder build_matters starten noch die Datenbank anfassen."""
    prod = _stadion_bestand(
        tmp_path / "prod.sqlite",
        id_offset=5000,
        with_matters=True,
        drop_curated_tables=True,
    )
    db_ziel = _setup_blaugruen_umgebung(
        tmp_path,
        monkeypatch,
        env_inhalt="APP_BASE_URL=https://ratslotse.de\nFEATURE_FLAGS=*\n",
        db_quelle=prod,
    )
    monkeypatch.setattr(blaugruen, "dienste", lambda *_a, **_kw: None)
    monkeypatch.setattr(blaugruen, "warte_auf", lambda *_a, **_kw: True)

    assert blaugruen.neustart() == 0
    # Tabelle bleibt bewusst unberührt (kein Aufbau, keine Migration durch neustart).
    assert _sql(
        str(db_ziel),
        "SELECT name FROM sqlite_master WHERE type='table' AND name='council_curated_dossier_matters'",
    ) == []
    assert blaugruen._ist_dev_umgebung({"FEATURE_FLAGS": "wahlabend,themenakten"}) is False
    assert blaugruen._ist_dev_umgebung({"APP_BASE_URL": "https://ratslotse.de", "FEATURE_FLAGS": "*"}) is False
    assert blaugruen._ist_dev_umgebung({"FEATURE_FLAGS": "*"}) is True
    assert blaugruen._ist_dev_umgebung({"APP_BASE_URL": "https://dev.ratslotse.de"}) is True


def test_build_matters_nur_themenakten_invalidiert_bei_leeren_grundakten_fehler_und_sperre(
    tmp_path, monkeypatch
):
    """--nur-themenakten leert bei leeren Grundakten oder Fehler beide Tabellen
    atomar und respektiert eine gehaltene Datei-Sperre ohne DB-Schaden."""
    # Fall A: council_matters leer, veraltete dev-Zeile in items -> beide leer.
    leer_db = Path(_stadion_bestand(tmp_path / "leer.sqlite", id_offset=5000, with_matters=False))
    con = sqlite3.connect(str(leer_db))
    with con:
        con.execute(
            "INSERT INTO council_curated_dossier_items VALUES (?, 'press', 600, 'aktueller_stand', 'stale', 'alt')",
            (themenakten.STADION_KEY,),
        )
    con.close()

    rc, ergebnis = build_matters.build_curated_only(leer_db)
    assert rc == 0
    assert ergebnis["invalidated"] is True
    assert _sql(str(leer_db), "SELECT count(*) FROM council_curated_dossier_matters") == [(0,)]
    assert _sql(str(leer_db), "SELECT count(*) FROM council_curated_dossier_items") == [(0,)]

    # Fall B: themenakten.build wirft Fehler -> beide Tabellen atomar geleert.
    fehler_db = Path(_stadion_bestand(tmp_path / "fehler.sqlite", id_offset=5000, with_matters=True))
    monkeypatch.setattr(
        themenakten, "build", lambda _store: (_ for _ in ()).throw(RuntimeError("abbruch"))
    )
    rc_err, ergebnis_err = build_matters.build_curated_only(fehler_db)
    assert rc_err == 1
    assert ergebnis_err["invalidated"] is True
    assert _sql(str(fehler_db), "SELECT count(*) FROM council_curated_dossier_matters") == [(0,)]
    assert _sql(str(fehler_db), "SELECT count(*) FROM council_curated_dossier_items") == [(0,)]

    # Fall C: Gehaltene Prozess-Sperre -> sauberer Timeout-Abbruch (Exit 1), kein Lock-Fehler.
    sperre = fehler_db.parent / f".{fehler_db.name}.build_matters.lock"
    fh = sperre.open("a+", encoding="utf-8")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert build_matters.main(
            ["--nur-themenakten", "--db", str(fehler_db), "--lock-timeout", "0.1"]
        ) == 1
    finally:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        fh.close()


def test_blaugruen_neustart_dev_fehler_im_aufbau_blockiert_neustart_nicht(tmp_path, monkeypatch, capsys):
    """Scheitert build_matters --nur-themenakten (z. B. kaputtes Skript oder
    Timeout), warnt blaugruen.py neustart klar und startet den Dienst trotzdem."""
    prod = _stadion_bestand(
        tmp_path / "prod_err.sqlite", id_offset=5000, with_matters=True, drop_curated_tables=True
    )
    _setup_blaugruen_umgebung(
        tmp_path,
        monkeypatch,
        env_inhalt="APP_BASE_URL=https://dev.ratslotse.de\nFEATURE_FLAGS=*\n",
        db_quelle=prod,
    )
    # build_matters.py durch ein gezielt scheiterndes Skript ersetzen.
    skript = blaugruen.ROOT / "scripts" / "build_matters.py"
    skript.unlink()
    skript.write_text("import sys; print('boom', file=sys.stderr); sys.exit(1)\n", encoding="utf-8")

    neugestartet: list[str] = []
    monkeypatch.setattr(blaugruen, "dienste", lambda aktion, f: neugestartet.append(f"{aktion}:{f.name}"))
    monkeypatch.setattr(blaugruen, "warte_auf", lambda *_a, **_kw: True)

    assert blaugruen.neustart() == 0
    assert neugestartet == ["restart:blau"]
    ausgabe = capsys.readouterr().out
    assert "WARNUNG: Themenakten vor dem Neustart nicht aktualisiert" in ausgabe
    assert "boom" in ausgabe
