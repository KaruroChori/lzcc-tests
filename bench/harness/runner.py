"""Benchmark execution engine."""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import cases as case_mod
from . import corpus as corpus_mod
from . import metrics as metrics_mod
from . import report
from . import targets as targets_mod
from . import util


TRACE_SCHEMA = "lzcc-tests-bench-trace/1"
HARNESS_VERSION = "1"


@dataclass
class Compiler:
    label: str
    path: Path
    sha256: str
    version: str
    version_full: str
    personality: str
    plugins: list[str]

    def to_json(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "path": str(self.path),
            "resolved_path": str(self.path.resolve()),
            "sha256": self.sha256,
            "version": self.version,
            "version_full": self.version_full,
            "personality": self.personality,
            "plugins": self.plugins,
            "capabilities": [f"plugin:{name}" for name in self.plugins],
        }

    def supports(self, requirement: str) -> bool:
        if requirement.startswith("plugin:"):
            return requirement.split(":", 1)[1] in self.plugins
        return False


def parse_compiler_specs(specs: list[str]) -> list[Compiler]:
    parsed: list[tuple[str, Path]] = []
    used_labels: set[str] = set()
    for index, spec in enumerate(specs):
        if "=" in spec:
            label, raw_path = spec.split("=", 1)
            label = label.strip()
        else:
            raw_path = spec
            label = Path(spec).name or f"compiler{index}"
            if label in used_labels:
                label = f"{label}-{index}"
        if not label:
            raise ValueError(f"empty compiler label in {spec!r}")
        if label in used_labels:
            raise ValueError(f"duplicate compiler label {label!r}")
        path = Path(raw_path).expanduser()
        if not path.is_absolute():
            path = path.absolute()
        if not path.is_file():
            raise FileNotFoundError(f"compiler not found: {path}")
        if not os.access(path, os.X_OK):
            raise PermissionError(f"compiler is not executable: {path}")
        parsed.append((label, path))
        used_labels.add(label)

    result: list[Compiler] = []
    for label, path in parsed:
        version_run = util.run_capture([str(path), "--version"], timeout=15.0)
        version_text = (version_run.get("stdout") or version_run.get("stderr") or "").strip()
        version = version_text.splitlines()[0] if version_text else "<no version output>"
        personality = "lzcc" if path.name.startswith("lzcc") else "ftlc" if "ftlc" in path.name else "unknown"
        plugins_run = util.run_capture([str(path), "--plugins"], timeout=15.0)
        plugins: list[str] = []
        for line in (plugins_run.get("stdout") or "").splitlines():
            token = line.strip().split(None, 1)
            if token and token[0] not in {"ftlc", "lzcc"}:
                plugins.append(token[0])
        result.append(
            Compiler(
                label=label,
                path=path,
                sha256=util.sha256_file(path),
                version=version,
                version_full=version_text[:4096],
                personality=personality,
                plugins=plugins,
            )
        )
    return result


def _safe_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in value)


def _available_cpus() -> int:
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def _compile_env(jobs: int | str = 1) -> dict[str, str]:
    env = {
        "LC_ALL": "C",
        "LANG": "C",
        "TZ": "UTC",
        "SOURCE_DATE_EPOCH": "0",
        "FTLC_NOCACHE": "1",
    }
    if isinstance(jobs, int):
        env["FTLC_JOBS"] = str(jobs)
    else:
        env["FTLC_JOBS"] = str(_available_cpus())
    return env


def _run_env() -> dict[str, str]:
    return {"LC_ALL": "C", "LANG": "C", "TZ": "UTC", "SOURCE_DATE_EPOCH": "0"}


def _prepare_case(
    manifest_path: Path,
    *,
    cases_root: Path,
    cache_dir: Path,
    work_root: Path,
    fetch: bool,
) -> tuple[case_mod.Case | None, dict[str, Any], str | None]:
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    case_dir = manifest_path.parent
    rel = case_dir.relative_to(cases_root).as_posix()
    info: dict[str, Any] = {
        "manifest": str(manifest_path),
        "manifest_sha256": util.sha256_file(manifest_path),
        "directory": rel,
    }

    corpus_root: Path | None = None
    corpus_name = raw.get("corpus")
    if corpus_name:
        try:
            app = corpus_mod.ensure_app(
                corpus_name,
                manifest_path=cases_root.parent / "corpus.json",
                cache_dir=cache_dir,
                fetch=fetch,
            )
            corpus_root = app.root
            info["corpus"] = {
                "name": app.name,
                "version": app.version,
                "root": str(app.root),
                "license": app.spec.get("license"),
                "homepage": app.spec.get("homepage"),
            }
        except Exception as exc:
            info["corpus_error"] = str(exc)
            return None, info, f"missing-corpus: {exc}"

    gen_dir: Path | None = None
    generate = raw.get("generate")
    if generate:
        gen_dir = work_root / "generated" / _safe_name(rel)
        if gen_dir.exists():
            shutil.rmtree(gen_dir)
        gen_dir.mkdir(parents=True, exist_ok=True)
        script = Path(
            str(generate["script"])
            .replace("{case}", str(case_dir))
            .replace("{corpus}", str(corpus_root) if corpus_root else "")
        )
        if not script.is_absolute():
            script = case_dir / script
        script = script.resolve()
        gen_args = [
            str(arg)
            .replace("{gen}", str(gen_dir))
            .replace("{case}", str(case_dir))
            .replace("{corpus}", str(corpus_root) if corpus_root else "")
            for arg in generate.get("args", [])
        ]
        if script.suffix == ".py":
            command = [sys.executable, str(script), *gen_args]
        else:
            command = [str(script), *gen_args]
        proc = util.run_capture(command, cwd=case_dir, timeout=float(generate.get("timeout_s", 120.0)))
        info["generator"] = {
            "command": command,
            "returncode": proc["returncode"],
            "timed_out": proc["timed_out"],
            "stdout": util.truncate_text(proc["stdout"], 2000) if proc["returncode"] != 0 else "",
            "stderr": util.truncate_text(proc["stderr"], 2000) if proc["returncode"] != 0 else "",
            "output_dir": str(gen_dir),
        }
        if proc["timed_out"] or proc["returncode"] != 0:
            return None, info, f"generator-failed: {util.truncate_text(proc['stderr'], 500)}"

    try:
        case = case_mod.load_case(
            manifest_path,
            root=cases_root,
            corpus_root=corpus_root,
            gen_dir=gen_dir,
        )
    except Exception as exc:
        return None, info, f"invalid-manifest: {exc}"
    info["case"] = {
        "name": case.name,
        "description": case.description,
        "kind": case.kind,
        "targets": case.targets,
        "requires": case.requires,
        "requires_compiler": case.requires_compiler,
        "sources": case.sources,
        "include_dirs": case.include_dirs,
        "flags": case.flags,
        "optimizations": case.optimizations,
        "jobs": case.jobs,
        "object": case.object_mode,
        "compile_repeat": case.compile_repeat,
        "run_repeat": case.run_repeat,
        "run_warmup": case.run_warmup,
        "build": case.build,
        "run_env": case.run_env,
    }
    return case, info, None


def _apply_placeholders(
    value: str,
    *,
    compiler: Compiler | None = None,
    case: case_mod.Case | None = None,
    build_dir: Path | None = None,
    optimization: str | None = None,
    jobs: int | str | None = None,
    target_id: str | None = None,
) -> str:
    replacements: dict[str, str] = {}
    if compiler is not None:
        replacements["{compiler}"] = str(compiler.path)
    if case is not None:
        replacements["{case}"] = str(case.case_dir)
    if build_dir is not None:
        replacements["{build}"] = str(build_dir)
    if optimization is not None:
        replacements["{optimization}"] = optimization
    if jobs is not None:
        replacements["{jobs}"] = str(jobs if isinstance(jobs, int) else _available_cpus())
    if target_id is not None:
        replacements["{target}"] = target_id
    result = value
    for source, target in replacements.items():
        result = result.replace(source, target)
    return result


def _build_compile_command(
    compiler: Compiler,
    case: case_mod.Case,
    *,
    optimization: str,
    jobs: int | str,
    artifact: Path,
) -> list[str]:
    command = [str(compiler.path), optimization]
    command += case.flags
    for include_dir in case.include_dirs:
        command += ["-I", include_dir]
    if case.object_mode:
        command.append("-c")
    command += case.sources
    command += ["-o", str(artifact)]
    return command


def _build_script_paths(
    compiler: Compiler,
    case: case_mod.Case,
    *,
    build_dir: Path,
    optimization: str,
    jobs: int | str,
    target_id: str,
) -> tuple[list[str], Path]:
    assert case.build is not None
    raw_artifact = str(case.build.get("artifact", "program"))
    artifact_text = _apply_placeholders(
        raw_artifact,
        compiler=compiler,
        case=case,
        build_dir=build_dir,
        optimization=optimization,
        jobs=jobs,
        target_id=target_id,
    )
    artifact = Path(artifact_text)
    if not artifact.is_absolute():
        artifact = build_dir / artifact
    raw_script = str(case.build.get("script", "build.py"))
    script_text = _apply_placeholders(
        raw_script,
        compiler=compiler,
        case=case,
        build_dir=build_dir,
        optimization=optimization,
        jobs=jobs,
        target_id=target_id,
    )
    script = Path(script_text)
    if not script.is_absolute():
        script = case.case_dir / script
    script = script.resolve()
    args = [
        _apply_placeholders(
            str(arg),
            compiler=compiler,
            case=case,
            build_dir=build_dir,
            optimization=optimization,
            jobs=jobs,
            target_id=target_id,
        )
        for arg in case.build.get("args", [])
    ]
    if script.suffix == ".py":
        command = [sys.executable, str(script), *args]
    else:
        command = [str(script), *args]
    return command, artifact


def _measure_sample(
    backend: metrics_mod.MeasurementBackend,
    *,
    command: list[str],
    cwd: Path,
    timeout: float,
    stdout_path: Path,
    stderr_path: Path,
    stdin_path: Path | None,
    env: dict[str, str],
    sample_index: int,
    sequence: int,
    artifact_paths: list[Path] | None = None,
    affinity: str | None = None,
) -> dict[str, Any]:
    measured = backend.run(
        command,
        cwd=cwd,
        timeout=timeout,
        stdout_path=stdout_path,
        stderr_path=stderr_path,
        stdin_path=stdin_path,
        env=env,
        affinity=affinity,
    )
    sample: dict[str, Any] = {
        "iteration": sample_index,
        "sequence": sequence,
        **measured,
        "command": command,
    }
    for stream in ("stdout", "stderr"):
        path = stdout_path if stream == "stdout" else stderr_path
        info = util.file_info(path)
        sample[f"{stream}_bytes"] = info.get("bytes", 0)
        sample[f"{stream}_sha256"] = info.get("sha256")
        if stream == "stderr":
            try:
                data = path.read_bytes()
                sample["stderr_excerpt"] = util.excerpt(data, 1200) if data else ""
            except OSError:
                sample["stderr_excerpt"] = ""
        else:
            try:
                data = path.read_bytes()
                if len(data) <= 4096:
                    sample["stdout_excerpt"] = data.decode("utf-8", "replace")
            except OSError:
                pass
    if artifact_paths:
        sample["artifacts"] = [
            {"path": str(path), **util.file_info(path)} for path in artifact_paths
        ]
    return sample


def _record_status(
    record: dict[str, Any],
    *,
    kind: str,
    runner_available: bool,
    missing_caps: list[str],
    target_id: str,
) -> str:
    if record.get("skip_reason"):
        return "skipped"
    compile_info = record.get("compile")
    if not compile_info or compile_info.get("status") != "ok":
        return "compile-failed"
    if kind == "compile_only":
        return "ok"
    if missing_caps:
        return "skipped"
    if not runner_available:
        return "compiled-no-runner"
    run_info = record.get("run")
    if not run_info or run_info.get("status") != "ok":
        return "run-failed"
    return "ok"


def run_benchmarks(args: argparse.Namespace) -> int:
    root = Path(__file__).resolve().parents[2]
    bench_root = root / "bench"
    cases_root = bench_root / "cases"
    targets_path = bench_root / "targets.json"
    corpus_manifest = bench_root / "corpus.json"

    compilers = parse_compiler_specs(args.compiler)
    if not compilers:
        raise ValueError("at least one --compiler is required")

    target_overrides: dict[str, str] = {}
    for item in args.runner or []:
        if "=" not in item:
            raise ValueError(f"--runner must be TARGET=COMMAND, got {item!r}")
        target_id, spec = item.split("=", 1)
        target_overrides[target_id] = spec

    targets = targets_mod.load_targets(targets_path, overrides=target_overrides)
    selected_target_ids = list(args.targets) if args.targets else ["x64-linux"]
    if "all" in selected_target_ids:
        selected_target_ids = list(targets.keys())
    unknown_targets = [t for t in selected_target_ids if t not in targets]
    if unknown_targets:
        raise ValueError(f"unknown target(s): {unknown_targets}; available: {list(targets.keys())}")

    pin_spec = getattr(args, "pin_cpus", None)
    if pin_spec:
        if not hasattr(os, "sched_setaffinity"):
            raise ValueError("--pin-cpus is not supported on this platform")
        cpus = util.parse_cpu_list(pin_spec)
        try:
            os.sched_setaffinity(0, cpus)
        except OSError as exc:
            raise ValueError(f"cannot pin benchmark to CPUs {pin_spec}: {exc}") from exc

    measurement_mode = getattr(args, "measurement", "direct")
    if getattr(args, "no_cgroup", False):
        measurement_mode = "direct"
    tuning = util.cpu_tuning_info()
    if getattr(args, "require_tuning", False):
        problems = []
        governors = tuning.get("scaling_governors") or []
        if not governors or any(g != "performance" for g in governors):
            problems.append(f"scaling governors are {governors or 'unavailable'}, expected ['performance']")
        no_turbo = tuning.get("no_turbo")
        if no_turbo is not None and no_turbo != "1":
            problems.append(f"intel_pstate/no_turbo is {no_turbo!r}, expected '1'")
        if problems:
            raise ValueError("host is not benchmark-tuned: " + "; ".join(problems) +
                             "; run bench/tools/prepare-host.sh first")

    started_at = util.utc_now()
    run_id = f"{util.utc_now().replace(':', '').replace('-', '')}-{uuid.uuid4().hex[:8]}"

    if args.work_dir:
        work_root = Path(args.work_dir).expanduser().resolve()
        if work_root.exists():
            # Use a run-specific subdirectory rather than deleting a user directory.
            work_root = work_root / run_id
        work_root.mkdir(parents=True, exist_ok=True)
        auto_work = False
    else:
        parent = Path(os.environ.get("LZCC_BENCH_WORKDIR", ".")).expanduser().resolve()
        parent.mkdir(parents=True, exist_ok=True)
        work_root = Path(tempfile.mkdtemp(prefix=".lzcc-bench-", dir=str(parent)))
        auto_work = True

    cache_dir = Path(args.cache_dir).expanduser().resolve() if args.cache_dir else Path(
        os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))
    ) / "lzcc-tests" / "corpus"

    backend = metrics_mod.MeasurementBackend(
        work_root / "measure",
        prefer_cgroup=measurement_mode == "cgroup",
        memory_cap_bytes=util.parse_bytes(args.memory_cap),
    )

    trace: dict[str, Any] = {
        "schema": TRACE_SCHEMA,
        "harness": {
            "version": HARNESS_VERSION,
            "repo_root": str(root),
            "git": _git_identity(root),
        },
        "run_id": run_id,
        "started_at": started_at,
        "finished_at": None,
        "host": util.host_info(work_root),
        "environment": {
            "profile": args.profile,
            "targets": selected_target_ids,
            "require_runner": bool(args.require_runner),
            "pin_cpus": pin_spec,
            "effective_cpus": (sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None),
            "require_tuning": bool(getattr(args, "require_tuning", False)),
            "measurement_mode": measurement_mode,
            "measurement_probe": backend.probe_detail,
            "compile_env": _compile_env("default"),
            "run_env": _run_env(),
            "case_filters": args.case or [],
            "suite_filters": args.suite or [],
            "repeat_compile_override": getattr(args, "repeat_compile", None),
            "repeat_run_override": getattr(args, "repeat_run", None),
            "work_dir": str(work_root),
            "cache_dir": str(cache_dir),
        },
        "compilers": {compiler.label: compiler.to_json() for compiler in compilers},
        "targets": {
            target_id: {
                "arch": targets[target_id].arch,
                "os": targets[target_id].os,
                "output": targets[target_id].output,
                "capabilities": targets[target_id].capabilities,
                "runner": {
                    "name": targets[target_id].runner.name,
                    "available": targets[target_id].runner.available,
                    "command": targets[target_id].runner.command,
                    "source": targets[target_id].runner.source,
                    "reason": targets[target_id].runner.reason,
                },
            }
            for target_id in selected_target_ids
        },
        "measurement": {
            "backend": backend.method,
            "memory_cap_bytes": util.parse_bytes(args.memory_cap),
            "memory_cap_enforced": bool(backend.method == "cgroup_v2" and args.memory_cap),
        },
        "prepared_cases": [],
        "records": [],
        "summary": {},
    }

    manifests = case_mod.discover_case_manifests(cases_root)
    prepared: list[tuple[case_mod.Case, dict[str, Any]]] = []
    seq = 0

    def next_sequence() -> int:
        nonlocal seq
        seq += 1
        return seq

    try:
        for manifest in manifests:
            rel_dir = manifest.parent.relative_to(cases_root).as_posix()
            default_name = rel_dir
            raw = json.loads(manifest.read_text(encoding="utf-8"))
            name = raw.get("name", default_name)
            suite = rel_dir.split("/", 1)[0]
            if args.suite and suite not in args.suite:
                continue
            if args.case and not any(fnmatch.fnmatch(name, pattern) or pattern in name for pattern in args.case):
                continue
            case, info, error = _prepare_case(
                manifest,
                cases_root=cases_root,
                cache_dir=cache_dir,
                work_root=work_root,
                fetch=not args.offline,
            )
            trace["prepared_cases"].append(info)
            if error:
                target_id = selected_target_ids[0]
                for compiler in compilers:
                    record = {
                        "case": name,
                        "suite": suite,
                        "description": raw.get("description", ""),
                        "target": target_id,
                        "variant": {"optimization": None, "jobs": None},
                        "compiler": compiler.label,
                        "manifest": str(manifest),
                        "manifest_sha256": util.sha256_file(manifest),
                        "status": "missing-corpus" if error.startswith("missing-corpus") else error.split(":", 1)[0],
                        "error": error,
                        "compile": None,
                        "run": None,
                    }
                    trace["records"].append(record)
                print(f"[bench] {name}: {error}", file=sys.stderr)
                continue
            assert case is not None
            if args.profile == "quick":
                case.compile_repeat = 1
                case.run_repeat = 1
                case.run_warmup = 0
            repeat_compile = getattr(args, "repeat_compile", None)
            repeat_run = getattr(args, "repeat_run", None)
            if repeat_compile is not None:
                if repeat_compile < 1:
                    raise ValueError("--repeat-compile must be positive")
                case.compile_repeat = repeat_compile
            if repeat_run is not None:
                if repeat_run < 1:
                    raise ValueError("--repeat-run must be positive")
                case.run_repeat = repeat_run
            prepared.append((case, info))

        for case, info in prepared:
            suite = case.name.split("/", 1)[0]
            applicable_targets = [t for t in selected_target_ids if t in case.targets]
            unsupported_targets = [t for t in selected_target_ids if t not in case.targets]
            for target_id in unsupported_targets:
                for opt in case.optimizations:
                    for jobs in case.jobs:
                        for compiler in compilers:
                            trace["records"].append(
                                {
                                    "case": case.name,
                                    "suite": suite,
                                    "description": case.description,
                                    "target": target_id,
                                    "variant": {
                                        "optimization": opt,
                                        "jobs": jobs,
                                    },
                                    "compiler": compiler.label,
                                    "manifest": str(case.manifest_path),
                                    "manifest_sha256": case.manifest_sha256,
                                    "status": "skipped",
                                    "skip_reason": "target not listed in case manifest",
                                    "compile": None,
                                    "run": None,
                                }
                            )
            for target_id in applicable_targets:
                target = targets[target_id]
                missing_caps = targets_mod.missing_capabilities(target, case.requires)
                runner = target.runner
                if missing_caps:
                    for opt in case.optimizations:
                        for jobs in case.jobs:
                            for compiler in compilers:
                                trace["records"].append(
                                    {
                                        "case": case.name,
                                        "suite": suite,
                                        "description": case.description,
                                        "target": target_id,
                                        "variant": {"optimization": opt, "jobs": jobs},
                                        "compiler": compiler.label,
                                        "manifest": str(case.manifest_path),
                                        "manifest_sha256": case.manifest_sha256,
                                        "status": "skipped",
                                        "skip_reason": f"target lacks required capabilities: {', '.join(missing_caps)}",
                                        "compile": None,
                                        "run": None,
                                    }
                                )
                    continue

                for opt in case.optimizations:
                    for jobs in case.jobs:
                        records_by_label: dict[str, dict[str, Any]] = {}
                        eligible_compilers: list[Compiler] = []
                        variant = {"optimization": opt, "jobs": jobs}
                        variant_dir = work_root / "records" / _safe_name(case.name) / _safe_name(
                            f"{target_id}-{opt}-{jobs}"
                        )
                        for compiler in compilers:
                            missing_compiler = [
                                req for req in case.requires_compiler if not compiler.supports(req)
                            ]
                            if missing_compiler:
                                skipped_record = {
                                    "case": case.name,
                                    "suite": suite,
                                    "description": case.description,
                                    "target": target_id,
                                    "variant": variant,
                                    "compiler": compiler.label,
                                    "manifest": str(case.manifest_path),
                                    "manifest_sha256": case.manifest_sha256,
                                    "status": "skipped",
                                    "skip_reason": (
                                        "compiler lacks required capabilities: "
                                        + ", ".join(missing_compiler)
                                    ),
                                    "compile": None,
                                    "run": None,
                                }
                                trace["records"].append(skipped_record)
                                print(
                                    f"[bench] {case.name} {target_id} {opt} j={jobs} "
                                    f"{compiler.label}: skipped",
                                    file=sys.stderr,
                                )
                                continue
                            eligible_compilers.append(compiler)
                            compiler_dir = variant_dir / _safe_name(compiler.label)
                            compiler_dir.mkdir(parents=True, exist_ok=True)
                            if case.build:
                                command, artifact = _build_script_paths(
                                    compiler,
                                    case,
                                    build_dir=compiler_dir,
                                    optimization=opt,
                                    jobs=jobs,
                                    target_id=target_id,
                                )
                            else:
                                artifact = compiler_dir / (
                                    "program.o" if case.object_mode else
                                    f"program{target.artifact_suffix}"
                                )
                                command = _build_compile_command(
                                    compiler,
                                    case,
                                    optimization=opt,
                                    jobs=jobs,
                                    artifact=artifact,
                                )
                            record = {
                                "case": case.name,
                                "suite": suite,
                                "description": case.description,
                                "target": target_id,
                                "variant": variant,
                                "compiler": compiler.label,
                                "manifest": str(case.manifest_path),
                                "manifest_sha256": case.manifest_sha256,
                                "status": "pending",
                                "compile": {
                                    "command_template": None,
                                    "env": _compile_env(jobs),
                                    "status": "pending",
                                    "samples": [],
                                },
                                "run": None,
                            }
                            records_by_label[compiler.label] = record
                            record["compile"]["command_template"] = command
                            record["_artifact"] = artifact
                            record["_compiler_dir"] = compiler_dir
                            record["_command"] = command

                        # Interleave compilers across compile samples to reduce drift.
                        compile_ok = {label: True for label in records_by_label}
                        for iteration in range(case.compile_repeat):
                            for compiler in eligible_compilers:
                                record = records_by_label[compiler.label]
                                if not compile_ok[compiler.label]:
                                    continue
                                artifact: Path = record["_artifact"]
                                compiler_dir: Path = record["_compiler_dir"]
                                if artifact.exists():
                                    artifact.unlink()
                                stdout_path = compiler_dir / f"compile-{iteration}.stdout"
                                stderr_path = compiler_dir / f"compile-{iteration}.stderr"
                                sample = _measure_sample(
                                    backend,
                                    command=record["_command"],
                                    cwd=case.case_dir,
                                    timeout=case.compile_timeout_s,
                                    stdout_path=stdout_path,
                                    stderr_path=stderr_path,
                                    stdin_path=None,
                                    env=dict(_compile_env(jobs)),
                                    sample_index=iteration,
                                    sequence=next_sequence(),
                                    artifact_paths=[artifact],
                                )
                                sample["compile_success"] = (
                                    not sample.get("timed_out")
                                    and sample.get("exit_code") == 0
                                    and sample.get("signal") is None
                                    and artifact.exists()
                                )
                                record["compile"]["samples"].append(sample)
                                if not sample["compile_success"]:
                                    compile_ok[compiler.label] = False

                        for compiler in eligible_compilers:
                            record = records_by_label[compiler.label]
                            compile_info = record["compile"]
                            if not compile_ok[compiler.label] or not compile_info["samples"]:
                                compile_info["status"] = "failed"
                            else:
                                compile_info["status"] = "ok"
                            compile_info["artifact"] = {
                                "path": str(record["_artifact"]),
                                **util.file_info(record["_artifact"]),
                            }

                        # Build and execute runtime cases when compilation succeeded.
                        for compiler in eligible_compilers:
                            record = records_by_label[compiler.label]
                            if record["compile"]["status"] != "ok" or case.kind != "compile_and_run":
                                continue
                            if not runner.available:
                                record["run"] = {
                                    "runner": runner.name,
                                    "runner_available": False,
                                    "runner_reason": runner.reason,
                                    "status": "missing-runner",
                                    "samples": [],
                                }
                                continue
                            artifact: Path = record["_artifact"]
                            compiler_dir: Path = record["_compiler_dir"]
                            run_cwd = compiler_dir / "run"
                            run_cwd.mkdir(parents=True, exist_ok=True)
                            run_command = runner.render(artifact, case.run_args)
                            run_env = dict(_run_env())
                            for env_name, env_value in case.run_env.items():
                                run_env[env_name] = _apply_placeholders(
                                    env_value,
                                    compiler=compiler,
                                    case=case,
                                    build_dir=compiler_dir,
                                    optimization=opt,
                                    jobs=jobs,
                                    target_id=target_id,
                                )
                            run_info: dict[str, Any] = {
                                "runner": runner.name,
                                "runner_source": runner.source,
                                "runner_available": True,
                                "command_template": run_command,
                                "cwd": str(run_cwd),
                                "env": run_env,
                                "stdin": case.run_stdin,
                                "args": case.run_args,
                                "expected_exit": case.expected_exit,
                                "expected_stdout_sha256": case.expected_stdout_sha256,
                                "status": "pending",
                                "samples": [],
                            }
                            record["run"] = run_info
                            for warmup_index in range(case.run_warmup):
                                stdout_path = compiler_dir / f"run-warmup-{warmup_index}.stdout"
                                stderr_path = compiler_dir / f"run-warmup-{warmup_index}.stderr"
                                _measure_sample(
                                    backend,
                                    command=run_command,
                                    cwd=run_cwd,
                                    timeout=case.run_timeout_s,
                                    stdout_path=stdout_path,
                                    stderr_path=stderr_path,
                                    stdin_path=Path(case.run_stdin) if case.run_stdin else None,
                                    env=dict(run_env),
                                    sample_index=warmup_index,
                                    sequence=next_sequence(),
                                    affinity=(str(min(os.sched_getaffinity(0))) if hasattr(os, "sched_getaffinity") else None),
                                )
                            all_run_ok = True
                            for iteration in range(case.run_repeat):
                                stdout_path = compiler_dir / f"run-{iteration}.stdout"
                                stderr_path = compiler_dir / f"run-{iteration}.stderr"
                                sample = _measure_sample(
                                    backend,
                                    command=run_command,
                                    cwd=run_cwd,
                                    timeout=case.run_timeout_s,
                                    stdout_path=stdout_path,
                                    stderr_path=stderr_path,
                                    stdin_path=Path(case.run_stdin) if case.run_stdin else None,
                                    env=dict(run_env),
                                    sample_index=iteration,
                                    sequence=next_sequence(),
                                    affinity=(str(min(os.sched_getaffinity(0))) if hasattr(os, "sched_getaffinity") else None),
                                )
                                exit_matches = (
                                    sample.get("exit_code") == case.expected_exit
                                    and sample.get("signal") is None
                                    and not sample.get("timed_out")
                                )
                                stdout_matches = True
                                if case.expected_stdout_sha256 is not None:
                                    stdout_matches = sample.get("stdout_sha256") == case.expected_stdout_sha256
                                sample["exit_matches"] = exit_matches
                                sample["stdout_matches"] = stdout_matches
                                sample["run_success"] = exit_matches and stdout_matches
                                if not sample["run_success"]:
                                    all_run_ok = False
                                    if not stdout_matches and case.expected_stdout is not None:
                                        sample["expected_stdout_excerpt"] = util.truncate_text(case.expected_stdout, 800)
                                run_info["samples"].append(sample)
                            run_info["status"] = "ok" if all_run_ok else "failed"

                        for compiler in eligible_compilers:
                            record = records_by_label[compiler.label]
                            record["status"] = _record_status(
                                record,
                                kind=case.kind,
                                runner_available=runner.available,
                                missing_caps=missing_caps,
                                target_id=target_id,
                            )
                            record.pop("_artifact", None)
                            record.pop("_compiler_dir", None)
                            record.pop("_command", None)
                            trace["records"].append(record)
                            print(
                                f"[bench] {case.name} {target_id} {opt} j={jobs} {compiler.label}: {record['status']}",
                                file=sys.stderr,
                            )
    finally:
        trace["finished_at"] = util.utc_now()

    summary = report.summarize(trace)
    trace["summary"] = summary

    output = args.output
    if output == "-":
        json.dump(trace, sys.stdout, indent=2)
        sys.stdout.write("\n")
        print(report.render_summary(trace), file=sys.stderr)
    else:
        if output:
            output_path = Path(output).expanduser().resolve()
        else:
            output_path = Path.cwd() / "bench-results" / f"trace-{run_id}.json"
        util.atomic_write_json(output_path, trace)
        print(f"trace: {output_path}", file=sys.stderr)
        print(report.render_summary(trace))

    if auto_work and not args.keep_work:
        shutil.rmtree(work_root, ignore_errors=True)

    failed = summary["status_counts"].get("compile-failed", 0) + summary["status_counts"].get("run-failed", 0)
    failed += sum(
        value for key, value in summary["status_counts"].items()
        if key not in {"ok", "skipped", "compiled-no-runner", "compile-failed", "run-failed"}
    )
    if args.require_runner:
        failed += summary["status_counts"].get("compiled-no-runner", 0)
    return 1 if failed else 0


def _git_identity(root: Path) -> dict[str, Any]:
    rev = util.run_capture(["git", "-C", str(root), "rev-parse", "HEAD"], timeout=5.0)
    status = util.run_capture(["git", "-C", str(root), "status", "--porcelain"], timeout=5.0)
    return {
        "commit": (rev.get("stdout") or "").strip() or None,
        "dirty": bool((status.get("stdout") or "").strip()),
    }
