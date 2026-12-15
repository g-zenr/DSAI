# Glossary

**Coordinator** — the laptop that holds the model file, runs the chat dashboard, and drives inference. Here the
ASUS ROG (RTX 4050). Also called "ROG" in the code and UI.

**Worker** — a laptop that lends its GPU to the coordinator over RPC. It holds no model file of its own. Here
the Acer laptop(s) (RTX 2050). Also called "Acer" in the UI.

**Layer split / layer-parallel model parallelism** — splitting a model's transformer layers across devices, so
the first N layers run on one GPU and the rest on another. **Every token passes through all devices in order.**
This is *not* load balancing (which would send whole requests to whichever machine is free) — one request uses
all machines at once, sequentially per layer.

**`--tensor-split` / split ratio** — llama.cpp's flag setting the fraction of layers per device, in device
order (coordinator first). `80,20` = 80% of layers on the coordinator, 20% on the worker. See
[EXPERIMENTS.md](EXPERIMENTS.md).

**RPC (here)** — llama.cpp's own remote-procedure protocol for sending tensor data between `llama-server` (the
coordinator) and `ggml-rpc-server` (the worker). A binary TCP protocol with **no authentication and no
encryption** — the reason this project keeps it strictly on a private LAN and only while testing. Not to be
confused with HTTP/JSON-RPC.

**`llama-server`** — llama.cpp's inference server. Runs on the coordinator (inside WSL here), loads the model,
exposes an OpenAI-style HTTP API, and — when given `--rpc` — offloads some layers to a worker.

**`ggml-rpc-server`** — llama.cpp's RPC worker binary. All that runs on a worker laptop. Serves one client at a
time.

**GGUF** — the model file format llama.cpp loads (e.g. `Qwen3-8B-Q4_K_M.gguf`).

**Quantization (Q4_K_M, Q5_K_M, Q6_K)** — how aggressively the model's weights are compressed. Lower (Q4) =
smaller file, less VRAM, slightly lower quality; higher (Q6) = larger, more VRAM. The `_K_M` variants are
k-quant medium.

**KV cache** — the per-token key/value state the model keeps for the context so far. Sized per layer, which is
how `coordinator/split.py` infers each device's layer count from its share of the cache.

**Context (window) / `-c`** — the maximum number of tokens (prompt + answer + history) the model can consider
at once. Capped here (default 4096) for memory safety.

**TTFT (time to first token)** — milliseconds from sending the prompt to the first word appearing. The
dashboard measures it per answer.

**tokens/s (generation)** — how fast the model produces output tokens. In a split it's the speed of the *pair*,
not either device alone. The headline performance number.

**WSL2** — Windows Subsystem for Linux. Used on the coordinator to run a CUDA+RPC build of llama.cpp, because
Smart App Control blocks the unsigned native-Windows binaries but doesn't check Linux ones.

**Smart App Control (SAC)** — a Windows 11 security feature that blocks unsigned/untrusted executables. Left
enforcing on the coordinator; the reason for the WSL2 workaround.

**Vulkan / CUDA** — two GPU backends. The coordinator uses CUDA (newer driver); the worker uses Vulkan (its
older driver predates current CUDA Windows requirements, and drivers aren't changed on a company device).

**`-ngl 99`** — "offload up to 99 layers to GPU(s)" — effectively all of them.

**`--parallel 1`** — one request in flight at a time (this is a demo, not a multi-user service).
