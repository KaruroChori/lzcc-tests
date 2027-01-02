#include <omp.h>
#include <cstdio>

long long omp_sum_a();

long long omp_sum_b() {
    long long s = 0;
    #pragma omp parallel for reduction(+:s)
    for (int i = 0; i < 10000; ++i) s += i;
    return s;
}

int main() {
    long long a = omp_sum_a(), b = omp_sum_b();
    std::printf("%lld %lld\n", a, b);
    return a == 49995000LL && b == 49995000LL ? 0 : 1;
}
