---
kategorie: geaendert
wirkung: keine — Betriebsinfrastruktur für geringeren RAM- und Plattenverbrauch, keine sichtbare Funktionsänderung
---

**Gemeinsamer ML-Dienst und komprimierte Sicherungen.** Embedding- und Reranking-Modelle lassen sich künftig einmalig in einem lokalen Dienst (`ratslotse-ml`) vorhalten und von Produktion, Dev-Container und Cron-Läufen gemeinsam über einen Unix-Socket nutzen — mit Priorisierung für Produktionsanfragen und automatischem lokalem Fallback bei Ausfall. Ältere lokale Datenbanksicherungen packt `backup_db.py` ab 1 MB atomar und geprüft mit `zstd`, während der jüngste Stand für `restic`-Deduplizierung unkomprimiert bleibt.
