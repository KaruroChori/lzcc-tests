#!/usr/bin/env python3
"""Prepare the SQLite 3.46.0 amalgamation from the pinned source checkout."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def run(argv: list[str], cwd: Path) -> None:
    print("+", " ".join(argv), flush=True)
    proc = subprocess.run(argv, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if proc.returncode != 0:
        print(proc.stdout[-8000:], file=sys.stderr)
        raise SystemExit(proc.returncode)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", required=True)
    args = parser.parse_args()
    corpus = Path(args.corpus).resolve()
    needed = [corpus / "sqlite3.c", corpus / "sqlite3.h", corpus / "shell.c"]
    if all(path.is_file() and path.stat().st_size > 0 for path in needed):
        print("sqlite amalgamation already prepared")
        return 0
    if not (corpus / "configure").is_file():
        raise SystemExit(f"sqlite source checkout is missing configure: {corpus}")
    make = os.environ.get("MAKE") or shutil.which("make") or "make"
    jobs = max(1, min(8, os.cpu_count() or 1))
    run(["./configure"], corpus)
    run([make, f"-j{jobs}", "sqlite3.c", "sqlite3.h", "shell.c"], corpus)
    for path in needed:
        if not path.is_file() or path.stat().st_size == 0:
            raise SystemExit(f"sqlite build did not produce {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
