# Experiments and results

Raw data for everything below is in `results/` (one JSON/JSONL file per experiment). This document is the
readable summary; the historical reports in this folder (`POC_ACCEPTANCE_REPORT.md` and friends) are earlier,
superseded snapshots kept for the project's history, not current guidance.

## Model size vs. hardware

| Model | Fits on coordinator (RTX 4050, 6GB) alone? | Notes |
|---|---|---|
| Qwen3-8B-Q4_K_M | Yes | Splitting is *slower* than running alone — see below |
| Qwen3-14B-Q4_K_M | No (spills) | Splitting is required; ~4.4–4.9 tok/s at 70/30 |
| Qwen3-30B-A3B | Attempted, not completed | Preceded a hard restart of the coordinator laptop (unproven cause). **Do not retry on this hardware.** |

## Splitting only helps once the model doesn't fit alone

| Model | Coordinator alone | Coordinator + worker |
|---|---|---|
| Qwen3-8B-Q4_K_M | **36.9 tok/s** | 8.7–14.0 tok/s (split-dependent, see below) |
| Qwen3-14B-Q4_K_M | doesn't fit | 4.4–4.9 tok/s |

For a model that fits in the coordinator's own VRAM, splitting adds the worker's slower GPU and a network hop
to every token for no benefit — it's strictly slower. Use `-RogOnly` for anything 8B and under on this
hardware; only split when the model needs the extra VRAM.

## Split-ratio experiment (2026-12-15)

Question: once splitting is in play, which `--tensor-split` ratio between coordinator and worker gives the
best, most *consistent* tokens/second? Method: `scripts/wsl/split-experiment.sh` — same model
(Qwen3-8B-Q4_K_M, used here as a stand-in load since it's fast to iterate on), same prompt, full model reload
per ratio, three timed runs each. Raw data: `results/split-experiment.jsonl`.

| Split (coordinator/worker) | Run 1 | Run 2 | Run 3 | Average |
|---|---|---|---|---|
| 50/50 | 14.1 | 4.4 | 9.6 | 9.4 tok/s |
| 60/40 (old default) | 12.9 | 9.4 | 5.6 | 9.3 tok/s |
| 70/30 | 15.1 | 13.0 | 13.1 | 13.7 tok/s |
| **80/20 (new default)** | **15.9** | **13.2** | **12.8** | **14.0 tok/s** |

**Finding:** giving the coordinator more of the model (80/20) is both faster on average and far more
consistent than a more "balanced" split. At 50/50 and 60/40, the weaker worker GPU becomes an unpredictable
bottleneck — run-to-run speed swings nearly 3x. At 80/20, the worker does little enough that its slower,
Vulkan-backed GPU stops being the limiting factor as often.

This is a two-device finding specific to this hardware pairing (RTX 4050 vs RTX 2050, CUDA vs Vulkan). A
different worker GPU, or a third device, would need its own sweep — `split-experiment.sh` is written to be
re-run for that.

**Applied:** `scripts/start-ui.ps1`'s default `-Split` is now `80,20` (previously `60,40`).

## Network

- LAN ping to the worker: median ≈2 ms, effectively negligible next to per-token compute time.
- The worker's RPC server appears to accept one client connection at a time — a second probe while a session
  is active is refused, which looks like a dropped connection from outside but isn't.

## Open / not yet run

- A second worker laptop (two-worker split) — package installed, but its `ggml-rpc-server.exe` isn't actually
  listening yet; not a firewall issue (a local self-test on that machine also fails), root cause not yet found.
- Batch size (`-b`/`-ub`) and context size tuning.
- 14B-specific split sweep (today's sweep used 8B as a fast proxy; 14B's larger VRAM footprint could shift the
  optimal ratio).
