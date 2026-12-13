"""Session 25 (R6): residency.json in the evidence pack and the summary.md data residency section. Offline.

The live room is session 02's recorded room (tests/fixtures/live/room_with_assets.json, aws/us-east-1),
renamed to the example room. The manifest is examples/two_party_approval/cleanroom.yml raised to schema 1.3
with a data_residency block (written to tmp_path; the example itself stays 1.2).
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import pathlib
import re
import socket
from datetime import datetime, timezone

import pytest
import yaml
from databricks.sdk.errors import NotFound

from cleanroomsdk.context import RunContext
from cleanroomsdk.evidence import ARTIFACT_NAMES, LocalEvidenceStore, write_pack
from cleanroomsdk.evidence import exporters as ex
from cleanroomsdk.evidence import pack as pk
from cleanroomsdk.manifest import load_manifest, load_region_catalogue
from cleanroomsdk.manifest import preflight as pf

ROOT = pathlib.Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "two_party_approval" / "cleanroom.yml"
FIXTURE = ROOT / "tests" / "fixtures" / "live" / "room_with_assets.json"
GOLDEN = ROOT / "tests" / "golden" / "evidence_summary_residency.md"
U = "owner@example.com"
VARS = dict(room_name="example", regulated=False, expected_compliance_standards=[], owner_principal=U,
            approver_principal=U, runner_principal=U, reviewer_principal=U, browser_principal=U,
            partner_a_global_metastore_id="aws:us-east-1:11111111-1111-1111-1111-111111111111",
            partner_a_workspace_id=1234567890123456, partner_a_email="steward@partner-a.example.com")
RUN_ID = "20261213T120000Z-res001"
NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=timezone.utc)
RESIDENCY = {"regime": "hipaa", "zone": "us", "contributors": {"creator": "us", "partner_a": "us"},
             "allow_gpu_cross_geo": False}


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def guard(*a, **k):
        raise RuntimeError("network access in a unit test")
    monkeypatch.setattr(socket.socket, "connect", guard)


@pytest.fixture(autouse=True)
def _fallback_codes(monkeypatch):
    """Tests pin the fallback (P10+) unless they publish RESIDENCY_CHECKS themselves."""
    monkeypatch.delattr(pf, "RESIDENCY_CHECKS", raising=False)


def _manifest(tmp_path, residency=RESIDENCY, version="1.3"):
    d = yaml.safe_load(EXAMPLE.read_text())
    d["schema_version"] = version
    if residency is not None:
        d["data_residency"] = copy.deepcopy(residency)
    p = tmp_path / "manifest" / "cleanroom.yml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(d, sort_keys=False))
    return load_manifest(p, VARS, env="dev", catalog="hls_fde_dev")


def _live(region=None, partner_metastore=None) -> dict:
    d = json.loads(FIXTURE.read_text())
    room = d["room"]
    room["name"] = "example"
    info = room["remote_detailed_info"]
    if region:
        info["region"] = region
    for c in info["collaborators"]:
        if c["collaborator_alias"] == "partner_self":
            c["collaborator_alias"] = "partner_a"
            if partner_metastore:
                c["global_metastore_id"] = partner_metastore
    return {"room": room, "assets": d["assets"], "rules": d["rules"], "grants": d["grants"], "runs": []}


class _NS:
    def __init__(self, **fns):
        self.__dict__.update(fns)


class FakeW:
    def __init__(self, live: dict | None):
        self.live = live

        def get_room(name):
            if self.live is None:
                raise NotFound("no such clean room")
            return copy.deepcopy(self.live["room"])

        def get_asset(room, asset_type, name):
            return next(copy.deepcopy(a) for a in self.live["assets"] if a["name"] == name)

        self.clean_rooms = _NS(get=get_room)
        self.clean_room_assets = _NS(list=lambda room: copy.deepcopy(self.live["assets"]), get=get_asset)
        self.clean_room_auto_approval_rules = _NS(list=lambda room: copy.deepcopy(self.live["rules"]))
        self.clean_room_task_runs = _NS(list_clean_room_task_runs_handler=lambda room: copy.deepcopy(self.live["runs"]))
        self.clean_room_asset_revisions = _NS(list=lambda room, t, name: [{"name": name, "notebook": {"etag": "e1"}}])
        self.grants = _NS(get=lambda t, n, **kw: copy.deepcopy(self.live["grants"]))


def _ctx(w):
    return RunContext(target="dev", catalog="hls_fde_dev", room="example", run_id=RUN_ID, client_factory=lambda: w)


def _pack(tmp_path, manifest, w, *, preflight_report=None, **kw):
    store = LocalEvidenceStore(tmp_path / "vol")
    ctx = _ctx(w)
    if preflight_report is not None:
        store.write_bytes(f"{ctx.runs_path(RUN_ID)}/preflight_report.json", ex.json_bytes(preflight_report))
    kw.setdefault("parquet_encoder", lambda rows: json.dumps(rows, sort_keys=True, default=str).encode())
    res = write_pack(ctx, manifest, "example", RUN_ID, store=store, now=NOW, **kw)
    return res, tmp_path / "vol" / res.path.lstrip("/")


def _report(checks, findings):
    return {"ok": not any(f["severity"] == "error" for f in findings), "checks": checks, "findings": findings}


# --------------------------------------------------------------------------- not declared
def test_no_residency_json_without_data_residency(tmp_path):
    res, folder = _pack(tmp_path, _manifest(tmp_path, residency=None, version="1.2"), FakeW(_live()))
    assert [a.name for a in res.artifacts] == list(ARTIFACT_NAMES)
    assert not (folder / "residency.json").exists()
    summary = (folder / "summary.md").read_text()
    assert "## Data residency" in summary and "* Not declared:" in summary


# --------------------------------------------------------------------------- declared, live room
def test_residency_json_written_hashed_and_listed(tmp_path):
    res, folder = _pack(tmp_path, _manifest(tmp_path), FakeW(_live()))
    names = [a.name for a in res.artifacts]
    assert names == list(ARTIFACT_NAMES) + ["residency.json"]
    data = (folder / "residency.json").read_bytes()
    assert hashlib.sha256(data).hexdigest() == res.hashes["residency.json"]
    summary = (folder / "summary.md").read_text()
    row = next(line for line in summary.splitlines() if line.startswith("| `residency.json` |"))
    assert res.hashes["residency.json"] in row and "present" in row

    doc = json.loads(data)
    cat = load_region_catalogue()
    assert doc["declared"] == {**RESIDENCY, "notes": None}
    assert doc["catalogue"] == {"version": cat.version, "verified_on": cat.verified_on}
    assert doc["room"] == {"cloud": "aws", "region": "us-east-1", "source": "live", "manifest_cloud": "aws",
                           "manifest_region": "us-east-1", "zone": "us", "central": True, "allowed": True}
    by = {c["alias"]: c for c in doc["collaborators"]}
    assert set(by) == {"creator", "partner_a"}
    assert by["partner_a"] == {"alias": "partner_a", "cloud": "aws", "region": "us-east-1", "source": "live",
                               "zone": "us", "declared_zone": "us", "zone_matches_declared": True}
    assert doc["preflight"] == {"source": None, "reason": "preflight was not run for this run", "checks": [],
                                "findings": []}
    assert doc["flags"] == []


def test_residency_json_is_deterministic(tmp_path):
    a, fa = _pack(tmp_path / "a", _manifest(tmp_path / "a"), FakeW(_live()))
    b, fb = _pack(tmp_path / "b", _manifest(tmp_path / "b"), FakeW(_live()))
    assert (fa / "residency.json").read_bytes() == (fb / "residency.json").read_bytes()
    assert a.hashes["residency.json"] == b.hashes["residency.json"]


def test_flags_room_outside_zone_and_contributor_mismatch(tmp_path):
    residency = {**RESIDENCY, "regime": "gdpr", "zone": "eu", "contributors": {"creator": "eu", "partner_a": "eu"}}
    live = _live(partner_metastore="aws:eu-west-2:22222222-2222-2222-2222-222222222222")
    res, folder = _pack(tmp_path, _manifest(tmp_path, residency), FakeW(live))
    doc = json.loads((folder / "residency.json").read_text())
    assert doc["room"]["allowed"] is False and doc["room"]["zone"] == "us"
    by = {c["alias"]: c for c in doc["collaborators"]}
    assert by["partner_a"]["region"] == "eu-west-2" and by["partner_a"]["zone"] == "other"
    assert by["partner_a"]["zone_matches_declared"] is False and by["creator"]["zone_matches_declared"] is False
    assert "room region aws/us-east-1 is not allowed by data_residency zone eu" in doc["flags"]
    assert any(f.startswith("collaborator partner_a region aws/eu-west-2 is in zone other") for f in doc["flags"])
    summary = (folder / "summary.md").read_text()
    assert "* FLAG room region aws/us-east-1 is not allowed by data_residency zone eu" in summary


def test_flags_live_region_differs_from_manifest(tmp_path):
    _, folder = _pack(tmp_path, _manifest(tmp_path, {**RESIDENCY, "zone": "any"}), FakeW(_live(region="us-west-2")))
    doc = json.loads((folder / "residency.json").read_text())
    assert doc["room"]["region"] == "us-west-2" and doc["room"]["manifest_region"] == "us-east-1"
    assert doc["room"]["allowed"] is True
    assert doc["flags"] == ["live room region aws/us-west-2 differs from the manifest aws/us-east-1"]


def test_explicit_region_list_zone(tmp_path):
    _, folder = _pack(tmp_path, _manifest(tmp_path, {**RESIDENCY, "zone": ["us-east-2"]}), FakeW(_live()))
    doc = json.loads((folder / "residency.json").read_text())
    assert doc["declared"]["zone"] == ["us-east-2"] and doc["room"]["allowed"] is False
    assert "* Declared: zone `us-east-2`" in (folder / "summary.md").read_text()


def test_room_missing_uses_manifest_regions(tmp_path):
    res, folder = _pack(tmp_path, _manifest(tmp_path), FakeW(None))
    doc = json.loads((folder / "residency.json").read_text())
    assert doc["room"]["source"] == "manifest" and doc["room"]["region"] == "us-east-1"
    assert [(c["alias"], c["source"], c["region"]) for c in doc["collaborators"]] == [
        ("creator", "manifest", "us-east-1"), ("partner_a", "manifest", "us-east-1")]
    assert doc["flags"] == []


# --------------------------------------------------------------------------- residency preflight results
REPORT = _report(
    checks=[{"code": "P04", "title": "Central room region is supported", "result": "pass"},
            {"code": "P10", "title": "Room and collaborator regions match data_residency", "result": "fail"},
            {"code": "P11", "title": "Volume storage in the room cloud and region", "result": "pass"}],
    findings=[{"code": "P10", "severity": "error", "message": "partner_a metastore region eu-west-2 is outside zone us",
               "path": "data_residency.zone", "hint": ""},
              {"code": "P04", "severity": "warning", "message": "unrelated", "path": "", "hint": ""}])


def test_residency_preflight_results_from_runs_folder(tmp_path):
    res, folder = _pack(tmp_path, _manifest(tmp_path), FakeW(_live()), preflight_report=REPORT)
    doc = json.loads((folder / "residency.json").read_text())
    p = doc["preflight"]
    assert p["source"] == "preflight_report.json" and p["reason"] == ""
    assert [c["code"] for c in p["checks"]] == ["P10", "P11"]
    assert [f["code"] for f in p["findings"]] == ["P10"]
    assert doc["flags"] == ["preflight P10 error: partner_a metastore region eu-west-2 is outside zone us"]
    summary = (folder / "summary.md").read_text()
    assert "* Residency preflight: P10 fail, P11 pass" in summary


def test_published_residency_checks_win(tmp_path, monkeypatch):
    monkeypatch.setattr(pf, "RESIDENCY_CHECKS", ("P11",), raising=False)
    _, folder = _pack(tmp_path, _manifest(tmp_path), FakeW(_live()), preflight_report=REPORT)
    p = json.loads((folder / "residency.json").read_text())["preflight"]
    assert [c["code"] for c in p["checks"]] == ["P11"] and p["findings"] == []


def test_preflight_without_residency_checks(tmp_path):
    report = _report(checks=[{"code": "P04", "title": "t", "result": "pass"}], findings=[])
    _, folder = _pack(tmp_path, _manifest(tmp_path), FakeW(_live()), preflight_report=report)
    p = json.loads((folder / "residency.json").read_text())["preflight"]
    assert p["reason"] == "the preflight report has no residency checks" and p["checks"] == []


def test_build_residency_none_without_block(tmp_path):
    assert pk.build_residency(_manifest(tmp_path, residency=None, version="1.2"), None, None) is None


# --------------------------------------------------------------------------- golden
def test_golden_residency_summary(tmp_path):
    _, folder = _pack(tmp_path, _manifest(tmp_path), FakeW(_live()), preflight_report=REPORT)
    text = (folder / "summary.md").read_text()
    masked = re.sub(r"[0-9a-f]{64}", "<sha256>", text)
    masked = re.sub(r"(\| `<sha256>` \| )\d+( \|)", r"\1<bytes>\2", masked)
    cat = load_region_catalogue()
    masked = masked.replace(f"`{cat.version}` (verified {cat.verified_on})", "`<catalogue>` (verified <date>)")
    if os.environ.get("CRSDK_UPDATE_GOLDEN"):
        GOLDEN.write_text(masked)
    assert masked == GOLDEN.read_text()
