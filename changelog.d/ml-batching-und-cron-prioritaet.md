---
kategorie: behoben
wirkung: keine — interne Performance- und Ressourcenoptimierung ohne neue Nutzerfunktion
---
**Der ML-Client zerlegt große Embedding-Aufträge jetzt automatisch in kleine Pakete, und der Wochenlauf bettet nur noch geänderte Beschlüsse neu ein.** Hintergrundläufe melden sich standardmäßig mit niedriger Priorität am ML-Gate, damit laufende Nutzeranfragen nicht blockiert werden und `embed_decisions.py` keinen lokalen MiniLM-Rückfall mehr auslöst.
