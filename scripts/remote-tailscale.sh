#!/usr/bin/env bash
# Remote access over Tailscale (WireGuard). No router ports. Only the chat site (3000) is allowed
# through the tunnel. Tailscale is told to add NO firewall rules of its own (netfilter-mode=off),
# so ufw stays the one place that decides what comes in. No Tailscale SSH, no subnet routes,
# no exit node, no DNS takeover.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
. /etc/os-release
curl -fsSL https://pkgs.tailscale.com/stable/ubuntu/$VERSION_CODENAME.noarmor.gpg -o /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL https://pkgs.tailscale.com/stable/ubuntu/$VERSION_CODENAME.tailscale-keyring.list -o /etc/apt/sources.list.d/tailscale.list
apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -y -q tailscale
systemctl enable --now tailscaled
ufw allow in on tailscale0 to any port 3000 proto tcp comment 'Open WebUI over Tailscale'
ufw allow in on tailscale0 to any port 443 proto tcp comment 'Open WebUI HTTPS via tailscale serve'
# HTTPS (needed for the phone microphone): tailscale serve --bg --https=443 http://127.0.0.1:3000
# login: prints a URL to open on the phone (run in the background; it waits for approval)
tailscale up --hostname=llm-lab --netfilter-mode=off --ssh=false --accept-routes=false --accept-dns=false \
  --advertise-routes= --advertise-exit-node=false --shields-up=false --timeout=0 >/var/log/tailscale-up.log 2>&1 &
