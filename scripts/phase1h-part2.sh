#!/bin/bash
# Phase 1H, part 2 (with Mike). Run each step only after the previous one is tested.
#   sudo scripts/phase1h-part2.sh keys-only    after Mike's key login works: SSH passwords off
#   sudo scripts/phase1h-part2.sh sudo         sudo audit log, sudo window, Claude Code limits, then REMOVE the temp sudo
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
here=$(dirname "$0")
case "${1:-}" in
keys-only)
  [ -s /home/mike/.ssh/authorized_keys ] || { echo "no key in authorized_keys: refusing (would lock out)"; exit 1; }
  grep -q '^PasswordAuthentication no' /etc/ssh/sshd_config.d/10-llm-lab.conf || \
    printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nAuthenticationMethods publickey\n' >> /etc/ssh/sshd_config.d/10-llm-lab.conf
  sshd -t && systemctl restart ssh.socket 2>/dev/null; systemctl try-restart ssh.service || true
  sshd -T | grep -E '^(passwordauthentication|authenticationmethods|permitrootlogin) ';;
sudo)
  # 1. audit: Ubuntu 26.04 ships sudo-rs, which has no session output logging (log_output/iolog_dir are rejected by
  #    visudo). Every sudo command is still logged to the journal (COMMAND=...), and the night watch's morning
  #    report lists them all.
  # 2. the window + its boot-time close
  install -o root -g root -m 755 "$here/llm-lab-sudo-window" /usr/local/sbin/llm-lab-sudo-window
  cat > /etc/systemd/system/claude-sudo-boot-close.service <<'X'
[Unit]
Description=close any llm-lab sudo window at boot
[Service]
Type=oneshot
ExecStart=/bin/rm -f /etc/sudoers.d/91-claude-window
[Install]
WantedBy=multi-user.target
X
  systemctl daemon-reload; systemctl enable claude-sudo-boot-close.service
  # 3. Claude Code limits, root-owned (Claude cannot change its own limits)
  install -d -o root -g root -m 755 /etc/claude-code
  install -o root -g root -m 644 "$here/../config/claude-code/managed-settings.json" /etc/claude-code/managed-settings.json
  # 4. the temporary passwordless sudo goes away
  rm -f /etc/sudoers.d/90-claude-temp
  visudo -cq && echo "sudoers OK; temp sudo removed";;
*) echo "usage: $0 keys-only | sudo"; exit 1;;
esac
