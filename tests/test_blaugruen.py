"""scripts/blaugruen.py einheiten: Wer fragt, bekommt die Units, die ausliefern."""
from __future__ import annotations

from scripts import blaugruen


def test_ohne_weiche_die_alten_units(tmp_path, monkeypatch):
    monkeypatch.setattr(blaugruen, "WEICHE", tmp_path / "aktiv.conf")
    assert blaugruen.einheiten() == {"farbe": "", "api_unit": "nwz-web-api",
                                     "web_unit": "nwz-web-frontend", "next_dir": ".next"}


def test_mit_weiche_die_aktive_farbe(tmp_path, monkeypatch, capsys):
    konfig = tmp_path / "etc"
    konfig.mkdir()
    (konfig / "gruen.env").write_text(
        "RATSLOTSE_FARBE=gruen\nAPI_PORT=8002\nWEB_PORT=3002\nRATSLOTSE_NEXT_DIR=.next-gruen\n")
    weiche = tmp_path / "aktiv.conf"
    weiche.symlink_to("upstream-gruen.conf")
    monkeypatch.setattr(blaugruen, "WEICHE", weiche)
    monkeypatch.setattr(blaugruen, "KONFIG", konfig)
    assert blaugruen.main(["einheiten"]) == 0
    # So liest es der Deploy: `eval "$(… einheiten)"`.
    assert capsys.readouterr().out.splitlines() == [
        "farbe=gruen", "api_unit=nwz-web-api@gruen", "web_unit=nwz-web-frontend@gruen",
        "next_dir=.next-gruen"]
