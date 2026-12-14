Home lab chat LLM build plan
Dec 12, 2026 · @Mike
Setup from Windows to Remote Control
You need one USB stick (8 GB or more) and this PC only. No second PC is necessary. A phone helps for the sign-in step.
Warning: the Ubuntu install erases the full SSD, including Windows. Copy any files you want to keep first.
A. Make the boot USB (in Windows)
1.  Download the Ubuntu Server 26.04 LTS ISO (latest 26.04.x) from ubuntu.com/download/server.
2.  Download Rufus from rufus.ie (portable version is fine).
3.  Put in the USB stick. All data on it is erased.
4.  In Rufus: Device = the USB stick. Boot selection = the Ubuntu ISO. Partition scheme = GPT (UEFI). If the BIOS has no UEFI, use MBR.
5.  Click Start. If Rufus asks for ISO or DD mode, select ISO (recommended). Wait until "READY".
B. BIOS settings (old board)
1.  Restart. Press the BIOS key during boot (usually Del or F2). The one-time boot menu key is usually F8, F11 or F12.
2.  Set boot mode to UEFI (not CSM or Legacy), if the board has it.
3.  Set Secure Boot = Disabled. Reason: the NVIDIA driver module is not signed for Secure Boot without extra steps.
4.  Set SATA mode to AHCI (not RAID).
5.  Optional: set "Restore on AC power loss" = Power On, so the server starts again after a power cut.
6.  Save, then boot from the USB stick.
C. Install Ubuntu Server
1.  Select "Try or Install Ubuntu Server". Language and keyboard: English (US).
2.  Install type: Ubuntu Server (not minimized).
3.  Network: use a wired connection if possible. Accept DHCP.
4.  Proxy: blank. Mirror: default.
5.  Storage: Use an entire disk, select the SSD, keep LVM. Do not encrypt (encryption stops an unattended reboot).
6.  Profile: your name, server name llm-lab, username mike, a strong password.
7.  Ubuntu Pro: skip.
8.  Select Install OpenSSH server.
9.  Featured snaps: select none.
10.  Do not install third-party NVIDIA drivers here.
11.  When done, remove the USB and reboot.
D. First login and updates
Log in at the console. Run each line:
ip -4 a
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y git curl tmux build-essential
sudo reboot
Write down the IP address (for example 192.168.1.50). After this, you can do all the next steps over SSH from Windows: ssh mike@192.168.1.50.
E. Install Claude Code and sign in
curl -fsSL https://claude.ai/install.sh | bash
exec bash -l
claude --version
claude auth login
For claude auth login, select the claude.ai account option. The server has no browser, so open the link it shows on your phone or Windows PC, sign in, and paste the code back if it asks.
F. Start Remote Control for the project
mkdir -p ~/llm-lab && cd ~/llm-lab
tmux new -s rc
claude remote-control --name "llm-lab"
1.  Answer y to Trust ~/llm-lab? and to Enable Remote Control?.
2.  Leave it running. Press Ctrl+B, then D, to detach. The process continues. To return: tmux attach -t rc.
3.  Tell me in this thread that it is running. Then I start the work on the PC from here. In Phase 1, I make this a systemd service so it starts after each reboot.
If the PC reboots before then, run tmux new -s rc and cd ~/llm-lab && claude remote-control again.
Summary
The GTX 970 can run a useful chat LLM. Use Ubuntu Server 26.04 LTS, NVIDIA driver 580, CUDA toolkit 12.9, and llama.cpp 1.1 or later built from source. Run 2B to 4B dense models at 4 bit fully in the GPU, and a 35B MoE model (3B active) with its experts in system RAM. Use Open WebUI for chat.
Key decisions:
• Engine: llama.cpp from source, not Ollama first. Ollama hides the internals that you want to learn. Add Ollama later for comparison. Pin release 1.1.1 or later. Qwen4 needs a build from 3 Dec 2026 or later.
• Backend: CUDA first, because on Maxwell it reads prompts 3.4x faster than Vulkan. Add a third build with the Maxwell decode patch. ik_llama.cpp is not an option, because its CUDA path needs Turing or newer.
• CUDA: stay on toolkit 12.9. CUDA 13 cannot compile for Maxwell (sm_52).
• Driver: 580 is the last branch for Maxwell. It now gets only security fixes. Plan for this end of life.
• VRAM budget: 3.4 GB, not 4 GB. The last 0.5 GB is slow.
• Expected speed: about 30 to 48 tokens/s for a 2B-class model fully in VRAM (measured on a GTX 970, June 2026). For a 35B MoE with experts in RAM, estimate 13 to 20 tokens/s (a GTX 1650 4 GB with DDR4-2133 measured 20.6).
• Effort: this plan does not need Fable or a Max plan. The work is setup and learning, not hard reasoning.
Hardware facts and limits
The GTX 970 is supported today, but on a legacy path. Each layer of the stack has a fixed last version for Maxwell.
Layer
Status for GTX 970 (Maxwell, compute 5.2)
Effect on plan
VRAM
4 GB total. 3.5 GB fast, 0.5 GB slow
Keep model + KV cache under about 3.4 GB
NVIDIA driver
580 is the last branch. 590 and later drop Maxwell. 580 gets quarterly security fixes only
Pin driver 580. Ubuntu 26.04 ships 580.196.07 (Dec 2026)
CUDA toolkit
12.9 is the last toolkit that compiles for sm_50/52. CUDA 13 removes it
Install toolkit 12.9 next to driver 580
PyTorch
CUDA 12.6 wheels stop at PyTorch 2.15
Training or fine-tune labs need an old PyTorch or CPU. Inference is not affected
llama.cpp
CUDA build with CMAKE_CUDA_ARCHITECTURES=52 works (June 2026, and v1.1.1 in Dec 2026). Flash Attention works on sm_52. Vulkan backend also works
Primary engine
Ollama
Supports compute 5.0+ with driver 570 or newer. Vulkan is optional
Optional, for comparison
CPU
Unknown. AVX2 is present on Haswell (4th gen) and later. Sandy and Ivy Bridge have AVX only. An ENVY Phoenix 860 has an i7-6700 (AVX2), DDR4-2133, 4 slots, 64 GB max
CPU fallback and MoE speed depend on this and on RAM bandwidth. Need exact model
Fallbacks if CUDA fails: (1) llama.cpp Vulkan backend on driver 580, (2) CPU only. Both are also good experiments, because you can compare the backends on the same model.
Recommended stack
Use a headless Linux server with each layer installed by hand, so that each part is visible.
Layer
Choice
Reason
OS
Ubuntu Server 26.04 LTS, GA kernel, no desktop
Has driver 580 in the official repo. Desktop wastes VRAM and RAM
Driver
nvidia-driver-580 (apt, held with apt-mark hold)
Last Maxwell branch. Hold stops an upgrade to a branch without Maxwell
CUDA
Toolkit 12.9 (NVIDIA repo)
Last toolkit for sm_52
Engine
llama.cpp, built from source with CUDA (sm_52) and, as a second build, Vulkan. A third build: CUDA with the Maxwell decode patch
Source code is readable C/C++. Exposes every setting
Server
llama-server (OpenAI-compatible API), run as a systemd service
Same API shape as cloud LLMs
Chat UI
Open WebUI in Docker, connected to http://host.docker.internal:PORT/v1
Mature chat UI, history, multi-model
Remote access
SSH + Tailscale (optional)
Use from other devices in the home
Source control
Private GitHub repo under Mike for configs, scripts, notes
Rebuild the PC from the repo
Models and quantization
VRAM budget 3.4 GB = weights + KV cache + CUDA buffers (about 0.3 GB). Use GGUF files. For MoE models, only the attention, shared expert and output weights need the GPU. The experts go to system RAM.
Track
Model (release)
Quant and file size
Placement
Speed on this PC
Fast dense
Gemma 4 E2B (Apr 2026)
QAT Q4_0, 3.2 GB
All in GPU, up to 16k context
42 to 48 tok/s (measured on a GTX 970)
Best small dense
Qwen3.5-4B (Mar 2026), hybrid Gated DeltaNet attention
Q4_0 2.78 GB or IQ4_XS 2.67 GB
All in GPU
25 to 35 tok/s (estimate)
Dense test
Gemma 4 E4B (Apr 2026)
QAT, 4.22 GB
GPU, with per-layer embeddings on CPU (-ot per_layer_token_embd=CPU)
Test. Fit in 3.4 GB not confirmed
Low-bit test
Bonsai 9B (PrismML, 2026)
Q2_0, about 2.5 GB (estimate)
All in GPU. Upstream llama.cpp reads Q2_0 from b11556
Test
MoE, proven
Qwen3.6-35B-A3B (Apr 2026)
UD-IQ3_XXS 13.2 GB (16 GB RAM) or UD-Q4_K_M 22.1 GB (32 GB RAM)
Attention and KV in GPU, experts in RAM
13 to 20 tok/s (estimate)
MoE, newest
Qwen4-35B-A3B (4 Dec 2026), n-gram table and MTP
UD-IQ2_XXS: 2.10 GB GPU part, 9.76 GB experts, 11.5 GB n-gram table
GPU, RAM and SSD
Test. Needs llama.cpp from 3 Dec 2026
Dense 7B to 9B
Qwen3.5-9B (Mar 2026)
Q4_K_M
Split GPU and CPU (-ncffn N)
5 to 10 tok/s (estimate). The MoE rows are faster
Start model: Gemma 4 E2B QAT Q4_0. It measured 47.6 tokens/s on a GTX 970 and is the fastest tested quant. Then Qwen3.5-4B for quality, then the MoE track in Phase 7X. I will confirm current model names at download time, because small models change often.
Phased plan
Each phase has a build step, a lesson, and an experiment. Do not start a phase before the gate of the last phase passes. Claude does the build steps through a Remote Control session on the PC.
1.  Phase 0: Inventory. Read hardware facts (lscpu, lspci, free, lsblk). Mike installs the OS first (see the top section).
    ◦ Gate: hardware facts known.
2.  Phase 1: Base OS. Install Ubuntu Server 26.04 LTS, SSH, a non-root admin user, firewall, GitHub repo for configs.
    ◦ Lesson: what an inference server needs from the OS (drivers, memory, swap, NUMA does not apply here).
    ◦ Gate: SSH login works, repo has first commit. Then do Task W (Wi-Fi).
3.  Phase 2: Driver and CUDA. Install driver 580, hold it, install toolkit 12.9. Run deviceQuery and a bandwidth test.
    ◦ Lesson: driver vs. runtime vs. toolkit, compute capability, PTX vs. SASS.
    ◦ Experiment: write a small CUDA kernel (vector add). Measure memory bandwidth in the 3.5 GB and the 0.5 GB areas.
    ◦ Gate: nvidia-smi shows the GTX 970, deviceQuery passes. Then do Task R (TV resolution).
4.  Phase 3: CPU-only llama.cpp. Build llama.cpp for CPU. Run a 1B model with llama-cli and llama-bench.
    ◦ Lesson: GGUF file layout, the forward pass, why generation is memory-bandwidth bound.
    ◦ Experiment: measure tokens/s vs. thread count. Compare result with RAM bandwidth.
5.  Phase 4: Tokenization. Use llama-tokenize and the GGUF vocab.
    ◦ Lesson: BPE and SentencePiece, special tokens, chat templates.
    ◦ Experiment: count tokens for English, SQL, code, and other languages. Break a chat template and see the output change.
6.  Phase 5: GPU offload. Build llama.cpp with CUDA (sm_52) and a second build with Vulkan.
    ◦ Lesson: layers, -ngl (number of GPU layers), PCIe transfer, prefill vs. decode.
    ◦ Experiment: sweep -ngl from 0 to all on a 4B dense model, and -ncmoe on a 35B MoE. Plot tokens/s. Compare stock CUDA, patched CUDA, Vulkan and CPU, with -fit off.
    ◦ Gate: 2B to 4B model runs fully in GPU at 25+ tokens/s.
7.  Phase 6: Quantization. Download an F16 model, quantize it yourself with llama-quantize.
    ◦ Lesson: block quantization (Q4_0, K-quants, IQ quants), importance matrix, QAT vs. post-training quantization.
    ◦ Experiment: Q8_0, Q6_K, Q4_K_M, Q3_K_M, Q2_K, IQ4_XS and QAT Q4_0 on one model, with and without an imatrix. Measure size, speed, and perplexity (llama-perplexity). Also measure KL divergence (--kl-divergence). On Maxwell, Q4_0 decodes fastest.
8.  Phase 7: KV cache and context.
    ◦ Lesson: attention, KV cache size formula, GQA, Flash Attention, KV cache quantization.
    ◦ Experiment: calculate KV cache size by hand, then compare with the log. Increase context until out of memory. Test -fa on against -fa off, and KV types f16, q8_0 and f8_e4m3 (-ctk, -ctv). A bare -fa now takes the next word as its value.
9.  Phase 7X: Bleeding-edge track. MoE expert offload, the Maxwell decode patch, and speculative decoding. See the section after this list.
    ◦ Gate: a 35B MoE runs at 12+ tokens/s with 16k context, and the benchmark table is in the repo.
10.  Phase 8: Sampling.
    ◦ Lesson: logits, softmax, temperature, top-k, top-p, min-p, repeat penalty, seed.
    ◦ Experiment: same prompt, sweep each setting. Get token probabilities from the server API and inspect them.
11.  Phase 9: Serve and chat. Run llama-server as a systemd service. Install Open WebUI in Docker.
    ◦ Lesson: OpenAI-compatible API, streaming (SSE), continuous batching, parallel slots.
    ◦ Experiment: send raw curl requests. Run 2 parallel users and measure the effect.
    ◦ Gate: chat works from another device in the home.
12.  Phase 10: Extensions (optional). Ollama comparison, RAG with an embedding model, tool calling, a small LoRA fine-tune on CPU or a rented GPU.
Bleeding-edge track (Phase 7X, after Phase 7)
The largest gain on this card is a 35B MoE model with its experts in system RAM, not a better small model. A 4 GB GTX 1650 with DDR4-2133 runs Qwen3.6-35B-A3B at 20.6 tokens/s. The next gains are Flash Attention, Q4_0-type weights, and a Maxwell decode patch.
Technique
Setting
Effect (measured, unless marked estimate)
Use
Flash Attention
-fa on
GTX 970, Gemma 4 E2B, 7.7k-token prompt: decode 24.3 to 42.5 tok/s, 430 MB less VRAM
Always
Dense weight format
Q4_0 or QAT Q4_0
GTX 970, Gemma 4 E2B: Q4_0 47.6 tok/s, Q2_K 32.8, IQ3_M 30.7, Q3_K_M 29.6. Maxwell has no fast int8 dot product (dp4a), so complex formats cost more
Default for dense models
Maxwell decode patch
21-line mmvq.cu patch for llama.cpp v1.1.1
Quadro M4000 (same GM204 chip): Gemma 3 4B Q4_K_M 19.1 to 29.2 tok/s. Prompt speed does not change. Not upstream
Third build. Read the diff first
Vulkan backend
-DGGML_VULKAN=ON
M4000: decode 29.8 tok/s (stock CUDA 19.1), but prompts 69 tok/s against CUDA 236
Compare only
MoE expert offload
-ngl 99 -ncmoe N (start with all layers, then lower N)
GTX 1650 4 GB, i7-7700, DDR4-2133: Qwen3.6-35B-A3B Q4_K_M 20.6 tok/s decode, 66 tok/s prompt, 3,665 MiB VRAM. That card has dp4a, so expect slower prompts on Maxwell
Main bleeding-edge path
Fit margin
-fitt 256
The default --fit margin is 1024 MiB, which is 25% of this card
Always
KV cache quant
-ctk q8_0 -ctv q8_0
GTX 970, Gemma 4 E2B: decode 24% slower, only 15 MB saved
Only when the context does not fit
FP8 KV cache
-ctk f8_e4m3 -ctv f8_e4m3
New in llama.cpp 1.0. Maxwell has no FP8 hardware, so expect it to be slow (estimate)
Test only
MTP speculative decoding
--spec-type draft-mtp --spec-draft-n-max 1
M4000, Qwen4: code 16.0 to 17.9 tok/s, prose 15.9 to 13.8. A 4 GB RTX A2000 laptop with MoE offload and MTP: about 27 tok/s, 68% acceptance (no clean baseline)
Test per task
N-gram speculative decoding
--spec-type ngram-mod
No draft model and no VRAM cost. Helps when the output repeats the input, for example code edits and RAG
Test
MoE VRAM cache
--moe-cache-mib N
Keeps hot experts in VRAM. The guide says start at 10% of expert size, but 4 GB leaves little room
Test 256 to 512
N-gram table on SSD
-lzm on -ot per_layer_token_embd=CPU
Qwen4 n-gram table (11.5 GB) stays on the SSD. Cold start is slow. With 32 GB RAM and a 2-bit file, also test -lzm off
Qwen4 only
CPU and RAM tuning
MoE decode speed follows RAM bandwidth, so tune RAM and CPU before the GPU. DDR4-2133 dual channel gives 34 GB/s and DDR3-1600 dual channel gives 25.6 GB/s (theoretical, my arithmetic).
1.  Record RAM size, speed and slots: sudo dmidecode -t memory. Use matched sticks in both channels.
2.  In the BIOS, run the RAM at its rated speed, if the HP BIOS allows it.
3.  Set the CPU governor: sudo cpupower frequency-set -g performance.
4.  Threads: start with -t 4 -tb 8 (4 cores, 8 threads). Sweep with llama-bench -t 2,3,4.
5.  Load mode: keep -lm mmap (default). Test -lm none: in the GTX 1650 test it gave 6.8% faster prompts, but load time went from 5 s to 28 s.
6.  Prompt batch: test -ub 1024 and -ub 2048 (default 512). Large batches send experts to the GPU over PCIe, so fewer, larger batches can help (estimate).
7.  PCIe: confirm Gen3 x16 under load: nvidia-smi --query-gpu=pcie.link.gen.current,pcie.link.width.current --format=csv.
8.  Swap: the model must not swap. Set vm.swappiness=10. Watch free -h and vmstat 1 during a chat.
9.  GPU: sudo nvidia-smi -pm 1 (persistence mode). Watch clocks and temperature with nvidia-smi dmon. If clocks drop under load, clean the cooler.
10.  Benchmark with -fit off and fixed settings, because --fit changes unset values without a message.
Target configs
Expected on this PC: A and B at 25 to 48 tok/s. C and D at 13 to 20 tok/s decode and 40 to 70 tok/s prompt (estimate, from the GTX 1650 test scaled to this RAM). Confirm file names on the model card at download time.
# A. Fast chat, all in GPU (measured 42 to 48 tok/s on a GTX 970)
llama-server -m gemma-4-E2B-QAT-Q4_0.gguf -ngl 99 -fa on -c 16384 -fitt 256 \
  --host 127.0.0.1 --api-key-file ~/.config/llama/api-key

# B. Best small model, all in GPU. --fit picks the largest context that fits
llama-server -m Qwen3.5-4B-Q4_0.gguf -ngl 99 -fa on -fitt 256 \
  --host 127.0.0.1 --api-key-file ~/.config/llama/api-key

# C. 35B MoE: attention and KV in GPU, experts in RAM (16 GB RAM: IQ3_XXS; 32 GB: Q4_K_M)
llama-server -m Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf -ngl 99 -ncmoe 40 -fa on -c 16384 \
  -np 1 -t 4 -tb 8 -fitt 256 --host 127.0.0.1 --api-key-file ~/.config/llama/api-key
# Then lower -ncmoe by 1 until nvidia-smi shows about 3.4 GB used.

# D. Qwen4 (needs llama.cpp from 3 Dec 2026). The n-gram table stays on the SSD
llama-server -m Qwen4-35B-A3B-UD-IQ2_XXS.gguf -ngl 99 -cmoe -fa on -c 16384 \
  -lzm on -ot per_layer_token_embd=CPU -np 1 -t 4 -tb 8 -fitt 256 \
  --host 127.0.0.1 --api-key-file ~/.config/llama/api-key
Gate: a llama-bench table for A, B and C on stock CUDA, patched CUDA and Vulkan, logged in the repo.
Security hardening (Phase 1H, right after Phase 1)
The rules: Claude does not reach other LAN devices without Mike's permission, and Claude never attacks or tries to get into websites or systems without authorization. The second rule is fixed, and no setting turns it off. The plan enforces both rules with technical controls as well as with instructions, so a bad command or a prompt injection cannot break them.
Control
How
Why
SSH keys only
Copy Mike's key from Windows (ssh-keygen, then ssh-copy-id). Set PasswordAuthentication no and PermitRootLogin no
Stops password guessing
Firewall in
ufw default deny incoming. Allow SSH (22) and Open WebUI (3000) from the LAN subnet only
Nothing is open to the internet
Firewall out to LAN
Block outbound to private ranges (10/8, 172.16/12, 192.168/16) except the router (DNS, DHCP)
Enforces "no other LAN devices" in the kernel, not only in a prompt. Mike opens a host on request
Services bound locally
llama-server on 127.0.0.1 only. Open WebUI on the LAN only, never port-forwarded on the router. Use llama.cpp 1.0 or later (CORS and SSRF fixes), set --api-key-file, and keep --allow-unauthenticated-tools off
The LLM API has no auth
Docker and UFW
Docker bypasses UFW for published ports. Publish as 127.0.0.1:3000 plus a reverse proxy, or use the DOCKER-USER chain
A common hole on Ubuntu
Automatic security updates
unattended-upgrades for security only. NVIDIA driver and kernel held, with reboots done by hand
Patches without breaking the driver
Least privilege for Claude Code
Claude Code runs as user mike with no passwordless sudo. Mike types the sudo password, or approves a short sudoers list
A root-owned file that Claude cannot change holds the limits
Claude Code limits
Root-owned /etc/claude-code/managed-settings.json with deny rules (for example nmap, ssh to other hosts, edits to firewall or sudoers)
Claude cannot change its own limits
Accounts
Open WebUI admin account with a strong password, signup disabled
No guest users
Monitoring
fail2ban on SSH, journalctl review, a weekly lynis audit
Find problems early
Backup
Configs and notes in the private GitHub repo. No secrets in the repo
Rebuild from the repo
Third-party code
Build from tagged releases. Read every patch diff before you apply it (for example the Maxwell patch). Download models only from known publishers and check the SHA256 on Hugging Face
Limits supply-chain risk
Gate: lynis score recorded, ss -tlnp shows only the expected ports, and a test from the PC to another LAN device fails.
MCP tools for the local LLM (Phase 9M, after Phase 9)
Yes, the local LLM can use MCP tools. Open WebUI is the MCP client, and the model only chooses which tool to call. Open WebUI v0.6.31 and later connects natively to MCP servers that use Streamable HTTP. For stdio or SSE servers, use the mcpo proxy, which converts them to OpenAPI tools. llama-server 1.1 also has a built-in chat UI (Llama Chat) with server tools and an MCP proxy. Test it as a lighter option, because it needs no Docker.
1.  Start llama-server with --jinja, so the model's chat template formats tool calls.
2.  Use a model trained for tool calls that fits 3.4 GB, for example Qwen3.5-4B at Q4_0 or IQ4_XS. Gemma 4 E2B is a second option. The 35B MoE from Phase 7X is a third option: slower, but a much larger model. I test both at Phase 9M.
3.  In Open WebUI, set function calling to Native for that model.
4.  Start with safe, read-only tools: time, calculator, web fetch of public pages, and a file reader for one notes folder.
5.  Run each MCP server in its own Docker container, as a non-root user, with no access to the LAN. Never give a tool shell or sudo access.
6.  Experiment: count tool-call errors over 20 prompts per model. Read the raw tool-call JSON in the llama-server log.
Expect limits: a 4B model picks the wrong tool or makes bad arguments more often than Claude does. One to three tools per chat works better than ten. This is a good lesson, because it shows why tool use needs a strong model.
Extra tasks: Wi-Fi and TV resolution
Do Task W at the end of Phase 1. Do Task R at the end of Phase 2, not before. Reason: the NVIDIA driver install replaces the display stack, so a resolution fix done before Phase 2 can stop working.
Task W: wireless network card (end of Phase 1)
1.  Identify the card: lspci -nnk | grep -iA3 net and lsusb. Record the chip and the vendor:device ID.
2.  Check that a driver and firmware loaded: ip link, sudo dmesg | grep -iE 'wlan|firmware|80211', rfkill list.
3.  If firmware is missing, install linux-firmware (and wireless-regdb). Some Broadcom chips need bcmwl-kernel-source. Some Realtek USB chips need a DKMS driver from GitHub. I confirm which after step 1.
4.  Configure Wi-Fi with netplan (/etc/netplan/), with wpasupplicant as the backend. Store the Wi-Fi password in a root-only file (mode 600).
5.  Test: unplug Ethernet, reboot, confirm SSH and Remote Control come back on Wi-Fi.
6.  Gate: link speed and packet loss measured (iw dev, ping), and the result logged in the repo.
My recommendation: keep Ethernet as the main link and Wi-Fi as a fallback. Wi-Fi adds latency and drops, and a drop stops Remote Control. If the PC must move away from the router, Wi-Fi is fine as main.
Needed from Mike: the Wi-Fi network name (SSID). You type the password on the PC yourself, so it does not go into this chat.
Task R: console resolution on the Panasonic plasma TV (end of Phase 2)
1.  Read what the TV reports (EDID): install edid-decode, then edid-decode /sys/class/drm/card*-HDMI-A-*/edid. This lists the modes the TV accepts and its preferred mode. Many older Panasonic plasma panels are 1024x768 or 1366x768 native, but the TV can report other modes.
2.  Enable NVIDIA kernel modesetting and the framebuffer console: nvidia-drm.modeset=1 nvidia-drm.fbdev=1 on the kernel command line (GRUB).
3.  Force the mode with a kernel parameter, for example video=HDMI-A-1:1360x768@60. The connector name comes from /sys/class/drm/.
4.  Set the GRUB menu mode with GRUB_GFXMODE (for example 1360x768,auto) and GRUB_GFXPAYLOAD_LINUX=keep. Then sudo update-grub and reboot.
5.  Set a readable console font: sudo dpkg-reconfigure console-setup (for example Terminus, 16x32).
6.  On the TV: set the picture size or aspect to the mode with no overscan (on Panasonic, often "Full" or "Size 2", or HD size 2). Overscan cuts the edges of the console.
7.  Rollback: keep the old GRUB file. If the screen goes black, SSH in and restore it. The screen is not needed for the server to work.
8.  Gate: GRUB menu and console are sharp, with no cut edges, after a cold boot.
Needed from Mike: the TV model number (on the back label). This tells the native panel resolution.
Info needed from Mike
[ ] Exact i7 model (for example i7-4790K). This tells AVX2 support and RAM bandwidth.
[ ] RAM size, type, speed and stick count (for example DDR4-2133, 2 x 8 GB). 16 GB runs a 35B MoE at 2 to 3 bit. 32 GB runs it at 4 bit.
[ ] SSD size. SATA or NVMe (Qwen4 reads its n-gram table from the SSD). Plan for 100 GB+ of model files.
[ ] Power supply wattage (only for a GPU upgrade).
[ ] Budget limit for an upgrade, if any.
[ ] Which devices will use the chat (phone, laptop) and if access outside the home is needed.
Upgrade options
An upgrade is not necessary to learn the internals. Upgrade only if you want 7B+ models at chat speed, or when driver 580 security fixes stop. Prices are used-market averages, August 2026, US.
Option
Cost (USD)
What it gives
Notes
No change
0
1B to 4B models at about 30 to 48 tokens/s
Good for all learning phases
RAM to 32 GB
about 40 to 100 (DDR3/DDR4, used)
35B MoE (3B active) at 4 bit, about 13 to 20 tok/s (estimate)
Best value for this card. Depends on board slots and RAM type. Check current prices
Used RTX 3060 12 GB
about 260 to 300
7B to 14B at Q4 fully in GPU. Current drivers and CUDA 13
Best value. Needs a 6+2 pin connector and about 550 W PSU
Used RTX 3090 24 GB
about 1,260 to 1,400
24B to 32B at Q4
Needs 750 W+ PSU and space. Old i7 limits little at inference
New RTX 5060 Ti 16 GB
about 680 to 805
14B at Q4 with long context, newest features
Price is far over launch MSRP
My recommendation: start with the GTX 970. If you upgrade, buy RAM first: 32 GB in dual channel opens 4-bit 35B MoE models on this card. A used RTX 3060 12 GB is the next step. Keep the GTX 970 work, because the llama.cpp skills transfer directly.
Challenged assumptions and risks
• "Claude has control over every part of the computer." I disagree with full root for an always-on agent. Run Claude Code as a normal user. Give sudo with a password prompt, or a short sudoers list for apt, systemctl and docker. This limits damage from a bad command or a prompt injection in a downloaded file.
• "Old hardware means we must get creative." Partly false. Small models at 3 to 4 bit run well on this GPU. The real limit is software end of life, not speed.
• "Ollama is the easy path." It is easy, but it hides the build, the quantization and the offload logic. For your goal, llama.cpp first is better.
• "A chat LLM on 4 GB is like Claude." False. A 2B to 4B model is good for simple chat and learning. It is weak at long reasoning and facts. Set this expectation now.
• Risk: driver end of life. 590+ drops Maxwell. A kernel update can break the 580 DKMS module. Mitigation: hold the driver, use the GA kernel, test kernel updates, keep a known-good kernel in GRUB.
• Risk: slow 0.5 GB VRAM area. If speed falls when VRAM use goes above 3.5 GB, lower context or quant. Phase 2 measures this.
• Risk: future llama.cpp drops sm_52. Mitigation: pin a known-good release tag (v1.1.1 or later) in the repo.
• "4 GB is only for small dense models." False. MoE models with about 3B active run with the experts in RAM. A 4 GB GTX 1650 ran Qwen3.6-35B-A3B at 20.6 tokens/s. The GPU holds attention and KV cache, and RAM bandwidth sets the speed.
• "ik_llama.cpp is faster." Not on this card. Its CUDA path needs Turing or newer. Its CPU path (AVX2) is a valid Phase 3 experiment.
• "Quantize the KV cache to save VRAM." Not by default on Maxwell. q8_0 KV made decode 24% slower on a GTX 970. Turn on Flash Attention first.
• Risk: third-party Maxwell patch. It is AI-written, not upstream, and tested only on a Quadro M4000. Mitigation: read the diff, keep the stock build, compare KL divergence.
• Risk: MoE on 16 GB RAM. The experts, the OS and Open WebUI share RAM. If the system swaps, speed falls. Mitigation: pick a quant that leaves 3 GB of RAM free.
Sources
• NVIDIA: GPU architecture support guide for CUDA developers (CUDA 12.9 last for Maxwell, driver 580 last branch)
• KitGuru: NVIDIA drops Maxwell and Pascal with 590 Linux driver (Dec 2025)
• Ubuntu 26.04 nvidia-graphics-drivers-580 package (580.196.07, Dec 2026)
• Ollama GPU support
• Gemma 4 on a GTX 970, part 1 (llama.cpp CUDA sm_52 benchmark, June 2026)
• Open WebUI: connect llama.cpp
• Used RTX 3060 12 GB prices, 2026 (Aug 2026)
• Gemma 4 on a GTX 970, part 3 (Flash Attention and KV cache on sm_52)
• llama.cpp-maxwell patch (Maxwell MMVQ patch, M4000 benchmarks, Vulkan comparison, Dec 2026)
• Qwen3.6-35B-A3B on a GTX 1650 4 GB (MoE offload, measured, Sep 2026)
• 35B MoE on a 4 GB RTX A2000 laptop (MoE offload with MTP)
• llama-server README (current flags and defaults)
• llama.cpp flag changes 2026 (-lm, --fit, -lzm, -ncffn)
• llama.cpp MoE cache (--moe-cache-mib, RAM and disk tiers)
• llama.cpp 1.0 (Nov 2026, FP8 KV cache, server security fixes)
• qwen4-local-fit (Qwen4 tensor sizes per quant)
• Run Qwen4-35B-A3B on 8 to 16 GB GPUs (Qwen4 flags, needs llama.cpp from 3 Dec 2026)
• Qwen3.5 / 3.6 / 3.8 release list
• Unsloth Qwen3.6-35B-A3B GGUF (quant sizes)
• bartowski Qwen3.5-4B GGUF (quant sizes)
• Unsloth Gemma 4 QAT (QAT file sizes)
• PrismML llama.cpp guide (Bonsai, Q2_0 upstream from b11556)
• ik_llama.cpp (CUDA needs Turing or newer)
• HP ENVY Phoenix 860 RAM (i7-6700, DDR4-2133, 4 slots, 64 GB max)
