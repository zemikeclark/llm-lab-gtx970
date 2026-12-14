#!/usr/bin/env python3
"""llm-lab NIGHT WATCH: health + security checks every 15 minutes (llm-watch.timer).

Reports, never fixes, with ONE exception: a stopped lab service from the ALLOW list is restarted
(at most once an hour per service). Everything it sees and does goes into the log.
It never scans or contacts other devices on the LAN: it only looks at this PC.

  watch.py            run the checks (as root, from the timer)
  watch.py --accept   accept the current state as the new baseline (after a change Mike/Claude made on purpose)
  watch.py --report   write the 24-hour report (llm-watch-report.timer, every morning)
Files: /var/lib/llm-lab/watch/{baseline.json,state.json,events.jsonl,reports/}; TV light: office/status/watch.json
"""
import glob, hashlib, json, os, re, socket, subprocess, sys, time

D = "/var/lib/llm-lab/watch"; OFFICE = "/var/lib/llm-lab/office/status/watch.json"
ALLOW = ["llama-server", "llama-embed", "llm-stt", "llm-tts", "llm-sd", "llm-images", "llm-router", "llm-dashboard"]
MUST = ALLOW + ["ssh.socket", "ufw", "docker", "tailscaled", "mcp-egress", "llm-tuning"]
PORTS = {8080: "chat", 8081: "embeddings", 8082: "speech-to-text", 8083: "text-to-speech", 8084: "images", 8085: "sd",
         8087: "router", 3000: "open-webui", 8101: "tool-time", 8102: "tool-fetch", 8103: "tool-lab"}
EXPECTED_FAILED = {"systemd-networkd-wait-online.service"}   # fails at boot because the Ethernet cable is unplugged (Wi-Fi only)
CONTAINERS = ["open-webui", "mcp-time", "mcp-fetch", "mcp-lab"]
WATCHED = ["/etc/llm-lab/*", "/etc/sudoers", "/etc/sudoers.d/*", "/etc/ssh/sshd_config", "/etc/ssh/sshd_config.d/*",
           "/home/*/.ssh/authorized_keys", "/root/.ssh/authorized_keys", "/etc/passwd", "/etc/group", "/etc/shadow",
           "/etc/systemd/system/*.service", "/etc/systemd/system/*.timer", "/etc/ufw/user.rules", "/etc/ufw/user6.rules",
           "/etc/crontab", "/etc/cron.d/*", "/etc/default/grub", "/etc/sysctl.d/*", "/etc/modprobe.d/*",
           "/etc/apt/apt.conf.d/*", "/etc/apt/preferences.d/*", "/etc/fail2ban/jail.d/*", "/usr/local/sbin/*", "/etc/netplan/*", "/etc/systemd/network/*", "/etc/claude-code/*"]

def sh(*a, t=20):
    try: return subprocess.run(a, capture_output=True, text=True, timeout=t).stdout
    except Exception as e: return f"ERR {e}"

def snapshot():
    """Things that should only change when we change them on purpose."""
    files = {}
    for pat in WATCHED:
        for f in sorted(glob.glob(pat)):
            if os.path.isfile(f):
                files[f] = hashlib.sha256(open(f, "rb").read()).hexdigest()[:16]
    # random high ports (model child servers, containerd, tailscale peerapi) are grouped as '*': only new fixed ports or addresses alert
    listen = sorted({l.split()[0] + " " + re.sub(r":(\d+)$", lambda m: ":*" if int(m[1]) >= 32768 else m[0], re.sub(r"%\w+", "", l.split()[4]))
                     for l in sh("ss", "-Hltnu").splitlines() if len(l.split()) > 4})
    images = {c: sh("docker", "inspect", "-f", "{{.Image}}", c).strip()[:19] for c in CONTAINERS}
    try: peers = sorted(p.get("HostName", "?") + " " + (p.get("TailscaleIPs") or ["?"])[0]
                        for p in json.loads(sh("tailscale", "status", "--json")).get("Peer", {}).values())
    except ValueError: peers = ["tailscale status unreadable"]
    rules = sh("ufw", "status", "verbose")
    rules = rules if rules.startswith("Status:") else "UNREADABLE"
    users = sorted(l.split(":")[0] for l in open("/etc/passwd") if int(l.split(":")[2]) >= 1000 and "nologin" not in l)
    return dict(files=files, listen=listen, images=images, peers=peers, ufw=rules, login_users=users)

def diff(base, cur):
    out = []
    for k in ("listen", "peers", "login_users"):
        new, gone = set(cur[k]) - set(base[k]), set(base[k]) - set(cur[k])
        if new: out.append(f"{k}: NEW {sorted(new)}")
        if gone: out.append(f"{k}: gone {sorted(gone)}")
    for f in sorted(set(base["files"]) | set(cur["files"])):
        if base["files"].get(f) != cur["files"].get(f):
            out.append(f"file {'added' if f not in base['files'] else 'removed' if f not in cur['files'] else 'changed'}: {f}")
    for c in CONTAINERS:
        if base["images"].get(c) != cur["images"].get(c): out.append(f"container {c} image {base['images'].get(c)} -> {cur['images'].get(c)}")
    if cur["ufw"] == "UNREADABLE": out.append("firewall rules unreadable")
    elif base["ufw"] != cur["ufw"]:
        a, b = set(base["ufw"].splitlines()), set(cur["ufw"].splitlines())
        out.append(f"firewall rules changed: added {sorted(b - a)[:5]} removed {sorted(a - b)[:5]}")
    return out

def health(state):
    warn, info, acts = [], [], []
    for u in MUST:
        if u == "llm-dashboard" and os.path.exists("/run/llm-lab-tv-off"): continue     # TV is off by schedule (llm-tv)
        if sh("systemctl", "is-active", u).strip() not in ("active", "activating"):   # activating = systemd is already restarting it
            last = state.get("restarts", {}).get(u, 0)
            if u in ALLOW and time.time() - last > 3600:
                sh("systemctl", "restart", u, t=120); state.setdefault("restarts", {})[u] = time.time()
                ok = sh("systemctl", "is-active", u).strip()
                acts.append(f"restarted {u}: now {ok}")
            else:
                warn.append(f"service {u} is {sh('systemctl', 'is-active', u).strip()}")
    failed = [l.split()[0] for l in sh("systemctl", "--failed", "--plain", "--no-legend").splitlines() if l.strip()]
    failed = [u for u in failed if u not in EXPECTED_FAILED]
    if failed: warn.append(f"failed units: {failed}")
    for p, name in PORTS.items():
        s = socket.socket(); s.settimeout(2)
        try: s.connect(("127.0.0.1", p))
        except OSError: warn.append(f"port {p} ({name}) not answering")
        finally: s.close()
    for c in CONTAINERS:
        st = sh("docker", "inspect", "-f", "{{.State.Status}} {{.RestartCount}}", c).strip()
        if not st.startswith("running"): warn.append(f"container {c}: {st or 'missing'}")
    for mnt in ("/", "/srv/models"):
        v = os.statvfs(mnt); used = 1 - v.f_bavail / v.f_blocks
        (warn if used > 0.9 else info).append(f"disk {mnt} {used:.0%} used")
    m = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
    swap = (m["SwapTotal"] - m["SwapFree"]) / 2**20
    (warn if swap > 6 else info).append(f"swap {swap:.1f} GiB, RAM available {m['MemAvailable'] / 2**20:.1f} GiB")
    g = sh("nvidia-smi", "--query-gpu=temperature.gpu,memory.used", "--format=csv,noheader,nounits").strip().split(",")
    try:
        gt = int(g[0]); (warn if gt > 85 else info).append(f"GPU {gt}C, VRAM {g[1].strip()} MiB")
    except (ValueError, IndexError): warn.append("nvidia-smi unreadable")
    for h in glob.glob("/sys/class/hwmon/*"):
        if open(h + "/name").read().strip() == "coretemp":
            ct = int(open(h + "/temp1_input").read()) // 1000; (warn if ct > 90 else info).append(f"CPU {ct}C")   # Haswell: 80s under load is normal, throttles at 100
    return warn, info, acts

def security(since):
    warn, info = [], []
    j = lambda *a: sh("journalctl", "--no-pager", "-q", "-o", "cat", "--since", f"@{int(since)}", *a)
    bad = [l for l in j("-u", "ssh").splitlines() if re.search(r"Failed (password|publickey|keyboard-interactive)|Invalid user|authentication failure|Connection closed by authenticating user", l)]
    if bad: warn.append(f"{len(bad)} failed SSH login lines, e.g. {bad[-1][:120]}")
    sud = [re.sub(r"\s+", " ", l)[:160] for l in j("_COMM=sudo").splitlines() if "COMMAND=" in l]
    info += [f"sudo: {l}" for l in sud[:40]]
    if len(sud) > 40: info.append(f"sudo: ... {len(sud) - 40} more")
    blocks = len([l for l in sh("journalctl", "-k", "--no-pager", "-q", "--since", f"@{int(since)}").splitlines() if "UFW BLOCK" in l])
    if blocks: info.append(f"firewall blocked {blocks} packets")
    if "Status: active" not in sh("ufw", "status"): warn.append("FIREWALL IS NOT ACTIVE")
    up = sh("apt-get", "-s", "-o", "Debug::NoLocking=1", "upgrade", t=60)
    secu = len([l for l in up.splitlines() if l.startswith("Inst") and "security" in l])
    if secu: info.append(f"{secu} security updates waiting")
    return warn, info

def main():
    os.makedirs(D + "/reports", exist_ok=True); os.chmod(D, 0o750)
    state = json.load(open(D + "/state.json")) if os.path.exists(D + "/state.json") else {}
    cur = snapshot()
    if "--accept" in sys.argv or not os.path.exists(D + "/baseline.json"):
        json.dump(cur, open(D + "/baseline.json", "w"), indent=1)
        log({"t": time.time(), "kind": "baseline", "note": "baseline accepted", "who": os.environ.get("SUDO_USER", "timer")})
        print("baseline saved:", len(cur["files"]), "files,", len(cur["listen"]), "listeners,", len(cur["peers"]), "tailscale peers")
        if "--accept" in sys.argv: return
    if "--report" in sys.argv: return report()
    since = state.get("last", time.time() - 900)
    hw, hi, acts = health(state)
    sw, si = security(since)
    changes = diff(json.load(open(D + "/baseline.json")), cur)
    warn = hw + sw + [f"CHANGED: {c}" for c in changes]
    ev = {"t": time.time(), "kind": "check", "ok": not warn, "warn": warn, "actions": acts, "info": hi + si}
    log(ev); state["last"] = ev["t"]
    json.dump(state, open(D + "/state.json", "w"))
    tmp = OFFICE + ".tmp"
    json.dump({"t": ev["t"], "ok": not warn, "n": len(warn), "first": (warn or [""])[0][:60]}, open(tmp, "w")); os.chmod(tmp, 0o644)
    os.replace(tmp, OFFICE)
    print("OK" if not warn else "WARN:\n  " + "\n  ".join(warn), *(["actions:"] + acts if acts else []), sep="\n")

def log(ev):
    with open(D + "/events.jsonl", "a") as f: f.write(json.dumps(ev) + "\n")

def report():
    now = time.time(); evs = []
    for l in open(D + "/events.jsonl"):
        e = json.loads(l)
        if now - e["t"] < 86400: evs.append(e)
    checks = [e for e in evs if e["kind"] == "check"]
    warns = {}
    for e in checks:
        for w in e["warn"]: warns.setdefault(w, []).append(e["t"])
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    out = [f"# Night watch report {day}", "", f"{len(checks)} checks in the last 24 h, {sum(e['ok'] for e in checks)} all clear.", ""]
    out += ["## Warnings"] + ([f"- {w} (seen {len(ts)}x, last {time.strftime('%H:%M', time.localtime(ts[-1]))})" for w, ts in warns.items()] or ["- none"])
    out += ["", "## Actions taken"] + ([f"- {time.strftime('%H:%M', time.localtime(e['t']))} {a}" for e in checks for a in e["actions"]] or ["- none"])
    out += ["", "## sudo commands run (audit)"] + ([f"- {i[6:]}" for e in checks for i in e["info"] if i.startswith("sudo: ")] or ["- none"])
    last = checks[-1]["info"] if checks else []
    out += ["", "## Last readings"] + [f"- {i}" for i in last if not i.startswith("sudo: ")]
    out += ["", "## Baseline changes accepted"] + ([f"- {time.strftime('%H:%M', time.localtime(e['t']))} by {e.get('who')}" for e in evs if e["kind"] == "baseline"] or ["- none"])
    for title, f in (("Model scout", "scout/latest.md"), ("Knowledge gardener", "gardener/latest.md"), ("Intern flywheel", "flywheel/latest.md")):
        try: out += ["", "## " + title] + open("/var/lib/llm-lab/" + f).read().splitlines()
        except OSError: pass
    open(f"{D}/reports/{day}.md", "w").write("\n".join(out) + "\n"); os.chmod(f"{D}/reports/{day}.md", 0o640)
    print("\n".join(out))

if __name__ == "__main__":
    os.environ["TZ"] = "America/New_York"; time.tzset(); main()
