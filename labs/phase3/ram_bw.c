// Phase 3 lab: RAM read bandwidth, the limit for token generation on the CPU.
// Build: gcc -O3 -march=native -fopenmp ram_bw.c -o ram_bw   Run: OMP_NUM_THREADS=N ./ram_bw
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <immintrin.h>
#include <omp.h>

int main(void) {
  const size_t bytes = 1ul << 30, n = bytes / sizeof(__m256);   // 1 GiB, far above the 8 MB cache
  __m256 *a = aligned_alloc(64, bytes);
  #pragma omp parallel for
  for (size_t i = 0; i < n; i++) a[i] = _mm256_set1_ps(1.0f);
  double best = 0;
  for (int r = 0; r < 5; r++) {
    struct timespec t0, t1; clock_gettime(CLOCK_MONOTONIC, &t0);
    __m256 total = _mm256_setzero_ps();
    #pragma omp parallel
    {
      __m256 s0 = _mm256_setzero_ps(), s1 = s0, s2 = s0, s3 = s0;
      #pragma omp for nowait
      for (size_t i = 0; i < n; i += 4) {
        s0 = _mm256_add_ps(s0, a[i]);     s1 = _mm256_add_ps(s1, a[i + 1]);
        s2 = _mm256_add_ps(s2, a[i + 2]); s3 = _mm256_add_ps(s3, a[i + 3]);
      }
      #pragma omp critical
      total = _mm256_add_ps(total, _mm256_add_ps(_mm256_add_ps(s0, s1), _mm256_add_ps(s2, s3)));
    }
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double s = (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9, gbs = bytes / s / 1e9;
    float out[8]; _mm256_storeu_ps(out, total);
    if (out[0] != (float)(n / 8)) {}  // use the result so the loop is kept
    if (gbs > best) best = gbs;
  }
  printf("threads %d  read %.1f GB/s\n", omp_get_max_threads(), best);
  free(a);
}
