#!/usr/bin/env python3
"""llm-lab MORNING CARD (6:15 am Eastern, llm-morning.timer). Lines for the office TV from 6:30 to 10:30 am:
  - riddle of the day: Gemma writes it, the 35B checks the answer fits (else Gemma tries again)
  - this day in history: a real event from Wikipedia's "On this day" feed (not made up by a model)
  - weather, if /var/lib/llm-lab/morning/city.txt names a city (Open-Meteo, no key)
  - Mondays: "this week in the lab" from the git log, written by Gemma, plus a short note for the family (weekly-DATE.md)
Writes /var/lib/llm-lab/office/morning/morning.json (the pixel office reads it).
"""
import json, os, random, re, subprocess, time, urllib.parse, urllib.request

KEY = open("/etc/llm-lab/api-key").read().strip(); D = "/var/lib/llm-lab/morning"; OUT = "/var/lib/llm-lab/office/morning/morning.json"

def get(url, data=None, timeout=120):
    h = {"User-Agent": "llm-lab-morning-card", "Content-Type": "application/json"}
    if url.startswith("http://127.0.0.1"): h["Authorization"] = "Bearer " + KEY
    return json.load(urllib.request.urlopen(urllib.request.Request(url, json.dumps(data).encode() if data else None, h), timeout=timeout))

def chat(model, prompt, temp=0.8, n=300, think=False):
    b = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": temp, "max_tokens": n,
         "chat_template_kwargs": {"enable_thinking": think}}
    return get("http://127.0.0.1:8080/v1/chat/completions", b, timeout=900)["choices"][0]["message"]["content"].strip()

def riddle():
    for _ in range(4):
        raw = chat("gemma-4-e2b-fast", "Write one short, family-friendly riddle with a one- or two-word answer. Fresh, not a famous one. "
                   'Reply with only JSON: {"riddle": "... (max 90 characters)", "answer": "..."}', temp=1.0)
        m = re.search(r"\{.*\}", raw, re.S)
        try: r = json.loads(m.group(0)) if m else None
        except ValueError: r = None
        if not r or len(r.get("riddle", "")) > 100 or len(r.get("answer", "")) > 24: continue
        v = chat("qwen3.6-35b-a3b-smart", f"Riddle: {r['riddle']}\nProposed answer: {r['answer']}\nDoes the answer fit every clue of the riddle? Answer only YES or NO.", 0, 5)
        if "YES" in v.upper(): return r
    return None

def history():
    d = time.localtime()
    ev = get(f"https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/selected/{d.tm_mon:02d}/{d.tm_mday:02d}")["selected"]
    # family TV, two layers: a keyword filter drops tragedies, cheerful topics go first, then a model must say the
    # event is fine to show children at breakfast. No suitable event -> no history line today.
    sad = re.compile(r"kill|dead|death|die|massacre|shoot|murder|war\b|wars\b|attack|bomb|terror|disaster|crash|execut|genocide|"
                     r"assassin|hostage|earthquake|tsunami|flood|fire|famine|invasion|invade|riot|victim|wound|injur|abuse|plague|"
                     r"epidemic|pandemic|outbreak|rape|assault|protest|torture|prison|slave|suicide|weapon|nuclear|army|troops|military|"
                     r"coup|arrest|crime|disease|sank|sunk|collapse", re.I)
    happy = re.compile(r"space|astronaut|moon|planet|venus|mars|orbit|launch|discover|invent|patent|first|premiere|opened|"
                       r"founded|record|music|film|art|novel|science|telescope|pokemon|toy|game|museum|zoo|bridge", re.I)
    ev = sorted((e for e in ev if not sad.search(e["text"]) and len(e["text"]) <= 110),
                key=lambda e: (not happy.search(e["text"]), len(e["text"])))
    for e in ev[:5]:
        v = chat("gemma-4-e2b-fast", f"Event: {e['text']}\nIs this event cheerful or neutral, and fine to show children at breakfast "
                 "(no violence, crime, illness, disaster or politics)? Answer only YES or NO.", 0, 5)
        if v.upper().startswith("YES"): break
    else: return None
    return f"ON THIS DAY IN {e['year']}: {e['text']}"

def weather():
    f = D + "/city.txt"
    if not os.path.exists(f): return None
    city, _, region = open(f).read().strip().partition(",")          # "Springfield, Illinois": the state picks the right one
    res = get("https://geocoding-api.open-meteo.com/v1/search?count=10&name=" + urllib.parse.quote(city.strip()))["results"]
    g = next((r for r in res if region.strip().lower() in (r.get("admin1", "") + " " + r.get("country_code", "")).lower()), res[0])
    w = get(f"https://api.open-meteo.com/v1/forecast?latitude={g['latitude']}&longitude={g['longitude']}&timezone=auto&temperature_unit=fahrenheit"
            "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&forecast_days=1")["daily"]
    return f"TODAY: HIGH {w['temperature_2m_max'][0]:.0f}F, LOW {w['temperature_2m_min'][0]:.0f}F, RAIN {w['precipitation_probability_max'][0]}%"

def weekly():
    log = subprocess.run(["git", "-C", "/home/mike/llm-lab", "log", "--since=7 days ago", "--pretty=%s"], capture_output=True, text=True).stdout
    if not log.strip(): return [], None
    log = "\n".join(log.splitlines()[:60])
    lines = chat("gemma-4-e2b-fast", "These are this week's changes to a home AI lab (one per line):\n" + log +
                 "\n\nWrite 3 cheerful TV lines about the best changes, each max 50 characters, plain words, no emojis. One per line.", 0.7, 200)
    lines = [re.sub(r"^[\d.\-*\s]+", "", l).strip() for l in lines.splitlines() if l.strip()][:3]
    note = chat("gemma-4-e2b-fast", "These are this week's changes to a home AI lab:\n" + log +
                "\n\nWrite a short, friendly note (max 120 words) for the family explaining what got better this week, "
                "in everyday words, no jargon. Only mention things that are in the list.", 0.5, 400)
    return ["THIS WEEK: " + l for l in lines], note

def main():
    os.environ["TZ"] = "America/New_York"; time.tzset()
    lines, errs = [], []
    for name, fn in (("history", history), ("weather", weather)):
        try:
            x = fn()
            if x: lines.append(x)
        except Exception as e: errs.append(f"{name}: {e}")
    try: r = riddle()
    except Exception as e: r = None; errs.append(f"riddle: {e}")
    if time.localtime().tm_wday == 0:
        try:
            wl, note = weekly(); lines += wl
            if note: open(f"{D}/weekly-{time.strftime('%Y-%m-%d')}.md", "w").write(f"# This week in the lab ({time.strftime('%B %d')})\n\n{note}\n")
        except Exception as e: errs.append(f"weekly: {e}")
    card = {"date": time.strftime("%Y-%m-%d"), "lines": lines, "riddle": r, "errors": errs}
    tmp = OUT + ".tmp"; json.dump(card, open(tmp, "w")); os.chmod(tmp, 0o644); os.replace(tmp, OUT)
    print(json.dumps(card, indent=1))

if __name__ == "__main__": main()
