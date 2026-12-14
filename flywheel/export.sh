#!/bin/bash
# Flywheel step 1 (root: it needs docker). Reads Open WebUI's DB read-only inside the container; appends NEW liked rows.
set -euo pipefail
D=/var/lib/llm-lab/flywheel
optin=$(grep -v '^#' $D/optin.txt | tr '\n' ',' || true)
[ -n "$optin" ] || { echo "nobody opted in"; exit 0; }
docker exec -i open-webui python3 - /app/backend/data/webui.db "$optin" < /opt/llm-flywheel/export_liked.py > $D/liked.export
python3 -I - <<'PY'
import json
D = "/var/lib/llm-lab/flywheel"
old = [json.loads(l) for l in open(D + "/liked.jsonl")] if __import__("os").path.exists(D + "/liked.jsonl") else []
ids = {r["id"] for r in old}; new = [json.loads(l) for l in open(D + "/liked.export") if json.loads(l)["id"] not in ids]
with open(D + "/liked.jsonl", "a") as f:
    for r in new: f.write(json.dumps(r) + "\n")
print(f"liked answers: {len(old) + len(new)} total, {len(new)} new this export")
PY
rm -f $D/liked.export; chown mike:llama $D/liked.jsonl 2>/dev/null || true; chmod 640 $D/liked.jsonl 2>/dev/null || true
