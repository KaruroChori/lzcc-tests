#!/usr/bin/env bash
# Regression test: lzcc objects and runtime objects linked into a GCC/glibc program
# must share the host errno and environ.
# Usage: tests/native_object/issue70.sh <compiler>
set -euo pipefail
compiler=${1:?usage: tests/native_object/issue70.sh <compiler>}
case $compiler in /*) ;; *) compiler=$PWD/$compiler ;; esac
cd "$(dirname "$0")"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
export FTLC_NOCACHE=1
cat > "$out/lib.c" <<'EOF'
#include <errno.h>
#include <unistd.h>
#include <stdlib.h>
extern char **environ;
extern int real_open(const char *path);
extern int *__errno_location(void);
int lib_errno(void) { errno = 0; return real_open("/nonexistent") < 0 ? errno : 0; }
int lib_loc_set(void) { *__errno_location() = 7; return errno; }
int lib_loc_get(void) { return *__errno_location(); }
int lib_chdir(void) { return chdir("/nonexistent"); }
int lib_has_env(void) { return environ != 0 && getenv("PATH") != 0; }
EOF
cat > "$out/main.c" <<'EOF'
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <pthread.h>
int lib_errno(void), lib_chdir(void), lib_has_env(void), lib_loc_set(void), lib_loc_get(void);
int real_open(const char *path) { return open(path, O_RDONLY); }
static void *worker(void *arg) {
  (void)arg;
  errno = 0;
  int a = lib_errno();
  int b = lib_chdir();
  int seen = errno;
  return (void *)(long)(a == 2 && b == -1 && seen == 2);
}
int main(void) {
  int a = lib_errno();
  errno = 0;
  int b = lib_chdir();
  int c = errno;
  int e = lib_has_env();
  if (a != 2 || b != -1 || c != 2 || e != 1) {
    printf("bad main errno=%d chdir=%d seen=%d env=%d\n", a, b, c, e);
    return 1;
  }
  if (lib_loc_set() != 7 || errno != 7) return 3;
  errno = 9;
  if (lib_loc_get() != 9) return 4;
  pthread_t th;
  void *ok = 0;
  if (pthread_create(&th, 0, worker, 0) || pthread_join(th, &ok) || !ok) {
    printf("bad thread errno\n");
    return 2;
  }
  return 0;
}
EOF
"$compiler" --driver=ftlc -fPIC --runtime-object -o "$out/rt.o"
"$compiler" --driver=cc -O2 -c "$out/lib.c" -o "$out/lib.o"
cc -O2 -pthread "$out/main.c" "$out/lib.o" "$out/rt.o" -o "$out/mix"
timeout 10 "$out/mix"
echo "issue70: passed"
