#!/usr/bin/env bash
# Install the read-only "office" dashboard on the TV's tty2 and switch the TV to it at boot.
# Alt+F1 = login console, Alt+F2 = dashboard. Undo: systemctl disable --now llm-dashboard; chvt 1
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
cat > /etc/systemd/system/llm-dashboard.service <<'UNIT'
[Unit]
Description=llm-lab pixel office on tty2 (read-only live status art)
After=multi-user.target llm-tuning.service
Conflicts=getty@tty2.service

[Service]
User=mike
Environment=TZ=America/New_York
ExecStartPre=+/usr/bin/chvt 2
ExecStart=/usr/bin/python3 -I -u /home/mike/llm-lab/scripts/pixel-office.py
StandardInput=tty
StandardOutput=tty
StandardError=journal
TTYPath=/dev/tty2
TTYReset=yes
TTYVHangup=yes
Restart=always
RestartSec=5
SupplementaryGroups=video
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=/var/lib/llm-lab/office/status
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now llm-dashboard.service
sleep 3; systemctl is-active llm-dashboard.service
