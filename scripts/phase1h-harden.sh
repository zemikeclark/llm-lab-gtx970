#!/bin/bash
# Phase 1H, part 1: hardening that cannot lock anyone out. (Part 2, SSH keys only + sudo, needs Mike.)
#  A. security updates: never touch the NVIDIA driver, CUDA or the kernel (they are also apt-held); no auto reboot
#  B. fail2ban (SSH) and lynis (audit)
#  C. sshd: no root login, no X11 forwarding, 3 tries per connection (passwords stay on until Mike's key works)
#  D. LAN guard: the PC cannot START connections to other devices on the home network (IPv4 and IPv6),
#     except DNS/DHCP to the router and Tailscale's direct path. Replies to the phone etc. still work.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }

# A
cat > /etc/apt/apt.conf.d/52llm-lab-unattended <<'X'
Unattended-Upgrade::Package-Blacklist { "nvidia-"; "libnvidia-"; "linux-"; "cuda-"; "libcuda"; };
Unattended-Upgrade::Automatic-Reboot "false";
X

# B
DEBIAN_FRONTEND=noninteractive apt-get install -y -q fail2ban lynis >/dev/null
cat > /etc/fail2ban/jail.d/llm-lab.local <<'X'
[sshd]
enabled  = true
backend  = systemd
maxretry = 5
findtime = 10m
bantime  = 1h
X
systemctl enable --now fail2ban >/dev/null 2>&1; systemctl restart fail2ban

# C
cat > /etc/ssh/sshd_config.d/10-llm-lab.conf <<'X'
# llm-lab Phase 1H (read before 50-cloud-init.conf: the first value wins)
PermitRootLogin no
X11Forwarding no
MaxAuthTries 3
LoginGraceTime 30
X
sshd -t

# D
install -o root -g root -m 755 "$(dirname "$0")/llm-lan-guard" /usr/local/sbin/llm-lan-guard
cat > /etc/systemd/system/llm-lan-guard.service <<'X'
[Unit]
Description=llm-lab LAN guard (no new connections from this PC to other home devices)
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/llm-lan-guard
[Install]
WantedBy=multi-user.target
X
cat > /etc/systemd/system/llm-lan-guard.timer <<'X'
[Unit]
Description=refresh the LAN guard hourly (the router's IPv6 prefix can change)
[Timer]
OnBootSec=2min
OnUnitActiveSec=1h
[Install]
WantedBy=timers.target
X
systemctl daemon-reload
systemctl enable --now llm-lan-guard.service llm-lan-guard.timer
echo "part 1 done"

# E (added after the first lynis run): unused network protocols off, kernel network/info hardening.
# IP forwarding stays ON (Docker needs it).
cat > /etc/modprobe.d/llm-lab-blacklist.conf <<'X'
install dccp /bin/false
install sctp /bin/false
install rds /bin/false
install tipc /bin/false
X
cat > /etc/sysctl.d/60-llm-lab-hardening.conf <<'X'
kernel.kptr_restrict = 2
kernel.dmesg_restrict = 1
kernel.unprivileged_bpf_disabled = 1
net.core.bpf_jit_harden = 2
fs.protected_fifos = 2
fs.protected_regular = 2
fs.suid_dumpable = 0
net.ipv4.tcp_syncookies = 1
net.ipv4.conf.all.accept_redirects = 0
net.ipv4.conf.default.accept_redirects = 0
net.ipv4.conf.all.send_redirects = 0
net.ipv4.conf.default.send_redirects = 0
net.ipv4.conf.all.accept_source_route = 0
net.ipv4.conf.all.log_martians = 1
net.ipv6.conf.all.accept_redirects = 0
net.ipv6.conf.default.accept_redirects = 0
net.ipv6.conf.all.accept_source_route = 0
X
sysctl -q --system
# NOTE: no "purge removed packages" here. On 2026-12-14 purging the leftover grub-pc ran its removal script, which
# deleted /etc/default/grub (owned by grub-efi-amd64). It was restored from config/etc-default-grub and verified.
echo "part 1E done"
