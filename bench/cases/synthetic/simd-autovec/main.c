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
        ia[i] = x;
        ib[i] = (x * 3u) ^ 0x9e3779b9u;
        fa[i] = (float)(x & 255u);
        fb[i] = (float)((x >> 8) & 127u);
    }
    uint64_t acc = 1469598103934665603ULL;
    for (unsigned r = 0; r < REPS; ++r) {
        for (unsigned i = 0; i < N; ++i) ic[i] = ia[i] * 5u + ib[i];
        uint32_t sum = 0;
        for (unsigned i = 0; i < N; ++i) sum += ic[i];
        for (unsigned i = 0; i < N; ++i) {
            fb[i] = fb[i] * 2.0f + 1.0f;
            fa[i] = fa[i] + fb[i];
        }
        uint32_t fsum = 0;
        for (unsigned i = 0; i < N; ++i) fsum += (uint32_t)(uint64_t)fa[i];
        acc = (acc ^ sum) * 1099511628211ULL;
        acc = (acc ^ fsum) * 1099511628211ULL;
    }
    printf("simd-autovec %llu\n", (unsigned long long)acc);
    return 0;
}
