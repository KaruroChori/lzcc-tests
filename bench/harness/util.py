"""Small shared helpers for the lzcc-tests benchmark harness."""

from __future__ import annotations

import dataclasses
import datetime as _datetime
import hashlib
import json
import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return _datetime.datetime.now(_datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_info(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False}
    if not path.is_file():
        return {"exists": True, "kind": "non-file"}
    return {
        "exists": True,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def parse_bytes(value: str | int | None) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    text = value.strip()
    number = text[:-1] if text[-1:].lower() in {"k", "m", "g", "t"} else text
    suffix = text[-1:].lower()
    try:
        amount = int(number)
    except ValueError as exc:
        raise ValueError(f"invalid byte size: {value!r}") from exc
    shift = {"": 0, "k": 10, "m": 20, "g": 30, "t": 40}[suffix if suffix in "kmgt" else ""]
    return amount << shift


def format_bytes(value: int | None) -> str:
    if value is None:
        return "-"
    amount = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(amount) < 1024 or unit == "TiB":
            return f"{amount:.1f} {unit}" if unit != "B" else f"{int(amount)} B"
        amount /= 1024
    return f"{amount:.1f} TiB"


def format_seconds(ns: int | None) -> str:
    if ns is None:
        return "-"
    return f"{ns / 1e9:.6f}s"


def excerpt(data: bytes, limit: int = 2000) -> str:
    text = data[:limit].decode("utf-8", "replace")
    if len(data) > limit:
        text += f"\n... ({len(data) - limit} more bytes)"
    return text


def truncate_text(text: str, limit: int = 2000) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... ({len(text) - limit} more characters)"


def normalize_arch(machine: str | None = None) -> str:
    value = (machine or platform.machine()).lower()
    aliases = {
        "x86_64": "x64",
        "amd64": "x64",
        "x64": "x64",
        "aarch64": "a64",
        "arm64": "a64",
        "a64": "a64",
        "wasm32": "wasm32",
        "wasm64": "wasm64",
    }
    return aliases.get(value, value)


def find_program(candidates: list[str] | str) -> str | None:
    if isinstance(candidates, str):
        candidates = [candidates]
    for candidate in candidates:
        expanded = os.path.expanduser(candidate)
        if os.path.sep in expanded:
            path = Path(expanded)
            if path.is_file() and os.access(path, os.X_OK):
                return str(path.resolve())
        else:
            found = shutil.which(expanded)
            if found:
                return found
    return None


def run_capture(argv: list[str], cwd: Path | None = None, timeout: float = 15.0) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            argv,
            cwd=str(cwd) if cwd else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
        return {
            "argv": argv,
            "returncode": proc.returncode,
            "stdout": proc.stdout.decode("utf-8", "replace"),
            "stderr": proc.stderr.decode("utf-8", "replace"),
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "argv": argv,
            "returncode": None,
            "stdout": (exc.stdout or b"").decode("utf-8", "replace"),
            "stderr": (exc.stderr or b"").decode("utf-8", "replace"),
            "timed_out": True,
        }
    except OSError as exc:
        return {
            "argv": argv,
            "returncode": None,
            "stdout": "",
            "stderr": str(exc),
            "timed_out": False,
            "os_error": str(exc),
        }


def read_first_line(path: Path, limit: int = 128) -> str | None:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            return handle.readline(limit).strip()
    except OSError:
        return None


def cpu_model() -> str | None:
    try:
        for line in Path("/proc/cpuinfo").read_text(errors="replace").splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or None


def mem_total_bytes() -> int | None:
    try:
        for line in Path("/proc/meminfo").read_text(errors="replace").splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def filesystem_type(path: Path) -> str | None:
    resolved = str(path.resolve())
    best_mount = ""
    best_type = None
    try:
        for line in Path("/proc/mounts").read_text(errors="replace").splitlines():
            fields = line.split()
            if len(fields) < 3:
                continue
            mount = fields[1].replace("\\040", " ")
            if (resolved == mount or resolved.startswith(mount.rstrip("/") + "/")) and len(mount) > len(best_mount):
                best_mount = mount
                best_type = fields[2]
    except OSError:
        pass
    return best_type


def parse_cpu_list(spec: str) -> list[int]:
    cpus: set[int] = set()
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        if "-" in item:
            lo_s, hi_s = item.split("-", 1)
            lo, hi = int(lo_s), int(hi_s)
            if lo < 0 or hi < lo:
                raise ValueError(f"invalid CPU range: {item!r}")
            cpus.update(range(lo, hi + 1))
        else:
            value = int(item)
            if value < 0:
                raise ValueError(f"invalid CPU id: {item!r}")
            cpus.add(value)
    if not cpus:
        raise ValueError("empty CPU set")
    return sorted(cpus)


def cpu_tuning_info() -> dict[str, Any]:
    def read(path: str) -> str | None:
        try:
            return Path(path).read_text(errors="replace").strip()
        except OSError:
            return None

    governors = sorted({v for p in sorted(Path("/sys/devices/system/cpu").glob("cpu*/cpufreq/scaling_governor"))
                        if (v := read(str(p))) is not None})
    freqs: list[int] = []
    for p in sorted(Path("/sys/devices/system/cpu").glob("cpu*/cpufreq/scaling_cur_freq")):
        v = read(str(p))
        if v and v.isdigit():
            freqs.append(int(v))
    info: dict[str, Any] = {
        "scaling_governors": governors,
        "scaling_governor": governors[0] if len(governors) == 1 else ",".join(governors),
        "no_turbo": read("/sys/devices/system/cpu/intel_pstate/no_turbo"),
        "scaling_cur_freq_khz_min": min(freqs) if freqs else None,
        "scaling_cur_freq_khz_max": max(freqs) if freqs else None,
    }
    return info


def host_info(work_dir: Path | None = None) -> dict[str, Any]:
    try:
        load = list(os.getloadavg())
    except OSError:
        load = None
    info: dict[str, Any] = {
        "platform": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "arch": normalize_arch(),
        "processor": cpu_model(),
        "cpu_count": os.cpu_count(),
        "cpu_count_available": (len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()),
        "cpu_affinity": (sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None),
        "mem_total_bytes": mem_total_bytes(),
        "loadavg": load,
        "python": platform.python_version(),
    }
    tuning = cpu_tuning_info()
    info["cpu_scaling_governor"] = tuning["scaling_governor"]
    info["cpu_scaling_governors"] = tuning["scaling_governors"]
    info["cpu_no_turbo"] = tuning["no_turbo"]
    info["cpu_scaling_cur_freq_khz_min"] = tuning["scaling_cur_freq_khz_min"]
    info["cpu_scaling_cur_freq_khz_max"] = tuning["scaling_cur_freq_khz_max"]
    if work_dir is not None:
        info["work_dir"] = str(work_dir)
        info["work_dir_fs"] = filesystem_type(work_dir)
    return info


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=False)
            handle.write("\n")
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
