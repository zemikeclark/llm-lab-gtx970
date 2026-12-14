#!/usr/bin/env bash
# Make the Phase 7X tuning survive reboots: a oneshot systemd unit that sets the CPU governor to
# performance and turns on NVIDIA persistence mode at boot. Since 2026-12-14 also: GPU power limit 187 W (card max,
# default 170) and application clocks MEM 3505 / SM 1392, which keep CUDA work out of the P2 state (memory 3004 MHz):
# Gemma 69.4 -> 75.5 tok/s (labs/oc/results.md). A different GPU needs other values: the two lines are skipped if refused. Undo: systemctl disable --now llm-tuning
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
cat > /etc/systemd/system/llm-tuning.service <<'EOF'
[Unit]
Description=llm-lab tuning: CPU governor performance, NVIDIA persistence mode, GPU power limit + full memory clock
After=multi-user.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo performance > "$g"; done'
ExecStart=/usr/bin/nvidia-smi -pm 1
ExecStart=-/usr/bin/nvidia-smi -pl 187
ExecStart=-/usr/bin/nvidia-smi -ac 3505,1392

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now llm-tuning.service
systemctl is-active llm-tuning.service
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
nvidia-smi --query-gpu=persistence_mode,power.limit,clocks.applications.memory,clocks.applications.graphics --format=csv,noheader
