# Worker guide

Everything about the worker laptop: what runs there, every safety check, auto-start, monitoring, and how to
stop it. The worker is company-owned; the rules in [../SECURITY.md](../SECURITY.md) apply to every step.

## What runs on the worker

Only one program: **`ggml-rpc-server.exe`** from the official llama.cpp `b12977` Windows Vulkan release.

- It holds **no model file**. When the coordinator connects, it sends the weights for the layers assigned to
  this worker; they live in the worker's GPU memory until the connection ends.
- For each token, it receives that token's activations from the coordinator, runs its layers on the GPU, and
  sends the result back.
- It listens on one IP and port (`-H <BindIp> -p 50052`) and serves **one client at a time**.
- It has **no authentication and no encryption**. Anyone who can reach the port can use the GPU and send it
  data. That's why it binds to a private LAN address only, runs only while you're testing, and auto-start
  stops it when the laptop leaves the home network.
- It runs on the NVIDIA GPU via Vulkan (`--device Vulkan1` on the Acer; `Vulkan0` is usually the Intel iGPU).

## Package contents

```
acer-worker-pkg/
├── bin/                     official llama.cpp b12977 win-vulkan-x64 + signed VC++ runtime DLLs
├── start-worker.ps1         start, after checks
├── stop-worker.ps1          stop
├── autostart.ps1            optional: start at sign-in, home network only
├── monitor.ps1              GPU usage, once a second
├── preflight.ps1            read-only inventory
├── README.md                short version of this guide
├── WORKER_PROMPT.md         instructions to paste into an AI assistant on the worker (safety rules included)
├── SHA256SUMS.txt           hash of every file above
├── logs/                    created at start: worker.out.log, worker.err.log
└── worker.pid               created at start: the running worker's process ID
```

## start-worker.ps1

```powershell
.\start-worker.ps1 -BindIp <ip> [-Port 50052] [-Gpu 'RTX 2050'] -IHaveWrittenAuthorization
```

Checks, in order. **Any failure stops the script before anything starts:**

| # | Check | Failure message |
|---|---|---|
| 1 | `-IHaveWrittenAuthorization` was passed | *Refusing to start: get written authorization for this device first…* |
| 2 | `-BindIp` is loopback (`127.x`) or private (`10.x`, `192.168.x`, `172.16–31.x`) | *BindIp must be a loopback or private address.* |
| 3 | Every file matches `SHA256SUMS.txt` | *Checksum mismatch: <file>* |
| 4 | At least 3000 MB of RAM free | *Only N MB RAM free; close your own applications first (need 3000).* |
| 5 | Exactly one GPU name contains `-Gpu` in `llama-cli --list-devices` | *Expected exactly one device matching 'RTX 2050', found N.* |

Then it starts `ggml-rpc-server.exe -H <BindIp> -p <Port> --device <matched device>` with output redirected
to `logs\worker.out.log` / `logs\worker.err.log`, saves its process ID to `worker.pid`, and prints
`Worker PID … on <ip>:<port> using <device>.`

**Why 3000 MB:** receiving and holding its share of the model uses system RAM as well as GPU memory, and the
rest of Windows still needs room. The coordinator laptop hard-restarted during an earlier, much bigger load;
the floor is a conservative margin so the worker isn't pushed that close to the edge. Don't lower it.

**Execution policy:** if scripts are disabled on the laptop, run
`powershell -ExecutionPolicy Bypass -File .\start-worker.ps1 ...` — that applies to this one run only and
changes no setting.

## stop-worker.ps1

```powershell
.\stop-worker.ps1
```

Reads `worker.pid`. Stops that process **only if it's actually `ggml-rpc-server`** (so a reused process ID
can't make it kill something else), then deletes `worker.pid`. Prints `Stopped worker N.`, `Worker was not
running.`, or `No worker.pid; nothing to stop.`

Check nothing is left listening:

```powershell
Get-NetTCPConnection -LocalPort 50052 -State Listen -ErrorAction SilentlyContinue
```

No output means it's stopped.

## Auto-start

```powershell
.\autostart.ps1 -Install -IHaveWrittenAuthorization [-BindIp 192.168.0.149] [-Port 50052]
.\autostart.ps1 -Remove
.\autostart.ps1            # run the loop by hand, in this window (useful to see why it isn't starting)
```

**Install:**

1. Refuses without `-IHaveWrittenAuthorization`.
2. Identifies the home network by the **router's MAC address**: it finds the network interface that owns
   `-BindIp`, that interface's default gateway, pings the gateway once, and reads its MAC from the neighbour
   (ARP) table. IP ranges like `192.168.0.x` are used by almost every home and café router, so the MAC is a far
   better "is this my network" test. Fails with a clear message if the laptop doesn't have `-BindIp` right now.
3. Saves `{BindIp, Port, RouterMac}` to `autostart.json` next to the script.
4. Writes a one-line launcher, `acer-rpc-worker.cmd`, to your **user** Startup folder
   (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`) — no admin rights, no scheduled task, no
   service, nothing system-wide. It runs `powershell -NoProfile -File autostart.ps1` minimized.

**At each sign-in (or when run by hand), the loop:**

1. If something already listens on the port, says so and exits (no double start).
2. If the router MAC doesn't match, prints *Not on the home network; waiting.* and checks again every 30 s.
3. Calls `start-worker.ps1` with the saved settings. If any of its checks fail (most often low RAM), prints
   *Not started: <reason> Trying again in 30 seconds.* and retries.
4. Once started, keeps the window open and checks the router MAC every 10 s. After **3 misses in a row**
   (~30 s off the home network) it runs `stop-worker.ps1`, then goes back to waiting.
5. If the worker exits on its own, prints *Worker stopped.* and ends.

The worker shares the "RPC worker" window's console, so **closing that window stops the worker too** (the
script's own comment says so). Leave it open while you use the model; run `stop-worker.ps1` to stop it cleanly.

**Remove:** deletes the Startup launcher and `autostart.json`, then runs `stop-worker.ps1`.

## monitor.ps1

```powershell
.\monitor.ps1
```

Prints the NVIDIA GPU's memory used/total, utilization and temperature every second and appends to
`gpu.csv`. Run it in a second window while the model is in use. Expect **low utilization even when working
correctly**: in a layer split the worker is idle while the coordinator computes its layers, and vice versa.

## Checking the worker from the coordinator

| Method | What it proves |
|---|---|
| `Test-NetConnection 192.168.0.149 -Port 50052` | Something accepts TCP on that port. Says *False* while a model is loaded (one client at a time), so it's only meaningful when nothing is connected. |
| `llama-server --rpc 192.168.0.149:50052 --list-devices` (in WSL) | The worker speaks the right protocol version and reports its GPU memory. **The reliable check.** |
| The dashboard's side panel | "Acer worker · holding model layers" plus the layer strip, read from the model server's own log. |

## Using an AI assistant on the worker

`WORKER_PROMPT.md` is a prompt to paste into an assistant (e.g. Claude Desktop) on the worker. It tells the
assistant to confirm written authorization first, never to disable or work around Smart App Control,
antivirus, firewall, execution policy or company settings, never to install or update drivers, to use only
synthetic data, and to report real command output one step at a time.
