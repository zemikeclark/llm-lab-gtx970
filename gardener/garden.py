#!/usr/bin/env python3
"""llm-lab KNOWLEDGE GARDENER (nightly, llm-gardener.timer).

1. If the lab notes changed since the last build, rebuild the lab brain (DuckDB) into a temp file and swap it in
   atomically, so the chat's lab_sql/graph tools never see a half-built database.
2. Drift check: every claim in CLAUDE.md and docs/security.md that a program can check is checked against the real
   machine: paths exist, *.service units are active, 127.0.0.1:PORT addresses are listening.
Report: /var/lib/llm-lab/gardener/latest.md (the night watch's morning report includes it).
"""
import glob, hashlib, os, re, socket, subprocess, sys, time

REPO = "/home/mike/llm-lab"; OUT = "/var/lib/llm-lab/gardener"; BRAIN = "/var/lib/llm-lab/brain/lab_brain.duckdb"
PY = "/home/mike/src/ft-venv/bin/python"
DOCS = ["CLAUDE.md", "docs/security.md"]

def notes_hash():
    files = sorted(glob.glob("labs/*/results.md") + glob.glob("docs/*.md") + glob.glob("docs/learn/*.md") + glob.glob("docs/journal/*.md"))
    h = hashlib.sha256()
    for f in files: h.update(f.encode() + open(f, "rb").read())
    return h.hexdigest()[:16], len(files)

def rebuild():
    h, n = notes_hash()
    last = open(OUT + "/notes.hash").read().strip() if os.path.exists(OUT + "/notes.hash") else ""
    if h == last: return f"brain: notes unchanged ({n} files), no rebuild"
    tmp = BRAIN + ".new"
    r = subprocess.run([PY, "labs/phase10/brain/build_brain.py", tmp], capture_output=True, text=True, timeout=3600)
    if r.returncode != 0 or not os.path.exists(tmp):
        for f in glob.glob(tmp + "*"): os.remove(f)                    # never leave a half-built brain behind
        return "brain: REBUILD FAILED: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200]
    os.chmod(tmp, 0o664); os.replace(tmp, BRAIN)
    for f in glob.glob(BRAIN + ".new*"): os.remove(f)
    open(OUT + "/notes.hash", "w").write(h)
    return f"brain: rebuilt from {n} note files ({r.stdout.strip().splitlines()[-1][:120] if r.stdout.strip() else 'ok'})"

def listening(port):
    s = socket.socket(); s.settimeout(1)
    try: s.connect(("127.0.0.1", port)); return True
    except OSError: return False
    finally: s.close()

def drift():
    bad, ok = [], 0
    for doc in DOCS:
        txt = open(doc).read()
        for p in sorted(set(re.findall(r"`([~/]?[\w.@-]+(?:/[\w.@*-]+)+/?)`", txt))):
            if "{" in p or p.startswith(("http", "//")) or "<" in p: continue
            if not p.startswith(("/", "~")) and p.split("/")[0] not in ("scripts", "labs", "docs", "config", "patches", "mcp", "voice", "router", "watch", "scout", "gardener"): continue
            if p.startswith(("/etc/llm-lab", "/root")): continue                          # root-only, the night watch covers them
            path = os.path.expanduser(p.replace("~", "/home/mike", 1)) if p.startswith("~") else p if p.startswith("/") else os.path.join(REPO, p)
            if glob.glob(path.rstrip("/")): ok += 1
            else: bad.append(f"{doc}: path `{p}` does not exist")
        for u in sorted(set(re.findall(r"\b([a-z][\w-]+)\.service\b", txt))):
            st = subprocess.run(["systemctl", "is-active", u + ".service"], capture_output=True, text=True).stdout.strip()
            if st == "active": ok += 1
            elif subprocess.run(["systemctl", "cat", u + ".service"], capture_output=True).returncode != 0: bad.append(f"{doc}: {u}.service does not exist")
            else: bad.append(f"{doc}: {u}.service is {st}")
        for port in sorted(set(int(x) for x in re.findall(r"127\.0\.0\.1:(\d{2,5})", txt))):
            if listening(port): ok += 1
            else: bad.append(f"{doc}: nothing listens on 127.0.0.1:{port}")
    return ok, bad

def main():
    os.chdir(REPO); os.makedirs(OUT, exist_ok=True)
    lines = [rebuild()]
    ok, bad = drift()
    lines.append(f"drift check: {ok} claims in {', '.join(DOCS)} match the machine, {len(bad)} do not")
    lines += [f"  - {b}" for b in bad]
    out = "\n".join(f"- {time.strftime('%m-%d %H:%M')} {l}" if not l.startswith("  ") else l for l in lines)
    open(OUT + "/latest.md", "w").write(out + "\n"); print(out)

if __name__ == "__main__":
    os.environ["TZ"] = "America/New_York"; time.tzset(); main()
