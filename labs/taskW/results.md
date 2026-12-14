# Task W: Wi-Fi (2026-12-13)

Card: Broadcom BCM43142 (`wl`, MOK-signed DKMS, Secure Boot on), `wlp4s0`, 2.4 GHz only. Mike ran
`scripts/wifi-setup.sh` at the PC and typed the password there (it never went into chat or the
repo).

**Measurements** (TCP to 1.1.1.1 rather than ping, because upstream ICMP was rate-limited and gave
0-100% "loss" on Ethernet too):

| | Wi-Fi | Ethernet |
|---|---|---|
| Signal | -35 dBm | - |
| Download (Cloudflare 50 MB) | 5.2 MB/s (~41 Mbit/s) | 82.7 MB/s (~660 Mbit/s) |
| TCP connect, 20 tries | 20/20, 10.2 ms avg | 20/20, 6.7 ms avg |

**Route priority bug.** After `netplan apply` on a running system, networkd ignored netplan's
`10-netplan-*.network` files, which are mode 600 and owned by root. It used
`zzzz-dracut-default.network` instead, so both links got metric 1024. Fix:
`/etc/systemd/network/20-llmlab-wlp4s0.network` (644, no secrets) with RouteMetric 2048. After a
clean boot, networkd does read the netplan files: Wi-Fi metric 600, Ethernet 100. The 20- file is a
fallback.

**Tests.**
- Unplugging Ethernet live: traffic moved to Wi-Fi, and the Remote Control chat continued.
- Cold boot with Ethernet unplugged: Wi-Fi up at boot, SSH listening (ufw: LAN only), `claude-rc`
  user service active, internet OK.
- Re-plug test skipped by Mike. The PC runs on Wi-Fi for now. Ethernet (metric 100) should take
  over when plugged in.

**Gate: passed** (link and loss measured and logged, survives reboot on Wi-Fi).
