# Scripts reference

Every script in `scripts/`, what it does, its parameters, and what it writes. Worker-side scripts are covered
in more depth in [WORKER_GUIDE.md](WORKER_GUIDE.md).

| Script | Runs on | Purpose |
|---|---|---|
| [`start-ui.ps1`](#start-uips1) | Coordinator (Windows) | **Main entry point.** Dashboard + model server |
| [`wsl/serve.sh`](#wslservesh) | Coordinator (WSL) | Builds and runs the `llama-server` command |
| [`wsl/split-experiment.sh`](#wslsplit-experimentsh) | Coordinator (WSL) | Benchmarks several split ratios in one go |
| [`wsl/build-llama.sh`](#wslbuild-llamash) | Coordinator (WSL, root) | Builds llama.cpp with CUDA + RPC |
| [`wsl/distributed-test.sh`](#wsldistributed-testsh) | Coordinator (WSL) | Early scripted two-laptop benchmark |
| [`wsl/loopback-rpc-test.sh`](#wslloopback-rpc-testsh) | Coordinator (WSL) | RPC sanity test on one GPU + worker-kill test |
| [`build-worker-package.ps1`](#build-worker-packageps1) | Coordinator | Builds `artifacts/acer-worker.zip` |
| [`share_package.py`](#share_packagepy) | Coordinator | Serves the worker zip on the LAN for 30 min |
| [`test-connectivity.ps1`](#test-connectivityps1) | Coordinator | Ping statistics (+ optional TCP check) to the worker |
| [`preflight.ps1`](#preflightps1) | Either | Read-only hardware/security inventory |
| `worker/start-worker.ps1` | Worker | Starts the RPC worker after safety checks |
| `worker/stop-worker.ps1` | Worker | Stops it |
| `worker/autostart.ps1` | Worker | Optional start-at-sign-in, home network only |
| `worker/monitor.ps1` | Worker | Logs GPU use once a second |

---

## start-ui.ps1

```powershell
.\scripts\start-ui.ps1 [-RogOnly] [-Workers <ip:port>[,<ip:port>...]] [-Split <a,b[,c]>]
                       [-Model <file.gguf>] [-MaxTokens <n>] [-Context <n>] [-CpuMoe <n>]
```

| Parameter | Default | Meaning |
|---|---|---|
| `-RogOnly` | off | Coordinator GPU only; no worker contacted |
| `-Workers` | `192.168.0.149:50052` | One or more workers, in split order |
| `-Split` | `80,20` | Share of layers per device: coordinator first, then each worker. Must have one more value than workers |
| `-Model` | `Qwen3-8B-Q4_K_M.gguf` | File name inside `%USERPROFILE%\distributed-ai-data\models\` |
| `-MaxTokens` | `2048` | Longest answer allowed ("Full" length) |
| `-Context` | `4096` | Context window. Must be larger than `-MaxTokens` (config validation enforces it) |
| `-CpuMoe` | `0` | Mixture-of-experts models only: keep the experts of the first N layers in system RAM (`--n-cpu-moe`) |

Steps, in order:

1. Sets `COORDINATOR_PORT=8081`, `MODEL_PATH`, `MAX_GENERATION_TOKENS`, `CONTEXT_SIZE` as environment variables
   for the dashboard (they override `.env.example`, see [ARCHITECTURE.md](ARCHITECTURE.md#configuration-commonconfigpy--envexample--env)).
2. Stops any dashboard left over from an earlier start (a `python ... coordinator.main` process), so two don't
   fight over port 8765.
3. Starts the dashboard (`python -m coordinator.main`) hidden, and opens `http://127.0.0.1:8765`.
4. Converts this folder's Windows path to its `/mnt/c/...` WSL path and runs `wsl/serve.sh` in
   `Ubuntu-24.04` as root, in the foreground (its output is this window's output).
5. When that ends (Ctrl+C or a crash), stops the dashboard process tree in a `finally` block.

## wsl/serve.sh

```bash
serve.sh <worker-ip:port[,worker-ip:port...] | local> [split] [model] [context] [experts-in-RAM layers]
```

- `local` → `--device CUDA0` only.
- Otherwise counts the workers, builds `--device CUDA0,RPC0[,RPC1...]` and **refuses to start** if the split
  has the wrong number of values, with a message saying how many it expected.
- Runs `llama-server` on `127.0.0.1:8081` with `-ngl 99` (all layers on GPUs), `--parallel 1` (one request at
  a time), `--split-mode layer`, CORS allowed only from `http://127.0.0.1:8765`, verbose logging (`-lv 4`).
- Writes the full server log to `logs/ui-server.log` (the dashboard reads allocation and layer counts from
  it), and shows only key lines (`listening on`, `offloaded`, buffer sizes, errors) in the window.
- Default model if none given is the old 4B file, which has since been deleted; `start-ui.ps1` always passes
  one, so this only matters if you call `serve.sh` directly.

## wsl/split-experiment.sh

```bash
split-experiment.sh <model> <split1> [split2] ...
# e.g. from Windows:
wsl -d Ubuntu-24.04 -u root -- bash /mnt/c/.../scripts/wsl/split-experiment.sh Qwen3-8B-Q4_K_M.gguf 50,50 60,40 70,30 80,20
```

For each split: kills any running `llama-server`, starts a new one with that split against the worker at
`192.168.0.149:50052` (hard-coded), waits up to 8 minutes for `/health` to say ready, then sends the same prompt
(*"Explain in a few sentences why the sky is blue."*, 80 tokens) three times and records
`timings.predicted_per_second`. Results go to `results/split-experiment.jsonl`, one line per run; a split that
never loads is recorded as `{"split": "...", "error": "failed to load"}`. The file is **overwritten** at the
start of each experiment. Stops the server at the end.

Nothing else may use port 8081 or the worker while it runs: stop `start-ui.ps1` first.

## wsl/build-llama.sh

Run once, as root, inside Ubuntu-24.04. Pinned to tag `b12977` / commit `1579b025…`; aborts on mismatch.
Details in [SETUP_GUIDE.md](SETUP_GUIDE.md#a3-build-llamacpp-with-cuda-and-rpc-inside-wsl).

## wsl/distributed-test.sh

```bash
distributed-test.sh <worker-ip:port | local> [split]
```

The first scripted two-laptop test (results B06). Lists devices and aborts if no `RPC0` appears, starts
`llama-server` with context 1024, records load time and the allocation lines, then runs one warm-up and five
measured requests and prints tokens/s for each. **Stale:** hard-codes `Qwen3-4B-Q4_K_M.gguf`, which has been
deleted; edit `MODEL=` before using it again.

## wsl/loopback-rpc-test.sh

**Loopback only:** runs `ggml-rpc-server` and `llama-server` on the same RTX 4050, split 50/50, to prove the
build and RPC path work without involving a second device. It then starts a long request and kills the worker
mid-way with `kill -9` to see what happens. Observed: **the whole model server aborted** ("Remote RPC server
crashed", exit 134) and the request got no response. There is no fallback to local-only; recovery means
restarting the server. Also hard-codes the deleted 4B model.

## build-worker-package.ps1

```powershell
.\scripts\build-worker-package.ps1 [-Build b12977]
```

Verifies the release zip's SHA-256, extracts it, adds the worker scripts and signature-checked VC++ runtime
DLLs, writes `SHA256SUMS.txt`, and zips to `artifacts/acer-worker.zip` (~40 MB). Deletes and rebuilds
`artifacts/acer-worker/` each time. Details in [SETUP_GUIDE.md](SETUP_GUIDE.md#b1-build-the-package).

## share_package.py

```powershell
.\.venv\Scripts\python.exe scripts\share_package.py [bind-ip]     # default 192.168.0.174
```

Serves **only** `artifacts/acer-worker.zip`, at `http://<ip>:8800/<6 random hex chars>/acer-worker.zip`; every
other path returns 404. Prints the URL and the zip's SHA-256, then shuts itself down after 30 minutes. Bind it
to the coordinator's LAN IP, not `0.0.0.0`.

## test-connectivity.ps1

```powershell
.\scripts\test-connectivity.ps1 [-Worker 192.168.0.149] [-Port 50052] [-Count 100] [-Tcp]
```

Sends `-Count` pings (200 ms apart, 2 s timeout each) and reports lost, min, median, p95, max and average
round-trip times. With `-Tcp`, also checks whether the RPC port accepts a connection. Writes the result to
`results/network.json` (overwrites). Only use `-Tcp` once an authorized worker is running.

Note: the worker accepts **one** connection at a time. While a model is loaded and using it, a TCP check
reports failure even though the worker is fine.

## preflight.ps1

Read-only; changes nothing; safe on either laptop. Outputs JSON: OS, CPU, total/free RAM, free disk on C:, GPUs
from `nvidia-smi`, Smart App Control state (`0` off, `1` enforcing, `2` evaluation, read from
`HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy`), IPv4 addresses on Wi-Fi/Ethernet, and each network's
profile (Public/Private).

---

## Hard-coded paths

These scripts assume the Windows user `renzr` and this repo's location. Change them if yours differ:

| File | Hard-coded |
|---|---|
| `wsl/serve.sh` | `LOG=/mnt/c/Users/renzr/OneDrive/Documents/DSAI/distributed-ai-poc/logs/ui-server.log`, models in `/mnt/c/Users/renzr/distributed-ai-data/models/` |
| `wsl/split-experiment.sh` | Results path, models path, worker `192.168.0.149:50052` |
| `wsl/distributed-test.sh`, `wsl/loopback-rpc-test.sh` | Model (deleted 4B), log folder |
| `share_package.py` | Default bind IP `192.168.0.174` |
| `test-connectivity.ps1`, `start-ui.ps1` | Default worker `192.168.0.149` |
| `worker/autostart.ps1` | Default `-BindIp 192.168.0.149` |
| `.env.example` | `WORKER_IP=192.168.0.149` |
