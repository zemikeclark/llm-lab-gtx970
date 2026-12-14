#!/usr/bin/env bash
# Image generation for the chat site: stable-diffusion.cpp (CUDA, sm_52) serving SD-Turbo (8-bit) on 127.0.0.1:8085,
# behind voice/image_gateway.py on 127.0.0.1:8084, which first unloads a big chat model if one is in VRAM and keeps a
# thumbnail of the newest picture for the pixel office's wall painting. Both run as user llama, sandboxed.
# Weights live in RAM and visit the GPU only while a picture is being made (--offload-to-cpu), and are dropped
# after 2 idle minutes (--weight-residency-ttl 120).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
REPO=$(cd "$(dirname "$0")/.." && pwd)
install -d -m 755 /opt/sd.cpp /opt/llm-voice
install -m 755 /home/mike/src/stable-diffusion.cpp/build/bin/sd-server /opt/sd.cpp/
install -m 644 "$REPO/voice/image_gateway.py" /opt/llm-voice/
install -d -m 755 -o llama -g llama /var/lib/llm-lab/office/art
unit() {  # name description exec extra-lines
cat > /etc/systemd/system/$1.service <<UNIT
[Unit]
Description=$2
After=network.target llama-server.service
[Service]
User=llama
Group=llama
ExecStart=$3
$4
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
}
unit llm-sd "stable-diffusion.cpp server (SD-Turbo q8_0, CUDA), 127.0.0.1:8085" \
  "/opt/sd.cpp/sd-server -m /srv/models/sd_turbo-q8_0.gguf --listen-ip 127.0.0.1 --listen-port 8085 --api-key-file /etc/llm-lab/api-key --offload-to-cpu --weight-residency-ttl 120 --steps 4 --cfg-scale 1.0 --sampling-method euler_a -W 512 -H 512 --vae-tiling" \
  "Environment=HOME=/var/lib/llama"
unit llm-images "Image gateway for Open WebUI (frees VRAM, keeps the office painting), 127.0.0.1:8084" \
  "/usr/bin/python3 -I /opt/llm-voice/image_gateway.py" "ReadWritePaths=/var/lib/llm-lab/office/art"
systemctl daemon-reload; systemctl enable --now llm-sd llm-images; systemctl restart llm-sd llm-images
