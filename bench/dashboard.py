#!/usr/bin/env python3
"""Generate a self-contained HTML dashboard from two benchmark trace files."""

from __future__ import annotations

import argparse
import json
import webbrowser
from pathlib import Path

BENCH_ROOT = Path(__file__).resolve().parent
REPO_ROOT = BENCH_ROOT.parent
DEFAULT_OUTPUT = REPO_ROOT / "bench-results" / "dashboard.html"


def load_trace(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != "lzcc-tests-bench-trace/1":
        raise ValueError(f"{path}: unsupported trace schema {data.get('schema')!r}")
    if not isinstance(data.get("records"), list):
        raise ValueError(f"{path}: trace has no records array")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace-a", "-a", required=True, help="baseline trace JSON")
    parser.add_argument("--trace-b", "-b", required=True, help="candidate trace JSON")
    parser.add_argument("--output", "-o", default=str(DEFAULT_OUTPUT), help="output HTML path")
    parser.add_argument("--open", action="store_true", help="open the generated dashboard in a browser")
    args = parser.parse_args()

    trace_a = load_trace(Path(args.trace_a).expanduser().resolve())
    trace_b = load_trace(Path(args.trace_b).expanduser().resolve())
    template_path = BENCH_ROOT / "dashboard.html"
    template = template_path.read_text(encoding="utf-8")
    payload = {
        "a": trace_a,
        "b": trace_b,
        "aFilename": Path(args.trace_a).name,
        "bFilename": Path(args.trace_b).name,
    }
    encoded = json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c")
    embedded = f"<script>window.__EMBEDDED_TRACES__ = {encoded};</script>"
    if "<!-- EMBEDDED_TRACES -->" not in template:
        raise SystemExit(f"{template_path} does not contain the embedded trace marker")
    html = template.replace("<!-- EMBEDDED_TRACES -->", embedded, 1)
    output = Path(args.output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    print(output)
    if args.open:
        webbrowser.open(output.as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
