#include <emmintrin.h>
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
        for (unsigned i = 0; i < N; i += 4) {
            __m128i a = _mm_loadu_si128((const __m128i*)(ia + i));
            __m128i b = _mm_loadu_si128((const __m128i*)(ib + i));
            __m128i c = _mm_add_epi32(_mm_add_epi32(_mm_slli_epi32(a, 2), a), b);
            _mm_storeu_si128((__m128i*)(ic + i), c);
        }
        uint32_t sum = 0;
        for (unsigned i = 0; i < N; ++i) sum += ic[i];
        for (unsigned i = 0; i < N; i += 4) {
            __m128 a = _mm_loadu_ps(fa + i);
            __m128 b = _mm_loadu_ps(fb + i);
            __m128 c = _mm_add_ps(_mm_mul_ps(b, _mm_set1_ps(2.0f)), _mm_set1_ps(1.0f));
            a = _mm_add_ps(a, c);
            _mm_storeu_ps(fa + i, a);
        }
        uint32_t fsum = 0;
        for (unsigned i = 0; i < N; ++i) fsum += (uint32_t)(uint64_t)fa[i];
        acc = (acc ^ sum) * 1099511628211ULL;
        acc = (acc ^ fsum) * 1099511628211ULL;
    }
    printf("simd-intrinsics-sse2 %llu\n", (unsigned long long)acc);
    return 0;
}
