#!/usr/bin/env bash
# Phase 2b: CUDA toolkit 12.9 (last one that compiles for Maxwell, sm_52).
# NVIDIA's ubuntu2604 repo has no 12.9, so this uses the ubuntu2404 repo.
# That repo also has newer drivers that drop Maxwell, so a pin blocks everything but CUDA 12.9.
# Usage: sudo phase2-cuda.sh [--dry-run]   (dry run sets up the repo, then only simulates)
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
export DEBIAN_FRONTEND=noninteractive
REPO=https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2404/x86_64
FPR=EB693B3035CD5710E231E123A4B469963BF863CC
KEY=/etc/apt/keyrings/nvidia-cuda.asc

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
curl -fsSL "$REPO/3bf863cc.pub" -o "$tmp/key.asc"
got=$(gpg --homedir "$tmp" --show-keys --with-colons "$tmp/key.asc" | awk -F: '$1=="fpr"{print $10; exit}')
[ "$got" = "$FPR" ] || { echo "Unexpected key fingerprint: $got"; exit 1; }
install -D -m 644 "$tmp/key.asc" "$KEY"

cat > /etc/apt/preferences.d/nvidia-cuda <<PIN
Package: *
Pin: origin developer.download.nvidia.com
Pin-Priority: -1

Package: /^(cuda|lib).*-12-9(-.*)?$/ cuda-toolkit-config-common cuda-toolkit-12-config-common
Pin: origin developer.download.nvidia.com
Pin-Priority: 500
PIN
echo "deb [signed-by=$KEY] $REPO /" > /etc/apt/sources.list.d/nvidia-cuda.list

apt-get update
# Compiler and libraries only: no Nsight GUI tools on a headless box.
# gcc 14 is the newest host compiler that CUDA 12.9 accepts (the system default is 15).
# cuda-nvml-dev: nvml.h, which the llama.cpp CUDA backend includes.
PK=(cuda-compiler-12-9 cuda-libraries-dev-12-9 cuda-nvml-dev-12-9 gcc-14 g++-14)
if [ "${1:-}" = --dry-run ]; then
  apt-get install -s --no-install-recommends "${PK[@]}"; exit
fi
apt-get install -y --no-install-recommends "${PK[@]}"

# glibc 2.41+ declares sinpi, cospi and rsqrt (and the f versions) with noexcept.
# CUDA 12.9's math_functions.h does not, so every .cu file fails to compile.
# Add the same noexcept to those 6 declarations. Safe to run twice; backup is .orig.
H=/usr/local/cuda-12.9/targets/x86_64-linux/include/crt/math_functions.h
[ -e "$H.orig" ] || cp -p "$H" "$H.orig"
sed -i -E 's/^(extern __DEVICE_FUNCTIONS_DECL__ __device_builtin__ (double|float) +(sinpi|cospi|rsqrt)f?\((double|float) x\));$/\1 noexcept (true);/' "$H"
n=$(grep -c -E '(sinpi|cospi|rsqrt)f?\((double|float) x\) noexcept \(true\);' "$H")
[ "$n" = 6 ] || { echo "math_functions.h patch: expected 6 lines, got $n"; exit 1; }

cat > /etc/profile.d/cuda.sh <<'ENV'
export CUDA_HOME=/usr/local/cuda-12.9
export PATH="$CUDA_HOME/bin:$PATH"
export NVCC_PREPEND_FLAGS="-ccbin /usr/bin/g++-14"
ENV
/usr/local/cuda-12.9/bin/nvcc --version
