"""The passage index of the attachments (council/attachment_passages.py).

Two things that would break silently: the splitter (page and chapter of a
passage are what the report cites) and the build, which deletes and rewrites
rows when an attachment's text changes — a stale passage would keep
answering from the old text.
"""
from __future__ import annotations

from council import attachment_passages as ap
from council.store import CouncilStore

KOPF = "Schallgutachten Stadion Musterstadt – Stand 01.02.2024"


def _bericht(zahl: str) -> str:
    seiten = []
    for nr in range(1, 13):
        seiten += [KOPF, f"Seite {nr}"]
        if nr == 1:
            seiten += ["Inhaltsverzeichnis", "1 Einleitung ........ 2",
                       "2 Grundlagen ........ 4", "3 Ergebnisse ........ 7",
                       "4 Konzerte ........ 9", "5 Fazit ........ 11"]
        if nr in (2, 4, 7, 9, 11):
            titel = {2: "Einleitung", 4: "Grundlagen", 7: "Ergebnisse", 9: "Konzerte", 11: "Fazit"}[nr]
            seiten.append(f"{[2, 4, 7, 9, 11].index(nr) + 1} {titel}")
        seiten.append(f"Auf dieser Seite {nr} steht Fließtext über den Lärm des Stadions. " * 6)
        if nr == 9:
            seiten.append(f"Es sind {zahl} Konzerte im Jahr vorgesehen.")
    return "\n".join(seiten)


def test_split_kennt_seite_und_kapitel_und_wirft_kopfzeilen_weg():
    stellen, gliederung = ap.split(_bericht("zwei"))
    assert gliederung == ["1 Einleitung", "2 Grundlagen", "3 Ergebnisse", "4 Konzerte", "5 Fazit"]
    treffer = [s for s in stellen if "zwei Konzerte" in s["text"]]
    assert [(s["page"], s["chapter"]) for s in treffer] == [(9, "4 Konzerte")]
    assert not any(KOPF in s["text"] for s in stellen)


def test_zahlenstelle_bekommt_ihre_tabellenueberschrift():
    """Ein Blatt voller Zahlen passt zu keiner Frage; erst die Überschrift
    („Tabelle 2: …“) sagt, wovon die Zahlen handeln. Der Splitter stellt sie
    jeder zahlenlastigen Stelle des Kapitels voran, die sie nicht trägt."""
    roh = "\n".join([
        "1 Lage der Haushalte", "Der Bericht beschreibt die Lage der Haushalte. " * 14,
        "Tabelle 2: Armutsschwellen 2021 nach Haushaltstypen in Euro",
        "Single Alleinerziehend Paar", *(["1.145 1.489 1.718 2.040"] * 80),
        "2 Fazit und Ausblick", "Nur Fließtext, keine Zahlen. " * 14,
    ])
    stellen, _ = ap.split(roh)
    zahlen = [s for s in stellen if "1.145" in s["text"]]
    assert len(zahlen) >= 2
    assert all(s["text"].count("Tabelle 2: Armutsschwellen") == 1 for s in zahlen)
    fazit = [s for s in stellen if "Fließtext" in s["text"]]
    assert not any("Tabelle 2" in s["text"] for s in fazit)   # das neue Kapitel beginnt ohne sie


def test_neuer_text_ersetzt_die_alten_stellen(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    con = store._conn
    con.execute("INSERT INTO council_templates (kvonr, template_number, title, fetched_at) "
                "VALUES (1, '24/0001', 'Stadion', '2024-01-01')")
    for did in (10, 11):            # derselbe Text an zwei Vorlagen-Anlagen
        con.execute("INSERT INTO council_attachments (document_id, kvonr, label, raw_text, fetched_at, "
                    "status) VALUES (?, 1, 'Schallgutachten', ?, '2024-01-01', 'ok')",
                    (did, _bericht("zwei")))
    con.commit()
    ap.build_texts(store)
    ap.build_texts(store)           # ein zweiter Lauf schreibt nichts doppelt
    assert con.execute("SELECT COUNT(*) FROM council_attachment_docs").fetchone()[0] == 1
    erst = con.execute("SELECT COUNT(*) FROM council_attachment_passages").fetchone()[0]

    con.execute("UPDATE council_attachments SET raw_text = ? WHERE document_id = 11",
                (_bericht("siebzehn"),))
    con.commit()
    ap.build_texts(store)
    assert con.execute("SELECT COUNT(*) FROM council_attachment_docs").fetchone()[0] == 2
    assert con.execute("SELECT COUNT(*) FROM council_attachment_passages").fetchone()[0] == 2 * erst

    con.execute("DELETE FROM council_attachments WHERE document_id = 10")
    con.commit()
    ap.build_texts(store)
    assert con.execute("SELECT COUNT(*) FROM council_attachment_passages").fetchone()[0] == erst
    assert [r[0] for r in con.execute(
        "SELECT rowid FROM council_attachment_passages_fts WHERE council_attachment_passages_fts "
        "MATCH 'zwei'")] == []
    assert len([r[0] for r in con.execute(
        "SELECT rowid FROM council_attachment_passages_fts WHERE council_attachment_passages_fts "
        "MATCH 'siebzehn'")]) == 1
    store.close()
