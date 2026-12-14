#!/usr/bin/env python3
"""llm-lab "office" dashboard for the TV console (tty2). Read-only: shows GPU, CPU, RAM, disk,
chat-server status, best scores and a rotating funny moment. Stdlib only.
Layout fits the Panasonic's visible area with Terminus 16x32 (120x33, overscan: 1 row top,
3 columns each side). Run by llm-dashboard.service; Alt+F1 returns to the login console."""
import json, os, re, subprocess, time, urllib.request, shutil, socket

W, H = 120, 33
LEFT, TOP, RIGHT = 4, 2, 116          # usable columns 4..116, rows 2..33 (1-based)
FUN = os.path.expanduser("~mike/llm-lab/docs/drafts/funny-moments.md")
SERVER = "http://127.0.0.1:8080"
C = dict(r="\033[0m", b="\033[1m", dim="\033[2m", red="\033[31m", grn="\033[32m", yel="\033[33m",
         blu="\033[34m", mag="\033[35m", cyn="\033[36m", wht="\033[37m")
BANNER = [
    "#     #     #   #    #       ##   ###  ",
    "#     #     ## ##    #      #  #  #  # ",
    "#     #     # # #    #      ####  ###  ",
    "#     #     #   #    #      #  #  #  # ",
    "##### ##### #   #    ##### #    # ###  ",
]


def sh(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def bar(frac, width, warn=0.75, crit=0.9, mark=None):
    frac = max(0.0, min(1.0, frac))
    n = int(round(frac * width))
    col = C["grn"] if frac < warn else C["yel"] if frac < crit else C["red"]
    cells = ["█" if i < n else "·" for i in range(width)]
    if mark is not None:
        m = min(width - 1, int(mark * width))
        cells[m] = "|" if cells[m] == "·" else cells[m]
    return col + "".join(cells) + C["r"]


def gpu():
    q = sh(["nvidia-smi", "--query-gpu=name,temperature.gpu,fan.speed,power.draw,power.limit,"
            "utilization.gpu,memory.used,memory.total,clocks.gr", "--format=csv,noheader,nounits"])
    try:
        n, t, fan, pw, pl, u, mu, mt, clk = [x.strip() for x in q.split(",")]
        return dict(name=n, temp=int(t), fan=fan, pw=float(pw), pl=float(pl), util=int(u),
                    mu=int(mu), mt=int(mt), clk=clk)
    except Exception:
        return None


_prev = None
def cpu_loads():
    global _prev
    cur = []
    for line in open("/proc/stat"):
        if re.match(r"cpu\d", line):
            v = list(map(int, line.split()[1:8]))
            cur.append((sum(v), v[3] + v[4]))
    out = []
    if _prev and len(_prev) == len(cur):
        for (t0, i0), (t1, i1) in zip(_prev, cur):
            dt = t1 - t0
            out.append(0.0 if dt <= 0 else 1 - (i1 - i0) / dt)
    _prev = cur
    return out or [0.0] * len(cur)


def cpu_temp():
    best = None
    for h in os.listdir("/sys/class/hwmon"):
        try:
            if open(f"/sys/class/hwmon/{h}/name").read().strip() == "coretemp":
                best = int(open(f"/sys/class/hwmon/{h}/temp1_input").read()) / 1000
        except Exception:
            pass
    return best


def meminfo():
    m = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":"); m[k] = int(v.split()[0]) * 1024
    return m


def server():
    try:
        urllib.request.urlopen(SERVER + "/health", timeout=1)
    except Exception:
        return None
    info = {"up": True}
    try:
        p = json.load(urllib.request.urlopen(SERVER + "/props", timeout=1))
        info["model"] = os.path.basename(p.get("model_path", "")) or "?"
    except Exception:
        pass
    try:
        txt = urllib.request.urlopen(SERVER + "/metrics", timeout=1).read().decode()
        for key in ("llamacpp:predicted_tokens_seconds", "llamacpp:tokens_predicted_total"):
            m = re.search(rf"^{key}\s+([\d.e+]+)", txt, re.M)
            if m: info[key.split(":")[1]] = float(m.group(1))
    except Exception:
        pass
    return info


def funny():
    try:
        items = re.findall(r"^\d+\.\s+(.*?)(?=^\d+\.|\Z)", open(FUN).read(), re.S | re.M)
        items = [re.sub(r"\s+", " ", re.sub(r"[*`]|\(`[^)]*\)", "", i)).strip() for i in items]
        return items
    except Exception:
        return []


def wrap(text, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    return lines + [cur] if cur else lines


def put(buf, row, col, text):
    buf.append(f"\033[{row};{col}H{text}")


def frame(tick):
    buf = ["\033[H"]
    for r in range(1, H + 1):
        buf.append(f"\033[{r};1H\033[K")
    # banner + clock
    for i, line in enumerate(BANNER):
        put(buf, TOP + i, LEFT + 1, C["cyn"] + C["b"] + line.replace("#", "█") + C["r"])
    put(buf, TOP + 1, LEFT + 44, C["b"] + "the office" + C["r"] + C["dim"] + "  ·  a 2014 PC running a 35B AI" + C["r"])
    put(buf, TOP + 2, LEFT + 44, time.strftime("%a %d %b  %H:%M:%S %Z"))
    up = float(open("/proc/uptime").read().split()[0])
    put(buf, TOP + 3, LEFT + 44, C["dim"] + f"up {int(up // 86400)}d {int(up % 86400 // 3600)}h {int(up % 3600 // 60)}m"
        + f"   host {socket.gethostname()}" + C["r"])

    row = TOP + 7
    g = gpu()
    put(buf, row, LEFT, C["b"] + C["grn"] + "GPU" + C["r"] + "  " + (g["name"] if g else "nvidia-smi unavailable"))
    if g:
        tcol = C["grn"] if g["temp"] < 75 else C["yel"] if g["temp"] < 85 else C["red"]
        put(buf, row + 1, LEFT, f"  temp {tcol}{g['temp']:3d} °C{C['r']}   fan {g['fan']:>3}%   "
            f"power {g['pw']:5.0f}/{g['pl']:.0f} W   clock {g['clk']} MHz")
        put(buf, row + 2, LEFT, f"  load {bar(g['util'] / 100, 50)} {g['util']:3d}%")
        put(buf, row + 3, LEFT, f"  VRAM {bar(g['mu'] / g['mt'], 50, warn=0.8, crit=0.85, mark=3400 / g['mt'])}"
            f" {g['mu']:4d}/{g['mt']} MiB  {C['dim']}| = 3.4 GB fast/slow line{C['r']}")

    row += 5
    loads = cpu_loads(); ct = cpu_temp()
    put(buf, row, LEFT, C["b"] + C["blu"] + "CPU" + C["r"] + "  i7-4770K  " +
        (f"{ct:.0f} °C" if ct else "") + "   " +
        open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor").read().strip())
    for i in range(0, len(loads), 2):
        cells = "   ".join(f"t{j} {bar(loads[j], 18)} {loads[j]*100:3.0f}%" for j in range(i, min(i + 2, len(loads))))
        put(buf, row + 1 + i // 2, LEFT, "  " + cells)

    row += 2 + (len(loads) + 1) // 2
    m = meminfo(); used = m["MemTotal"] - m["MemAvailable"]
    put(buf, row, LEFT, C["b"] + C["mag"] + "RAM" + C["r"] + f"  {bar(used / m['MemTotal'], 50)} "
        f"{used / 2**30:4.1f}/{m['MemTotal'] / 2**30:.1f} GB   swap {(m['SwapTotal'] - m['SwapFree']) / 2**30:.1f} GB")
    d = shutil.disk_usage("/srv/models")
    put(buf, row + 1, LEFT, C["b"] + C["mag"] + "SSD" + C["r"] + f"  {bar(d.used / d.total, 50)} "
        f"{d.used / 2**30:4.0f}/{d.total / 2**30:.0f} GB  /srv/models")

    row += 3
    s = server()
    if s:
        tps = s.get("predicted_tokens_seconds")
        put(buf, row, LEFT, C["b"] + "CHAT " + C["grn"] + "● online" + C["r"] + f"   {s.get('model', '')}"
            + (f"   last {tps:.1f} tok/s" if tps else "") +
            (f"   {int(s['tokens_predicted_total'])} tokens served" if "tokens_predicted_total" in s else ""))
    else:
        put(buf, row, LEFT, C["b"] + "CHAT " + C["dim"] + "○ offline (Phase 9 coming)" + C["r"])
    put(buf, row + 1, LEFT, C["dim"] + "BEST  Gemma 4 E2B 69.5 tok/s  ·  Qwen3.5-4B 43.1  ·  Qwen3.6-35B MoE 17.6 tok/s at 16k context" + C["r"])

    items = funny()
    if items:
        item = items[(tick // 10) % len(items)]
        put(buf, row + 3, LEFT, C["yel"] + C["b"] + "FUNNY MOMENT" + C["r"])
        for i, line in enumerate(wrap(item, RIGHT - LEFT - 2)[:3]):
            put(buf, row + 4 + i, LEFT + 2, line)
    return "".join(buf)


def main():
    out = open("/dev/tty2", "w") if os.access("/dev/tty2", os.W_OK) and not os.isatty(1) else None
    w = out.write if out else (lambda s: print(s, end="", flush=True))
    w("\033[?25l\033[2J")       # hide cursor, clear
    tick = 0
    while True:
        w(frame(tick)); (out.flush() if out else None)
        tick += 1
        time.sleep(1)


if __name__ == "__main__":
    main()
