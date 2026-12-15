# Project history

How this POC got from "nothing runs on the worker" to "a model answers across two laptops," in order, including
the dead ends — so the reasoning behind the current shape is on record. Raw numbers live in `results/`; dated
verdicts in [POC_ACCEPTANCE_REPORT.md](POC_ACCEPTANCE_REPORT.md).

## 1. Discovery and the Smart App Control wall
Inventoried both laptops ([HARDWARE_INVENTORY.md](HARDWARE_INVENTORY.md)). The official llama.cpp Windows
binaries are unsigned, and the coordinator's Smart App Control blocks them. Ollama's signed build runs but has
**no RPC support** ("RPC not supported in this build"). So neither out-of-the-box option could do distributed
inference on the coordinator. ([RUNTIME_COMPATIBILITY_REPORT.md](RUNTIME_COMPATIBILITY_REPORT.md))

## 2. Local baseline first (B01)
Before touching a second machine, proved single-GPU inference worked on the coordinator and built the
benchmark harness and dashboard. ([BENCHMARK_REPORT.md](BENCHMARK_REPORT.md))

## 3. The WSL2 workaround
Rather than turn Smart App Control off (weakens the whole laptop) the choice was to build llama.cpp with CUDA
and RPC **inside WSL2 Ubuntu-24.04**, which SAC doesn't police. Pinned to tag `b12977` / commit `1579b02…`.
The worker uses the official Windows release of the same tag, over Vulkan (the Acer's driver is too old for
current CUDA Windows builds, and company drivers aren't changed).

## 4. Loopback RPC, then the real link
`loopback-rpc-test.sh` ran the RPC client and worker on the same RTX 4050 to prove the path without a second
device — and deliberately killed the worker mid-request: the whole model server aborted ("Remote RPC server
crashed"), confirming there's **no local fallback**. Then, with the owner's authorization confirmed, the first
genuine two-laptop run succeeded (B06): one model split across both GPUs, answering.

## 5. The honest early result: splitting was far slower
The first distributed 4B runs were ~2–6 tok/s versus ~65 tok/s on the coordinator alone — splitting was
*dozens of times slower*. Network studies showed Wi-Fi was spiky but idle latency was ~2 ms, so the link wasn't
the whole story; the weak worker GPU and per-token RPC overhead were. The lesson, kept throughout: **splitting
only pays off once the model doesn't fit on the coordinator alone.** ([EXPERIMENTS.md](EXPERIMENTS.md))

## 6. Bigger models — and a hard limit
Worked up through 8B Q4, 8B Q6_K and 14B Q4 (which needs the split, since it doesn't fit in 6 GB). A 30B
attempt preceded a **hard restart of the coordinator laptop**. Cause unproven, but the response was firm: load
nothing larger than **Qwen3-14B-Q4_K_M** on this hardware, keep context modest, and a RAM watchdog is available
during loads. Extra downloaded models were later deleted to save disk.

## 7. The chat dashboard
The UI grew from a bare test page into a small chat app: streaming answers, short/medium/full length presets,
conversation memory, a per-laptop layer view, and an "Under the hood" tab with saved comparisons and CSV
export. ([CODE_REFERENCE.md](CODE_REFERENCE.md))

## 8. Worker packaging and auto-start
`build-worker-package.ps1` produces a hash-verified, self-contained zip (official binaries + signature-checked
VC++ runtime + scripts), so the worker needs nothing installed. `autostart.ps1` was added to start the worker
at sign-in **only on the recognized home network** (by router MAC), stopping it when the laptop leaves.
([WORKER_GUIDE.md](WORKER_GUIDE.md))

## 9. Optimization: the split-ratio experiment (2026-12-15)
With two laptops working, the question became "what's the fastest, steadiest split?" A controlled sweep
(50/50, 60/40, 70/30, 80/20; full reload + 3 runs each) found **80/20 both fastest and far more consistent**
(~14 tok/s vs ~9 and wildly variable at balanced splits). Made 80/20 the default.
([EXPERIMENTS.md](EXPERIMENTS.md#split-ratio-experiment-2026-12-15))

## 10. Second worker — still open
A second Acer was authorized and the package installed, but its RPC server wasn't listening when tested (ruled
out firewall — a local self-test on that laptop also failed). Root cause not yet found; two-worker runs remain
untested. ([SCALING.md](SCALING.md), [EXECUTION_STATE.json](../EXECUTION_STATE.json))

## Dead ends and things deliberately not done
- **Turning Smart App Control off** — rejected; WSL2 instead.
- **Updating the worker's GPU driver** — rejected on a company device; used Vulkan with the existing driver.
- **A website that silently installs/downloads the worker on a visitor's machine** — declined; that's a
  drive-by-install pattern. Distribution is by visible, labeled download / USB / LAN share only.
- **Exposing RPC beyond the LAN, port forwarding, disabling firewall/AV** — never done; see
  [../SECURITY.md](../SECURITY.md).
