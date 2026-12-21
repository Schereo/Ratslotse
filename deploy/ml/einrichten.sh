#!/bin/bash
# Richtet den gemeinsamen ML-Dienst (ratslotse-ml) auf Prod ein und teilt den
# Unix-Socket optional mit dem Incus-Dev-Container (deploy/ml/README.md).
#
#   sudo bash deploy/ml/einrichten.sh /home/NUTZER/app
#   sudo bash deploy/ml/einrichten.sh /home/NUTZER/app --neustart
#   sudo bash deploy/ml/einrichten.sh /home/NUTZER/app --rueckbau
set -euo pipefail

quelle=$(cd "$(dirname "$0")" && pwd)
app=${1:?Aufruf: einrichten.sh APP-VERZEICHNIS [--neustart | --rueckbau]}
app=${app%/}
modus=${2:-einrichten}

[ "$(id -u)" = 0 ] || { echo "Nur als root." >&2; exit 1; }
[ -f "$app/.env" ] || { echo "$app/.env fehlt. Ist das das App-Verzeichnis?" >&2; exit 1; }
nutzer=$(stat -c %U "$app")
[ "$app" = "/home/$nutzer/app" ] || { echo "Erwartet /home/$nutzer/app, nicht $app." >&2; exit 1; }
sock=/run/ratslotse-ml/ml.sock
unit=ratslotse-ml.service
sudoers=/etc/sudoers.d/ratslotse-ml
weiche=/etc/nginx/ratslotse
dev_container=dev
proxy_device=ratslotse-ml
vectors_dir=/var/lib/ratslotse/vectors
vectors_device=ratslotse-vectors

warte_socket() {  # SOCKET SEKUNDEN
  local _
  for _ in $(seq 1 "$2"); do
    if curl -sf -o /dev/null --unix-socket "$1" --max-time 3 "http://localhost/health"; then
      return 0
    fi
    sleep 1
  done
  return 1
}

warte_http() {  # URL SEKUNDEN
  local _
  for _ in $(seq 1 "$2"); do
    if curl -sf -o /dev/null --max-time 3 "$1"; then
      return 0
    fi
    sleep 1
  done
  return 1
}

env_setzen() {  # DATEI SCHLUESSEL WERT
  python3 - "$1" "$2" "$3" <<'PY'
import os
import sys
from pathlib import Path

path = Path(sys.argv[1])
key, val = sys.argv[2], sys.argv[3]
st = path.stat()
lines = path.read_text(encoding="utf-8").splitlines()
out = []
replaced = False
for line in lines:
    if line.startswith(f"{key}="):
        out.append(f"{key}={val}")
        replaced = True
    else:
        out.append(line)
if not replaced:
    out.append(f"{key}={val}")
tmp = path.with_name(f".{path.name}.mltmp")
tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
os.chown(tmp, st.st_uid, st.st_gid)
os.chmod(tmp, st.st_mode & 0o777)
os.replace(tmp, path)
PY
}

env_loeschen() {  # DATEI SCHLUESSEL...
  python3 - "$@" <<'PY'
import os
import sys
from pathlib import Path

path = Path(sys.argv[1])
keys = set(sys.argv[2:])
if not path.is_file():
    raise SystemExit(0)
st = path.stat()
lines = path.read_text(encoding="utf-8").splitlines()
out = [line for line in lines if not any(line.startswith(f"{k}=") for k in keys)]
tmp = path.with_name(f".{path.name}.mltmp")
tmp.write_text("\n".join(out) + ("\n" if out else ""), encoding="utf-8")
os.chown(tmp, st.st_uid, st.st_gid)
os.chmod(tmp, st.st_mode & 0o777)
os.replace(tmp, path)
PY
}

incus_dev_aktiv() {
  command -v incus >/dev/null 2>&1 && incus info "$dev_container" >/dev/null 2>&1
}

aktive_farbe() {
  [ -L "$weiche/aktiv.conf" ] || return 0
  readlink "$weiche/aktiv.conf" | sed -n 's/^upstream-\(blau\|gruen\)\.conf$/\1/p'
}

port_aus_env() {
  sed -n "s/^$2=//p" "/etc/ratslotse/$1.env" | tail -1
}

env_lesen() {  # DATEI SCHLUESSEL
  sed -n "s/^$2=//p" "$1" | tail -1
}

# Vorhandenes Token behalten, sonst ein neues erzeugen. Der Dienst erkennt den
# Aufrufer am Token, nicht am Header X-ML-Caller (council/ml_server.py).
token_sichern() {  # SCHLUESSEL
  local wert
  wert=$(env_lesen "$app/.env" "$1")
  if [ -z "$wert" ]; then
    wert=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
    env_setzen "$app/.env" "$1" "$wert"
    echo "Neues $1 in der Host-.env." >&2
  fi
  printf '%s' "$wert"
}

if [ "$modus" = "--rueckbau" ]; then
  echo "Rückbau: ratslotse-ml wird entfernt..."
  env_loeschen "$app/.env" ML_SERVICE_URL ML_SERVICE_TOKEN ML_SERVICE_TOKEN_DEV VECTOR_MMAP_DIR
  if incus_dev_aktiv; then
    incus exec "$dev_container" -- python3 -c "
import os
from pathlib import Path
p = Path('$app/.env')
if p.is_file():
    st = p.stat()
    lines = [l for l in p.read_text(encoding='utf-8').splitlines() if not l.startswith(('ML_SERVICE_URL=', 'ML_CALLER=', 'ML_SERVICE_TOKEN=', 'VECTOR_MMAP_DIR='))]
    tmp = p.with_name('.' + p.name + '.mltmp')
    tmp.write_text('\n'.join(lines) + ('\n' if lines else ''), encoding='utf-8')
    os.chown(tmp, st.st_uid, st.st_gid)
    os.chmod(tmp, st.st_mode & 0o777)
    os.replace(tmp, p)
"
    if incus config device show "$dev_container" | grep -q "^${proxy_device}:$"; then
      incus config device remove "$dev_container" "$proxy_device"
    fi
    if incus config device show "$dev_container" | grep -q "^${vectors_device}:$"; then
      incus config device remove "$dev_container" "$vectors_device"
    fi
    incus exec "$dev_container" -- rm -f /etc/tmpfiles.d/ratslotse-ml.conf
  fi
  systemctl disable --now "$unit" || true
  rm -f "/etc/systemd/system/$unit" "$sudoers"
  systemctl daemon-reload
  echo "Rückbau fertig. Aktive API-Farben bei Bedarf neu starten, damit sie ohne ML_SERVICE_URL laufen."
  exit 0
fi

if [ "$modus" != "einrichten" ] && [ "$modus" != "--neustart" ]; then
  echo "Unbekannter Modus: $modus (erwartet: --neustart oder --rueckbau)" >&2
  exit 1
fi

# --- Tokens (vor dem Start: die Unit liest die Host-.env) -----------------
# Eines für den Host (Prod-API, Cron), eines für den Dev-Container. Ohne Token
# bedient der Dienst nichts (503), die Clients rechnen dann lokal.
token_sichern ML_SERVICE_TOKEN >/dev/null
dev_token=$(token_sichern ML_SERVICE_TOKEN_DEV)

# --- Unit & Dienst ---------------------------------------------------------
sed "s#<user>#$nutzer#g" "$quelle/$unit" > "/etc/systemd/system/$unit"
systemctl daemon-reload
systemctl enable -q "$unit"
systemctl restart "$unit"

echo "Warte auf $sock/health (bis zu 90 s)..."
if ! warte_socket "$sock" 90; then
  echo "FEHLER: ratslotse-ml antwortet nicht auf $sock." >&2
  systemctl status --no-pager "$unit" >&2 || true
  exit 1
fi
if ! curl -sf --unix-socket "$sock" --max-time 3 http://localhost/health | grep -q '"auth": "token"'; then
  echo "FEHLER: ratslotse-ml läuft ohne Token (/health meldet nicht auth=token)." >&2
  exit 1
fi
echo "ratslotse-ml ist bereit."

# --- sudoers ---------------------------------------------------------------
tmp=$(mktemp)
{
  echo "# Gemeinsamer ML-Dienst (deploy/ml/README.md). Erzeugt von einrichten.sh."
  for a in start stop restart status reset-failed; do
    echo "$nutzer ALL=(root) NOPASSWD: /bin/systemctl $a ratslotse-ml"
  done
} > "$tmp"
visudo -cqf "$tmp"
install -m 440 "$tmp" "$sudoers"
rm -f "$tmp"

# --- Host-.env -------------------------------------------------------------
env_setzen "$app/.env" ML_SERVICE_URL "unix://$sock"
echo "Host .env aktualisiert (ML_SERVICE_URL=unix://$sock)."

# --- Geteilte Read-Only-Mmap-Vektordateien ---------------------------------
mkdir -p "$vectors_dir"
chown "$nutzer:$nutzer" "$vectors_dir"
chmod 0755 "$vectors_dir"
env_setzen "$app/.env" VECTOR_MMAP_DIR "$vectors_dir"
echo "Host .env aktualisiert (VECTOR_MMAP_DIR=$vectors_dir)."
if [ -f "$app/data/council.sqlite" ] && [ -x "$app/.venv/bin/python" ]; then
  echo "Erzeuge Vektor-Snapshots in $vectors_dir..."
  su - "$nutzer" -s /bin/sh -c "cd '$app' && .venv/bin/python scripts/build_vector_mmap.py"
fi

# --- Incus Dev-Container teilen --------------------------------------------
if incus_dev_aktiv; then
  echo "Richte Socket- und Vektor-Freigabe im Incus-Container '$dev_container' ein..."
  dev_uid=$(incus exec "$dev_container" -- id -u "$nutzer")
  dev_gid=$(incus exec "$dev_container" -- id -g "$nutzer")
  incus exec "$dev_container" -- sh -c \
    "printf 'd /run/ratslotse-ml 0755 root root -\n' > /etc/tmpfiles.d/ratslotse-ml.conf && systemd-tmpfiles --create /etc/tmpfiles.d/ratslotse-ml.conf"
  if incus config device show "$dev_container" | grep -q "^${proxy_device}:$"; then
    incus config device remove "$dev_container" "$proxy_device"
  fi
  incus config device add "$dev_container" "$proxy_device" proxy \
    "connect=unix:$sock" \
    "listen=unix:$sock" \
    bind=container \
    "uid=$dev_uid" \
    "gid=$dev_gid" \
    mode=0660
  if incus config device show "$dev_container" | grep -q "^${vectors_device}:$"; then
    incus config device remove "$dev_container" "$vectors_device"
  fi
  incus config device add "$dev_container" "$vectors_device" disk \
    "source=$vectors_dir" \
    "path=$vectors_dir" \
    readonly=true
  incus exec "$dev_container" -- python3 -c "
import os
from pathlib import Path
p = Path('$app/.env')
if not p.is_file():
    raise SystemExit('Dev-.env fehlt: ' + str(p))
st = p.stat()
lines = p.read_text(encoding='utf-8').splitlines()
updates = {'ML_SERVICE_URL': 'unix://$sock', 'ML_CALLER': 'dev', 'ML_SERVICE_TOKEN': '$dev_token', 'VECTOR_MMAP_DIR': '$vectors_dir'}
seen = set()
out = []
for line in lines:
    key = line.split('=', 1)[0] if '=' in line else ''
    if key in updates:
        out.append(f'{key}={updates[key]}')
        seen.add(key)
    else:
        out.append(line)
for key, val in updates.items():
    if key not in seen:
        out.append(f'{key}={val}')
tmp = p.with_name('.' + p.name + '.mltmp')
tmp.write_text('\n'.join(out) + '\n', encoding='utf-8')
os.chown(tmp, st.st_uid, st.st_gid)
os.chmod(tmp, st.st_mode & 0o777)
os.replace(tmp, p)
"
  if ! incus exec "$dev_container" -- su - "$nutzer" -s /bin/sh -c \
    "curl -sf -o /dev/null --unix-socket '$sock' --max-time 3 http://localhost/health"; then
    echo "FEHLER: Container '$dev_container' erreicht $sock nicht." >&2
    exit 1
  fi
  echo "Incus-Container '$dev_container' nutzt denselben Socket (eigenes Token, immer Priorität dev)."
fi

# --- Optionaler Neustart der aktiven API-Farben ----------------------------
if [ "$modus" = "--neustart" ]; then
  farbe=$(aktive_farbe)
  if [ -n "$farbe" ]; then
    api_port=$(port_aus_env "$farbe" API_PORT)
    echo "Starte Prod-API (nwz-web-api@$farbe) neu..."
    systemctl restart "nwz-web-api@$farbe"
    if ! warte_http "http://127.0.0.1:$api_port/api/health" 120; then
      echo "FEHLER: Prod-API nwz-web-api@$farbe antwortet nicht." >&2
      exit 1
    fi
    echo "Prod-API ($farbe) ist wieder gesund."
  fi
  if incus_dev_aktiv; then
    dev_farbe=$(incus exec "$dev_container" -- sh -c \
      "[ -L $weiche/aktiv.conf ] && readlink $weiche/aktiv.conf | sed -n 's/^upstream-\(blau\|gruen\)\.conf$/\1/p' || true")
    if [ -n "$dev_farbe" ]; then
      dev_api_port=$(incus exec "$dev_container" -- sh -c "sed -n 's/^API_PORT=//p' /etc/ratslotse/$dev_farbe.env | tail -1")
      echo "Starte Dev-API (nwz-web-api@$dev_farbe) neu..."
      incus exec "$dev_container" -- systemctl restart "nwz-web-api@$dev_farbe"
      if ! incus exec "$dev_container" -- sh -c "for _ in \$(seq 1 120); do curl -sf -o /dev/null --max-time 3 http://127.0.0.1:$dev_api_port/api/health && exit 0; sleep 1; done; exit 1"; then
        echo "FEHLER: Dev-API nwz-web-api@$dev_farbe antwortet nicht." >&2
        exit 1
      fi
      echo "Dev-API ($dev_farbe) ist wieder gesund."
    fi
  fi
fi

if [ "$modus" != "--neustart" ]; then
  echo "Hinweis: Laufende API-Prozesse kennen ein neues Token erst nach einem Neustart (--neustart); bis dahin rechnen sie lokal."
fi
echo "Fertig."
