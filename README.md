# Distributed AI POC

One LLM, split across two laptops' GPUs with [llama.cpp](https://github.com/ggml-org/llama.cpp)'s RPC backend
(layer-parallel split, not load balancing — every token is computed by both machines in sequence).

**Current status: working.** A Qwen3-8B model answers chat prompts split across a coordinator laptop
("ROG", RTX 4050) and one worker laptop ("Acer", RTX 2050), reaching **~14 tok/s at an 80/20 layer split**.

**Full documentation is in [docs/](docs/README.md)** — start with its index. The essentials:

| If you want to… | Read |
|---|---|
| Understand how it works | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Build it from scratch | [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md) |
| Set up / run the worker laptop | [docs/WORKER_GUIDE.md](docs/WORKER_GUIDE.md) |
| Look up a script's flags | [docs/SCRIPTS_REFERENCE.md](docs/SCRIPTS_REFERENCE.md) |
| Fix something that broke | [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) |
| See the performance findings | [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) |
| Read the code module-by-module | [docs/CODE_REFERENCE.md](docs/CODE_REFERENCE.md) |
| Add more workers | [docs/SCALING.md](docs/SCALING.md) |
| Look up a term | [docs/GLOSSARY.md](docs/GLOSSARY.md) |

## Quickstart (coordinator laptop, PowerShell, inside this folder)

```powershell
# One-time: fetch the model (see docs/ARCHITECTURE.md for where/how) into
# %USERPROFILE%\distributed-ai-data\models\, and build the worker package:
.\scripts\build-worker-package.ps1
```

On the worker laptop — **a second device requires its own written organizational authorization before anything
is copied to or run on it; see [SECURITY.md](SECURITY.md)** — unzip `artifacts\acer-worker.zip` and run:

```powershell
.\start-worker.ps1 -BindIp <its-own-LAN-ip> -IHaveWrittenAuthorization
```

Back on the coordinator:

```powershell
.\scripts\start-ui.ps1
```

This starts the dashboard at `http://127.0.0.1:8765` and loads the model split across both GPUs (default
80/20, default model `Qwen3-8B-Q4_K_M.gguf`). Useful flags:

```powershell
.\scripts\start-ui.ps1 -RogOnly                                   # coordinator GPU only, no worker needed
.\scripts\start-ui.ps1 -Workers '192.168.0.149:50052' -Split '70,30' -Model Qwen3-14B-Q4_K_M.gguf -Context 4096
```

Run the unit tests any time with:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -q
```

## Layout

| Path | What |
|---|---|
| `coordinator/` | Dashboard backend (FastAPI-style app), chat/runtime logic, config, allocation planning |
| `dashboard/` | The chat UI (`index.html`, `app.js`, `styles.css`) served by the coordinator |
| `scripts/start-ui.ps1` | Main entry point: launches the dashboard + the model server (via WSL) |
| `scripts/wsl/serve.sh` | Builds and runs the `llama-server` command inside WSL2, with 1 or 2 RPC workers |
| `scripts/wsl/split-experiment.sh` | Repeatable benchmark: reloads the model per split ratio and times it |
| `scripts/worker/` | The package shipped to a worker laptop: `start-worker.ps1`, `stop-worker.ps1`, `autostart.ps1` |
| `scripts/build-worker-package.ps1` | Builds `artifacts/acer-worker.zip` from the hash-verified official llama.cpp release |
| `results/` | Raw benchmark output (JSON/JSONL), one file per experiment |
| `docs/` | Architecture, experiments, and (superseded) historical acceptance reports |
| `tests/` | Unit tests for the coordinator's request/response logic |

Large files (model weights, llama.cpp binaries, venv, logs) live outside this repo or are gitignored — see
`.gitignore`. Nothing under `distributed-ai-data` is tracked here.

## Safety and authorization

This project runs on a company-owned laptop as a worker. Read [SECURITY.md](SECURITY.md) before touching any
device that isn't your own — it covers what is and isn't authorized, and the real limitations of llama.cpp's
RPC protocol (no auth, no encryption, LAN-only by design here).

## Known limits (be aware before you demo this)

- **Splitting is only a net win once the model doesn't fit on the coordinator GPU alone.** For 8B Q4 on this
  hardware, the coordinator alone is faster (~37 tok/s) than any split (~14 tok/s at best). Splitting earns its
  keep starting around 14B — see `docs/EXPERIMENTS.md`.
- **Do not load anything bigger than Qwen3-14B-Q4_K_M** on this hardware. A 30B attempt previously triggered a
  hard restart of the coordinator laptop; cause unproven, but the ceiling is being kept conservatively.
- The RPC worker accepts one connection at a time and has no authentication — treat it as LAN-only, and only
  while you're actively using it.
