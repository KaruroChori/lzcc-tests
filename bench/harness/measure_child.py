#!/usr/bin/env python3
"""Run one command and record wall time, CPU time, exit status and peak memory.

This helper is also used inside a transient systemd scope.  In that mode it
reads cgroup v2 memory.peak/cpu.stat, which accounts for the command and all of
its descendants.  Outside a dedicated cgroup it samples the process tree from
/proc and falls back to wait4 rusage for CPU accounting.
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")


def parse_cpu_list(spec: str) -> list[int]:
    cpus = set()
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        if "-" in item:
            lo, hi = (int(x) for x in item.split("-", 1))
            cpus.update(range(lo, hi + 1))
        else:
            cpus.add(int(item))
    return sorted(cpus)



def read_text(path: Path) -> str:
    try:
        return path.read_text(errors="replace")
    except OSError:
        return ""


def cgroup_dir() -> Path | None:
    for line in read_text(Path("/proc/self/cgroup")).splitlines():
        fields = line.split(":", 2)
        if len(fields) == 3 and fields[0] == "0":
            rel = fields[2].lstrip("/")
            return Path("/sys/fs/cgroup") / rel
    return None


def parse_kv_file(path: Path) -> dict[str, int | str]:
    result: dict[str, int | str] = {}
    for line in read_text(path).splitlines():
        fields = line.split()
        if len(fields) == 2:
            key, value = fields
            try:
                result[key] = int(value)
            except ValueError:
                result[key] = value
    return result


def read_int_file(path: Path) -> int | None:
    text = read_text(path).strip().split()
    if not text:
        return None
    try:
        return int(text[0])
    except ValueError:
        return None


def read_cpu_ns(cg: Path | None) -> tuple[int | None, int | None, int | None]:
    if cg is None:
        return None, None, None
    stats = parse_kv_file(cg / "cpu.stat")
    usage = stats.get("usage_usec")
    user = stats.get("user_usec")
    system = stats.get("system_usec")
    return (
        usage * 1000 if isinstance(usage, int) else None,
        user * 1000 if isinstance(user, int) else None,
        system * 1000 if isinstance(system, int) else None,
    )


def read_cgroup_snapshot(cg: Path | None) -> dict[str, object]:
    if cg is None or not cg.is_dir():
        return {}
    peak = read_int_file(cg / "memory.peak")
    events = parse_kv_file(cg / "memory.events")
    stat = parse_kv_file(cg / "memory.stat")
    pids = read_int_file(cg / "pids.peak")
    selected_stat = {k: stat.get(k) for k in ("anon", "file", "shmem", "kernel", "sock", "page_tables")}
    return {
        "cgroup_path": str(cg),
        "memory_peak_bytes": peak,
        "memory_current_bytes": read_int_file(cg / "memory.current"),
        "memory_events": events,
        "memory_stat_end": selected_stat,
        "pids_peak": pids,
    }


def process_tree_rss_bytes(session_id: int, root_pid: int) -> int:
    total = 0
    proc = Path("/proc")
    try:
        entries = list(proc.iterdir())
    except OSError:
        return 0
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text(errors="replace")
            close = stat.rfind(")")
            if close < 0:
                continue
            fields = stat[close + 2 :].split()
            # state ppid pgrp session
            ppid = int(fields[1])
            session = int(fields[3])
        except (OSError, ValueError, IndexError):
            continue
        if session != session_id and int(entry.name) != root_pid and ppid != root_pid:
            continue
        try:
            statm = (entry / "statm").read_text(errors="replace").split()
            rss_pages = int(statm[1])
        except (OSError, ValueError, IndexError):
            continue
        total += rss_pages * PAGE_SIZE
    return total


class TreeSampler(threading.Thread):
    def __init__(self, pid: int):
        super().__init__(daemon=True)
        self.pid = pid
        self.stop_event = threading.Event()
        self.peak = 0
        self.samples = 0

    def run(self) -> None:
        while not self.stop_event.is_set():
            rss = process_tree_rss_bytes(self.pid, self.pid)
            if rss > self.peak:
                self.peak = rss
            self.samples += 1
            self.stop_event.wait(0.01)

    def finish(self) -> tuple[int, int]:
        self.stop_event.set()
        self.join(timeout=2.0)
        return self.peak, self.samples


def write_result(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", required=True)
    parser.add_argument("--stdout", required=True)
    parser.add_argument("--stderr", required=True)
    parser.add_argument("--timeout", type=float, required=True)
    parser.add_argument("--cwd", default=None)
    parser.add_argument("--stdin", default=None)
    parser.add_argument("--cgroup-mode", action="store_true")
    parser.add_argument("--no-sampler", action="store_true")
    parser.add_argument("--affinity", default=None, help="pin the measured child to this CPU list")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("a command is required after --")

    result_path = Path(args.result)
    stdout_path = Path(args.stdout)
    stderr_path = Path(args.stderr)
    stdout_path.parent.mkdir(parents=True, exist_ok=True)
    stderr_path.parent.mkdir(parents=True, exist_ok=True)

    cg = cgroup_dir() if args.cgroup_mode else None
    cpu_before = read_cpu_ns(cg) if args.cgroup_mode else (None, None, None)

    env = os.environ.copy()
    env.pop("LZCC_BENCH_CGROUP", None)

    direct_only = cg is None and args.no_sampler
    payload: dict[str, object] = {
        "measurement_method": "cgroup_v2" if cg is not None else ("direct" if direct_only else "process_tree"),
        "command": command,
        "cwd": args.cwd,
        "timed_out": False,
        "exit_code": None,
        "signal": None,
        "wall_ns": None,
        "cpu_user_ns": None,
        "cpu_system_ns": None,
        "cpu_usage_ns": None,
        "max_rss_bytes": 0,
        "rusage_max_rss_bytes": None,
        "tree_rss_peak_bytes": None,
        "tree_rss_samples": 0,
        "error": None,
    }
    if cg is not None:
        payload["cgroup_path"] = str(cg)

    proc = None
    sampler = None
    stdin_handle = None
    try:
        stdin = None
        if args.stdin:
            stdin_handle = open(args.stdin, "rb")
            stdin = stdin_handle
        affinity = None
        if args.affinity:
            affinity = parse_cpu_list(args.affinity)
        def pin_child():
            if affinity is not None:
                os.sched_setaffinity(0, affinity)
        with stdout_path.open("wb") as out, stderr_path.open("wb") as err:
            start = time.monotonic_ns()
            try:
                proc = subprocess.Popen(
                    command,
                    cwd=args.cwd,
                    stdin=stdin,
                    stdout=out,
                    stderr=err,
                    env=env,
                    start_new_session=True,
                    preexec_fn=pin_child,
                )
            except OSError as exc:
                payload["error"] = str(exc)
                payload["exit_code"] = 127
                payload["wall_ns"] = time.monotonic_ns() - start
                write_result(result_path, payload)
                return 127

            if cg is None and not direct_only:
                sampler = TreeSampler(proc.pid)
                sampler.start()

            try:
                returncode = proc.wait(timeout=args.timeout)
            except subprocess.TimeoutExpired:
                payload["timed_out"] = True
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                try:
                    returncode = proc.wait(timeout=10.0)
                except Exception:
                    returncode = None
            payload["wall_ns"] = time.monotonic_ns() - start

            if sampler is not None:
                tree_peak, tree_samples = sampler.finish()
                payload["tree_rss_peak_bytes"] = tree_peak
                payload["tree_rss_samples"] = tree_samples

            if returncode is not None:
                if returncode < 0:
                    payload["signal"] = -returncode
                else:
                    payload["exit_code"] = returncode

            try:
                usage = resource.getrusage(resource.RUSAGE_CHILDREN)
                payload["rusage_max_rss_bytes"] = usage.ru_maxrss * (1024 if sys.platform != "darwin" else 1)
                payload["rusage_cpu_user_ns"] = int(usage.ru_utime * 1e9)
                payload["rusage_cpu_system_ns"] = int(usage.ru_stime * 1e9)
            except Exception:
                pass

            if cg is not None:
                snapshot = read_cgroup_snapshot(cg)
                payload.update(snapshot)
                cpu_after = read_cpu_ns(cg)
                for index, name in ((0, "cpu_usage_ns"), (1, "cpu_user_ns"), (2, "cpu_system_ns")):
                    before = cpu_before[index]
                    after = cpu_after[index]
                    if before is not None and after is not None:
                        payload[name] = max(0, after - before)
                peak = payload.get("memory_peak_bytes")
                if isinstance(peak, int):
                    payload["max_rss_bytes"] = peak
            else:
                rusage_peak = payload.get("rusage_max_rss_bytes")
                tree_peak = payload.get("tree_rss_peak_bytes")
                candidates = [x for x in (rusage_peak, tree_peak) if isinstance(x, int)]
                payload["max_rss_bytes"] = max(candidates) if candidates else 0
                payload["cpu_user_ns"] = payload.get("rusage_cpu_user_ns")
                payload["cpu_system_ns"] = payload.get("rusage_cpu_system_ns")
                if payload["cpu_user_ns"] is not None and payload["cpu_system_ns"] is not None:
                    payload["cpu_usage_ns"] = payload["cpu_user_ns"] + payload["cpu_system_ns"]
    finally:
        if sampler is not None and sampler.is_alive():
            sampler.finish()
        if stdin_handle is not None:
            stdin_handle.close()

    write_result(result_path, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
