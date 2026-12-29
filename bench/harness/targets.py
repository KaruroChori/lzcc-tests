"""Target and runner configuration for the benchmark harness."""

from __future__ import annotations

import json
import os
import platform
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import util


@dataclass
class Runner:
    target: str
    name: str
    available: bool
    command: list[str] = field(default_factory=list)
    reason: str | None = None
    source: str = "auto"

    def render(self, binary: Path, args: list[str]) -> list[str]:
        rendered: list[str] = []
        for token in self.command:
            if token == "{binary}":
                rendered.append(str(binary))
            else:
                rendered.append(token)
        return rendered + list(args)


@dataclass
class Target:
    id: str
    arch: str
    os: str
    output: str
    artifact_suffix: str
    capabilities: list[str]
    runner_candidates: list[dict[str, Any]]
    runner: Runner


def _target_env_name(target_id: str) -> str:
    return "LZCC_BENCH_RUNNER_" + target_id.upper().replace("-", "_").replace(".", "_")


def _build_override_runner(target: Target, spec: str, source: str, host_arch: str) -> Runner:
    if spec == "none":
        return Runner(target.id, "none", False, reason="runner disabled by override", source=source)
    if spec == "native":
        if target.arch != host_arch:
            return Runner(
                target.id,
                "native",
                False,
                reason=f"native runner requires host arch {target.arch}, host is {host_arch}",
                source=source,
            )
        return Runner(target.id, "native", True, ["{binary}"], source=source)

    command = shlex.split(spec)
    if "{binary}" not in command:
        command.append("{binary}")
    first = command[0]
    if first == "{binary}" or first.startswith("{binary}"):
        return Runner(target.id, "override", True, command, source=source)
    if first.startswith("/") or "/" in first:
        if not (Path(first).is_file() and os.access(first, os.X_OK)):
            return Runner(target.id, "override", False, reason=f"runner program not found: {first}", source=source)
        return Runner(target.id, "override", True, command, source=source)
    resolved = util.find_program([first])
    if not resolved:
        return Runner(target.id, "override", False, reason=f"runner program not found in PATH: {first}", source=source)
    command[0] = resolved
    return Runner(target.id, "override", True, command, source=source)


def resolve_runner(
    target: Target,
    *,
    override: str | None = None,
    host_arch: str | None = None,
) -> Runner:
    host_arch = host_arch or util.normalize_arch(platform.machine())
    if override is None:
        override = os.environ.get(_target_env_name(target.id))
        source = f"env:{_target_env_name(target.id)}" if override else "auto"
    else:
        source = "cli"

    if override:
        return _build_override_runner(target, override, source, host_arch)

    reasons: list[str] = []
    for candidate in target.runner_candidates:
        name = candidate.get("name", "runner")
        required_arches = candidate.get("host_arch")
        if required_arches and host_arch not in required_arches:
            reasons.append(f"{name}: host arch {host_arch} not in {required_arches}")
            continue
        missing_paths = [p for p in candidate.get("require_paths", []) if not Path(p).exists()]
        if missing_paths:
            reasons.append(f"{name}: missing paths {missing_paths}")
            continue
        program_spec = candidate.get("program")
        program = None
        if program_spec:
            program = util.find_program(program_spec)
            if not program:
                reasons.append(f"{name}: program not found ({program_spec})")
                continue
        command = []
        for token in candidate.get("command", []):
            if token == "{program}":
                command.append(program or "{program}")
            else:
                command.append(token)
        if "{binary}" not in command:
            command.append("{binary}")
        return Runner(target.id, name, True, command, source=source)
    return Runner(target.id, "none", False, reason="; ".join(reasons) or "no runner candidate configured", source=source)


def load_targets(
    path: Path,
    *,
    overrides: dict[str, str] | None = None,
    host_arch: str | None = None,
) -> dict[str, Target]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != "lzcc-tests-bench-targets/1":
        raise ValueError(f"unsupported targets schema in {path}: {data.get('schema')!r}")
    result: dict[str, Target] = {}
    overrides = overrides or {}
    for target_id, raw in data["targets"].items():
        target = Target(
            id=target_id,
            arch=raw["arch"],
            os=raw["os"],
            output=raw.get("output", "elf"),
            artifact_suffix=raw.get("artifact_suffix", ""),
            capabilities=list(raw.get("capabilities", [])),
            runner_candidates=list(raw.get("runner_candidates", [])),
            runner=Runner(target_id, "unresolved", False),
        )
        target.runner = resolve_runner(target, override=overrides.get(target_id), host_arch=host_arch)
        result[target_id] = target
    return result


def missing_capabilities(target: Target, required: list[str]) -> list[str]:
    available = set(target.capabilities)
    return [item for item in required if item not in available]
