"""examples/demo_oq JAR analysis: the manifest's jar_analysis assets, the seed list and the committed
JARs agree (file seeded and pinned, Main-Class = main_class, Java 17 bytecode), and every demo notebook
that reads :min_cell_size has a jobs[] default. Offline (reads files only)."""
from __future__ import annotations

import hashlib
import json
import pathlib
import struct
import zipfile

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
EX = ROOT / "examples" / "demo_oq"
SEED = EX / "seed"


@pytest.fixture(scope="module")
def manifest() -> dict:
    return yaml.safe_load((EX / "cleanroom.yml").read_text())


@pytest.fixture(scope="module")
def seed_files() -> list[dict]:
    return json.loads((SEED / "seed_files.json").read_text())["files"]


def _jar_analyses(m: dict) -> list[dict]:
    return [a for a in m.get("assets") or [] if a["type"] == "jar_analysis"]


def _class_major(jar: zipfile.ZipFile, main_class: str) -> int:
    data = jar.read(main_class.replace(".", "/") + ".class")
    assert data[:4] == b"\xca\xfe\xba\xbe", "not a class file"
    return struct.unpack(">H", data[6:8])[0]


def test_demo_has_a_jar_analysis(manifest):
    names = [a["name"] for a in _jar_analyses(manifest)]
    assert names == ["cohort_stats"]


def test_jar_analysis_is_seeded_pinned_and_runnable(manifest, seed_files):
    for a in _jar_analyses(manifest):
        fname = pathlib.PurePosixPath(a["volume_path"]).name
        vol = ".".join(a["volume_path"].split("/")[3:5])  # /Volumes/${catalog}/<schema>/<volume>/<file>
        entries = [f for f in seed_files if pathlib.PurePosixPath(f["source"]).name == fname]
        assert len(entries) == 1, f"{fname}: not in seed_files.json exactly once"
        entry = entries[0]
        assert entry["volume"] == vol, f"{fname}: seeded into {entry['volume']}, manifest reads {vol}"
        path = SEED / entry["source"]
        assert entry.get("sha256") == hashlib.sha256(path.read_bytes()).hexdigest(), f"{fname}: pin mismatch"
        with zipfile.ZipFile(path) as jar:
            mf = jar.read("META-INF/MANIFEST.MF").decode()
            assert f"Main-Class: {a['main_class']}" in mf, f"{fname}: Main-Class is not {a['main_class']}"
            assert _class_major(jar, a["main_class"]) == 61, f"{fname}: not Java 17 bytecode"
            assert not any(n.startswith("org/apache/spark/") for n in jar.namelist()), "Spark classes packaged"
        assert a["environment_version"] == "4-scala-preview"
        assert a["runners"] == ["partner_a"]


def test_jar_analysis_source_matches_manifest(manifest):
    src = (EX / "jar_analysis" / "src" / "main" / "java" / "com" / "databricks" / "crsdk" / "demo"
           / "CohortStats.java").read_text()
    (a,) = _jar_analyses(manifest)
    pkg, cls = a["main_class"].rsplit(".", 1)
    assert f"package {pkg};" in src and f"class {cls}" in src
    version = pathlib.PurePosixPath(a["volume_path"]).stem.rsplit("-", 1)[1]
    assert f'VERSION = "{version}"' in src, "bump CohortStats.VERSION with the JAR file name"
    build = (EX / "jar_analysis" / "build.sh").read_text()
    assert f'VERSION="{version}"' in build and f'MAIN_CLASS="{a["main_class"]}"' in build


@pytest.mark.parametrize("notebook", ["overlap", "jar_greet"])
def test_min_cell_size_notebooks_have_a_default(manifest, notebook):
    job = next((j for j in manifest.get("jobs") or [] if j.get("notebook") == notebook), None)
    assert job is not None, f"{notebook}: no jobs[] entry"
    assert (job.get("parameters") or {}).get("min_cell_size") == "11"
