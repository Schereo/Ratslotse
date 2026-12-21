---
kategorie: geaendert
wirkung: keine — interne CPU- und RAM-Optimierung im Backend ohne sichtbare Funktionsänderung
---

**Weniger CPU- und Speicherverbrauch im Backend.** Direkte Datenbank-Öffnungen im Web-Backend (`Store`/`CouncilStore`, unter anderem `/api/health`) nutzen jetzt durchgängig `einmal=True`, statt bei jedem Aufruf Schema und Migrationen erneut zu prüfen. Embedding-Matrizen werden ohne Zwischenpuffer direkt in vorallokierte NumPy-Arrays gestreamt und `chunk_text`-Spalten für Vorlagen, Presse und Anlagen nur noch für die Top-Treffer nachgeladen; große gecachte JSON-Antworten (`/api/council/budget`, `/api/council/people-directory`, u. a.) werden vorserialisiert ausgeliefert.
