#include <omp.h>
#include <cstdio>
#include <filesystem>

long long pool_run_a();

int main() {
    long long a = pool_run_a();
    long long b = 0;
    #pragma omp parallel for reduction(+:b)
    for (int i = 0; i < 10000; ++i) b += i;
    int tasks = 0;
    for (auto& entry : std::filesystem::directory_iterator("/proc/self/task")) {
        (void)entry;
        ++tasks;
    }
    std::printf("sums=%lld,%lld tasks=%d\n", a, b, tasks);
    return a == 49995000LL && b == 49995000LL ? 0 : 1;
}
