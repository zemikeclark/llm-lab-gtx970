#!/bin/bash
# Night watch: health + security checks every 15 min, morning report at 6:40 am ET.
# Runs as root (it reads firewall rules and root-only files), so it runs from a ROOT-OWNED copy in /opt,
# never from the repo (a script mike can edit must not run as root).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
install -d -o root -g root -m 755 /opt/llm-watch
install -o root -g root -m 755 "$(dirname "$0")/../watch/watch.py" /opt/llm-watch/watch.py
install -d -o root -g mike -m 750 /var/lib/llm-lab/watch
common='ProtectSystem=strict
ReadWritePaths=/var/lib/llm-lab/watch /var/lib/llm-lab/office/status -/run/ufw.lock
ProtectHome=read-only
PrivateTmp=yes
NoNewPrivileges=yes
IPAddressDeny=any
IPAddressAllow=localhost
Nice=10'
cat > /etc/systemd/system/llm-watch.service <<UNIT
[Unit]
Description=llm-lab night watch (health + security checks)
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I /opt/llm-watch/watch.py
$common
UNIT
cat > /etc/systemd/system/llm-watch.timer <<UNIT
[Unit]
Description=llm-lab night watch every 15 minutes
[Timer]
OnBootSec=3min
OnCalendar=*:0/15
Persistent=true
[Install]
WantedBy=timers.target
UNIT
cat > /etc/systemd/system/llm-watch-report.service <<UNIT
[Unit]
Description=llm-lab night watch morning report
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I /opt/llm-watch/watch.py --report
$common
UNIT
cat > /etc/systemd/system/llm-watch-report.timer <<UNIT
[Unit]
Description=llm-lab night watch report, 6:40 am Eastern
[Timer]
OnCalendar=*-*-* 06:40 America/New_York
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now llm-watch.timer llm-watch-report.timer
/usr/bin/python3 -I /opt/llm-watch/watch.py --accept    # our own new units are expected changes
echo "installed; accept a deliberate change later with: sudo /opt/llm-watch/watch.py --accept"
