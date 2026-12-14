#!/bin/bash
# Morning card for the office TV: 6:15 am Eastern. Optional: echo "City Name" > /var/lib/llm-lab/morning/city.txt
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
install -d -o root -g root -m 755 /opt/llm-morning
install -o root -g root -m 755 "$(dirname "$0")/../morning/morning.py" /opt/llm-morning/morning.py
install -d -o mike -g llama -m 750 /var/lib/llm-lab/morning
install -d -o mike -g llama -m 755 /var/lib/llm-lab/office/morning
cat > /etc/systemd/system/llm-morning.service <<UNIT
[Unit]
Description=llm-lab morning card (riddle, this day in history, weather, weekly digest)
After=llama-server.service
[Service]
Type=oneshot
User=mike
Group=llama
ExecStart=/usr/bin/python3 -I /opt/llm-morning/morning.py
TimeoutStartSec=30min
ProtectSystem=strict
ReadWritePaths=/var/lib/llm-lab/morning /var/lib/llm-lab/office/morning
ProtectHome=read-only
PrivateTmp=yes
NoNewPrivileges=yes
IPAddressDeny=10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 100.64.0.0/10 169.254.0.0/16 fd00::/8 fe80::/10
UNIT
cat > /etc/systemd/system/llm-morning.timer <<UNIT
[Unit]
Description=morning card, 6:15 am Eastern
[Timer]
OnCalendar=*-*-* 06:15 America/New_York
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now llm-morning.timer
