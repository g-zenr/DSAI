# Network validation (ROG to Acer, ICMP only)

| Sample | Sent | Lost | Min | Median | Avg | p95 | Max |
|---|---|---|---|---|---|---|---|
| Earlier (owner supplied) | 4 | 0 | 8 | - | 61 | - | 144 |
| ping.exe, 2026-12-10 | 30 | 2 (6%) | 5 | - | 277 | - | 1708 |
| script, 2026-12-10 | 100 | 6 (6%) | 2 | 61 | 185 | 798 | 1352 |
| script recheck, 2026-12-10 23:54 | 100 | 0 | 1 | 3 | 29 | 162 | 353 |

All times in ms. The 23:54 recheck over Wi-Fi was much better (no loss, median 3 ms) but still spiky; the link varies.
The verdict below is from the earlier samples. **Verdict: FAILED for performance purposes.** Loss and latency spikes this large would stall token generation,
because layer-split inference crosses the network for every token. Wi-Fi power saving or interference is a likely cause, not proven.
Use a direct or switched Ethernet cable and re-run `scripts/test-connectivity.ps1`.

NOT TESTED: TCP port 50052, TCP throughput (no iperf3, no authorized listener), reverse direction, RPC.
