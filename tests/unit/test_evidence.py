"""Session 13: evidence pack, status board and the evidence CLI contract (offline, fakes only)."""
from __future__ import annotations

import argparse
import copy
import dataclasses
import hashlib
import json
import os
import pathlib
import re
import socket
from datetime import datetime, timezone

import pytest
from databricks.sdk.errors import NotFound, PermissionDenied

from cleanroomsdk.context import RunContext
from cleanroomsdk.errors import ExitCode
from cleanroomsdk.evidence import (ARTIFACT_NAMES, EvidenceExistsError, LocalEvidenceStore, board_from,
                                   board_to_markdown, write_pack)
from cleanroomsdk.evidence import cli as ev_cli
from cleanroomsdk.evidence import exporters as ex
from cleanroomsdk.manifest import load_manifest
from cleanroomsdk.manifest.model import JarUdf

ROOT = pathlib.Path(__file__).resolve().parents[2]
EX = ROOT / "examples"
GOLDEN = ROOT / "tests" / "golden" / "evidence_summary.md"
FIXTURE = ROOT / "tests" / "fixtures" / "live" / "room_with_assets.json"
U = "matthew.giglia@databricks.com"
DEV_VARS = dict(room_name="example", regulated=False, expected_compliance_standards=[], owner_principal=U,
                approver_principal=U, runner_principal=U, reviewer_principal=U, browser_principal=U,
                partner_a_global_metastore_id="aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d",
                partner_a_workspace_id=7474657291520070, partner_a_email=U)
RUN_ID = "20261209T120000Z-abc123"
NOW = datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)
CENTRAL_ID = "0f7e1c2a-3b4d-4e5f-8a9b-c0d1e2f3a4b5"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def guard(*a, **k):
        raise RuntimeError("network access in a unit test")
    monkeypatch.setattr(socket.socket, "connect", guard)


@pytest.fixture
def manifest():
    return load_manifest(EX / "two_party_approval" / "cleanroom.yml", DEV_VARS, env="dev", catalog="hls_fde_dev")


# --------------------------------------------------------------------------- fakes
def _live() -> dict:
    """Session 02's recorded room, renamed to the example room, with partner_a self-invited and one
    partner asset (so partner_a has joined)."""
    d = json.loads(FIXTURE.read_text())
    room = d["room"]
    room["name"] = "example"
    for c in room["remote_detailed_info"]["collaborators"]:
        if c["collaborator_alias"] == "partner_self":
            c["collaborator_alias"] = "partner_a"
    room["access_restricted"] = "NO_RESTRICTION"
    assets = d["assets"]
    assets[0]["notebook"]["runner_collaborator_aliases"] = ["partner_a", "creator"]
    assets[0]["notebook"]["review_state"] = "PENDING"
    assets.append({"name": "partner_a.study.cohort", "asset_type": "TABLE", "clean_room_name": "example",
                   "owner_collaborator_alias": "partner_a", "status": "ACTIVE"})
    runs = [{"notebook_name": "overlap", "notebook_etag": assets[0]["notebook"]["etag"],
             "start_time": 1796809600000, "output_schema_name": "run_schema_1",
             "output_schema_expiration_time": 1799401600000,
             "notebook_job_run_state": {"life_cycle_state": "TERMINATED", "result_state": "SUCCESS"},
             "collaborator_job_run_info": {"collaborator_alias": "creator", "collaborator_job_run_id": 111,
                                           "collaborator_task_run_id": 112}}]
    return {"room": room, "assets": assets, "rules": d["rules"], "grants": d["grants"], "runs": runs}


class _NS:
    def __init__(self, **fns):
        self.__dict__.update(fns)


class FakeW:
    def __init__(self, live: dict | None):
        self.live = live
        self.calls: list[str] = []

        def get_room(name):
            self.calls.append("clean_rooms.get")
            if self.live is None:
                raise NotFound("no such clean room")
            return copy.deepcopy(self.live["room"])

        def get_asset(room, asset_type, name):
            return next(copy.deepcopy(a) for a in self.live["assets"] if a["name"] == name)

        self.clean_rooms = _NS(get=get_room)
        self.clean_room_assets = _NS(list=lambda room: copy.deepcopy(self.live["assets"]), get=get_asset)
        self.clean_room_auto_approval_rules = _NS(list=lambda room: copy.deepcopy(self.live["rules"]))
        self.clean_room_task_runs = _NS(list_clean_room_task_runs_handler=lambda room: copy.deepcopy(self.live["runs"]))
        self.clean_room_asset_revisions = _NS(
            list=lambda room, t, name: [{"name": name, "notebook": {"etag": "e1"}}])
        self.grants = _NS(get=lambda t, n, **kw: copy.deepcopy(self.live["grants"]))


def _ctx(w):
    return RunContext(target="dev", catalog="hls_fde_dev", room="example", run_id=RUN_ID, client_factory=lambda: w)


def _encoder(rows):
    return json.dumps(rows, sort_keys=True, default=str).encode()


def _sql_ok(stmt):
    if "clean_room_events" in stmt:
        return [{"event_type": "RUN_NOTEBOOK_STARTED", "central_clean_room_id": CENTRAL_ID,
                 "clean_room_notebook_run": {"job_run_id": "111"}}]
    return [{"service_name": "clean-room", "request_params": {"name": "example", "run_id": "999"}}]


def _sql_denied(stmt):
    raise PermissionDenied("User does not have SELECT on system.access")


def _pack(tmp_path, manifest, w, **kw):
    store = LocalEvidenceStore(tmp_path)
    kw.setdefault("parquet_encoder", _encoder)
    res = write_pack(_ctx(w), manifest, "example", RUN_ID, store=store, now=NOW, **kw)
    folder = tmp_path / res.path.lstrip("/")
    return res, folder, store


# --------------------------------------------------------------------------- complete pack
def test_complete_pack_from_fixtures(tmp_path, manifest):
    res, folder, _ = _pack(tmp_path, manifest, FakeW(_live()), sql=_sql_ok)
    assert res.path == f"/Volumes/hls_fde_dev/cleanrooms/example/evidence/{RUN_ID}"
    by = {a.name: a for a in res.artifacts}
    assert [a.name for a in res.artifacts] == list(ARTIFACT_NAMES)
    for name in ("manifest.resolved.yml", "room_snapshot.json", "assets.json", "revisions.json", "task_runs.json",
                 "grants.json", "events.parquet", "audit.parquet", "status_board.json"):
        assert by[name].status == ex.PRESENT, name
        assert (folder / name).read_bytes() == by[name].data
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == res.hashes[name]
    # skipped with reasons, not failed
    assert by["approval.json"].reason == "approval not required (dev policy)"
    assert by["verify_report.json"].reason == "verify not run for this run"
    assert by["jar_udfs.json"].status == ex.SKIPPED
    assert not (folder / "approval.json").exists()
    assets = json.loads((folder / "assets.json").read_text())["assets"]
    assert any(a.get("notebook", {}).get("etag") for a in assets)
    snap = json.loads((folder / "room_snapshot.json").read_text())
    assert len(snap["live_snapshot_sha256"]) == 64 and snap["room"]["access_restricted"] == "NO_RESTRICTION"


def test_summary_lists_every_artifact_with_hash(tmp_path, manifest):
    res, folder, _ = _pack(tmp_path, manifest, FakeW(_live()), sql=_sql_ok)
    summary = (folder / "summary.md").read_text()
    for a in res.artifacts:
        row = next(line for line in summary.splitlines() if line.startswith(f"| `{a.name}` |"))
        if a.status == ex.PRESENT:
            assert res.hashes[a.name] in row
        else:
            assert f"skipped: {a.reason}" in row
    assert set(ARTIFACT_NAMES) <= {m for m in re.findall(r"^\| `([^`]+)` \|", summary, re.M)}


def test_coverage_flags_both_directions(tmp_path, manifest):
    res, folder, _ = _pack(tmp_path, manifest, FakeW(_live()), sql=_sql_ok)
    summary = (folder / "summary.md").read_text()
    assert "`events.parquet`: FLAG" not in summary
    assert "FLAG in task_runs.json but not in `events.parquet`: 112" in summary  # task run id absent from events
    assert "FLAG in task_runs.json but not in `audit.parquet`: 111, 112" in summary
    assert "FLAG in `audit.parquet` but not in task_runs.json: 999" in summary
    cov = res.coverage["sources"]
    assert cov["events.parquet"]["only_in_source"] == []


def test_golden_summary_structure(tmp_path, manifest):
    _, folder, _ = _pack(tmp_path, manifest, FakeW(_live()), sql=_sql_ok)
    text = (folder / "summary.md").read_text()
    masked = re.sub(r"[0-9a-f]{64}", "<sha256>", text)
    masked = re.sub(r"(\| `<sha256>` \| )\d+( \|)", r"\1<bytes>\2", masked)
    if os.environ.get("CRSDK_UPDATE_GOLDEN"):
        GOLDEN.write_text(masked)
    assert masked == GOLDEN.read_text()


# --------------------------------------------------------------------------- skipped system tables
@pytest.mark.parametrize("sql,reason", [
    (None, "no SQL executor"),
    (_sql_denied, "unreadable: PermissionDenied"),
])
def test_system_tables_skipped_with_reason(tmp_path, manifest, sql, reason):
    res, folder, _ = _pack(tmp_path, manifest, FakeW(_live()), sql=sql)
    by = {a.name: a for a in res.artifacts}
    for name in ("events.parquet", "audit.parquet"):
        assert by[name].status == ex.SKIPPED and reason in by[name].reason
        assert not (folder / name).exists()
    summary = (folder / "summary.md").read_text()
    assert "`events.parquet`: not checked (artifact skipped)" in summary


def test_audit_disabled_and_no_parquet_encoder(tmp_path, manifest):
    res, _, _ = _pack(tmp_path, manifest, FakeW(_live()), sql=_sql_ok, include_audit=False, parquet_encoder=None)
    by = {a.name: a for a in res.artifacts}
    assert by["audit.parquet"].reason == "disabled (include_audit_logs: false)"
    assert by["events.parquet"].reason == "pyarrow not installed (no parquet encoder)"


def test_absent_room_pack_still_complete(tmp_path, manifest):
    res, folder, _ = _pack(tmp_path, manifest, FakeW(None), sql=_sql_ok)
    by = {a.name: a for a in res.artifacts}
    assert by["room_snapshot.json"].reason == "room not found"
    assert by["events.parquet"].status == ex.SKIPPED
    assert (folder / "summary.md").exists() and (folder / "manifest.resolved.yml").exists()


# --------------------------------------------------------------------------- immutability
def test_existing_run_folder_is_never_overwritten(tmp_path, manifest):
    _, folder, _ = _pack(tmp_path, manifest, FakeW(_live()), sql=_sql_ok)
    before = (folder / "summary.md").read_bytes()
    w = FakeW(_live())
    with pytest.raises(EvidenceExistsError) as e:
        _pack(tmp_path, manifest, w, sql=_sql_ok)
    assert e.value.exit_code == ExitCode.VALIDATION
    assert w.calls == []  # refused before any read or write
    assert (folder / "summary.md").read_bytes() == before


def test_local_store_refuses_overwrite(tmp_path):
    s = LocalEvidenceStore(tmp_path)
    s.write_bytes("/Volumes/a/b/c.txt", b"1")
    with pytest.raises(FileExistsError):
        s.write_bytes("/Volumes/a/b/c.txt", b"2")


# --------------------------------------------------------------------------- plan, approval, preflight, verify
def test_plan_approval_and_run_files_included(tmp_path, manifest):
    class P:
        def to_json(self):
            return '{"plan_id": "p1"}\n'

        def to_markdown(self):
            return "# Plan\n"

    store = LocalEvidenceStore(tmp_path)
    runs = f"/Volumes/hls_fde_dev/cleanrooms/example/runs/{RUN_ID}"
    store.write_bytes(f"{runs}/verify_report.json", b'{"ok": true}\n')
    store.write_bytes(f"{runs}/preflight_report.json", b'{"ok": true}\n')
    store.write_bytes(f"{runs}/preflight_report.md", b"# Preflight report\n")
    res = write_pack(_ctx(FakeW(_live())), manifest, "example", RUN_ID, store=store, now=NOW, plan=P(),
                     approval={"approval_version": 1, "plan_id": "p1"}, parquet_encoder=_encoder)
    by = {a.name: a for a in res.artifacts}
    for name in ("plan.json", "plan.md", "approval.json", "verify_report.json", "preflight_report.json",
                 "preflight_report.md"):
        assert by[name].status == ex.PRESENT, name
    assert by["verify_report.json"].data == b'{"ok": true}\n'


def test_jar_udfs_recorded_with_run_etag(manifest):
    nb = next(a for a in manifest.assets if a.type == "notebook")
    nb2 = dataclasses.replace(nb, jar_udfs=(JarUdf("score-1.0.0.jar", "com.p.Score", "b" * 64, "/Volumes/x/y/jars"),))
    m = dataclasses.replace(manifest, assets=tuple(nb2 if a is nb else a for a in manifest.assets))
    live = _live()
    art = ex.export_jar_udfs(m, live["assets"], live["runs"])
    body = json.loads(art.data)["notebooks"][0]
    assert body["notebook"] == "overlap" and body["jars"][0]["sha256"] == "b" * 64
    assert body["runs"][0]["etag"] == body["live_etag"] and body["runs"][0]["run_ids"] == ["111", "112"]


def test_sql_literals_are_validated():
    with pytest.raises(ValueError):
        ex.events_query("x' OR '1'='1")
    with pytest.raises(ValueError):
        ex.audit_query("room'; DROP")
    assert CENTRAL_ID in ex.events_query(CENTRAL_ID)


# --------------------------------------------------------------------------- status board
def test_status_board_one_joined_partner(manifest):
    live = _live()
    board = {r.alias: r for r in board_from(manifest, live["room"], live["assets"])}
    p = board["partner_a"]
    assert (p.invited, p.joined, p.assets_contributed, p.asset_names) == (True, True, 1, ("partner_a.study.cohort",))
    assert p.invite_recipient_email == U and not p.csp_mismatch
    assert p.pending_reviews == ("overlap.ipynb",)
    c = board["creator"]
    assert (c.role, c.joined, c.assets_contributed, c.pending_reviews) == ("creator", True, 2, ())
    md = board_to_markdown(board.values())
    assert "| partner_a | collaborator | yes | yes | 1 (partner_a.study.cohort) | no | overlap.ipynb |" in md


def test_status_board_not_joined_review_done_and_csp(manifest):
    live = _live()
    live["assets"] = [a for a in live["assets"] if a["owner_collaborator_alias"] != "partner_a"]
    live["assets"][0]["notebook"]["reviews"] = [{"reviewer_collaborator_alias": "partner_a",
                                                  "review_state": "APPROVED"}]
    live["room"]["access_restricted"] = "CSP_MISMATCH"
    board = {r.alias: r for r in board_from(manifest, live["room"], live["assets"])}
    assert board["partner_a"].invited and not board["partner_a"].joined
    assert board["partner_a"].pending_reviews == ()
    assert board["creator"].csp_mismatch and not board["partner_a"].csp_mismatch
    absent = board_from(manifest, None, [])
    assert all(not r.invited and not r.joined for r in absent)


# --------------------------------------------------------------------------- CLI contract
def _parser():
    p = argparse.ArgumentParser(prog="cleanroomsdk")
    ev_cli.register(p.add_subparsers(dest="cmd"))
    return p


def _argv(cmd, *extra):
    vars_ = [f"--var={k}={v if isinstance(v, str) else json.dumps(v)}" for k, v in DEV_VARS.items()]
    return [cmd, "--room", "example", "-m", str(EX / "two_party_approval" / "cleanroom.yml"), "--catalog",
            "hls_fde_dev", *vars_, *extra]


def test_register_adds_evidence_and_status():
    p = _parser()
    a = p.parse_args(_argv("evidence", "--run-id", RUN_ID, "--no-include-audit"))
    assert a.func is ev_cli.cmd_evidence and a.include_audit is False and a.run_id == RUN_ID
    assert p.parse_args(_argv("evidence")).include_audit is None
    s = p.parse_args(_argv("status", "--json"))
    assert s.func is ev_cli.cmd_status and s.json


def test_cli_evidence_and_status_exit_codes(tmp_path, capsys, monkeypatch, manifest):
    import cleanroomsdk.evidence.exporters as exm
    monkeypatch.setattr(exm, "default_parquet_encoder", lambda: _encoder)
    # --var cannot carry integers yet (loader _JSON_LITERAL has no numbers; request to session 11),
    # so the CLI test injects the loaded manifest and checks the handler contract only.
    monkeypatch.setattr(ev_cli, "_load", lambda a: manifest)
    store = LocalEvidenceStore(tmp_path)
    p = _parser()
    a = p.parse_args(_argv("evidence", "--run-id", RUN_ID, "--json"))
    w = FakeW(_live())
    assert a.func(a, client_factory=lambda: w, store=store) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["path"].endswith(f"/evidence/{RUN_ID}")
    assert a.func(a, client_factory=lambda: w, store=store) == int(ExitCode.VALIDATION)  # immutable
    s = p.parse_args(_argv("status", "--json"))
    assert s.func(s, client_factory=lambda: FakeW(_live())) == 0
    rows = json.loads(capsys.readouterr().out)
    assert {r["alias"]: r["joined"] for r in rows} == {"creator": True, "partner_a": True}
