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

import importlib.util
import sqlite3
from pathlib import Path

from council import matters, themenakten
from council.store import COUNCIL_USER_OWNED_TABLES, CouncilStore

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
