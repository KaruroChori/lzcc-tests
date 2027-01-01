#!/usr/bin/env bash
# Regression test: -c must emit an object when a struct initializer takes the
# address of a function declared only in another library.
# Usage: tests/native_object/issue72.sh <compiler>
set -euo pipefail
compiler=${1:?usage: tests/native_object/issue72.sh <compiler>}
case $compiler in /*) ;; *) compiler=$PWD/$compiler ;; esac
cd "$(dirname "$0")"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
export FTLC_NOCACHE=1
cat > "$out/ops.c" <<'EOF'
typedef struct C C;
int on_start(C *c, void *user);
struct ops { int (*start)(C *, void *); };
int make(C **out, const struct ops *o);
int go(C **out) { struct ops o = { .start = on_start }; return make(out, &o); }
EOF
cat > "$out/main.c" <<'EOF'
#include <stdio.h>
typedef struct C C;
struct ops { int (*start)(C *, void *); };
int on_start(C *c, void *user) { (void)c; return user ? 42 : 0; }
int make(C **out, const struct ops *o) { *out = 0; return o->start(0, (void *)1); }
int go(C **out);
int main(void) {
  C *c = 0;
  int r = go(&c);
  printf("%d\n", r);
  return r == 42 ? 0 : 1;
}
EOF
cc -O2 -c "$out/main.c" -o "$out/main.o"
"$compiler" --driver=ftlc -fPIC --runtime-object -o "$out/rt.o"
if ! "$compiler" --driver=cc -O2 -c "$out/ops.c" -o "$out/ops.o" 2> "$out/err"; then
    cat "$out/err" >&2
    exit 1
fi
if [ -s "$out/err" ]; then
    cat "$out/err" >&2
    exit 1
fi
cc -O2 "$out/main.o" "$out/ops.o" "$out/rt.o" -o "$out/ops"
timeout 10 "$out/ops" > "$out/out"
printf '42\n' | cmp - "$out/out"
echo "issue72: passed"
