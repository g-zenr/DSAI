# Hardware inventory

## Coordinator — ASUS ROG Strix G16 (VERIFIED 2026-12-10)
- Windows 11 Home 10.0.26300, PowerShell 5.1
- i5-13450HX, 10 cores / 16 threads
- RAM 16003 MB total; often only 0.5–1.5 GB free at measurement (WSL VM, browser, Claude, Spotify). Free up
  before loading a model — `wsl --shutdown` reclaims what WSL is holding.
- RTX 4050 Laptop, 6141 MiB, driver 621.01; ~5.0–5.6 GB free in practice
- Intel UHD Graphics also present (shows up as a Vulkan device; not used)
- Disk: ~70–110 GB free over the project
- Python 3.12, Git, CMake, Ollama, Tailscale. llama.cpp with CUDA+RPC built inside WSL2 (b12977).
- Smart App Control: enforcing (`VerifiedAndReputablePolicyState=1`) — blocks the unsigned Windows llama.cpp
  binaries, hence the WSL2 build.
- Wi-Fi 192.168.0.174/24. Ethernet not connected.

## Worker 1 — Acer TravelMate (company-owned; authorization confirmed by owner)
- i7-1355U, ~15.7 GB RAM (often 1.8–2.4 GB free)
- RTX 2050, 4096 MiB, driver 528.20 — runs the worker via **Vulkan** (this driver predates what current CUDA
  Windows builds need; no driver change is made on a company device)
- Wi-Fi 192.168.0.149
- Also has WSL and VirtualBox-type adapters (e.g. 192.168.56.1) — use the home-Wi-Fi address, not those
- Runs the official llama.cpp **b12977** win-vulkan-x64 `ggml-rpc-server.exe` from the worker package

## Worker 2 — second Acer (same model; authorization confirmed by owner)
- Wi-Fi 192.168.0.213. Worker package installed, but the RPC server wasn't confirmed listening when tested —
  not yet in service. See [SCALING.md](SCALING.md) and [EXECUTION_STATE.json](../EXECUTION_STATE.json).

## Network
- Home Wi-Fi `192.168.0.0/24`, router `192.168.0.1`.
- LAN latency coordinator→worker: median ~2 ms when idle (earlier samples over congested Wi-Fi were far
  spikier — see [NETWORK_VALIDATION_REPORT.md](NETWORK_VALIDATION_REPORT.md)). Not the bottleneck.

## Models kept (outside the repo, in `%USERPROFILE%\distributed-ai-data\models\`)
| File | Size | SHA-256 |
|---|---|---|
| Qwen3-8B-Q4_K_M.gguf | ~5.0 GB | `d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785` |
| Qwen3-14B-Q4_K_M.gguf | 9,001,752,960 B | `500a8806e85ee9c83f3ae08420295592451379b4f8cf2d0f41c15dffeb6b81f0` |

Earlier 4B, 8B-Q6_K, 14B-Q5_K_M and 30B files were downloaded and later deleted to save space. Existing Ollama
models on the ROG (Qwen, bge-m3, nomic-embed-text) were never modified.

## Hard ceiling
Do not load anything larger than Qwen3-14B-Q4_K_M on this hardware — a 30B attempt preceded a hard restart of
the coordinator. See [EXPERIMENTS.md](EXPERIMENTS.md#model-size-vs-hardware).
