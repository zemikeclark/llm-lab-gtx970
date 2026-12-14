#!/usr/bin/env bash
# Phase 7X tuning for benchmarks (plan: CPU and RAM tuning). Lasts until reboot.
# CPU at full clock (MoE decode follows RAM and CPU speed), GPU driver kept loaded (persistence).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo performance > "$g"; done
nvidia-smi -pm 1 >/dev/null
echo "governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor)"
echo "swappiness: $(cat /proc/sys/vm/swappiness)"
nvidia-smi --query-gpu=persistence_mode --format=csv,noheader
