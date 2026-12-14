#!/usr/bin/env bash
# Phase 10 RAG: an always-on embedding server for Open WebUI's document search.
# CPU only (CUDA hidden), so it never competes with the chat model for VRAM. Same hardening and key as
# llama-server.service, 127.0.0.1:8081.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
cat > /etc/systemd/system/llama-embed.service <<'UNIT'
[Unit]
Description=llama-server embeddings (Qwen3-Embedding-0.6B, CPU), 127.0.0.1:8081
After=network.target

[Service]
User=llama
Group=llama
Environment=LD_LIBRARY_PATH=/opt/llama.cpp-maxwell
Environment=CUDA_VISIBLE_DEVICES=
ExecStart=/opt/llama.cpp-maxwell/llama-server -m /srv/models/Qwen3-Embedding-0.6B-Q8_0.gguf --embedding --pooling last \
  -c 8192 -np 4 -b 2048 -ub 2048 -t 4 --host 127.0.0.1 --port 8081 --api-key-file /etc/llm-lab/api-key --no-webui
Restart=on-failure
RestartSec=5
Nice=5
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
systemctl daemon-reload; systemctl enable --now llama-embed.service
