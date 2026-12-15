#!/usr/bin/env bash
# Run as root inside Ubuntu-24.04 (WSL2). Installs the CUDA compiler from NVIDIA's WSL repository
# (no driver: WSL uses the Windows one) and builds llama.cpp with CUDA and RPC.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
TAG=b12977
COMMIT=1579b02545274244eb159d204218d8dfab37baf0
SRC=/opt/llama.cpp
REPO=https://developer.download.nvidia.com/compute/cuda/repos/wsl-ubuntu/x86_64

apt-get update -q
apt-get install -y -q --no-install-recommends ca-certificates curl git cmake build-essential

curl -fsSL "$REPO/cuda-wsl-ubuntu-keyring.gpg" -o /usr/share/keyrings/cuda-wsl-ubuntu-keyring.gpg
curl -fsSL "$REPO/cuda-wsl-ubuntu.pin" -o /etc/apt/preferences.d/cuda-repository-pin-600
echo "deb [signed-by=/usr/share/keyrings/cuda-wsl-ubuntu-keyring.gpg] $REPO /" > /etc/apt/sources.list.d/cuda.list
apt-get update -q
apt-get install -y -q --no-install-recommends cuda-nvcc-12-8 cuda-cudart-dev-12-8 libcublas-dev-12-8 cuda-nvml-dev-12-8

[ -d "$SRC" ] || git clone -q --depth 1 --branch "$TAG" https://github.com/ggml-org/llama.cpp "$SRC"
[ "$(git -C "$SRC" rev-parse HEAD)" = "$COMMIT" ] || { echo "unexpected source commit"; exit 1; }

export PATH=/usr/local/cuda-12.8/bin:$PATH
cmake -S "$SRC" -B "$SRC/build" -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DGGML_RPC=ON \
  -DCMAKE_CUDA_ARCHITECTURES=89 -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_CURL=OFF
cmake --build "$SRC/build" -j 4 --target llama-server llama-cli ggml-rpc-server
ls -l "$SRC/build/bin" | grep -E "llama-server|llama-cli|rpc"
echo BUILD_OK
