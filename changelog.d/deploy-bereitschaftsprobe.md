---
kategorie: hinzugefuegt
wirkung: keine — interne Bereitschaftsprobe für Blau/Grün-Deploys, keine Funktion für Nutzer*innen
---

**Blau/Grün-Deploys warten vor dem Umschalten auf die Bereitschaft der neuen API.** Der neue Endpunkt `/api/ready` meldet erst `200`, wenn beide Datenbanken erreichbar sind, das Modell-Aufwärmen abgeschlossen ist und bei konfiguriertem ML-Dienst kein lokaler Fallback geladen wurde; vorher bleibt die bestehende Farbe aktiv.
