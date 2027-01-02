#include <omp.h>

long long omp_sum_a() {
    long long s = 0;
    #pragma omp parallel for reduction(+:s)
    for (int i = 0; i < 10000; ++i) s += i;
    return s;
}
