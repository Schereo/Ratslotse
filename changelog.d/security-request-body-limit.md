---
kategorie: behoben
wirkung: keine — Sicherheitskorrektur; übergroße Anfragen werden frühzeitig abgewiesen
---

**Übergroße HTTP-Anfragen werden nun vor dem Einlesen und Parsen mit Status 413 abgewiesen.** Nginx, das FastAPI-Backend und die Next.js-API-Routen begrenzen die zulässige Anfragegröße jetzt verbindlich (Standard 1 MiB, mit gezielten Ausnahmen für geteilte Notizen und den Medien-Upload des Social-Bots), und Validierungsfehler (422) spiegeln keine Client-Eingaben mehr zurück.
