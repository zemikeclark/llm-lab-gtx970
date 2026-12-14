#!/usr/bin/env bash
# Phase 9: serve the models and the chat site. See docs/security.md for the design.
#  A. llama-server (patched CUDA build) as a hardened systemd service: router mode with the presets
#     in config/models.ini, one model at a time, 127.0.0.1:8080 only, API key, user "llama".
#  B. Open WebUI in Docker with host networking on port 3000, so ufw's LAN-only rule really applies.
#  C. ufw: allow 3000/tcp from the home network only.
# Secrets are generated here and kept in /etc/llm-lab (never in the repo).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
REPO=$(cd "$(dirname "$0")/.." && pwd)
SRC=/home/mike/src/llama.cpp-maxwell/build-cuda-maxwell/bin
LAN=192.168.1.0/24

# ---- A. llama-server --------------------------------------------------------------------------
id llama >/dev/null 2>&1 || useradd --system --home-dir /var/lib/llama --shell /usr/sbin/nologin llama
usermod -aG llama mike            # lets Mike's tools (and the pixel office) read the API key
install -d -m 755 /opt/llama.cpp-maxwell
cp -a "$SRC"/llama-server "$SRC"/lib*.so* /opt/llama.cpp-maxwell/
install -d -m 750 -o root -g llama /etc/llm-lab
install -m 644 "$REPO/config/models.ini" /etc/llm-lab/models.ini
[ -s /etc/llm-lab/api-key ] || { umask 027; head -c 32 /dev/urandom | base64 | tr -d '/+=' > /etc/llm-lab/api-key; }
chown root:llama /etc/llm-lab/api-key; chmod 640 /etc/llm-lab/api-key

cat > /etc/systemd/system/llama-server.service <<'UNIT'
[Unit]
Description=llama-server router (llm-lab, patched CUDA build), 127.0.0.1:8080
After=network.target llm-tuning.service

[Service]
User=llama
Group=llama
Environment=LD_LIBRARY_PATH=/opt/llama.cpp-maxwell
Environment=HOME=/var/lib/llama
Environment=LLAMA_CACHE=/var/lib/llama/cache
StateDirectory=llama
ExecStart=/opt/llama.cpp-maxwell/llama-server --models-preset /etc/llm-lab/models.ini --models-max 1 \
  --host 127.0.0.1 --port 8080 --api-key-file /etc/llm-lab/api-key --no-webui --metrics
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
ReadOnlyPaths=/srv/models
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now llama-server.service

# ---- B. Docker + Open WebUI -------------------------------------------------------------------
command -v docker >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q docker.io
systemctl enable --now docker
if [ ! -s /etc/llm-lab/openwebui.env ]; then
  umask 077
  cat > /etc/llm-lab/openwebui.env <<ENV
PORT=3000
OPENAI_API_BASE_URL=http://127.0.0.1:8080/v1
OPENAI_API_KEY=$(cat /etc/llm-lab/api-key)
ENABLE_OLLAMA_API=false
WEBUI_AUTH=true
ENABLE_SIGNUP=true
DEFAULT_USER_ROLE=pending
WEBUI_SECRET_KEY=$(head -c 32 /dev/urandom | base64 | tr -d '/+=')
ENABLE_COMMUNITY_SHARING=false
ANONYMIZED_TELEMETRY=false
DO_NOT_TRACK=true
SCARF_NO_ANALYTICS=true
WEBUI_NAME=llm-lab
ENV
fi
chmod 600 /etc/llm-lab/openwebui.env
docker pull ghcr.io/open-webui/open-webui:main
docker rm -f open-webui >/dev/null 2>&1 || true
docker run -d --name open-webui --network host --restart unless-stopped \
  -v open-webui:/app/backend/data --env-file /etc/llm-lab/openwebui.env ghcr.io/open-webui/open-webui:main

# ---- C. firewall: 3000 from the home network only ---------------------------------------------
ufw allow from $LAN to any port 3000 proto tcp comment 'Open WebUI from LAN'
ufw status numbered
