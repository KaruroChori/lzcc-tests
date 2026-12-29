#include <stdio.h>
#include <stdint.h>

int main(void) {
    uint64_t first = 0;
#pragma omp parallel for reduction(+:first)
    for (long i = 0; i < 100000; ++i) first += (uint64_t)(i % 7);

    uint64_t second = 0;
    _Pragma("omp parallel for reduction(+:second)")
    for (long i = 0; i < 1000; ++i) second += (uint64_t)i;

    printf("openmp %llu %llu\n", (unsigned long long)first, (unsigned long long)second);
    return 0;
}
