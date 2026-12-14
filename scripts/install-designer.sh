#!/bin/bash
# Nightly set designer for the pixel office: 11:40 pm Eastern (TV off), the 35B adds or remakes one location.
# Also creates /var/lib/llm-lab/office/scenes, which the dashboard reads. Re-run after changing the office code.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
R="$(cd "$(dirname "$0")/.." && pwd)"
install -d -o root -g root -m 755 /opt/llm-designer /opt/llm-designer/scripts /opt/llm-designer/office-scenes
install -o root -g root -m 755 "$R/designer/designer.py" /opt/llm-designer/designer.py
install -o root -g root -m 644 "$R/scripts/pixel-office.py" "$R/scripts/office_scenes.py" "$R/scripts/office-quips.txt" /opt/llm-designer/scripts/
install -o root -g root -m 644 "$R"/office-scenes/*.json /opt/llm-designer/office-scenes/
install -d -o mike -g llama -m 755 /var/lib/llm-lab/office/scenes
install -d -o mike -g llama -m 750 /var/lib/llm-lab/designer
cat > /etc/systemd/system/llm-designer.service <<UNIT
[Unit]
Description=llm-lab set designer (one new pixel-office location per night)
After=llama-server.service
[Service]
Type=oneshot
User=mike
Group=llama
ExecStart=/usr/bin/python3 -I /opt/llm-designer/designer.py
TimeoutStartSec=1h
ProtectSystem=strict
ReadWritePaths=/var/lib/llm-lab/office/scenes /var/lib/llm-lab/designer
ProtectHome=read-only
PrivateTmp=yes
NoNewPrivileges=yes
IPAddressDeny=any
IPAddressAllow=localhost
Nice=10
UNIT
cat > /etc/systemd/system/llm-designer.timer <<UNIT
[Unit]
Description=set designer, 11:40 pm Eastern
[Timer]
OnCalendar=*-*-* 23:40 America/New_York
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now llm-designer.timer
