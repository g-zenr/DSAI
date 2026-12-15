# Architecture

This is layer-parallel **model** parallelism, not load balancing. The model's transformer layers are split
between two GPUs; every single token has to pass through both devices in order. Tokens/second is a property
of the *pair*, not either device alone — that's why GPU utilization on each device looks low even when the
system is working correctly.

## Components

```mermaid
flowchart LR
    subgraph ROG["Coordinator laptop (ROG) — RTX 4050 6GB"]
        WSL["WSL2 Ubuntu-24.04\nllama-server (CUDA build)\n127.0.0.1:8081"]
        Dash["Python coordinator\n(coordinator/main.py)\n127.0.0.1:8765"]
        Browser["Dashboard UI\n(dashboard/*.js,html,css)"]
    end
    subgraph Acer["Worker laptop (Acer) — RTX 2050 4GB\ncompany-owned, written authorization required"]
        RPC["ggml-rpc-server.exe\n(Vulkan backend)\n192.168.0.x:50052"]
    end

    Browser <-- "HTTP, loopback only" --> Dash
    Dash -- "HTTP, loopback only" --> WSL
    WSL -- "RPC: tensor activations for the\nworker's assigned layers only\n(TCP, LAN, no auth/encryption)" --> RPC
```

Three processes, three different protocols — **none of them is RPC except the one link between WSL and the
Acer**:

| Hop | Protocol | Bound to |
|---|---|---|
| Browser ↔ `coordinator/main.py` | Plain HTTP, JSON / NDJSON | `127.0.0.1:8765` only |
| `coordinator/main.py` ↔ `llama-server` | Plain HTTP, OpenAI-style chat API | `127.0.0.1:8081` only |
| `llama-server` ↔ `ggml-rpc-server.exe` | llama.cpp's own binary RPC protocol (tensor transfer, no auth) | worker's own LAN IP, port 50052 |

- **Coordinator (ROG):** holds the GGUF model file, runs `llama-server` inside WSL2 so it can use the CUDA
  backend (the native Windows build is blocked by this laptop's Smart App Control policy, see below). A small
  Python app (`coordinator/`) sits in front of it, serving the dashboard's static files and translating its
  requests into calls to `llama-server`'s own API.
- **Worker (Acer):** runs only `ggml-rpc-server.exe` — the official llama.cpp RPC server binary, Vulkan
  backend. It holds no model file and has no idea what model it's serving; the coordinator's `llama-server`
  streams it the tensor activations for whichever layers it's been assigned, and streams the results back.
  It appears to accept one client connection at a time.
- **The split** is controlled by `llama-server`'s own `--tensor-split` flag (e.g. `80,20`): the fraction of
  transformer layers assigned to each device, in device order (`CUDA0` then `RPC0`) — see
  `docs/EXPERIMENTS.md` for how the current default was chosen.

## How the coordinator app talks to `llama-server`

`coordinator/runtime.py` is the only code that talks to `llama-server` directly. It never constructs raw RPC
traffic itself — that's entirely llama.cpp's own job once `--rpc` is passed on its command line.

- **Starting it** (`runtime.server()`, used by the older `coordinator.serve` path — see note at the bottom):
  runs `llama-server.exe --list-devices` first to discover what's available (`DEVICE_RE` in `runtime.py`
  parses lines like `CUDA0: NVIDIA GeForce RTX 4050 (6140 MiB, 5072 MiB free)`), picks the device matching
  `DEVICE_MATCH` from config, adds any `RPC*` devices found, and launches `llama-server` with
  `--device CUDA0,RPC0 --split-mode layer --tensor-split <split>`.
  - *In the currently-used path* (`scripts/wsl/serve.sh`, driven by `scripts/start-ui.ps1`), this same
    device-selection and command construction happens directly in bash instead, because `llama-server` runs
    inside WSL rather than as a Windows subprocess. The logic is equivalent; see that script.
- **Checking readiness** (`server_state()`): polls `GET /health` on `llama-server`. A 200 means ready, a 503
  means still loading, anything else (connection refused) means not running. The dashboard polls this on a
  timer to show "loading" vs "ready" in its status chip.
- **Sending a chat turn** (`complete()` / `chat_request()`): posts to `llama-server`'s OpenAI-compatible
  `POST /v1/chat/completions` with `stream: true`, `cache_prompt` on for real conversations (reuses KV cache
  across turns), a fixed `seed` for reproducibility, and `enable_thinking: false` in `chat_template_kwargs` to
  suppress the model's internal reasoning tokens from the visible answer. The response is a Server-Sent-Events
  stream (`data: {...}\n\n` lines); `runtime.py` reads it line by line, extracts each token's `delta.content`,
  and forwards pieces to the dashboard as they arrive. The final chunk's `timings` object is where
  `prompt_per_second`, `predicted_per_second`, `prompt_n`, `predicted_n` etc. come from — these are
  `llama-server`'s own measurements, not independently timed by the coordinator (except `ttft_ms` and
  `latency_ms`, which *are* measured coordinator-side with `time.perf_counter()`).
- **Reading how the model is actually split** (`coordinator/split.py`): rather than asking `llama-server` at
  runtime, this parses its own startup log (`logs/ui-server.log`) for lines like
  `RPC0[192.168.0.149:50052] model buffer size = 1063.00 MiB` and `KV (f16): 288.00 MiB` — allocation and layer
  count per device are both derived from text in that log, matched by regex (`split.BUFFER_RE`,
  `split.parse_layers`). This is how the dashboard's "who runs which layers" panel gets its numbers, and why a
  stale or truncated log produces an empty panel.

## The coordinator's own HTTP API (`coordinator/main.py`)

Served only on `127.0.0.1:8765`; the server explicitly rejects any request whose `Host` header isn't
`127.0.0.1` or `localhost` (`Handler.allowed()`), which blocks DNS-rebinding attacks. It is a plain
`http.server.ThreadingHTTPServer` with no framework — no cookies, no sessions, no auth, because it's never
meant to be reached from outside the machine it runs on.

| Method & path | Does | Notes |
|---|---|---|
| `GET /`, `/app.js`, `/styles.css` | Serves the dashboard's static files | From `dashboard/` |
| `GET /api/status` | Current state: is the model ready/loading/stopped, which devices are in use, per-device layer counts, ping to the worker | See `status()` in `main.py` |
| `GET /api/results` | Every saved benchmark result (`results/B*.json`) | Used by the "results" panel |
| `GET /api/logs` | Last 50 lines of `logs/app.jsonl` | Structured app logs, not the model server's own log |
| `POST /api/infer` | Runs one chat turn | Body: `{"messages": [...], "length": "short"\|"medium"\|"full", "stream": true}` (or `{"prompt": "..."}` for a single-shot string). Streams back NDJSON: a `{"piece": "..."}` line per token chunk, then one `{"done": {...full result...}}` line. Non-streaming requests get a single JSON response instead. |

Request bodies are capped at 64,000 bytes (`do_POST`'s `size` check) — a basic guard against a huge payload
tying up the handler, not a security boundary on its own (the loopback-only bind is the actual boundary).

## Request flow, end to end

```mermaid
sequenceDiagram
    participant User
    participant Dashboard as Dashboard (browser)
    participant Coord as coordinator/main.py\n(127.0.0.1:8765)
    participant Server as llama-server\n(WSL, 127.0.0.1:8081)
    participant Worker as ggml-rpc-server.exe\n(Acer, 50052)

    User->>Dashboard: types a prompt, hits Enter
    Dashboard->>Coord: POST /api/infer\n{messages, length, stream:true}
    Coord->>Server: POST /v1/chat/completions\n{messages, stream:true, cache_prompt, ...}
    loop each new token
        Server->>Server: compute layers 1..N on CUDA0
        Server->>Worker: RPC: tensor activations for layers N+1..end
        Worker-->>Server: tensor activations back
        Server-->>Coord: SSE chunk: data: {delta.content, timings}
        Coord-->>Dashboard: NDJSON line: {"piece": "..."}
        Dashboard-->>User: text appears, token-by-token
    end
    Server-->>Coord: final SSE chunk: finish_reason, full timings
    Coord-->>Dashboard: {"done": {text, ttft_ms, latency_ms, generation_tps, ...}}
```

## Configuration (`common/config.py` + `.env.example` / `.env`)

Layered: defaults come from `.env.example`, then an optional local `.env` overrides them, then matching
environment variables override both (this is how `scripts/start-ui.ps1` passes `-Model`/`-Context`/etc. through
— it sets `$env:MODEL_PATH`, `$env:CONTEXT_SIZE`, etc. before launching). `validate()` enforces: ports are
1–65535, `CONTEXT_SIZE`/`MAX_GENERATION_TOKENS`/`BENCHMARK_REPETITIONS` are positive integers,
`MAX_GENERATION_TOKENS < CONTEXT_SIZE`, and — only if `ENABLE_REMOTE_RPC=true` — `WORKER_IP` must parse as a
**private** IP address (rejects a public one outright, at the config layer, before anything even tries to
connect).

| Variable | Meaning |
|---|---|
| `COORDINATOR_PORT` | Port `llama-server` listens on (loopback) |
| `DASHBOARD_PORT` | Port the dashboard/coordinator app listens on (loopback) |
| `WORKER_IP` / `WORKER_PORT` | The RPC worker's address, used by `coordinator.serve`'s native-Windows path and by `split.ping_ms()` for the dashboard's latency reading |
| `RUNTIME_DIR` / `BACKEND_DLL` | Where to find `llama-server.exe` and its GPU backend DLL — only used by the native-Windows `coordinator.serve` path, not the WSL path actually in use |
| `MODEL_PATH` | GGUF file to load |
| `DEVICE_MATCH` | Substring to find the coordinator's own GPU in `--list-devices` output (e.g. `"RTX 4050"`) |
| `CONTEXT_SIZE` / `MAX_GENERATION_TOKENS` / `TEMPERATURE` | Passed straight through to `llama-server` / the chat request |
| `BENCHMARK_REPETITIONS` | How many times `coordinator/benchmark.py` repeats each timed run |
| `LOG_LEVEL` | For `common/logging.py` |
| `ENABLE_REMOTE_RPC` | Must be `true` before any RPC flag is ever added to the `llama-server` command — the one switch that turns worker use on at all |

## Network

- Both laptops are on the same home Wi-Fi (`192.168.0.0/24`); router at `192.168.0.1`.
- Measured LAN latency to the worker is small (≈2 ms median, via `split.ping_ms()` / ICMP) — **not** the
  bottleneck. The bottleneck is the worker GPU's own compute speed plus per-layer RPC round trips (see
  `docs/EXPERIMENTS.md`).
- The worker binds to its own LAN IP, never `0.0.0.0` or a public interface; no port forwarding is configured
  or intended. See `SECURITY.md` for the authorization and network rules this project follows.

## Why WSL2 on the coordinator

The native Windows llama.cpp binaries are unsigned and this laptop's Smart App Control blocks them outright
(by policy, left on). The workaround used here is building llama.cpp with CUDA support inside WSL2's
Ubuntu-24.04, where Smart App Control doesn't apply (Linux binaries aren't checked). This is why
`scripts/wsl/serve.sh` and `scripts/wsl/build-llama.sh` exist — they're the WSL side of the coordinator, and
`scripts/start-ui.ps1` is what launches both the dashboard and the WSL-hosted `llama-server` together.

## The two code paths that look similar but aren't

- **`scripts/start-ui.ps1` + `scripts/wsl/serve.sh` — the one actually in use.** Launches the dashboard
  (`coordinator/main.py`) and drives `llama-server` directly inside WSL with the worker(s) you specify. All
  the device selection and command-building that `coordinator/runtime.py` does for native Windows is
  reimplemented in `serve.sh` for this path.
- **`coordinator/serve.py` (`python -m coordinator.serve`)** — an earlier, native-Windows-only path built
  around Ollama's runtime (`RUNTIME_DIR`/`BACKEND_DLL` in config), from before the Smart App Control blocker
  was worked around with WSL2. It's the code `coordinator/runtime.py`'s `server()`/`list_devices()`/
  `build_command()` were originally written for. Kept for reference but not the documented way to run this
  anymore — `coordinator/main.py`'s dashboard still works with either, since it only talks to whatever is
  listening on `COORDINATOR_PORT`, regardless of how it got started.
