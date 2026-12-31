# Benchmark and target-test harness

This directory extends the correctness tests in `tests/` with a reproducible
compile/runtime benchmark suite. It records **raw JSON traces** for one or more
compiler instances; the repository intentionally stores no baselines and makes
no performance pass/fail decisions. Compare traces externally (for example with
a small script or `jq`) and use correctness statuses to catch broken builds.

The harness is Python 3 standard-library only and is intended to work on Linux
x86-64, Linux arm64, and hosts with a WebAssembly engine installed.

## Repeatable benchmark sessions

Before benchmarking on a Linux host, pin the CPU set and lock CPU frequency:

```sh
# Requires sudo. The password file defaults to /tmp/svpw (the xenos host
# stores its sudo password there); override with LZCC_BENCH_SUDO_FILE.
bench/tools/prepare-host.sh

# Pin the harness and all compiler/runtime children to a fixed CPU set, require
# the tuned frequency state, and use the low-overhead direct timing backend.
python3 bench/run.py run \
  --compiler ref=/path/to/old/lzcc \
  --compiler cand=/path/to/new/lzcc \
  --targets x64-linux --profile full \
  --pin-cpus 0-15 --require-tuning \
  --measurement direct \
  --repeat-compile 5 --repeat-run 5 \
  --output /tmp/lzcc-trace.json
```

`--pin-cpus` sets the harness affinity with `sched_setaffinity`; all children and
Wasm runtimes inherit it. `--require-tuning` refuses to start unless every CPU
uses the `performance` governor and Intel `no_turbo` is `1`. The trace records
the affinity, governors, turbo state, and measurement backend under `host` and
`environment`.

`--measurement direct` (the default) measures wall/CPU time by launching the
command directly without a per-sample systemd scope or `/proc` sampler; this is
the backend for latency comparisons. Use `--measurement cgroup` only when you
need cgroup v2 memory accounting or an enforced `--memory-cap`, and compare only
traces gathered with the same backend.

Wasm runners are fixed per target so results are comparable across sessions:
`wasm32-wasi` uses Bun (`~/.bun/bin/bun` or `bun` in `PATH`), and `wasm64-wasi`
uses Wasmtime (`~/.wasmtime/bin/wasmtime` or `wasmtime` in `PATH`) because Bun
1.4.4 does not support WebAssembly Memory64. Never mix runtimes within a
comparison; re-gather older traces with the same runner.

## Quick start

From the repository root:

```sh
python3 bench/run.py list
python3 bench/run.py runners
python3 bench/run.py fetch

# quick smoke run (one sample per case)
python3 bench/run.py run \
  --compiler lzcc=/path/to/lzcc \
  --targets x64-linux \
  --profile quick \
  --output /tmp/lzcc-trace.json

# full run, with a memory ceiling on cgroup v2 hosts
python3 bench/run.py run \
  --compiler ref=/path/to/old/lzcc \
  --compiler cand=/path/to/new/lzcc \
  --targets x64-linux \
  --profile full \
  --memory-cap 32G \
  --work-dir /path/on/disk/lzcc-bench-work
```

The compiler argument is repeatable: `LABEL=PATH` records both in one trace and
interleaves compile samples by label so machine drift affects them similarly.
Without a label the executable basename is used. The executable path is invoked
as given (symlinks are not resolved), so a symlink or copy named `ftlc`/`lzcc`
keeps the compiler's argv[0] personality.

Use a disk-backed `--work-dir` when measuring memory. On systems where `/tmp` is
tmpfs, compiler outputs placed there can be charged to the cgroup page cache and
inflate `memory.peak`.

## What is measured

For every case variant (`optimization` × `jobs`) and compiler label:

- **Compile:** command, environment, duration (wall clock), CPU time, peak RSS,
  exit status/signal/timeout, stdout/stderr size and SHA-256, artifact info.
- **Run:** only after compilation succeeds; runner command, wall/CPU time, peak
  RSS, exit status/signal/timeout, stdout/stderr hashes, expected exit/stdout
  match, and stderr/expected-output excerpts on failure.
- A case status is one of `ok`, `compile-failed`, `run-failed`, `skipped`,
  `compiled-no-runner`, `missing-corpus`, or a preparation error such as
  `generator-failed`.

Timing uses `time.monotonic_ns()`. Compilation sets `FTLC_NOCACHE=1`,
`LC_ALL=C`, `TZ=UTC`, and `SOURCE_DATE_EPOCH=0`. Thread count is passed through
`FTLC_JOBS` (`1` or the host CPU count for the `default` variant). Runtime cases
run the exact artifact produced by the compile phase.

### Peak memory backends

1. **cgroup v2 (`cgroup_v2`)** — preferred. On Linux the harness probes
   `systemd-run --user --scope`, runs each measured command in a dedicated
   transient scope, and reads `memory.peak` and `cpu.stat`. This accounts for
   compiler descendants and linkers. `--memory-cap` sets the scope's
   `MemoryMax`; OOM events are recorded in `memory_events`.
2. **process-tree fallback (`process_tree`)** — samples `/proc` for the command
   and its session/descendants and combines this with `wait4` `ru_maxrss`.
   `--memory-cap` is not enforceable in this mode.

Every sample records `measurement_method`; compare timings only between traces
using the same backend. The cgroup measurement includes the small Python
measurement helper itself (roughly 10 MB), which is negligible for compiler
workloads but visible for tiny runtime programs.

Timeouts kill the child process group. Sample wall time and resource data are
recorded even when a command fails or is killed.

## Targets and runners

`bench/targets.json` maps each output target to capabilities and auto-detected
runner candidates:

| Target | Compiler output | Runner detection |
| --- | --- | --- |
| `x64-linux` | ELF executable | native on x86-64 |
| `a64-linux` | ELF executable | native on arm64; otherwise `qemu-aarch64` if `/usr/aarch64-linux-gnu` exists |
| `wasm32-wasi` | `.wasm` | `wasmtime run -W all-proposals=y` |
| `wasm64-wasi` | `.wasm` | `wasmtime run -W all-proposals=y` |

A target compiler binary is target-specific. Build cross compilers from a source
checkout with a seed compiler:

```sh
python3 bench/tools/build_compilers.py \
  --source /path/to/lzcc \
  --seed /path/to/seed/ftlc \
  --out /path/to/compilers \
  --targets x64-linux,a64-linux,wasm32-wasi,wasm64-wasi
```

Add `--plugin-variant` to also build `ftlc-<target>-plugins` with the plugins
present in the checkout (including the `omp` pragma plugin). A plugin-enabled
binary can be symlinked or copied as `lzcc`; the harness probes compiler
`--plugins` output and records available plugins and `plugin:<name>`
capabilities in the trace.

Then run each target with its compiler, for example:

```sh
python3 bench/run.py run --targets a64-linux \
  --compiler /path/to/compilers/ftlc-a64-linux

python3 bench/run.py run --targets wasm32-wasi \
  --compiler /path/to/compilers/ftlc-wasm32-wasi

python3 bench/run.py run --targets wasm64-wasi \
  --compiler /path/to/compilers/ftlc-wasm64-wasi
```

Compilation always works without a runtime. If no runner is available, a
`compile_and_run` case gets status `compiled-no-runner` (compiled successfully,
runtime not verified); pass `--require-runner` to make that a failing run. This
is how arm64 compile measurements work before an arm64 runner is available.

Override a runner explicitly (`COMMAND` is shell-split and `{binary}` is
replaced with the artifact; in `targets.json`, `{program}` is resolved from
`PATH`):

```sh
python3 bench/run.py runners
python3 bench/run.py run --runner 'a64-linux=qemu-aarch64 -L /usr/aarch64-linux-gnu {binary}' ...
python3 bench/run.py run --runner 'wasm32-wasi=wasmtime run -W all-proposals=y {binary}' ...
python3 bench/run.py run --runner 'wasm32-wasi=none' ...
```

The same override can be set with `LZCC_BENCH_RUNNER_<TARGET>` (uppercase,
`-` replaced by `_`), for example `LZCC_BENCH_RUNNER_WASM32_WASI`.

## Cases

Each case lives in `bench/cases/<suite>/<name>/` and has a `case.json` manifest
plus sources or a generator. Cases declare applicable targets and required
capabilities; unsupported targets or missing capabilities are recorded as
`skipped` instead of failing.

`case.json` fields:

| Field | Meaning |
| --- | --- |
| `name` | Stable trace identifier (defaults to relative directory) |
| `kind` | `compile_and_run` (default) or `compile_only` |
| `corpus` | Optional pinned app name from `bench/corpus.json`; `{corpus}` expands to its root |
| `sources` | Source paths; `{case}`, `{corpus}`, `{gen}`, and shell globs are supported |
| `include_dirs` | Additional include directories with the same placeholders |
| `flags` | Extra compiler flags (standard, warnings, defines) |
| `targets` | Applicable target IDs (defaults to all four) |
| `requires` | Required target capabilities such as `threads`, `filesystem`, `simd128` |
| `requires_compiler` | Required compiler capabilities such as `plugin:omp`; unsupported compiler builds are skipped |
| `generate` | Optional `{script, args, timeout_s}` run before compiling; args support `{gen}`, `{case}`, `{corpus}` |
| `build` | Optional custom build workflow: `{script, args, artifact}` (used for multi-command linking tests) |
| `matrix` | `optimizations` and `jobs` (`1`, other integer, or `"default"`) |
| `timeouts` | `compile_s` and `run_s` |
| `repeat` | `compile`, `run`, `run_warmup` sample counts |
| `object` | If true, compile with `-c` and expect a `.o` artifact |
| `run` | `args`, `env`, `stdin`, `expected_exit`, `expected_stdout` / `expected_stdout_file`, or `expected_stdout_sha256` |

When `build` is present, the harness measures the build script as one compile
command. Its arguments and artifact path support placeholders `{compiler}`,
`{build}`, `{case}`, `{optimization}`, `{jobs}`, and `{target}`; `artifact` is
relative to `{build}` unless absolute. `run.env` supports `{build}`, `{case}`,
`{optimization}`, `{jobs}`, and `{target}` as well, which allows tests such as
`LD_LIBRARY_PATH={build}/lib:{build}/rt`.

`--profile quick` forces one compile sample, one run sample, and no warmups;
`--profile full` uses the manifest repeat counts. `--case PATTERN` filters by
name/substring/glob, `--suite synthetic|apps` filters by top-level case group.

Cases are:

- `synthetic/` — portable deterministic C/C++ compile and runtime workloads:
  smoke, templates, formatting, generated many-file and large-TU cases, an
  algorithm runtime kernel, C++26 reflection (`-freflection`), OpenMP pragma
  compatibility (plugin build), shared runtime/`libftlc.so` with rpath,
  `LD_LIBRARY_PATH` dynamic lookup, and statically archived `libftlc.a` linking.
  The shared-runtime, dynamic-path, and static-runtime cases are x86-64 Linux
  only because those object/runtime modes are currently x64 Linux-specific.
  The OpenMP plugin is a pragma-compatibility stub and remains serial.
- `apps/` — pinned real-source workloads from `bench/corpus.json`. Current
  entries are SQLite 3.46.0, Lua 5.4.7, zlib 1.3.1, and nlohmann/json 3.11.3.
  Downloads are checksum-verified and cached; `bench/run.py fetch` pre-populates
  the cache (default `$XDG_CACHE_HOME/lzcc-tests/corpus`). The SQLite case uses
  the official source checkout and prepares its ~8.7 MB amalgamation once with
  `configure`/`make`/`tclsh` before compiling. It is the large C-codebase test;
  the default `ftlc` layout succeeds, while experimental `lzcc` native-object
  mode may reject unsupported host function-address imports surfaced by
  SQLite.

Keep applications deterministic and portable: runtime cases must not depend on
timestamps, random seeds, locale, or host file paths. Cases needing threads,
processes, or filesystem access should declare those in `requires` so WASI
targets skip them cleanly.

## Adding cases

1. Add `bench/cases/<suite>/<name>/case.json` and its source/driver files.
2. Prefer `compile_and_run` with a fixed expected stdout/exit status so the
   runtime is verified before its timing is meaningful.
3. If the case needs an external project, add a pinned entry with a URL and
   SHA-256 (plus license/homepage) to `bench/corpus.json`; do not fetch moving
   branches.
4. Use a `build` script case when a workflow needs several compiler invocations
   (shared libraries, dlopen, archive/static runtime, external linker steps);
   pass the compiler through `--compiler {compiler}` so the harness preserves
   the invoked personality/symlink path.
5. Mark compiler-build-specific cases with `requires_compiler` (for example
   `plugin:omp`) rather than failing ordinary builds.
6. Use `--profile quick` locally while developing; use full repeats and the
   intended test machine for real traces.

See [`trace-schema.md`](trace-schema.md) for the emitted JSON structure.

## Dashboard

`bench/dashboard.html` is a dependency-free local comparison dashboard. Open it
directly in a browser and pick two trace files (A = baseline, B = candidate), or
generate a self-contained HTML report with the traces embedded:

```sh
python3 bench/dashboard.py \
  --trace-a /path/to/baseline.json \
  --trace-b /path/to/candidate.json \
  --output bench-results/dashboard.html \
  --open
```

The dashboard compares matching `case × target × optimization × jobs` records
selected per trace compiler label and shows:

- correctness status changes and regressions/fixes;
- median compile time, peak RSS, and runtime for A and B plus B/A ratios;
- configurable ratio warning thresholds and sortable/filterable rows;
- top compile-time, peak-memory, and runtime regressions;
- per-sample detail for either trace, including failures and captured stderr;
- filtered CSV export.

It is a viewer only: traces remain the source of truth and no baselines or
verdicts are stored in the repository.
