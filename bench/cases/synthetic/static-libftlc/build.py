#!/usr/bin/env python3
"""Build a static libftlc.a runtime archive and link a native object against it."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from pathlib import Path


def run(argv: list[str], cwd: Path, env: dict[str, str]) -> None:
    print("+", " ".join(argv), flush=True)
    subprocess.run(argv, cwd=str(cwd), env=env, check=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--opt", default="-O3")
    args = parser.parse_args()
    case_dir = Path(__file__).resolve().parent
    work = Path(args.work)
    env = os.environ.copy()
    compiler = args.compiler
    ar = os.environ.get("AR") or shutil.which("ar") or "ar"
    cc = os.environ.get("CC") or shutil.which("cc") or "cc"
    runtime_obj = work / "runtime.o"
    static_lib = work / "libftlc.a"
    main_obj = work / "main.o"
    run([compiler, "--runtime-object", "-o", str(runtime_obj)], case_dir, env)
    run([ar, "rcs", str(static_lib), str(runtime_obj)], case_dir, env)
    run(
        [compiler, args.opt, "--external-runtime", "--native-object", str(case_dir / "main.c"), "-o", str(main_obj)],
        case_dir,
        env,
    )
    run(
        [cc, "-no-pie", str(main_obj), str(static_lib), "-lm", "-lpthread", "-ldl", "-o", str(work / "program")],
        case_dir,
        env,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
