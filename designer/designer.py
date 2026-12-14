#!/usr/bin/env python3
"""Nightly set designer for the pixel office (llm-designer.timer, 23:40 Eastern while the TV is off).

The 35B invents one new location, or remakes one it made before. It never writes code or pixels: it fills in
a scene form whose every field is an enum (llama.cpp turns the JSON schema into a grammar, so it cannot pick
anything else), and the office code validates the form again, renders it once off-screen, and only then saves it.
Built-in places (office-scenes/ in the repo) are never touched. At most MAX_MADE generated places are kept.

  designer.py           design one place, save it to /var/lib/llm-lab/office/scenes/
  designer.py --dry     design and render, save nothing (prints the JSON)
"""
import json, os, re, sys, time, urllib.request

REPO = os.environ.get("LLM_LAB_REPO", "/opt/llm-designer")      # holds pixel-office.py + office_scenes.py + office-scenes/
OUT = os.environ.get("DESIGNER_OUT", "/var/lib/llm-lab/office/scenes")
LOG = os.environ.get("DESIGNER_LOG", "/var/lib/llm-lab/designer")
MODEL = "qwen3.6-35b-a3b-smart"
MAX_MADE = 8
KEY = open("/etc/llm-lab/api-key").read().strip()

def load_office():
    """Load the office drawing code without starting it (no framebuffer is opened at import)."""
    f = os.path.join(REPO, "scripts", "pixel-office.py")
    src = open(f).read().replace('if __name__ == "__main__":', "if False:")
    g = {"__file__": f, "__name__": "designer"}
    exec(compile(src, f, "exec"), g)
    return g

def schema(O):
    E = lambda k: {"type": "string", "enum": O[k]}
    obj = lambda props: {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    return obj({
        "action": {"type": "string", "enum": ["add", "change"]},
        "replace": {"type": "string", "maxLength": 20},
        "name": {"type": "string", "pattern": "^[A-Z0-9 !']{3,18}$"},
        "why": {"type": "string", "pattern": "^[A-Za-z0-9 ,.!'-]{5,100}$"},
        "kind": E("kind"), "work": E("work"),
        "stats": obj({"gpu": E("gpu"), "vram": E("vram"), "board": E("board")}),
        "hangout": obj({"game": E("game"), "seat": E("seat"), "snack": E("snack")}),
        "indoor_theme": obj({"wall": E("wall_color"), "floor": E("floor_color"), "wall_pattern": E("wall_pattern"), "floor_pattern": E("floor_pattern")}),
        "outdoor_theme": obj({"ground": E("ground"), "horizon": E("horizon")}),
        "indoor_wall": {"type": "array", "items": E("wall"), "minItems": 2, "maxItems": 2},
        "outdoor_sky": {"type": "array", "items": E("sky"), "minItems": 2, "maxItems": 2},
        "indoor_back": {"type": "array", "items": E("back_in"), "minItems": 3, "maxItems": 3},
        "outdoor_back": {"type": "array", "items": E("back_out"), "minItems": 3, "maxItems": 3}})

def ask(prompt, sch):
    body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 1.0, "max_tokens": 700,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "scene", "schema": sch}}}
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
    return json.loads(json.load(urllib.request.urlopen(req, timeout=1800))["choices"][0]["message"]["content"])

def tidy(why):
    """Keep whole sentences that fit the TV bubble (70 chars); a cut-off sentence is dropped, never shown."""
    out = ""
    for m in re.finditer(r"[^.!]*[.!]", why):
        if len(out + m.group()) > 70: break
        out += m.group()
    return out.strip()

def to_scene(a):
    """The model's form -> a scene file (outdoor places need a sign and benches or tables: fix, don't fail)."""
    out = a["kind"] == "outdoor"
    d = {"name": a["name"].strip(), "kind": a["kind"], "work": a["work"], "stats": dict(a["stats"]), "hangout": a["hangout"],
         "theme": a["outdoor_theme"] if out else a["indoor_theme"], "wall": a["outdoor_sky"] if out else a["indoor_wall"],
         "back": a["outdoor_back"] if out else a["indoor_back"], "why": tidy(a["why"]), "by": "QWEN 35B"}
    if out:
        d["stats"]["board"] = "sign"
        if d["work"] in ("desk", "stove"): d["work"] = "bench"
    elif d["stats"]["board"] == "sign": d["stats"]["board"] = "chalkboard"
    return d

def features(sc):
    return [sc["kind"], sc["work"], *sc["stats"].values(), *sc["hangout"].values(), *sc["theme"].values(), *sorted(sc["wall"]), *sorted(sc["back"])]

def too_close(sc, scenes):
    """Name of an existing place that shares 70 % or more of its choices with sc, else None."""
    f = features(sc)
    for s in scenes:
        if s["kind"] == "office": continue
        same = sum(a == b for a, b in zip(f, features(s)))
        if same >= 0.7 * len(f): return s["name"]
    return None

def problems(sc, scenes, a):
    if len(set(sc["wall"])) < 2 or len(set(sc["back"])) < 2: return "use different props in each slot (no repeats)"
    taken = {s["name"].lower() for s in scenes if not (a["action"] == "change" and s["name"].lower() == a.get("replace", "").lower())}
    if sc["name"].lower() in taken: return f"the name {sc['name']} is taken"
    c = too_close(sc, [s for s in scenes if not (a["action"] == "change" and s["name"].lower() == a.get("replace", "").lower())])
    if c: return f"too similar to {c}: pick a different kind of place with different props"
    return None

def slug(name): return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "place"

def main():
    dry = "--dry" in sys.argv
    g = load_office(); O = g["OPTIONS"]
    g["load_scenes"](); scenes = g["_scn"]["list"]
    made = sorted(f for f in os.listdir(OUT) if f.endswith(".json")) if os.path.isdir(OUT) else []
    have = "\n".join(f"- {s['name']} ({s['kind']}, {s.get('file', '')})" for s in scenes)
    mine = [s for s in scenes if s.get("by") == "QWEN 35B"]
    menu = "\n".join(f"  {k}: {', '.join(v)}" for k, v in O.items() if k not in ("kind",))
    prompt = f"""You are the set designer for a tiny pixel-art TV show. Eight little workers are the 8 CPU threads of a home AI computer.
Busy threads work at work spots; idle threads hang out (a two-player game, a seat for two, a snack stand).
Three props show live numbers: the GPU (load and heat), VRAM (one item per 128 MB) and a board with temperatures.
Places that exist now:
{have}
Design ONE new place they can visit, something cheerful and family friendly that is clearly different from the list
(a new kind of place, not a copy with other colors). Use action "add".{" You may instead use action 'change' to remake one of YOUR places (made by QWEN 35B: " + ", ".join(s['name'] for s in mine) + "), giving its name in replace." if mine else ""}
Prop menu (the only things the artist can draw):
{menu}
Pick props that fit the place. Fill both indoor_* and outdoor_* fields; only the ones for your kind are used.
The name is short and fun, CAPITAL LETTERS (puns about computers are welcome). why = one short sentence for the TV, under 60 characters, ending with . or !"""
    note = ""
    for attempt in range(4):
        a = ask(prompt + note, schema(O))
        d = to_scene(a)
        sc = g["validate_scene"](d)                # same checks the office runs when it loads the file
        why = problems(sc, scenes, a)
        print(f"try {attempt + 1}: {sc['name']}: {why or 'ok'}", file=sys.stderr)
        if not why: break
        note += f"\nYour last idea ({sc['name']}) was rejected: {why}."
    else: raise SystemExit("designer: no acceptable place after 4 tries, nothing saved")
    g["apply_scene"](sc)                           # dress rehearsal: render it once with busy and idle workers
    ws = [g["Worker"](i) for i in range(8)]
    for w in ws:
        w.busy = w.i < 4; w.load = .7
        if not w.busy: w.spot = g["LEISURE_ORDER"][w.i]; w.x, w.y = g["SPOTS"][w.spot]
    st = dict(gpu=dict(temp=60, util=70, mu=3000, mt=4096, pw=100.0), ctemp=55, ram=(9.0, 15.1), chat=None)
    for frame in (0, 7, 33): g["render"](st, ws, frame, {w.i: False for w in ws}, (None, 0, 0))
    assert max(g["cv"]) < len(g["RGB"])
    stamp = time.strftime("%Y-%m-%d %H:%M")
    d["made"] = stamp
    print(json.dumps(d, indent=1))
    if dry: return
    os.makedirs(LOG, exist_ok=True)
    if a["action"] == "change" and a.get("replace"):
        old = next((s for s in mine if s["name"].lower() == a["replace"].lower()), None)
        if old: os.remove(os.path.join(OUT, old["file"]))
    elif len(made) >= MAX_MADE:                    # full: the oldest generated place closes
        oldest = min(made, key=lambda f: os.stat(os.path.join(OUT, f)).st_mtime); os.remove(os.path.join(OUT, oldest))
    f = os.path.join(OUT, slug(sc["name"]) + ".json"); tmp = f + ".tmp"
    json.dump(d, open(tmp, "w"), indent=1); os.replace(tmp, f)
    with open(os.path.join(LOG, "log.md"), "a") as lf:
        lf.write(f"- {stamp}: {a['action']} {sc['name']} ({sc['kind']}, work {sc['work']}, gpu {sc['stats']['gpu']}) - {sc['why']}\n")
    print("saved", f)

if __name__ == "__main__":
    main()
