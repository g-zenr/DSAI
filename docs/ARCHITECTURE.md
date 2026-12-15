# Architecture

This is layer-parallel **model** parallelism, not load balancing. The model's transformer layers are split
between two GPUs; every single token has to pass through both devices in order. Tokens/second is a property
of the *pair*, not either device alone — that's why GPU utilization on each device looks low even when the
system is working correctly.

## Components

```mermaid
flowchart LR
    subgraph ROG["Coordinator laptop (ROG) — RTX 4050 6GB"]
        WSL["WSL2 Ubuntu-24.04\nllama-server (CUDA build)"]
        Dash["Python coordinator\n(dashboard backend)\n127.0.0.1:8765"]
        Browser["Dashboard UI\n(chat, served to browser)"]
    end
    subgraph Acer["Worker laptop (Acer) — RTX 2050 4GB\ncompany-owned, written authorization required"]
        RPC["ggml-rpc-server.exe\n(Vulkan backend)\n192.168.0.x:50052"]
    end

    Browser <--> Dash
    Dash -- "HTTP, local only" --> WSL
    WSL -- "RPC: tensors for the worker's layers\n(TCP, LAN only, no auth/encryption)" --> RPC
```

- **Coordinator (ROG):** holds the GGUF model file, runs `llama-server` inside WSL2 so it can use the CUDA
  backend (the native Windows build is blocked by this laptop's Smart App Control policy). It also runs a
  small Python app (`coordinator/`) that serves the dashboard and proxies chat requests to `llama-server`.
- **Worker (Acer):** runs only `ggml-rpc-server.exe` — the official llama.cpp RPC server binary, Vulkan
  backend. It holds no model file of its own; the coordinator streams it the tensors for whichever layers it's
  been assigned. It accepts one connection at a time.
- **The split** is controlled by `--tensor-split` (e.g. `80,20`): the fraction of transformer layers assigned
  to each device, in order — see `docs/EXPERIMENTS.md` for how the current default was chosen.

## Request flow

```mermaid
sequenceDiagram
    participant User
    participant Dashboard as Dashboard (browser)
    participant Coord as Coordinator app (Python)
    participant Server as llama-server (WSL, CUDA0)
    participant Worker as RPC worker (Acer, RPC0)

    User->>Dashboard: types a prompt, hits Enter
    Dashboard->>Coord: POST /api/infer (prompt, length)
    Coord->>Server: POST /v1/chat/completions (streamed)
    loop each new token
        Server->>Server: run layers 1..N (CUDA0, local)
        Server->>Worker: tensor activations for layers N+1..end
        Worker-->>Server: tensor activations back
        Server-->>Coord: token piece (NDJSON stream)
        Coord-->>Dashboard: token piece
        Dashboard-->>User: text appears
    end
```

## Network

- Both laptops are on the same home Wi-Fi (`192.168.0.0/24`); router at `192.168.0.1`.
- Measured LAN latency to the worker is small (≈2 ms median) — **not** the bottleneck. The bottleneck is the
  worker GPU's own compute speed plus per-layer RPC round trips.
- The worker binds to its own LAN IP, never `0.0.0.0` or a public interface; no port forwarding is configured
  or intended. See `SECURITY.md` for the authorization and network rules this project follows.

## Why WSL2 on the coordinator

The native Windows llama.cpp binaries are unsigned and this laptop's Smart App Control blocks them outright
(by policy, left on). The workaround used here is building llama.cpp with CUDA support inside WSL2's
Ubuntu-24.04, where Smart App Control doesn't apply (Linux binaries aren't checked). This is why
`scripts/wsl/serve.sh` and `scripts/wsl/build-llama.sh` exist — they're the WSL side of the coordinator.

## The two code paths that look similar but aren't

- `scripts/start-ui.ps1` + `scripts/wsl/serve.sh` — **the one actually in use.** Launches the dashboard and
  drives `llama-server` directly inside WSL with the worker(s) you specify.
- `coordinator/serve.py` (`python -m coordinator.serve`) — an earlier, native-Windows-only path built around
  Ollama's runtime, from before the Smart App Control blocker was worked around with WSL2. It's kept for
  reference but isn't the documented way to run this anymore.
