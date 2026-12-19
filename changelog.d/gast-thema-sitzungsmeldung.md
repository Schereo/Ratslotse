---
kategorie: behoben
wirkung: keine — Fehlerbehebung; Gäste lösen auf Themenseiten keinen 401-Abruf auf /api/badges/event mehr aus
---

**Themenseiten zeigen ohne Konto keine falsche Sitzungsmeldung mehr.** Wer eine öffentliche Themenseite ohne Anmeldung öffnete, bekam bisher den Hinweis „Sitzung abgelaufen“, weil die Seite im Hintergrund ein Abzeichen-Ereignis melden wollte. Abzeichen werden jetzt erst gesendet, wenn ein aktives Konto angemeldet ist.
