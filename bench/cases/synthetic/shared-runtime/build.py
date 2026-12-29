#!/usr/bin/env python3
"""Build a shared library through lzcc's shared runtime and link a program via rpath."""

from __future__ import annotations

import argparse
import os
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
    libdir = work / "lib"
    rt = work / "rt"
    libdir.mkdir(parents=True, exist_ok=True)
    rt.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["LZCC_RUNTIME_DIR"] = str(rt)
    env["LZCC_REBUILD_RUNTIME"] = "1"
    compiler = args.compiler
    run([compiler, args.opt, "-shared", "-fPIC", str(case_dir / "library.c"), "-o", str(libdir / "libshared.so")], case_dir, env)
    run(
        [
            compiler,
            args.opt,
            str(case_dir / "main.c"),
            "-L" + str(libdir),
            "-lshared",
            "-Wl,-rpath," + str(libdir),
            "-o",
            str(work / "program"),
        ],
        case_dir,
        env,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
