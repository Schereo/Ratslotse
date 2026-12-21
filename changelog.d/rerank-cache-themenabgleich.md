---
kategorie: geaendert
wirkung: keine — interne Laufzeit- und CPU-Optimierung für den wöchentlichen Themenabgleich ohne sichtbare Funktionsänderung
---

**Schnellerer Themenabgleich durch dauerhaften Rerank-Cache.** `match_topics_decisions.py` speichert berechnete Cross-Encoder-Werte für `(Modell, Anfrage, Beschluss, Text-Hash)` in einer eigenen SQLite-Datei (`data/rerank_cache.sqlite`) und verwendet sie bei unveränderten Paaren wieder, statt sie jede Woche neu zu berechnen. Ändern sich Anfrage, Textauszug oder Reranker-Modell, wird das Paar automatisch neu bewertet; alte Einträge werden nach dem Lauf bereinigt, und bei Cache-Fehlern läuft die Bewertung unverändert direkt weiter.
