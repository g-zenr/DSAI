#!/usr/bin/env bash
# Loads the model once per split ratio, benchmarks it, then moves on.
# Usage: split-experiment.sh <model> <split1> [split2] ...
set -u
BIN=/opt/llama.cpp/build/bin
export LD_LIBRARY_PATH=/usr/local/cuda-12.8/lib64:/usr/lib/wsl/lib:$BIN
MODEL=${1:?model filename}; shift
RESULTS=/mnt/c/Users/renzr/OneDrive/Documents/DSAI/distributed-ai-poc/results/split-experiment.jsonl
: > "$RESULTS"
PROMPT='Explain in a few sentences why the sky is blue.'

for SPLIT in "$@"; do
  echo "=== split $SPLIT ==="
  pkill -9 -f "$BIN/llama-server" 2>/dev/null
  sleep 2
  "$BIN/llama-server" -m "/mnt/c/Users/renzr/distributed-ai-data/models/$MODEL" \
    --host 127.0.0.1 --port 8081 --rpc 192.168.0.149:50052 --device CUDA0,RPC0 \
    --split-mode layer --tensor-split "$SPLIT" -ngl 99 -c 4096 --parallel 1 \
    --cors-origins http://127.0.0.1:8765 --no-cors-credentials -lv 2 \
    > /tmp/split-$SPLIT.log 2>&1 &
  SPID=$!

  # Wait for the model to finish loading (up to 8 minutes).
  ready=0
  for i in $(seq 1 96); do
    sleep 5
    if curl -s --max-time 3 http://127.0.0.1:8081/health 2>/dev/null | grep -q '"ok"'; then ready=1; break; fi
    kill -0 "$SPID" 2>/dev/null || break
  done
  if [ "$ready" != 1 ]; then
    echo "{\"split\":\"$SPLIT\",\"error\":\"failed to load\"}" >> "$RESULTS"
    continue
  fi

  # Three warmed-up runs; take the median by just recording all three.
  for run in 1 2 3; do
    RESP=$(curl -s --max-time 60 http://127.0.0.1:8081/v1/chat/completions -H "Content-Type: application/json" \
      -d "{\"messages\":[{\"role\":\"user\",\"content\":\"$PROMPT\"}],\"max_tokens\":80}")
    TPS=$(echo "$RESP" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['timings']['predicted_per_second'])" 2>/dev/null)
    echo "{\"split\":\"$SPLIT\",\"run\":$run,\"tok_s\":$TPS}" >> "$RESULTS"
    echo "  run $run: $TPS tok/s"
  done
done
pkill -9 -f "$BIN/llama-server" 2>/dev/null
echo "Done. Results in $RESULTS"
