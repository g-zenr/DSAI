# Runtime compatibility

| Runtime | RTX 4050 | RPC | Runs on ROG |
|---|---|---|---|
| llama.cpp b12977 official win-vulkan-x64 | not tested | yes (`ggml-rpc-server.exe`, `ggml-rpc.dll`) | **BLOCKED** by Smart App Control (unsigned) |
| Ollama 0.40.21 bundled llama-server (signed, build 59b716523) | detected via CUDA v13 | **no** ("RPC not supported in this build") | yes |

Official release: tag b12977 (the build behind stable v1.1.1), commit 1579b02545274244eb159d204218d8dfab37baf0.
URL: https://github.com/ggml-org/llama.cpp/releases/download/b12977/llama-b12977-bin-win-vulkan-x64.zip
SHA-256: 7eb25d19b6279242eadcd6bca45a1ffb2660b7de7fe074014ae6e2dc739c511f (matches the digest GitHub publishes).
RPC reference: https://github.com/ggml-org/llama.cpp/blob/b12977/tools/rpc/README.md

## Acer, driver 528.20 (NOT TESTED)
- Vulkan is the first candidate; whether this driver initializes ggml's Vulkan backend is unknown.
- CUDA 12.4 and 13.x builds are a poor bet: NVIDIA's published Windows minimum for CUDA 12.x is 528.33, as recalled and not re-checked.
- No driver change is planned on the company device.

## Ways to get an RPC-capable runtime on the ROG (owner decision, none taken)
1. Turn Smart App Control off, then use the official release. Simplest; weakens the laptop's protection.
2. Build llama.cpp with CUDA and RPC inside WSL2 (needs an Ubuntu distro and CUDA toolkit). Windows application control does not
   cover Linux binaries, so choose this knowingly. The Acer would still run the Windows Vulkan worker at the same revision.
3. Use a different pair of non-company, uncontrolled machines.
4. Code-signing a self-built binary does not by itself satisfy Smart App Control (it needs a publicly trusted certificate or reputation).
