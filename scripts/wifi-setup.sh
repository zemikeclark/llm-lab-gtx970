#!/usr/bin/env bash
# Task W step 4: join Wi-Fi with netplan (networkd + wpa_supplicant).
# Run at the PC: sudo scripts/wifi-setup.sh   It asks for the password; nothing is echoed or logged.
# Ethernet stays the main link: Wi-Fi gets route metric 600 (eno1 uses 100).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
SSID="YOUR_WIFI_NAME"   # your network name
F=/etc/netplan/60-wifi.yaml

read -r -s -p "Wi-Fi password for \"$SSID\": " PW; echo
[ ${#PW} -ge 8 ] && [ ${#PW} -le 63 ] || { echo "WPA passwords are 8 to 63 characters"; exit 1; }
esc=${PW//\\/\\\\}; esc=${esc//\"/\\\"}   # YAML double-quoted string

umask 077
cat > "$F" <<YAML
network:
  version: 2
  wifis:
    wlp4s0:
      dhcp4: true
      dhcp6: true
      dhcp4-overrides: {route-metric: 600}
      dhcp6-overrides: {route-metric: 600}
      access-points:
        "$SSID":
          password: "$esc"
YAML
unset PW esc
chmod 600 "$F"
netplan generate
netplan apply
echo "Waiting for Wi-Fi..."
for i in $(seq 20); do
  ip -4 -br addr show wlp4s0 | grep -q ' [0-9]' && break; sleep 1
done
ip -br addr show wlp4s0
/usr/sbin/iw dev wlp4s0 link | grep -E 'SSID|signal|bitrate' || echo "Not connected yet: check the password and run again."
