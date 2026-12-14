# Phase 9M: tools for the local models (2026-12-13)

Install: `scripts/phase9m-tools.sh` (sudo). Image: `mcp/` (mcpo + `mcp-server-time` + `mcp-server-fetch` +
our own `lab_tools.py`). Experiment: `labs/phase9m/toolcall.py`, raw output `tc-*.txt` (easy) and `tch-*.txt` (hard).

## What runs
| Tool server | Port (127.0.0.1) | Tools |
|---|---|---|
| mcp-time | 8101 | get_current_time, convert_time |
| mcp-fetch | 8102 | fetch (public web page to text) |
| mcp-lab | 8103 | calculate (exact, no `eval`), search_notes, read_note (docs/ and labs/, read-only) |

Open WebUI uses them as OpenAPI tool servers (mcpo turns each stdio MCP server into a small web API).
Native function calling is the default in this Open WebUI version: the model emits the tool call itself through
its chat template (`--jinja`, default on in llama-server).

## Sandbox, and the escape test
Each container: non-root (uid 10001), read-only filesystem, all capabilities dropped, no-new-privileges,
384 MB / 64 processes, published on 127.0.0.1 only, mcpo API key (`/etc/llm-lab/mcpo-key`), public DNS (9.9.9.9).
They live on their own Docker network (172.30.0.0/24). `mcp-egress.service` drops traffic from it to
10/8, 172.16/12, 192.168/16, 100.64/10 (Tailscale), 169.254/16 and multicast.

| Test | Result |
|---|---|
| request without the mcpo key | 401 |
| calculator given `__import__("os").system("id")` | refused |
| read_note `../etc/passwd` | refused |
| fetch tool → PC's own LAN IP, or a private IP | refused by the tool itself |
| raw socket from inside the container → 10.255.255.1, <the PC's LAN IP>:3000, 172.30.0.1:22/3000, Tailscale IP | all blocked (timeout; firewall counter rose) |
| raw socket → example.com:443 | connects |

Two layers: the fetch tool refuses private addresses, and the firewall blocks them even if the tool is fooled
(for example by a DNS name that points at a home IP).

## Tool-call accuracy (one request per prompt, temperature 0)
Easy: 3 tools, 20 prompts (4 need no tool). Hard: 10 tools (7 decoys, including send_email and delete_file), 20
trickier prompts (7 need no tool).

| Model | Easy | Hard | Time for 20 (hard) |
|---|---|---|---|
| Gemma 4 E2B (thinking off) | 20/20 | 17/20 | 10 s |
| Qwen3.5-4B (thinks) | 20/20 | **20/20** | 86 s |
| Qwen3.6-35B-A3B (thinks) | 20/20 | 19/20* | 625 s |

Gemma's misses are all over-eager calls: "Who wrote Moby-Dick?" → fetch Wikipedia; "boiling point in F?" →
convert 100 C; "Should I delete notes.txt?" → search the notes for it. It never called delete or email.
\*The 35B "miss" answered "9am New York → Berlin" from its own knowledge (3 pm) without the clock. That is
defensible; counted strictly.

**Lesson:** with few tools even a 2B model is fine. With many tools the small model starts reaching for them
when it should just answer. Thinking first (Qwen) fixes that, at a time cost. Best tool model on this card:
**Qwen3.5-4B** (accurate and 7x faster than the 35B). No destructive tools are installed, on purpose.
