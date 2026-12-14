#!/usr/bin/env python3
"""llm-lab PIXEL OFFICE: a live pixel-art office drawn straight to the framebuffer (/dev/fb0).

  - 8 workers = the 8 CPU threads. A busy thread sits at its desk and types (faster = more load).
    An idle thread wanders off: ping pong first, then the couch, the coffee machine, the window.
  - The big machine on the right is the GTX 970: fan speed = GPU load, glow = temperature.
  - The bookshelf is VRAM: one book per ~100 MiB, red shelf = the slow 0.5 GB above 3.4 GB.
  - Window sky, sun, moon and stars follow the real time (US Eastern). The wall clock is real.
  - Whiteboard: live temps, power, RAM, chat-server speed. Speech bubbles quote the lab's
    funny moments.
Locations (office_scenes.py, office-scenes/*.json, nightly ones in /var/lib/llm-lab/office/scenes): every 20-40 minutes
the team moves to a random place; the live numbers keep their meaning in every place.
--png OUT [--scene NAME] [--frame N] renders one frame for previews.
Canvas 320x180, scaled 6x to 1920x1080. Content stays inside the TV's visible area (overscan).
Read-only: it only reads /proc, /sys, nvidia-smi and the local chat server.
Run on tty2 by llm-dashboard.service (needs the video group). Alt+F1 = login console.
"""
import fcntl, json, math, os, random, re, subprocess, sys, time, urllib.request

W, H, S = 320, 180, 6
FB_W, STRIDE = W * S, W * S * 4
FPS = 6
os.environ.setdefault("TZ", "America/New_York"); time.tzset()

# ---------------------------------------------------------------- palette
PAL = {}
def col(name, rgb):
    PAL[name] = len(PAL); RGB.append(rgb); return PAL[name]
RGB = []
for n, c in [("trans", (0, 0, 0)), ("blk", (20, 18, 24)), ("wall", (214, 196, 160)), ("wall2", (200, 180, 144)),
             ("base", (120, 84, 60)), ("floor", (150, 102, 64)), ("floor2", (134, 90, 56)), ("floor3", (166, 116, 74)),
             ("wood", (110, 72, 44)), ("wood2", (86, 56, 34)), ("desk", (176, 132, 88)), ("desk2", (140, 100, 64)),
             ("gray", (120, 120, 130)), ("gray2", (80, 80, 92)), ("gray3", (170, 170, 180)), ("wht", (240, 240, 236)),
             ("scr", (16, 28, 40)), ("code1", (90, 220, 120)), ("code2", (120, 180, 255)), ("code3", (255, 200, 90)),
             ("red", (220, 60, 60)), ("grn", (60, 200, 90)), ("dgrn", (30, 110, 60)), ("yel", (250, 220, 70)),
             ("org", (250, 150, 50)), ("blu", (70, 120, 220)), ("pur", (140, 90, 190)), ("pnk", (240, 130, 170)),
             ("cyan", (80, 210, 220)), ("brn", (96, 64, 40)), ("couch", (110, 70, 140)), ("couch2", (86, 52, 112)),
             ("table", (40, 140, 90)), ("glass", (180, 220, 240)), ("steam", (230, 230, 230)),
             ("sky", (110, 170, 240)), ("sky2", (150, 200, 250)), ("sun", (255, 230, 120)), ("moon", (235, 235, 210)),
             ("cloud", (250, 250, 250)), ("star", (255, 255, 220)), ("glow", (60, 120, 255)), ("hot", (255, 80, 40)),
             ("led", (40, 255, 120)), ("ledoff", (30, 60, 40)), ("paper", (250, 248, 235)), ("ink", (40, 40, 60)),
             ("plant", (60, 150, 70)), ("pot", (170, 90, 60))]:
    col(n, c)
SKIN = [col(f"skin{i}", c) for i, c in enumerate([(250, 214, 180), (224, 172, 128), (180, 124, 84), (120, 80, 52)])]
HAIR = [col(f"hair{i}", c) for i, c in enumerate([(40, 30, 24), (120, 70, 30), (230, 190, 90), (200, 80, 40),
                                                  (60, 60, 70), (230, 230, 230)])]
HAIRL = [col(f"hairL{i}", tuple(min(255, int(c * 1.3 + 40)) for c in RGB[h])) for i, h in enumerate(HAIR)]   # hair shine
SHIRT_N = ("red", "blu", "grn", "org", "pur", "cyan", "pnk", "yel")
SHIRT = [PAL[n] for n in SHIRT_N]
PANTS = [col("pants0", (50, 60, 90)), col("pants1", (70, 60, 50)), col("pants2", (40, 40, 44))]
ART = [col(f"art{i}", (i // 25 * 64 - (i // 25 == 4), i // 5 % 5 * 64 - (i // 5 % 5 == 4), i % 5 * 64 - (i % 5 == 4))) for i in range(125)]   # 5 levels per channel
for n in ("wood", "wood2", "gray", "gray2", "gray3", "couch", "couch2", "table", "red", "blu", "grn", "yel", "pur", "org",
          "cyan", "pnk", "wht", "floor", "desk", "pot", "plant", "brn", "wall"):   # darker (D) and lighter (L) shades for 3D look
    r, g, b = RGB[PAL[n]]
    col(n + "D", (int(r * .62), int(g * .62), int(b * .62))); col(n + "L", tuple(min(255, int(c * 1.18 + 22)) for c in (r, g, b)))
P = PAL
assert len(RGB) <= 256

# ---------------------------------------------------------------- canvas + primitives
cv = bytearray(W * H)

def px(x, y, c):
    if 0 <= x < W and 0 <= y < H and c: cv[y * W + x] = c

def rect(x, y, w, h, c):
    x0, x1, y0, y1 = max(0, x), min(W, x + w), max(0, y), min(H, y + h)
    if x0 < x1:
        row = bytes([c]) * (x1 - x0)
        for yy in range(y0, y1): cv[yy * W + x0: yy * W + x1] = row

def shadow(x, y, w, h):
    """Darken the floor under furniture (only floor pixels, so it never paints over anything else)."""
    fl = {P["floor"], P["floor2"], P["floor3"], P["floorL"]}
    for yy in range(max(0, y), min(H, y + h)):
        for xx in range(max(0, x), min(W, x + w)):
            if cv[yy * W + xx] in fl: cv[yy * W + xx] = P["floorD"]

def box(x, y, w, h, c, light, dark):
    """A filled box with a black outline, a lit top/left edge and a dark bottom/right edge."""
    rect(x - 1, y - 1, w + 2, h + 2, P["blk"]); rect(x, y, w, h, c)
    rect(x, y, w, 1, light); rect(x, y, 1, h, light); rect(x, y + h - 1, w, 1, dark); rect(x + w - 1, y, 1, h, dark)

def line(x0, y0, x1, y1, c):
    n = max(abs(x1 - x0), abs(y1 - y0), 1)
    for i in range(n + 1): px(round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n), c)

def circle(cx, cy, r, c, fill=True):
    for y in range(-r, r + 1):
        for x in range(-r, r + 1):
            d = x * x + y * y
            if d <= r * r + r and (fill or d >= (r - 1) * (r - 1)): px(cx + x, cy + y, c)

def sprite(x, y, rows, cmap, flip=False):
    for j, row in enumerate(rows):
        for i, ch in enumerate(row[::-1] if flip else row):
            if ch != ".": px(x + i, y + j, cmap[ch])

# 3x5 font
F = {}
for ch, bits in {"A": "010101111101101", "B": "110101110101110", "C": "011100100100011", "D": "110101101101110",
                 "E": "111100110100111", "F": "111100110100100", "G": "011100101101011", "H": "101101111101101",
                 "I": "111010010010111", "J": "001001001101010", "K": "101101110101101", "L": "100100100100111",
                 "M": "101111111101101", "N": "110101101101101", "O": "010101101101010", "P": "110101110100100",
                 "Q": "010101101110011", "R": "110101110101101", "S": "011100010001110", "T": "111010010010010",
                 "U": "101101101101111", "V": "101101101101010", "W": "101101111111101", "X": "101101010101101",
                 "Y": "101101010010010", "Z": "111001010100111", "0": "111101101101111", "1": "010110010010111",
                 "2": "110001010100111", "3": "110001010001110", "4": "101101111001001", "5": "111100110001110",
                 "6": "011100111101111", "7": "111001010010010", "8": "111101111101111", "9": "111101111001110",
                 " ": "000000000000000", ".": "000000000000010", ",": "000000000010100", ":": "000010000010000",
                 "%": "101001010100101", "/": "001001010100100", "-": "000000111000000", "!": "010010010000010",
                 "?": "110001010000010", "=": "000111000111000", "+": "000010111010000", "'": "010010000000000",
                 '"': "101101000000000", "(": "001010010010001", ")": "100010010010100", "#": "101111101111101"}.items():
    F[ch] = bits

def text(x, y, s, c):
    for k, ch in enumerate(s.upper()):
        b = F.get(ch, F["?"])
        for j in range(5):
            for i in range(3):
                if b[j * 3 + i] == "1": px(x + k * 4 + i, y + j, c)

# ---------------------------------------------------------------- framebuffer output
CHUNK = []
def build_chunks():
    """Palette -> pixel bytes. Returns True when a color changed (sky, scene theme): the screen then needs a full redraw."""
    global CHUNK
    new = [bytes((b, g, r, 0)) * S for (r, g, b) in RGB]
    changed = new != CHUNK; CHUNK = new
    return changed

class FB:
    def __init__(self):
        self.fd = os.open("/dev/fb0", os.O_RDWR)
        self.prev = [None] * H
    def blit(self):
        for y in range(H):
            row = cv[y * W:(y + 1) * W]
            if row == self.prev[y]: continue
            self.prev[y] = bytes(row)
            line_bytes = b"".join([CHUNK[i] for i in row])
            os.pwrite(self.fd, line_bytes * S, y * S * STRIDE)
    def invalidate(self): self.prev = [None] * H

KDSETMODE, KD_TEXT, KD_GRAPHICS = 0x4B3A, 0, 1
def set_mode(mode):
    try: fcntl.ioctl(0, KDSETMODE, mode)
    except OSError: pass

def active_vt():
    try: return open("/sys/class/tty/tty0/active").read().strip()
    except OSError: return ""

# ---------------------------------------------------------------- live stats
_prev_stat = None
def cpu_loads():
    global _prev_stat
    cur = [(sum(v := list(map(int, l.split()[1:8]))), v[3] + v[4]) for l in open("/proc/stat") if re.match(r"cpu\d", l)]
    out = [0.0] * len(cur)
    if _prev_stat and len(_prev_stat) == len(cur):
        out = [0.0 if t1 - t0 <= 0 else 1 - (i1 - i0) / (t1 - t0) for (t0, i0), (t1, i1) in zip(_prev_stat, cur)]
    _prev_stat = cur
    return out

_gpu_last = [dict(temp=0, util=0, mu=0, mt=4096, pw=0.0)]
def gpu_stats():
    """nvidia-smi can take > 5 s while the GPU is busy: then keep the last reading instead of crashing."""
    try:
        q = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw,fan.speed",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout
        t, u, mu, mt, pw, fan = [x.strip() for x in q.split(",")]
        _gpu_last[0] = dict(temp=int(t), util=int(u), mu=int(mu), mt=int(mt), pw=float(pw))
    except Exception: pass
    return _gpu_last[0]

def cpu_temp():
    for h in os.listdir("/sys/class/hwmon"):
        try:
            if open(f"/sys/class/hwmon/{h}/name").read().strip() == "coretemp":
                return int(open(f"/sys/class/hwmon/{h}/temp1_input").read()) // 1000
        except OSError: pass
    return 0

def ram_used():
    m = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
    return (m["MemTotal"] - m["MemAvailable"]) / 2**20, m["MemTotal"] / 2**20

MODEL = ["THE OFFICE"]   # poster line: the loaded model
SHORT = {"gemma-4-e2b-fast": "GEMMA E2B", "qwen3.5-4b": "QWEN 4B", "qwen3.6-35b-a3b-smart": "QWEN 35B"}

def chat_stats():
    """Loaded model, last generation speed and whether a chat is running right now.
    Needs the API key (/etc/llm-lab/api-key, group llama); /health does not."""
    try:
        urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=0.5)
    except Exception:
        return None
    try:
        key = open("/etc/llm-lab/api-key").read().strip()
        get = lambda u: urllib.request.urlopen(urllib.request.Request(
            "http://127.0.0.1:8080" + u, headers={"Authorization": "Bearer " + key}), timeout=0.5).read().decode()
        models = json.loads(get("/models"))["data"]
        name = next((m["id"] for m in models if m.get("status", {}).get("value") == "loaded"), None)
        if not name:
            return dict(model="NONE", tps=0.0, busy=False)
        t = get("/metrics?model=" + name)
        num = lambda k: float((re.search(r"^llamacpp:" + k + r"\s+([\d.e+]+)", t, re.M) or [0, 0])[1])
        return dict(model=SHORT.get(name, name.upper()[:10]), tps=num("predicted_tokens_seconds"),
                    busy=num("requests_processing") > 0)
    except Exception:
        return dict(model=MODEL[0] if MODEL[0] not in ("THE OFFICE",) else "BUSY", tps=0.0, busy=True)   # server too busy to answer: keep the last model

# ---------------------------------------------------------------- scenery
FLOOR_Y = 100
DESKS = [(14 + 40 * i, 128) for i in range(4)] + [(30 + 40 * i, 166) for i in range(4)]   # (x, desk-top y)
SPOTS = {"pp_l": (186, 150), "pp_r": (254, 150), "couch_a": (268, 170), "couch_b": (284, 170),
         "coffee": (178, 124), "window_a": (34, 106), "window_b": (54, 106), "plant": (110, 106)}
LEISURE_ORDER = ["pp_l", "pp_r", "couch_a", "coffee", "couch_b", "window_a", "window_b", "plant"]
random.seed(7)
STARS = [(random.randint(21, 79), random.randint(17, 59)) for _ in range(18)]

def sky_color(hour):
    keys = [(0, (12, 16, 44)), (5, (20, 24, 60)), (6.5, (250, 150, 100)), (8, (110, 170, 240)), (17, (120, 175, 240)),
            (19, (250, 120, 80)), (20.5, (30, 30, 80)), (24, (12, 16, 44))]
    for (h0, c0), (h1, c1) in zip(keys, keys[1:]):
        if h0 <= hour < h1:
            f = (hour - h0) / (h1 - h0)
            return tuple(int(a + (b - a) * f) for a, b in zip(c0, c1))
    return keys[0][1]

def draw_room(now, frame):
    # wall + floor
    rect(0, 0, W, FLOOR_Y, P["wall"])
    for x in range(0, W, 16): rect(x, 0, 1, FLOOR_Y, P["wall2"])
    rect(0, FLOOR_Y, W, H - FLOOR_Y, P["floor"])
    for y in range(FLOOR_Y + 6, H, 8):
        rect(0, y, W, 1, P["floor2"])
        off = (y * 37) % 48
        for x in range(off, W, 48): rect(x, y - 7, 1, 7, P["floor2"])
    rect(0, FLOOR_Y - 3, W, 3, P["base"]); rect(0, FLOOR_Y - 4, W, 1, P["wallD"])
    rect(0, 0, W, 2, P["wallD"]); rect(0, 2, W, 1, P["wall2"])
    hr0 = now.tm_hour + now.tm_min / 60
    if 7 <= hr0 < 18:                     # sunlight from the window falls on the floor, slanting with the hour
        lean = (12.5 - hr0) / 4
        for yy in range(FLOOR_Y, FLOOR_Y + 20):
            d = yy - FLOOR_Y; x0 = 22 + round(d * (0.6 + lean))
            for xx in range(max(0, x0), min(W, x0 + 58)):
                c = cv[yy * W + xx]
                if c == P["floor"] or c == P["floor3"]: cv[yy * W + xx] = P["floorL"] if d < 14 or (xx + yy) % 2 else c
    # window with live sky
    hr = now.tm_hour + now.tm_min / 60
    RGB[P["sky"]] = sky_color(hr); RGB[P["sky2"]] = tuple(min(255, c + 30) for c in RGB[P["sky"]])
    rect(18, 14, 64, 48, P["wood"]); rect(20, 16, 60, 44, P["sky"])
    rect(20, 16, 60, 10, P["sky2"])
    night = hr < 6 or hr >= 19.5
    if night:
        for i, (sx, sy) in enumerate(STARS):
            if (frame // 4 + i) % 7: px(sx, sy, P["star"])
        circle(66, 26, 5, P["moon"]); circle(68, 24, 4, P["sky"])
    elif 6 <= hr < 19.5:
        f = (hr - 6) / 13.5
        circle(int(24 + f * 52), int(54 - math.sin(f * math.pi) * 34), 5, P["sun"])
    for k, base in enumerate((0, 37)):
        cxp = 20 + int((now.tm_min * 60 + now.tm_sec) / 12 + base * 3) % 76 - 8
        for dx, dy, r in ((0, 0, 3), (4, -1, 4), (8, 0, 3)):
            for yy in range(-r, r + 1):
                for xx in range(-r, r + 1):
                    x, y = cxp + dx + xx, 30 + k * 14 + dy + yy
                    if xx * xx + yy * yy <= r * r and 20 <= x < 80 and 16 <= y < 60: px(x, y, P["cloud"])
    rect(49, 16, 2, 44, P["wood"]); rect(20, 37, 60, 2, P["wood"])
    rect(16, 62, 68, 3, P["wood2"])
    # wall clock (real time)
    circle(100, 30, 11, P["blk"]); circle(100, 30, 10, P["wht"])
    for k in range(12):
        a = k * math.pi / 6; px(100 + round(math.sin(a) * 8), 30 - round(math.cos(a) * 8), P["ink"])
    ah = (now.tm_hour % 12 + now.tm_min / 60) * math.pi / 6; am = now.tm_min * math.pi / 30; asec = now.tm_sec * math.pi / 30
    line(100, 30, 100 + round(math.sin(ah) * 5), 30 - round(math.cos(ah) * 5), P["ink"])
    line(100, 30, 100 + round(math.sin(am) * 8), 30 - round(math.cos(am) * 8), P["ink"])
    line(100, 30, 100 + round(math.sin(asec) * 8), 30 - round(math.cos(asec) * 8), P["red"])
    # poster
    rect(120, 10, 64, 22, P["blk"]); rect(121, 11, 62, 20, P["pur"])
    text(126, 14, "LLM LAB", P["yel"]); text(124, 22, MODEL[0], P["wht"])
    # plant
    shadow(95, 97, 13, 2)
    for i, (dx, dy) in enumerate([(-3, -6), (0, -10), (3, -7), (5, -3), (-5, -2), (1, -5), (-1, -8), (2, -11)]):
        line(101, 88, 101 + dx, 88 + dy, P["plantD"] if i % 2 else P["plant"])
        px(101 + dx, 88 + dy - 1, P["plantL"]); px(101 + dx + (1 if dx >= 0 else -1), 88 + dy, P["plant"])
    box(96, 88, 10, 9, P["pot"], P["potL"], P["potD"]); rect(95, 88, 12, 2, P["potD"])

def draw_whiteboard(st):
    box(120, 36, 64, 54, P["gray3"], P["whtL"], P["gray"]); rect(122, 38, 60, 50, P["wht"])
    for k in range(5): px(124 + k * 13, 87 - k % 2, P["gray3"])              # smudges
    g, chat = st["gpu"], st["chat"]
    rows = [("CPU", f"{st['ctemp']}C", P["blu"]), ("GPU", f"{g['temp']}C {g['util']}%", P["red"]),
            ("PWR", f"{g['pw']:.0f}W", P["org"]), ("RAM", f"{st['ram'][0]:.1f}G", P["pur"]),
            ("CHAT", "OFF" if chat is None else ("LIVE!" if chat["busy"] else f"{chat['tps']:.1f}T/S"), P["dgrn"])]
    for i, (k, v, c) in enumerate(rows):
        text(125, 41 + i * 9, k, c); text(146, 41 + i * 9, v, P["ink"])
    rect(130, 90, 44, 2, P["gray"]); rect(134, 89, 4, 1, P["red"]); rect(140, 89, 4, 1, P["blu"])   # tray + markers

SHELF = (204, 40, 32, 58)       # x, y, w, h: stands on the floor
TOWER = (256, 44, 40, 54)

def draw_bookshelf(g, frame):
    """VRAM: one book per 128 MiB (32 books = 4 GiB). Books past 3.4 GiB are red-hot: the slow 0.5 GiB."""
    x0, y0, w, h = SHELF
    shadow(x0 - 1, y0 + h + 1, w + 5, 3)
    box(x0, y0, w, h, P["wood"], P["woodL"], P["woodD"])
    rect(x0 + 2, y0 + 1, w - 4, 7, P["wood2"]); text(x0 + 8, y0 + 2, "VRAM", P["yel"])    # name plate on the crown
    rect(x0 + 2, y0 + 9, w - 4, h - 11, P["wood2D"])
    books = round(g["mu"] / 128); slow_from = 27
    colors = ["red", "blu", "grn", "yel", "pur", "org", "cyan", "pnk", "wht"]
    for shelf in range(4):                 # shelf 0 = bottom
        sy = y0 + h - 4 - shelf * 12
        rect(x0 + 1, sy, w - 2, 2, P["wood"]); rect(x0 + 1, sy, w - 2, 1, P["woodL"])
        for b in range(8):
            idx = shelf * 8 + b
            if idx >= books: break
            bx, bh = x0 + 4 + b * 3, 7 + (idx * 7) % 4
            if idx >= slow_from:
                rect(bx, sy - bh, 2, bh, P["hot"]); px(bx, sy - bh + (frame // 3 + b) % bh, P["yel"])   # flickering hot book
            else:
                c = colors[idx % len(colors)]
                rect(bx, sy - bh, 1, bh, P[c]); rect(bx + 1, sy - bh, 1, bh, P[c + "D"]); px(bx, sy - bh + 2, P[c + "L"])
        if shelf == 3: rect(x0 + 2, sy - 11, w - 4, 1, P["red"])   # top shelf: the slow zone

def draw_gpu(g, frame):
    """The GTX 970 in a glass-sided tower: two fans spin with GPU load, the case glow follows the temperature,
    the LED column on the front is utilization."""
    x0, y0, w, h = TOWER
    hot = min(1.0, max(0.0, (g["temp"] - 40) / 45))
    RGB[P["glow"]] = (int(60 + 195 * hot), int(120 - 60 * hot), int(255 - 215 * hot))
    shadow(x0 - 1, y0 + h + 1, w + 6, 4)
    box(x0, y0, w, h, P["gray2"], P["gray"], P["gray2D"])
    gx, gy, gw, gh = x0 + 3, y0 + 3, 27, h - 6            # glass side panel
    rect(gx - 1, gy - 1, gw + 2, gh + 2, P["glow"]); rect(gx, gy, gw, gh, P["scr"])
    line(gx + 2, gy + 1, gx + 8, gy + 7, P["gray2"]); line(gx + 3, gy + 1, gx + 9, gy + 7, P["gray2"])   # glass glare
    box(gx + 3, gy + 3, 8, 8, P["gray"], P["gray3"], P["gray2"])                                     # CPU cooler
    a = frame * 0.3
    line(gx + 7, gy + 7, gx + 7 + round(math.cos(a) * 2), gy + 7 + round(math.sin(a) * 2), P["gray3"])
    for k in range(4): rect(gx + 15 + k * 3, gy + 3, 2, 10, P["red" if (frame // 4 + k) % 4 else "pnk"])   # RAM sticks
    text(gx + 1, gy + 15, "GTX970", P["grn"])
    cy = gy + 22                                                   # the card
    box(gx + 1, cy, 25, 12, P["gray3"], P["whtL"], P["gray"])
    rect(gx + 2, cy + 12, 23, 2, P["dgrn"]); rect(gx + 4, cy + 13, 8, 1, P["yel"])              # PCB + gold fingers
    ang = frame * (0.05 + g["util"] / 100 * 0.9)
    for fx in (gx + 7, gx + 19):
        circle(fx, cy + 6, 5, P["blk"]); circle(fx, cy + 6, 4, P["gray2"])
        for k in range(3):
            b = ang + k * 2 * math.pi / 3
            line(fx, cy + 6, fx + round(math.cos(b) * 4), cy + 6 + round(math.sin(b) * 4), P["gray3"])
        px(fx, cy + 6, P["blk"])
    box(gx + 1, gy + gh - 8, 25, 7, P["gray2D"], P["gray2"], P["blk"]); text(gx + 3, gy + gh - 7, "PSU", P["gray"])
    fx = x0 + w - 7                                                # front panel
    rect(fx, y0 + 2, 5, h - 4, P["gray2D"]); circle(fx + 2, y0 + 5, 1, P["led"] if frame % 12 else P["ledoff"])
    lit = round(g["util"] / 10)
    for k in range(10):
        rect(fx + 1, y0 + h - 7 - k * 4, 3, 2, P["led"] if k < lit and (frame + k) % 9 else P["ledoff"])
    rect(x0 + 2, y0 + h + 1, 5, 2, P["blk"]); rect(x0 + w - 7, y0 + h + 1, 5, 2, P["blk"])        # feet
    if g["temp"] >= 70:
        for k in range(4):
            px(x0 + 6 + k * 9 + (frame // 2 + k) % 3, y0 - 3 - (frame + k * 3) % 10, P["hot"])

def draw_pingpong(frame, players):
    x0, y = 196, 146
    shadow(x0 + 1, y + 13, 50, 3)
    rect(x0 + 3, y + 4, 2, 10, P["gray2"]); rect(x0 + 45, y + 4, 2, 10, P["gray2"]); rect(x0 + 24, y + 4, 2, 8, P["gray2D"])
    rect(x0 - 1, y - 1, 52, 6, P["blk"]); rect(x0, y, 50, 3, P["table"]); rect(x0, y + 3, 50, 1, P["tableD"])
    rect(x0, y, 50, 1, P["wht"]); rect(x0 + 24, y - 5, 2, 5, P["wht"]); rect(x0 + 24, y - 5, 2, 1, P["gray3"])
    if players == 2:
        t = (frame % 14) / 14; leg = (frame // 14) % 2
        xa, xb = x0 - 2, x0 + 52
        bx = xa + (xb - xa) * t if leg == 0 else xb - (xb - xa) * t
        by = y - 2 - math.sin(t * math.pi * 2 if t < 0.5 else (t - 0.5) * math.pi * 2) * 8
        px(round(bx), round(by), P["wht"]); px(round(bx), y - 1, P["tableD"])        # ball + its shadow

def draw_couch():
    x0, y0 = 260, 160
    shadow(x0 - 3, y0 + 13, 52, 4)
    box(x0, y0 - 6, 44, 8, P["couch2"], P["couch"], P["couch2D"])                  # back
    box(x0, y0, 44, 13, P["couch"], P["couchL"], P["couch2"])                       # seat
    rect(x0 + 22, y0 + 1, 1, 11, P["couch2"])                                       # two cushions
    for ax in (x0 - 4, x0 + 44): box(ax, y0 - 4, 4, 16, P["couch2"], P["couch"], P["couch2D"])
    box(x0 + 33, y0 - 4, 6, 5, P["yel"], P["yelL"], P["yelD"])                     # a pillow

def draw_coffee(frame):
    x0, y0 = 166, 100
    shadow(x0 - 1, y0 + 28, 14, 2)
    box(x0 - 1, y0 + 18, 12, 10, P["wood"], P["woodL"], P["woodD"])
    box(x0, y0, 10, 18, P["gray2"], P["gray"], P["gray2D"]); rect(x0 + 1, y0 + 2, 8, 4, P["blk"]); px(x0 + 7, y0 + 3, P["red"])
    rect(x0 + 2, y0 + 8, 6, 1, P["blk"]); rect(x0 + 3, y0 + 10, 4, 4, P["wht"]); rect(x0 + 6, y0 + 10, 1, 4, P["gray3"])
    for k in range(3): px(x0 + 4 + (frame // 3 + k) % 2, y0 + 8 - k * 2 - (frame % 3), P["steam"])

def draw_desk(i, x, y, busy, load, frame):
    shadow(x + 1, y + 13, 30, 2)
    rect(x - 1, y - 1, 32, 7, P["blk"]); rect(x, y, 30, 3, P["desk"]); rect(x, y, 30, 1, P["deskL"]); rect(x, y + 3, 30, 2, P["desk2"])
    rect(x + 1, y + 5, 2, 9, P["desk2"]); rect(x + 27, y + 5, 2, 9, P["desk2"])
    mx, my = x + 2, y - 10
    rect(mx, my, 13, 9, P["gray2"]); rect(mx + 1, my + 1, 11, 7, P["scr"]); rect(mx + 5, my + 9, 3, 1, P["gray2"])
    if busy:
        speed = 1 + int(load * 4)
        for k in range(3):
            ln = (frame * speed // 3 + k * 3 + i) % 9
            rect(mx + 2, my + 2 + k * 2, 2 + ln, 1, (P["code1"], P["code2"], P["code3"])[(k + i + frame * speed // 9) % 3])
    else:
        px(mx + 1 + (frame // 2 + i * 3) % 11, my + 1 + (frame // 3 + i) % 7, P["code2"])   # screensaver
    text(x + 13, y + 6, str(i), P["wood2"])            # thread number on the desk front

# ---------------------------------------------------------------- workers
STAND = ["..hhh..", ".hHhhh.", ".hssss.", ".seses.", ".sssss.", "..sss..", ".ttttt.", "tTtttTt",
         "s.TTT.s", "..ppp..", "..p.p..", ".kk.kk."]
WALK2 = STAND[:10] + [".p...p.", "kk...kk"]
SIT = ["..hhh..", ".hHhhh.", ".hssss.", ".seses.", ".sssss.", "..sss..", ".ttttt.", "tTTTTTt"]
SITLEGS = ["ppppppp", "ppp.ppp", "kk...kk"]

class Worker:
    def __init__(self, i):
        self.i = i; self.desk = DESKS[i]
        self.x, self.y = float(self.desk[0] + 18), float(self.desk[1])
        self.target, self.spot = None, None
        self.load = 0.0; self.busy = True; self.since = 0
        self.cmap = {"h": HAIR[i % len(HAIR)], "s": SKIN[(i * 3) % len(SKIN)], "e": P["blk"],
                     "t": SHIRT[i], "p": PANTS[i % len(PANTS)], "k": P["blk"],
                     "T": P[SHIRT_N[i] + "D"], "H": HAIRL[i % len(HAIR)]}
    def desk_pos(self): return (self.desk[0] + 18, self.desk[1])
    def at(self, pos): return abs(self.x - pos[0]) < 1 and abs(self.y - pos[1]) < 1
    def step(self):
        tgt = self.desk_pos() if self.busy else SPOTS.get(self.spot, self.desk_pos())
        dx, dy = tgt[0] - self.x, tgt[1] - self.y
        d = math.hypot(dx, dy)
        if d > 1:
            v = 2.0 if self.busy else 1.2
            self.x += dx / d * min(v, d); self.y += dy / d * min(v, d); return True
        self.x, self.y = tgt; return False

def draw_worker(w, frame, moving):
    x, y = round(w.x) - 3, round(w.y)
    if moving:
        sprite(x, y - 12, WALK2 if (frame // 2) % 2 else STAND, w.cmap, flip=w.x > (w.desk_pos()[0] if w.busy else SPOTS.get(w.spot, (0, 0))[0]))
    elif w.busy:
        sprite(x, y - 9, SIT, w.cmap)
        k = (frame * (1 + int(w.load * 5)) // 2 + w.i) % 2
        px(x + (1 if k else 2), y - 1, w.cmap["s"]); px(x + (5 if k else 4), y - 1, w.cmap["s"])
    elif w.spot in ("couch_a", "couch_b"):
        sprite(x, y - 17, SIT, w.cmap); sprite(x, y - 9, SITLEGS, w.cmap)
        if (frame // 10 + w.i) % 6 == 0: text(x + 6, y - 24 - (frame % 10) // 3, "Z", P["blu"])
    else:
        sprite(x, y - 12, STAND, w.cmap, flip=(w.spot == "pp_r"))
        act = spot_act(w.spot)
        if w.spot in ("pp_l", "pp_r"):
            if game_kind() == "pingpong":
                hx = x + (7 if w.spot == "pp_l" else -2)
                rect(hx, y - 6 - (frame // 7) % 2, 2, 3, P["red"])
            else:                                                       # arms up to throw / catch
                px(x + (7 if w.spot == "pp_l" else -1), y - 9 - (frame // 5) % 2, w.cmap["s"])
        elif act == "cone":
            rect(x + 6, y - 6, 1, 3, P["org"]); px(x + 6, y - 7, P["pnk"]); px(x + 7, y - 7, P["pnk"])
        elif act == "eat":
            rect(x + 5, y - 6, 3, 2, P["yel"]); px(x + 6, y - 6, P["red"] if frame % 12 < 9 else P["yel"])
        elif act == "read":
            rect(x + 5, y - 7, 3, 4, P["blu"]); px(x + 6, y - 6, P["wht"])
        elif act == "phone":
            rect(x + 6, y - 8, 1, 2, P["blk"]); px(x + 6, y - 8, P["code2"] if frame % 8 < 6 else P["blk"])
        elif w.spot == "coffee":
            rect(x + 6, y - 5, 2, 2, P["wht"]); px(x + 7, y - 7 - frame % 2, P["steam"])

# ---------------------------------------------------------------- speech bubbles
FONT_OK = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,:%/-!?=+'\"()#")
HERE = os.path.dirname(os.path.abspath(__file__))
MOMENTS = os.path.join(HERE, "..", "docs", "drafts", "funny-moments.md")
GEMMA = os.path.join(HERE, "office-quips.txt")
_quips = {"t": 0, "moments": [], "gemma": []}

def clean(s):
    s = s.upper().replace("’", "'").replace("“", '"').replace("”", '"').replace("…", "...").replace("—", "-")
    return "".join(c for c in s if c in FONT_OK).strip()

def quips():
    """Funny moments (bold titles and short quotes) from docs/drafts/funny-moments.md, plus Gemma's
    one-liners. Re-read every minute, so newly recorded moments show up on their own."""
    if time.time() - _quips["t"] > 60:
        _quips["t"] = time.time()
        try:
            md = open(MOMENTS, encoding="utf-8").read()
            got = [clean(t) for t in re.findall(r"\*\*(.+?)\*\*", md)]
            got += [clean(q) for q in re.findall(r'"([^"]{3,28})"', md)]
            _quips["moments"] = [g for g in got if 3 <= len(g) <= 60] or _quips["moments"]
        except OSError: pass
        try:
            _quips["gemma"] = [clean(l) for l in open(GEMMA, encoding="utf-8") if l.strip() and not l.startswith("#")]
        except OSError: pass
    return _quips["moments"], _quips["gemma"]

OFFICE = "/var/lib/llm-lab/office"   # status/ is written here; inbox/ holds messages from the chat's say_on_tv tool
_tv = {"m": 0.0}

def write_status(st, workers):
    """Publish the office's live numbers for the office_status tool (atomic rename)."""
    try:
        g, c = st["gpu"], st["chat"]
        d = dict(time=time.strftime("%Y-%m-%d %H:%M %Z"), cpu_temp_c=st["ctemp"], gpu_temp_c=g["temp"], gpu_util_pct=g["util"],
                 gpu_power_w=round(g["pw"]), vram_used_mib=g["mu"], vram_total_mib=g["mt"], ram_used_gib=round(st["ram"][0], 1),
                 workers_at_desks=sum(w.busy for w in workers), workers_on_break=sum(not w.busy for w in workers),
                 ping_pong=[w.i for w in workers if not w.busy and w.spot in ("pp_l", "pp_r")],
                 chat_model=c["model"] if c else "server off", chat_live=bool(c and c["busy"]), location=scene_name())
        tmp = OFFICE + "/status/.status.json"
        with open(tmp, "w") as f: json.dump(d, f)
        os.replace(tmp, OFFICE + "/status/status.json")
    except Exception: pass

def tv_message():
    """A new, recent message from the say_on_tv tool, or None."""
    f = OFFICE + "/inbox/tv.txt"
    try:
        m = os.stat(f).st_mtime
        if m == _tv["m"] or time.time() - m > 120: return None
        _tv["m"] = m
        return clean(open(f, encoding="utf-8", errors="replace").read())[:60] or None
    except OSError: return None

_art = {"m": 0.0, "px": None}

# ---- decorations chosen by Gemma (data only, never code): office/decor/decor.json, written by labs/phase10/decor/decorate.py
DECOR_SLOTS = {"on_gpu": (264, 31), "on_shelf": (214, 27), "wall_right": (300, 12), "wall_left": (6, 32), "floor_left": (6, 102), "floor_mid": (128, 101), "floor_right": (304, 102)}
DECOR_COLORS = {"k": "blk", "w": "wht", "r": "red", "g": "grn", "d": "dgrn", "b": "blu", "y": "yel", "o": "org", "p": "pur",
                "n": "brn", "c": "cyan", "s": "gray", "t": "gray3", "m": "pnk", "l": "plant", "a": "pot"}
_decor = {"m": 0.0, "items": [], "news": None}

def load_decor():
    f = OFFICE + "/decor/decor.json"
    try:
        m = os.stat(f).st_mtime
        if m == _decor["m"]: return
        _decor["m"] = m; items = []; old = {i["name"] for i in _decor["items"]}
        for it in json.load(open(f))[:6]:          # validate everything again: the file is data from a model
            g = it.get("grid")
            if (it.get("slot") in DECOR_SLOTS and isinstance(g, list) and len(g) == 12 and all(isinstance(r, str) and len(r) == 12
                    and set(r) <= set(DECOR_COLORS) | {"."} for r in g)):
                items.append({"slot": it["slot"], "grid": g, "name": clean(str(it.get("name", "")))[:24]})
        new = [i["name"] for i in items if i["name"] not in old]
        if new and _decor["items"] is not None and m and old: _decor["news"] = "GEMMA ADDED: " + new[0]
        elif new and not old: _decor["news"] = "GEMMA DECORATED!"
        _decor["items"] = items
    except (OSError, ValueError): pass

def draw_decor():
    load_decor()
    for it in _decor["items"]:
        x0, y0 = DECOR_SLOTS[it["slot"]]
        for y, row in enumerate(it["grid"]):
            for x, ch in enumerate(row):
                if ch != ".": px(x0 + x, y0 + y, P[DECOR_COLORS[ch]])

_morning = {"t": 0.0, "d": None}

def morning_lines():
    """Morning card (llm-morning.timer) lines for 6:30-10:30 am; the riddle answer only from 9 am."""
    now = time.localtime(); hr = now.tm_hour + now.tm_min / 60
    if not 6.5 <= hr < 10.5: return []
    if time.time() - _morning["t"] > 60:
        _morning["t"] = time.time()
        try: _morning["d"] = json.load(open(OFFICE + "/morning/morning.json"))
        except (OSError, ValueError): _morning["d"] = None
    d = _morning["d"]
    if not d or d.get("date") != time.strftime("%Y-%m-%d"): return []
    out = [clean(l)[:90] for l in d.get("lines", [])] + ["GOOD MORNING!"]
    r = d.get("riddle")
    if r: out.append(clean("RIDDLE: " + r["riddle"])[:100] if hr < 9 else clean(f"RIDDLE ANSWER: {r['answer']}!"))
    return [l for l in out if l]

_watch = {"t": 0.0, "d": None}

def draw_camera(frame):
    """Night watch (llm-watch.timer) as a security camera in the corner: green LED = all clear,
    blinking red = warnings, yellow = the watch has not reported for 40 minutes."""
    if time.time() - _watch["t"] > 10:
        _watch["t"] = time.time()
        try: _watch["d"] = json.load(open(OFFICE + "/status/watch.json"))
        except (OSError, ValueError): _watch["d"] = None
    d = _watch["d"]
    stale = not d or time.time() - d.get("t", 0) > 2400
    led = P["yel"] if stale else P["led"] if d.get("ok") else (P["red"] if frame % 6 < 3 else P["blk"])
    cx = 236                                                                           # inside the TV's visible area (overscan)
    rect(cx + 3, 6, 2, 4, P["gray2"]); rect(cx + 1, 6, 6, 1, P["gray2"])              # wall mount
    pan = round(math.sin(frame / 40) * 1.5)
    box(cx + pan, 10, 11, 5, P["gray3"], P["whtL"], P["gray"])                       # camera body
    rect(cx - 2 + pan, 11, 2, 3, P["blk"]); px(cx + 9 + pan, 12, led)                 # lens (looks into the office) + LED

def draw_painting():
    """A 32x20 painting under the window: the newest picture from the chat for 10 minutes after it is made,
    otherwise the gallery (art/gallery/*.rgb) rotating every 5 minutes."""
    f = OFFICE + "/art/latest.rgb"
    try:
        if time.time() - os.stat(f).st_mtime > 600:
            g = sorted(x for x in os.listdir(OFFICE + "/art/gallery") if x.endswith(".rgb"))
            if g: f = OFFICE + "/art/gallery/" + g[int(time.time() // 300) % len(g)]
    except OSError: pass
    try:
        m = (f, os.stat(f).st_mtime)
        if m != _art["m"]:
            d = open(f, "rb").read()
            if len(d) == 32 * 20 * 3:
                _art["px"] = [ART[min(4, (d[i] + 32) // 64) * 25 + min(4, (d[i + 1] + 32) // 64) * 5 + min(4, (d[i + 2] + 32) // 64)]
                              for i in range(0, len(d), 3)]
            _art["m"] = m
    except OSError: return
    if not _art["px"]: return
    x0, y0 = 34, 71
    rect(x0 - 2, y0 - 2, 36, 24, P["wood2"]); rect(x0 - 1, y0 - 1, 34, 22, P["yel"])
    for k, c in enumerate(_art["px"]): px(x0 + k % 32, y0 + k // 32, c)

def wrapped(s, n=24):
    out, cur = [], ""
    for wd in s.split():
        if len(cur) + len(wd) + (1 if cur else 0) > n: out.append(cur); cur = wd
        else: cur = (cur + " " + wd).strip()
    return (out + [cur])[:5]

def bubble(x, y, s):
    lines = wrapped(s)
    bw = max(len(l) for l in lines) * 4 + 5; bh = len(lines) * 7 + 4
    bx, by = max(10, min(W - 10 - bw, x - bw // 2)), y - bh - 6
    rect(bx - 1, by - 1, bw + 2, bh + 2, P["blk"]); rect(bx, by, bw, bh, P["wht"])
    for k in range(4): rect(x - 1 + k // 2, by + bh + k, 3 - k // 2 * 2 or 1, 1, P["blk"])
    for j, l in enumerate(lines): text(bx + 3, by + 3 + j * 7, l, P["ink"])

# ---------------------------------------------------------------- one frame
exec(open(os.path.join(HERE, "office_scenes.py")).read())   # locations (park, restaurant, ...); exec because the service runs python3 -I

def render(st, workers, frame, moving, quip):
    now = time.localtime()
    render_scene_back(st, now, frame)
    wk = work_kind()
    pp = sum(1 for w in workers if not w.busy and w.spot in ("pp_l", "pp_r") and w.at(SPOTS[w.spot]))
    seated = lambda w: w.busy and not moving[w.i]
    for w in workers:   # empty work spots and the back layer (bench backrests, chairs)
        if not seated(w): draw_work(wk, w.i, *w.desk, False, 0, frame, "front" if wk == "desk" else "back")
        else: draw_work(wk, w.i, *w.desk, True, w.load, frame, "back")
    if wk != "desk":
        for w in workers:
            if not seated(w): draw_work(wk, w.i, *w.desk, False, 0, frame, "front")
    # depth order: sorted by feet y; a seated worker gets the front of its work spot (desk, stove) drawn over the legs
    for w in sorted(workers, key=lambda w: w.y):
        draw_worker(w, frame, moving[w.i])
        if seated(w): draw_work(wk, w.i, *w.desk, True, w.load, frame, "front")
    draw_game(game_kind(), frame, pp)
    for w in sorted(workers, key=lambda w: w.y):   # people at the table stand in front of it
        if not w.busy and w.spot in ("pp_l", "pp_r") and not moving[w.i]: draw_worker(w, frame, False)
    if quip[0] and time.time() < quip[1] - 1:
        w = workers[quip[2]]; bubble(round(w.x), round(w.y) - (10 if seated(w) else 13), quip[0])
    wipe = _scn.get("wipe")
    if wipe is not None:                           # curtain: closes on the old place, opens on the new one
        k = frame - wipe
        if k >= 16: _scn["wipe"] = None
        else:
            c = (k + 1) * 10 if k < 8 else (16 - k) * 10
            rect(0, 0, c, H, P["blk"]); rect(W - c, 0, c, H, P["blk"])
            if k == 7: apply_scene(_scn["pending"])

SCENE_MIN, SCENE_MAX = 20 * 60, 40 * 60          # a new place every 20-40 minutes

def maybe_switch(frame, t0):
    load_scenes()
    fresh = _scn.pop("fresh", None)
    if fresh and _scn.get("wipe") is None:         # the set designer built a new place last night: go there first
        _scn["pending"] = fresh; _scn["wipe"] = frame; _scn["next"] = t0 + SCENE_MAX
        return "NEW PLACE BY QWEN: " + fresh["name"] + "! " + fresh.get("why", "")
    if _scn["next"] == 0: _scn["next"] = t0 + random.uniform(SCENE_MIN, SCENE_MAX); return None
    if t0 < _scn["next"] or _scn.get("wipe") is not None: return None
    _scn["next"] = t0 + random.uniform(SCENE_MIN, SCENE_MAX)
    sc = pick_scene()
    if sc is _scn["cur"]: return None
    _scn["pending"] = sc; _scn["wipe"] = frame
    return random.choice(["FIELD TRIP: ", "TEAM OUTING: ", "WE MOVED TO ", "NEW OFFICE: "]) + sc["name"] + "!"

# ---------------------------------------------------------------- main loop
def main():
    fb = FB()
    workers = [Worker(i) for i in range(8)]
    st = dict(gpu=gpu_stats(), ctemp=cpu_temp(), ram=ram_used(), chat=None)
    loads = cpu_loads(); last_stats = 0; frame = 0; quip = (None, 0, 0); was_active = False
    set_mode(KD_GRAPHICS)
    try:
        while True:
            t0 = time.time()
            active = active_vt() == "tty2"
            if active and not was_active: set_mode(KD_GRAPHICS); fb.invalidate()
            was_active = active
            if t0 - last_stats >= 1.0:
                last_stats = t0
                loads = cpu_loads(); st["ctemp"] = cpu_temp(); st["ram"] = ram_used()
                if frame % (FPS * 2) < FPS: st["gpu"] = gpu_stats(); st["chat"] = chat_stats(); MODEL[0] = st["chat"]["model"] if st["chat"] else "THE OFFICE"
                for w, l in zip(workers, loads):
                    w.load = 0.7 * w.load + 0.3 * l
                    want = w.load > 0.20
                    w.since = w.since + 1 if want != w.busy else 0
                    if w.since >= 3: w.busy, w.since = want, 0
                taken = {w.spot for w in workers if not w.busy and w.spot}
                for w in workers:
                    if w.busy: w.spot = None
                    elif w.spot is None:
                        w.spot = next((s for s in LEISURE_ORDER if s not in taken), "plant"); taken.add(w.spot)
                # keep the ping pong table full: pull a lone couch/window sitter over
                idle = [w for w in workers if not w.busy]
                if any(w.spot == "pp_l" for w in idle) and not any(w.spot == "pp_r" for w in idle):
                    other = next((w for w in idle if w.spot not in ("pp_l",)), None)
                    if other: other.spot = "pp_r"
                write_status(st, workers)
                msg = tv_message() or maybe_switch(frame, t0)
                if not msg and _decor["news"]: msg, _decor["news"] = _decor["news"], None
                if msg: quip = (msg, t0 + 20, random.randrange(8))
                if quip[1] < t0:
                    g = st["gpu"]
                    if st["chat"] and st["chat"]["busy"] and random.random() < 0.6:
                        s = random.choice(["A HUMAN IS TYPING!", "NEW CHAT, LOOK SHARP!", "CUSTOMER AT THE DESK!", "TOKENS GOING OUT!"])
                    elif g["temp"] >= 75: s = "TOASTY IN HERE!"
                    elif idle and len(idle) == 8 and random.random() < 0.5: s = "PING PONG BREAK!"
                    elif not idle and random.random() < 0.5: s = "CRUNCHING TOKENS..."
                    elif (ml := morning_lines()) and random.random() < 0.5: s = random.choice(ml)
                    else:
                        mom, gem = quips()
                        pool = mom if (mom and (random.random() < 0.4 or not gem)) else gem
                        s = random.choice(pool) if pool else "APPLEFLAP."
                    quip = (s, t0 + 7 + len(s) / 12, random.randrange(8))     # long lines stay up longer
            if not active:
                time.sleep(0.5); continue
            moving = {w.i: w.step() for w in workers}
            render(st, workers, frame, moving, quip)
            if build_chunks(): fb.invalidate()
            fb.blit()
            frame += 1
            time.sleep(max(0.0, 1 / FPS - (time.time() - t0)))
    finally:
        set_mode(KD_TEXT)

if __name__ == "__main__":
    if "--png" in sys.argv:          # render one frame to a PNG for previewing (no framebuffer needed)
        import zlib, struct
        workers = [Worker(i) for i in range(8)]
        for k, w in enumerate(workers):
            w.busy = k < 4; w.load = 0.8 if w.busy else 0
        idle_spots = iter(LEISURE_ORDER)
        for w in workers:
            if not w.busy: w.spot = next(idle_spots); w.x, w.y = SPOTS[w.spot]
        st = dict(gpu=dict(temp=58, util=85, mu=2900, mt=4096, pw=115.0), ctemp=62, ram=(9.8, 15.1), chat=dict(model="QWEN 35B", tps=17.6, busy=False))
        if "--scene" in sys.argv: apply_scene(pick_scene(sys.argv[sys.argv.index("--scene") + 1]))
        frame = int(sys.argv[sys.argv.index("--frame") + 1]) if "--frame" in sys.argv else 5
        render(st, workers, frame, {w.i: False for w in workers}, ("APPLEFLAP.", time.time() + 60, 5))
        sc = 3
        raw = b"".join(b"\x00" + b"".join(bytes(RGB[cv[y * W + x]]) * sc for x in range(W)) * 1 for y in range(H) for _ in range(sc))
        def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W * sc, H * sc, 8, 2, 0, 0, 0)) + \
              chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
        open(sys.argv[sys.argv.index("--png") + 1], "wb").write(png)
    else:
        main()
