# Phase 2 results (2026-12-13)

Driver 580.196.07 (CUDA driver API 13.0), toolkit 12.9.2 (nvcc V12.9.86), host compiler g++-14.

## deviceQuery (cuda-samples v12.9)
GTX 970, compute capability 5.2, 13 SMs x 128 = 1664 CUDA cores, 256-bit bus. Result = PASS.

## vram_bw.cu
Build: `nvcc -O3 -gencode arch=compute_52,code=sm_52 vram_bw.cu -o vram_bw`

- Vector add, 16M floats: PASS.
- Read+write bandwidth, 128 MiB blocks, allocated until VRAM was full (30 blocks, 3840 MiB):

| Blocks | Allocated up to | GB/s |
|---|---|---|
| 0-25 | 3328 MiB | 147 |
| 26-28 | 3712 MiB | 20.4 |
| 29 | 3840 MiB | 78 |

The fast area ends near 3.4 GB. Past that, bandwidth falls about 7x. Block 29 was faster,
probably because it maps partly onto fast memory: cudaMalloc order is not physical order.
So the plan's limit holds: keep model + KV cache under about 3.4 GB.

## Fix needed on Ubuntu 26.04
glibc 2.43 declares sinpi, cospi and rsqrt with noexcept, and CUDA 12.9's headers do not,
so every .cu file failed to compile. `scripts/phase2-cuda.sh` patches the 6 lines in
`crt/math_functions.h` (backup: `math_functions.h.orig`). llama.cpp needs this too.
