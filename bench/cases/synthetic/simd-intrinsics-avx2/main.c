#include <immintrin.h>
#include <stdint.h>
#include <stdio.h>

#define N 32768u
#define REPS 64u

static uint32_t ia[N], ib[N], ic[N];
static float fa[N], fb[N];

int main(void) {
    uint32_t x = 0x12345678u;
    for (unsigned i = 0; i < N; ++i) {
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;
        ia[i] = x; ib[i] = x * 5u + 1u;
        fa[i] = (float)(x & 255u); fb[i] = (float)((x >> 8) & 127u);
    }
    uint64_t acc = 1469598103934665603ULL;
    for (unsigned r = 0; r < REPS; ++r) {
        for (unsigned i = 0; i < N; i += 8) {
            __m256i a = _mm256_loadu_si256((const __m256i*)(ia + i));
            __m256i b = _mm256_loadu_si256((const __m256i*)(ib + i));
            __m256i c = _mm256_add_epi32(_mm256_add_epi32(_mm256_slli_epi32(a, 2), a), b);
            _mm256_storeu_si256((__m256i*)(ic + i), c);
        }
        uint32_t sum = 0;
        for (unsigned i = 0; i < N; ++i) sum += ic[i];
        for (unsigned i = 0; i < N; i += 8) {
            __m256 a = _mm256_loadu_ps(fa + i);
            __m256 b = _mm256_loadu_ps(fb + i);
            __m256 c = _mm256_fmadd_ps(b, _mm256_set1_ps(2.0f), _mm256_set1_ps(1.0f));
            a = _mm256_add_ps(a, c);
            _mm256_storeu_ps(fa + i, a);
        }
        uint32_t fsum = 0;
        for (unsigned i = 0; i < N; ++i) fsum += (uint32_t)(uint64_t)fa[i];
        acc = (acc ^ sum) * 1099511628211ULL;
        acc = (acc ^ fsum) * 1099511628211ULL;
    }
    printf("simd-intrinsics-avx2 %llu\n", (unsigned long long)acc);
    return 0;
}
