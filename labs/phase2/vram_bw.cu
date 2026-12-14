// Phase 2 lab: vector add, then memory bandwidth for each 128 MiB block of VRAM.
// The GTX 970 has 3.5 GB of fast memory and 0.5 GB of slow memory.
// Build: nvcc -O3 -gencode arch=compute_52,code=sm_52 vram_bw.cu -o vram_bw
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <cuda_runtime.h>

#define CHECK(x) do { cudaError_t e = (x); if (e != cudaSuccess) { \
  fprintf(stderr, "%s:%d %s\n", __FILE__, __LINE__, cudaGetErrorString(e)); exit(1); } } while (0)

__global__ void vadd(const float *a, const float *b, float *c, size_t n) {
  size_t i = (size_t)blockIdx.x * blockDim.x + threadIdx.x;
  if (i < n) c[i] = a[i] + b[i];
}

// One read and one write of 16 bytes per thread.
__global__ void touch(float4 *p, size_t n) {
  size_t i = (size_t)blockIdx.x * blockDim.x + threadIdx.x;
  if (i < n) { float4 v = p[i]; v.x += 1; v.y += 1; v.z += 1; v.w += 1; p[i] = v; }
}

static void test_vadd() {
  const size_t n = 1 << 24;
  std::vector<float> a(n), b(n), c(n);
  for (size_t i = 0; i < n; i++) { a[i] = i % 1000; b[i] = 2 * (i % 1000); }
  float *da, *db, *dc;
  CHECK(cudaMalloc(&da, n * 4)); CHECK(cudaMalloc(&db, n * 4)); CHECK(cudaMalloc(&dc, n * 4));
  CHECK(cudaMemcpy(da, a.data(), n * 4, cudaMemcpyHostToDevice));
  CHECK(cudaMemcpy(db, b.data(), n * 4, cudaMemcpyHostToDevice));
  vadd<<<(n + 255) / 256, 256>>>(da, db, dc, n);
  CHECK(cudaGetLastError());
  CHECK(cudaMemcpy(c.data(), dc, n * 4, cudaMemcpyDeviceToHost));
  size_t bad = 0;
  for (size_t i = 0; i < n; i++) bad += c[i] != a[i] + b[i];
  printf("vector add: %zu elements, %zu wrong -> %s\n", n, bad, bad ? "FAIL" : "PASS");
  cudaFree(da); cudaFree(db); cudaFree(dc);
  if (bad) exit(1);
}

int main() {
  test_vadd();
  const size_t bytes = 128u << 20, n = bytes / sizeof(float4);
  const int reps = 20;
  std::vector<float4 *> blocks;
  float4 *p;
  while (cudaMalloc(&p, bytes) == cudaSuccess) { CHECK(cudaMemset(p, 0, bytes)); blocks.push_back(p); }
  cudaGetLastError();  // clear the expected out-of-memory error
  cudaEvent_t t0, t1;
  CHECK(cudaEventCreate(&t0)); CHECK(cudaEventCreate(&t1));
  printf("block  end_MiB  GB/s (read+write)\n");
  for (size_t k = 0; k < blocks.size(); k++) {
    touch<<<(n + 255) / 256, 256>>>(blocks[k], n);  // warm up
    CHECK(cudaEventRecord(t0));
    for (int r = 0; r < reps; r++) touch<<<(n + 255) / 256, 256>>>(blocks[k], n);
    CHECK(cudaEventRecord(t1)); CHECK(cudaEventSynchronize(t1));
    float ms; CHECK(cudaEventElapsedTime(&ms, t0, t1));
    printf("%5zu  %7zu  %7.1f\n", k, (k + 1) * 128, 2.0 * bytes * reps / (ms * 1e6));
  }
  for (auto q : blocks) cudaFree(q);
}
