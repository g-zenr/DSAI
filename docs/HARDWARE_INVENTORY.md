# Hardware inventory

## ROG Strix G16 (VERIFIED 2026-12-10)
- Windows 11 Home 10.0.26300, PowerShell 5.1
- i5-13450HX, 10 cores / 16 threads
- RAM 16003 MB total; only 1.1-1.5 GB free at measurement (WSL/Docker VM about 1.9 GB, browser, Claude)
- RTX 4050 Laptop 6141 MiB, driver 621.01; about 5.6 GB free
- Intel UHD Graphics also present
- Disk free about 109 GB
- Python 3.12, Git, CMake, Ollama 0.40.21, Tailscale. No MSVC, nvcc or iperf3.
- Smart App Control: enforcing (VerifiedAndReputablePolicyState=1)
- Wi-Fi 192.168.0.174/24 (Public profile). Ethernet not connected.

## Acer TravelMate (NOT TESTED, supplied by the owner)
i7-1355U, 15.7 GB RAM (2.03 GB free then), RTX 2050 4096 MiB, driver 528.20, Wi-Fi 192.168.0.149.
Smart App Control / application control state is unknown.

## Existing models
Ollama holds Qwen3.5-4B Q5_K_M (3.4 GB plus a vision projector), bge-m3 and nomic-embed-text. None were modified.
Running `ollama list` during discovery started the Ollama app.
