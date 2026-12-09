"""Contract test: non-Python package data under src/cleanroomsdk/ ships in the wheel.

Builds the wheel into a /tmp directory (never into the repo) and inspects its file list.
Offline when hatchling is already installed (no build isolation); otherwise pip fetches
hatchling for an isolated build.
"""
from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import sys
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
PKG = ROOT / "src" / "cleanroomsdk"
DATA_SUFFIXES = (".ipynb", ".json", ".yml")


def _build_wheel(out_dir: str) -> pathlib.Path:
    cmd = [sys.executable, "-m", "pip", "wheel", "--no-deps", "-q", "-w", out_dir, str(ROOT)]
    if importlib.util.find_spec("hatchling") is not None:
        cmd.insert(5, "--no-build-isolation")
    subprocess.run(cmd, check=True)
    wheels = list(pathlib.Path(out_dir).glob("cleanroomsdk-*.whl"))
    assert len(wheels) == 1, f"expected one wheel, got {wheels}"
    return wheels[0]


def test_wheel_contains_package_data():
    with tempfile.TemporaryDirectory(dir="/tmp") as out:
        with zipfile.ZipFile(_build_wheel(out)) as zf:
            names = set(zf.namelist())
    assert "cleanroomsdk/manifest/schema/cleanroom.schema.json" in names
    # Every data file present in the source tree today must ship (kit templates, probe notebooks,
    # collaborator schema land in later sessions and are covered by the same patterns).
    expected = {
        "cleanroomsdk/" + p.relative_to(PKG).as_posix()
        for p in PKG.rglob("*")
        if p.is_file() and p.suffix in DATA_SUFFIXES and "__pycache__" not in p.parts
    }
    missing = expected - names
    assert not missing, f"package data missing from wheel: {sorted(missing)}"
