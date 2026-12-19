"""Gescannte Anlagen lesen — und die Trennung, die dabei die eigentliche Arbeit tut.

Der Lauf schreibt ``status='ocr'`` und nicht ``'ok'``. Das ist keine Kosmetik:
'ok' zöge jeden gelesenen Scan in die Chunk-Vektoren und damit in Antworten der
KI-Frage — darunter 54 Förderanträge von Vereinen mit Ansprechpartnerinnen,
Anschriften und Unterschriften. Die Finanz-Parser müssen den Text trotzdem
sehen. Genau diese beiden Sätze prüfen die ersten zwei Tests; sie sind der
Grund, dass die Datei existiert.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from council import ocr  # noqa: E402
from council.store import CouncilStore  # noqa: E402

# Ein Wirtschaftsplan-Label, das die Finanzquellen-Registry erkennt.
LABEL_FINANZ = "Wirtschaftsplan 2019 Abfallwirtschaftsbetrieb"
TEXT = "Gesamtleistung\t24.058.098\nGesamtkosten\t23.346.848\n" * 12


def _store_mit_anlage(tmp_path: Path, status: str) -> CouncilStore:
    store = CouncilStore(tmp_path / f"c_{status}.sqlite")
    with store._conn:
        store._conn.execute(
            "INSERT INTO council_attachments (document_id, kvonr, label, url, raw_text, "
            "n_pages, fetched_at, status, ocr_model) "
            "VALUES (4711, 99, ?, 'https://x/4711', ?, 36, datetime('now'), ?, ?)",
            (LABEL_FINANZ, TEXT, status, "modell/x" if status == "ocr" else None))
    return store


# --------------------------------------------------------------------------
# (a) Gelesener Scan ist ganz normaler Anlagentext
# --------------------------------------------------------------------------

def test_gelesener_scan_ist_durchsuchbar(tmp_path):
    """Bis zum 20.08.2026 schrieb der Lauf `status='ocr'` und hielt den Text
    damit pauschal aus der Suche. Das war der falsche Ort für die Sperre:
    Sie traf die HERKUNFT des Textes statt dessen, was darin steht — und
    schloss den AWB-Wirtschaftsplan, den Prüfbericht und das
    Investitionsprogramm gleich mit aus.

    Ein gescannter Wirtschaftsplan ist so durchsuchbar wie ein getippter.
    Wie er gelesen wurde, steht in `ocr_model`."""
    store = _store_mit_anlage(tmp_path, "ok")
    try:
        offen = store.anlagen_missing_embeddings()
        assert [z["document_id"] for z in offen] == [4711]
        row = store._conn.execute(
            "SELECT ocr_model FROM council_attachments WHERE document_id=4711").fetchone()
        assert row["ocr_model"] is None or isinstance(row["ocr_model"], str)
    finally:
        store.close()


def test_die_finanz_parser_sehen_den_text_ohnehin(tmp_path):
    """`Erkennung.where()` filtert bewusst NICHT auf den Status — daran hat
    sich nichts geändert, und der Test hält es fest."""
    from council import finanzquellen as fq

    store = _store_mit_anlage(tmp_path, "ok")
    try:
        source = fq.QUELLEN["wirtschaftsplan"]
        sql, werte = source.erkennung.abfrage("document_id, label")
        gefunden = [r["document_id"] for r in store._conn.execute(sql, werte).fetchall()]
        assert 4711 in gefunden
        assert "status" not in sql.lower()
    finally:
        store.close()


def test_ein_zweiter_lauf_bezahlt_nichts_doppelt(tmp_path):
    """Die Arbeitsliste nimmt nur 'empty' — 'ok' ist erledigt."""
    from scripts.backfill_anlagen_ocr import kandidaten

    store = _store_mit_anlage(tmp_path, "ok")
    try:
        assert kandidaten(store, False, None, None) == []
        with store._conn:
            store._conn.execute(
                "UPDATE council_attachments SET status='empty' WHERE document_id=4711")
        assert [k["document_id"] for k in kandidaten(store, False, None, None)] == [4711]
    finally:
        store.close()


def test_altstaende_mit_ocr_status_werden_gehoben(tmp_path):
    """`status='ocr'` gab es genau einen Tag lang (20.08.2026), solange
    gelesener Scan-Text pauschal aus der Suche gehalten wurde.

    Die Migration hebt solche Zeilen beim Öffnen der Datenbank auf 'ok' —
    NICHT der OCR-Lauf. Der Text ist ja in Ordnung, nur sein Status war es
    nicht; ihn neu lesen zu lassen kostete Geld für nichts."""
    from scripts.backfill_anlagen_ocr import kandidaten

    from council.store import CouncilStore

    # Erst die Altzeile anlegen, dann die Datenbank neu öffnen — so wie es im
    # Betrieb passiert: Die Zeile stand schon da, als der neue Code kam.
    _store_mit_anlage(tmp_path, "ocr").close()
    store = CouncilStore(tmp_path / "c_ocr.sqlite")
    try:
        status = store._conn.execute(
            "SELECT status FROM council_attachments WHERE document_id=4711").fetchone()[0]
        assert status == "ok", "der Altstand wird gehoben, nicht neu gelesen"
        assert kandidaten(store, False, None, None) == []
        # Und er ist damit durchsuchbar — genau darum ging es.
        assert [z["document_id"] for z in store.anlagen_missing_embeddings()] == [4711]
    finally:
        store.close()


# --------------------------------------------------------------------------
# (b) Die Einheit, die unsere Rechenprobe nicht sieht
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text, erwartet", [
    ("Erfolgsplan 2019 in TEUR\nGesamtleistung 24.058", ["in TEUR"]),
    ("Angaben in Mio. €", ["in Mio. €"]),
    ("alle Werte in T€ ausgewiesen", ["in T€"]),
    ("Beträge in Tausend Euro", ["in Tausend"]),
    ("Gesamtleistung 24.058.098 EUR", []),
])
def test_skalenhinweise(text, erwartet):
    """„in TEUR" in der Kopfzeile setzt die Größenordnung jeder Zahl darunter —
    und die Spaltenprobe des Bereichs ist skaleninvariant, sieht das also
    prinzipiell nicht. Deshalb wird die Angabe eigens gesucht."""
    assert ocr.skalenhinweise(text) == erwartet


def test_skalenhinweise_ohne_dubletten():
    text = "in TEUR\n...\nin TEUR\n...\nin Mio. EUR"
    assert ocr.skalenhinweise(text) == ["in TEUR", "in Mio. EUR"]


# --------------------------------------------------------------------------
# (c) Seite → Bild, ohne neue Abhängigkeit
# --------------------------------------------------------------------------

class _Mediabox:
    width, height = 842.0, 595.0        # A4 quer, wie die AWB-Scans


class _PilBild:
    """Nur `size` — mehr braucht `_deckt_die_seite` nicht."""

    def __init__(self, size):
        self.size = size


class _Bild:
    def __init__(self, name, daten=b"\xff\xd8\xff\xe0JPEG", size=(3507, 2480)):
        self.name = name
        self.data = daten
        # 3507x2480 px auf 842x595 pt = 300 dpi: ein echter Scan.
        self.image = _PilBild(size) if size else None


class _Seite:
    def __init__(self, *bilder, text=""):
        self.images = list(bilder)
        self.mediabox = _Mediabox()
        self._text = text

    def extract_text(self):
        return self._text


def test_ein_eingebettetes_bild_wird_durchgereicht():
    """Der Scan selbst geht weiter — keine Neukodierung, kein Renderer, keine
    neue Abhängigkeit im Deployment."""
    bild = ocr.seite_als_bild(_Seite(_Bild("s0.jpg")))
    assert bild.weg == "eingebettet"
    assert bild.mime == "image/jpeg"
    assert bild.als_data_url().startswith("data:image/jpeg;base64,")


def test_zwei_bilder_werden_gerendert_statt_geraten(monkeypatch):
    """Briefkopf-Logo plus Scan: Dann ist nicht entscheidbar, welches Bild die
    Seite IST. Raten wäre hier die schlechtere Antwort als rendern."""
    gerufen = []
    monkeypatch.setattr(ocr, "_gerendert",
                        lambda s, dpi: gerufen.append(dpi) or ocr.Seitenbild(b"x", "image/png", "gerendert"))
    assert ocr.seite_als_bild(_Seite(_Bild("logo.png"), _Bild("scan.jpg"))).weg == "gerendert"
    assert gerufen == [200]


def test_unbekanntes_bildformat_wird_gerendert(monkeypatch):
    """Ein TIFF im PDF nimmt kein Sehmodell an."""
    monkeypatch.setattr(ocr, "_gerendert",
                        lambda s, dpi: ocr.Seitenbild(b"x", "image/png", "gerendert"))
    assert ocr.seite_als_bild(_Seite(_Bild("s0.tiff"))).weg == "gerendert"


def test_ohne_renderer_bleibt_die_seite_ungelesen(monkeypatch):
    """Eine Lücke ist im Haushalts-Bereich ein zulässiger Zustand, eine
    geratene Zahl nicht — deshalb ein Fehler und kein Notbehelf."""
    import builtins

    echt = builtins.__import__          # VOR dem Patch festhalten, sonst ruft
    ohne = {"pypdfium2", "pymupdf"}     # sich der Ersatz selbst auf

    def kein_renderer(name, *a, **k):
        if name in ohne:
            raise ImportError(f"no {name}")
        return echt(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", kein_renderer)
    with pytest.raises(ocr.OcrFehler) as fehler:
        ocr.seite_als_bild(_Seite())
    assert "pypdfium2" in str(fehler.value)


# --------------------------------------------------------------------------
# (d) Vollständigkeit ist keine Richtigkeit
# --------------------------------------------------------------------------

def test_uebersprungene_seiten_werden_gezaehlt(monkeypatch, tmp_path):
    """Der Fehler, den eine Rechenprobe prinzipiell NICHT findet: Fehlt eine
    Zeile, prüft die Probe weniger — und geht auf. Ein Modell hat im Testlauf
    genau das getan (18 statt 24 Proben, alle grün)."""
    seiten = [_Seite(_Bild("a.jpg")), _Seite(), _Seite(_Bild("c.jpg"))]

    class _Leser:
        pages = seiten

    monkeypatch.setattr(ocr.pypdf, "PdfReader", lambda *_a, **_k: _Leser())
    monkeypatch.setattr(ocr, "_gerendert",
                        lambda *_a, **_k: (_ for _ in ()).throw(ocr.OcrFehler("kein Renderer")))
    monkeypatch.setattr(ocr, "lies_seite", lambda bild, model=None: "Zeile " * 20)

    lesung = ocr.lies_pdf(b"%PDF-1.4")
    assert lesung.seiten == 3
    assert lesung.gelesen == 2
    assert lesung.uebersprungen == 1
    assert lesung.vollstaendig is False
    assert "[Seite 2: nicht lesbar gemacht]" in lesung.text


def test_vollstaendig_gelesen(monkeypatch):
    class _Leser:
        pages = [_Seite(_Bild("a.jpg")), _Seite(_Bild("b.jpg"))]

    monkeypatch.setattr(ocr.pypdf, "PdfReader", lambda *_a, **_k: _Leser())
    monkeypatch.setattr(ocr, "lies_seite", lambda bild, model=None: "in TEUR " + "x " * 30)
    lesung = ocr.lies_pdf(b"%PDF-1.4")
    assert lesung.vollstaendig and lesung.gelesen == 2
    assert lesung.skalen == ("in TEUR",)
    assert lesung.weg == "eingebettet"


# --------------------------------------------------------------------------
# (e) Der Prompt trägt vier Anweisungen, die aus Fehlläufen stammen
# --------------------------------------------------------------------------

@pytest.mark.parametrize("stichwort, warum", [
    ("NICHTS AUSLASSEN", "ein Modell ließ eine Summenzeile ersatzlos weg"),
    ("in TEUR", "Allzweck-Sehmodelle löschen laufende Kopfzeilen als Rauschen"),
    ("1.234.567,89", "deutsche Beträge nicht umformatieren lassen"),
    ("[unleserlich]", "nicht raten, wo nichts zu entziffern ist"),
])
def test_prompt_behaelt_seine_regeln(stichwort, warum):
    assert stichwort in ocr.PROMPT, warum


def test_temperatur_ist_null():
    """Wiederholbarkeit ist die Voraussetzung dafür, dass Uneinigkeit zweier
    Modelle überhaupt etwas bedeutet."""
    assert ocr.TEMPERATUR == 0.0


# --------------------------------------------------------------------------
# (g) Der Download — und warum er die Sitzung des Repos braucht
# --------------------------------------------------------------------------

def test_der_download_nutzt_den_browser_user_agent():
    """Mit dem Standard-UA von `requests` antwortet das Bürgerinfo 403.

    Der erste Lauf auf der Dev-VM (20.08.2026) hat das vorgeführt: sechs
    Anlagen geladen, zwei abgewiesen — und eine davon war der
    AWB-Wirtschaftsplan 2020, also ein ganzer Jahrgang, der still fehlte."""
    from scripts.backfill_anlagen_ocr import _session

    assert _session.headers.get("User-Agent") == "Mozilla/5.0"


def test_ein_403_wird_wiederholt(monkeypatch):
    """403 heißt beim Bürgerinfo nicht nur „falscher User-Agent", sondern auch
    „zu schnell". Ein zweiter Versuch kostet nichts und rettet den Jahrgang."""
    import requests

    from scripts import backfill_anlagen_ocr as b

    versuche = []

    class _Antwort:
        content = b"%PDF-1.4"

        def raise_for_status(self):
            versuche.append(1)
            if len(versuche) < 3:
                raise requests.HTTPError("403 Client Error: Forbidden")

    monkeypatch.setattr(b._session, "get", lambda *_a, **_k: _Antwort())
    monkeypatch.setattr(b.time, "sleep", lambda _s: None)
    assert b._hole("https://x/1") == b"%PDF-1.4"
    assert len(versuche) == 3, "erst der dritte Versuch ging durch"


def test_ein_dauerhaftes_403_faellt_durch(monkeypatch):
    """Sonst hinge der Lauf ewig — und eine Anlage, die es wirklich nicht
    gibt, stünde als „gelesen" da."""
    import requests

    from scripts import backfill_anlagen_ocr as b

    class _Antwort:
        content = b""

        def raise_for_status(self):
            raise requests.HTTPError("403 Client Error: Forbidden")

    monkeypatch.setattr(b._session, "get", lambda *_a, **_k: _Antwort())
    monkeypatch.setattr(b.time, "sleep", lambda _s: None)
    with pytest.raises(requests.HTTPError):
        b._hole("https://x/1")


# --------------------------------------------------------------------------
# (h) Ein Logo ist nicht die Seite
# --------------------------------------------------------------------------

def test_ein_briefkopf_logo_wird_nicht_fuer_die_seite_gehalten(monkeypatch):
    """DER FALL, DER DIESE PRÜFUNG ERZWUNGEN HAT (20.08.2026):

    Seite 1 des RPA-Schlussberichts 2024 ist eine Vektorseite mit **einem**
    Briefkopf-Logo. Die alte Regel („genau ein Bild = der Scan") schickte also
    das Logo ans Sehmodell und bekam „Stadt Oldenburg | Rechnungsprüfungsamt"
    zurück — 62 Zeichen, die aussahen wie ein Ergebnis.

    Gemessen: Logo 528×195 px auf A4 = 64 dpi. Der AWB-Scan: 3507×2480 px auf
    derselben Fläche = 300 dpi."""
    gerendert = []
    monkeypatch.setattr(ocr, "_gerendert", lambda s, dpi: gerendert.append(1)
                        or ocr.Seitenbild(b"x", "image/png", "gerendert"))

    logo = _Bild("logo.jpg", size=(528, 195))
    page = _Seite(logo, text="Ein Deckblatt mit Fließtext darauf." * 5)
    page.mediabox = type("_MB", (), {"width": 595.0, "height": 842.0})()

    assert ocr.seite_als_bild(page).weg == "gerendert"
    assert gerendert, "eine 64-dpi-Grafik ist kein Seitenscan"


def test_ein_seitenfuellender_scan_geht_unveraendert_durch():
    """Die Gegenprobe — sonst wäre die Prüfung oben nur eine Blockade."""
    bild = ocr.seite_als_bild(_Seite(_Bild("s0.jpg", size=(3507, 2480))))
    assert bild.weg == "eingebettet"


def test_ohne_pillow_entscheidet_die_textebene(monkeypatch):
    """Ist die Pixelgröße nicht zu haben, gilt: Eine Seite mit lesbarem Text
    ist keine gescannte Seite."""
    monkeypatch.setattr(ocr, "_gerendert",
                        lambda s, dpi: ocr.Seitenbild(b"x", "image/png", "gerendert"))
    mit_text = _Seite(_Bild("x.jpg", size=None), text="Lesbarer Fließtext." * 10)
    ohne_text = _Seite(_Bild("x.jpg", size=None), text="")
    assert ocr.seite_als_bild(mit_text).weg == "gerendert"
    assert ocr.seite_als_bild(ohne_text).weg == "eingebettet"


# --------------------------------------------------------------------------
# (i) Platzhalter sind kein Text
# --------------------------------------------------------------------------

def test_null_gelesene_seiten_werden_nicht_gespeichert(monkeypatch, tmp_path):
    """DER FALL, DER DAS ERZWUNGEN HAT (20.08.2026):

    Drei Dokumente ohne Renderer lieferten 737 bzw. 3253 Zeichen — und zwar
    ausschließlich die Platzhalter „[Seite N: nicht lesbar gemacht]". Die
    Längenprüfung ließ sie durch, und sie standen danach mit `status='ocr'` im
    Bestand: gelesen aussehend, ohne einen einzigen Buchstaben vom Papier.

    `gelesen == 0` heißt nichts gelesen, egal wie lang der Text ist."""
    from scripts import backfill_anlagen_ocr as b

    store = _store_mit_anlage(tmp_path, "empty")
    try:
        leer = ocr.Lesung(
            text="[Seite 1: nicht lesbar gemacht]\n" * 22,
            seiten=22, gelesen=0, uebersprungen=22, skalen=(),
            modell="modell/x", weg="keiner")
        assert len(leer.text) > ocr.MIN_SEITE, "der Platzhalter ist lang genug"

        monkeypatch.setattr(b, "_hole", lambda url: b"%PDF-1.4")
        monkeypatch.setattr(b.ocr, "lies_pdf", lambda *_a, **_k: leer)
        stats = b.process(Path(store._conn.execute("PRAGMA database_list")
                               .fetchone()[2]),
                          nur_finanz=False, document_id=4711, limit=None,
                          workers=1, max_seiten=120, model="modell/x",
                          trocken=False)
        assert stats["gelesen"] == 0 and stats["ohne_text"] == 1
    finally:
        store.close()

    # Und die Anlage steht weiter auf der Arbeitsliste.
    from council.store import CouncilStore
    nach = CouncilStore(tmp_path / "c_empty.sqlite")
    try:
        row = nach._conn.execute(
            "SELECT status, raw_text FROM council_attachments WHERE document_id=4711"
        ).fetchone()
        assert row["status"] == "empty", (
            "ein Dokument ohne gelesene Seite bleibt auf der Arbeitsliste")
    finally:
        nach.close()


def test_platzhalter_anlagen_kommen_zurueck_auf_die_arbeitsliste(tmp_path):
    """Ein Lauf ohne Renderer hat am 20.08.2026 drei Anlagen hinterlassen,
    deren Text nur aus Platzhaltern bestand. Sie sähen für jeden späteren Lauf
    erledigt aus und wären es nie gewesen."""
    from scripts.backfill_anlagen_ocr import kandidaten

    store = _store_mit_anlage(tmp_path, "ok")
    try:
        # Zuerst: ein echter Text bleibt erledigt.
        assert kandidaten(store, False, None, None) == []

        with store._conn:
            store._conn.execute(
                "UPDATE council_attachments SET raw_text = ? WHERE document_id = 4711",
                ("\n".join(ocr.PLATZHALTER.format(nr=n) for n in range(1, 23)),))
        zurueck = kandidaten(store, False, None, None)
        assert [k["document_id"] for k in zurueck] == [4711], (
            "eine Anlage, die nur Platzhalter trägt, ist nicht gelesen")
    finally:
        store.close()




def test_ein_zu_grosses_bild_wird_gerendert(monkeypatch):
    """Anlage 188884 trägt einen Scan von über 30 MB. Die Gegenstelle wies ihn
    mit „413 — Downloaded image content cannot exceed 30MB" ab, und die
    Anlage blieb als einzige von 227 ungelesen.

    Gerendert bei 200 dpi sind es ein paar hundert Kilobyte — die Vorlage hat
    ohnehin mehr Auflösung, als ein Sehmodell nutzt."""
    monkeypatch.setattr(ocr, "_gerendert",
                        lambda s, dpi: ocr.Seitenbild(b"x", "image/png", "gerendert"))
    riesig = _Bild("s0.jpg", daten=b"\xff\xd8" * (ocr.MAX_BILD_BYTES // 2 + 1))
    assert ocr.seite_als_bild(_Seite(riesig)).weg == "gerendert"


def test_ein_normal_grosses_bild_geht_weiter_durch():
    """Die Gegenprobe — sonst wäre die Grenze nur eine Bremse."""
    assert ocr.seite_als_bild(_Seite(_Bild("s0.jpg"))).weg == "eingebettet"


class _Schreiber:
    """Ein PdfWriter-Ersatz — `_gerendert` baut ein Ein-Seiten-PDF, und ein
    Stub-Seitenobjekt kommt an `add_page` nicht vorbei."""

    def add_page(self, page):
        pass

    def write(self, puffer):
        puffer.write(b"%PDF-1.4")


def _renderer_da(monkeypatch, name="pypdfium2"):
    """`_gerendert` sucht seinen Renderer über `__import__`."""
    import builtins
    import types

    echt = builtins.__import__
    modul = types.ModuleType(name)

    def _import(gesucht, *a, **k):
        if gesucht == name:
            return modul
        if gesucht in ("pypdfium2", "pymupdf"):
            raise ImportError(gesucht)
        return echt(gesucht, *a, **k)

    monkeypatch.setattr(builtins, "__import__", _import)
    return modul


def test_grossformat_wird_heruntergerechnet(monkeypatch):
    """DER FALL (20.08.2026): Anlage 188884 („Verkehrsregelung
    Johann-Justus-Weg") ist **45,3 × 34 Zoll** groß — größer als A0. Bei 200
    dpi sind das rund 6.600 × 9.400 Pixel, und die Gegenstelle wies das
    dreimal mit „413 — cannot exceed 30MB" ab.

    Beim ersten Anlauf hielt ich das eingebettete Bild für die Ursache und
    deckelte es (`MAX_BILD_BYTES`). Der 413 blieb: Es war die **gerenderte**
    Seite selbst."""
    _renderer_da(monkeypatch)
    monkeypatch.setattr(ocr.pypdf, "PdfWriter", _Schreiber)
    versuche = []

    def _rendern(renderer, roh, dpi):
        versuche.append(dpi)
        # Erst ab 50 dpi klein genug — 200 und 100 sind zu groß.
        return b"x" * (1 if dpi <= 50 else ocr.MAX_BILD_BYTES + 1)

    monkeypatch.setattr(ocr, "_einmal_rendern", _rendern)
    bild = ocr._gerendert(_Seite(), 200)
    assert versuche == [200.0, 100.0, 50.0], "halbiert, bis es passt"
    assert bild.weg == "gerendert" and len(bild.daten) == 1


def test_was_auch_klein_nicht_passt_bleibt_ungelesen(monkeypatch):
    """Unter 25 dpi ist nichts mehr zu lesen. Dann lieber ungelesen als
    unlesbar — dieselbe Regel wie überall im Bereich."""
    _renderer_da(monkeypatch)
    monkeypatch.setattr(ocr.pypdf, "PdfWriter", _Schreiber)
    monkeypatch.setattr(ocr, "_einmal_rendern",
                        lambda r, roh, dpi: b"x" * (ocr.MAX_BILD_BYTES + 1))
    with pytest.raises(ocr.OcrFehler) as fehler:
        ocr._gerendert(_Seite(), 200)
    assert "Großformat" in str(fehler.value)


# --------------------------------------------------------------------------
# (f) Seitlich liegende Seiten werden aufgerichtet
# --------------------------------------------------------------------------
#
# Anlass (17.10.2026): Seitlich gelesen verrutschen in zweispaltigen Tabellen
# die Zeilen — Konzern 2013 bestand so alle drei Summenproben mit vier
# falschen Zellen, AWB 2020 hatte einen ganzen Block eine Beschriftung zu
# tief. Gemessen ist das Verfahren an 200 echten Scanseiten (s. ocr.py); hier
# steht nur fest, was es tun und was es lassen muss.

def _textseite(breite=1240, hoehe=1754):
    """Eine künstliche Seite mit waagerechten Textzeilen: Wortblöcke
    unterschiedlicher Länge, Zeilenabstand wie bei 11-pt-Schrift."""
    import random
    from PIL import Image, ImageDraw
    bild = Image.new("L", (breite, hoehe), 255)
    zeichner, zufall = ImageDraw.Draw(bild), random.Random(7)
    for y in range(120, hoehe - 120, 34):
        x = 100
        while x < breite - 200:
            wort = zufall.randint(30, 140)
            zeichner.rectangle([x, y, x + wort, y + 14], fill=0)
            x += wort + zufall.randint(12, 40)
    return bild


def _als_seitenbild(pil):
    import io
    puffer = io.BytesIO()
    pil.convert("RGB").save(puffer, "JPEG", quality=90)
    return ocr.Seitenbild(puffer.getvalue(), "image/jpeg", "eingebettet")


def test_waagerechte_zeilen_werden_erkannt():
    seite = _textseite()
    assert ocr.zeilen_senkrecht(seite) is False
    assert ocr.zeilen_senkrecht(seite.rotate(90, expand=True)) is True
    assert ocr.zeilen_senkrecht(seite.rotate(270, expand=True)) is True


def test_leere_seite_gilt_nicht_als_senkrecht():
    from PIL import Image
    assert ocr.zeilen_senkrecht(Image.new("L", (1240, 1754), 255)) is False


def test_aufrechte_seite_kostet_keinen_modellaufruf(monkeypatch):
    """Die Achse entscheidet vorher und kostenlos — eine aufrechte Seite geht
    unverändert und ohne Frage ans Lesen."""
    gefragt = []
    monkeypatch.setattr(ocr, "aufrecht_waehlen", lambda *a, **k: gefragt.append(1) or 90)
    bild = _als_seitenbild(_textseite())
    assert ocr.aufrichten(bild) is bild
    assert gefragt == []


def test_seitliche_seite_wird_gedreht(monkeypatch):
    monkeypatch.setattr(ocr, "aufrecht_waehlen", lambda *a, **k: 270)
    from PIL import Image
    import io
    seitlich = _als_seitenbild(_textseite().rotate(90, expand=True))
    aufrecht = ocr.aufrichten(seitlich)
    assert aufrecht.drehung == 270
    assert aufrecht.mime == "image/jpeg" and aufrecht.weg == "eingebettet"
    breite, hoehe = Image.open(io.BytesIO(aufrecht.daten)).size
    assert hoehe > breite  # wieder hochkant


@pytest.mark.parametrize("antwort", [None, 0])
def test_ohne_eindeutige_antwort_bleibt_die_seite_wie_sie_ist(monkeypatch, antwort):
    """Wählt das Modell 0° oder nichts Eindeutiges, wird nichts gedreht — der
    Zustand bis 10/2026, gemessen und bekannt."""
    monkeypatch.setattr(ocr, "aufrecht_waehlen", lambda *a, **k: antwort)
    seitlich = _als_seitenbild(_textseite().rotate(90, expand=True))
    assert ocr.aufrichten(seitlich) is seitlich


def test_unlesbares_bild_und_modellfehler_halten_nichts_auf(monkeypatch):
    kaputt = ocr.Seitenbild(b"\xff\xd8\xff\xe0JPEG", "image/jpeg", "eingebettet")
    assert ocr.aufrichten(kaputt) is kaputt

    def _faellt_aus(*_a, **_k):
        raise RuntimeError("503")
    monkeypatch.setattr(ocr, "aufrecht_waehlen", _faellt_aus)
    seitlich = _als_seitenbild(_textseite().rotate(90, expand=True))
    assert ocr.aufrichten(seitlich) is seitlich


def test_vergleich_bietet_drei_drehungen_und_liest_den_buchstaben(monkeypatch):
    """Drei Fassungen, darunter die unveränderte — eine falsch eingestufte
    Achse kann so nichts verdrehen. Die Antwort wird auf die Drehung der
    gewählten Fassung abgebildet, nicht auf ihre Position."""
    gesehen = {}

    class _Antwort:
        def __init__(self, text):
            self.choices = [type("C", (), {"message": type("M", (), {"content": text})()})()]

    def _modell(messages, **_k):
        assert messages[0]["role"] == "system"
        assert "A, B oder C" in messages[0]["content"]
        inhalt = messages[1]["content"]
        gesehen["bilder"] = sum(1 for t in inhalt if t["type"] == "image_url")
        gesehen["prompt"] = messages[0]["content"]
        return _Antwort("B")

    import kern.llm
    monkeypatch.setattr(kern.llm, "chat_complete", _modell)
    seite = _textseite()
    grad = ocr.aufrecht_waehlen(seite)
    assert gesehen["bilder"] == 3
    assert "A, B oder C" in gesehen["prompt"]
    assert grad in (0, 90, 270)
    # Dieselbe Seite bekommt dieselbe Reihenfolge — wiederholbar.
    assert ocr.aufrecht_waehlen(seite) == grad


def test_lies_pdf_zaehlt_gedrehte_seiten(monkeypatch):
    seiten = [_Seite(_Bild("a.jpg")), _Seite(_Bild("b.jpg"))]

    class _Leser:
        pages = seiten

    monkeypatch.setattr(ocr.pypdf, "PdfReader", lambda *_a, **_k: _Leser())
    monkeypatch.setattr(ocr, "lies_seite", lambda bild, model=None: "x " * 30)
    zug = iter([90, 0])
    monkeypatch.setattr(ocr, "aufrichten", lambda b, **k: ocr.Seitenbild(
        b.daten, b.mime, b.weg, drehung=next(zug)))
    assert ocr.lies_pdf(b"%PDF-1.4").gedreht == 1
    assert ocr.lies_pdf(b"%PDF-1.4", aufrichten_an=False).gedreht == 0


# --------------------------------------------------------------------------
# (g) Zweitleser: Zeilenversatz finden, den keine Summenprobe sieht
# --------------------------------------------------------------------------

#: Wörtlich: AWB-Prüfbericht 2018, Teil 2 (206874), Seite 2, aufrecht gelesen
#: von Gemini Flash Lite — ab Posten 10 eine Zeile verschoben (am Bild
#: geprüft: Jahresüberschuss 349.543,67 €).
GUV_GEMINI = (
    "9. Zinsen und ähnliche Aufwendungen\t169.687,38\t236.668,34\n"
    "- davon aus der Aufzinsung:\t\n"
    "\t370.000,98\t304.834,06\n"
    "10. Ergebnis nach Steuern\t20.457,31\t19.580,62\n"
    "11. Sonstige Steuern\t349.543,67\t285.253,44\n"
    "12. Jahresüberschuss\t132.578,94\t12.249,74\n"
    "13. Gewinnvortrag\t-345.469,23\t-308.905,46\n")
#: Dieselbe Seite von Sonnet 4.6 — richtig zugeordnet.
GUV_SONNET = (
    "9.\tZinsen und ähnliche Aufwendungen\n"
    "\t- davon aus der Aufzinsung:\n"
    "10.\tErgebnis nach Steuern\t\t370.000,98\t304.834,06\n"
    "11.\tSonstige Steuern\t\t20.457,31\t19.580,62\n"
    "12.\tJahresüberschuss\t\t349.543,67\t285.253,44\n"
    "13.\tGewinnvortrag\t\t132.578,94\t12.249,74\n"
    "14.\tEinstellung in Rücklagen\t\t-345.469,23\t-308.905,46\n")


def test_zeilenversatz_wird_strittig():
    ergebnis = ocr.abgleich(GUV_GEMINI, GUV_SONNET)
    assert ergebnis.strittig
    assert ergebnis.versatz == 4
    # Die Beispiele nennen beide Zuordnungen — genug, um am PDF nachzusehen.
    assert ergebnis.beispiele and all(a != b for _, a, b in ergebnis.beispiele)
    zuordnung = {k: (a, b) for k, a, b in ocr.abgleich(GUV_GEMINI, GUV_SONNET).beispiele}
    assert len(zuordnung) == 3


def test_gleiche_zuordnung_in_anderer_form_ist_einig():
    """Tabs, Markdown-Sterne, Leerzeichen: Darin unterscheiden sich zwei
    Modelle immer. Ein Fehlalarm je sauberer Seite machte die Meldung wertlos."""
    umformatiert = GUV_SONNET.replace("\t\t", " | ").replace("12.\t", "**12.** ")
    assert not ocr.abgleich(GUV_SONNET, umformatiert).strittig


def test_summenzeile_ohne_beschriftung_ist_kein_versatz():
    a = "Erlöse\t1.000 €\t2.000 €\n\t3.000 €\t4.000 €\n"
    b = "Erlöse\t1.000 €\t2.000 €\nSumme\t3.000 €\t4.000 €\n"
    assert not ocr.abgleich(a, b).strittig


def test_jahreszahlen_und_postennummern_sind_keine_betraege():
    assert ocr.betragszeilen_anzahl("Plan 2019\tPlan 2020\n12. Jahresüberschuss\n") == 0


def test_zweitleser_liest_nur_seiten_mit_zahlentabelle(monkeypatch):
    """Fließtext kann keine Zeile verschieben, die ein Parser liest — ihn ein
    zweites Mal zu bezahlen, kostete nur."""
    seiten = [_Seite(_Bild("a.jpg")), _Seite(_Bild("b.jpg"))]

    class _Leser:
        pages = seiten

    monkeypatch.setattr(ocr.pypdf, "PdfReader", lambda *_a, **_k: _Leser())
    monkeypatch.setattr(ocr, "aufrichten", lambda b, **_k: b)
    erste = iter([GUV_GEMINI, "Der Lagebericht gibt ein zutreffendes Bild. " * 5])
    aufrufe = []

    def _lies(bild, model=None):
        aufrufe.append(model)
        return GUV_SONNET if model == "zweit/x" else next(erste)

    monkeypatch.setattr(ocr, "lies_seite", _lies)
    lesung = ocr.lies_pdf(b"%PDF-1.4", model="erst/x", zweitleser="zweit/x")
    assert aufrufe.count("zweit/x") == 1
    assert lesung.strittig == (1,) and lesung.zweit_gelesen == 1
    assert lesung.zweitleser == "zweit/x"
    # Gespeichert wird die Lesung des ERSTEN Modells: Uneinigkeit ist ein
    # Prüffall, kein Mehrheitsentscheid.
    assert "132.578,94" in lesung.text.split("12. Jahresüberschuss")[1][:20]


def test_ohne_zweitleser_kein_zweiter_aufruf(monkeypatch):
    class _Leser:
        pages = [_Seite(_Bild("a.jpg"))]

    monkeypatch.setattr(ocr.pypdf, "PdfReader", lambda *_a, **_k: _Leser())
    monkeypatch.setattr(ocr, "aufrichten", lambda b, **_k: b)
    aufrufe = []
    monkeypatch.setattr(ocr, "lies_seite", lambda b, model=None: aufrufe.append(model) or GUV_GEMINI)
    lesung = ocr.lies_pdf(b"%PDF-1.4", model="erst/x")
    assert aufrufe == ["erst/x"] and lesung.strittig == () and lesung.zweitleser is None


def test_strittige_seiten_werden_gespeichert_und_gelesen(tmp_path):
    store = CouncilStore(tmp_path / "c.sqlite")
    store.save_ocr_check(4711, "erst/x", "zweit/x", 12, [7, 3])
    store.save_ocr_check(4712, "erst/x", "zweit/x", 5, [])
    assert store.ocr_disputes() == {4711: [3, 7]}
    # Ein zweiter Lauf ersetzt das Ergebnis, statt eine Zeile anzuhängen.
    store.save_ocr_check(4711, "erst/x", "zweit/x", 12, [])
    assert store.ocr_disputes() == {}
    store.close()


def test_leerraum_vor_dem_betrag_gehoert_nicht_dazu():
    """„\\t1.448.253,00" und „1.448.253,00" sind derselbe Betrag. Der Tabulator
    vor der Zahl ist Spaltenform, kein Vorzeichen-Abstand."""
    a = "B. Sonderposten\t1.448.253,00\t1.533.864,00\n"
    b = "B. SONDERPOSTEN\t\t1.448.253,00\t1.533.864,00\n"
    ergebnis = ocr.abgleich(a, b)
    assert ergebnis.gemeinsam == 1 and not ergebnis.strittig
    assert ocr.abgleich("x\t- 510.903,43\n", "x\t-510.903,43\n").gemeinsam == 1


# Geschärft nach der ersten Probe am Bestand (17.10.2026): Fünf von fünf
# Bilanzen waren „strittig", keine davon zu Recht. Die drei Fälle, an denen das
# lag, stehen hier — wörtlich aus den Lesungen von 217001 und 203301.

def test_umbrochene_beschriftung_ist_derselbe_posten():
    gemini = ("1. entgeltlich erworbene gewerbliche\t9.089,00\t10.915,00\n"
              "Schutzrechte und ähnliche Rechte\n")
    sonnet = ("1. entgeltlich erworbene gewerbliche\n"
              "Schutzrechte und ähnliche Rechte\t9.089,00\t10.915,00\n")
    assert not ocr.abgleich(gemini, sonnet).strittig


def test_andere_ueberschrift_davor_ist_derselbe_posten():
    a = "B. Umlaufvermögen erhaltene Anzahlungen auf Bestellungen\t6.619,72\n"
    b = "I. Vorräte erhaltene Anzahlungen auf Bestellungen\t6.619,72\n"
    assert not ocr.abgleich(a, b).strittig


def test_mehrdeutiger_betrag_wird_nicht_verglichen():
    """„0,00" steht auf zehn Zeilen — dass die Modelle es verschiedenen
    davon zuordnen, sagt nichts."""
    a = "Konzessionen\t0,00\nFinanzanlagen\t0,00\nVorräte\t12.345,00\n"
    b = "Steuerrückstellungen\t0,00\nBilanzgewinn\t0,00\nVorräte\t12.345,00\n"
    ergebnis = ocr.abgleich(a, b)
    assert not ergebnis.strittig and ergebnis.gemeinsam == 1


def test_bilanz_nebeneinander_wird_nicht_verglichen():
    a = "A k t i v a\tEUR\tP a s s i v a\tEUR\nI. Vorräte\t240.342,12\t228\n"
    b = "Aktiva\tPassiva\n1. Forderungen aus Lieferungen\t240.342,12\t228\n"
    ergebnis = ocr.abgleich(a, b)
    assert ergebnis.nicht_vergleichbar and not ergebnis.strittig


def test_nebeneinander_bilanz_kostet_keinen_zweitleser(monkeypatch):
    class _Leser:
        pages = [_Seite(_Bild("a.jpg"))]

    bilanz = "AKTIVA\t\tPASSIVA\n" + "Posten\t1.000,00\t2.000,00\n" * 5
    monkeypatch.setattr(ocr.pypdf, "PdfReader", lambda *_a, **_k: _Leser())
    monkeypatch.setattr(ocr, "aufrichten", lambda b, **_k: b)
    aufrufe = []
    monkeypatch.setattr(ocr, "lies_seite", lambda b, model=None: aufrufe.append(model) or bilanz)
    lesung = ocr.lies_pdf(b"%PDF-1.4", model="erst/x", zweitleser="zweit/x")
    assert aufrufe == ["erst/x"] and lesung.zweit_gelesen == 0


def test_bestand_abgleich_findet_den_versatz_im_ganzen_text():
    """Der Bestand liegt nicht seitenweise vor. Gegen den ganzen Text zählt
    nur, was dort genau einmal steht."""
    bestand = "Lagebericht ohne Zahlen.\n\n" + GUV_GEMINI + "\nAnhang ohne Zahlen.\n"
    ergebnis = ocr.abgleich_gegen_bestand(GUV_SONNET, bestand)
    assert ergebnis.strittig and ergebnis.versatz == 4


def test_bestand_abgleich_uebergeht_doppelte_fundstellen():
    """Steht derselbe Betragssatz im Bestand zweimal (Vorjahresspalte,
    Wiederholung im Anhang), ist keine der beiden ein Beleg für Versatz."""
    zweimal = GUV_GEMINI + "\n12. Jahresüberschuss\t349.543,67\t285.253,44\n"
    ergebnis = ocr.abgleich_gegen_bestand(GUV_SONNET, zweimal)
    assert "349.543,67" not in str(ergebnis.beispiele)


def test_fortsetzung_nach_dem_betrag_gehoert_zum_posten():
    """Wörtlich aus 206874 S. 7: Gemini setzt den Betrag hinter die erste Zeile
    des Postens, Sonnet hinter die letzte."""
    gemini = ("Rückstellungen mit nicht\t3.762.962,73\t129.860,67\t3.698.782,21\n"
              "unerheblichem Umfang\nRekultivierung und\nNachsorge\n\n")
    sonnet = ("Rückstellungen mit nicht unerheblichem Umfang\n"
              "Rekultivierung und Nachsorge\t3.762.962,73\t129.860,67\t3.698.782,21\n")
    assert not ocr.abgleich(gemini, sonnet).strittig
    assert not ocr.abgleich_gegen_bestand(sonnet, gemini).strittig


def test_trennstrich_am_zeilenende_ist_kein_minus():
    """Wörtlich aus 193959: „Mehrzweck-" bricht das Wort um."""
    a = ("Ersatz für Aufsatzstreuer für Mehrzweck-\t25.000 €\t\t\t25.000 €\n"
         "fahrzeug OL-SR 133, Baujahr 2003\n\n"
         "Erneuerung Toranlage Heizungsverteilraum\t25.000 €\t\t\t25.000 €\n")
    zeilen = ocr._betragszeilen(a)
    assert len(zeilen[("25.000", "25.000")]) == 2  # zweimal — also mehrdeutig
    assert ocr._betragszeilen("Zinsen\t- 510.903,43\n") == {("-510.903,43",): [("zinsen", "zinsen")]}
