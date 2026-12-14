# Phase 1H: security hardening (2026-12-14)

**Gate: passed.** lynis hardening index recorded (60 -> 68, warnings 1 -> 0), `ss` shows only the expected listeners
(the night watch's baseline: 22, 3000, 443 on Tailscale, everything else on 127.0.0.1), and connections from the PC
to other home devices fail.

| Control | How | Proof |
|---|---|---|
| SSH keys only | Mike's Ed25519 key from Termius on his iPhone; `10-llm-lab.conf`: `PasswordAuthentication no`, `AuthenticationMethods publickey`, `PermitRootLogin no`, `X11Forwarding no`, `MaxAuthTries 3` (read before cloud-init's `PasswordAuthentication yes`: first value wins) | two logins "Accepted publickey ... SHA256:vOb2Io..."; a password attempt: `Permission denied (publickey)`. Mike's password tested with `su` first, so sudo stays usable |
| fail2ban | sshd jail, systemd backend, 5 tries / 10 min -> 1 h ban | active |
| LAN guard | `llm-lan-guard`: own nftables table, physical interfaces only; drops NEW connections to 10/8, 172.16/12, 192.168/16, 100.64/10, 169.254/16, multicast, and over IPv6 to fc00::/7, fe80::/10, ff00::/8 and the home prefixes (read at run time, not stored). Allowed: DNS/DHCP to the router, NDP, Tailscale's port 41641. Replies to incoming connections still work. Boot + hourly refresh. Installed behind a 3-minute automatic rollback | router port 80/443, a random LAN host, 10.0.0.1 and the router over IPv6: all blocked inside the PC (counters rose); DNS, HTTPS v4+v6, Docker tools, Tailscale direct path to the phone: all fine |
| Security updates | unattended-upgrades on; NVIDIA, CUDA and kernel packages blacklisted (and apt-held); no automatic reboot; 15 pending security updates installed | `apt list --upgradable`: 0 security left |
| Kernel | dccp/sctp/rds/tipc disabled; sysctls: kptr_restrict 2, dmesg_restrict, no ICMP redirects or source routing, syncookies, unprivileged BPF off. `ip_forward` stays 1 (Docker) | `sysctl` read back |
| Sudo | the temporary NOPASSWD rule is gone. `sudo llm-lab-sudo-window N` (Mike's password, real terminal required, max 240 min) adds a rule that a timer removes; a boot service removes it too | `sudo -n true`: "interactive authentication is required" |
| Audit | sudo-rs (Ubuntu 26.04) logs every sudo command to the journal; the night watch's morning report lists them. Session replay (`log_output`) is not supported by sudo-rs | - |
| Claude Code limits | root-owned `/etc/claude-code/managed-settings.json`: ask before every sudo; deny opening the window, root shells, sudoers/limits edits, network scanners, ssh/scp | installed; NOT yet in effect for the session that installed it (read at session start). Verify in the next session |

**Found along the way.**
- Tailscale was asking the router to open a port (UPnP on 1900/45687, NAT-PMP/PCP on 5351). The LAN guard blocks it; Tailscale still makes direct connections.
- Mistake: purging leftover package configs ran `grub-pc`'s removal script, which deleted `/etc/default/grub` (owned by grub-efi-amd64). The boot menu was untouched. Restored from the Task R backup plus the 3 documented changes, and proven: `grub-mkconfig` output is identical to the live `/boot/grub/grub.cfg` (213 lines). The purge step is gone, a copy is in `config/etc-default-grub`, and the night watch now tracks the file.

**Open.** Mike tests the window once from Termius; verify the managed settings in a new session (`ssh -V` must be refused).
Not done (by choice): GRUB password, USB storage off, separate /var and /home, auditd. Reasons: a home machine
with no untrusted physical access, and the night watch already covers file changes and sudo.
