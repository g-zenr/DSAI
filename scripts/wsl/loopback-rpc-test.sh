#!/usr/bin/env bash
# LOOPBACK ONLY: client and RPC worker share one RTX 4050. Proves the build and the RPC path,
# NOT distributed inference. Also kills the worker mid-request to observe the failure.
set -u
BIN=/opt/llama.cpp/build/bin
MODEL=/mnt/c/Users/renzr/distributed-ai-data/models/Qwen3-4B-Q4_K_M.gguf
LOG=/mnt/c/Users/renzr/OneDrive/Documents/DSAI/distributed-ai-poc/logs
export LD_LIBRARY_PATH=/usr/local/cuda-12.8/lib64:/usr/lib/wsl/lib:$BIN
W=""
S=""
trap 'kill $S $W 2>/dev/null; wait 2>/dev/null' EXIT

ask() { # $1 = max tokens
  curl -s -m 120 -w '\nHTTP %{http_code} in %{time_total}s\n' http://127.0.0.1:8081/completion \
    -H 'Content-Type: application/json' \
    -d "{\"prompt\":\"Distributed artificial intelligence is\",\"n_predict\":$1,\"temperature\":0,\"seed\":1,\"cache_prompt\":false,\"ignore_eos\":true}"
}

echo "== binaries"; "$BIN/llama-cli" --version 2>&1 | head -2
"$BIN/ggml-rpc-server" -H 127.0.0.1 -p 50052 --device CUDA0 > "$LOG/loopback-worker.log" 2>&1 &
W=$!
sleep 3
echo "== devices"; "$BIN/llama-server" --rpc 127.0.0.1:50052 --list-devices 2>&1 | tail -4
"$BIN/llama-server" -m "$MODEL" --host 127.0.0.1 --port 8081 --rpc 127.0.0.1:50052 \
  --device CUDA0,RPC0 --split-mode layer --tensor-split 50,50 -ngl 99 -c 1024 --parallel 1 \
  --cors-origins http://127.0.0.1:8765 --no-cors-credentials -lv 4 > "$LOG/loopback-server.log" 2>&1 &
S=$!
for _ in $(seq 180); do
  curl -sf http://127.0.0.1:8081/health >/dev/null && break
  kill -0 $S 2>/dev/null || { echo "server exited"; tail -20 "$LOG/loopback-server.log"; exit 1; }
  sleep 1
done
echo "== allocation"; grep -E "offloaded|model buffer size|KV buffer size|compute buffer size" "$LOG/loopback-server.log" | tail -10
echo "== listeners"; ss -ltn | grep -E "50052|8081"
echo "== inference"; ask 64 | python3 -c 'import json,sys
body, status = sys.stdin.read().rsplit("\nHTTP", 1)
d = json.loads(body); t = d.get("timings", {})
print(d.get("content", d)[:300]); print("tok/s", t.get("predicted_per_second"), "tokens", t.get("predicted_n")); print("HTTP" + status)'
echo "== worker killed mid-request"
ask 700 > /tmp/during.txt &
C=$!
sleep 2
kill -9 $W; W=""
wait $C
tail -c 300 /tmp/during.txt
sleep 2
if kill -0 $S 2>/dev/null; then echo "server still running"; else wait $S; echo "server exited with $?"; fi
grep -iE "rpc|abort|error|fail" "$LOG/loopback-server.log" | tail -6
