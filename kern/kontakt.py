"""Betreiber und Kontaktadresse — für Texte, die das Backend erzeugt.

Die Quelle ist ``web/frontend/lib/kontakt.ts`` (Impressum, Datenschutz); die
iOS-App führt eine eigene Kopie. Diese hier braucht „Frag den Rat“, wenn
jemand nach Ratslotse selbst fragt (``council.qa.ausserhalb_block``).
``tests/test_kontaktadresse.py`` hält alle drei Kopien zusammen.
"""
from __future__ import annotations

BETREIBER_NAME = "Tim Sigl"
KONTAKT_EMAIL = "ratslotse@timsigl.de"
