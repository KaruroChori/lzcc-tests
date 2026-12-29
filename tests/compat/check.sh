#!/usr/bin/env bash
# Compatibility contract tests for lzcc's C ABI and lzcc-only C++ object modes.
# Usage: tests/compat/check.sh [compiler]   (default: build/stage1)
set -euo pipefail
compiler=$(realpath "${1:-$(dirname "$0")/../../build/stage1}")
cd "$(dirname "$0")"
ulimit -c 0
export FTLC_NOCACHE=1
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
ln -s "$compiler" "$out/lzcc"
lzcc="$out/lzcc"
export LZCC_RUNTIME_DIR="$out/rt"
export LD_LIBRARY_PATH="$out/rt:$out${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

run_ok() {
    local name=$1
    shift
    if ! "$@" > "$out/$name.log" 2>&1; then
        echo "compat: FAIL supported case '$name'"
        cat "$out/$name.log"
        exit 1
    fi
    echo "compat: ok $name"
}

expect_known_failure() {
    local name=$1 pattern=$2
    shift 2
    if bash -c '"$@"' bash "$@" > "$out/$name.log" 2>&1; then
        echo "compat: expected known limitation '$name' unexpectedly passed; update docs/tests"
        cat "$out/$name.log"
        exit 1
    fi
    if [ -n "$pattern" ] && ! grep -qF -- "$pattern" "$out/$name.log"; then
        echo "compat: known limitation '$name' failed without expected output '$pattern'"
        cat "$out/$name.log"
        exit 1
    fi
    echo "compat: known limitation confirmed: $name"
}

# --- Supported: lzcc exports a C ABI shared library consumed by a host C program ---
run_ok c_api_lib "$lzcc" -std=gnu23 -O2 -fPIC -shared c_api_lib.c -o "$out/libcapi.so"
run_ok c_api_host cc -O2 c_api_host.c "$out/libcapi.so" -Wl,-rpath,"$out" -Wl,-rpath-link,"$out/rt" -o "$out/c_api_host"
run_ok c_api_run "$out/c_api_host"
printf 'r=13\n' | cmp - "$out/c_api_run.log"

# --- Supported: lzcc and host callbacks passed directly across a C boundary ---
run_ok host_call_lib cc -O2 -shared -fPIC host_call.c -o "$out/libhostcall.so"
run_ok c_callback "$lzcc" -std=gnu23 -O2 c_callback_direct.c "$out/libhostcall.so" -Wl,-rpath,"$out" -o "$out/c_callback"
run_ok c_callback_run "$out/c_callback"
run_ok cpp_callback "$lzcc" -std=c++23 -O2 cpp_callback_direct.cpp "$out/libhostcall.so" -Wl,-rpath,"$out" -o "$out/cpp_callback"
run_ok cpp_callback_run "$out/cpp_callback"
run_ok qsort "$lzcc" -std=gnu23 -O2 qsort.c -o "$out/qsort"
run_ok qsort_run "$out/qsort"
printf '1 2 3 4\n' | cmp - "$out/qsort_run.log"
run_ok varargs "$lzcc" -std=c++23 -O2 varargs_vsnprintf.cpp -o "$out/varargs"
run_ok varargs_run "$out/varargs"
printf 'r=17 cb=42 ok 00000012\n' | cmp - "$out/varargs_run.log"

# --- Supported: lzcc C++ static base/derived dispatch across TUs (no virtual) ---
for level in -O0 -O3; do
    suffix=${level#-}
    run_ok "static_a_$suffix" "$lzcc" -std=c++23 "$level" -c static_a.cpp -o "$out/static_a_$suffix.o"
    run_ok "static_b_$suffix" "$lzcc" -std=c++23 "$level" -c static_b.cpp -o "$out/static_b_$suffix.o"
    run_ok "static_link_$suffix" "$lzcc" "$out/static_a_$suffix.o" "$out/static_b_$suffix.o" -o "$out/static_app_$suffix"
    run_ok "static_run_$suffix" "$out/static_app_$suffix"
done

# --- Supported: lzcc C++ exceptions across TUs for the same exception type ---
run_ok exc_same_impl "$lzcc" -std=c++23 -O0 -c exc_same_impl.cpp -o "$out/exc_same_impl.o"
run_ok exc_same_main "$lzcc" -std=c++23 -O0 -c exc_same_main.cpp -o "$out/exc_same_main.o"
run_ok exc_same_link "$lzcc" "$out/exc_same_impl.o" "$out/exc_same_main.o" -o "$out/exc_same"
run_ok exc_same_run "$out/exc_same"

# --- Known limitation: function addresses stored through lzcc data to host code (issue #24) ---
run_ok issue24_lib "$lzcc" -std=gnu23 -O2 -fPIC -shared issue24_lib.c -o "$out/libissue24.so"
run_ok issue24_host cc -O2 issue24_main.c "$out/libissue24.so" -Wl,-rpath,"$out" -Wl,-rpath-link,"$out/rt" -o "$out/issue24_app"
expect_known_failure issue24_dynamic "cb = 0x10" "$out/issue24_app"
run_ok issue24_static_lib "$lzcc" -std=gnu23 -O2 -fPIC -shared issue24_static_lib.c -o "$out/libissue24static.so"
run_ok issue24_static_host cc -O2 issue24_main.c "$out/libissue24static.so" -Wl,-rpath,"$out" -Wl,-rpath-link,"$out/rt" -o "$out/issue24_static_app"
expect_known_failure issue24_static "cb = 0x10" "$out/issue24_static_app"

# --- Known limitation: cross-TU virtual dispatch is rejected by default ---
expect_known_failure virtual_cross "virtual dispatch on non-local class" \
    "$lzcc" -std=c++23 -O0 -c virtual_cross.cpp -o "$out/virtual_cross.o"

# --- Known limitation: catching a derived exception as a base class across TUs ---
run_ok exc_base_impl "$lzcc" -std=c++23 -O0 -c exc_base_impl.cpp -o "$out/exc_base_impl.o"
run_ok exc_base_main "$lzcc" -std=c++23 -O0 -c exc_base_main.cpp -o "$out/exc_base_main.o"
run_ok exc_base_link "$lzcc" "$out/exc_base_impl.o" "$out/exc_base_main.o" -o "$out/exc_base"
expect_known_failure exception_base "" "$out/exc_base"

# --- Known limitation: host C++ ABI is not compatible with lzcc C++ symbols ---
run_ok cpp_lib "$lzcc" -std=c++23 -O0 -c cpp_lib.cpp -o "$out/cpp_lib.o"
run_ok cpp_host_main g++ -std=c++23 -O0 -c cpp_host_main.cpp -o "$out/cpp_host_main.o"
expect_known_failure host_cpp_abi "undefined reference" \
    "$lzcc" "$out/cpp_host_main.o" "$out/cpp_lib.o" -o "$out/host_cpp"

# --- Known limitation: C++ exceptions must not cross a host C callback frame ---
run_ok cpp_exc_callback "$lzcc" -std=c++23 -O0 -fexceptions cpp_callback_exception.cpp "$out/libhostcall.so" -Wl,-rpath,"$out" -o "$out/cpp_exc_callback"
if "$out/cpp_exc_callback" > "$out/cpp_exc_callback.log" 2>&1; then
    :
else
    :
fi
if grep -q '^caught' "$out/cpp_exc_callback.log"; then
    echo "compat: cross-C exception unexpectedly propagated to C++ handler; update docs/tests"
    cat "$out/cpp_exc_callback.log"
    exit 1
fi
echo "compat: known limitation confirmed: cross-C exception is not propagated"

echo "compat: passed"
