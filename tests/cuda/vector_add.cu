#include <cstdio>
#include <cuda_runtime.h>

__global__ void add(const int* a, const int* b, int* c, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) c[i] = a[i] + b[i];
}

int main() {
    constexpr int n = 1 << 16;
    int *a, *b, *c;
    if (cudaMallocManaged(&a, n * sizeof(int)) || cudaMallocManaged(&b, n * sizeof(int)) ||
        cudaMallocManaged(&c, n * sizeof(int)))
        return 1;
    for (int i = 0; i < n; ++i) a[i] = i, b[i] = 3 * i, c[i] = 0;
    add<<<(n + 255) / 256, 256>>>(a, b, c, n);
    if (cudaDeviceSynchronize() != cudaSuccess) return 2;
    long long sum = 0;
    for (int i = 0; i < n; ++i) sum += c[i];
    printf("%lld\n", sum);
    cudaFree(a);
    cudaFree(b);
    cudaFree(c);
    return 0;
}
