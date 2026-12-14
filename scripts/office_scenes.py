# llm-lab PIXEL OFFICE: locations ("scenes"). Loaded by pixel-office.py with exec(), so it shares its drawing
# primitives (px, rect, box, line, circle, sprite, text, shadow, P, RGB, ...).
#
# A scene is DATA (JSON), never code: it picks a backdrop, a theme and one prop for each fixed slot from the
# library below. The slots reuse the office's proven layout, so every location stays tidy and every live stat
# keeps its meaning:
#   work  : 8 spots, the same two rows as the office desks   (busy CPU threads sit here)
#   hangout: game (2 players), seat (2), snack (1), 3 standing spots (idle threads)
#   stats : board (temps/power/RAM/chat), vram (1 item per 128 MiB, red above 3.4 GB), gpu (load + temperature)
#   wall/sky slots W1, W2 and back slots L1..L3 for scenery
# Built-in scenes: office-scenes/*.json in the repo. Nightly scenes from the set designer: /var/lib/llm-lab/office/scenes.

for _n, _c in [("hill1", (96, 150, 96)), ("hill2", (70, 120, 80)), ("water", (70, 140, 220)), ("waterL", (150, 200, 245)),
               ("chalk", (40, 70, 56)), ("fire", (255, 180, 40))]:
    col(_n, _c)
assert len(RGB) <= 256

# ---------------------------------------------------------------- themes
THEME_COLORS = {"cream": (214, 196, 160), "sage": (170, 190, 150), "brick": (150, 72, 58), "navy": (56, 66, 104),
                "peach": (232, 182, 150), "mint": (170, 218, 190), "gray": (150, 150, 160), "teal": (60, 140, 140),
                "lavender": (180, 162, 210), "butter": (238, 220, 140), "wood": (150, 102, 64), "darkwood": (100, 66, 40),
                "white": (232, 232, 228), "slate": (92, 96, 108), "terracotta": (190, 102, 70), "rose": (220, 150, 160)}
GROUNDS = {"grass": [(92, 168, 80), (74, 146, 66), (112, 188, 96)], "sand": [(226, 202, 142), (206, 182, 122), (240, 222, 168)],
           "snow": [(236, 240, 250), (206, 216, 236), (250, 252, 255)], "plaza": [(172, 166, 160), (146, 140, 134), (192, 186, 180)]}
THEMED = ["wall", "wall2", "base", "floor", "floor2", "floor3"]
_DEFAULT_RGB = {n: RGB[P[n]] for n in THEMED + ["wallD", "wallL", "floorD", "floorL"]}
dk = lambda c, f=0.62: tuple(int(v * f) for v in c)
lt = lambda c: tuple(min(255, int(v * 1.18 + 22)) for v in c)

def set_theme(sc):
    """Re-tint the wall/floor palette entries for a scene (the office keeps its own colors)."""
    if sc["kind"] == "office":
        for n, c in _DEFAULT_RGB.items(): RGB[P[n]] = c
        return
    t = sc.get("theme", {})
    if sc["kind"] == "outdoor":
        g = GROUNDS[t.get("ground", "grass")]
        wall = (120, 175, 240)
        cols = [wall, wall, dk(g[0], .8), g[0], g[1], g[2]]
    else:
        wall = THEME_COLORS[t.get("wall", "cream")]; fl = THEME_COLORS[t.get("floor", "wood")]
        cols = [wall, dk(wall, .9), dk(fl, .7), fl, dk(fl, .86), lt(fl)]
    for n, c in zip(THEMED, cols): RGB[P[n]] = c
    RGB[P["wallD"]], RGB[P["wallL"]] = dk(cols[0]), lt(cols[0])
    RGB[P["floorD"]], RGB[P["floorL"]] = dk(cols[3]), lt(cols[3])

# ---------------------------------------------------------------- backdrops
def draw_sky_full(now, frame, top, bottom):
    hr = now.tm_hour + now.tm_min / 60
    RGB[P["sky"]] = sky_color(hr); RGB[P["sky2"]] = tuple(min(255, c + 30) for c in RGB[P["sky"]])
    rect(0, top, W, bottom - top, P["sky"]); rect(0, top, W, (bottom - top) // 3, P["sky2"])
    if hr < 6 or hr >= 19.5:
        for i, (sx, sy) in enumerate(STARS):
            if (frame // 4 + i) % 7: px(sx * 4 % W, top + (sy - 17) % (bottom - top), P["star"])
        circle(300, top + 12, 6, P["moon"]); circle(302, top + 10, 5, P["sky"])
    else:
        f = (hr - 6) / 13.5
        circle(int(10 + f * 300), int(bottom - 6 - math.sin(f * math.pi) * (bottom - top - 14)), 6, P["sun"])
    for k in range(3):
        cx = int((now.tm_min * 60 + now.tm_sec) / 8 + k * 113) % (W + 40) - 20
        for dx, dy, r in ((0, 0, 3), (4, -2, 4), (9, 0, 3)):
            circle(cx + dx, top + 10 + k * 9 + dy, r, P["cloud"])

def draw_horizon(kind, frame, now):
    y0 = FLOOR_Y
    if kind == "hills":
        for x in range(W):
            h1 = int(14 + 8 * math.sin(x / 37) + 5 * math.sin(x / 13 + 1)); rect(x, y0 - h1, 1, h1, P["hill1"])
            h2 = int(7 + 5 * math.sin(x / 23 + 2)); rect(x, y0 - h2, 1, h2, P["hill2"])
    elif kind == "city":
        night = now.tm_hour < 7 or now.tm_hour >= 18
        x = 0; k = 0
        while x < W:
            bw = 10 + (k * 7) % 14; bh = 14 + (k * 13) % 26
            rect(x, y0 - bh, bw, bh, P["gray2"]); rect(x, y0 - bh, bw, 1, P["gray"])
            for wy in range(y0 - bh + 3, y0 - 2, 4):
                for wx in range(x + 2, x + bw - 2, 3):
                    if night and (wx * 7 + wy * 3 + k) % 5 == 0: px(wx, wy, P["yel"])
            x += bw + 1; k += 1
    elif kind == "sea":
        rect(0, y0 - 12, W, 12, P["water"]); rect(0, y0 - 12, W, 1, P["waterL"])
        for k in range(14): px((k * 23 + frame // 2) % W, y0 - 10 + (k * 5) % 9, P["waterL"])
        sx = (frame // 3) % (W + 30) - 15; rect(sx, y0 - 17, 1, 5, P["wht"]); rect(sx - 3, y0 - 13, 8, 2, P["wood"])   # little boat
    elif kind == "forest":
        for x in range(0, W, 7):
            h = 12 + (x * 13) % 11
            for j in range(h): rect(x + 3 - j // 4, y0 - h + j, 1 + j // 2, 1, P["hill2"])
    rect(0, y0 - 1, W, 1, P["floor2"])

def draw_ground(kind, frame):
    rect(0, FLOOR_Y, W, H - FLOOR_Y, P["floor"])
    for k in range(180):
        x = (k * 97) % W; y = FLOOR_Y + 2 + (k * 53) % (H - FLOOR_Y - 2)
        if kind in ("grass",): px(x, y, P["floor2"]); px(x + 1, y - 1, P["floor2"])
        elif kind == "sand": px(x, y, P["floor2" if k % 2 else "floor3"])
        elif kind == "snow": px(x, y, P["floor2"] if k % 3 else P["floor3"])
        elif kind == "plaza" and k < 1: pass
    if kind == "plaza":
        for y in range(FLOOR_Y + 8, H, 10): rect(0, y, W, 1, P["floor2"])
        for y in range(FLOOR_Y, H, 10):
            for x in range((y // 10) % 2 * 10, W, 20): rect(x, y, 1, 10, P["floor2"])
    # a path through the hangout area
    for y in range(FLOOR_Y + 1, H):
        x0 = 168 + (y - FLOOR_Y) // 3
        rect(x0, y, 22, 1, P["floor3"] if kind != "snow" else P["floor2"])

def draw_outdoor(sc, now, frame):
    draw_sky_full(now, frame, 0, FLOOR_Y)
    draw_horizon(sc.get("theme", {}).get("horizon", "hills"), frame, now)
    draw_ground(sc.get("theme", {}).get("ground", "grass"), frame)

def draw_indoor(sc, now, frame):
    t = sc.get("theme", {})
    rect(0, 0, W, FLOOR_Y, P["wall"])
    pat = t.get("wall_pattern", "stripes")
    if pat == "stripes":
        for x in range(0, W, 16): rect(x, 0, 1, FLOOR_Y, P["wall2"])
    elif pat == "brick":
        for y in range(4, FLOOR_Y, 6):
            rect(0, y, W, 1, P["wall2"])
            for x in range((y // 6) % 2 * 6, W, 12): rect(x, y - 5, 1, 5, P["wall2"])
    elif pat == "panels":
        rect(0, 62, W, FLOOR_Y - 62, P["wall2"]); rect(0, 61, W, 2, P["wallL"])
        for x in range(8, W, 24): rect(x, 66, 14, FLOOR_Y - 72, P["wall"])
    elif pat == "tiles":
        for y in range(0, FLOOR_Y, 10): rect(0, y, W, 1, P["wall2"])
        for x in range(0, W, 10): rect(x, 0, 1, FLOOR_Y, P["wall2"])
    rect(0, 0, W, 2, P["wallD"]); rect(0, FLOOR_Y - 3, W, 3, P["base"]); rect(0, FLOOR_Y - 4, W, 1, P["wallD"])
    rect(0, FLOOR_Y, W, H - FLOOR_Y, P["floor"])
    fl = t.get("floor_pattern", "planks")
    if fl == "planks":
        for y in range(FLOOR_Y + 6, H, 8):
            rect(0, y, W, 1, P["floor2"])
            for x in range((y * 37) % 48, W, 48): rect(x, y - 7, 1, 7, P["floor2"])
    elif fl == "checker":
        for y in range(FLOOR_Y, H, 8):
            for x in range(((y - FLOOR_Y) // 8) % 2 * 8, W, 16): rect(x, y, 8, 8, P["floor3"])
    elif fl == "tiles":
        for y in range(FLOOR_Y, H, 12): rect(0, y, W, 1, P["floor2"])
        for x in range(0, W, 12): rect(x, FLOOR_Y, 1, H - FLOOR_Y, P["floor2"])
    elif fl == "carpet":
        for k in range(400): px((k * 89) % W, FLOOR_Y + (k * 41) % (H - FLOOR_Y), P["floor2"])

# ---------------------------------------------------------------- props (each draws itself at a slot's anchor)
# Wall/sky slots: W1 = (18, 14) area 64x48, W2 = (88, 14) area 28x28. Back slots stand on the back line (y = 100):
# L1 x 2..38, L2 x 40..76, L3 x 80..116 (anchor = left edge, bottom).
def p_window(x, y, frame, now):
    box(x, y, 60, 42, P["wood"], P["woodL"], P["woodD"]); rect(x + 2, y + 2, 56, 38, P["sky"]); rect(x + 2, y + 2, 56, 10, P["sky2"])
    hr = now.tm_hour + now.tm_min / 60
    if 6 <= hr < 19.5: circle(x + 12 + int((hr - 6) / 13.5 * 36), y + 14, 4, P["sun"])
    else: circle(x + 44, y + 10, 4, P["moon"])
    rect(x + 29, y + 2, 2, 38, P["wood"]); rect(x + 2, y + 20, 56, 2, P["wood"]); rect(x - 2, y + 42, 64, 3, P["wood2"])

def p_clock(x, y, frame, now):
    cx, cy = x + 12, y + 12
    circle(cx, cy, 11, P["blk"]); circle(cx, cy, 10, P["wht"])
    for k in range(12): px(cx + round(math.sin(k * math.pi / 6) * 8), cy - round(math.cos(k * math.pi / 6) * 8), P["ink"])
    ah = (now.tm_hour % 12 + now.tm_min / 60) * math.pi / 6; am = now.tm_min * math.pi / 30
    line(cx, cy, cx + round(math.sin(ah) * 5), cy - round(math.cos(ah) * 5), P["ink"])
    line(cx, cy, cx + round(math.sin(am) * 8), cy - round(math.cos(am) * 8), P["ink"])

def p_neon(x, y, frame, now):
    on = (frame // 3) % 23 != 0
    box(x, y + 4, 26, 14, P["blk"], P["gray2"], P["blk"])
    text(x + 2, y + 9, "OPEN" if (x // 10) % 2 else "EAT!", P["pnk"] if on else P["pur"])
    if on: rect(x - 1, y + 19, 28, 1, P["pnkD"])

def p_menu(x, y, frame, now):
    box(x, y, 26, 26, P["chalk"], P["wood"], P["woodD"])
    for k, w in enumerate((16, 12, 18, 10)): rect(x + 4, y + 5 + k * 5, w, 1, P["wht"]); px(x + 22, y + 5 + k * 5, P["yel"])

def p_plates(x, y, frame, now):
    for k in range(3):
        circle(x + 5 + k * 9, y + 10, 4, P["wht"]); circle(x + 5 + k * 9, y + 10, 2, P["blu" if k % 2 else "red"])

def p_tv(x, y, frame, now):
    box(x, y + 2, 26, 18, P["blk"], P["gray2"], P["blk"]); rect(x + 2, y + 4, 22, 14, P["scr"])
    for k in range(3): rect(x + 4, y + 6 + k * 4, 4 + (frame + k * 5) % 14, 1, (P["code1"], P["code2"], P["code3"])[k])

def p_painting(x, y, frame, now):
    box(x, y, 34, 24, P["yel"], P["yelL"], P["yelD"]); rect(x + 2, y + 2, 30, 20, P["sky2"])
    for k in range(30): rect(x + 2 + k, y + 14 + int(3 * math.sin(k / 4)), 1, 8 - int(3 * math.sin(k / 4)), P["hill2"])
    circle(x + 24, y + 8, 3, P["sun"])

def p_kite(x, y, frame, now):
    kx = x + 30 + int(8 * math.sin(frame / 20)); ky = y + 8 + int(4 * math.sin(frame / 13))
    for j in range(5): rect(kx - j, ky + j, 2 * j + 1, 1, P["red"] if j < 3 else P["yel"])
    for j in range(4): rect(kx - 3 + j, ky + 5 + j, 1, 1, P["yel"] if j % 2 else P["red"])
    line(kx, ky + 9, x + 40, y + 60, P["gray3"])

def p_balloon(x, y, frame, now):
    bx = x + 30 + int(10 * math.sin(frame / 60)); by = y + 10 + int(3 * math.sin(frame / 25))
    circle(bx, by, 8, P["org"]); rect(bx - 1, by - 8, 2, 16, P["yel"]); rect(bx - 5, by - 5, 1, 10, P["red"]); rect(bx + 4, by - 5, 1, 10, P["red"])
    line(bx - 4, by + 7, bx - 2, by + 12, P["brn"]); line(bx + 4, by + 7, bx + 2, by + 12, P["brn"]); box(bx - 3, by + 12, 6, 4, P["wood"], P["woodL"], P["woodD"])

def p_birds(x, y, frame, now):
    for k in range(4):
        bx = (x + k * 9 + frame // 2) % (W + 20) - 10; by = y + 10 + k % 2 * 4 + int(2 * math.sin(frame / 5 + k))
        up = (frame // 3 + k) % 2
        px(bx - 1, by - up, P["ink"]); px(bx, by, P["ink"]); px(bx + 1, by - up, P["ink"])

def p_plane(x, y, frame, now):
    bx = (frame * 2) % (W + 60) - 30; by = y + 6
    rect(bx, by, 12, 2, P["wht"]); rect(bx + 3, by - 2, 3, 6, P["gray3"]); rect(bx, by - 2, 2, 2, P["red"])
    for k in range(10): px(bx - 3 - k * 3, by + 1, P["cloud"])

def p_tree(x, y, frame, now):
    shadow(x + 4, y, 30, 3)
    rect(x + 15, y - 16, 5, 16, P["wood2"]); rect(x + 15, y - 16, 1, 16, P["wood"])
    sway = int(math.sin(frame / 30 + x) * 1)
    for cx, cy, r in ((17, 26, 11), (10, 21, 7), (25, 21, 7), (17, 16, 7)):
        circle(x + cx + sway, y - cy, r, P["dgrn"])
    for cx, cy, r in ((15, 28, 7), (9, 22, 4), (22, 24, 5)): circle(x + cx + sway, y - cy, r, P["plant"])
    for k in range(6): px(x + 8 + (k * 7) % 20 + sway, y - 30 + (k * 5) % 14, P["plantL"])

def p_pine(x, y, frame, now):
    shadow(x + 6, y, 24, 3); rect(x + 16, y - 6, 4, 6, P["wood2"])
    for j in range(30):
        w = 2 + (j % 10) + j // 3; rect(x + 18 - w // 2, y - 36 + j, w, 1, P["hill2"] if (j % 10) < 7 else P["dgrn"])
    if (frame // 20) % 2 == 0: px(x + 18, y - 37, P["yel"])

def p_bush(x, y, frame, now):
    shadow(x + 4, y, 30, 2)
    for cx, r in ((10, 7), (19, 8), (28, 6)): circle(x + cx, y - 6, r, P["dgrn"])
    for cx, r in ((9, 4), (19, 5)): circle(x + cx, y - 8, r, P["plant"])
    for k in range(4): px(x + 6 + k * 7, y - 9 + k % 2 * 3, P["pnk"] if k % 2 else P["yel"])

def p_lamp(x, y, frame, now):
    rect(x + 17, y - 40, 2, 40, P["gray2"]); box(x + 13, y - 44, 10, 5, P["gray2"], P["gray"], P["blk"])
    night = now.tm_hour < 7 or now.tm_hour >= 18
    rect(x + 15, y - 40, 6, 2, P["yel"] if night else P["gray3"])
    if night:
        for k in range(4): rect(x + 13 - k, y - 38 + k * 2, 10 + 2 * k, 1, P["sun"]) if k < 2 else None
    rect(x + 14, y - 2, 8, 2, P["gray2"])

def p_pond(x, y, frame, now):
    for j in range(10):
        w = 36 - abs(j - 5) * 3; rect(x + 18 - w // 2, y - 11 + j, w, 1, P["water"])
    rect(x + 8, y - 9, 10, 1, P["waterL"])
    dx = int(6 * math.sin(frame / 25)); rect(x + 14 + dx, y - 8, 4, 2, P["wht"]); px(x + 18 + dx, y - 9, P["wht"]); px(x + 19 + dx, y - 9, P["org"])

def p_fence(x, y, frame, now):
    for k in range(5): box(x + k * 8, y - 14, 3, 14, P["wht"], P["whtL"], P["gray3"])
    rect(x, y - 11, 38, 2, P["wht"]); rect(x, y - 5, 38, 2, P["wht"])

def p_rock(x, y, frame, now):
    shadow(x + 6, y, 26, 2)
    for j in range(10): rect(x + 10 - j // 2, y - 10 + j, 14 + j, 1, P["gray"] if j > 2 else P["gray3"])

def p_palm(x, y, frame, now):
    for j in range(34): rect(x + 16 + int(math.sin(j / 9) * 3), y - j, 4, 1, P["wood"] if j % 4 else P["wood2"])
    tx = x + 18 + int(math.sin(34 / 9) * 3); sway = int(math.sin(frame / 25) * 1)
    for a in (-2.6, -2.0, -1.2, -0.5, 0.0):
        for r in range(14): px(tx + sway + int(math.cos(a) * r), y - 35 + int(math.sin(a) * r * 0.5) + r * r // 40, P["plant"])
    circle(tx, y - 33, 2, P["brn"])

def p_snowman(x, y, frame, now):
    circle(x + 18, y - 7, 7, P["wht"]); circle(x + 18, y - 18, 5, P["wht"]); circle(x + 18, y - 26, 4, P["wht"])
    px(x + 17, y - 27, P["blk"]); px(x + 19, y - 27, P["blk"]); rect(x + 20, y - 26, 3, 1, P["org"])
    rect(x + 14, y - 31, 8, 2, P["blk"]); rect(x + 16, y - 35, 4, 4, P["blk"])

def p_fridge(x, y, frame, now):
    shadow(x + 8, y, 22, 2); box(x + 8, y - 34, 20, 34, P["wht"], P["whtL"], P["gray3"])
    rect(x + 8, y - 22, 20, 1, P["gray3"]); rect(x + 24, y - 30, 1, 6, P["gray"]); rect(x + 24, y - 18, 1, 8, P["gray"])
    rect(x + 11, y - 31, 4, 3, P["yel"]); rect(x + 16, y - 29, 3, 3, P["pnk"])        # magnets

def p_arcade(x, y, frame, now):
    shadow(x + 8, y, 22, 2); box(x + 8, y - 38, 20, 38, P["pur"], P["purL"], P["purD"])
    rect(x + 10, y - 34, 16, 12, P["blk"])
    bx = x + 11 + (frame // 2) % 12; rect(bx, y - 26, 2, 2, P["yel"]); px(x + 12 + (frame // 5) % 10, y - 32, P["red"])
    rect(x + 10, y - 20, 16, 4, P["gray2"]); px(x + 13, y - 19, P["red"]); px(x + 20, y - 19, P["blu"])
    text(x + 10, y - 13, "LLM", P["yel"])

def p_vending(x, y, frame, now):
    shadow(x + 8, y, 22, 2); box(x + 8, y - 36, 20, 36, P["red"], P["redL"], P["redD"])
    rect(x + 10, y - 33, 12, 22, P["glass"])
    for r in range(4):
        for c in range(3): rect(x + 11 + c * 4, y - 32 + r * 5, 3, 3, (P["blu"], P["yel"], P["grn"])[(r + c) % 3])
    rect(x + 23, y - 30, 3, 6, P["gray2"]); rect(x + 11, y - 8, 10, 3, P["blk"])

def p_aquarium(x, y, frame, now):
    box(x + 2, y - 10, 32, 10, P["wood"], P["woodL"], P["woodD"])
    box(x + 2, y - 30, 32, 20, P["water"], P["waterL"], P["blu"])
    for k in range(3):
        fx = x + 4 + (frame // (2 + k) + k * 9) % 26; fy = y - 26 + k * 5
        rect(fx, fy, 3, 2, (P["org"], P["yel"], P["pnk"])[k]); px(fx - 1 if (frame // (2 + k)) % 2 else fx + 3, fy, P["org"])
    for k in range(3): px(x + 8 + k * 9, y - 12 - (frame + k * 7) % 16, P["waterL"])

def p_bigplant(x, y, frame, now):
    shadow(x + 10, y, 18, 2)
    for i, (dx, dy) in enumerate([(-6, -14), (0, -22), (6, -16), (9, -8), (-9, -7), (3, -19), (-3, -18)]):
        line(x + 18, y - 9, x + 18 + dx, y - 9 + dy, P["plantD"] if i % 2 else P["plant"]); px(x + 18 + dx, y - 10 + dy, P["plantL"])
    box(x + 12, y - 9, 12, 9, P["pot"], P["potL"], P["potD"])

def p_jukebox(x, y, frame, now):
    shadow(x + 8, y, 22, 2); box(x + 8, y - 32, 20, 32, P["wood"], P["woodL"], P["woodD"])
    circle(x + 18, y - 24, 7, P["org"]); circle(x + 18, y - 24, 5, P["yel"])
    for k in range(3): rect(x + 11, y - 14 + k * 3, 14, 1, (P["red"], P["grn"], P["blu"])[(k + frame // 4) % 3])
    if (frame // 6) % 2: text(x + 26, y - 38 + (frame // 3) % 4, "#", P["pur"])

WALL_PROPS = {"window": p_window, "clock": p_clock, "neon": p_neon, "menu": p_menu, "plates": p_plates, "tv": p_tv, "painting": p_painting}
SKY_PROPS = {"kite": p_kite, "balloon": p_balloon, "birds": p_birds, "plane": p_plane}
BACK_OUT = {"tree": p_tree, "pine": p_pine, "bush": p_bush, "lamp": p_lamp, "pond": p_pond, "fence": p_fence, "rock": p_rock,
            "palm": p_palm, "snowman": p_snowman}
BACK_IN = {"fridge": p_fridge, "arcade": p_arcade, "vending": p_vending, "aquarium": p_aquarium, "bigplant": p_bigplant, "jukebox": p_jukebox}

# ---------------------------------------------------------------- stat props (live data)
def draw_board(kind, st, name):
    g, chat = st["gpu"], st["chat"]
    rows = [("CPU", f"{st['ctemp']}C", "blu"), ("GPU", f"{g['temp']}C {g['util']}%", "red"), ("PWR", f"{g['pw']:.0f}W", "org"),
            ("RAM", f"{st['ram'][0]:.1f}G", "pur"), ("CHAT", "OFF" if chat is None else ("LIVE!" if chat["busy"] else f"{chat['tps']:.1f}T/S"), "dgrn")]
    if kind == "sign":                       # outdoor: wooden sign on posts, the name on a plank on top
        rect(126, 30, 3, 70, P["wood2"]); rect(175, 30, 3, 70, P["wood2"])
        box(118, 22, 68, 11, P["wood"], P["woodL"], P["woodD"]); text(152 - len(name) * 2, 25, name, P["yel"])
        box(120, 36, 64, 50, P["woodL"], P["whtL"], P["wood"])
        ink = {"blu": "blu", "red": "redD", "org": "orgD", "pur": "purD", "dgrn": "dgrn"}
        for i, (k, v, c) in enumerate(rows): text(124, 40 + i * 9, k, P[ink[c]]); text(145, 40 + i * 9, v, P["ink"])
        shadow(124, 100, 58, 2)
    elif kind == "chalkboard":
        box(120, 10, 64, 20, P["wood"], P["woodL"], P["woodD"]); text(152 - len(name) * 2, 17, name, P["yel"])
        box(120, 36, 64, 54, P["chalk"], P["wood"], P["woodD"])
        for i, (k, v, c) in enumerate(rows):
            text(124, 41 + i * 9, k, P[c + "L"] if c + "L" in P else P["wht"]); text(145, 41 + i * 9, v, P["wht"])
        rect(130, 89, 6, 1, P["wht"]); rect(140, 89, 4, 1, P["yel"])
    else:                                    # whiteboard + a poster with the name
        box(120, 10, 64, 20, P["pur"], P["purL"], P["purD"]); text(152 - len(name) * 2, 17, name, P["yel"])
        draw_whiteboard(st)

def draw_vram_items(kind, g, frame):
    """1 item per 128 MiB (32 = 4 GiB); from item 27 (3.4 GiB, the slow segment) they turn red."""
    n = round(g["mu"] / 128)
    if kind == "shelf": return draw_bookshelf(g, frame)
    x0, y0 = 204, 40
    if kind == "spices":
        box(x0, y0, 32, 58, P["wood"], P["woodL"], P["woodD"]); rect(x0 + 2, y0 + 1, 28, 7, P["wood2"]); text(x0 + 8, y0 + 2, "VRAM", P["yel"])
        rect(x0 + 2, y0 + 9, 28, 47, P["wood2D"])
        for s in range(4):
            sy = y0 + 54 - s * 12; rect(x0 + 1, sy, 30, 2, P["wood"])
            for b in range(8):
                i = s * 8 + b
                if i >= n: break
                c = "hot" if i >= 27 else ("red", "grn", "yel", "org", "wht", "brn", "pnk", "cyan")[i % 8]
                rect(x0 + 4 + b * 3, sy - 7, 2, 7, P["glass"]); rect(x0 + 4 + b * 3, sy - 5, 2, 5, P[c]); rect(x0 + 4 + b * 3, sy - 8, 2, 1, P["gray2"])
        shadow(x0, y0 + 59, 36, 3)
    elif kind == "flowers":
        box(x0 - 2, 76, 36, 22, P["brn"], P["wood"], P["wood2D"]); text(x0 + 8, 92, "VRAM", P["yel"])
        for i in range(32):
            fx = x0 + 1 + (i % 8) * 4; fy = 88 - (i // 8) * 3
            if i < n:
                h = 3 + (i * 5) % 3; rect(fx + 1, fy - h, 1, h, P["plant"])
                c = P["hot"] if i >= 27 else P[("red", "yel", "pnk", "pur", "wht", "org")[i % 6]]
                px(fx + 1, fy - h - 1, c); px(fx, fy - h, c); px(fx + 2, fy - h, c)
                if i >= 27 and (frame // 3 + i) % 4 == 0: px(fx + 1, fy - h - 2, P["yel"])
            else: px(fx + 1, fy - 1, P["plantD"])
        shadow(x0 - 2, 99, 40, 2)

def draw_gpu_thing(kind, g, frame):
    """GPU load drives motion (fans, fire, water), temperature drives the glow."""
    if kind == "tower": return draw_gpu(g, frame)
    x0, y0 = 256, 44; util = g["util"] / 100
    hot = min(1.0, max(0.0, (g["temp"] - 40) / 45))
    RGB[P["glow"]] = (int(60 + 195 * hot), int(120 - 60 * hot), int(255 - 215 * hot))
    if kind == "oven":
        shadow(x0 - 2, 99, 46, 3)
        box(x0, y0 + 30, 40, 24, P["gray2"], P["gray"], P["gray2D"])
        for j in range(26):
            w = int(math.sqrt(max(0, 26 * 26 - (26 - j) ** 2)) * 0.8); rect(x0 + 20 - w, y0 + 4 + j, 2 * w, 1, P["pot"] if (j // 3 + (j % 2)) % 4 else P["potD"])
        rect(x0 + 30, y0 - 6, 5, 12, P["potD"])
        for k in range(3): px(x0 + 32 + (frame // 4 + k) % 3 - 1, y0 - 8 - k * 3 - frame % 3, P["steam"])
        box(x0 + 10, y0 + 18, 20, 12, P["blk"], P["glow"], P["blk"])
        fl = 2 + int(util * 8)
        for k in range(6):
            h = max(1, fl - (k * 3 + frame) % 4); rect(x0 + 12 + k * 3, y0 + 29 - h, 2, h, P["fire"] if k % 2 else P["org"])
        text(x0 + 4, y0 + 46, "GPU", P["yel"]); text(x0 + 20, y0 + 46, f"{g['util']}%", P["wht"])
    elif kind == "fountain":
        shadow(x0 - 4, 99, 48, 3)
        box(x0, y0 + 40, 40, 14, P["gray3"], P["whtL"], P["gray"]); rect(x0 + 3, y0 + 42, 34, 4, P["water"])
        box(x0 + 16, y0 + 22, 8, 18, P["gray3"], P["whtL"], P["gray"])
        jet = 4 + int(util * 24)
        for k in range(-2, 3):
            for j in range(jet):
                if (j + frame) % 3: px(x0 + 20 + k * (j // 6 + 1) // 2, y0 + 21 - j + (j * j) // (jet * 3 + 1) * abs(k), P["waterL"] if j % 2 else P["water"])
        circle(x0 + 20, y0 + 22, 3, P["glow"])
        text(x0 + 6, y0 + 48, "GPU", P["blu"]); text(x0 + 21, y0 + 48, f"{g['util']}", P["ink"])
    elif kind == "campfire":
        shadow(x0 + 2, 99, 40, 3)
        for k in range(6): px(x0 + 20 + int(math.cos(k) * 14), 95 + int(math.sin(k) * 3), P["gray"])
        rect(x0 + 8, 92, 24, 3, P["wood2"]); rect(x0 + 12, 90, 16, 3, P["wood"])
        fl = 4 + int(util * 22)
        for k in range(9):
            h = max(2, fl - abs(k - 4) * 3 - (frame + k * 2) % 4)
            rect(x0 + 11 + k * 2, 90 - h, 2, h, P["fire"] if k % 3 == 0 else (P["org"] if k % 3 == 1 else P["red"]))
        for k in range(4):
            if g["temp"] >= 60: px(x0 + 14 + k * 4 + (frame // 2 + k) % 3, 86 - fl - (frame + k * 5) % 12, P["hot"])
        circle(x0 + 20, 96, 2, P["glow"])
        text(x0 + 6, 70 - fl // 2, f"GPU {g['util']}%", P["wht"])

# ---------------------------------------------------------------- hangout props
def draw_seat(kind):
    x0, y0 = 260, 160
    if kind == "couch": return draw_couch()
    if kind == "picnic":
        shadow(x0 - 3, y0 + 13, 52, 4)
        box(x0, y0 - 4, 44, 4, P["wood"], P["woodL"], P["woodD"]); rect(x0 + 4, y0, 3, 12, P["woodD"]); rect(x0 + 37, y0, 3, 12, P["woodD"])
        box(x0 - 2, y0 + 6, 48, 3, P["wood"], P["woodL"], P["woodD"])
        rect(x0 + 6, y0 - 7, 10, 3, P["red"]); rect(x0 + 6, y0 - 7, 10, 1, P["wht"]); circle(x0 + 30, y0 - 6, 2, P["org"])
    elif kind == "booth":
        shadow(x0 - 3, y0 + 13, 52, 4)
        box(x0 - 4, y0 - 16, 52, 3, P["wood"], P["woodL"], P["woodD"])                    # wood trim
        box(x0 - 2, y0 - 13, 48, 10, P["red"], P["redL"], P["redD"])
        for k in range(1, 6): rect(x0 - 2 + k * 8, y0 - 12, 1, 8, P["redD"])                 # tufted back
        box(x0 - 2, y0 - 3, 48, 6, P["redL"], P["whtL"], P["red"]); rect(x0 - 2, y0 + 3, 48, 7, P["redD"])
        rect(x0, y0 + 10, 3, 2, P["gray2"]); rect(x0 + 41, y0 + 10, 3, 2, P["gray2"])
    elif kind == "parkbench":
        shadow(x0 - 3, y0 + 13, 52, 4)
        for k in range(3): rect(x0, y0 - 12 + k * 3, 44, 2, P["wood"])
        box(x0, y0, 44, 3, P["wood"], P["woodL"], P["woodD"]); rect(x0 + 3, y0 + 3, 2, 9, P["gray2"]); rect(x0 + 39, y0 + 3, 2, 9, P["gray2"])
    elif kind == "beanbags":
        for k, c in ((0, "org"), (1, "cyan")):
            circle(x0 + 10 + k * 24, y0 + 6, 9, P[c + "D"]); circle(x0 + 10 + k * 24, y0 + 4, 8, P[c]); px(x0 + 6 + k * 24, y0, P[c + "L"])

def draw_snack(kind, frame):
    x0, y0 = 166, 100
    if kind == "coffee": return draw_coffee(frame)
    if kind == "foodtruck":
        tx = 150
        shadow(tx, y0 + 26, 40, 3)
        box(tx, y0, 36, 22, P["yel"], P["yelL"], P["yelD"]); rect(tx + 4, y0 + 4, 22, 8, P["blk"]); rect(tx + 4, y0 + 12, 22, 2, P["wht"])
        for k in range(4): rect(tx + 2 + k * 9, y0 - 3, 9, 3, P["red"] if k % 2 else P["wht"])
        circle(tx + 7, y0 + 23, 3, P["blk"]); circle(tx + 29, y0 + 23, 3, P["blk"]); text(tx + 6, y0 + 15, "TACO", P["red"])
        for k in range(3): px(tx + 30 + (frame // 3 + k) % 2, y0 - 4 - k * 2 - frame % 3, P["steam"])
    elif kind == "icecream":
        shadow(x0 - 2, y0 + 28, 18, 2)
        box(x0 - 2, y0 + 12, 16, 14, P["wht"], P["whtL"], P["gray3"]); circle(x0 + 1, y0 + 27, 2, P["blk"]); circle(x0 + 11, y0 + 27, 2, P["blk"])
        rect(x0 + 5, y0 - 2, 2, 14, P["gray2"])
        for j in range(5): rect(x0 - 2 + j, y0 - 2 - j, 20 - 2 * j, 1, P["pnk"] if j % 2 else P["wht"])
        text(x0, y0 + 16, "ICE", P["pnk"])
    elif kind == "grill":
        shadow(x0 - 2, y0 + 28, 18, 2)
        circle(x0 + 6, y0 + 14, 7, P["blk"]); rect(x0 - 1, y0 + 8, 15, 6, P["blk"]); rect(x0, y0 + 9, 13, 1, P["gray"])
        line(x0 + 1, y0 + 20, x0 - 2, y0 + 28, P["gray2"]); line(x0 + 11, y0 + 20, x0 + 14, y0 + 28, P["gray2"])
        for k in range(3): rect(x0 + 1 + k * 4, y0 + 7, 3, 2, P["brn"])
        for k in range(4): px(x0 + 3 + k * 3 + (frame // 3) % 2, y0 + 4 - (frame + k * 3) % 9, P["gray3"])
    elif kind == "soda":
        draw_coffee(frame); rect(x0 + 1, y0 + 2, 8, 4, P["red"]); text(x0, y0 - 6, "POP", P["red"])

# ---------------------------------------------------------------- work spots (busy CPU threads)
def draw_work(kind, i, x, y, busy, load, frame, layer):
    """layer 'back' is drawn before the worker, 'front' after (it hides the legs)."""
    if kind == "desk":
        if layer == "front": draw_desk(i, x, y, busy, load, frame)
        return
    wx = x + 18
    if kind == "bench":                      # park bench, laptop on the lap
        if layer == "back":
            for k in range(2): rect(x + 4, y - 10 + k * 3, 24, 2, P["wood"])
            rect(x + 5, y - 11, 1, 12, P["gray2"]); rect(x + 26, y - 11, 1, 12, P["gray2"])
        else:
            shadow(x + 4, y + 9, 26, 2)
            box(x + 3, y, 26, 3, P["wood"], P["woodL"], P["woodD"]); rect(x + 5, y + 3, 2, 6, P["gray2"]); rect(x + 25, y + 3, 2, 6, P["gray2"])
            if busy:
                rect(wx - 4, y - 4, 8, 1, P["gray2"]); rect(wx - 4, y - 9, 1, 5, P["gray2"]); rect(wx - 3, y - 9, 1, 5, P["scr"])
                if (frame * (1 + int(load * 4)) // 3 + i) % 2: px(wx - 3, y - 7, P["code1"])
            text(x + 13, y + 5, str(i), P["woodD"])
    elif kind == "stove":                    # kitchen line: a cook behind each stove, the pan sizzles with load
        if layer == "front":
            shadow(x + 1, y + 13, 30, 2)
            box(x, y, 30, 12, P["gray3"], P["whtL"], P["gray"]); rect(x + 3, y + 4, 24, 5, P["gray"])
            for k in range(3): circle(x + 7 + k * 8, y + 6, 1, P["red"] if busy and (frame // 3 + k) % 3 else P["gray2"])
            rect(wx - 6, y - 2, 10, 2, P["blk"]); rect(wx + 4, y - 2, 5, 1, P["gray2"])         # pan
            if busy:
                for k in range(1 + int(load * 4)): px(wx - 5 + (frame * 3 + k * 4) % 9, y - 4 - (frame + k) % 4, P["steam"] if k % 2 else P["yel"])
            text(x + 13, y + 7, str(i), P["gray2"])
    elif kind == "table":                    # cafe table with a laptop, chair behind
        if layer == "back":
            if busy or True: rect(wx - 4, y - 12, 8, 2, P["wood2"]); rect(wx - 4, y - 12, 1, 12, P["wood2"]); rect(wx + 3, y - 12, 1, 12, P["wood2"])
        else:
            shadow(x + 6, y + 13, 22, 2)
            box(x + 4, y, 24, 3, P["wht"], P["whtL"], P["gray3"]); rect(x + 15, y + 3, 2, 9, P["gray2"]); rect(x + 11, y + 11, 10, 1, P["gray2"])
            if busy:
                rect(wx - 12, y - 1, 9, 1, P["gray2"]); rect(wx - 11, y - 7, 7, 6, P["gray2"]); rect(wx - 10, y - 6, 5, 4, P["scr"])
                if (frame * (1 + int(load * 4)) // 3 + i) % 2: px(wx - 9, y - 5, P["code1"])
            else: rect(x + 8, y - 2, 3, 2, P["wht"])                                       # a cup
            text(x + 21, y + 5, str(i), P["gray2"])

# ---------------------------------------------------------------- the game (two idle threads play)
def draw_game(kind, frame, players):
    if kind == "pingpong": return draw_pingpong(frame, players)
    if players != 2: return
    t = (frame % 20) / 20; leg = (frame // 20) % 2
    xa, xb = 190, 250
    bx = xa + (xb - xa) * t if leg == 0 else xb - (xb - xa) * t
    if kind == "frisbee":
        by = 140 - math.sin(t * math.pi) * 14
        rect(round(bx) - 1, round(by), 3, 1, P["red"]); rect(round(bx), round(by) - 1, 1, 1, P["redL"])
        px(round(bx), 150, P["floorD"])
    elif kind == "catch":
        by = 140 - math.sin(t * math.pi) * 20
        circle(round(bx), round(by), 1, P["wht"]); px(round(bx), 150, P["floorD"])

# ---------------------------------------------------------------- the scene list
ACT = {"office": {}, "default": {"pp_l": "play_l", "pp_r": "play_r", "couch_a": "sit", "couch_b": "sit", "coffee": "cup",
                                   "window_a": "stand", "window_b": "read", "plant": "phone"}}
SNACK_ACT = {"coffee": "cup", "soda": "cup", "icecream": "cone", "foodtruck": "eat", "grill": "eat"}
OPTIONS = {"kind": ["indoor", "outdoor"], "work": ["desk", "bench", "stove", "table"],
           "gpu": ["tower", "oven", "fountain", "campfire"], "vram": ["shelf", "spices", "flowers"], "board": ["whiteboard", "chalkboard", "sign"],
           "game": ["pingpong", "frisbee", "catch"], "seat": ["couch", "picnic", "booth", "parkbench", "beanbags"],
           "snack": ["coffee", "foodtruck", "icecream", "grill", "soda"],
           "wall": list(WALL_PROPS), "sky": list(SKY_PROPS), "back_in": list(BACK_IN), "back_out": list(BACK_OUT),
           "wall_color": list(THEME_COLORS), "floor_color": list(THEME_COLORS), "wall_pattern": ["stripes", "brick", "panels", "tiles", "plain"],
           "floor_pattern": ["planks", "checker", "tiles", "carpet"], "ground": list(GROUNDS), "horizon": ["hills", "city", "sea", "forest"]}

def validate_scene(d):
    """Return a clean scene dict, or raise ValueError. Everything must come from OPTIONS: data, never code."""
    ok = lambda v, opts: v if v in opts else (_ for _ in ()).throw(ValueError(f"{v!r} not in {opts}"))
    name = clean(str(d.get("name", "")))[:20]
    if len(name) < 3: raise ValueError("name")
    kind = ok(d.get("kind"), OPTIONS["kind"])
    sc = {"name": name, "kind": kind, "work": ok(d.get("work"), OPTIONS["work"]),
          "stats": {k: ok(d.get("stats", {}).get(k), OPTIONS[k]) for k in ("gpu", "vram", "board")},
          "hangout": {k: ok(d.get("hangout", {}).get(k), OPTIONS[k]) for k in ("game", "seat", "snack")},
          "why": clean(str(d.get("why", "")))[:80], "by": clean(str(d.get("by", "")))[:20]}
    t = d.get("theme", {})
    if kind == "indoor":
        sc["theme"] = {"wall": ok(t.get("wall"), OPTIONS["wall_color"]), "floor": ok(t.get("floor"), OPTIONS["floor_color"]),
                       "wall_pattern": ok(t.get("wall_pattern", "plain"), OPTIONS["wall_pattern"]),
                       "floor_pattern": ok(t.get("floor_pattern", "planks"), OPTIONS["floor_pattern"])}
        sc["wall"] = [ok(w, OPTIONS["wall"]) for w in d.get("wall", [])[:2]]
        sc["back"] = [ok(b, OPTIONS["back_in"]) for b in d.get("back", [])[:3]]
    else:
        sc["theme"] = {"ground": ok(t.get("ground"), OPTIONS["ground"]), "horizon": ok(t.get("horizon"), OPTIONS["horizon"])}
        sc["wall"] = [ok(w, OPTIONS["sky"]) for w in d.get("wall", [])[:2]]
        sc["back"] = [ok(b, OPTIONS["back_out"]) for b in d.get("back", [])[:3]]
        if sc["stats"]["board"] != "sign": raise ValueError("outdoor scenes use the sign board")
        if sc["work"] in ("desk", "stove"): raise ValueError("outdoor work spots: bench or table")
        if sc["stats"]["vram"] == "shelf" or sc["stats"]["gpu"] == "tower": pass   # allowed: a shelf or tower outdoors is silly but harmless
    if kind == "indoor" and sc["stats"]["board"] == "sign": raise ValueError("indoor scenes use a whiteboard or chalkboard")
    return sc

OFFICE_SCENE = {"name": "THE OFFICE", "kind": "office", "work": "desk", "file": "built-in"}
SCENE_DIRS = [os.path.join(HERE, "..", "office-scenes"), "/var/lib/llm-lab/office/scenes"]
_scn = {"list": [OFFICE_SCENE], "t": 0.0, "cur": OFFICE_SCENE, "next": 0.0, "wipe": None, "news": None}

def load_scenes():
    if time.time() - _scn["t"] < 300 and _scn["t"]: return
    _scn["t"] = time.time(); out = [OFFICE_SCENE]
    for d in SCENE_DIRS:
        try: files = sorted(f for f in os.listdir(d) if f.endswith(".json"))
        except OSError: continue
        for f in files:
            try:
                sc = validate_scene(json.load(open(os.path.join(d, f)))); sc["file"] = f; out.append(sc)
            except Exception as e: print("scene skipped:", f, e, file=sys.stderr)
    known = _scn.setdefault("known", None)
    names = {s["name"] for s in out}
    for s in out:                                  # a place the designer made in the last 14 hours opens the day
        f = os.path.join(SCENE_DIRS[1], s.get("file", ""))
        if s["name"] not in (known or set()) and s.get("by") == "QWEN 35B" and os.path.isfile(f) and time.time() - os.stat(f).st_mtime < 14 * 3600:
            _scn["fresh"] = s
    _scn["known"] = names; _scn["list"] = out

def pick_scene(name=None):
    load_scenes()
    if name:
        n = name.lower()
        return next((s for s in _scn["list"] if s["name"].lower().startswith(n) or s.get("file", "").startswith(n)), OFFICE_SCENE)
    others = [s for s in _scn["list"] if s is not _scn["cur"]]
    return random.choice(others) if others else OFFICE_SCENE

def apply_scene(sc):
    """Switch places: the theme colors and what each hangout spot does. Work and hangout spots keep their positions."""
    _scn["cur"] = sc; set_theme(sc)
    acts = dict(ACT["default"]); acts["coffee"] = SNACK_ACT.get(sc.get("hangout", {}).get("snack", "coffee"), "cup")
    _scn["acts"] = acts if sc["kind"] != "office" else {}

def scene_name(): return _scn["cur"]["name"]

def render_scene_back(st, now, frame):
    sc = _scn["cur"]
    if sc["kind"] == "office":
        draw_room(now, frame); draw_painting(); draw_whiteboard(st); draw_bookshelf(st["gpu"], frame); draw_gpu(st["gpu"], frame)
        draw_decor(); draw_camera(frame); draw_coffee(frame); draw_couch()
        return
    (draw_outdoor if sc["kind"] == "outdoor" else draw_indoor)(sc, now, frame)
    wall_slots = [(18, 14), (88, 14)]
    for (x, y), p in zip(wall_slots, sc.get("wall", [])):
        (SKY_PROPS if sc["kind"] == "outdoor" else WALL_PROPS)[p](x, y, frame, now)
    for x, p in zip((2, 40, 80), sc.get("back", [])):
        (BACK_OUT if sc["kind"] == "outdoor" else BACK_IN)[p](x, FLOOR_Y, frame, now)
    draw_board(sc["stats"]["board"], st, sc["name"])
    draw_vram_items(sc["stats"]["vram"], st["gpu"], frame)
    draw_gpu_thing(sc["stats"]["gpu"], st["gpu"], frame)
    if sc["kind"] == "outdoor": rect(240, 14, 1, 86, P["gray2"])                  # camera pole
    draw_camera(frame)
    draw_snack(sc["hangout"]["snack"], frame); draw_seat(sc["hangout"]["seat"])

def work_kind(): return _scn["cur"].get("work", "desk")
def game_kind(): return _scn["cur"].get("hangout", {}).get("game", "pingpong") if _scn["cur"]["kind"] != "office" else "pingpong"
def spot_act(spot): return _scn.get("acts", {}).get(spot)
