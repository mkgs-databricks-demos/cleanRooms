"""Approval gate (session 04): one test per rejection reason, plus success and not_required. No network."""
from __future__ import annotations

import json
import socket
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from cleanroomsdk.approval import (REASONS, ApprovalProvider, ApprovalRejected, FileApprovalProvider, GatePolicy,
                                  GateResult, LocalFileStore, approval_path, approvers_list_sha256)
from cleanroomsdk.errors import ApprovalError, ExitCode
from cleanroomsdk.manifest.model import ApprovalPolicy

NOW = datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)
APPROVER = "jane.doe@example.com"
AUTHOR = "planner@example.com"
SP_APP_ID = "72bab3e9-303d-4443-b43e-9eaab474d8bb"
PLAN_SHA = "ab" * 32
LIVE_SHA = "cd" * 32
CATALOG = "main_cr"
ROOM = "study_xyz"

PRD = GatePolicy(required=True, separation_of_duties=True, ttl_hours=24, allow_destructive=False,
                 approvers=(APPROVER, SP_APP_ID, AUTHOR))
DEV = GatePolicy(required=False, separation_of_duties=False, ttl_hours=None, allow_destructive=True)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def _blocked(*a, **k):
        raise AssertionError("unit tests must not open network connections")
    monkeypatch.setattr(socket, "create_connection", _blocked)
    monkeypatch.setattr(socket.socket, "connect", _blocked)


def make_plan(**over):
    plan = {"plan_id": "2026-12-09T11-00-00Z_ab12cd", "plan_sha256": PLAN_SHA, "live_snapshot_sha256": LIVE_SHA,
            "author": AUTHOR, "created_at": "2026-12-09T11:00:00Z", "room": ROOM, "target": "prd",
            "allow_destructive": False, "destructive_actions": []}
    plan.update(over)
    return plan


@pytest.fixture
def store(tmp_path):
    return LocalFileStore(tmp_path)


@pytest.fixture
def provider(store):
    return FileApprovalProvider(store, CATALOG, target="prd", approvers=PRD.approvers, clock=lambda: NOW)


def reject(reason, fn, *a, **k):
    with pytest.raises(ApprovalRejected) as ei:
        fn(*a, **k)
    assert ei.value.reason == reason
    assert isinstance(ei.value, ApprovalError) and ei.value.exit_code == ExitCode.APPROVAL == 30
    return ei.value


def write_approval(store, plan, **over):
    rec = {"approval_version": 1, "plan_id": plan["plan_id"], "plan_sha256": plan["plan_sha256"], "room": ROOM,
           "target": "prd", "approver": APPROVER, "approved_at": "2026-12-09T11:30:00Z",
           "allow_destructive": False, "comment": "ok", "source": "approve_command"}
    rec.update(over)
    store.write_text(approval_path(CATALOG, ROOM, plan["plan_id"]), json.dumps(rec))


# ------------------------------------------------------------------------------------------- contract

def test_provider_satisfies_protocol(provider):
    assert isinstance(provider, ApprovalProvider)
    assert set(REASONS) == {"missing", "hash_mismatch", "stale", "expired", "not_an_approver", "self_approval",
                            "destructive_not_allowed"}


def test_approval_path():
    # shared approvals volume (granted to approvers by deploy_task governance), not the room volume
    assert approval_path("c", "r", "p1") == "/Volumes/c/cleanrooms/approvals/r/p1/approval.json"


# ------------------------------------------------------------------------------------------- success

def test_success_job_parameter_writes_approval_json(provider, store):
    plan = make_plan()
    res = provider.check(plan, LIVE_SHA, PRD, APPROVER.upper(), approved_plan_sha256=PLAN_SHA, job_run_id=42)
    assert isinstance(res, GateResult) and res.approved and res.approval == "approved"
    assert res.source == "job_parameter" and res.approver == APPROVER.upper()
    rec = json.loads(store.read_text(approval_path(CATALOG, ROOM, plan["plan_id"])))
    assert rec["source"] == "job_parameter" and rec["job_run_id"] == "42"
    assert rec["plan_sha256"] == PLAN_SHA and rec["approved_at"] == "2026-12-09T12:00:00Z"
    assert rec["approvers_list_sha256"] == approvers_list_sha256(PRD.approvers)
    assert "approver_groups" not in rec


def test_success_approval_file_from_approve_command(provider):
    plan = make_plan()
    written = provider.write(plan, APPROVER, "Reviewed", allow_destructive=False)
    assert written["source"] == "approve_command" and written["approval_version"] == 1
    res = provider.check(plan, LIVE_SHA, PRD, triggering_principal="someone.else@example.com")
    assert res.approved and res.source == "approve_command" and res.approver == APPROVER
    assert res.record == written


def test_success_service_principal_application_id(provider):
    res = provider.check(make_plan(), LIVE_SHA, PRD, SP_APP_ID.upper(), approved_plan_sha256=PLAN_SHA.upper())
    assert res.approved and res.approver == SP_APP_ID.upper()


def test_destructive_actions_skipped_when_plan_disallows(provider):
    plan = make_plan(destructive_actions=[{"op": "remove_asset", "name": "t1"}], allow_destructive=False)
    res = provider.check(plan, LIVE_SHA, PRD, APPROVER, approved_plan_sha256=PLAN_SHA)
    assert res.approved and res.skipped_destructive == ({"op": "remove_asset", "name": "t1"},)
    assert res.allow_destructive is False


def test_destructive_allowed_when_approval_allows(provider):
    plan = make_plan(destructive_actions=[{"op": "remove_asset"}], allow_destructive=True)
    res = provider.check(plan, LIVE_SHA, PRD, APPROVER, approved_plan_sha256=PLAN_SHA, allow_destructive=True)
    assert res.approved and res.allow_destructive is True and res.skipped_destructive == ()


def test_not_required_dev_policy(provider, store):
    plan = make_plan(target="dev")
    res = provider.check(plan, "anything", DEV, triggering_principal=None)
    assert res.approved and res.approval == "not_required" and res.source is None
    assert res.record["approval"] == "not_required"
    assert store.read_text(approval_path(CATALOG, ROOM, plan["plan_id"])) is None


def test_not_required_from_manifest_policy(provider):
    pol = ApprovalPolicy(required=False, separation_of_duties=False, ttl_hours=None, allow_destructive=True)
    assert provider.check(make_plan(), LIVE_SHA, pol, None).approval == "not_required"


def test_gate_policy_from_manifest():
    # ResolvedManifest exposes `approval` (ApprovalPolicy) and `approvers` (session 11)
    m = SimpleNamespace(approval=ApprovalPolicy(True, True, 24, False), approvers=(APPROVER,))
    gp = GatePolicy.from_manifest(m)
    assert gp.required and gp.separation_of_duties and gp.ttl_hours == 24
    assert gp.is_approver(APPROVER.upper()) and not gp.is_approver("mallory@example.com")


# ------------------------------------------------------------------------------------------- rejections

def test_reject_missing(provider):
    reject("missing", provider.check, make_plan(), LIVE_SHA, PRD, APPROVER)


def test_reject_missing_unreadable_file(provider, store):
    plan = make_plan()
    store.write_text(approval_path(CATALOG, ROOM, plan["plan_id"]), "{not json")
    reject("missing", provider.check, plan, LIVE_SHA, PRD, APPROVER)


def test_reject_hash_mismatch_job_parameter(provider):
    reject("hash_mismatch", provider.check, make_plan(), LIVE_SHA, PRD, APPROVER, approved_plan_sha256="ef" * 32)


def test_reject_hash_mismatch_approval_file(provider, store):
    plan = make_plan()
    write_approval(store, plan, plan_sha256="ef" * 32)
    reject("hash_mismatch", provider.check, plan, LIVE_SHA, PRD, APPROVER)


def test_reject_stale(provider):
    reject("stale", provider.check, make_plan(), "00" * 32, PRD, APPROVER, approved_plan_sha256=PLAN_SHA)


def test_reject_expired_job_parameter_ttl_from_plan_created_at(provider):
    plan = make_plan(created_at="2026-12-08T11:59:00Z")  # 24h01m before NOW
    reject("expired", provider.check, plan, LIVE_SHA, PRD, APPROVER, approved_plan_sha256=PLAN_SHA)


def test_reject_expired_approval_file_ttl_from_approved_at(provider, store):
    plan = make_plan()
    write_approval(store, plan, approved_at=(NOW - timedelta(hours=25)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    reject("expired", provider.check, plan, LIVE_SHA, PRD, APPROVER)


def test_reject_not_an_approver(provider):
    reject("not_an_approver", provider.check, make_plan(), LIVE_SHA, PRD, "mallory@example.com",
           approved_plan_sha256=PLAN_SHA)


def test_reject_not_an_approver_unknown_triggering_principal(provider):
    reject("not_an_approver", provider.check, make_plan(), LIVE_SHA, PRD, None, approved_plan_sha256=PLAN_SHA)


def test_reject_self_approval(provider):
    reject("self_approval", provider.check, make_plan(), LIVE_SHA, PRD, AUTHOR.upper(),
           approved_plan_sha256=PLAN_SHA)


def test_self_approval_allowed_without_separation_of_duties(provider):
    tst = GatePolicy(True, False, 72, False, PRD.approvers)
    assert provider.check(make_plan(), LIVE_SHA, tst, AUTHOR, approved_plan_sha256=PLAN_SHA).approved


def test_reject_destructive_not_allowed(provider):
    plan = make_plan(destructive_actions=[{"op": "remove_grant"}], allow_destructive=True)
    reject("destructive_not_allowed", provider.check, plan, LIVE_SHA, PRD, APPROVER,
           approved_plan_sha256=PLAN_SHA, allow_destructive=False)


def test_rejection_writes_no_evidence(provider, store):
    plan = make_plan()
    reject("not_an_approver", provider.check, plan, LIVE_SHA, PRD, "mallory@example.com",
           approved_plan_sha256=PLAN_SHA)
    assert store.read_text(approval_path(CATALOG, ROOM, plan["plan_id"])) is None


def test_job_parameter_takes_precedence_over_file(provider, store):
    plan = make_plan()
    write_approval(store, plan, plan_sha256="ef" * 32)  # a stale offline approval
    res = provider.check(plan, LIVE_SHA, PRD, APPROVER, approved_plan_sha256=PLAN_SHA, job_run_id=7)
    assert res.source == "job_parameter"
