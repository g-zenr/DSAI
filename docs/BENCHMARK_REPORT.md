# Benchmark report (2026-12-10)

B01: local RTX 4050 only. Ollama's signed llama-server (build 59b716523, CUDA v13), **not** the official RPC-capable release.
Qwen3-4B Q4_K_M, SHA-256 7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5, context 1024, temperature 0,
thinking off, one warm-up and 5 measured runs. Raw data: `results/B01.json`, `results/B01.csv`.

| Metric | Median | Min | Max |
|---|---|---|---|
| Time to first token (ms) | 27.0 | 23.5 | 55.1 |
| End-to-end latency (ms) | 699.6 | 693.9 | 734.8 |
| Prompt tokens/s (22-token prompt) | 1027 | 945 | 1069 |
| Generation tokens/s | 62.5 | 61.8 | 63.0 |

- Model load 9.1 s (18.9 s on the first, cold run)
- Peak GPU: 2959 MiB (268 idle), 96% utilization, 62 °C
- 37/37 layers on CUDA0: 2376 MiB weights, 144 MiB KV cache, 78 MiB compute buffer; 304 MiB CPU-mapped
- 0 errors; all 5 outputs identical and on topic
- Not collected: peak system RAM, CPU utilization

B02-B09 (Acer and distributed runs, larger models): **NOT TESTED.** B10 latency: see the network report. B11 throughput: NOT TESTED.
