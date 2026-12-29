"""Case manifest loading and validation."""

from __future__ import annotations

import glob
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import util


DEFAULT_TARGETS = ["x64-linux", "a64-linux", "wasm32-wasi", "wasm64-wasi"]


@dataclass
class Case:
    manifest_path: Path
    manifest_sha256: str
    name: str
    description: str
    kind: str
    sources: list[str]
    include_dirs: list[str]
    flags: list[str]
    targets: list[str]
    requires: list[str]
    requires_compiler: list[str]
    optimizations: list[str]
    jobs: list[int | str]
    compile_timeout_s: float
    run_timeout_s: float
    compile_repeat: int
    run_repeat: int
    run_warmup: int
    object_mode: bool
    run_args: list[str]
    run_env: dict[str, str]
    run_stdin: str | None
    expected_exit: int
    expected_stdout: str | None
    expected_stdout_sha256: str | None
    corpus: str | None
    generate: dict[str, Any] | None
    build: dict[str, Any] | None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def case_dir(self) -> Path:
        return self.manifest_path.parent


def _resolve_substituted(value: str, case_dir: Path, corpus_root: Path | None, gen_dir: Path | None) -> str:
    expanded = value
    expanded = expanded.replace("{case}", str(case_dir))
    if corpus_root is not None:
        expanded = expanded.replace("{corpus}", str(corpus_root))
    if gen_dir is not None:
        expanded = expanded.replace("{gen}", str(gen_dir))
    path = Path(expanded)
    if not path.is_absolute():
        path = case_dir / path
    return str(path)


def load_case(
    manifest_path: Path,
    *,
    root: Path,
    corpus_root: Path | None = None,
    gen_dir: Path | None = None,
) -> Case:
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    case_dir = manifest_path.parent
    relative = case_dir.relative_to(root)
    name = raw.get("name") or relative.as_posix()
    kind = raw.get("kind", "compile_and_run")
    if kind not in {"compile_and_run", "compile_only"}:
        raise ValueError(f"{manifest_path}: invalid kind {kind!r}")

    raw_sources = raw.get("sources")
    if not isinstance(raw_sources, list) or not raw_sources:
        raise ValueError(f"{manifest_path}: 'sources' must be a non-empty list")
    sources: list[str] = []
    for item in raw_sources:
        resolved = _resolve_substituted(item, case_dir, corpus_root, gen_dir)
        if any(ch in resolved for ch in "*?["):
            matches = sorted(glob.glob(resolved))
            if not matches:
                raise ValueError(f"{manifest_path}: source pattern matched nothing: {resolved}")
            sources.extend(matches)
        else:
            sources.append(resolved)
    include_dirs = [
        _resolve_substituted(s, case_dir, corpus_root, gen_dir)
        for s in raw.get("include_dirs", [])
    ]

    matrix = raw.get("matrix", {})
    optimizations = list(matrix.get("optimizations", ["-O3"]))
    jobs = list(matrix.get("jobs", [1]))
    if not optimizations:
        raise ValueError(f"{manifest_path}: optimization matrix is empty")
    if not jobs:
        raise ValueError(f"{manifest_path}: jobs matrix is empty")

    timeouts = raw.get("timeouts", {})
    repeat = raw.get("repeat", {})
    run = raw.get("run", {})

    stdin_path = None
    if run.get("stdin"):
        stdin_path = _resolve_substituted(str(run["stdin"]), case_dir, corpus_root, gen_dir)

    expected_stdout = run.get("expected_stdout")
    expected_sha = run.get("expected_stdout_sha256")
    if run.get("expected_stdout_file"):
        expected_file = Path(
            _resolve_substituted(str(run["expected_stdout_file"]), case_dir, corpus_root, gen_dir)
        )
        expected_stdout = expected_file.read_text(encoding="utf-8")
    if expected_stdout is not None and expected_sha is None:
        expected_sha = util.sha256_bytes(expected_stdout.encode("utf-8"))

    case = Case(
        manifest_path=manifest_path,
        manifest_sha256=util.sha256_file(manifest_path),
        name=name,
        description=raw.get("description", ""),
        kind=kind,
        sources=sources,
        include_dirs=include_dirs,
        flags=list(raw.get("flags", [])),
        targets=list(raw.get("targets", DEFAULT_TARGETS)),
        requires=list(raw.get("requires", [])),
        requires_compiler=list(raw.get("requires_compiler", [])),
        optimizations=optimizations,
        jobs=jobs,
        compile_timeout_s=float(timeouts.get("compile_s", 120.0)),
        run_timeout_s=float(timeouts.get("run_s", 20.0)),
        compile_repeat=int(repeat.get("compile", 2)),
        run_repeat=int(repeat.get("run", 3)),
        run_warmup=int(repeat.get("run_warmup", 1)),
        object_mode=bool(raw.get("object", False)),
        run_args=[str(x) for x in run.get("args", [])],
        run_env={str(k): str(v) for k, v in run.get("env", {}).items()},
        run_stdin=stdin_path,
        expected_exit=int(run.get("expected_exit", 0)),
        expected_stdout=expected_stdout,
        expected_stdout_sha256=expected_sha,
        corpus=raw.get("corpus"),
        generate=raw.get("generate"),
        build=raw.get("build"),
        extra={k: v for k, v in raw.items() if k not in {
            "name", "description", "kind", "sources", "include_dirs", "flags", "targets",
            "requires", "requires_compiler", "matrix", "timeouts", "repeat", "object", "run",
            "corpus", "generate", "build",
        }},
    )
    if case.compile_repeat < 1 or case.run_repeat < 1 or case.run_warmup < 0:
        raise ValueError(f"{manifest_path}: repeat values must be positive (warmup may be zero)")
    return case


def discover_case_manifests(cases_root: Path) -> list[Path]:
    return sorted(cases_root.rglob("case.json"))


def variant_id(case: Case, opt: str, jobs: int | str) -> str:
    jobs_text = "default" if jobs == "default" else str(jobs)
    return f"{case.name}|opt={opt}|jobs={jobs_text}"


def resolve_object_source(case: Case) -> list[str]:
    return [str(Path(s).resolve()) for s in case.sources]
