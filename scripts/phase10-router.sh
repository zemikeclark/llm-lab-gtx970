#!/usr/bin/env bash
# The "auto" model: router/router.py as a sandboxed service on 127.0.0.1:8087 (user llama).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
REPO=$(cd "$(dirname "$0")/.." && pwd)
install -d -m 755 /opt/llm-router; install -m 644 "$REPO/router/router.py" /opt/llm-router/
cat > /etc/systemd/system/llm-router.service <<'UNIT'
[Unit]
Description=auto model router for Open WebUI, 127.0.0.1:8087
After=network.target llama-server.service llama-embed.service
[Service]
User=llama
Group=llama
ExecStart=/usr/bin/python3 -I -u /opt/llm-router/router.py
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload; systemctl enable --now llm-router; systemctl restart llm-router
