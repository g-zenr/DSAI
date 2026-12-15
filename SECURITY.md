# Security

## Authorization status

- **Coordinator (ROG):** the owner's own device.
- **Worker #1 (Acer, 192.168.0.149):** company-owned. **Organizational authorization confirmed by the
  owner in chat before anything was copied to or run on it.**
- **A second worker is a separate device and needs its own separate written authorization** before any
  package is copied to it or any process is started on it — confirming one device does not cover another,
  even an identical model.

## What this means in practice

- llama.cpp's RPC protocol has no authentication or encryption. Upstream's own documentation says never to run
  it on an open or sensitive network. This project treats it accordingly:
  - The worker binds to its own private LAN address only — never `0.0.0.0`, never a public interface.
  - No port forwarding, no router configuration, no exposure beyond the home Wi-Fi it's tested on.
  - The worker is only started for the duration of a test session and stopped afterward
    (`scripts/worker/stop-worker.ps1`), or auto-stops itself if it detects it's left that network
    (`scripts/worker/autostart.ps1`).
- The coordinator's dashboard and model server bind to `127.0.0.1` only; nothing about the chat UI itself is
  exposed to the network.
- No firewall rule beyond the one narrow inbound exception for the RPC port (added manually, by the device's
  own administrator, never automated) is created by anything in this repo. No antivirus, VPN, endpoint
  protection, Smart App Control, or corporate configuration is disabled or modified by any script here.
- No company documents, credentials, or confidential prompts are used — testing uses synthetic prompts only.
- A VPN such as Tailscale does not fix RPC's lack of authentication and is not treated as a substitute for
  network isolation.

## Known hardware risk

A 30B model load attempt previously preceded a hard restart of the coordinator laptop. The cause was never
proven, but the response was to stop attempting anything larger than Qwen3-14B-Q4_K_M on this hardware,
with context capped and a RAM watchdog available during loads. See `docs/EXPERIMENTS.md`.

## Smart App Control (ROG)

Left on, enforcing. It blocks the official llama.cpp Windows release's unsigned binaries outright — the
workaround is running the model server inside WSL2 instead (Linux binaries aren't subject to Smart App
Control). Turning Smart App Control off is the device owner's decision and was not done; it would lower
protection for every program on the laptop, not just this one.

## If you're extending this project to a new device

1. Get written organizational authorization for that specific device first.
2. Run `scripts/worker/preflight.ps1` (read-only) and stop if it reports Smart App Control or an IT policy that
   would block this.
3. Start the worker only with `-IHaveWrittenAuthorization` explicitly passed — the scripts refuse to run
   without it.
4. Stop it when you're done testing.
