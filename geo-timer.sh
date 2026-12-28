#!/bin/bash
# Install separately from the Compose upgrade. Run from a trusted root-owned deployment.
set -euo pipefail
test_only=0
if [[ ${1:-} == --test ]]; then
    test_only=1
    dir=/apps/anykey-analytics
else
    dir=$(cd "${1:-/apps/anykey-analytics}" && pwd -P)
    [[ $EUID == 0 && $dir =~ ^/[a-zA-Z0-9_./-]+$ && -f $dir/geo_update.py && -f $dir/.env && -f $dir/compose.yaml ]] || { echo 'Проверьте права root и путь установки'; exit 1; }
    command -v docker curl systemctl >/dev/null
    docker compose version >/dev/null
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
name=anykey-analytics-geo
marker='# Managed by AnyKey Analytics geo-timer.sh'
cat > "$tmp/$name.service" <<UNIT
$marker
[Unit]
Description=Refresh AnyKey Analytics DB-IP Country and ASN
Wants=network-online.target
After=network-online.target docker.service
StartLimitIntervalSec=1d
StartLimitBurst=3

[Service]
Type=oneshot
WorkingDirectory=$dir
ExecStart=/usr/bin/python3 -I $dir/geo_update.py
TimeoutStartSec=45min
Restart=on-failure
RestartSec=6h
Nice=10
PrivateTmp=yes
UNIT
cat > "$tmp/$name.timer" <<UNIT
$marker
[Unit]
Description=Monthly AnyKey Analytics GeoIP and ASN update

[Timer]
OnCalendar=*-*-05 04:15:00
RandomizedDelaySec=15min
Persistent=true

[Install]
WantedBy=timers.target
UNIT
if command -v systemd-analyze >/dev/null; then
    systemd-analyze verify "$tmp/$name.service" "$tmp/$name.timer"
fi
if ((test_only)); then cat "$tmp/$name."*; exit 0; fi
for file in "$name.service" "$name.timer"; do
    dest=/etc/systemd/system/$file
    if [[ -L $dest ]] || { [[ -e $dest ]] && ! grep -Fxq "$marker" "$dest"; }; then
        echo "Неизвестный файл $dest, установка остановлена"; exit 1
    fi
done
install -m 0644 "$tmp/$name."* /etc/systemd/system/
systemctl daemon-reload
systemctl enable "$name.timer"
systemctl restart "$name.timer"
systemctl list-timers "$name.timer"
