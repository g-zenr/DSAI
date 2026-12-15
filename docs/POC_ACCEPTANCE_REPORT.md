# POC acceptance report (2026-12-10)

## Update 2026-12-11 01:23: repeat run with pings alongside
Same configuration: median 6.1 tok/s (3.5-19.3), load 182 s, first answer unchanged. The two runs differ about threefold.
Ping during inference: 3/88 lost, median 5 ms, p95 695 ms, max 1261 ms. This points to Wi-Fi as a major cause; a wired
retest is needed to confirm it. Acer GPU readings have not yet been received.

## Update 2026-12-11 01:10: first two-laptop run (supersedes the verdict and rows below)
**Verdict: PARTIALLY VERIFIED.** One model was split across both laptops and answered. Organizational approval: confirmed by the owner in chat.
- Devices: CUDA0 RTX 4050 (WSL2 CUDA build 1579b02) and RPC0 192.168.0.149 (3979 MiB, matches the RTX 2050).
- `--tensor-split 60,40`: weights 1313 MiB local, 1063 MiB on the Acer (55:45 actual); KV cache and compute buffers on both.
- First measured answer is word for word the local one. Five runs: median 1.9 tok/s (0.6-3.4); load 123 s.
- Same build, ROG only: median 64.8 tok/s (64.7-65.3). Splitting is about 34 times slower on this link.
- Ping right afterwards, link idle: 0/100 lost, median 2 ms. Cause of the slowness is not yet established.
- NOT YET OBSERVED: Acer GPU utilization and its device name in the worker log. Worker disconnect on the Acer, other ratios,
  larger models: NOT TESTED.

## Update 2026-12-11: WSL2 runtime and loopback RPC test
This update replaces the Smart App Control blocker and the RPC and disconnection rows below.
- llama.cpp commit 1579b02 (b12977) built in Ubuntu-24.04 on WSL2 with CUDA 12.8 and RPC (`scripts/wsl/build-llama.sh`).
  Smart App Control stays on; it does not check Linux binaries.
- **Loopback only** (`scripts/wsl/loopback-rpc-test.sh`), client and worker both on the RTX 4050, forced 50:50:
  37/37 layers, weights 1090 MiB CUDA0 + 1286 MiB RPC0, 64 tokens at 52.8 tok/s (one run, not a benchmark).
- Killing the worker mid-request **aborted the whole model server** (exit 134, "Remote RPC server crashed"); the request
  got no response (HTTP 000). Recovery means restarting the server. There is no local fallback.
- Still NOT TESTED: any RPC traffic to the Acer, the RTX 2050, distributed inference.
- The Windows coordinator code and dashboard do not drive the WSL build yet.

## Verdict: NOT ACCEPTED. Distributed inference has not been demonstrated.
A local single-GPU baseline works. No part of the model has ever run on the Acer.

## Blockers
1. **BLOCKED** - Smart App Control on the ROG refuses the official RPC-capable llama.cpp binaries (see compatibility report).
2. **BLOCKED** - No organizational authorization for the company-owned Acer.
3. **FAILED** - Wi-Fi quality: 6% ICMP loss, p95 798 ms.

## Criteria
| Criterion | Status |
|---|---|
| ROG hardware revalidated; RTX 4050 detected by runtime | VERIFIED |
| RTX 2050 detected by worker runtime | NOT TESTED |
| Runtime compatibility | PARTIALLY VERIFIED (ROG local only) |
| Both IP addresses revalidated | PARTIALLY VERIFIED (ROG read; Acer answers ping) |
| IP connectivity and latency measured | VERIFIED, quality FAILED |
| TCP and RPC communication | NOT TESTED |
| Local GPU inference | VERIFIED |
| Weights on both GPUs, computation on both | NOT TESTED |
| Single-device benchmark | VERIFIED |
| Distributed benchmark, allocation ratios, larger models | NOT TESTED |
| Worker disconnection and failure handling | NOT TESTED |
| Graceful shutdown (local): no process or port left, VRAM back to 268 MiB | VERIFIED |
| Restart (local): repeated start/stop cycles | VERIFIED |
| No unauthorized install, no disabled security control, no public exposure, synthetic data | VERIFIED |

## Tests
`python -m pytest`: 15 passed. These are unit tests with canned (mocked) hardware output; they prove nothing about distribution.
Manual: local inference, dashboard request, foreign-origin request to the model server refused (403).
`scripts/worker/*.ps1` and the Acer package are parse-checked or built only, **never run**.

## Problems found and fixed
- Download dropped twice on Wi-Fi: resumed with retries; final hash matches.
- Decimal GPU temperature was read as unavailable: fixed, test added.
- llama-server allowed any website origin by default: restricted to the dashboard origin.

## Allocation
The planner (`coordinator/allocation.py`) is unit tested only and is not yet wired into startup. This 4B model fits wholly on the
RTX 4050, so a split would only add network cost; showing a capacity gain needs a model above about 5 GB.
For the proof, a forced `--tensor-split` is needed.

## Next
Owner decides how to get an RPC-capable runtime; owner obtains written authorization (or substitutes a personal machine);
connect Ethernet; then device enumeration, B03-B07, disconnect test.
