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

1. installiert und startet `ratslotse-ml.service` (`--preload`, Unix-Socket
   `/run/ratslotse-ml/ml.sock`, Rechte `0660`),
2. wartet auf `GET /health` über den Socket,
3. hinterlegt `/etc/sudoers.d/ratslotse-ml` (`visudo`-geprüft),
4. setzt `ML_SERVICE_URL=unix:///run/ratslotse-ml/ml.sock` in der Host-`.env`,
5. teilt den Socket per Incus-`proxy`-Device mit dem Container `dev` und setzt
   dort `ML_SERVICE_URL` sowie `ML_CALLER=dev`,
6. startet mit `--neustart` die jeweils aktive API-Farbe auf Prod und Dev neu.

## Rückbau

```bash
sudo bash /home/<user>/app/deploy/ml/einrichten.sh /home/<user>/app --rueckbau
```

Fällt der Dienst im Betrieb aus, protokolliert `council/ml_client.py` eine
gedrosselte Warnung und die Aufrufer fallen automatisch auf die lokale
Inferenz zurück.

## Priorisierung

Anfragen laufen seriell durch ein Priority-Gate: `prod` (0) vor `dev` (1) vor
`cron` (2). Für `dev` gilt zusätzlich ein engerer Text-Deckel (256 statt 512).
