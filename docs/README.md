# Documentation index

Start here. The documents below are grouped by what you're trying to do.

## Understand it
- **[ARCHITECTURE.md](ARCHITECTURE.md)** — the three processes, every hop and protocol, the coordinator's API,
  the request flow, and the configuration reference. The core document.
- **[GLOSSARY.md](GLOSSARY.md)** — terms (layer split, RPC, coordinator/worker, KV cache, tensor-split, TTFT…).
- **[CODE_REFERENCE.md](CODE_REFERENCE.md)** — every Python module, the dashboard front-end, and the tests.

## Build and run it
- **[SETUP_GUIDE.md](SETUP_GUIDE.md)** — from zero: WSL, the build, models, the worker package, the first
  two-laptop run. The step-by-step.
- **[SCRIPTS_REFERENCE.md](SCRIPTS_REFERENCE.md)** — every script, its parameters, and what it writes.
- **[WORKER_GUIDE.md](WORKER_GUIDE.md)** — the worker laptop in depth: safety checks, auto-start, monitoring.
- **[SCALING.md](SCALING.md)** — adding a second (or third) worker.
- **[TROUBLESHOOTING.md](TROUBLESHOOTING.md)** — every problem hit during the build, with the fix.

## Results and evidence
- **[EXPERIMENTS.md](EXPERIMENTS.md)** — model-size-vs-hardware, the split-ratio experiment, current findings.
- **[HARDWARE_INVENTORY.md](HARDWARE_INVENTORY.md)** — the exact machines, GPUs, drivers, models and hashes.
- **[PROJECT_HISTORY.md](PROJECT_HISTORY.md)** — how the POC got from "nothing on the worker" to "working",
  in order, including the dead ends.

## Safety
- **[../SECURITY.md](../SECURITY.md)** — authorization rules, RPC's real limits, what is never touched.

## Historical snapshots (superseded, kept for the record)
These were written at specific moments and are **not** current guidance; the live documents above supersede
them. They're kept because they hold the raw measurements and the reasoning at the time.
- [POC_ACCEPTANCE_REPORT.md](POC_ACCEPTANCE_REPORT.md) — the dated acceptance reports, verdicts as they changed.
- [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md) — the first local-only (B01) benchmark.
- [NETWORK_VALIDATION_REPORT.md](NETWORK_VALIDATION_REPORT.md) — the early ping studies.
- [RUNTIME_COMPATIBILITY_REPORT.md](RUNTIME_COMPATIBILITY_REPORT.md) — why WSL2, why Vulkan on the worker.

## Machine-readable state
- **[../EXECUTION_STATE.json](../EXECUTION_STATE.json)** — what's done, blocked, failed, not-yet-tested, and
  the next steps, as structured data.
