#!/usr/bin/env bash
# Usage: tests/daemon/check.sh <lzcc>
# Runs repeated compilations through the compiler daemon and checks that its
# resident memory stays bounded for both serial and parallel jobs.
set -u
[ $# -eq 1 ] || { echo "usage: tests/daemon/check.sh <lzcc>" >&2; exit 2; }
cc=$(realpath "$1") || exit 2
tmp=$(mktemp -d)
sock="/tmp/lzccd-test-$$.sock"
pid=
cleanup() {
    if [ -n "$pid" ]; then kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; fi
    rm -f "$sock"
    rm -rf "$tmp"
}
trap cleanup EXIT HUP INT TERM

export FTLC_NOCACHE=1
src="$tmp/leakprobe.cpp"
{
    echo '#include <type_traits>'
    echo '#include <string>'
    echo '#include <vector>'
    echo '#include <utility>'
    echo 'template<class T, class... A> constexpr bool C = std::is_constructible_v<T, A...>;'
    echo 'template<class T, class U> constexpr bool V = std::is_convertible_v<U, T>;'
    for i in $(seq 0 119); do
        echo "struct S$i { S$i(); S$i(int); S$i(long); S$i(const char*); S$i(const std::string&); S$i(int,int); S$i(double); };"
    done
    for i in $(seq 0 119); do
        echo "static_assert(C<S$i, int>);"
        echo "static_assert(C<S$i, const char*>);"
        echo "static_assert(!C<S$i, void*>);"
        echo "static_assert(!C<S$i, std::vector<int>>);"
        echo "static_assert(!V<S$i, void*>);"
    done
    echo 'int main() { S0 a(1, 2); return 0; }'
} > "$src"

rss_kb() {
    ps -o rss= -p "$pid" 2>/dev/null | tr -d '[:space:]'
}

run_case() {
    local jobs=$1
    local log="$tmp/daemon-$jobs.log"
    rm -f "$sock"
    "$cc" daemon --foreground --socket "$sock" --jobs "$jobs" > "$log" 2>&1 &
    pid=$!
    local ready=0
    for _ in $(seq 1 100); do
        if ! kill -0 "$pid" 2>/dev/null; then break; fi
        if [ -S "$sock" ]; then ready=1; break; fi
        sleep 0.05
    done
    if [ "$ready" -ne 1 ]; then
        echo "FAIL daemon jobs=$jobs: daemon did not start"
        sed 's/^/    /' "$log" | head -8
        pid=
        return 1
    fi
    local warm=20 total=80 limit=4096
    for i in $(seq 1 "$total"); do
        if ! (cd "$tmp" && "$cc" --socket "$sock" -O3 -std=c++23 -c "$src" -o "$tmp/out.o") > "$tmp/client.log" 2>&1; then
            echo "FAIL daemon jobs=$jobs: compile $i failed"
            sed 's/^/    /' "$tmp/client.log" | head -8
            kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; pid=
            return 1
        fi
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "FAIL daemon jobs=$jobs: daemon exited during compile $i"
            sed 's/^/    /' "$log" | head -8
            pid=
            return 1
        fi
        if [ "$i" -eq "$warm" ]; then
            after_warm=$(rss_kb)
        fi
    done
    local after_final
    after_final=$(rss_kb)
    if [ -z "$after_warm" ] || [ -z "$after_final" ]; then
        echo "FAIL daemon jobs=$jobs: could not read daemon RSS"
        kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; pid=
        return 1
    fi
    local growth=$((after_final - after_warm))
    kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; pid=
    if [ "$growth" -gt "$limit" ]; then
        echo "FAIL daemon jobs=$jobs: RSS grew ${growth} KB over $((total - warm)) compiles (limit ${limit} KB)"
        return 1
    fi
    echo "daemon jobs=$jobs: passed (RSS ${after_warm} KB -> ${after_final} KB)"
    return 0
}

run_multi_case() {
    local jobs=$1
    local log="$tmp/multi-$jobs.log"
    local m="$tmp/multi"
    rm -f "$sock"
    "$cc" daemon --foreground --socket "$sock" --jobs "$jobs" > "$log" 2>&1 &
    pid=$!
    local ready=0
    for _ in $(seq 1 100); do
        if ! kill -0 "$pid" 2>/dev/null; then break; fi
        if [ -S "$sock" ]; then ready=1; break; fi
        sleep 0.05
    done
    if [ "$ready" -ne 1 ]; then
        echo "FAIL daemon multi jobs=$jobs: daemon did not start"
        sed 's/^/    /' "$log" | head -8
        pid=
        return 1
    fi
    local warm=5 total=25 limit=4096
    local after_warm=
    for i in $(seq 1 "$total"); do
        if ! (cd "$m" && "$cc" --socket "$sock" -O0 "$m"/*.c -o "$m/out.o") > "$tmp/client.log" 2>&1; then
            echo "FAIL daemon multi jobs=$jobs: compile $i failed"
            sed 's/^/    /' "$tmp/client.log" | head -8
            kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; pid=
            return 1
        fi
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "FAIL daemon multi jobs=$jobs: daemon exited during compile $i"
            sed 's/^/    /' "$log" | head -8
            pid=
            return 1
        fi
        if [ "$i" -eq "$warm" ]; then
            after_warm=$(rss_kb)
        fi
    done
    local after_final
    after_final=$(rss_kb)
    if [ -z "$after_warm" ] || [ -z "$after_final" ]; then
        echo "FAIL daemon multi jobs=$jobs: could not read daemon RSS"
        kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; pid=
        return 1
    fi
    local growth=$((after_final - after_warm))
    kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; pid=
    if [ "$growth" -gt "$limit" ]; then
        echo "FAIL daemon multi jobs=$jobs: RSS grew ${growth} KB over $((total - warm)) compiles (limit ${limit} KB)"
        return 1
    fi
    echo "daemon multi jobs=$jobs: passed (RSS ${after_warm} KB -> ${after_final} KB)"
    return 0
}

m="$tmp/multi"
mkdir -p "$m"
for i in $(seq 0 15); do
    {
        echo "static int helper(int x) { return x + 1; }"
        for j in $(seq 0 119); do
            echo "static int s${i}_${j}(int x) { return helper(x) + $i * $j; }"
        done
        echo "int f${i}_0(int x) { int r = 0;"
        for j in $(seq 0 119); do
            echo "    r += s${i}_${j}(x);"
        done
        echo "    return r; }"
    } > "$m/f$i.c"
done
{
    for i in $(seq 0 15); do
        echo "int f${i}_0(int);"
    done
    printf 'int main(void) { return '
    for i in $(seq 0 15); do
        [ "$i" -gt 0 ] && printf ' + '
        printf 'f%s_0(%s)' "$i" "$i"
    done
    printf '; }\n'
} > "$m/main.c"

fail=0
for jobs in 1 4; do
    after_warm=
    run_case "$jobs" || fail=1
done
for jobs in 2 4; do
    run_multi_case "$jobs" || fail=1
done
if [ "$fail" -ne 0 ]; then
    echo "daemon: failed"
    exit 1
fi
echo "daemon: passed"
