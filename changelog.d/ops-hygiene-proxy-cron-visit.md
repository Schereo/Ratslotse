---
kategorie: behoben
---
**Zuverlässigere Parteien-Positionen, sauberes Ende bei abgelaufener Sitzung und repariertes Nachladen der Punkt-Anlagen.** Der Baustein „Das sagen die Parteien“ läuft nun über eine eigene Next.js-Route ohne 30-Sekunden-Proxy-Abbruch, der Besuchs-Ping stoppt bei abgelaufener Sitzung (`401`) statt weiterzulaufen, der Gremien-Cron lässt die Datenbank beim Nachladen von Punkt-Anlagen und Anträgen offen, und der Haushaltsvollzug-Ingest fängt abgebrochene HTTP-Downloads ab.
