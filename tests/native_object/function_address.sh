#!/usr/bin/env bash
# Regression test: external/runtime function addresses in data initializers
# (e.g. SQLite's aSyscall table) must emit linkable undefined-function relocations.
# Usage: tests/native_object/function_address.sh <compiler>
set -euo pipefail
compiler=${1:?usage: tests/native_object/function_address.sh <compiler>}
case $compiler in /*) ;; *) compiler=$PWD/$compiler ;; esac
cd "$(dirname "$0")"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
export FTLC_NOCACHE=1

cc -O2 -shared -fPIC function_address_foreign.c -o "$out/libaddress.so"
mkdir "$out/runtime"
for level in -O0 -O3; do
    runtime="$out/runtime/runtime$level.o"
    obj="$out/function_address$level.o"
    app="$out/function_address$level"
    "$compiler" --runtime-object -o "$runtime"
    "$compiler" --native-object --external-runtime "$level" function_address.c -o "$obj"
    cc -no-pie -pthread "$obj" "$runtime" -L"$out" -laddress -Wl,-rpath,"$out" -lm -lpthread -ldl -o "$app"
    timeout 10 "$app"
done
echo "function address: passed"
