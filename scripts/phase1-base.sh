#!/usr/bin/env bash
# Phase 1 base OS setup. Run: sudo bash ~/llm-lab/scripts/phase1-base.sh
# Safe to run again. Does not touch disks, the GPU driver or SSH login methods.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
U=mike
H=/home/$U
LAN=192.168.1.0/24

echo "== Packages"
apt-get update
apt-get install -y cmake gh ufw

echo "== Firewall: block inbound, except SSH from the LAN"
ufw default deny incoming
ufw default allow outgoing
ufw allow from "$LAN" to any port 22 proto tcp comment 'SSH from LAN'
ufw --force enable

echo "== Close the LXD path to root"
systemctl disable --now lxd-installer.socket
if id -nG "$U" | grep -qw lxd; then gpasswd -d "$U" lxd; fi

echo "== Swappiness"
echo 'vm.swappiness=10' > /etc/sysctl.d/90-llm-lab.conf
sysctl -p /etc/sysctl.d/90-llm-lab.conf

echo "== Remote Control at boot (starts at the next reboot)"
install -d -o "$U" -g "$U" "$H/.config" "$H/.config/systemd" \
  "$H/.config/systemd/user" "$H/.config/systemd/user/default.target.wants"
install -o "$U" -g "$U" -m 644 "$H/llm-lab/systemd/claude-rc.service" "$H/.config/systemd/user/"
ln -sfn ../claude-rc.service "$H/.config/systemd/user/default.target.wants/claude-rc.service"
loginctl enable-linger "$U"

echo "== Result"
ufw status verbose
id "$U"
echo "Phase 1 script finished. Do not reboot yet."
