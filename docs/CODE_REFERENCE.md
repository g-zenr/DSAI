# Code reference

Module-by-module guide to the Python in `coordinator/` and `common/`, plus the dashboard front-end, tests and
benchmark. For how the processes talk over the wire, see [ARCHITECTURE.md](ARCHITECTURE.md).

The whole backend uses only the Python standard library (`http.server`, `urllib`, `subprocess`, `json`, `re`).
No web framework, no async, no third-party runtime dependency; `pytest` is dev-only.

## common/

### common/config.py
Layered config. `load()` reads `.env.example` for defaults, overlays an optional `.env`, then overlays matching
environment variables (how `start-ui.ps1` injects `MODEL_PATH`, `CONTEXT_SIZE`, etc.), expands `%VARS%`, and
runs `validate()`. `validate()` enforces: ports 1–65535; `CONTEXT_SIZE`/`MAX_GENERATION_TOKENS`/
`BENCHMARK_REPETITIONS` positive integers; `MAX_GENERATION_TOKENS < CONTEXT_SIZE`; and, only when
`ENABLE_REMOTE_RPC=true`, that `WORKER_IP` parses as a **private** address (a public IP is rejected here, before
any connection is attempted). `ROOT` is the repo root, used everywhere to locate `logs/`, `results/`,
`dashboard/`.

### common/telemetry.py
`gpus()` shells out to `nvidia-smi --query-gpu=…` and returns a list of dicts (`name`, `driver`, `total_mib`,
`used_mib`, `free_mib`, `util_pct`, `temp_c`). A value `nvidia-smi` reports as `[N/A]` becomes `None`, never a
guess. Returns `[]` if `nvidia-smi` isn't present. Used by the dashboard status panel and the benchmark's peak
sampler.

### common/logging.py
`get_logger(component)` returns a logger that writes **JSON lines** to `logs/app.jsonl` (rotating, 1 MB × 3).
Each line has timestamp, level, fixed `node_id`, component and event, plus any structured `fields`. `sanitize()`
redacts fields whose name contains prompt, response, token, password, secret, key or authorization — so prompt
text and secrets never land in the log. (This is the app log, separate from the model server's own
`ui-server.log`.)

## coordinator/

### coordinator/main.py — the dashboard server
A loopback-only `ThreadingHTTPServer` on `DASHBOARD_PORT` (8765). Serves the static dashboard and a small JSON
API. Key points:

- `Handler.allowed()` rejects any request whose `Host` isn't `127.0.0.1`/`localhost` → blocks DNS rebinding.
- Every response sets `Content-Security-Policy: default-src 'self'`.
- `POST /api/infer` requires `Content-Type: application/json` (forces a CORS preflight the server never
  approves, so a web page on another origin can't call it) and caps the body at 64,000 bytes.
- `status()` combines `runtime.server_state()` (ready/loading/stopped), the allocation parsed from the server
  log (`split.py`), the worker ping, and local GPU telemetry into the object the dashboard polls.

See [ARCHITECTURE.md](ARCHITECTURE.md#the-coordinators-own-http-api-coordinatormainpy) for the endpoint table
and streaming format.

### coordinator/runtime.py — talking to llama-server
The only module that speaks to `llama-server`.
- `server_state()` / `serving()` — poll `GET /health` (200 ready, 503 loading, else not running).
- `chat_request()` — builds the `/v1/chat/completions` body: applies the length preset (short/medium/full →
  a brevity system message + a `max_tokens` cap), fixed `seed`, `temperature` from config, `cache_prompt` on
  for multi-turn chats, thinking disabled. `check_messages()` validates history is alternating user/assistant
  ending on the user.
- `complete()` — sends it with `stream: true`, reads the SSE stream, forwards each token piece to an optional
  callback, and returns text plus measured `ttft_ms`/`latency_ms` (timed locally) and the server's own
  tokens/s counts. Raises a friendly error on HTTP 400 (context too long) and `ConnectionError` if the stream
  ends without a finish reason (dropped link).
- `server()` (context manager) and `list_devices()`/`build_command()` — the **native-Windows** path (used by
  `coordinator.serve`), kept for reference; `build_command()` refuses to add any `--rpc` flag unless
  `ENABLE_REMOTE_RPC=true`. The in-use WSL path reimplements this in `scripts/wsl/serve.sh`.

### coordinator/split.py — reading how the model was split
Doesn't query the server; parses its log (`logs/ui-server.log`). `parse_allocation()` extracts per-device
model/KV/compute buffer sizes (ignoring the zero-size sizing pass). `parse_layers()` infers how many layers
each device holds from its share of the KV cache (which is equal-sized per layer). `ping_ms()` does one ICMP
ping to the worker. These feed the dashboard's "who runs which layers" panel.

### coordinator/allocation.py — the split *planner*
A standalone, deterministic planner (an **estimate**, not what's actually used at runtime — the runtime split
comes from the `-Split` flag). `plan(nodes, model_mib)` fills the fastest GPU first, reserving 1024 MiB per
device for KV/compute, and returns each node's share of the weights; raises if the model doesn't fit.
`tensor_split()` turns shares into a `--tensor-split` string in device order. Covered by tests; handy for
"would this model fit, and roughly how should it split?"

### coordinator/benchmark.py — repeatable measurements
`main(test_id)` starts the server (native path), does one unrecorded warm-up, then `BENCHMARK_REPETITIONS`
measured runs of a fixed prompt, sampling peak GPU in a background thread. Writes `results/<id>.json` (full
detail incl. model SHA-256 and whether all outputs were identical) and `results/<id>.csv`. This produced the
early `B0x` results; later numbers were taken through the dashboard and the split experiment.

### coordinator/serve.py
Tiny wrapper: starts the native-Windows model server via `runtime.server()` and holds it open until Ctrl+C.
Superseded by the WSL path for day-to-day use.

## dashboard/ — the front-end
Plain HTML/CSS/vanilla JS, no build step, served by `coordinator/main.py`.

- **index.html** — two views: **Chat** (messages, prompt box, Length select short/medium/full, New chat, Stop,
  example prompts; side panel with the two laptops, the layer strip and session token counts) and **Under the
  hood** (connection summary, per-laptop tokens/s table, the saved one-vs-two comparison, your question history
  with CSV download, and collapsible memory allocation / all saved results / logs).
- **app.js** — polls `/api/status`, `/api/results`, `/api/logs`; sends chat turns to `/api/infer` with
  `stream: true` and renders tokens as they arrive (NDJSON); Enter sends and Shift+Enter makes a newline;
  keeps and trims conversation history; renders the layer strip and the per-device breakdown; builds the CSV.
- **styles.css** — dark theme, the status chips, the colored layer-block grid.

## tests/ — unit tests (`pytest`)
20 tests, no GPU/model/network needed (hardware output is mocked). They cover: config validation accepts good
input and rejects bad (bad port, non-numeric context, max ≥ context, public/unspecified `WORKER_IP` when RPC
on); device list parsing and "exactly one match" selection; `build_command` refusing RPC unless opted in and
binding to loopback; the allocation planner (prefers the fast GPU, splits and orders the ratio correctly,
refuses overflow/unavailable nodes); log redaction; `nvidia-smi` parsing (keeps `[N/A]` as `None`, rounds a
decimal temperature); benchmark summary math; allocation/layer parsing from server-log text; prompt-token
counting incl. cached; and chat-request shaping (brevity presets, token cap, history validation).

Run: `.\.venv\Scripts\python.exe -m pytest tests/ -q` → `20 passed`.
