# Security: what the lab exposes, and to whom

Written before Phase 9 (2026-12-13), when the chat first becomes reachable from other devices.
The PC itself is disposable. The home network and the family on it are not.

## What is reachable, from where

| Service | Port | Reachable from | Login |
|---|---|---|---|
| SSH | 22 | home network only (ufw: 192.168.1.0/24) | keys only (Phase 1H), fail2ban |
| Open WebUI (chat site) | 3000 | home network only (ufw: 192.168.1.0/24) | Open WebUI account; sign-ups need admin approval |
| llama-server (model API) | 8080 | **this PC only** (127.0.0.1) | API key |
| Pixel office | none | the TV only | n/a, display only |

**Nothing is reachable from the internet.** The router does no port forwarding, and ufw's default is
deny for incoming. **Never forward port 3000 or 8080 on the router.** If you want the chat away from
home later, use a VPN such as Tailscale or WireGuard, not a port forward.

## Design choices, and why

- **llama-server listens on 127.0.0.1 only, with an API key.** Its API has no user accounts, so only
  Open WebUI talks to it, from the same PC. The key also stops other local programs, and request
  forgery through Open WebUI, from using it freely.
- **llama-server runs as its own locked-down user (`llama`).** It can read the models and nothing in
  /home, it can't gain privileges, and it sees the system read-only. A bug in the model server can't
  touch your files or the repo.
- **Open WebUI runs in Docker with host networking.** Docker normally adds firewall rules that skip
  ufw, a well-known Ubuntu hole. With host networking, Docker publishes no ports, so ufw's LAN-only
  rule really applies.
- **Open WebUI sign-ups need approval.** The first account becomes admin (Mike). After that, new
  accounts wait as "pending" until the admin approves them. Telemetry, community sharing and the
  Ollama connector are off.
- **No secrets in the repo.** The API key and Open WebUI's secret live in `/etc/llm-lab/`, readable
  by root and the `llama` group only.

## Known gaps (closed in Phase 1H)

- No passwordless sudo. Claude gets sudo only in a time-limited window Mike opens from his own terminal (`llm-lab-sudo-window`); the PC cannot start connections to other home devices (`llm-lan-guard`). Details: `labs/phase1h/results.md`.
- SSH still accepts passwords.
- No outbound rule yet that stops this PC from reaching other home devices. Today that rule exists
  only in Claude's instructions. Phase 1H enforces it in the firewall.
- Unattended security updates (with the NVIDIA driver and kernel held).

## Off switches

- Chat site off: `sudo docker stop open-webui`
- Model server off: `sudo systemctl stop llama-server`
- Close the port: `sudo ufw delete allow from 192.168.1.0/24 to any port 3000 proto tcp`
- Everything Claude can do: `sudo rm /etc/sudoers.d/90-claude-temp`, and stop `claude-rc`
  (`systemctl --user stop claude-rc`).

## Remote access: Tailscale (added 2026-12-13, Mike's OK)
Install: `scripts/remote-tailscale.sh`. The phone and the PC join one private Tailscale network (WireGuard,
end-to-end encrypted). The PC dials out, so the router needs no open port.
- Only `3000/tcp on tailscale0` is allowed (ufw). SSH (22) is still LAN-only and is blocked over the tunnel.
- `--netfilter-mode=off`: Tailscale adds no firewall rules of its own (checked: no ts-* chains). ufw stays the single gate.
- Off: Tailscale SSH, subnet routes (the tunnel cannot reach any other home device), exit node, DNS takeover.
- Only devices signed in to Mike's Tailscale account can reach the PC. Protect that account with 2FA.
- Off switch: `sudo tailscale down` (pauses), or `sudo tailscale logout` and remove the device in the admin console.

## Model tools (Phase 9M)
Tool servers run in containers with no privileges and a read-only filesystem, on 127.0.0.1 only, with their own
key. A firewall rule (`mcp-egress.service`) blocks them from every private network, so web fetch can read public
sites but can never reach the router or any home device. No tool can write files, run commands or send messages.
Details and the escape test: `labs/phase9m/results.md`.

## Voice and images (Phase 10)
Speech to text (8082), text to speech (8083), image server (8085) and image gateway (8084) all listen on 127.0.0.1
only and run as user llama with the same systemd sandbox as llama-server. TTS, the image server and the gateway need the API key.
whisper-server has no key option; it is reachable only from this PC. Nothing is sent outside the house: audio and
pictures are made on this PC. HTTPS for the phone microphone uses `tailscale serve` (tunnel only, ufw 443 on tailscale0).
Note: HTTPS certificates are public record, so the name llm-lab.<tailnet>.ts.net appears in certificate-transparency logs.
