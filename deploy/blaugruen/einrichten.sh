#!/bin/bash
# Richtet Blau/Grün auf einer Ratslotse-VM ein (deploy/blaugruen/README.md).
#
#   sudo bash deploy/blaugruen/einrichten.sh /home/NUTZER/app
#   sudo bash deploy/blaugruen/einrichten.sh /home/NUTZER/app --rueckbau
#
# Als root und wiederholbar: Ein zweiter Lauf bringt Konfiguration, Units und
# sudoers auf den Stand dieses Verzeichnisses und lädt nginx neu. Er stellt
# nichts um. Das Skript liest nur Dateien neben sich, es darf also auch aus
# einer Kopie laufen. Das ist nötig, solange ~/app noch den alten Stand trägt.
#
# Beim ERSTEN Lauf zieht es die laufenden Dienste um:
#   1. Die Farbe, auf die die Weiche zeigt (anfangs blau), startet neben den
#      alten Units, mit einer Kopie des aktuellen Builds (.next → .next-blau).
#   2. Antwortet sie, werden die alten Units gestoppt und nginx übernimmt
#      :3000 und 127.0.0.1:8000. Dazwischen liegt rund eine Sekunde ohne
#      Dienst, danach nie wieder.
#   3. Die alten Units werden maskiert (Datei nach /etc/ratslotse/alt/). Ein
#      Deploy-Befehl von früher (`systemctl restart nwz-web-api`) scheitert
#      damit laut, statt die Ports der Weiche zu belegen.
# Scheitert Schritt 2, laufen die alten Units wieder wie vorher.
set -euo pipefail

quelle=$(cd "$(dirname "$0")" && pwd)
app=${1:?Aufruf: einrichten.sh APP-VERZEICHNIS [--rueckbau]}
app=${app%/}
modus=${2:-einrichten}

[ "$(id -u)" = 0 ] || { echo "Nur als root." >&2; exit 1; }
[ -f "$app/.env" ] || { echo "$app/.env fehlt. Ist das das App-Verzeichnis?" >&2; exit 1; }
nutzer=$(stat -c %U "$app")
# Die Units nennen den Pfad fest (wie deploy/nwz-web-*.service).
[ "$app" = "/home/$nutzer/app" ] || { echo "Erwartet /home/$nutzer/app, nicht $app." >&2; exit 1; }
web="$app/web/frontend"
weiche=/etc/nginx/ratslotse

warte() {  # URL SEKUNDEN
  local _
  for _ in $(seq 1 "$2"); do
    if curl -sf -o /dev/null --max-time 3 "$1"; then return 0; fi
    sleep 1
  done
  return 1
}
port() { sed -n "s/^$2=//p" "/etc/ratslotse/$1.env" | tail -1; }
aktive_farbe() { readlink "$weiche/aktiv.conf" | sed -n 's/^upstream-\(blau\|gruen\)\.conf$/\1/p'; }

if [ "$modus" = "--rueckbau" ]; then
  farbe=$(aktive_farbe)
  echo "Rückbau: zurück auf nwz-web-api/nwz-web-frontend (aktiv war: ${farbe:-?})"
  systemctl unmask nwz-web-api.service nwz-web-frontend.service
  for u in nwz-web-api nwz-web-frontend; do
    if [ -f "/etc/ratslotse/alt/$u.service" ]; then
      mv "/etc/ratslotse/alt/$u.service" "/etc/systemd/system/$u.service"
    fi
  done
  systemctl daemon-reload
  # Der Build der aktiven Farbe wird wieder zu .next. Die alte Unit liest nur dieses Verzeichnis.
  if [ -n "$farbe" ] && [ -d "$web/.next-$farbe" ]; then
    rm -rf "$web/.next"
    cp -a "$web/.next-$farbe" "$web/.next"
  fi
  systemctl stop nginx
  systemctl disable -q nginx
  systemctl enable -q --now nwz-web-api.service nwz-web-frontend.service
  systemctl disable -q --now nwz-web-frontend@blau nwz-web-frontend@gruen nwz-web-api@blau nwz-web-api@gruen
  rm -f /etc/nginx/sites-enabled/ratslotse /etc/sudoers.d/ratslotse-blaugruen
  warte "http://127.0.0.1:8000/api/health" 120 && echo "API antwortet auf :8000."
  echo "Rückbau fertig. deploy-dev.yml/deploy.yml müssen wieder den alten Weg gehen."
  exit 0
fi

# --- nginx ---------------------------------------------------------------
if ! command -v nginx >/dev/null; then
  apt-get update -q
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q nginx
fi
# Brotli (README.md, "Kompression"): Ubuntu's modules for the nginx from the
# archive. Before any configuration below uses `brotli`, or `nginx -t` fails.
brotli_pakete="libnginx-mod-http-brotli-filter libnginx-mod-http-brotli-static"
# shellcheck disable=SC2086
if ! dpkg -s $brotli_pakete >/dev/null 2>&1; then
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q $brotli_pakete \
    || { apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -y -q $brotli_pakete; }
fi
# Die Beispielseite auf :80 braucht niemand.
rm -f /etc/nginx/sites-enabled/default

# --- Farben, Weiche --------------------------------------------------------
install -d -m 755 /etc/ratslotse "$weiche"
install -m 644 "$quelle/blau.env" "$quelle/gruen.env" /etc/ratslotse/
for f in blau gruen; do
  cat > "$weiche/upstream-$f.conf" <<EOF
# Erzeugt von einrichten.sh aus /etc/ratslotse/$f.env. Nicht von Hand ändern.
upstream ratslotse_web { server 127.0.0.1:$(port $f WEB_PORT); }
upstream ratslotse_api { server 127.0.0.1:$(port $f API_PORT); }
map \$host \$ratslotse_farbe { default $f; }
EOF
done
install -m 644 "$quelle/durchreichen.conf" "$weiche/durchreichen.conf"
install -m 644 "$quelle/kompression.conf" "$weiche/kompression.conf"
# The builds' static files for nginx (scripts/blaugruen.py fills it). Outside
# the home directory, which stays closed to nginx.
install -d -m 755 /srv/ratslotse
install -d -m 755 -o "$nutzer" -g "$nutzer" /srv/ratslotse/statisch
[ -L "$weiche/aktiv.conf" ] || ln -s upstream-blau.conf "$weiche/aktiv.conf"
install -m 644 "$quelle/nginx-ratslotse.conf" /etc/nginx/sites-available/ratslotse
install -m 755 "$quelle/ratslotse-umschalten" /usr/local/sbin/ratslotse-umschalten

# --- Units ---------------------------------------------------------------
for u in nwz-web-api@ nwz-web-frontend@; do
  sed "s#<user>#$nutzer#g" "$quelle/$u.service" > "/etc/systemd/system/$u.service"
done
systemctl daemon-reload

# --- sudoers: genau die Befehle, die scripts/blaugruen.py braucht ----------
tmp=$(mktemp)
{
  echo "# Blau/Grün (deploy/blaugruen/README.md). Erzeugt von einrichten.sh."
  for f in blau gruen; do
    echo "$nutzer ALL=(root) NOPASSWD: /usr/local/sbin/ratslotse-umschalten $f"
    for a in start stop restart status reset-failed; do
      for d in nwz-web-api nwz-web-frontend; do
        echo "$nutzer ALL=(root) NOPASSWD: /bin/systemctl $a $d@$f"
      done
    done
  done
} > "$tmp"
visudo -cqf "$tmp"
install -m 440 "$tmp" /etc/sudoers.d/ratslotse-blaugruen
rm -f "$tmp"

# --- Umzug (nur beim ersten Lauf) ------------------------------------------
farbe=$(aktive_farbe)
api_port=$(port "$farbe" API_PORT)
web_port=$(port "$farbe" WEB_PORT)

if ! systemctl is-active -q nwz-web-api.service && systemctl is-active -q nginx \
   && [ -e /etc/nginx/sites-enabled/ratslotse ]; then
  nginx -t -q
  systemctl reload nginx
  echo "Schon eingerichtet. Konfiguration aufgefrischt, Weiche steht auf $farbe."
  exit 0
fi

echo "Umzug: alte Units → Farbe $farbe"
if [ ! -d "$web/.next-$farbe" ]; then
  [ -d "$web/.next" ] || { echo "Kein Build in $web/.next." >&2; exit 1; }
  cp -a "$web/.next" "$web/.next-$farbe"
fi
systemctl start "nwz-web-api@$farbe" "nwz-web-frontend@$farbe"
if ! warte "http://127.0.0.1:$api_port/api/health" 180 || ! warte "http://127.0.0.1:$web_port/" 60; then
  echo "FEHLER: Farbe $farbe kam nicht hoch. Die alten Units laufen unverändert weiter." >&2
  systemctl stop "nwz-web-frontend@$farbe" "nwz-web-api@$farbe" || true
  exit 1
fi

# Ab hier wechseln die Ports den Besitzer.
ln -sfn /etc/nginx/sites-available/ratslotse /etc/nginx/sites-enabled/ratslotse
nginx -t -q
systemctl stop nwz-web-frontend.service nwz-web-api.service
systemctl enable -q nginx
if ! systemctl restart nginx || ! warte "http://127.0.0.1:8000/api/health" 15 || ! warte "http://127.0.0.1:3000/" 15; then
  echo "FEHLER: Die Weiche antwortet nicht. Die alten Units werden wieder gestartet." >&2
  systemctl stop nginx || true
  rm -f /etc/nginx/sites-enabled/ratslotse
  systemctl start nwz-web-api.service nwz-web-frontend.service
  systemctl stop "nwz-web-frontend@$farbe" "nwz-web-api@$farbe" || true
  exit 1
fi
systemctl enable -q "nwz-web-api@$farbe" "nwz-web-frontend@$farbe"

systemctl disable -q nwz-web-api.service nwz-web-frontend.service
install -d -m 755 /etc/ratslotse/alt
for u in nwz-web-api nwz-web-frontend; do
  if [ -f "/etc/systemd/system/$u.service" ] && [ ! -L "/etc/systemd/system/$u.service" ]; then
    mv "/etc/systemd/system/$u.service" "/etc/ratslotse/alt/$u.service"
  fi
done
systemctl mask -q nwz-web-api.service nwz-web-frontend.service
systemctl daemon-reload
echo "Fertig: nginx-Weiche auf :3000 und 127.0.0.1:8000, Farbe $farbe aktiv."
