---
kategorie: behoben
schalter: mcp-server
wirkung: keine — Sicherheitskorrektur; Limits und Protokollierung abgesichert
---
**Der MCP-Server begrenzt Stapelanfragen, übergroße Argumente und das parallele Nachladen von Anlagen.** JSON-RPC-Stapel dürfen höchstens 20 Nachrichten enthalten, jedes Element zählt gegen die Kontobremse, und das Nachladen von Anlagen aus dem Ratsinformationssystem ist je Konto und in der Parallelität gedeckelt. Suchtexte werden vor der Kontaktdaten-Maskierung gekürzt und die Erkennungsmuster laufen ohne Backtracking in linearer Zeit.
