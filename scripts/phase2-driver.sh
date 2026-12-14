#!/usr/bin/env bash
# Phase 2a: NVIDIA 580 (last Maxwell branch), headless, prebuilt signed modules.
# No DKMS, so it works with Secure Boot on. Needs a reboot afterwards.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
export DEBIAN_FRONTEND=noninteractive

apt-get update
apt-get install -y --no-install-recommends \
  linux-modules-nvidia-580-generic nvidia-headless-no-dkms-580 nvidia-utils-580

# Hold driver and kernel together, so they only change by hand.
# To update: apt-mark unhold <these>, apt full-upgrade, reboot, check nvidia-smi, hold again.
mapfile -t PK < <(dpkg-query -W -f='${db:Status-Abbrev} ${Package}\n' \
  '*nvidia*580*' linux-generic linux-image-generic linux-headers-generic 2>/dev/null \
  | awk '$1=="ii"{print $2}')
apt-mark hold "${PK[@]}"
