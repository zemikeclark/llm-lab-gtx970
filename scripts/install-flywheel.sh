#!/bin/bash
# Intern flywheel: Saturdays 1:10 am Eastern. Export liked answers (root, read-only), retrain + gate + maybe promote (mike).
# Opt-in: /var/lib/llm-lab/flywheel/optin.txt, one Open WebUI user id or email per line. Starts with the admin (Mike) only.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
install -d -o root -g root -m 755 /opt/llm-flywheel
for f in export_liked.py export.sh flywheel.py; do install -o root -g root -m 755 "$(dirname "$0")/../flywheel/$f" /opt/llm-flywheel/$f; done
install -d -o mike -g llama -m 750 /var/lib/llm-lab/flywheel
if [ ! -f /var/lib/llm-lab/flywheel/optin.txt ]; then
  admin=$(docker exec open-webui python3 -c "import sqlite3;print(sqlite3.connect('file:/app/backend/data/webui.db?mode=ro',uri=True).execute(\"select id from user where role='admin' order by created_at limit 1\").fetchone()[0])")
  printf '# Open WebUI users whose thumbs-up answers may train the intern (one id or email per line)\n%s\n' "$admin" > /var/lib/llm-lab/flywheel/optin.txt
  chown mike:llama /var/lib/llm-lab/flywheel/optin.txt; chmod 640 /var/lib/llm-lab/flywheel/optin.txt
fi
cat > /etc/systemd/system/llm-flywheel.service <<UNIT
[Unit]
Description=llm-lab intern flywheel (liked answers -> retrain -> gate -> promote)
After=llama-server.service docker.service
[Service]
Type=oneshot
User=mike
Group=llama
Environment=HOME=/var/lib/llm-lab/flywheel
ExecStartPre=+/opt/llm-flywheel/export.sh
ExecStart=/usr/bin/python3 -I /opt/llm-flywheel/flywheel.py
ExecStartPost=+/bin/sh -c 'if [ -f /var/lib/llm-lab/flywheel/promoted ]; then rm /var/lib/llm-lab/flywheel/promoted; systemctl try-restart llm-narrator; fi'
TimeoutStartSec=4h
ProtectSystem=strict
ReadWritePaths=/var/lib/llm-lab/flywheel /srv/models
ProtectHome=read-only
PrivateTmp=yes
IPAddressDeny=any
IPAddressAllow=localhost
Nice=15
UNIT
cat > /etc/systemd/system/llm-flywheel.timer <<UNIT
[Unit]
Description=intern flywheel, Saturday 1:10 am Eastern
[Timer]
OnCalendar=Sat *-*-* 01:10 America/New_York
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now llm-flywheel.timer
