#include <cstdio>
#include <cuda_runtime.h>

__global__ void saxpy(float a, const float* x, float* y) {
    y[threadIdx.x] += a * x[threadIdx.x];
}

int main() {
    float *x, *y;
    if (cudaMallocManaged(&x, 256 * sizeof(float)) || cudaMallocManaged(&y, 256 * sizeof(float)))
        return puts(cudaGetErrorString(cudaGetLastError())), 1;
    for (int i = 0; i < 256; ++i) x[i] = i, y[i] = 1;
    saxpy<<<1, 256>>>(2, x, y);
    if (cudaDeviceSynchronize() != cudaSuccess) return puts(cudaGetErrorString(cudaGetLastError())), 1;
    if (cudaError_t e = cudaGetLastError()) return puts(cudaGetErrorString(e)), 1;
    printf("%g\n", y[255]);
    cudaFree(x);
    cudaFree(y);
    return 0;
}
