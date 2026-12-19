"""Print installed versions and run the local research environment smoke tests."""

import sqlite3
import subprocess
import sys
import tomllib
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    dependencies = project["project"]["dependencies"] + project["dependency-groups"]["dev"]
    print(f"Python {sys.version.split()[0]}", flush=True)
    for dependency in dependencies:
        name = dependency.split("==", 1)[0]
        print(f"{name} {version(name)}", flush=True)
    print(f"SQLite (Python) {sqlite3.sqlite_version}", flush=True)
    print(f"cuDNN (wheel) {version('nvidia-cudnn-cu12')}", flush=True)

    commands = [
        ["uv", "--version"],
        ["nvcc", "--version"],
        ["ffmpeg", "-version"],
        ["colmap", "-h"],
        ["sqlite3", "--version"],
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,compute_cap", "--format=csv"],
    ]
    for command in commands:
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        lines = result.stdout.splitlines()
        if command[0] in {"ffmpeg", "colmap"}:
            lines = lines[:2 if command[0] == "colmap" else 1]
        print("\n".join(lines), flush=True)

    return subprocess.call(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-v"],
        cwd=ROOT,
    )


if __name__ == "__main__":
    raise SystemExit(main())
