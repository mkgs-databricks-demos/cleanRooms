"""examples/demo_oq is self-contained: every data asset and file its manifests and notebooks use is
created by examples/demo_oq/seed, and the seeded JAR matches its pin. Offline (reads files only)."""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
EX = ROOT / "examples" / "demo_oq"
SEED = EX / "seed"
TYPE_SQL = {"table": "TABLE", "view": "VIEW", "volume": "VOLUME"}


def _yaml(path: pathlib.Path) -> dict:
    return yaml.safe_load(path.read_text())


def _notebook_source(path: pathlib.Path) -> str:
    """Source text of a notebook; the Git folder may store foo.ipynb as foo."""
    for p in (path, path.with_suffix("")):
        if p.is_file():
            text = p.read_text()
            try:
                return "\n".join("".join(c.get("source", "")) for c in json.loads(text)["cells"])
            except (ValueError, KeyError):
                return text
    raise FileNotFoundError(path)


def created_objects(creator_sql: str, partner_sql: str) -> dict[str, set[tuple[str, str]]]:
    """{side: {(type, schema.name)}} for every CREATE ... IF NOT EXISTS in the seeds."""
    creator = {(t, n) for t, n in re.findall(r"CREATE (TABLE|VIEW|VOLUME) IF NOT EXISTS `\{catalog\}`\.(\w+\.\w+)", creator_sql)}
    partner = {(t, n) for t, n in re.findall(r"CREATE (TABLE|VIEW|VOLUME) IF NOT EXISTS IDENTIFIER\(:catalog \|\| '\.(\w+\.\w+)'\)", partner_sql)}
    return {"creator": creator, "partner_a": partner}


def seeded_files(files: list[dict]) -> set[tuple[str, str]]:
    """{(schema.volume, file name)} the creator seed copies."""
    return {(f["volume"], pathlib.PurePosixPath(f["source"]).name) for f in files}


def uncovered(manifest: dict, partner: dict, notebooks: dict[str, str], created: dict, files: set) -> list[str]:
    """Everything demo_oq uses that no seed creates."""
    out = []
    for side, doc in (("creator", manifest), ("partner_a", partner)):
        for a in doc.get("assets") or []:
            if a["type"] in TYPE_SQL:
                name = a["local_name"].split(".", 1)[1]
                if (TYPE_SQL[a["type"]], name) not in created[side]:
                    out.append(f"{side} {a['type']} {name}: declared in a manifest, not created by a seed")
    names = {side: {n for _, n in objs} for side, objs in created.items()}
    for nb, src in notebooks.items():
        for side, schema, obj in re.findall(r"(?<![/\w])(creator|partner_a)\.(\w+)\.(\w+)", src):
            if f"{schema}.{obj}" not in names[side]:
                out.append(f"{nb}: reads {side}.{schema}.{obj}, not created by a seed")
        for side, schema, vol, fname in re.findall(r"/Volumes/(creator|partner_a)/(\w+)/(\w+)/([\w.\-]+\.\w+)", src):
            if (f"{schema}.{vol}", fname) not in files:
                out.append(f"{nb}: uses /Volumes/{side}/{schema}/{vol}/{fname}, not copied by the seed")
    for a in manifest.get("assets") or []:
        for udf in a.get("jar_udfs") or []:
            vol = udf["volume"].split(".", 1)[1]
            if (vol, udf["jar"]) not in files:
                out.append(f"jar_udfs {udf['jar']} in {vol}: not copied by the seed")
    return out


@pytest.fixture(scope="module")
def inputs():
    manifest = _yaml(EX / "cleanroom.yml")
    partner = _yaml(EX / "partner_a.collaborator.yml")
    notebooks = {a["path"]: _notebook_source((EX / a["path"]).resolve())
                 for a in manifest["assets"] if a["type"] == "notebook"}
    created = created_objects((SEED / "creator_seed.sql").read_text(), (SEED / "partner_a_seed.sql").read_text())
    files = json.loads((SEED / "seed_files.json").read_text())["files"]
    return manifest, partner, notebooks, created, files


def test_every_used_asset_and_file_is_seeded(inputs):
    manifest, partner, notebooks, created, files = inputs
    assert len(notebooks) == 3
    assert uncovered(manifest, partner, notebooks, created, seeded_files(files)) == []


def test_detects_a_missing_seed(inputs):
    manifest, partner, notebooks, created, files = inputs
    no_ref = {**created, "partner_a": set()}
    problems = uncovered(manifest, partner, notebooks, no_ref, seeded_files(files))
    assert any("partner_a table study.reference_features" in p for p in problems)
    assert any("overlap" in p and "partner_a.study.reference_features" in p for p in problems)
    no_jar = seeded_files([f for f in files if not f["source"].endswith(".jar")])
    assert any("crsdk-spike-udf-1.0.0.jar" in p for p in uncovered(manifest, partner, notebooks, created, no_jar))


def test_seed_files_exist_and_match_pins(inputs):
    manifest, _, _, created, files = inputs
    pins = {u["jar"]: u["sha256"] for a in manifest["assets"] for u in a.get("jar_udfs") or []}
    volumes = {n for t, n in created["creator"] if t == "VOLUME"}
    for f in files:
        src = (SEED / f["source"]).resolve()
        assert src.is_file(), src
        assert f["volume"] in volumes, f
        digest = hashlib.sha256(src.read_bytes()).hexdigest()
        if "sha256" in f:
            assert digest == f["sha256"], src
        if src.name in pins:
            assert digest == pins[src.name] == f.get("sha256"), src
    assert set(pins) <= {pathlib.PurePosixPath(f["source"]).name for f in files}


def test_reference_csvs_have_rows():
    for name in ("site_reference.csv", "lab_reference_ranges.csv"):
        lines = (SEED / "data" / name).read_text().splitlines()
        assert len(lines) >= 2 and "," in lines[0], name


def test_seeds_are_idempotent_and_never_replace():
    for name in ("creator_seed.sql", "partner_a_seed.sql"):
        sql = (SEED / name).read_text()
        assert "CREATE OR REPLACE" not in sql.upper() and "DROP " not in sql.upper(), name
        creates = [l for l in sql.splitlines() if l.lstrip().upper().startswith("CREATE ")]
        assert creates, name
        assert all(" IF NOT EXISTS " in l.upper() for l in creates), (name, creates)
