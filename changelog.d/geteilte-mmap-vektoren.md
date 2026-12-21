---
kategorie: geaendert
wirkung: keine — interne Speicher- und Startzeit-Optimierung für die Suchmatrizen ohne sichtbare Funktionsänderung
---

**Geteilte Read-Only-`mmap`-Vektordateien und echte Kanal-Versionierung senken den Speicherbedarf der API-Prozesse.** Die fünf Embedding-Kanäle (Beschlüsse, Vorlagen, Presse, Anlagen und Wortbeiträge) tragen eigene Generationen in `council_vector_generations` und lassen sich über `scripts/build_vector_mmap.py` als unveränderliche, inhaltsadressierte FP32-Dateien unter `VECTOR_MMAP_DIR` ablegen. Prod-Worker (Blau/Grün) und der Dev-Container binden dieselben Seiten schreibgeschützt im gemeinsamen Seiten-Cache ein; bei fehlenden oder ungültigen Dateien fällt das Laden nahtlos auf das direkte SQLite-Streaming zurück.
