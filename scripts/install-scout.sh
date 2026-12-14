#!/bin/bash
# Model scout: nightly speed check (3:10 am ET) and weekly new-model scout (Sunday 2:10 am ET).
# Runs as mike (group llama for the API key), sandboxed: no LAN, writes only its own folders.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
install -d -o root -g root -m 755 /opt/llm-scout
install -o root -g root -m 755 "$(dirname "$0")/../scout/scout.py" /opt/llm-scout/scout.py
install -d -o mike -g llama -m 750 /var/lib/llm-lab/scout
install -d -o mike -g mike -m 755 /srv/models/scout
[ -f /var/lib/llm-lab/scout/gsm8k-test.jsonl ] || install -o mike -g llama -m 640 /home/mike/src/gsm8k-test.jsonl /var/lib/llm-lab/scout/gsm8k-test.jsonl
for job in bench scout; do
cat > /etc/systemd/system/llm-scout-$job.service <<UNIT
[Unit]
Description=llm-lab model scout ($job)
After=llama-server.service
[Service]
Type=oneshot
User=mike
Group=llama
Environment=HOME=/var/lib/llm-lab/scout
ExecStart=/usr/bin/python3 -I /opt/llm-scout/scout.py $job
TimeoutStartSec=3h
ProtectSystem=strict
ReadWritePaths=/var/lib/llm-lab/scout /srv/models/scout
ProtectHome=yes
PrivateTmp=yes
NoNewPrivileges=yes
IPAddressDeny=10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 100.64.0.0/10 169.254.0.0/16 fd00::/8 fe80::/10
Nice=10
UNIT
done
cat > /etc/systemd/system/llm-scout-bench.timer <<UNIT
[Unit]
Description=nightly chat speed check, 3:10 am Eastern
[Timer]
OnCalendar=*-*-* 03:10 America/New_York
[Install]
WantedBy=timers.target
UNIT
cat > /etc/systemd/system/llm-scout-scout.timer <<UNIT
[Unit]
Description=weekly model scout, Sunday 2:10 am Eastern
[Timer]
OnCalendar=Sun *-*-* 02:10 America/New_York
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now llm-scout-bench.timer llm-scout-scout.timer
