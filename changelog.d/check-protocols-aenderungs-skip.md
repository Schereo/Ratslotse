---
kategorie: geaendert
wirkung: keine — interne Cron-Optimierung ohne sichtbare Änderung für Nutzer*innen
---

**Täglicher Protokoll-Cron überspringt unveränderte Neuaufbauten.** Wichtig-Score, Volltextindex und Grundakten speichern ihren Eingabe-Fingerabdruck in `council_build_meta` und werden im Tageslauf nur dann neu berechnet, wenn sich relevante Quelldaten geändert haben oder das jeweilige Ziel unvollständig ist.
