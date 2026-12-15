# Scaling to more workers

The code already supports more than one worker. `start-ui.ps1 -Workers` takes a list, and `scripts/wsl/serve.sh`
builds `--device CUDA0,RPC0,RPC1,…` with one `RPC` device per worker, validating that the split has exactly one
more value than there are workers.

## Three devices

```powershell
.\scripts\start-ui.ps1 -Workers '192.168.0.149:50052','192.168.0.213:50052' -Split '60,20,20'
```

- Split order is **coordinator first, then each worker in `-Workers` order**: here 60% of layers on the ROG,
  20% on each Acer.
- Each worker is a separate device → **separate written organizational authorization**, then the full worker
  setup ([SETUP_GUIDE.md](SETUP_GUIDE.md#part-c-worker-laptop)) on that laptop with its own `-BindIp`.

## What the split-ratio finding implies for more workers

The single-worker experiment showed the coordinator (RTX 4050) should keep the large majority of layers,
because the weaker worker GPU becomes an unpredictable bottleneck when given too much. Adding a second worker of
the same weak class doesn't change that logic — it adds a second slow hop in the per-token chain. Expect it to
help **only** when the model is too big to fit on the coordinator plus one worker; for capacity, not speed. Run
a fresh sweep for any new hardware mix (`split-experiment.sh` is built to be re-run), rather than assuming a
ratio.

## Diagram

```mermaid
flowchart LR
    Coord["Coordinator (ROG)\nCUDA0 — most layers"]
    W1["Worker 1 (Acer)\nRPC0 — some layers"]
    W2["Worker 2 (Acer)\nRPC1 — some layers"]
    Coord -- "RPC, LAN" --> W1
    Coord -- "RPC, LAN" --> W2
```

Every token still passes through **all** devices in order (coordinator → RPC0 → RPC1 → back). More devices =
more hops per token, which is why this buys VRAM capacity, not throughput.

## Still open

A real two-worker run hasn't been completed. The second Acer's worker was installed but wasn't listening on its
port when tested (ruled out as a firewall issue, since a local self-test on that laptop also failed); the root
cause wasn't found. See the troubleshooting checklist under
[TROUBLESHOOTING.md](TROUBLESHOOTING.md#reaching-the-worker-from-the-coordinator) and
[EXECUTION_STATE.json](../EXECUTION_STATE.json).

## Other directions (not implemented)

- **Wired Ethernet** between coordinator and worker, to remove Wi-Fi variability from the per-token hop.
- **Batch size / context tuning** (`-b`/`-ub`, context) for a throughput pass.
- A **14B-specific** split sweep — today's default came from an 8B sweep used as a fast proxy; a 14B model's
  larger footprint could shift the best ratio.
