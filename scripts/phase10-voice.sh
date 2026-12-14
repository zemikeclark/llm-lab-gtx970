#!/usr/bin/env bash
# Voice for the chat site: speech-to-text (whisper.cpp, CPU, 127.0.0.1:8082) and text-to-speech
# (Piper behind voice/tts_server.py, CPU, 127.0.0.1:8083). Both run as user llama, sandboxed like llama-server.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
REPO=$(cd "$(dirname "$0")/.." && pwd)
install -d -m 755 /opt/whisper.cpp /opt/llm-voice
install -m 755 /home/mike/src/whisper.cpp/build/bin/whisper-server /opt/whisper.cpp/
install -m 644 "$REPO/voice/tts_server.py" /opt/llm-voice/
unit() {  # name description exec
cat > /etc/systemd/system/$1.service <<UNIT
[Unit]
Description=$2
After=network.target
[Service]
User=llama
Group=llama
ExecStart=$3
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
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
[Install]
WantedBy=multi-user.target
UNIT
}
unit llm-stt "Speech to text (whisper.cpp small.en, CPU), 127.0.0.1:8082" \
  "/opt/whisper.cpp/whisper-server -m /srv/models/ggml-small.en-q5_1.bin --host 127.0.0.1 --port 8082 -t 4 --convert --tmp-dir /tmp --inference-path /v1/audio/transcriptions"
unit llm-tts "Text to speech (Piper, CPU), 127.0.0.1:8083" "/opt/piper-venv/bin/python -W ignore /opt/llm-voice/tts_server.py 8083"
systemctl daemon-reload; systemctl enable --now llm-stt llm-tts; systemctl restart llm-stt llm-tts
