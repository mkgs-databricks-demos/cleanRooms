"""bundles/room_infra/src/deploy_task.py: plan_ref handoff and D1 separation of duties (offline).

Run 1 plans and stops at the gate; run 2 re-plans the same content (new plan id, same plan_sha256) and
passes approved_plan_sha256. The planner for separation of duties is the triggering principal of the
first run that produced the plan hash, not the job's run-as identity.
"""
from __future__ import annotations

import importlib.util
import io
import json
import pathlib
from types import SimpleNamespace

import pytest
from databricks.sdk.errors import NotFound

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("deploy_task", ROOT / "bundles" / "room_infra" / "src" / "deploy_task.py")
dt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dt)

CATALOG, ROOM, SHA = "c", "study_xyz", "a" * 64
PLANNER, APPROVER, RUN_AS = "planner@example.com", "approver@example.com", "11111111-2222-3333-4444-555555555555"


class FakeFiles:
    def __init__(self):
        self.data: dict[str, bytes] = {}

    def upload(self, path, contents, overwrite=False):
        self.data[path] = contents.read()

    def download(self, path):
        if path not in self.data:
            raise NotFound(f"{path} not found")
        return SimpleNamespace(contents=io.BytesIO(self.data[path]))

    def create_directory(self, path):
        pass

    def json(self, path):
        return json.loads(self.data[path])


class FakeJobs:
    def __init__(self, triggered_by):
        self.triggered_by = triggered_by  # job run id -> creator_user_name

    def get_run(self, run_id):
        return SimpleNamespace(creator_user_name=self.triggered_by[int(run_id)])


def make_w(triggered_by):
    # current_user would be the run-as identity; the fix must not use it as the planner
    return SimpleNamespace(files=FakeFiles(), jobs=FakeJobs(triggered_by),
                           current_user=SimpleNamespace(me=lambda: SimpleNamespace(user_name=RUN_AS)))


def manifest(sod=True, required=True):
    return SimpleNamespace(name=ROOM, approvers=(APPROVER, PLANNER),
                           approval=SimpleNamespace(required=required, separation_of_duties=sod))


def plan_phase(monkeypatch, w, job_run_id, plan_id):
    """Run deploy_task --phase plan with the CLI and manifest loader faked."""
    plan_dir = f"/Volumes/{CATALOG}/cleanrooms/{ROOM}/plans/{plan_id}"
    w.files.data[f"{plan_dir}/plan.json"] = json.dumps(
        {"plan_id": plan_id, "plan_sha256": SHA, "room": ROOM, "author": RUN_AS,
         "created_at": "2026-12-11T08:00:00Z", "live_snapshot_sha256": "b" * 64, "actions": []}).encode()
    monkeypatch.setattr(dt, "_w", lambda: w)
    monkeypatch.setattr(dt, "run_cli", lambda argv: (0, json.dumps(
        {"plan_id": plan_id, "plan_sha256": SHA, "room": ROOM, "plan_dir": plan_dir})))
    import cleanroomsdk.manifest as cm
    monkeypatch.setattr(cm, "load_manifest", lambda *a, **k: manifest())
    rc = dt.main(["--phase", "plan", "--manifest", "m.yml", "--target", "prd", "--catalog", CATALOG,
                  "--job-run-id", str(job_run_id)])
    return rc, w.files.json(dt._ref_path(CATALOG, ROOM, str(job_run_id)))


def gate_args(job_run_id, sha=SHA):
    return SimpleNamespace(target="prd", catalog=CATALOG, approved_plan_sha256=sha, job_run_id=str(job_run_id),
                           allow_destructive=False)


def test_plan_ref_has_plan_path_and_triggering_planner(monkeypatch):
    w = make_w({1: PLANNER})
    rc, ref = plan_phase(monkeypatch, w, 1, "p1")
    assert rc == 0
    assert ref["plan_path"] == f"/Volumes/{CATALOG}/cleanrooms/{ROOM}/plans/p1/plan.json"
    assert ref["planner"] == PLANNER and ref["planner"] != RUN_AS and ref["planner_job_run_id"] == "1"
    assert w.files.json(dt._planner_path(CATALOG, ROOM, SHA))["planner"] == PLANNER


def test_run_2_replan_keeps_run_1_planner(monkeypatch):
    w = make_w({1: PLANNER, 2: APPROVER})
    plan_phase(monkeypatch, w, 1, "p1")
    _, ref2 = plan_phase(monkeypatch, w, 2, "p2")  # same content, new plan id
    assert ref2["plan_id"] == "p2" and ref2["plan_path"].endswith("/plans/p2/plan.json")
    assert (ref2["planner"], ref2["planner_job_run_id"]) == (PLANNER, "1")


def test_gate_approves_a_different_approver_and_records_reviewed_plan(monkeypatch):
    w = make_w({1: PLANNER, 2: APPROVER})
    plan_phase(monkeypatch, w, 1, "p1")
    _, ref2 = plan_phase(monkeypatch, w, 2, "p2")
    assert dt.gate(gate_args(2), manifest(), ref2, w) == 0
    from cleanroomsdk.approval.file_provider import approval_path
    rec = w.files.json(approval_path(CATALOG, ROOM, "p2"))
    assert rec["approver"] == APPROVER and rec["plan_sha256"] == SHA and rec["source"] == "job_parameter"


def test_gate_rejects_planner_approving_own_plan(monkeypatch, capsys):
    # the same person triggers run 1 and run 2: rejected (before the fix the planner was the run-as
    # identity, so this passed)
    w = make_w({1: PLANNER, 2: PLANNER})
    plan_phase(monkeypatch, w, 1, "p1")
    _, ref2 = plan_phase(monkeypatch, w, 2, "p2")
    assert dt.gate(gate_args(2), manifest(), ref2, w) == dt.APPROVAL
    assert "separation of duties" in capsys.readouterr().out
    from cleanroomsdk.approval.file_provider import approval_path
    assert approval_path(CATALOG, ROOM, "p2") not in w.files.data


def test_gate_without_sod_lets_planner_approve(monkeypatch):
    w = make_w({1: PLANNER, 2: PLANNER})
    plan_phase(monkeypatch, w, 1, "p1")
    _, ref2 = plan_phase(monkeypatch, w, 2, "p2")
    assert dt.gate(gate_args(2), manifest(sod=False), ref2, w) == 0


@pytest.mark.parametrize("ref_patch, needle", [
    ({"plan_path": None}, "no plan_path"),
    ({"planner": ""}, "no recorded planner"),
])
def test_gate_fails_closed(monkeypatch, capsys, ref_patch, needle):
    w = make_w({1: PLANNER, 2: APPROVER})
    _, ref = plan_phase(monkeypatch, w, 1, "p1")
    assert dt.gate(gate_args(2), manifest(), ref | ref_patch, w) == dt.APPROVAL
    assert needle in capsys.readouterr().out
