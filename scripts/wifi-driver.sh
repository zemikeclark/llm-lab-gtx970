#!/usr/bin/env bash
# Task W: driver for the Broadcom BCM43142 (14e4:4365). Run with sudo.
# DKMS signs wl with a local key. With Secure Boot on, enroll that key once:
#   sudo mokutil --import /var/lib/shim-signed/mok/MOK.der
# then reboot and choose "Enroll MOK" on the blue screen.
set -euo pipefail
DEBIAN_FRONTEND=noninteractive apt-get install -y broadcom-sta-dkms iw wpasupplicant wireless-regdb
dkms status
