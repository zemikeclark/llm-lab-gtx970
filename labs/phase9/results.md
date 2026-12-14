# Phase 9: serve it (2026-12-13)

Install: `scripts/phase9-serve.sh` (sudo). Design and threat notes: `docs/security.md`.

## What runs
| Piece | Where | Who can reach it |
|---|---|---|
| llama-server, router mode, presets `config/models.ini`, one model in VRAM at a time (`--models-max 1`) | systemd `llama-server.service`, user `llama`, frozen copy of the patched build in `/opt/llama.cpp-maxwell` | 127.0.0.1:8080 only, API key required (`/etc/llm-lab/api-key`, root:llama 640) |
| Open WebUI | Docker, `--network host`, port 3000, image `ghcr.io/open-webui/open-webui@sha256:e395a164…ee5ee6c` | home LAN only (ufw: 3000/tcp from 192.168.1.0/24) |
| Pixel office | TV, tty2 | nobody (reads the key to show model + chat status) |

The patched build's RUNPATH points into /home, which the sandbox hides (`ProtectHome`), so the unit sets
`LD_LIBRARY_PATH=/opt/llama.cpp-maxwell`. Docker would normally bypass ufw for published ports; host
networking avoids that, so the ufw rule is the real gate.

Presets: `gemma-4-e2b-fast` (loads at boot, thinking off), `qwen3.5-4b`, `qwen3.6-35b-a3b-smart`
(the Phase 7X setting: `-ncmoe 38 -t 8 -ub 1024`, 16k context, thinking on). All: FA on, `-np 1`, GPU sampling.

## Experiments (`labs/phase9/api-test.sh`, raw output in `api-test-*.txt`)
| | Gemma E2B | Qwen 35B |
|---|---|---|
| Key check | no key → 401 | same |
| Streaming: first token | 85 ms | 2.5 s |
| Generation | 68.7 tok/s | 15–18 tok/s |
| Two users at once (150-word story each) | A 2.7 s, B 5.2 s | A 14.1 s, B 25.3 s |
| Model swap (Gemma → 35B, first request) | | about 60 s |

**Two users:** with `-np 1` there is one slot, so the second user waits in line. Each still gets the
full speed once it is their turn. More slots would split the KV cache and, on this build, turn FA off
(Phase 7X). For one family that rarely chats at the same moment, a queue is the right trade.

**Streaming** is why chat feels fast: the first words arrive in under 0.1 s on Gemma, before the answer is done.

**Swap:** picking another model in the web UI makes the router stop one and load the other. Expect
about a minute for the 35B (12 GB read from the SSD and spread over GPU and RAM).

Router note: `/metrics` needs `?model=<loaded id>`. Asking for a model that is not loaded does not load it.

## Gate
Chat works from another device in the home: waiting on Mike's phone sign-up.
