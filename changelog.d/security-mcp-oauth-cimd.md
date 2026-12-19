---
kategorie: behoben
schalter: mcp-server
wirkung: keine — Sicherheitskorrektur ohne Verhaltensänderung für reguläre Clients
---

**OAuth-Client-Abrufe sind gegen langsame Antworten und unbegrenztes Cache-Wachstum abgesichert.** Beim Laden fremder Client-Steckbriefe (CIMD) gilt nun eine harte Gesamtfrist statt einzelner Lese-Timeouts, rohe wie entpackte Nutzdaten sind jeweils auf zehn Kilobyte begrenzt (bei weiterhin unterstützter gzip- und deflate-Komprimierung), und Abrufe sind je Netzadresse sowie in der Gesamtparallelität gedeckelt. Ungenutzte CIMD-Einträge ohne Freigabe werden nach Ablauf der Cache-Dauer aufgeräumt und insgesamt hart auf 500 Einträge begrenzt.
