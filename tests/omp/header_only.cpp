#include <omp.h>

int main() {
    return !(omp_get_max_threads() > 0 && omp_get_num_procs() > 0 && omp_get_thread_num() == 0 &&
             omp_get_num_threads() == 1);
}
