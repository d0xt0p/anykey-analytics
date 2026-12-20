#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test -f ../.env
export NPM_LOGS="$(sed -n 's/^NPM_LOGS=//p' ../.env)"
test -f "$NPM_LOGS/proxy-host-1_access.log"
test "$(id -u)" = 0
command -v docker
command -v systemctl
test -x /usr/bin/python3
/usr/bin/python3 -I collector.py --check
install -d -m 700 /var/lib/anykey-utm
printf "NPM_LOGS=%s\n" "$NPM_LOGS" >/var/lib/anykey-utm/env
install -m 755 collector.py /usr/local/bin/anykey-utm
cat >/etc/systemd/system/anykey-utm.service <<'UNIT'
[Unit]
Description=AnyKey UTM metrics from NPM
After=docker.service
[Service]
Type=oneshot
Environment=LC_ALL=C
EnvironmentFile=/var/lib/anykey-utm/env
UMask=0077
ExecStart=/usr/bin/python3 -I /usr/local/bin/anykey-utm --db /var/lib/anykey-utm/data.db --send
TimeoutStartSec=240
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths=/var/lib/anykey-utm
UNIT
cat >/etc/systemd/system/anykey-utm.timer <<'UNIT'
[Unit]
Description=AnyKey UTM every five minutes
[Timer]
OnCalendar=*:0/5
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl start anykey-utm.service || { journalctl -u anykey-utm.service -n 25 --no-pager; exit 1; }
journalctl -u anykey-utm.service -n 6 --no-pager
systemctl enable --now anykey-utm.timer
systemctl list-timers anykey-utm.timer
