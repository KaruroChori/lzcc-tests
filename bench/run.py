#!/usr/bin/env python3
"""lzcc-tests benchmark harness entry point."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from harness import cases as case_mod
from harness import corpus as corpus_mod
from harness import report
from harness import runner
from harness import targets as targets_mod
from harness import util


BENCH_ROOT = HERE
REPO_ROOT = HERE.parent


def _flatten(values: list[str] | None) -> list[str] | None:
    if not values:
        return None
    result: list[str] = []
    for value in values:
        for item in value.split(","):
            item = item.strip()
            if item:
                result.append(item)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lzcc-tests bench/run.py")
    parser.add_argument("--version", action="version", version="lzcc-tests bench harness 1")
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="run benchmark cases and write a JSON trace")
    run_parser.add_argument("--compiler", action="append", required=True, metavar="[LABEL=]PATH")
    run_parser.add_argument("--targets", action="append", metavar="TARGET[,TARGET...]")
    run_parser.add_argument("--runner", action="append", metavar="TARGET=COMMAND")
    run_parser.add_argument("--case", action="append", metavar="PATTERN")
    run_parser.add_argument("--suite", action="append", choices=["synthetic", "apps"])
    run_parser.add_argument("--profile", choices=["quick", "full"], default="full")
    run_parser.add_argument("--repeat-compile", type=int, default=None, help="override compile repeat count for every case")
    run_parser.add_argument("--repeat-run", type=int, default=None, help="override run repeat count for every case")
    run_parser.add_argument("--work-dir", default=None)
    run_parser.add_argument("--cache-dir", default=None)
    run_parser.add_argument("--output", default=None, help="trace path, or '-' for stdout")
    run_parser.add_argument("--memory-cap", default=os.environ.get("LZCC_BENCH_MEMORY_CAP"))
    run_parser.add_argument("--measurement", choices=["direct", "cgroup"], default=os.environ.get("LZCC_BENCH_MEASUREMENT", "direct"),
                            help="timing backend: direct (latency-focused, default) or cgroup (memory cap/accounting)")
    run_parser.add_argument("--no-cgroup", action="store_true", help=argparse.SUPPRESS)
    run_parser.add_argument("--pin-cpus", default=os.environ.get("LZCC_BENCH_CPUS"),
                            help="pin harness and all child processes to this CPU list, e.g. 0-15")
    run_parser.add_argument("--require-tuning", action="store_true",
                            help="refuse to run unless all CPUs use performance governor and turbo is disabled")
    run_parser.add_argument("--offline", action="store_true")
    run_parser.add_argument("--require-runner", action="store_true")
    run_parser.add_argument("--keep-work", action="store_true")

    sub.add_parser("list", help="list discovered benchmark cases")
    sub.add_parser("runners", help="show detected target runners")

    fetch_parser = sub.add_parser("fetch", help="fetch pinned application corpus entries")
    fetch_parser.add_argument("apps", nargs="*")
    fetch_parser.add_argument("--cache-dir", default=None)

    selftest_parser = sub.add_parser("selftest", help="run harness self-tests")
    selftest_parser.add_argument("--work-dir", default=None)
    return parser


def command_list() -> int:
    manifests = case_mod.discover_case_manifests(BENCH_ROOT / "cases")
    for manifest in manifests:
        raw = json.loads(manifest.read_text(encoding="utf-8"))
        rel = manifest.parent.relative_to(BENCH_ROOT / "cases").as_posix()
        name = raw.get("name", rel)
        kind = raw.get("kind", "compile_and_run")
        targets = raw.get("targets", case_mod.DEFAULT_TARGETS)
        corpus = raw.get("corpus")
        suffix = f" corpus={corpus}" if corpus else ""
        print(f"{name}\t{kind}\t{','.join(targets)}{suffix}")
    return 0


def command_runners() -> int:
    targets = targets_mod.load_targets(BENCH_ROOT / "targets.json")
    for target_id, target in targets.items():
        runner_info = target.runner
        status = "available" if runner_info.available else "missing"
        print(
            f"{target_id}: {status} runner={runner_info.name} source={runner_info.source} "
            f"command={runner_info.command}"
        )
        if runner_info.reason:
            print(f"  reason: {runner_info.reason}")
    return 0


def command_fetch(args: argparse.Namespace) -> int:
    apps = corpus_mod.load_corpus(BENCH_ROOT / "corpus.json")
    names = args.apps or sorted(apps)
    cache_dir = Path(args.cache_dir).expanduser().resolve() if args.cache_dir else Path(
        os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))
    ) / "lzcc-tests" / "corpus"
    failed = 0
    for name in names:
        try:
            app = corpus_mod.ensure_app(
                name,
                manifest_path=BENCH_ROOT / "corpus.json",
                cache_dir=cache_dir,
                fetch=True,
            )
            print(f"{name} {app.version}: {app.root}")
        except Exception as exc:
            print(f"{name}: {exc}", file=sys.stderr)
            failed += 1
    return 1 if failed else 0


def command_selftest(args: argparse.Namespace) -> int:
    script = BENCH_ROOT / "selftest" / "run_selftest.py"
    argv = [sys.executable, str(script)]
    if args.work_dir:
        argv += ["--work-dir", args.work_dir]
    return subprocess.run(argv, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in {"run", "list", "runners", "fetch", "selftest", "-h", "--help", "--version"}:
        argv.insert(0, "run")
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "run":
        args.targets = _flatten(args.targets)
        try:
            return runner.run_benchmarks(args)
        except Exception as exc:
            print(f"bench: error: {exc}", file=sys.stderr)
            return 2
    if args.command == "list":
        return command_list()
    if args.command == "runners":
        return command_runners()
    if args.command == "fetch":
        return command_fetch(args)
    if args.command == "selftest":
        return command_selftest(args)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
