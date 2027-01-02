#!/usr/bin/env bash
# Multi-translation-unit C++ object interop via the lzcc driver.
# Usage: tests/cpp_object/check.sh [compiler]   (default: build/stage1)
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

for level in -O0 -O3; do
    "$lzcc" -std=c++23 --allow-cross-tu-virtual "$level" -c one.cpp -o "$out/one.o"
    "$lzcc" -std=c++23 --allow-cross-tu-virtual "$level" -c two.cpp -o "$out/two.o"
    "$lzcc" "$out/one.o" "$out/two.o" -o "$out/app"
    "$out/app" > "$out/out"
    printf 'init\nr=304 sum=75 counter=0 fp=32\nfini\n' | cmp - "$out/out"
done

"$lzcc" -std=c++23 -O2 stdout_flush.cpp -o "$out/stdout_flush"
"$out/stdout_flush" > "$out/stdout_flush.out"
printf 'newline\nchar\nprintf\n' | cmp - "$out/stdout_flush.out"

"$lzcc" -std=c++23 -O2 -fPIC -shared plugin.cpp -o "$out/libplug.so"
"$lzcc" -std=c++23 -O2 -c plugin_user.cpp -o "$out/plugin_user.o"
"$lzcc" "$out/plugin_user.o" -L"$out" -lplug -Wl,-rpath,'$ORIGIN' -o "$out/plugin_app"
"$out/plugin_app" > "$out/plugin.out"
printf 'plugin init\nr=42 s=hi lu\nplugin fini\n' | cmp - "$out/plugin.out"

for level in -O0 -O3; do
    "$lzcc" -std=c++23 "$level" -c exc_impl.cpp -o "$out/exc_impl.o"
    "$lzcc" -std=c++23 "$level" -c exc_main.cpp -o "$out/exc_main.o"
    "$lzcc" "$out/exc_impl.o" "$out/exc_main.o" -o "$out/exc_app"
    "$out/exc_app"
done

cc -O2 -shared -fPIC callback_foreign.c -o "$out/libcallback.so"
"$lzcc" -std=c++23 -O2 -c callback.cpp -o "$out/callback.o"
"$lzcc" "$out/callback.o" -L"$out" -lcallback -Wl,-rpath,'$ORIGIN' -o "$out/callback_app"
"$out/callback_app"
echo "cpp object: passed"
