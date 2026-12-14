# Overclocking from the OS (2026-12-14)

Mike: "full send on everything". Done inside a sudo window; every change is reversible (reboot, or
`systemctl disable llm-tuning` + reboot for the GPU lines).

## GPU (GTX 970)
| Setting | Before | After |
|---|---|---|
| Power limit | 170 W (default) | 187 W (card max), `nvidia-smi -pl 187` |
| Memory clock under CUDA | 3004 MHz (P2 state) | 3505 MHz (P0), `nvidia-smi -ac 3505,1392` |

- **The find: CUDA work ran the memory at 3004 MHz, not the rated 3505.** NVIDIA drops GeForce cards to
  the P2 state for compute. Application clocks keep it in P0. This is the card's rated speed, not an
  overclock, so it can't corrupt results.
- Gemma 4 E2B Q4_0 (llama-bench, FA on, ub 1024): tg256 69.43 -> **75.52 tok/s (+8.8%)**, pp2048 1811 -> 1842.
- Qwen3.6-35B-A3B (-ncmoe 38 -t 8): tg128 18.01 -> **18.54 (+2.9%)**, pp512 88.0 -> 87.2 (no change).
  Most of its work is on the CPU and DDR3.
- Power during Gemma prompt processing reached 177 W at stock settings (above the old 170 W cap), 188 W with P0;
  71 C max. No throttle reasons were active.
- Real clock offsets (a true overclock) are not possible: NVML reports the offset range as (0, 0) for this card
  on driver 580. The only other route is an X server with Coolbits; not worth it for a card being replaced.
- Made permanent in `llm-tuning.service` (`scripts/phase7x-persist-tuning.sh`); `-` prefix: a different GPU that
  refuses these values does not fail the unit.

## CPU (i7-4770K)
- Already overclocked by HP: MSR 0x1AD = 0x29292929, 41x on all cores (stock 4770K: 39/39/38/37).
  0xCE says turbo ratios are programmable, 0x194 OC lock bit is 0, package power limit PL1 90 W / PL2 113 W, unlocked.
- **Writing it is blocked: Secure Boot puts the kernel in lockdown (integrity), and lockdown forbids raw MSR
  writes** (`Lockdown: wrmsr: raw MSR access is restricted`). Secure Boot stays on (CLAUDE.md), so the CPU stays at 4.1 GHz.
- Baseline at 41x, stress-ng matrix x8 with result checking, 120 s: 0 failures, 70 C max, 4090 MHz average,
  79 W package (below PL1, so no power throttling). Script: `cpu-step.sh`.
