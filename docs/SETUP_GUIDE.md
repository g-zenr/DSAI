# Setup guide: from zero to a model running on two laptops

This is the full sequence that was actually used to build this POC, in order. Each step says which laptop it
runs on, what it does, and how to check it worked before moving on.

- **Coordinator** = the laptop that holds the model and runs the chat page (here: ASUS ROG Strix G16, RTX 4050).
- **Worker** = the laptop that lends its GPU (here: Acer TravelMate, RTX 2050, company-owned).

> **Before anything touches the worker:** if it's company-owned, get written authorization from your
> organization for that specific device. The worker scripts refuse to run without `-IHaveWrittenAuthorization`,
> but that flag is your statement that you have it, not a substitute for it. See [../SECURITY.md](../SECURITY.md).

Paths below assume Windows user `renzr` and this repo at
`C:\Users\renzr\OneDrive\Documents\DSAI\distributed-ai-poc`. Several scripts hard-code these paths (see
[SCRIPTS_REFERENCE.md](SCRIPTS_REFERENCE.md#hard-coded-paths)); change them if yours differ.

---

## Part A: Coordinator laptop

### A1. Check what you have (read-only)

```powershell
.\scripts\preflight.ps1
```

Prints OS, CPU, RAM, free disk, GPUs (via `nvidia-smi`), Smart App Control state, IPv4 addresses and network
profile. Changes nothing. What matters:

| Field | You want |
|---|---|
| `gpus` | An NVIDIA GPU listed (the coordinator uses CUDA) |
| `free_disk_gb` | 20+ GB (an 8B model is ~5 GB, 14B ~9 GB, plus the build) |
| `smart_app_control` | If `1` (enforcing), native Windows llama.cpp binaries will be blocked; use WSL2 (A2). Don't turn it off to get around this. |

### A2. Install WSL2 with Ubuntu 24.04

The official llama.cpp Windows binaries are unsigned, and Smart App Control blocks them. Linux binaries inside
WSL2 aren't checked by it, so the model server runs there instead.

```powershell
wsl --install -d Ubuntu-24.04
```

Reboot if asked, then open Ubuntu once to create the Linux user. Check the GPU is visible inside WSL (WSL uses
the Windows NVIDIA driver, nothing to install in Linux):

```powershell
wsl -d Ubuntu-24.04 -- nvidia-smi
```

### A3. Build llama.cpp with CUDA and RPC inside WSL

```powershell
wsl -d Ubuntu-24.04 -u root -- bash /mnt/c/Users/renzr/OneDrive/Documents/DSAI/distributed-ai-poc/scripts/wsl/build-llama.sh
```

What it does ([scripts/wsl/build-llama.sh](../scripts/wsl/build-llama.sh)):

1. Installs build tools (`git`, `cmake`, `build-essential`).
2. Adds NVIDIA's **WSL-specific** CUDA apt repository (signed keyring) and installs only the CUDA 12.8 compiler
   and libraries (`cuda-nvcc-12-8`, `cuda-cudart-dev-12-8`, `libcublas-dev-12-8`, `cuda-nvml-dev-12-8`). No
   Linux GPU driver is installed; WSL uses the Windows one.
3. Clones llama.cpp tag **`b12977`** into `/opt/llama.cpp` and **refuses to continue unless the commit is
   exactly `1579b02545274244eb159d204218d8dfab37baf0`**, so a moved tag can't silently change the code.
4. Configures with `-DGGML_CUDA=ON -DGGML_RPC=ON -DCMAKE_CUDA_ARCHITECTURES=89` (89 = Ada Lovelace, the RTX
   40-series) and builds `llama-server`, `llama-cli` and `ggml-rpc-server`.

Success ends with `BUILD_OK`. Takes roughly 15-30 minutes. Binaries land in `/opt/llama.cpp/build/bin`.

**Why the exact version matters:** the coordinator and worker must run the *same* llama.cpp revision. The
RPC protocol isn't stable across versions; a mismatch fails at connect time or, worse, misbehaves. The worker
package (B1) uses the official Windows release of the same tag.

Check it:

```powershell
wsl -d Ubuntu-24.04 -u root -- bash -c "export LD_LIBRARY_PATH=/usr/local/cuda-12.8/lib64:/usr/lib/wsl/lib:/opt/llama.cpp/build/bin; /opt/llama.cpp/build/bin/llama-server --list-devices"
```

You should see `CUDA0: NVIDIA GeForce RTX 4050 Laptop GPU (...)`.

### A4. Get the model files

Models live **outside** the repo (and outside OneDrive, so sync doesn't choke on 5-9 GB files), in
`%USERPROFILE%\distributed-ai-data\models\`. The two currently kept:

| File | Size | SHA-256 |
|---|---|---|
| `Qwen3-8B-Q4_K_M.gguf` | ~5.0 GB | `d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785` |
| `Qwen3-14B-Q4_K_M.gguf` | 9,001,752,960 bytes | `500a8806e85ee9c83f3ae08420295592451379b4f8cf2d0f41c15dffeb6b81f0` |

Download the GGUF files from Qwen's official GGUF repositories on Hugging Face (`Qwen/Qwen3-8B-GGUF`,
`Qwen/Qwen3-14B-GGUF`). Over flaky Wi-Fi, use a resumable download (`curl -C -`) — large downloads were
interrupted several times during this project. **Always verify the hash** before use:

```powershell
Get-FileHash "$env:USERPROFILE\distributed-ai-data\models\Qwen3-8B-Q4_K_M.gguf" -Algorithm SHA256
```

**Size ceiling on this hardware:** don't load anything bigger than Qwen3-14B-Q4_K_M. See
[EXPERIMENTS.md](EXPERIMENTS.md#model-size-vs-hardware) for why.

### A5. Python environment for the dashboard

The dashboard uses only the Python standard library; `pytest` is the only dependency, for tests. Python 3.12+.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest tests/ -q
```

Expect `20 passed`. The tests need no GPU, model or network.

### A6. Try it on the coordinator alone first

```powershell
.\scripts\start-ui.ps1 -RogOnly
```

Opens `http://127.0.0.1:8765`. The status chip shows "Loading" until the model is in memory, then "Model
ready". Ask a question. If this doesn't work, don't add a worker yet; fix this first
([TROUBLESHOOTING.md](TROUBLESHOOTING.md)). Ctrl+C in that window stops everything.

---

## Part B: Worker package (built on the coordinator)

### B1. Build the package

```powershell
.\scripts\build-worker-package.ps1
```

What it does ([scripts/build-worker-package.ps1](../scripts/build-worker-package.ps1)):

1. Takes the official llama.cpp **`b12977` win-vulkan-x64** release zip from
   `%USERPROFILE%\distributed-ai-data\downloads\` and **refuses to continue unless its SHA-256 is
   `7eb25d19b6279242eadcd6bca45a1ffb2660b7de7fe074014ae6e2dc739c511f`** (the digest GitHub publishes for that
   release). Download it first from
   `https://github.com/ggml-org/llama.cpp/releases/download/b12977/llama-b12977-bin-win-vulkan-x64.zip`.
2. Unzips it into `artifacts/acer-worker/bin/`.
3. Copies the worker scripts (`scripts/worker/*`) and `preflight.ps1` alongside.
4. Copies the Microsoft Visual C++ runtime DLLs from this PC's `System32` into `bin/` — **only after checking
   each one's Authenticode signature is valid** — so the worker doesn't need the VC++ redistributable installed
   (installing software on a company laptop is exactly what we're avoiding).
5. Writes `SHA256SUMS.txt` listing the hash of every file in the package.
6. Zips it all into `artifacts/acer-worker.zip` and prints the zip's hash.

**Why Vulkan on the worker, not CUDA:** the Acer's NVIDIA driver (528.20) is older than what recent CUDA
builds need, and updating drivers on a company device is off the table. Vulkan works with that driver.

### B2. Get the package onto the worker

Any of these works; pick what your organization is comfortable with:

| Method | How |
|---|---|
| USB drive | Copy `artifacts\acer-worker.zip` |
| One-off LAN share | On the coordinator: `.\.venv\Scripts\python.exe scripts\share_package.py 192.168.0.174` — serves **only** that zip, at a random unguessable URL, for 30 minutes, then stops itself. Prints the URL and the zip's SHA-256. |
| Plain download on the worker | `Invoke-WebRequest <url> -OutFile "$env:USERPROFILE\acer-worker.zip"` then `Expand-Archive "$env:USERPROFILE\acer-worker.zip" "$env:USERPROFILE\acer-worker-pkg" -Force` |

Plain HTTP has no integrity protection, which is why `share_package.py` prints the hash: compare it with
`Get-FileHash` on the worker before unzipping.

---

## Part C: Worker laptop

All commands from inside the unzipped package folder (e.g. `C:\Users\<you>\acer-worker-pkg`).

> If PowerShell says *"running scripts is disabled on this system"*, don't change the machine's execution
> policy. Run each script for that one call only:
> `powershell -ExecutionPolicy Bypass -File .\start-worker.ps1 ...`

### C1. Read-only checks

```powershell
.\preflight.ps1
.\bin\llama-cli.exe --list-devices
```

Confirm the NVIDIA GPU (RTX 2050) is listed as a Vulkan device, **not** just the Intel integrated GPU. If
preflight shows `smart_app_control: 1` or IT policy blocks unsigned programs, stop; don't work around it.

### C2. Find the worker's LAN address

```powershell
ipconfig | Select-String "IPv4"
```

Use the address on your home Wi-Fi/Ethernet (here `192.168.0.149`). Ignore virtual adapters such as
`192.168.56.1` (VirtualBox) or WSL's.

### C3. Start the worker

```powershell
.\start-worker.ps1 -BindIp 192.168.0.149 -IHaveWrittenAuthorization
```

Before starting anything it checks, and refuses if any fail: the authorization switch is present; `-BindIp` is
a loopback or private address; every file matches `SHA256SUMS.txt` (tampering or a corrupt copy is caught);
at least **3000 MB of RAM is free**; exactly one GPU matches `-Gpu` (default `RTX 2050`). Then it launches
`ggml-rpc-server.exe` bound to that one IP and port 50052, logs to `logs\`, writes `worker.pid`, and prints:

```
Worker PID 42772 on 192.168.0.149:50052 using Vulkan1. Run .\stop-worker.ps1 when testing ends.
```

Low on RAM? Close your own apps (browser, editors, Docker Desktop). Never close antivirus, VPN or company
software to make room.

### C4. Firewall

Windows may block inbound connections to the worker. If the coordinator can't reach it but the worker is
running, the worker's own administrator can add one narrow rule — **this repo's scripts never create firewall
rules**:

```powershell
# On the worker, in an "Administrator: Windows PowerShell" window
New-NetFirewallRule -DisplayName "RPC worker (50052)" -Direction Inbound -Protocol TCP -LocalPort 50052 -Profile Private -Action Allow
```

`-Profile Private` means it only applies on networks marked Private (home), not public Wi-Fi. If even an
elevated window says *Access is denied*, it's company policy: ask IT, don't force it.

### C5. Optional: auto-start at sign-in

```powershell
.\autostart.ps1 -Install -IHaveWrittenAuthorization
```

Records your router's hardware (MAC) address as "home", and puts a launcher in your Startup folder. After the
next sign-in, a minimized "RPC worker" window waits for the home network and enough free RAM, starts the
worker, and stops it within about 30 seconds of the laptop leaving that network. Remove with
`.\autostart.ps1 -Remove`. Full behaviour: [WORKER_GUIDE.md](WORKER_GUIDE.md#auto-start).

---

## Part D: Run the two together (coordinator)

### D1. Check the coordinator can see the worker's GPU

A TCP port check isn't enough (it only proves something is listening). Ask llama.cpp itself:

```powershell
wsl -d Ubuntu-24.04 -u root -- bash -c "export LD_LIBRARY_PATH=/usr/local/cuda-12.8/lib64:/usr/lib/wsl/lib:/opt/llama.cpp/build/bin; timeout 60 /opt/llama.cpp/build/bin/llama-server --rpc 192.168.0.149:50052 --list-devices"
```

You want two lines: `CUDA0: ... RTX 4050 ...` and `RPC0: 192.168.0.149:50052 (... MiB ...)`. Only one
connection at a time is accepted by the worker, so run this *before* starting the model, not during.

### D2. Free memory on the coordinator

Loading needs roughly 2 GB+ of free RAM on the coordinator. WSL keeps memory it used earlier and doesn't give
it back; if `vmmemWSL` is large and no model is running:

```powershell
wsl --shutdown
```

(This stops everything in WSL. Don't do it while a model you want is loaded.)

### D3. Start

```powershell
.\scripts\start-ui.ps1
```

Defaults: worker `192.168.0.149:50052`, split `80,20`, model `Qwen3-8B-Q4_K_M.gguf`, context 4096, max answer
2048 tokens. Loading over the network takes **several minutes** (8B: ~3-11 min; 14B: ~20 min); the page shows
"Loading" meanwhile. When ready, the side panel shows both laptops and the layer strip (for example, at a
60/40 split the 8B model showed layers 1-23 on the ROG and 24-36 on the Acer).

Other forms:

```powershell
.\scripts\start-ui.ps1 -Model Qwen3-14B-Q4_K_M.gguf -Split 70,30 -Context 1024
.\scripts\start-ui.ps1 -Workers '192.168.0.149:50052','192.168.0.213:50052' -Split 60,20,20
```

### D4. Stop

- Coordinator: Ctrl+C in the `start-ui.ps1` window (stops the model server and the dashboard).
- Worker: `.\stop-worker.ps1` (or close the auto-start window). **Always stop the worker when you're done** —
  it has no password, so anything on the network could use it while it runs.

---

## Adding another worker

Each extra worker is a separate device: separate written authorization, then Part C on that laptop, then pass
it in `-Workers` with one more number in `-Split`. See [SCALING.md](SCALING.md).
