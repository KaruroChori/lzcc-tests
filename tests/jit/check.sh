#!/usr/bin/env bash
# JIT expression evaluator using liblzcc in-memory sources and emit_function.
# Usage: tests/jit/check.sh <lzcc> <lzcc-source-dir>
set -euo pipefail
if [ $# -ne 2 ]; then
    echo "usage: tests/jit/check.sh <lzcc> <lzcc-source-dir>" >&2
    exit 2
fi
compiler=$(realpath "$1") || exit 2
srcroot=$(realpath "$2") || exit 2
arch_flags=()
case "$(uname -s):$(uname -m)" in
    Linux:x86_64) arch_flags=(-DFTL_ARCH_X64 -DFTL_OS_LINUX) ;;
    Linux:aarch64) arch_flags=(-DFTL_ARCH_A64 -DFTL_OS_LINUX -fsigned-char) ;;
    *)
        echo "jit: skipped (requires x86-64 or AArch64 Linux)"
        exit 0
        ;;
esac
[ -f "$srcroot/src/unity.cpp" ] && [ -f "$srcroot/include/lzcc/compile.hpp" ] || {
    echo "jit: source tree not found at $srcroot" >&2
    exit 2
}
if [ ! -d "$srcroot/build/gen" ]; then
    echo "jit: missing $srcroot/build/gen (run the bootstrap/mkembed/mkimage steps first)" >&2
    exit 2
fi
cd "$(dirname "$0")"
ulimit -c 0
export FTLC_NOCACHE=1 LC_ALL=C
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
ln -s "$compiler" "$out/lzcc"
lzcc="$out/lzcc"
export LZCC_RUNTIME_DIR="$out/rt"
mkdir -p "$LZCC_RUNTIME_DIR"

if ! (cd "$srcroot" && FTLC_JOBS="${FTLC_JOBS:-4}" "$lzcc" --allow-cross-tu-virtual "${arch_flags[@]}" -std=c++23 -O2 \
    -fPIC -shared -DLZCC_LIBRARY -Isrc -Ibuild/gen src/unity.cpp -o "$out/liblzcc.so") > "$out/build-lib.log" 2>&1; then
    echo "jit: FAIL could not build liblzcc.so"
    tail -n 40 "$out/build-lib.log"
    exit 1
fi

cxx=${CXX:-g++}
if ! command -v "$cxx" > /dev/null; then cxx=c++; fi
if ! "$cxx" -std=c++23 -O2 -I"$srcroot/include" expr_jit.cpp -L"$out" -llzcc \
    -Wl,-rpath,"$out:$LZCC_RUNTIME_DIR" -Wl,-rpath-link,"$LZCC_RUNTIME_DIR" \
    -o "$out/expr_jit" > "$out/build-host.log" 2>&1; then
    echo "jit: FAIL could not build JIT host"
    cat "$out/build-host.log"
    exit 1
fi

if ! LD_LIBRARY_PATH="$LZCC_RUNTIME_DIR:$out${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
    timeout 60 "$out/expr_jit" > "$out/run.log" 2>&1; then
    echo "jit: FAIL JIT expression evaluator"
    cat "$out/run.log"
    exit 1
fi
cat "$out/run.log"
echo "jit: passed"
