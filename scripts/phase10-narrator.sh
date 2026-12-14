#!/usr/bin/env bash
# The intern as the office narrator: Qwen2.5-0.5B + LoRA adapters on the CPU (CUDA hidden), 127.0.0.1:8086.
# Both adapters load; a request picks one with "lora": [{"id": 0|1, "scale": ...}] (0 = v1, 1 = v2). Default: v2 on.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
cat > /etc/systemd/system/llm-narrator.service <<'UNIT'
[Unit]
Description=Office intern narrator (Qwen2.5-0.5B + LoRA, CPU), 127.0.0.1:8086
After=network.target
[Service]
User=llama
Group=llama
Environment=LD_LIBRARY_PATH=/opt/llama.cpp-maxwell
Environment=CUDA_VISIBLE_DEVICES=
ExecStart=/opt/llama.cpp-maxwell/llama-server -m /srv/models/Qwen2.5-0.5B-Instruct-Q8_0.gguf \
  --lora-scaled /srv/models/office-intern-lora-f16.gguf:0,/srv/models/office-intern-v2-lora-f16.gguf:1 \
  -c 4096 -np 1 -t 2 --host 127.0.0.1 --port 8086 --api-key-file /etc/llm-lab/api-key --no-webui
Restart=on-failure
RestartSec=5
Nice=10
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
systemctl daemon-reload; systemctl enable --now llm-narrator; systemctl restart llm-narrator
