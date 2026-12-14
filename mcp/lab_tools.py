"""llm-lab's own MCP tools: an exact calculator and a read-only reader for the lab notes.
The notes are mounted read-only at /notes; nothing outside it can be opened."""
import ast, json, math, operator, os, random, time, urllib.parse, urllib.request
from mcp.server.fastmcp import FastMCP
mcp = FastMCP("lab-tools")
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
FUNCS = {k: getattr(math, k) for k in ("sqrt", "log", "log10", "log2", "exp", "sin", "cos", "tan", "floor", "ceil", "factorial")}
FUNCS.update(abs=abs, round=round, pi=math.pi, e=math.e)

def _ev(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
    if isinstance(n, ast.BinOp) and type(n.op) in OPS:
        a, b = _ev(n.left), _ev(n.right)
        if isinstance(n.op, ast.Pow) and abs(b) > 10000: raise ValueError("exponent too large")
        return OPS[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp) and type(n.op) in OPS: return OPS[type(n.op)](_ev(n.operand))
    if isinstance(n, ast.Name) and n.id in FUNCS and not callable(FUNCS[n.id]): return FUNCS[n.id]
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and callable(FUNCS[n.func.id]):
        return FUNCS[n.func.id](*[_ev(a) for a in n.args])
    raise ValueError("only numbers, + - * / // % **, and math functions are allowed")

@mcp.tool()
def calculate(expression: str) -> str:
    """Evaluate an arithmetic expression exactly, e.g. '48213 * 9177' or 'sqrt(2) * 10'. Use ** for powers."""
    try: return str(_ev(ast.parse(expression.replace("^", "**"), mode="eval").body))
    except Exception as e: return f"error: {e}"

ROOT = "/notes"
def _files():
    for d, _, fs in os.walk(ROOT):
        for f in fs:
            if f.endswith((".md", ".txt")): yield os.path.relpath(os.path.join(d, f), ROOT)

@mcp.tool()
def search_notes(query: str) -> str:
    """Search the llm-lab notes (results, journal, plan) for a word or phrase. Returns matching lines with file names."""
    q, out = query.lower(), []
    for f in sorted(_files()):
        for i, line in enumerate(open(os.path.join(ROOT, f), errors="replace"), 1):
            if q in line.lower(): out.append(f"{f}:{i}: {line.strip()[:200]}")
            if len(out) >= 40: return "\n".join(out)
    return "\n".join(out) or "no matches"

@mcp.tool()
def read_note(path: str, start_line: int = 1, max_lines: int = 120) -> str:
    """Read part of one notes file, by the path search_notes shows (e.g. labs/phase7x/results.md)."""
    full = os.path.realpath(os.path.join(ROOT, path))
    if not full.startswith(ROOT + "/") or not os.path.isfile(full): return "error: no such note"
    lines = open(full, errors="replace").read().splitlines()
    return "\n".join(lines[max(0, start_line - 1): start_line - 1 + min(max_lines, 400)])

# ---- fun tools: the TV office, dice, weather ----
_last_tv = [0.0]

@mcp.tool()
def say_on_tv(message: str) -> str:
    """Show a short message (max 60 characters) in a speech bubble on the pixel office on the living-room TV.
    A random office worker says it for 20 seconds. Letters, digits and simple punctuation only."""
    if time.time() - _last_tv[0] < 10: return "error: the office is still showing the last message, wait 10 seconds"
    msg = " ".join(message.split())[:60]
    if not msg: return "error: empty message"
    tmp = "/office/inbox/.tv.txt"
    with open(tmp, "w") as f: f.write(msg)
    os.replace(tmp, "/office/inbox/tv.txt"); _last_tv[0] = time.time()
    return f"shown on the TV: {msg.upper()}"

@mcp.tool()
def office_status() -> str:
    """Live status of the llm-lab PC as seen by the pixel office: temperatures, GPU load, VRAM, RAM,
    which chat model is loaded, and how many of the 8 CPU-thread workers are at their desks or on break."""
    try:
        d = json.load(open("/office/status/status.json"))
        age = time.time() - os.stat("/office/status/status.json").st_mtime
        return json.dumps(d) if age < 30 else "error: the pixel office is not running (status is stale)"
    except OSError: return "error: no status yet"

@mcp.tool()
def roll_dice(sides: int = 6, count: int = 1) -> str:
    """Roll fair dice, e.g. sides=20 count=1 for a d20. Up to 20 dice with up to 1000 sides."""
    if not (2 <= sides <= 1000 and 1 <= count <= 20): return "error: 2-1000 sides, 1-20 dice"
    r = [random.SystemRandom().randint(1, sides) for _ in range(count)]
    return f"rolled {count}d{sides}: {r}, total {sum(r)}"

def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "llm-lab-tools"}), timeout=10) as r:
        return json.load(r)

@mcp.tool()
def weather(city: str) -> str:
    """Current weather and today's forecast for a city, from Open-Meteo (free, no key). Units: Fahrenheit, mph."""
    g = _get("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + urllib.parse.quote(city))
    if not g.get("results"): return f"error: no city called {city}"
    p = g["results"][0]
    w = _get("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&timezone=auto&temperature_unit=fahrenheit"
             "&wind_speed_unit=mph&current=temperature_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m"
             "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&forecast_days=1" % (p["latitude"], p["longitude"]))
    c, d = w["current"], w["daily"]
    return json.dumps(dict(place=f'{p["name"]}, {p.get("admin1", "")}, {p.get("country", "")}', now_f=c["temperature_2m"],
        feels_like_f=c["apparent_temperature"], wind_mph=c["wind_speed_10m"], precipitation_mm=c["precipitation"],
        wmo_weather_code=c["weather_code"], today_high_f=d["temperature_2m_max"][0], today_low_f=d["temperature_2m_min"][0],
        rain_chance_pct=d["precipitation_probability_max"][0]))

# ---- the lab brain (DuckDB): benchmarks for SQL, embedded notes, knowledge graph ----
BRAIN = "/brain/lab_brain.duckdb"
def _db():
    import duckdb
    c = duckdb.connect(BRAIN, read_only=True)
    c.execute("LOAD vss")
    c.execute("SET enable_external_access = false")   # no files, no URLs from inside a query
    c.execute("SET lock_configuration = true")       # and the query cannot switch that back on
    return c

def _table(cur, limit=50):
    cols = [d[0] for d in cur.description]; rows = cur.fetchmany(limit)
    return "\n".join([" | ".join(cols)] + [" | ".join("" if v is None else str(v) for v in r) for r in rows]) or "no rows"

@mcp.tool()
def lab_sql(query: str) -> str:
    """Run one read-only DuckDB SQL query on the lab's measurements. Table benchmarks(phase DOUBLE, model TEXT,
    engine TEXT, setting TEXT, metric TEXT, value DOUBLE, unit TEXT, source TEXT). metric values include
    'decode', 'decode (tg128)', 'prefill', 'prefill (pp512)', 'peak VRAM', 'time to first token', 'tool calls correct',
    'memory bandwidth', 'KV cache size', 'right file found'. Models: 'Gemma 4 E2B Q4_0', 'Qwen3.5-4B Q4_0',
    'Qwen3.6-35B-A3B IQ3_XXS'. Use ILIKE for fuzzy text matches. Also: things(id, name, kind), links(src, dst, rel),
    notes(file, chunk, text, embedding). Returns up to 50 rows."""
    q = query.strip().rstrip(";")
    if not q.lower().startswith(("select", "with", "from", "describe", "show", "summarize")): return "error: read-only SELECT queries only"
    try:
        with _db() as c: return _table(c.execute(q))
    except Exception as e: return f"error: {str(e)[:300]}"

@mcp.tool()
def graph_path(start: str, end: str) -> str:
    """Shortest chain of links between two things in the lab's knowledge graph (hardware, software, models,
    services, settings, people), e.g. start="Mike's phone", end="GTX 970". Partial names work."""
    sql = """WITH RECURSIVE bfs(node, path, rels, depth) AS (
        SELECT id, [id], []::TEXT[], 0 FROM things WHERE name ILIKE '%' || ? || '%'
        UNION ALL
        SELECT l.dst, list_append(path, l.dst), list_append(rels, l.rel), depth + 1 FROM bfs JOIN links l ON l.src = bfs.node
        WHERE depth < 6 AND NOT list_contains(path, l.dst))
      SELECT path, rels FROM bfs WHERE node IN (SELECT id FROM things WHERE name ILIKE '%' || ? || '%') ORDER BY depth LIMIT 1"""
    with _db() as c:
        r = c.execute(sql, [start, end]).fetchone()
        if not r: return "no path found (check the names with graph_neighbors)"
        names = dict(c.execute("SELECT id, name FROM things").fetchall())
    out = names[r[0][0]]
    for n, rel in zip(r[0][1:], r[1]): out += f" --{rel}--> {names[n]}"
    return out

@mcp.tool()
def graph_neighbors(name: str) -> str:
    """Everything directly linked to one thing in the lab's knowledge graph. Partial names work; empty lists all things."""
    with _db() as c:
        if not name.strip(): return _table(c.execute("SELECT name, kind FROM things ORDER BY kind, name"), 100)
        return _table(c.execute("""SELECT a.name AS thing, l.rel AS link, b.name AS other FROM links l
            JOIN things a ON a.id = l.src JOIN things b ON b.id = l.dst WHERE a.name ILIKE '%' || ? || '%' ORDER BY l.rel""", [name]))

@mcp.tool()
def related_notes(phrase: str) -> str:
    """Find the lab-notes passage containing a phrase, then the 3 passages closest to it IN MEANING
    (embedding vectors, cosine distance, HNSW index). Good for "what else is related to X?"."""
    with _db() as c:
        seed = c.execute("SELECT file, chunk, embedding FROM notes WHERE text ILIKE '%' || ? || '%' LIMIT 1", [phrase]).fetchone()
        if not seed: return "no note contains that phrase"
        rows = c.execute("""SELECT file, chunk, round(array_cosine_distance(embedding, ?::FLOAT[1024]), 3) AS distance, left(text, 300) AS text
            FROM notes WHERE NOT (file = ? AND chunk = ?) ORDER BY distance LIMIT 3""", [seed[2], seed[0], seed[1]])
        return f"seed: {seed[0]} part {seed[1]}\n" + _table(rows)

if __name__ == "__main__":
    mcp.run()
