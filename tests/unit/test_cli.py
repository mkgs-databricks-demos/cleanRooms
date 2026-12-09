import json
import sys
import types

import pytest
from conftest import EX, VARS

from cleanroomsdk import cli
from cleanroomsdk.cli import main
from cleanroomsdk.errors import PartialApplyError
from cleanroomsdk.manifest.preflight import PreflightFinding
from cleanroomsdk.manifest.rules import Severity
from cleanroomsdk.room.snapshot import LiveSnapshot

CONTRACT = ["validate", "preflight", "plan", "approve", "apply", "verify", "evidence", "status", "copy-out",
            "run-notebook", "collaborator"]
RUN_ID = "20261209T101500Z-1a2b3c"
GMID = "aws:us-west-2:11111111-2222-3333-4444-555555555555"
APPROVER = "cr-approver@provider.example.com"   # approval.approvers of examples/packaged_jar_provider
AUTHOR = "planner@provider.example.com"


def _fake_group(*names):
    def register(sub):
        for n in names:
            sub.add_parser(n, help=f"fake {n}").set_defaults(func=lambda a, n=n: 0)
    return types.SimpleNamespace(register=register)


@pytest.fixture(autouse=True)
def _same_wave_groups(monkeypatch):
    """Sessions 12 (kit) and 15 (verify) land in the same wave as this CLI: fake their `register` by
    contract so these tests never depend on in-flight modules."""
    monkeypatch.setitem(sys.modules, "cleanroomsdk.verify.cli", _fake_group("verify"))
    monkeypatch.setitem(sys.modules, "cleanroomsdk.kit.cli", _fake_group("collaborator"))


def _args(name):
    a = ["validate", "-m", str(EX / name / "cleanroom.yml"), "-t", "prd", "--catalog", "main_cr"]
    for k, v in VARS.items():
        a += ["--var", f"{k}={v}"]
    return a


def test_validate_ok(capsys):
    assert main(_args("packaged_jar_provider")) == 0
    assert "OK" in capsys.readouterr().out


def test_validate_missing_var_exit_10(capsys):
    assert main(["validate", "-m", str(EX / "two_party_approval" / "cleanroom.yml")]) == 10


# ------------------------------------------------------------------------------------- fixtures

class FakeW:
    """No network: anything the CLI reaches beyond these attributes is a test failure."""

    def __init__(self, user=APPROVER, run_creator=None):
        self.current_user = types.SimpleNamespace(me=lambda: types.SimpleNamespace(user_name=user,
                                                                                   application_id=None))
        self.metastores = types.SimpleNamespace(summary=lambda: types.SimpleNamespace(global_metastore_id=GMID))
        self.jobs = types.SimpleNamespace(get_run=lambda run_id: types.SimpleNamespace(creator_user_name=run_creator))


@pytest.fixture
def offline(tmp_path, monkeypatch):
    """Fake client, empty live room (create plan) and a local artifact root."""
    w = FakeW()
    monkeypatch.setattr(cli, "workspace_client", lambda: w)
    monkeypatch.setattr(LiveSnapshot, "read", classmethod(lambda cls, client, room, **kw: LiveSnapshot(room=None)))
    snap = tmp_path / "snapshot.json"
    snap.write_text(json.dumps(LiveSnapshot(room=None).to_dict()))
    return types.SimpleNamespace(w=w, root=tmp_path / "vol", snapshot=snap)


def _base(cmd, root, *extra):
    a = [cmd, "-m", str(EX / "packaged_jar_provider" / "cleanroom.yml"), "-t", "prd", "--catalog", "main_cr",
         "--local-root", str(root), "--run-id", RUN_ID]
    for k, v in VARS.items():
        a += ["--var", f"{k}={v}"]
    return a + list(extra)


def _plan(o, capsys, *extra) -> dict:
    rc = main(_base("plan", o.root, "--snapshot", str(o.snapshot), "--author", AUTHOR,
                    "--creator-global-metastore-id", GMID, "--json", *extra))
    assert rc == 0
    return json.loads(capsys.readouterr().out)


def _vol(root, path):
    return root / path.lstrip("/")


# ----------------------------------------------------------------------------------- registration

def test_help_lists_all_contract_commands(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--help"])
    assert e.value.code == 0
    out = capsys.readouterr().out
    for name in CONTRACT:
        assert name in out, name
    assert "not installed" not in out
    choices = cli.build_parser()._subparsers._group_actions[0].choices
    assert sorted(choices) == sorted(CONTRACT)


def test_no_stub_commands_remain():
    assert not hasattr(cli, "_PENDING")
    for name in ("preflight", "plan", "approve", "apply"):
        assert callable(getattr(cli, "cmd_" + name))


def test_registered_group_dispatches(monkeypatch):
    calls = []

    def register(sub):
        sub.add_parser("verify").set_defaults(func=lambda a: calls.append(a.command) or 7)
    monkeypatch.setitem(sys.modules, "cleanroomsdk.verify.cli", types.SimpleNamespace(register=register))
    assert main(["verify"]) == 7
    assert calls == ["verify"]


def test_missing_group_module_is_reported_not_fatal():
    import argparse

    sub = argparse.ArgumentParser().add_subparsers()
    assert cli._register_groups(sub, ["cleanroomsdk.no_such_group.cli"]) == ["cleanroomsdk.no_such_group.cli"]


def test_group_module_without_register_fails_loudly(monkeypatch):
    import argparse

    monkeypatch.setitem(sys.modules, "cleanroomsdk.verify.cli", types.SimpleNamespace())
    with pytest.raises(TypeError, match="register"):
        cli._register_groups(argparse.ArgumentParser().add_subparsers(), ["cleanroomsdk.verify.cli"])


def test_broken_group_module_import_propagates(monkeypatch):
    import argparse

    def boom(name):
        raise ModuleNotFoundError("No module named 'yaml_x'", name="yaml_x")
    monkeypatch.setattr(cli.importlib, "import_module", boom)
    with pytest.raises(ModuleNotFoundError):
        cli._register_groups(argparse.ArgumentParser().add_subparsers(), ["cleanroomsdk.evidence.cli"])


# ------------------------------------------------------------------------------------- preflight

@pytest.mark.parametrize("findings, code", [
    ([], 0),
    ([PreflightFinding("P07", Severity.WARNING, "profile mismatch", "", "fix")], 0),
    ([PreflightFinding("P01", Severity.ERROR, "no CREATE CLEAN ROOM", "", "grant it")], 10),
])
def test_preflight_writes_reports_and_maps_exit(offline, monkeypatch, capsys, findings, code):
    import cleanroomsdk.manifest.preflight as pf

    seen = {}
    monkeypatch.setattr(pf, "run_preflight", lambda ctx, m, o=None: seen.update(ctx=ctx, o=o) or list(findings))
    assert main(_base("preflight", offline.root, "--json")) == code
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is (code == 0) and out["run_id"] == RUN_ID
    run_dir = f"/Volumes/main_cr/cleanrooms/study_xyz/runs/{RUN_ID}"
    assert json.loads(_vol(offline.root, f"{run_dir}/preflight_report.json").read_text())["errors"] == (code // 10)
    assert _vol(offline.root, f"{run_dir}/preflight_report.md").read_text().startswith("# Preflight report")
    assert seen["ctx"].room == "study_xyz" and seen["o"].principal is None


# ------------------------------------------------------------------------------------------ plan

def test_plan_offline_snapshot_writes_plan(offline, capsys):
    out = _plan(offline, capsys)
    assert out["room_exists"] is False and out["actions"] > 0 and out["fixed_drift"] == []
    folder = _vol(offline.root, out["plan_dir"])
    plan = json.loads((folder / "plan.json").read_text())
    assert plan["plan_sha256"] == out["plan_sha256"] and plan["author"] == AUTHOR and plan["target"] == "prd"
    assert (folder / "plan.md").is_file()


def test_plan_offline_requires_author(offline, capsys):
    rc = main(_base("plan", offline.root, "--snapshot", str(offline.snapshot), "--creator-global-metastore-id", GMID))
    assert rc == 10
    assert "--author" in capsys.readouterr().err


def test_plan_live_uses_current_user_and_metastore(offline, capsys):
    assert main(_base("plan", offline.root, "--json")) == 0
    out = json.loads(capsys.readouterr().out)
    plan = json.loads((_vol(offline.root, out["plan_dir"]) / "plan.json").read_text())
    assert plan["author"] == APPROVER and plan["fixed_settings"]


def test_plan_fixed_drift_exit_20_still_writes(offline, monkeypatch, capsys):
    import dataclasses

    import cleanroomsdk.room.diff as diff

    real = diff.compute_plan
    monkeypatch.setattr(diff, "compute_plan", lambda *a, **k: dataclasses.replace(
        real(*a, **k), fixed_drift=({"path": "egress", "desired": "a", "live": "b"},)))
    rc = main(_base("plan", offline.root, "--snapshot", str(offline.snapshot), "--author", AUTHOR,
                    "--creator-global-metastore-id", GMID, "--json"))
    assert rc == 20
    out = json.loads(capsys.readouterr().out)
    assert (_vol(offline.root, out["plan_dir"]) / "plan.md").is_file()


# --------------------------------------------------------------------------------------- approve

def test_approve_writes_approval_json_as_current_user(offline, capsys):
    p = _plan(offline, capsys)
    assert main(_base("approve", offline.root, "--plan-id", p["plan_id"], "--comment", "lgtm", "--json")) == 0
    rec = json.loads(capsys.readouterr().out)
    assert rec["approver"] == APPROVER and rec["source"] == "approve_command" and rec["comment"] == "lgtm"
    stored = json.loads(_vol(offline.root, rec["approval_path"]).read_text())
    assert stored["plan_sha256"] == p["plan_sha256"] and stored["allow_destructive"] is False


def test_approve_unknown_plan_exit_10(offline, capsys):
    assert main(_base("approve", offline.root, "--plan-id", "2026-12-09T00-00-00Z_000000")) == 10
    assert "not found" in capsys.readouterr().err


# ----------------------------------------------------------------------------------------- apply

@pytest.fixture
def fake_apply(monkeypatch):
    import cleanroomsdk.room.apply as ap

    calls = []

    def fake(ctx, plan, gate, w=None, **kw):
        calls.append(types.SimpleNamespace(ctx=ctx, plan=plan, gate=gate, w=w, kw=kw))
        if kw.get("manifest") is None:
            raise AssertionError("manifest not passed")
        return ap.ApplyResult(run_id=ctx.run_id, room=plan.room, target=plan.target, plan_id=plan.plan_id,
                              plan_sha256=plan.plan_sha256, started_at="t", status="ok")
    monkeypatch.setattr(ap, "apply_plan", fake)
    return calls


def test_apply_without_any_approval_exit_30(offline, fake_apply, capsys):
    p = _plan(offline, capsys)
    assert main(_base("apply", offline.root, "--plan-id", p["plan_id"])) == 30
    assert "approval missing" in capsys.readouterr().err
    assert fake_apply == []


def test_apply_job_parameter_path_uses_triggering_principal(offline, fake_apply, capsys):
    offline.w.jobs = types.SimpleNamespace(get_run=lambda rid: types.SimpleNamespace(creator_user_name=APPROVER))
    p = _plan(offline, capsys)
    rc = main(_base("apply", offline.root, "--plan-id", p["plan_id"], "--approved-plan-sha256", p["plan_sha256"],
                    "--job-run-id", "42", "--json"))
    assert rc == 0
    (call,) = fake_apply
    assert call.gate.approval == "approved" and call.gate.source == "job_parameter"
    assert call.gate.approver == APPROVER and call.ctx.run_id == RUN_ID
    rec = json.loads(_vol(offline.root, call.gate.approval_path).read_text())   # D1: gate writes evidence
    assert rec["job_run_id"] == "42" and rec["source"] == "job_parameter"


def test_apply_job_parameter_rejects_non_approver(offline, fake_apply, capsys):
    p = _plan(offline, capsys)
    rc = main(_base("apply", offline.root, "--plan-id", p["plan_id"], "--approved-plan-sha256", p["plan_sha256"],
                    "--triggering-principal", "someone@else.example.com"))
    assert rc == 30 and "not_an_approver" in capsys.readouterr().err and fake_apply == []


def test_apply_job_parameter_hash_mismatch_exit_30(offline, fake_apply, capsys):
    p = _plan(offline, capsys)
    rc = main(_base("apply", offline.root, "--plan-id", p["plan_id"], "--approved-plan-sha256", "0" * 64,
                    "--triggering-principal", APPROVER))
    assert rc == 30 and "hash_mismatch" in capsys.readouterr().err


def test_apply_reads_offline_approval_json(offline, fake_apply, capsys):
    p = _plan(offline, capsys)
    assert main(_base("apply", offline.root, "--plan-id", p["plan_id"])) == 30
    capsys.readouterr()
    assert main(_base("approve", offline.root, "--plan-id", p["plan_id"])) == 0
    capsys.readouterr()
    assert main(_base("apply", offline.root, "--plan-id", p["plan_id"], "--json")) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "ok" and fake_apply[-1].gate.source == "approve_command"


def test_apply_stale_snapshot_exit_30(offline, fake_apply, monkeypatch, capsys):
    p = _plan(offline, capsys)
    monkeypatch.setattr(LiveSnapshot, "read", classmethod(
        lambda cls, client, room, **kw: LiveSnapshot(room={"name": room})))
    rc = main(_base("apply", offline.root, "--plan-id", p["plan_id"], "--approved-plan-sha256", p["plan_sha256"],
                    "--triggering-principal", APPROVER))
    assert rc == 30 and "stale" in capsys.readouterr().err


def test_apply_partial_maps_to_exit_50(offline, monkeypatch, capsys):
    import cleanroomsdk.room.apply as ap

    def partial(*a, **k):
        raise PartialApplyError("2 of 8 actions applied")
    monkeypatch.setattr(ap, "apply_plan", partial)
    p = _plan(offline, capsys)
    rc = main(_base("apply", offline.root, "--plan-id", p["plan_id"], "--approved-plan-sha256", p["plan_sha256"],
                    "--triggering-principal", APPROVER))
    assert rc == 50


def test_apply_returns_result_exit_code(offline, monkeypatch, capsys):
    import cleanroomsdk.room.apply as ap

    monkeypatch.setattr(ap, "apply_plan", lambda ctx, plan, gate, w=None, **k: ap.ApplyResult(
        run_id=ctx.run_id, room=plan.room, target=plan.target, plan_id=plan.plan_id, plan_sha256=plan.plan_sha256,
        started_at="t", status="partial", exit_code=50))
    p = _plan(offline, capsys)
    rc = main(_base("apply", offline.root, "--plan-id", p["plan_id"], "--approved-plan-sha256", p["plan_sha256"],
                    "--triggering-principal", APPROVER))
    assert rc == 50


def test_apply_resume_passes_run_record(offline, fake_apply, capsys):
    p = _plan(offline, capsys)
    prev = "20261209T090000Z-abcdef"
    record = {"run_id": prev, "plan_sha256": p["plan_sha256"], "live_snapshot_sha256_after": "f" * 64}
    path = _vol(offline.root, f"/Volumes/main_cr/cleanrooms/study_xyz/runs/{prev}/run_record.json")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(record))
    rc = main(_base("apply", offline.root, "--plan-id", p["plan_id"], "--approved-plan-sha256", p["plan_sha256"],
                    "--triggering-principal", APPROVER, "--resume-from-run-id", prev))
    assert rc == 0 and fake_apply[-1].kw["resume_from"] == record


def test_apply_resume_missing_record_exit_10(offline, fake_apply, capsys):
    p = _plan(offline, capsys)
    rc = main(_base("apply", offline.root, "--plan-id", p["plan_id"], "--resume-from-run-id",
                    "20261209T090000Z-abcdef"))
    assert rc == 10 and "no run record" in capsys.readouterr().err
