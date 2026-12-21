"""Council package: scraper, stores, parsers and the shared ML daemon.

The four names below load lazily (PEP 562). Importing a light submodule such
as ``council.embeddings`` used to run this file first and with it the scraper
and the whole store — about 80 modules. The shared ML daemon
(``council/ml_server.py``) runs for days and is restarted by the deploy when
the code it loaded changes (``scripts/ml_dienst.py``); with the eager imports
nearly every deploy touching ``council/`` restarted it for code it never runs.
"""
from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .scraper import AgendaItem, CouncilScraper, CouncilSession
    from .store import CouncilStore

__all__ = ["CouncilSession", "AgendaItem", "CouncilScraper", "CouncilStore"]

_LAZY = {
    "CouncilSession": "scraper",
    "AgendaItem": "scraper",
    "CouncilScraper": "scraper",
    "CouncilStore": "store",
}


def __getattr__(name: str) -> Any:
    modul = _LAZY.get(name)
    if modul is None:
        raise AttributeError(f"module 'council' has no attribute {name!r}")
    value = getattr(import_module(f"council.{modul}"), name)
    globals()[name] = value
    return value
