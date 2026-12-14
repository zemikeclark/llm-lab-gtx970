# The lab's always-on agents

Five small jobs that run on their own (systemd timers). Ground rules for all of them:
- **Report, don't change.** The only automatic actions: the night watch restarts a stopped lab service (max once an hour each), and the flywheel swaps in a better intern adapter (old one kept as `.prev`). Everything else is a report.
- **Sandboxed.** Each runs from a root-owned copy in `/opt` (a script mike can edit never runs as root), with `ProtectSystem=strict`, only its own folders writable, and no access to the home network (the ones that need the internet block every private range; the rest can only reach localhost).
- **Never next to a chat.** Jobs that need the GPU skip their run if someone is chatting; heavy work is at night.
- **Every action is logged.** The morning report (6:40 am) lists warnings, actions, every sudo command, and each agent's latest result.

| Agent | When (Eastern) | Runs as | What it does | Output |
|---|---|---|---|---|
| Night watch `llm-watch` | every 15 min | root, sandboxed, localhost only | services, ports, containers, disk, swap, temps; failed SSH logins, firewall state, new listening ports, changed config/key files, new Tailscale devices, sudo audit; restarts a stopped lab service | `/var/lib/llm-lab/watch/`, TV camera LED |
| Morning report `llm-watch-report` | 6:40 am | root, sandboxed | 24-hour summary of everything above + the other agents | `/var/lib/llm-lab/watch/reports/DATE.md` |
| Model scout `llm-scout-bench` / `llm-scout-scout` | 3:10 am daily / Sun 2:10 am | mike, no LAN | nightly Gemma speed vs 7-day median (> 10% slower = flag); weekly: new llama.cpp release? new GGUF chat models from trusted publishers that fit (GPU, or MoE in RAM); tests the most popular GPU fit (sha256-checked download, speed, GSM8K-20 vs Gemma) | `/var/lib/llm-lab/scout/` |
| Knowledge gardener `llm-gardener` | 1:40 am | mike, localhost only | rebuilds the lab brain if notes changed (atomic swap); checks every path, service and port named in CLAUDE.md and docs/security.md against the machine | `/var/lib/llm-lab/gardener/latest.md` |
| Morning card `llm-morning` | 6:15 am | mike, no LAN | TV lines 6:30-10:30 am: riddle (Gemma writes, the 35B checks; answer from 9 am), this day in history (Wikipedia, tragedies filtered by keywords AND a model check), weather (if `city.txt` exists), Mondays: this week in the lab + a family note | `/var/lib/llm-lab/office/morning/`, `/var/lib/llm-lab/morning/weekly-*.md` |
| Set designer `llm-designer` | 11:40 pm | mike, localhost only | the 35B invents one new pixel-office location (or remakes one of its own) by filling a form where every field is a menu choice (JSON schema -> grammar); code rejects copies (70 % same choices) and repeats, validates, renders it off-screen, then saves; max 8 kept, oldest closes; the TV opens the next day there | `/var/lib/llm-lab/office/scenes/`, `/var/lib/llm-lab/designer/log.md` |
| Intern flywheel `llm-flywheel` | Sat 1:10 am | export as root (read-only DB), rest as mike, localhost only | thumbs-up answers from opted-in users -> retrain the intern -> gate vs the current intern on held-out prompts -> promote only if it passes | `/var/lib/llm-lab/flywheel/latest.md` |

## Checking on them
```
systemctl list-timers 'llm-*'                          # next and last runs
sudo cat /var/lib/llm-lab/watch/reports/$(date +%F).md  # this morning's report
journalctl -u llm-watch -n 20                          # last checks
sudo /opt/llm-watch/watch.py --accept                  # after a deliberate change: accept it as the new baseline
```
Opt in to the flywheel: add an Open WebUI user id or email to `/var/lib/llm-lab/flywheel/optin.txt` (starts with Mike's admin account only).
Weather on the morning card: `echo "Your City" > /var/lib/llm-lab/morning/city.txt` (stays on this PC, not in the repo).

## Proof it works (2026-12-14)
- Watch: a test listener on 0.0.0.0:9999 was flagged, then cleared; a new file in `/etc/llm-lab` was flagged; `llm-tts` was stopped and the watch restarted it. It also found a real bug: the pixel office crashed when `nvidia-smi` took longer than 5 s (now fixed).
- Watch sandbox: the first install reported "FIREWALL IS NOT ACTIVE" because `ufw` needs to write `/run/ufw.lock` even to read status; fixed, and an unreadable firewall now says so instead of looking like a change.
- Scout: first listing found Qwen4-35B-A3B (Dec 4; smallest usable quant 25.5 GB, a fit only after the 32 GB RAM upgrade) and MiniCPM5-15B-A2.5B (6.8 GB, fits now as MoE offload).
- Gardener: 33 checkable claims in CLAUDE.md and docs/security.md all match the machine. The first brain rebuild failed on the DuckPGQ property-graph step, which had always failed silently at the very end; now it is optional.
- Flywheel exporter: on a test database it kept only thumbs-up answers from the opted-in user, removed thinking blocks, and dropped tool calls, thumbs-down and other users.
