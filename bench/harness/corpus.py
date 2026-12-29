"""Pinned application corpus download and extraction."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tarfile
import tempfile
import urllib.request
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import util


@dataclass
class CorpusApp:
    name: str
    version: str
    root: Path
    spec: dict[str, Any]


def _safe_member_path(destination: Path, member_name: str) -> Path:
    target = (destination / member_name).resolve()
    if destination.resolve() not in target.parents and target != destination.resolve():
        raise ValueError(f"archive member escapes destination: {member_name!r}")
    return target


def _extract_archive(archive: Path, kind: str, destination: Path) -> None:
    if kind in {"tar.gz", "tgz"}:
        with tarfile.open(archive, "r:gz") as handle:
            members = handle.getmembers()
            for member in members:
                _safe_member_path(destination, member.name)
            handle.extractall(destination, members=members)
        return
    if kind == "zip":
        with zipfile.ZipFile(archive) as handle:
            for name in handle.namelist():
                _safe_member_path(destination, name)
            handle.extractall(destination)
        return
    raise ValueError(f"unsupported archive type: {kind!r}")


def _download(url: str, destination: Path, timeout: float = 120.0) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "lzcc-tests-bench/1"})
    with urllib.request.urlopen(request, timeout=timeout) as response, destination.open("wb") as out:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)


def _verify(path: Path, expected_sha: str) -> None:
    actual = util.sha256_file(path)
    if actual.lower() != expected_sha.lower():
        raise ValueError(f"checksum mismatch for {path.name}: expected {expected_sha}, got {actual}")


def load_corpus(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != "lzcc-tests-bench-corpus/1":
        raise ValueError(f"unsupported corpus schema in {path}: {data.get('schema')!r}")
    return data["apps"]


def ensure_app(name: str, *, manifest_path: Path, cache_dir: Path, fetch: bool = True) -> CorpusApp:
    apps = load_corpus(manifest_path)
    if name not in apps:
        raise KeyError(f"unknown corpus application {name!r}")
    spec = apps[name]
    app_dir = cache_dir / "apps" / name
    marker_path = cache_dir / "metadata" / f"{name}.json"
    expected_marker = {
        "name": name,
        "version": spec.get("version"),
        "sha256": spec.get("sha256"),
        "files": {k: v.get("sha256") for k, v in spec.get("files", {}).items()},
    }
    if app_dir.exists() and marker_path.exists():
        try:
            marker = json.loads(marker_path.read_text(encoding="utf-8"))
            if marker == expected_marker and app_dir.exists():
                return CorpusApp(name, str(spec.get("version", "")), app_dir.resolve(), spec)
        except (OSError, json.JSONDecodeError):
            pass
    if not fetch:
        raise FileNotFoundError(
            f"corpus application {name!r} is not present in {cache_dir} and fetching is disabled"
        )

    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp_root = cache_dir / "tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f"{name}-", dir=str(tmp_root)))
    try:
        if "files" in spec:
            for rel, file_spec in spec["files"].items():
                target = _safe_member_path(stage, rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                _download(file_spec["url"], target)
                _verify(target, file_spec["sha256"])
            extracted_root = stage / spec.get("root", ".")
        else:
            archive = stage / ("payload." + str(spec.get("archive", "tar.gz")).replace("/", "_"))
            _download(spec["url"], archive)
            _verify(archive, spec["sha256"])
            extract_dir = stage / "extract"
            extract_dir.mkdir()
            _extract_archive(archive, spec.get("archive", "tar.gz"), extract_dir)
            extracted_root = extract_dir / spec.get("root", ".")
        if not extracted_root.exists():
            raise FileNotFoundError(f"corpus root {extracted_root} does not exist after extraction")

        app_parent = app_dir.parent
        app_parent.mkdir(parents=True, exist_ok=True)
        if app_dir.exists():
            shutil.rmtree(app_dir)
        shutil.move(str(extracted_root), str(app_dir))
        marker_path.parent.mkdir(parents=True, exist_ok=True)
        marker_path.write_text(json.dumps(expected_marker, indent=2) + "\n", encoding="utf-8")
    finally:
        shutil.rmtree(stage, ignore_errors=True)

    root = app_dir.resolve()
    return CorpusApp(name, str(spec.get("version", "")), root, spec)
