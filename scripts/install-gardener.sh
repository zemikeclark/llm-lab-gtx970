#!/bin/bash
# Knowledge gardener: nightly brain rebuild (if notes changed) + CLAUDE.md drift check, 1:40 am Eastern.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
install -d -o root -g root -m 755 /opt/llm-gardener
install -o root -g root -m 755 "$(dirname "$0")/../gardener/garden.py" /opt/llm-gardener/garden.py
install -d -o mike -g llama -m 750 /var/lib/llm-lab/gardener
cat > /etc/systemd/system/llm-gardener.service <<UNIT
[Unit]
Description=llm-lab knowledge gardener (brain rebuild + drift check)
After=llama-embed.service
[Service]
Type=oneshot
User=mike
Group=llama
ExecStart=/usr/bin/python3 -I /opt/llm-gardener/garden.py
TimeoutStartSec=1h
ProtectSystem=strict
ReadWritePaths=/var/lib/llm-lab/gardener /var/lib/llm-lab/brain
ProtectHome=read-only
PrivateTmp=yes
NoNewPrivileges=yes
IPAddressDeny=any
IPAddressAllow=localhost
Nice=10
UNIT
cat > /etc/systemd/system/llm-gardener.timer <<UNIT
[Unit]
Description=knowledge gardener, 1:40 am Eastern
[Timer]
OnCalendar=*-*-* 01:40 America/New_York
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now llm-gardener.timer
