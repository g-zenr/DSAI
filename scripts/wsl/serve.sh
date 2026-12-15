#!/usr/bin/env bash
# Keeps the model server running for the dashboard.
# Usage: serve.sh <worker-ip:port[,worker-ip:port...] | local> [split] [model] [context] [experts-in-RAM layers]
# One worker: split is "rog,worker" e.g. 60,40. Two workers: "rog,worker1,worker2" e.g. 50,25,25.
set -eu
RPC=${1:?worker ip:port[,ip:port] or local}
MODEL=${3:-Qwen3-4B-Q4_K_M.gguf}
CONTEXT=${4:-4096}
BIN=/opt/llama.cpp/build/bin
export LD_LIBRARY_PATH=/usr/local/cuda-12.8/lib64:/usr/lib/wsl/lib:$BIN
if [ "$RPC" = local ]; then
  ARGS=(--device CUDA0)
  SPLIT=${2:-100}
else
  # One RPC0 per comma-separated worker, in the same order as $RPC.
  WORKER_COUNT=$(($(grep -o , <<<"$RPC" | wc -l) + 1))
  DEVICES=CUDA0
  for ((i = 0; i < WORKER_COUNT; i++)); do DEVICES+=",RPC$i"; done
  SPLIT=${2:-60,40}
  SPLIT_COUNT=$(($(grep -o , <<<"$SPLIT" | wc -l) + 1))
  if [ "$SPLIT_COUNT" -ne $((WORKER_COUNT + 1)) ]; then
    echo "Split '$SPLIT' has $SPLIT_COUNT value(s) but there are $((WORKER_COUNT + 1)) devices (ROG + $WORKER_COUNT worker(s)). Fix the split and retry." >&2
    exit 1
  fi
  ARGS=(--rpc "$RPC" --device "$DEVICES" --split-mode layer --tensor-split "$SPLIT")
fi
# For mixture-of-experts models: keep the experts of the first N layers in system memory.
if [ "${5:-0}" -gt 0 ]; then ARGS+=(--n-cpu-moe "$5"); fi
LOG=/mnt/c/Users/renzr/OneDrive/Documents/DSAI/distributed-ai-poc/logs/ui-server.log
echo "Loading the model. Over the network this takes several minutes. Ctrl+C stops it."
"$BIN/llama-server" -m "/mnt/c/Users/renzr/distributed-ai-data/models/$MODEL" \
  --host 127.0.0.1 --port 8081 "${ARGS[@]}" -ngl 99 -c "$CONTEXT" --parallel 1 \
  --cors-origins http://127.0.0.1:8765 --no-cors-credentials -lv 4 2>&1 | tee "$LOG" |
  grep --line-buffered -E "listening on|offloaded|model buffer size|error|abort"
