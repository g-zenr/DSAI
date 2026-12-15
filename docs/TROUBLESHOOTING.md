# Troubleshooting

Every entry here is a problem that actually came up while building this POC, with the cause and the fix used.
Grouped by where you see it.

## Worker laptop

### "Only N MB RAM free; close your own applications first (need 3000)."
`start-worker.ps1`'s RAM check. Close your own apps (browser tabs are usually the biggest, then editors,
Docker Desktop). To see what's using memory:
```powershell
Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 8 Name, @{n='MB';e={[int]($_.WorkingSet64/1MB)}}
```
If WSL is running on the worker and you don't need anything in it, `wsl --shutdown` frees its memory.
Restarting the laptop and starting the worker before opening anything else also works. Leave antivirus, VPN
and company software running, and keep the 3000 MB floor as is. With auto-start installed, it retries every
30 s on its own, so freeing memory is enough.

### "…cannot be loaded because running scripts is disabled on this system."
PowerShell's execution policy. Rather than change it for the whole machine, run that one script with a
per-call override:
```powershell
powershell -ExecutionPolicy Bypass -File .\start-worker.ps1 -BindIp <ip> -IHaveWrittenAuthorization
```

### "The term '.\autostart.ps1' is not recognized…"
The file isn't in the current folder. `dir` to check. An older package won't contain `autostart.ps1`; copy it
in from this repo's `scripts/worker/`, or rebuild the package (it's included).

### A script created in Notepad runs but does nothing / the file is empty
Creating the file and saving it before pasting leaves it empty. Open it again, paste the full contents, save,
then run.

### Adding the firewall rule says "Access is denied."
The window isn't elevated. Open PowerShell with "Run as administrator" (the title bar should read
"Administrator: Windows PowerShell") and run the `New-NetFirewallRule` command again. If an elevated window
still says access is denied, that's company policy blocking firewall changes — ask IT to open the port rather
than trying to force it.

## Reaching the worker from the coordinator

### TCP check to port 50052 fails
Work through these in order:

1. **Is the worker actually running?** On the worker: `Get-Process ggml-rpc-server`. Nothing printed means it
   isn't up — start it, and read `logs\worker.err.log` if it won't stay up.
2. **Is the IP still correct?** Wi-Fi addresses change. On the worker: `ipconfig | Select-String "IPv4"`. Use
   the home-network address, not a virtual adapter (`192.168.56.x` is VirtualBox, and WSL has its own).
3. **Does even a local check on the worker fail?** On the worker:
   `Test-NetConnection <its-own-ip> -Port 50052`. If that fails too, nothing is listening — it's not a firewall
   issue, the worker process isn't up. If the local check passes but the coordinator's fails, it's the firewall
   (see the entry above).
4. **Is a model already loaded?** The worker serves one client at a time. While the coordinator has a model
   loaded and using it, a second TCP probe reports failure even though everything is fine. This is expected,
   not a fault.

### "invalid device: RPC0"
The coordinator started `llama-server` with `--device …,RPC0` but the worker wasn't reachable at that moment.
A plain TCP check can pass one second and the worker be gone the next (e.g. the auto-start watchdog stopped it
because it thought the laptop left the home network). Confirm with the real check before loading:
```powershell
wsl -d Ubuntu-24.04 -u root -- bash -c "export LD_LIBRARY_PATH=/usr/local/cuda-12.8/lib64:/usr/lib/wsl/lib:/opt/llama.cpp/build/bin; timeout 60 /opt/llama.cpp/build/bin/llama-server --rpc <ip>:50052 --list-devices"
```
You want an `RPC0: <ip>:50052 (… MiB …)` line, not just an open port.

### "Failed to connect to <ip>:50052" from --list-devices
The worker isn't listening (or isn't reachable). Same checklist as "TCP check fails" above.

## Coordinator laptop

### The model stays on "Loading" for a long time
Loading over the network is genuinely slow — 8B takes a few minutes, 14B about 20. It's normal. To confirm
it's progressing rather than stuck:
```powershell
# model server process alive and using CPU?
wsl -d Ubuntu-24.04 -u root -- bash -c "ps aux | grep llama-server | grep -v grep"
# GPU memory climbing?
nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
```
`/health` returns `{"status":"ok"}` once ready; a 503 "Loading model" means still loading, which is fine.

### Model server or dashboard died with no error in the log
If `logs/ui-server.log` just stops cleanly mid-session, the process was terminated rather than crashing —
usually because the shell that launched it closed. Restart with `start-ui.ps1`. (A real crash leaves an error,
e.g. "Remote RPC server crashed" when the worker link dropped.)

### "MAX_GENERATION_TOKENS must be smaller than CONTEXT_SIZE"
Config validation. Raise `-Context` or lower `-MaxTokens` so the context is larger than the longest answer.
`start-ui.ps1` passes both; the default 2048/4096 is fine.

### Very little free RAM; loads are slow or the machine struggles
WSL holds memory it used earlier and doesn't hand it back. If `vmmemWSL` is large and no model you want is
running, `wsl --shutdown` reclaims it (stops everything in WSL). Then check:
```powershell
[int](Get-Counter '\Memory\Available MBytes').CounterSamples[0].CookedValue
```
Loading wants roughly 2 GB+ free. Closing the browser helps most.

### "This chat is too long for the model. Press New chat."
The conversation plus the new prompt exceeds the context window. Start a new chat, or raise `-Context` (and
check VRAM has room). The dashboard already trims history to about 6000 characters.

### "port 8081 is already serving; stop that server first" / dashboard answers stale
A model server from an earlier run is still up. In WSL:
```powershell
wsl -d Ubuntu-24.04 -u root -- bash -c "pkill -f /opt/llama.cpp/build/bin/llama-server"
```
Then confirm nothing listens on 8081 (`ss -ltn | grep 8081` in WSL) before starting again.

### Native Windows llama.cpp binaries won't run (Smart App Control)
Expected on the coordinator: Smart App Control blocks the unsigned official binaries, which is why the model
server runs inside WSL2 instead. Leave Smart App Control on; use the WSL path (`start-ui.ps1`), not
`coordinator.serve`. See [RUNTIME_COMPATIBILITY_REPORT.md](RUNTIME_COMPATIBILITY_REPORT.md).

## Performance

### Splitting is slower than one laptop alone
For a model that fits in the coordinator's own VRAM (8B Q4 and smaller here), that's expected — the split adds
the slower worker GPU and a network hop to every token for no benefit. Use `-RogOnly` for those; only split
when the model is too big to fit alone (14B+). See [EXPERIMENTS.md](EXPERIMENTS.md).

### Tokens/s swings a lot between runs
A more balanced split (50/50, 60/40) makes the weaker worker GPU an unpredictable bottleneck. 80/20 is both
faster and far steadier on this hardware. See [EXPERIMENTS.md](EXPERIMENTS.md#split-ratio-experiment-2026-12-15).

### GPU utilization looks low on both laptops even while it's working
By design. In a layer split each GPU is idle while the other computes its layers. Low utilization per device
is not a fault; tokens/s is the number that matters, and it belongs to the pair.

## Hard limit

### Don't load models larger than Qwen3-14B-Q4_K_M on this hardware
A 30B attempt previously preceded a hard restart of the coordinator laptop. The cause was never proven, but
nothing larger than 14B Q4 is loaded now, with context kept modest. See
[EXPERIMENTS.md](EXPERIMENTS.md#model-size-vs-hardware).
