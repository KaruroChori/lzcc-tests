#!/usr/bin/env python3
"""Generate a deterministic multi-file C compile workload."""

from __future__ import annotations

import argparse
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--files", type=int, default=12)
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    header = ["#pragma once", "#include <stdint.h>", ""]
    acc = 0x12345678
    for i in range(args.files):
        a = 0x9E3779B185EBCA87 ^ (i * 0x100000001B3)
        b = 0xC2B2AE3D27D4EB4F ^ (i * 0x9E3779B97F4A7C15)
        c = (i * 17 + 3) & 0xFFFFFFFF
        header.append(f"uint64_t unit_{i}(uint64_t x);")
        source = [
            "#include <stdint.h>",
            f'#include "units.h"',
            "",
            f"uint64_t unit_{i}(uint64_t x) {{",
            f"    return (x * 0x{a & 0xffffffffffffffff:016x}ULL + 0x{b & 0xffffffffffffffff:016x}ULL) ^ 0x{c:x}ULL;",
            "}",
            "",
        ]
        (out / f"unit_{i:02d}.c").write_text("\n".join(source), encoding="utf-8")
        acc = ((acc * a + b) & 0xffffffffffffffff) ^ c
    header.append("")
    (out / "units.h").write_text("\n".join(header), encoding="utf-8")

    lines = [
        "#include <stdio.h>",
        '#include "units.h"',
        "",
        "int main(void) {",
        "    uint64_t acc = 0x12345678ULL;",
    ]
    for i in range(args.files):
        lines.append(f"    acc = unit_{i}(acc);")
    lines += [
        '    printf("many-files %llu\\n", (unsigned long long)acc);',
        "    return 0;",
    ]
    lines.append("}")
    lines.append("")
    (out / "main.c").write_text("\n".join(lines), encoding="utf-8")
    (out / "expected.txt").write_text(f"many-files {acc}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
