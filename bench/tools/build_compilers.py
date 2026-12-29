#!/usr/bin/env python3
"""Build target compilers from an lzcc/ftlc source checkout with a seed compiler.

The produced binaries run on the seed host and compile for the selected output
targets (x64-linux, a64-linux, wasm32-wasi, wasm64-wasi).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

TARGETS = {
    "x64-linux": ("-DFTL_ARCH_X64", "-DFTL_OS_LINUX"),
    "a64-linux": ("-DFTL_ARCH_A64", "-DFTL_OS_LINUX"),
    "a64-macos": ("-DFTL_ARCH_A64", "-DFTL_OS_MACOS"),
    "x64-windows": ("-DFTL_ARCH_X64", "-DFTL_OS_WINDOWS"),
    "wasm32-wasi": ("-DFTL_ARCH_WASM32", "-DFTL_OS_WASI"),
    "wasm64-wasi": ("-DFTL_ARCH_WASM64", "-DFTL_OS_WASI"),
}


def run(argv: list[str], *, cwd: Path, env: dict[str, str], log: Path | None = None) -> None:
    print("+", " ".join(argv), file=sys.stderr)
    if log is not None:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("wb") as handle:
            proc = subprocess.run(argv, cwd=str(cwd), env=env, stdout=handle, stderr=subprocess.STDOUT)
    else:
        proc = subprocess.run(argv, cwd=str(cwd), env=env)
    if proc.returncode != 0:
        raise SystemExit(proc.returncode)


def ensure_plugin_manifest(source: Path) -> None:
    manifest = source / "plugins" / "ftlc_plugins.inc"
    if manifest.exists():
        return
    plugin_dir = source / "plugins"
    includes: list[str] = []
    for cpp in sorted(plugin_dir.glob("*/*.cpp")):
        if cpp.name == "example.cpp":
            continue
        try:
            text = cpp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "FTLC_PLUGIN(" in text:
            includes.append(f'#include "{cpp.relative_to(plugin_dir).as_posix()}"')
    if not includes:
        raise SystemExit(f"no plugin sources found under {plugin_dir}")
    manifest.write_text("\n".join(includes) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, help="lzcc/ftlc source checkout")
    parser.add_argument("--seed", required=True, help="existing ftlc/lzcc compiler")
    parser.add_argument("--out", required=True, help="output directory")
    parser.add_argument("--targets", default="x64-linux,a64-linux,wasm32-wasi,wasm64-wasi")
    parser.add_argument(
        "--plugin-variant",
        action="store_true",
        help="also build a -DFTLC_PLUGINS compiler for each target",
    )
    args = parser.parse_args()

    source = Path(args.source).expanduser().resolve()
    seed = Path(args.seed).expanduser()
    if not seed.is_absolute():
        seed = seed.absolute()
    out = Path(args.out).expanduser().resolve()
    targets = [item.strip() for item in args.targets.split(",") if item.strip()]
    for target in targets:
        if target not in TARGETS:
            parser.error(f"unknown target {target!r}; known: {', '.join(TARGETS)}")
    if not (source / "src" / "unity.cpp").is_file():
        parser.error(f"{source} does not look like an lzcc/ftlc source tree")
    if not seed.is_file():
        parser.error(f"seed compiler not found: {seed}")

    if args.plugin_variant:
        ensure_plugin_manifest(source)
    out.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update({"LC_ALL": "C", "LANG": "C", "FTLC_NOCACHE": "1"})
    seed_cmd = [str(seed)]

    mkembed = out / "mkembed"
    run(
        seed_cmd + ["-std=c++23", "-O3", "src/tools/mkembed.cpp", "-o", str(mkembed)],
        cwd=source,
        env=env,
        log=out / "logs" / "mkembed.log",
    )

    common = ["-std=c++23", "-O3", "-Wall", "-Wextra", "-Wno-unused-parameter"]
    for target in targets:
        defines = list(TARGETS[target])
        gen = out / "gen" / target
        gen.mkdir(parents=True, exist_ok=True)
        run([str(mkembed), "src", str(gen), target], cwd=source, env=env, log=out / "logs" / f"{target}-embed.log")
        mkimage = out / f"mkimage-{target}"
        run(
            seed_cmd + common + defines + ["-Isrc", "-I" + str(gen), "src/tools/mkimage.cpp", "-o", str(mkimage)],
            cwd=source,
            env=env,
            log=out / "logs" / f"{target}-mkimage-build.log",
        )
        run(
            [str(mkimage), str(gen / "libimage.bin"), str(gen / "libimage_embed.cpp")],
            cwd=source,
            env=env,
            log=out / "logs" / f"{target}-mkimage-run.log",
        )
        compiler = out / f"ftlc-{target}"
        run(
            seed_cmd
            + common
            + defines
            + ["-Isrc", "-I" + str(gen), "src/unity.cpp", "-static", "-o", str(compiler)],
            cwd=source,
            env=env,
            log=out / "logs" / f"{target}-compiler.log",
        )
        print(f"built {compiler}")
        if args.plugin_variant:
            plugin_compiler = out / f"ftlc-{target}-plugins"
            run(
                seed_cmd
                + common
                + defines
                + [
                    "-DFTLC_PLUGINS",
                    "-Isrc",
                    "-Iplugins",
                    "-I" + str(gen),
                    "src/unity.cpp",
                    "-static",
                    "-o",
                    str(plugin_compiler),
                ],
                cwd=source,
                env=env,
                log=out / "logs" / f"{target}-compiler-plugins.log",
            )
            print(f"built {plugin_compiler}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
