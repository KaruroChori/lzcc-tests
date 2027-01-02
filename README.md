# lzcc tests

Regression and feature tests for the lzcc/FTLC compiler, split from the
compiler repository. The suite was imported from `fwsGonzo/ftlc` and is run
against the compiler under test.

## Running

Pass the compiler binary as the argument (an `ftlc` or `lzcc` build):

```sh
tests/run.sh /path/to/lzcc
tests/driver.sh /path/to/lzcc
tests/native_object/check.sh /path/to/lzcc
```

`tests/run.sh` covers the language, multi-file, issue-regression, and reject
cases at `-O0` and `-O3`. `tests/driver.sh` checks driver options, diagnostics,
and object/archive handling. `tests/native_object/check.sh` tests
`--native-object` interoperability; its `function_address.sh` regression can
also be run standalone against a compiler binary.

Additional suites:

- `tests/omp/check.sh <lzcc>` — OpenMP plugin include-only, multi-TU and CMake `FindOpenMP` checks.
- `tests/cuda/check.sh <cuda-compiler> [arch]` — GPU kernels, OpenMP plugin, and fork
  frontend/plugin features through the `x86_64-linux-gnu-cuda` target.
- `tests/daemon/check.sh <lzcc>` — runs repeated compilations through the
  compiler daemon at `--jobs 1` and `--jobs 4` and checks that daemon RSS stays
  bounded.
- `tests/jit/check.sh <lzcc> <lzcc-source-dir>` — builds `liblzcc.so` from the
  compiler source and runs an in-memory expression JIT using `emit_function`
  (x86-64 Linux).
- `tests/dlopen/` — shared-library loading cases (see its README).
- `tests/regressions/` — standalone compiler regressions (see its README;
  `check-extra.sh` is for Apple Silicon).
- `tests/live-c.sh`, `tests/live-game.sh` — run from this repository root;
  they use `tools/live/`.
- `tests/repl.py` — uses `tools/repl/`.
- `tests/emit-function.sh` — Apple Silicon `--emit-function` test.
- `tests/bootstrap.sh <ftlc-source-dir> <seed-ftlc>` — rebuild the compiler
  source checkout from a seed compiler before testing.

## Benchmarking

The benchmark and target-matrix harness lives in [`bench/`](bench/README.md). It records raw time/memory/correctness JSON traces for x86-64 Linux, arm64 Linux, and WebAssembly targets without storing baselines or regression thresholds in this repository.

```sh
python3 bench/run.py list
python3 bench/run.py run --compiler /path/to/lzcc --targets x64-linux --profile quick
```
