"""Trace summary helpers (no regression thresholds or stored baselines)."""

from __future__ import annotations

from collections import Counter
from typing import Any


def summarize(trace: dict[str, Any]) -> dict[str, Any]:
    records = trace.get("records", [])
    counts = Counter(record.get("status", "unknown") for record in records)
    failures = []
    for record in records:
        status = record.get("status")
        if status not in {"ok", "skipped", "compiled-no-runner"}:
            detail: dict[str, Any] = {
                "case": record.get("case"),
                "target": record.get("target"),
                "variant": record.get("variant"),
                "compiler": record.get("compiler"),
                "status": status,
            }
            if record.get("error"):
                detail["error"] = record["error"]
            compile_info = record.get("compile") or {}
            samples = compile_info.get("samples") or []
            if samples:
                last = samples[-1]
                if last.get("timed_out"):
                    detail["compile_timed_out"] = True
                if last.get("stderr_excerpt"):
                    detail["stderr_excerpt"] = last["stderr_excerpt"][:500]
            run_info = record.get("run") or {}
            for sample in run_info.get("samples") or []:
                if not sample.get("run_success", True):
                    detail["run_exit_code"] = sample.get("exit_code")
                    detail["run_signal"] = sample.get("signal")
                    detail["run_timed_out"] = sample.get("timed_out")
                    detail["run_stdout_shas"] = {
                        "expected": sample.get("expected_stdout_sha256"),
                        "actual": sample.get("stdout_sha256"),
                    }
                    detail["run_stderr_excerpt"] = (sample.get("stderr_excerpt") or "")[:500]
                    detail["run_stdout_excerpt"] = (sample.get("stdout_excerpt") or "")[:500]
                    break
            failures.append(detail)
    return {
        "total_records": len(records),
        "status_counts": dict(sorted(counts.items())),
        "failures": failures,
        "compiled_no_runner": [
            {
                "case": record.get("case"),
                "target": record.get("target"),
                "variant": record.get("variant"),
                "compiler": record.get("compiler"),
            }
            for record in records
            if record.get("status") == "compiled-no-runner"
        ],
    }


def render_summary(trace: dict[str, Any]) -> str:
    summary = trace.get("summary") or summarize(trace)
    lines = [
        f"trace schema: {trace.get('schema')}",
        f"run id: {trace.get('run_id')}",
        f"records: {summary.get('total_records', 0)}",
        "status counts: " + ", ".join(
            f"{key}={value}" for key, value in summary.get("status_counts", {}).items()
        ),
    ]
    missing_runner = summary.get("compiled_no_runner") or []
    if missing_runner:
        lines.append(f"compiled without a runner: {len(missing_runner)} (runtime not verified)")
    failures = summary.get("failures") or []
    if failures:
        lines.append(f"failures: {len(failures)}")
        for failure in failures[:10]:
            variant = failure.get("variant") or {}
            lines.append(
                "  - {case} [{target} opt={opt} jobs={jobs}] {compiler}: {status}".format(
                    case=failure.get("case"),
                    target=failure.get("target"),
                    opt=variant.get("optimization"),
                    jobs=variant.get("jobs"),
                    compiler=failure.get("compiler"),
                    status=failure.get("status"),
                )
            )
        if len(failures) > 10:
            lines.append(f"  ... and {len(failures) - 10} more")
    return "\n".join(lines)
