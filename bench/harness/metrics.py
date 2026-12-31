"""Resource measurement backend for compile and run commands."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

from . import util


MEASURE_SCRIPT = Path(__file__).with_name("measure_child.py")


class MeasurementBackend:
    def __init__(
        self,
        work_dir: Path,
        *,
        prefer_cgroup: bool = True,
        memory_cap_bytes: int | None = None,
    ) -> None:
        self.work_dir = work_dir
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.result_dir = self.work_dir / ".measure"
        self.result_dir.mkdir(parents=True, exist_ok=True)
        self.memory_cap_bytes = memory_cap_bytes
        self.systemd_run = shutil.which("systemd-run") if prefer_cgroup else None
        self.method = "direct"
        self.probe_detail: dict[str, Any] = {}
        if prefer_cgroup:
            self._probe()

    def _probe(self) -> None:
        if not self.systemd_run:
            self.probe_detail = {"reason": "systemd-run not found"}
            return
        probe_dir = Path(tempfile.mkdtemp(prefix="probe-", dir=str(self.result_dir)))
        try:
            result = self.run(
                ["/bin/true"],
                cwd=probe_dir,
                timeout=10.0,
                stdout_path=probe_dir / "stdout",
                stderr_path=probe_dir / "stderr",
                force_method="systemd",
            )
            if result.get("measurement_method") == "cgroup_v2":
                self.method = "cgroup_v2"
                self.probe_detail = {
                    "systemd_run": self.systemd_run,
                    "cgroup_path": result.get("cgroup_path"),
                }
            else:
                self.probe_detail = {
                    "reason": "systemd-run scope did not provide a dedicated cgroup v2",
                    "observed_method": result.get("measurement_method"),
                }
        except Exception as exc:  # pragma: no cover - host-specific fallback
            self.probe_detail = {"reason": f"cgroup probe failed: {exc}"}
        finally:
            shutil.rmtree(probe_dir, ignore_errors=True)

    def _helper_argv(
        self,
        *,
        result_path: Path,
        stdout_path: Path,
        stderr_path: Path,
        timeout: float,
        cwd: Path,
        stdin_path: Path | None,
        cgroup_mode: bool,
        command: list[str],
        affinity: str | None = None,
    ) -> list[str]:
        argv = [
            sys.executable,
            str(MEASURE_SCRIPT),
            "--result",
            str(result_path),
            "--stdout",
            str(stdout_path),
            "--stderr",
            str(stderr_path),
            "--timeout",
            str(timeout),
            "--cwd",
            str(cwd),
        ]
        if stdin_path is not None:
            argv += ["--stdin", str(stdin_path)]
        if cgroup_mode:
            argv.append("--cgroup-mode")
        else:
            argv.append("--no-sampler")
        if affinity:
            argv += ["--affinity", affinity]
        argv.append("--")
        argv.extend(command)
        return argv

    def run(
        self,
        command: list[str],
        *,
        cwd: Path,
        timeout: float,
        stdout_path: Path,
        stderr_path: Path,
        stdin_path: Path | None = None,
        env: dict[str, str] | None = None,
        force_method: str | None = None,
        affinity: str | None = None,
    ) -> dict[str, Any]:
        stdout_path.parent.mkdir(parents=True, exist_ok=True)
        stderr_path.parent.mkdir(parents=True, exist_ok=True)
        result_path = self.result_dir / f"{uuid.uuid4().hex}.json"
        method = force_method or ("systemd" if self.method == "cgroup_v2" else "direct")
        cgroup_mode = method == "systemd"
        helper = self._helper_argv(
            result_path=result_path,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
            timeout=timeout,
            cwd=cwd,
            stdin_path=stdin_path,
            cgroup_mode=cgroup_mode,
            command=command,
            affinity=affinity,
        )
        child_env = os.environ.copy()
        if env:
            child_env.update(env)

        if method == "systemd":
            scope_args = [
                self.systemd_run or "systemd-run",
                "--user",
                "--scope",
                "-p",
                "MemoryAccounting=yes",
                "-p",
                "MemorySwapMax=0",
            ]
            if self.memory_cap_bytes:
                scope_args += ["-p", f"MemoryMax={self.memory_cap_bytes}"]
            wrapper = scope_args + ["--"] + helper
            try:
                subprocess.run(
                    wrapper,
                    cwd=str(cwd),
                    env=child_env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    timeout=timeout + 30.0,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                self._write_outer_timeout(result_path, "systemd-run wrapper timed out")
            if not result_path.exists():
                # If the scope could not be created, still produce a useful result.
                self._write_outer_timeout(result_path, "systemd-run produced no measurement result")
        else:
            try:
                subprocess.run(
                    helper,
                    cwd=str(cwd),
                    env=child_env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    timeout=timeout + 30.0,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                self._write_outer_timeout(result_path, "measurement helper timed out")

        try:
            payload = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            payload = {
                "measurement_method": "unavailable",
                "error": f"failed to read measurement result: {exc}",
                "timed_out": False,
                "exit_code": None,
                "signal": None,
                "wall_ns": None,
                "max_rss_bytes": 0,
            }
        finally:
            try:
                result_path.unlink()
            except OSError:
                pass

        payload["memory_cap_bytes"] = self.memory_cap_bytes
        payload["memory_cap_enforced"] = bool(method == "systemd" and self.memory_cap_bytes)
        payload["requested_method"] = "cgroup_v2" if method == "systemd" else "direct"
        return payload

    @staticmethod
    def _write_outer_timeout(result_path: Path, error: str) -> None:
        result_path.write_text(
            json.dumps(
                {
                    "measurement_method": "unavailable",
                    "timed_out": True,
                    "exit_code": None,
                    "signal": None,
                    "wall_ns": None,
                    "max_rss_bytes": 0,
                    "error": error,
                }
            ),
            encoding="utf-8",
        )
