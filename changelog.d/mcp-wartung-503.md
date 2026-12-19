---
kategorie: behoben
schalter: mcp-server
wirkung: keine — Fehlerbehebung; während eines Releases gibt es keine Einträge mehr in der Fehlerliste
---
**Während eines Releases bekommen eigene Agenten einen Hinweis zum erneuten Versuchen statt einer Fehlermeldung.** Der Werkzeugaufruf antwortet dann mit 503 und Wartezeit, und die Release-Wartung landet nicht mehr in der Fehlerliste.
