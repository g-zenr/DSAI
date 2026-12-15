# Acer worker package

**Do not copy or run this on the company laptop until your organization has authorized it in writing.**
The RPC server has no authentication or encryption. Upstream says never to run it on an open or sensitive network.

1. Check the inventory (read-only): `.\preflight.ps1`
   If `smart_app_control` is 1, or your IT policy blocks unsigned programs, stop here. Do not turn it off on a company device.
2. Check the GPU is visible: `.\bin\llama-cli.exe --list-devices` (the driver 528.20 + Vulkan combination is untested).
3. Start, on an isolated test network only: `.\start-worker.ps1 -BindIp 192.168.0.149 -IHaveWrittenAuthorization`
4. In a second window: `.\monitor.ps1`
5. When done: `.\stop-worker.ps1`. Logs are in `logs\`.

Windows may ask to allow network access, or silently block it. That decision belongs to you and IT; these scripts
do not create firewall rules. Health check from the coordinator: `.\scripts\test-connectivity.ps1 -Tcp`.
The `-H` and `--device` flags have not been run locally (the ROG blocked the binaries); confirm with `.\bin\ggml-rpc-server.exe --help`.
