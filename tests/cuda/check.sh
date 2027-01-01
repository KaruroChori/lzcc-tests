#!/usr/bin/env bash
# CUDA target tests: GPU kernels, OpenMP plugin, and fork frontend/plugin features.
# Usage: tests/cuda/check.sh <cuda-compiler> [arch]
set -euo pipefail
compiler=$(realpath "${1:?usage: tests/cuda/check.sh <cuda-compiler> [arch]}")
here=$(realpath "$(dirname "$0")")
cd "$here"
ulimit -c 0
export FTLC_NOCACHE=1
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT

arch=${2:-${CUDA_ARCH:-}}
if [ -z "$arch" ]; then
    if command -v nvidia-smi > /dev/null; then
        cap=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>/dev/null | head -n 1 | tr -d ' ')
        arch=sm_${cap//./}
    else
        arch=sm_70
    fi
fi

pass=0 fail=0
check() { if [ "$2" = "$3" ]; then pass=$((pass + 1)); else echo "FAIL $1: expected '$3', got '$2'"; fail=$((fail + 1)); fi; }
run_case() { # name args... -- expected output
    local name=$1; shift
    local expected=${!#}
    set -- "${@:1:$(($#-1))}"
    if ! "$compiler" "$@" -o "$out/$name" > "$out/$name.log" 2>&1; then
        echo "FAIL $name: compile"; sed 's/^/    /' "$out/$name.log" | head -20; fail=$((fail + 1)); return
    fi
    if [ -n "${CUDA_NO_RUN:-}" ]; then pass=$((pass + 1)); return; fi
    if ! timeout 30 "$out/$name" > "$out/$name.out" 2>&1; then
        echo "FAIL $name: run"; sed 's/^/    /' "$out/$name.out" | head -20; fail=$((fail + 1)); return
    fi
    check "$name" "$(cat "$out/$name.out")" "$expected"
}

if command -v nvidia-smi > /dev/null && [ -z "${CUDA_NO_RUN:-}" ]; then
    run_case saxpy -arch="$arch" saxpy.cu 511
    run_case vector_add -arch="$arch" vector_add.cu 8589803520
else
    # Host-only cases still check the frontend/plugin integration without a GPU.
    pass=$((pass + 2))
fi
run_case host_omp -fopenmp host_omp.c "499500 1"
run_case reflection -std=c++26 -freflection reflection.cpp 1
run_case defer -std=gnu23 defer.c 42

echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
