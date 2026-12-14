#!/usr/bin/env python3
"""Intern flywheel, step 1: export thumbs-up answers from Open WebUI as training rows.

Reads Open WebUI's database READ-ONLY (inside the container: docker exec ... python3 - < this file --inside).
Only users listed in /var/lib/llm-lab/flywheel/optin.txt (one Open WebUI user id or email per line) are exported:
nobody's chats are used without opting in. Skips answers with tool calls, images or files, and very long ones.
Output (stdout): one JSON row per liked answer: {"id", "user", "model", "messages": [user, assistant]}
"""
import json, sqlite3, sys

def rows(db, optin):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    users = {r[0]: r[1] for r in c.execute("select id, email from user")}
    ok = {u for u, e in users.items() if u in optin or (e or "").lower() in optin}
    chats = {}
    for fid, uid, data, meta, snap in c.execute("select id, user_id, data, meta, snapshot from feedback"):
        if uid not in ok: continue
        data, meta = json.loads(data or "{}"), json.loads(meta or "{}")
        if data.get("rating") != 1: continue
        cid, mid = meta.get("chat_id"), meta.get("message_id")
        if cid not in chats:
            r = c.execute("select chat from chat where id = ?", (cid,)).fetchone()
            chats[cid] = json.loads(r[0]) if r else (json.loads(snap or "{}").get("chat", {}).get("chat", {}))
        msgs = chats[cid].get("history", {}).get("messages", {})
        a = msgs.get(mid); q = msgs.get((a or {}).get("parentId"))
        if not a or not q or a.get("role") != "assistant" or q.get("role") != "user": continue
        qa, aa = q.get("content"), a.get("content")
        if not isinstance(qa, str) or not isinstance(aa, str): continue                   # multimodal content
        if q.get("files") or a.get("files") or "<details type=\"tool_calls\"" in aa or a.get("tool_calls"): continue
        if not qa.strip() or not aa.strip() or len(qa) > 1500 or len(aa) > 2500: continue
        aa = aa.split("</details>")[-1].strip() if aa.lstrip().startswith("<details") else aa    # drop thinking blocks
        yield {"id": mid, "user": uid[:8], "model": data.get("model_id", "?"),
               "messages": [{"role": "user", "content": qa}, {"role": "assistant", "content": aa}]}

if __name__ == "__main__":
    db, optin = sys.argv[1], {l.strip().lower() for l in sys.argv[2].split(",") if l.strip()}
    for r in rows(db, optin): print(json.dumps(r))
