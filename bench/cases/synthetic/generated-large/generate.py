#!/usr/bin/env python3
"""Generate a deterministic large C translation unit and its expected output."""

from __future__ import annotations

import argparse
from pathlib import Path

MASK = (1 << 64) - 1


def step(x: int, k: int) -> int:
    return ((((x ^ (x >> 7)) * 0x9E3779B97F4A7C15) & MASK) + k) & MASK


def func_value(index: int, x: int) -> int:
    x = step(x, (index * 0x9E3779B97F4A7C15 + 0x100000001B3) & MASK)
    x ^= x >> 13
    x = step(x, (index * 0xD6E8FEB86659FD93 + 0x7) & MASK)
    x ^= (x << 17) & MASK
    x = step(x, index)
    return (x + index * 3) & MASK


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--functions", type=int, default=400)
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    n = args.functions
    lines = [
        "#include <stdint.h>",
        "#include <stdio.h>",
        "",
        "static uint64_t step64(uint64_t x, uint64_t k) {",
        "    return (x ^ (x >> 7)) * 0x9e3779b97f4a7c15ULL + k;",
        "}",
        "",
    ]
    for i in range(n):
        k1 = ((i * 0x9E3779B97F4A7C15 + 0x100000001B3) & MASK)
        k2 = ((i * 0xD6E8FEB86659FD93 + 0x7) & MASK)
        k3 = i & MASK
        lines += [
            f"static uint64_t f_{i}(uint64_t x) {{",
            f"    x = step64(x, 0x{k1:016x}ULL);",
            "    x ^= x >> 13;",
            f"    x = step64(x, 0x{k2:016x}ULL);",
            "    x ^= x << 17;",
            f"    x = step64(x, 0x{k3:016x}ULL);",
            f"    return x + 0x{(i * 3) & MASK:016x}ULL;",
            "}",
            "",
        ]
    lines += [
        "int main(void) {",
        "    uint64_t acc = 0x243f6a8885a308d3ULL;",
    ]
    for i in range(n):
        lines.append(f"    acc = f_{i}(acc);")
    lines += [
        '    printf("large %llu\\n", (unsigned long long)acc);',
        "    return 0;",
        "}",
        "",
    ]
    (out / "large.c").write_text("\n".join(lines), encoding="utf-8")
    acc = 0x243F6A8885A308D3
    for i in range(n):
        acc = func_value(i, acc)
    (out / "expected.txt").write_text(f"large {acc}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
