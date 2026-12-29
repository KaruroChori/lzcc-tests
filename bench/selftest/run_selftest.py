#!/usr/bin/env python3
"""Self-tests for the benchmark harness measurement and configuration layers."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

from harness import cases as case_mod
from harness import metrics as metrics_mod
from harness import report
from harness import targets as targets_mod
from harness import util


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def test_units() -> None:
    assert_true(util.parse_bytes("1K") == 1024, "parse_bytes K")
    assert_true(util.parse_bytes("2M") == 2 * 1024 * 1024, "parse_bytes M")
    assert_true(util.parse_bytes("3g") == 3 * 1024**3, "parse_bytes g")


def test_measurement(work: Path) -> None:
    backend = metrics_mod.MeasurementBackend(work / "measure")
    alloc_mb = 64
    script = (
        "import time\n"
        f"b = bytearray({alloc_mb} * 1024 * 1024)\n"
        "for i in range(0, len(b), 4096): b[i] = 1\n"
        "time.sleep(0.05)\n"
    )
    result = backend.run(
        [sys.executable, "-c", script],
        cwd=work,
        timeout=15.0,
        stdout_path=work / "alloc.stdout",
        stderr_path=work / "alloc.stderr",
    )
    assert_true(result.get("exit_code") == 0, f"allocation command failed: {result}")
    assert_true(not result.get("timed_out"), "allocation timed out")
    peak = result.get("max_rss_bytes") or 0
    assert_true(peak >= alloc_mb * 1024 * 1024, f"peak RSS too small: {peak}")

    start = time.monotonic()
    timeout_result = backend.run(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        cwd=work,
        timeout=0.3,
        stdout_path=work / "timeout.stdout",
        stderr_path=work / "timeout.stderr",
    )
    elapsed = time.monotonic() - start
    assert_true(timeout_result.get("timed_out") is True, "timeout was not reported")
    assert_true(elapsed < 6.0, f"timeout took too long: {elapsed:.2f}s")


def test_cases_and_targets() -> None:
    root = BENCH / "cases"
    manifests = case_mod.discover_case_manifests(root)
    assert_true(len(manifests) >= 6, f"expected benchmark cases, found {len(manifests)}")
    targets = targets_mod.load_targets(BENCH / "targets.json")
    assert_true({"x64-linux", "a64-linux", "wasm32-wasi", "wasm64-wasi"} <= set(targets), "targets missing")
    trace = {
        "records": [
            {"case": "x", "target": "x64-linux", "compiler": "a", "status": "ok"},
            {"case": "y", "target": "x64-linux", "compiler": "a", "status": "compile-failed"},
        ]
    }
    summary = report.summarize(trace)
    assert_true(summary["status_counts"].get("compile-failed") == 1, "summary failure count")
    assert_true(len(summary["failures"]) == 1, "summary failures list")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", default=None)
    args = parser.parse_args()
    work = Path(args.work_dir).expanduser().resolve() if args.work_dir else Path(tempfile.mkdtemp(prefix="lzcc-bench-selftest-"))
    created = not args.work_dir
    work.mkdir(parents=True, exist_ok=True)
    try:
        test_units()
        test_measurement(work)
        test_cases_and_targets()
        print("bench selftest: ok")
        return 0
    finally:
        if created:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
