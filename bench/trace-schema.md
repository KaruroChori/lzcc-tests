# Benchmark trace schema

Schema identifier: `lzcc-tests-bench-trace/1`.

The harness writes one JSON document per run. It contains no baseline or
pass/fail performance verdict; compare traces externally.

## Top-level object

- `schema` — `lzcc-tests-bench-trace/1`
- `harness` — `{version, repo_root, git: {commit, dirty}}`
- `run_id` — UTC timestamp plus short random suffix
- `started_at`, `finished_at` — UTC ISO-8601 timestamps
- `host` — `{platform, system, release, machine, arch, processor, cpu_count,
  mem_total_bytes, loadavg, python, work_dir, work_dir_fs}`
  - `loadavg` is the three load averages at harness start; useful for judging
    whether a trace was taken on a quiet machine.
- `environment` — profile, selected targets, `require_runner`, measurement
  probe, compile/run environment, filters, work directory and corpus cache.
- `compilers` — map `label -> {label, path, resolved_path, sha256, version,
  version_full, personality, plugins, capabilities}`. `personality` is inferred
  from the invoked executable basename (`lzcc*` or ftlc, otherwise `unknown`);
  `plugins` is probed through `--plugins`, and `capabilities` contains entries
  such as `plugin:omp`.
- `targets` — map selected target ID to `{arch, os, output, capabilities,
  runner: {name, available, command, source, reason}}`.
- `measurement` — selected backend (`cgroup_v2` or `process_tree`), optional
  memory cap, and whether that cap was enforced.
- `prepared_cases` — per-manifest preparation details: manifest path/hash,
  corpus metadata, `{corpus_error}` if fetch failed, generator command and
  output directory, resolved case configuration including `requires_compiler`,
  custom `build` workflow and `run_env`.
- `records` — flat list of case-variant × compiler results (the main data).
- `summary` — status counts, failure summaries, and `compiled_no_runner` list.

## Record

Each entry in `records` has:

- `case`, `suite`, `description`
- `target` — output target ID
- `variant` — `{optimization, jobs}`; `jobs` is an integer or `"default"`
- `compiler` — compiler label matching `compilers`
- `manifest`, `manifest_sha256`
- `status` — `ok`, `compile-failed`, `run-failed`, `skipped`,
  `compiled-no-runner`, `missing-corpus`, `generator-failed`,
  `invalid-manifest`
- `skip_reason` — present for skipped records
- `error` — present for preparation failures
- `compile` — null or `{command_template, env, status, samples, artifact}`
- `run` — null or runtime metadata plus samples
  - `runner`, `runner_source`, `runner_available`, `runner_reason`
  - `command_template`, `cwd`, `env`, `stdin`, `args`
  - `expected_exit`, `expected_stdout_sha256`
  - `status` — `ok`, `failed`, or `missing-runner`
  - `samples` — measured run samples

### Sample object

Every compile or runtime sample records:

- `iteration`, `sequence` — per-label sample index and global execution order;
  global sequence exposes interleaving across compiler labels.
- `command`, `cwd`
- `measurement_method` — `cgroup_v2`, `process_tree`, or `unavailable`
- `requested_method`, `memory_cap_bytes`, `memory_cap_enforced`
- `timed_out`, `exit_code`, `signal`, `error`
- `wall_ns`
- `cpu_usage_ns`, `cpu_user_ns`, `cpu_system_ns`
  - From cgroup `cpu.stat` deltas in cgroup mode; from `wait4` rusage in
    process-tree mode.
- `max_rss_bytes` — selected peak RSS for the sample
- `rusage_max_rss_bytes`, `tree_rss_peak_bytes`, `tree_rss_samples`
- cgroup fields when applicable:
  - `cgroup_path`
  - `memory_peak_bytes`, `memory_current_bytes`, `pids_peak`
  - `memory_events` — includes `oom`, `oom_kill`, `max`
  - `memory_stat_end` — selected end-of-run counters (`anon`, `file`, `shmem`,
    `kernel`, `sock`, `page_tables`)
- stdout/stderr: `*_bytes`, `*_sha256`, and truncated `*_excerpt` for debugging
- Compile samples additionally have `compile_success` and `artifacts` entries
  (`path`, `exists`, `bytes`, `sha256` when present).
- Run samples additionally have `exit_matches`, `stdout_matches`,
  `run_success`, and (on mismatch) `expected_stdout_excerpt`.

## Comparison guidance

- Compare only samples with the same `measurement_method`.
- Prefer ratios between compiler labels recorded in the same run/host, or
  nearby runs with quiet `loadavg`, same target, same `variant`, and same case.
- Raw samples are intentionally preserved; the harness does not collapse them
  into medians or regression verdicts.
- Runtime metrics are only meaningful when the record's correctness gate
  (`compile.status == "ok"` and `run.status == "ok"`) passed.
- A `compiled-no-runner` record still carries valid compile metrics, but no
  runtime verification; use `--require-runner` where runtime coverage is
  mandatory.
