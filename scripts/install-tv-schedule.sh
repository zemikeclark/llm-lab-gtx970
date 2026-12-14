#!/bin/bash
# TV on 8 am - 8 pm Eastern (llm-tv on/off), correct state after boot.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
install -o root -g root -m 755 "$(dirname "$0")/llm-tv" /usr/local/sbin/llm-tv
for m in on off; do
cat > /etc/systemd/system/llm-tv-$m.service <<X
[Unit]
Description=TV $m (pixel office)
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/llm-tv $m
X
done
cat > /etc/systemd/system/llm-tv-on.timer <<'X'
[Unit]
Description=TV on at 8 am Eastern
[Timer]
OnCalendar=*-*-* 08:00 America/New_York
[Install]
WantedBy=timers.target
X
cat > /etc/systemd/system/llm-tv-off.timer <<'X'
[Unit]
Description=TV off at 8 pm Eastern
[Timer]
OnCalendar=*-*-* 20:00 America/New_York
[Install]
WantedBy=timers.target
X
cat > /etc/systemd/system/llm-tv-boot.service <<'X'
[Unit]
Description=TV on or off at boot, by the clock
After=llm-dashboard.service
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/llm-tv auto
[Install]
WantedBy=multi-user.target
X
systemctl daemon-reload
systemctl enable --now llm-tv-on.timer llm-tv-off.timer
systemctl enable llm-tv-boot.service
