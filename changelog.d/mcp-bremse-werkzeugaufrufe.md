---
kategorie: behoben
schalter: mcp-server
wirkung: keine — Fehlerbehebung; gebremste Aufrufe stehen als rate_limited in Admin → Agenten (MCP)
---
**Eigene Agenten werden bei großen Recherchen nicht mehr abgewiesen.** Ratslotse zählt jetzt die Abfragen eines Agenten statt jeder einzelnen Verbindung und lässt deutlich mehr davon zu. Wird es doch einmal zu viel, sagt Ratslotse dem Agenten, wie lange er warten soll, statt ihn abzuweisen.
