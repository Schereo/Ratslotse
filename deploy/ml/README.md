# Gemeinsamer ML-Dienst (`ratslotse-ml`)

Hält genau **eine** warme Instanz der beiden ONNX-Modelle (`fastembed`-Embedding und
`jina-reranker-v2-base-multilingual`) für die Prod-API, die Dev-API im
Incus-Container und die Cron-Skripte. Dadurch fällt der doppelte Speicherbedarf
(rund 2,5–2,8 GB pro API-Prozess) weg, ohne dass sich Modellausgaben oder
Antwortzeiten verschlechtern.

## Einrichtung auf dem Server

```bash
sudo bash /home/<user>/app/deploy/ml/einrichten.sh /home/<user>/app --neustart
```

Das Skript:

1. legt in der Host-`.env` `ML_SERVICE_TOKEN` (Host: Prod-API, Cron) und
   `ML_SERVICE_TOKEN_DEV` (Dev-Container) an, wenn sie fehlen,
2. installiert und startet `ratslotse-ml.service` (`--preload`, Unix-Socket
   `/run/ratslotse-ml/ml.sock`, Rechte `0660`),
3. wartet auf `GET /health` über den Socket und bricht ab, wenn der Dienst
   nicht `"auth": "token"` meldet,
4. hinterlegt `/etc/sudoers.d/ratslotse-ml` (`visudo`-geprüft),
5. setzt `ML_SERVICE_URL=unix:///run/ratslotse-ml/ml.sock` in der Host-`.env`,
6. teilt den Socket per Incus-`proxy`-Device mit dem Container `dev` und setzt
   dort `ML_SERVICE_URL`, `ML_CALLER=dev` und als `ML_SERVICE_TOKEN` das
   Dev-Token,
7. startet mit `--neustart` die jeweils aktive API-Farbe auf Prod und Dev neu —
   ohne Neustart kennen laufende APIs ein neues Token nicht und rechnen lokal.

Das Skript lässt sich wiederholen; vorhandene Tokens bleiben.

## Rückbau

```bash
sudo bash /home/<user>/app/deploy/ml/einrichten.sh /home/<user>/app --rueckbau
```

## Beim Deploy

Der Dienst behält den Code, mit dem er gestartet wurde. `/health` nennt unter
`code` die Repo-Dateien, die er geladen hat (nur `council/` und `kern/`), und
einen Hash darüber. Der Prod-Deploy (`deploy.yml`, Schritt „ML-Dienst
nachziehen", nach `pip install` und vor dem Umschalten) hasht dieselben Dateien
auf der Platte (`scripts/ml_dienst.py nachziehen`) und startet den Dienst nur
neu, wenn sie sich unterscheiden — dann rechnet die laufende API ein paar
Sekunden lokal. Danach wartet er, bis der neue Prozess mit dem neuen Code und
`auth=token` antwortet. Scheitert das, endet der Schritt mit einer Warnung und
der Deploy läuft weiter.

Damit nicht jede Änderung unter `council/` einen Neustart auslöst, lädt
`council/__init__.py` Scraper und Store erst bei Bedarf: Der Dienst lädt rund
zehn Repo-Module statt achtzig.

`einrichten.sh` braucht es nur noch für Änderungen an Unit, Tokens oder der
Freigabe für den Dev-Container.

Fällt der Dienst im Betrieb aus, protokolliert `council/ml_client.py` eine
gedrosselte Warnung und die Aufrufer fallen automatisch auf die lokale
Inferenz zurück.

## Wer fragt: Token statt Header

Der Dienst erkennt den Aufrufer am Bearer-Token. Das Dev-Token wird immer als
`dev` bedient, gleich was im Header `X-ML-Caller` steht; mit dem Host-Token
darf der Header die eigene Priorität nur senken (`cron`), ein unbekannter Wert
zählt als `cron`. Ist kein Token gesetzt, antworten `/embed` und `/rerank` mit
503, die Modelle werden nicht geladen, und `/health` meldet `"auth": "missing"`
— der Dienst läuft weiter, damit systemd ihn nicht im Takt neu startet.
`--allow-unauthenticated` schaltet das ab und ist nur für lokale Versuche da.

Hintergrund: Der Dev-Container teilt den Socket und fährt Probe-Deploys
beliebiger Zweige. Bis 12/2026 genügte dort `X-ML-Caller: prod`, um vor der
Prod-API bedient zu werden und den größeren Text-Deckel zu bekommen.

## Priorisierung

Anfragen laufen seriell durch ein Priority-Gate: `prod` (0) vor `dev` (1) vor
`cron` (2). Für `dev` gilt zusätzlich ein engerer Text-Deckel (256 statt 512).
