#!/bin/sh
# Reuse the existing, trusted Pi certificate and HTTPS virtual host.
set -eu
test "$(id -u)" = 0
site=/etc/nginx/sites-available/tasktracker-https
snippet=/etc/nginx/snippets/familienplaner.conf
test -f "$site"
test -L /etc/nginx/sites-enabled/tasktracker-https
grep -Eq '^[[:space:]]*listen 443 ssl;' "$site"
if ! grep -Fxq "    include $snippet;" "$site"; then
    test "$(grep -cE '^[[:space:]]*location / \{' "$site")" -eq 1
    if grep -Eq 'location[[:space:]].*/familienplaner' "$site"; then
        echo 'Vorhandene Familienplaner-Route muss zuerst geprüft werden.' >&2
        exit 1
    fi
fi
nginx -t
install -d -m 700 /var/backups/familienplaner
backup=$(mktemp /var/backups/familienplaner/nginx.XXXXXX)
cp -p "$site" "$backup"
previous=
if test -f "$snippet"; then
    previous=$(mktemp /var/backups/familienplaner/snippet.XXXXXX)
    cp -p "$snippet" "$previous"
fi
restore() {
    cp -p "$backup" "$site"
    if test -n "$previous"; then
        cp -p "$previous" "$snippet"
    else
        rm -f /etc/nginx/snippets/familienplaner.conf
    fi
    nginx -t && systemctl reload nginx
}
trap 'restore' EXIT
trap 'exit 1' HUP INT TERM
cat > "$snippet" <<'NGINX'
location = /familienplaner {
    return 308 /familienplaner/$is_args$args;
}
location ^~ /familienplaner/ {
    proxy_pass http://127.0.0.1:8796/;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_connect_timeout 5s;
    proxy_read_timeout 30s;
    client_max_body_size 4k;
}
NGINX
chmod 644 "$snippet"
if ! grep -Fxq "    include $snippet;" "$site"; then
    sed -i "/^[[:space:]]*location \/ {/i\    include $snippet;" "$site"
fi
nginx -t
systemctl reload nginx
trap - EXIT HUP INT TERM
printf '%s\n' 'HTTPS-Route eingerichtet. Vorhandenes Zertifikat und andere Tracker bleiben erhalten.'
