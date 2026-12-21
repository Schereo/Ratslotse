---
kategorie: geaendert
wirkung: keine — interne Laufzeit- und Speicheroptimierung im Städte-Cron ohne sichtbare Funktionsänderung
---

**Städte-Nachbarschaften und Ideen-Cluster rechnen jetzt inkrementell und blockweise.** Bleiben die Objektvektoren unverändert, überspringt der Nachbarschaftsschritt den Rechenlauf vollständig; bei kleinen Änderungen aktualisiert er nur die betroffenen Vorlagen und ihre Rückverweise mit demselben Ergebnis wie ein Vollneuaufbau. Die Ideen-Gruppierung berechnet Ähnlichkeiten blockweise ohne vollständige N×N-Matrix im Arbeitsspeicher.
