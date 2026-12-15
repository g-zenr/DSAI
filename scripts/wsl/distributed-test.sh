#!/usr/bin/env bash
# Two-laptop run: local RTX 4050 plus the RPC worker. Needs organizational approval for the worker.
# Usage: distributed-test.sh <worker-ip:port | local> [local,remote split]   e.g. 192.168.0.149:50052 60,40
set -eu
RPC=${1:?worker ip:port}
SPLIT=${2:-60,40}
BIN=/opt/llama.cpp/build/bin
MODEL=/mnt/c/Users/renzr/distributed-ai-data/models/Qwen3-4B-Q4_K_M.gguf
LOG=/mnt/c/Users/renzr/OneDrive/Documents/DSAI/distributed-ai-poc/logs
export LD_LIBRARY_PATH=/usr/local/cuda-12.8/lib64:/usr/lib/wsl/lib:$BIN

ARGS=(--device CUDA0)
NAME=wsl-local
if [ "$RPC" != local ]; then
NAME=distributed
echo "== devices"
DEVICES=$(timeout 60 "$BIN/llama-server" --rpc "$RPC" --list-devices 2>&1 | tail -4)
echo "$DEVICES"
# The remote description must not be a CPU or Intel device; check the worker window too.
grep -q "RPC0" <<<"$DEVICES" || { echo "no remote device"; exit 1; }

ARGS=(--rpc "$RPC" --device CUDA0,RPC0 --split-mode layer --tensor-split "$SPLIT")
fi

"$BIN/llama-server" -m "$MODEL" --host 127.0.0.1 --port 8081 "${ARGS[@]}" -ngl 99 -c 1024 --parallel 1 \
  --cors-origins http://127.0.0.1:8765 --no-cors-credentials -lv 4 > "$LOG/$NAME-server.log" 2>&1 &
S=$!
trap 'kill $S 2>/dev/null; wait 2>/dev/null' EXIT
start=$(date +%s)
until curl -sf http://127.0.0.1:8081/health >/dev/null; do
  kill -0 $S 2>/dev/null || { echo "server exited"; tail -20 "$LOG/$NAME-server.log"; exit 1; }
  [ $(($(date +%s) - start)) -lt 600 ] || { echo "load timed out"; exit 1; }
  sleep 1
done
echo "load_seconds=$(($(date +%s) - start))"
echo "== allocation"
grep -E "offloaded|model buffer size|KV buffer size|compute buffer size" "$LOG/$NAME-server.log" | tail -10

echo "== inference (1 warm-up, 5 measured)"
for i in 0 1 2 3 4 5; do
  curl -sf -m 300 http://127.0.0.1:8081/v1/chat/completions -H 'Content-Type: application/json' -d \
    '{"messages":[{"role":"user","content":"Explain distributed artificial intelligence in three short sentences."}],"max_tokens":128,"temperature":0,"seed":1,"cache_prompt":false,"chat_template_kwargs":{"enable_thinking":false}}' |
    python3 -c 'import json,sys
d = json.load(sys.stdin); t = d["timings"]; i = sys.argv[1]
if i == "1": print(d["choices"][0]["message"]["content"])
if i != "0": print("run", i, "gen_tok_s", round(t["predicted_per_second"], 1), "prompt_ms", round(t["prompt_ms"], 1), "gen_ms", round(t["predicted_ms"], 1))' "$i"
done
