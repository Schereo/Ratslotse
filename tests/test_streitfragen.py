"""The page "Parteien" says what an election programme wants — so every quote
in ``kommunalwahl/streitfragen.json`` has to stand in that programme, on that
page. A wrong one would put words into a party's mouth."""
from __future__ import annotations

import json

import pytest

from council import wahlprogramme as wp

FRAGEN = json.loads((wp.WURZEL / "streitfragen.json").read_text(encoding="utf-8"))["fragen"]


@pytest.mark.parametrize("frage", FRAGEN, ids=lambda f: f["key"])
def test_every_quote_stands_on_its_page(frage):
    known = {p["slug"] for p in wp.lists()}
    for p in frage["positions"]:
        assert p["slug"] in known and p["stance"] in ("for", "partly", "against"), p
        assert wp.squeeze(p["quote"]) in wp.squeeze(wp.page_text(p["slug"], p["page"])), (
            f"{frage['key']}: das Zitat von {p['slug']} steht nicht auf Seite {p['page']}")
    assert len({p["slug"] for p in frage["positions"]}) == len(frage["positions"])
    assert {"for", "against"} <= {p["stance"] for p in frage["positions"]}, "kein Widerspruch"
