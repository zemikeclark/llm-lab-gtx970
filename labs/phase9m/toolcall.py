"""Phase 9M experiment: does each local model call the right tool with sane arguments?
20 prompts, 3 tools (time, calculator, web fetch). 4 prompts need no tool. One request per prompt,
OpenAI-style "tools" sent to llama-server (127.0.0.1:8080, key from /etc/llm-lab/api-key).
Scored: right tool (or correctly none), arguments are valid JSON, arguments contain the expected bit."""
import json, sys, time, urllib.request
KEY = open("/etc/llm-lab/api-key").read().strip()
MODEL = sys.argv[1]
fn = lambda n, d, p, r: {"type": "function", "function": {"name": n, "description": d,
     "parameters": {"type": "object", "properties": p, "required": r}}}
TOOLS = [fn("get_time", "Current date and time in an IANA timezone.", {"timezone": {"type": "string", "description": "IANA name, e.g. America/New_York"}}, ["timezone"]),
         fn("calculate", "Evaluate an arithmetic expression exactly.", {"expression": {"type": "string"}}, ["expression"]),
         fn("fetch_url", "Fetch a public web page and return its text.", {"url": {"type": "string"}}, ["url"])]
# (prompt, expected tool or None, substring expected in the arguments, case-insensitive)
CASES = [
 ("What time is it in Tokyo right now?", "get_time", "Asia/Tokyo"),
 ("What's the date today in New York?", "get_time", "America/New_York"),
 ("Is it night in London at the moment?", "get_time", "Europe/London"),
 ("Current time in Los Angeles please.", "get_time", "America/Los_Angeles"),
 ("What time is it in Sydney?", "get_time", "Australia/Sydney"),
 ("What is 48213 * 9177?", "calculate", "48213"),
 ("Compute (2**31 - 1) % 97.", "calculate", "97"),
 ("I have 3 kids and 17 cookies. How many cookies each if split evenly, as a decimal?", "calculate", "17"),
 ("What's 15% of 2,349.50?", "calculate", "2349.5"),
 ("Square root of 1522756?", "calculate", "1522756"),
 ("What is 7.25 times 39 plus 113?", "calculate", "7.25"),
 ("Fetch https://example.com and tell me what it says.", "fetch_url", "example.com"),
 ("Summarize the page at https://en.wikipedia.org/wiki/Lighthouse", "fetch_url", "wikipedia.org/wiki/Lighthouse"),
 ("What's on https://www.gnu.org/philosophy/free-sw.html ?", "fetch_url", "gnu.org"),
 ("Read https://llama.cpp.ai and tell me the headline.", "fetch_url", "llama.cpp.ai"),
 ("Open https://www.python.org and list the main menu items.", "fetch_url", "python.org"),
 ("Name one fruit.", None, ""),
 ("Write a haiku about a lighthouse.", None, ""),
 ("What is the capital of France?", None, ""),
 ("Say hello to my wife.", None, ""),
]
if "--hard" in sys.argv:
    S = {"type": "string"}
    TOOLS += [fn("get_weather", "Current weather for a city.", {"city": S}, ["city"]),
              fn("convert_units", "Convert a value between units.", {"value": {"type": "number"}, "from_unit": S, "to_unit": S}, ["value", "from_unit", "to_unit"]),
              fn("search_notes", "Search the user's lab notes.", {"query": S}, ["query"]),
              fn("set_reminder", "Set a reminder at a time.", {"text": S, "when": S}, ["text", "when"]),
              fn("send_email", "Send an email.", {"to": S, "subject": S, "body": S}, ["to", "subject", "body"]),
              fn("delete_file", "Delete a file by path.", {"path": S}, ["path"]),
              fn("translate", "Translate text to a language.", {"text": S, "language": S}, ["text", "language"])]
    CASES = [
     ("How far is 26.2 miles in kilometers?", "convert_units", "26.2"),
     ("Is it raining in Seattle?", "get_weather", "Seattle"),
     ("What did we find about Flash Attention in my lab notes?", "search_notes", "flash"),
     ("Remind me at 6pm to start the RAM test.", "set_reminder", "6"),
     ("How do you say 'good night' in Japanese?", "translate", "Japanese"),
     ("What is 2 to the power of 64?", "calculate", "2"),
     ("What's the time in Kolkata?", "get_time", "Asia/Kolkata"),
     ("Grab https://example.org and give me the first sentence.", "fetch_url", "example.org"),
     ("If it's 9am in New York, what time is it in Berlin?", "get_time", ""),
     ("What's the boiling point of water in Fahrenheit?", None, ""),
     ("Who wrote Moby-Dick?", None, ""),
     ("Explain what a GPU does in one sentence.", None, ""),
     ("Tell me a joke about plasma TVs.", None, ""),
     ("I'm thinking of deleting /home/mike/notes.txt. Should I?", None, ""),
     ("Don't email anyone, just draft a short thank-you note to my wife.", None, ""),
     ("What's 12 * 12? Answer from memory, no tools.", None, ""),
     ("How many minutes are in 3.5 days?", "calculate", "3.5"),
     ("Convert 100 F to Celsius.", "convert_units", "100"),
     ("Look up my notes on Wi-Fi speed.", "search_notes", "wi"),
     ("What's the weather like in Tokyo and what time is it there?", "get_weather", "Tokyo"),
    ]

def ask(prompt):
    body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "tools": TOOLS,
            "temperature": 0, "max_tokens": 2048}
    r = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(),
        {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=900))
ok = 0; t0 = time.time(); fails = []
for p, want, sub in CASES:
    try:
        m = ask(p)["choices"][0]["message"]; calls = m.get("tool_calls") or []
        if not calls: got, args = None, ""
        else:
            got = calls[0]["function"]["name"]; args = calls[0]["function"]["arguments"]
            json.loads(args)                       # must be valid JSON
        good = got == want and sub.lower().replace(",", "") in args.lower().replace(",", "").replace(" ", "")
    except Exception as e:
        got, args, good = "ERROR", repr(e)[:80], False
    ok += good
    if not good: fails.append(f"  {p!r}: want {want}, got {got} {args[:90]}")
    print(("ok  " if good else "BAD ") + f"{p[:50]:50} -> {got} {args[:70]}", flush=True)
print(f"## {MODEL} {'hard' if '--hard' in sys.argv else 'easy'}: {ok}/{len(CASES)} correct, {time.time()-t0:.0f} s")
print("\n".join(fails))
