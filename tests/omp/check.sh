#!/usr/bin/env bash
# OpenMP plugin tests: include-only support, multi-TU support and CMake FindOpenMP.
# Usage: tests/omp/check.sh [compiler]
set -euo pipefail
compiler=$(realpath "${1:-$(dirname "$0")/../../build/stage1}")
cd "$(dirname "$0")"
ulimit -c 0
export FTLC_NOCACHE=1
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
ln -s "$compiler" "$out/lzcc"
ln -s "$compiler" "$out/ftl-lzcc"
lzcc="$out/lzcc"
ftl="$out/ftl-lzcc"
export LZCC_RUNTIME_DIR="$out/rt"
export OMP_NUM_THREADS=4

for cc in "$lzcc" "$ftl"; do
    "$cc" -fopenmp -O2 header_only.cpp -o "$out/header_only"
    timeout 20 "$out/header_only"
done

"$lzcc" --allow-cross-tu-virtual -fopenmp -O2 parallel_a.cpp parallel_b.cpp -o "$out/mt_driver"
printf '49995000 49995000\n' | cmp - <(timeout 20 "$out/mt_driver")
"$ftl" -fopenmp -O2 parallel_a.cpp parallel_b.cpp -o "$out/mt_standalone"
printf '49995000 49995000\n' | cmp - <(timeout 20 "$out/mt_standalone")

"$lzcc" --allow-cross-tu-virtual -fopenmp -O2 -c parallel_a.cpp -o "$out/a.o"
"$lzcc" --allow-cross-tu-virtual -fopenmp -O2 -c parallel_b.cpp -o "$out/b.o"
"$lzcc" -fopenmp "$out/a.o" "$out/b.o" -o "$out/mt_objects"
printf '49995000 49995000\n' | cmp - <(timeout 20 "$out/mt_objects")

if [ -d /proc/self/task ]; then
    "$lzcc" --allow-cross-tu-virtual -fopenmp -O2 pool_a.cpp pool_b.cpp -o "$out/pool"
    pool=$("$out/pool")
    printf '%s\n' "$pool" | grep -q '^sums=49995000,49995000 tasks='
    tasks=$(printf '%s\n' "$pool" | sed -n 's/.*tasks=\([0-9]*\).*/\1/p')
    [ -n "$tasks" ] && [ "$tasks" -le 5 ]
fi

if command -v cmake > /dev/null; then
    cmake -S cmake -B "$out/cmake" -DCMAKE_CXX_COMPILER="$lzcc" > "$out/cmake.log" 2>&1
    cmake --build "$out/cmake" >> "$out/cmake.log" 2>&1
    printf '49995000 49995000\n' | cmp - <(timeout 20 "$out/cmake/omp_probe")
fi

echo "omp: passed"
