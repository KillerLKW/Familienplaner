#!/bin/sh
set -eu
if [ "$(id -u)" != 0 ]; then
    printf '%s\n' 'Bitte mit sudo starten.' >&2
    exit 1
fi
source_dir=$(realpath "$1")
enable_bring=${2:-0}
for path in server.py bring_sync.py requirements-bring.txt web/index.html web/style.css web/app.js web/storage.js web/planning.js web/shopping.js web/favicon.svg web/favicon.ico web/apple-touch-icon.png web/icon-192.png web/icon-512.png web/manifest.webmanifest pi/familienplaner.service pi/bring.conf pi/https-einrichten.sh tools/setup_bring.py; do
    test -f "$source_dir/$path"
done
python3 -c 'import sys; assert sys.version_info >= (3, 8), "Python 3.8 oder neuer erforderlich"'
install -d -m 755 /opt/familienplaner /opt/familienplaner/web /opt/familienplaner/tools
if [ "$enable_bring" = 1 ]; then
    python3 -c 'import sys; assert sys.version_info >= (3, 11), "Bring! benötigt Python 3.11 oder neuer"'
    if [ ! -x /opt/familienplaner/.venv-bring/bin/python ]; then
        python3 -m venv /opt/familienplaner/.venv-bring
    fi
    /opt/familienplaner/.venv-bring/bin/python -m pip install --disable-pip-version-check -r "$source_dir/requirements-bring.txt"
    install -d -m 700 /etc/familienplaner
    if [ ! -f /etc/familienplaner/bring.json ]; then
        /opt/familienplaner/.venv-bring/bin/python "$source_dir/tools/setup_bring.py" --config /etc/familienplaner/bring.json
    fi
fi
if [ -f /var/lib/familienplaner/plan.sqlite3 ]; then
    python3 - <<'PY'
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
path = Path('/var/lib/familienplaner/plan.sqlite3')
backup = path.with_name('plan.before-update-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.sqlite3')
with closing(sqlite3.connect(path)) as src, closing(sqlite3.connect(backup)) as dst:
    src.backup(dst)
backup.chmod(0o600)
print('Datenbank vor dem Update gesichert.')
PY
fi
if systemctl is-active --quiet familienplaner.service; then
    systemctl stop familienplaner.service
fi
install -m 644 "$source_dir/server.py" "$source_dir/bring_sync.py" "$source_dir/requirements-bring.txt" /opt/familienplaner/
for name in index.html style.css app.js storage.js planning.js shopping.js favicon.svg favicon.ico apple-touch-icon.png icon-192.png icon-512.png manifest.webmanifest; do
    install -m 644 "$source_dir/web/$name" /opt/familienplaner/web/
done
install -m 644 "$source_dir/tools/setup_bring.py" /opt/familienplaner/tools/
install -m 644 "$source_dir/pi/familienplaner.service" /etc/systemd/system/familienplaner.service
if [ "$enable_bring" = 1 ]; then
    install -d -m 755 /etc/systemd/system/familienplaner.service.d
    install -m 644 "$source_dir/pi/bring.conf" /etc/systemd/system/familienplaner.service.d/bring.conf
fi
systemctl daemon-reload
systemctl enable --now familienplaner.service
systemctl is-active familienplaner.service
tr -d '\r' < "$source_dir/pi/https-einrichten.sh" > /opt/familienplaner/tools/https-einrichten.sh
chmod 644 /opt/familienplaner/tools/https-einrichten.sh
sh /opt/familienplaner/tools/https-einrichten.sh
printf '%s\n' 'Einrichtung abgeschlossen. In der App unter Einkauf den Abruf prüfen.'
