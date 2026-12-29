#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define SORT_N 32768u
#define PRIME_N 100000u
#define STR_N 65536u

static uint32_t data[SORT_N];
static char text[STR_N];

static uint32_t rng_state = 0x12345678u;

static uint32_t next_rng(void) {
    uint32_t x = rng_state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    rng_state = x;
    return x;
}

static void quicksort(uint32_t *a, int lo, int hi) {
    while (lo < hi) {
        uint32_t pivot = a[lo + ((hi - lo) >> 1)];
        int i = lo, j = hi;
        while (i <= j) {
            while (a[i] < pivot) ++i;
            while (a[j] > pivot) --j;
            if (i <= j) {
                uint32_t t = a[i];
                a[i] = a[j];
                a[j] = t;
                ++i;
                --j;
            }
        }
        if (j - lo < hi - i) {
            if (lo < j) quicksort(a, lo, j);
            lo = i;
        } else {
            if (i < hi) quicksort(a, i, hi);
            hi = j;
        }
    }
}

int main(void) {
    uint64_t acc = 1469598103934665603ULL;
    for (unsigned round = 0; round < 18; ++round) {
        for (unsigned i = 0; i < SORT_N; ++i) data[i] = next_rng() ^ (i * 2654435761u);
        quicksort(data, 0, (int)SORT_N - 1);
        for (unsigned i = 0; i < SORT_N; ++i) {
            acc ^= data[i];
            acc *= 1099511628211ULL;
        }
        acc += data[(round * 7919u) % SORT_N];
    }

    unsigned char composite[PRIME_N + 1];
    memset(composite, 0, sizeof(composite));
    unsigned primes = 0;
    for (unsigned i = 2; i <= PRIME_N; ++i) {
        if (!composite[i]) {
            ++primes;
            if ((uint64_t)i * i <= PRIME_N)
                for (unsigned j = i * i; j <= PRIME_N; j += i) composite[j] = 1;
        }
    }

    rng_state = 0x9E3779B9u;
    for (unsigned i = 0; i < STR_N; ++i) text[i] = (char)('a' + (next_rng() % 26));
    uint64_t h1 = 5381, h2 = 0;
    for (unsigned i = 0; i < STR_N; ++i) {
        h1 = ((h1 << 5) + h1) ^ (unsigned char)text[i];
        h2 = (h2 * 1315423911ULL) ^ (unsigned char)text[i];
    }

    printf("algorithms %llu %u %llu %llu\n",
           (unsigned long long)acc, primes,
           (unsigned long long)h1, (unsigned long long)h2);
    return 0;
}
