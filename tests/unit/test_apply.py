"""Apply executor, asset and governance helpers (session 07, L200-B, L300 §2, §3.4). Offline only.

Everything runs against ``FakeWorkspace``, an in-memory stand-in for the clean room, asset, auto-approval
rule and grants APIs that returns real databricks-sdk dataclasses. Sockets are blocked.
"""
from __future__ import annotations

import json
import socket

import pytest
from databricks.sdk.errors import BadRequest, NotFound, TemporarilyUnavailable
from databricks.sdk.service.cleanrooms import (
    CleanRoom,
    CleanRoomAsset,
    CleanRoomAutoApprovalRule,
    CreateCleanRoomOutputCatalogResponse,
)

from cleanroomsdk import assets as asset_ops
from cleanroomsdk import governance
from cleanroomsdk.approval.provider import ApprovalRejected, GateResult
from cleanroomsdk.context import RunContext
from cleanroomsdk.errors import ApprovalError, ExitCode, FixedDriftError, PartialApplyError, RemoteError
from cleanroomsdk.room import apply as ap
from cleanroomsdk.room.diff import compute_plan
from cleanroomsdk.room.snapshot import LiveSnapshot

CREATOR_GMID = "aws:us-east-1:00000000-0000-0000-0000-000000000000"
PARTNER_GMID = "aws:us-east-1:11111111-1111-1111-1111-111111111111"
CREATED_AT = "2026-12-09T12:00:00Z"
AUTHOR = "planner@example.com"
DEV_VARS = dict(
    owner_principal="owner@example.com", approver_principal="approver@example.com",
    runner_principal="runner@example.com", reviewer_principal="reviewer@example.com",
    browser_principal="browser@example.com", partner_a_global_metastore_id=PARTNER_GMID,
    partner_a_email="steward@partner-a.example.com", regulated=False, expected_compliance_standards=[])
ROOM = "study_xyz"
QUOTA_MSG = ("Cannot create 1 Catalog(s) in Metastore 3f1c (estimated count: 5000, limit: 5000). "
             "Please delete unused catalogs.")
RETRY = {"sleep": lambda _s: None, "rand": lambda: 0.5}
POLL = {"sleep": lambda _s: None, "interval": 0}


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def guard(*_a, **_k):
        raise AssertionError("network access in a unit test")
    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(socket, "create_connection", guard)


def exporter(path: str) -> str:
    return "B64:" + path.rsplit("/", 1)[-1]


# ------------------------------------------------------------------------------------- fake client

class _Fail:
    """Queued exceptions per hook key; each call pops one."""

    def __init__(self):
        self.queue: dict[str, list[BaseException]] = {}

    def add(self, key: str, *excs: BaseException) -> None:
        self.queue.setdefault(key, []).extend(excs)

    def check(self, key: str) -> None:
        q = self.queue.get(key)
        if q:
            raise q.pop(0)


class FakeWorkspace:
    def __init__(self):
        self.rooms: dict[str, dict] = {}
        self.assets: dict[str, dict[tuple[str, str], dict]] = {}
        self.rules: dict[str, list[dict]] = {}
        self.grant_state: dict[str, dict[str, set[str]]] = {}
        self.fail = _Fail()
        self.calls: list[str] = []
        self.quota = False
        self.output_catalog_response_status = "CREATED"
        self.csp_mismatch = False
        self.on_create = None                 # callable(room_dict) to tamper with the created room
        self.asset_status: dict[str, list[str]] = {}   # asset name -> statuses returned by get, last sticks
        self.clean_rooms = _Rooms(self)
        self.clean_room_assets = _Assets(self)
        self.clean_room_auto_approval_rules = _Rules(self)
        self.grants = _Grants(self)

    def count(self, call: str) -> int:
        return sum(1 for c in self.calls if c == call)


class _Rooms:
    def __init__(self, f: FakeWorkspace):
        self.f = f

    def get(self, name):
        self.f.calls.append("rooms.get")
        if name not in self.f.rooms:
            raise NotFound(f"clean room {name} not found")
        return CleanRoom.from_dict(json.loads(json.dumps(self.f.rooms[name])))

    def create_and_wait(self, clean_room, timeout=None):
        self.f.calls.append("rooms.create")
        self.f.fail.check("rooms.create")
        d = clean_room.as_dict()
        rdi = d.setdefault("remote_detailed_info", {})
        collabs = rdi.get("collaborators") or []
        d.update(status="ACTIVE", local_collaborator_alias=collabs[0]["collaborator_alias"],
                 output_catalog={"status": "NOT_CREATED"}, created_at=1, updated_at=1)
        rdi.update(creator=dict(collabs[0]), central_clean_room_id="0f7e1c2a-0000-4000-8000-000000000001",
                   compliance_security_profile={"is_enabled": False})
        if self.f.csp_mismatch:
            d["access_restricted"] = "CSP_MISMATCH"
        if self.f.on_create:
            self.f.on_create(d)
        self.f.rooms[d["name"]] = d
        self.f.assets.setdefault(d["name"], {})
        self.f.rules.setdefault(d["name"], [])
        self.f.grant_state.setdefault(d["name"], {})
        return CleanRoom.from_dict(d)

    def wait_get_clean_room_active(self, name, timeout=None):
        return self.get(name)

    def update(self, name, *, clean_room=None):
        self.f.calls.append("rooms.update")
        self.f.last_update = clean_room.as_dict()
        self.f.rooms[name].update(clean_room.as_dict())
        return self.get(name)

    def create_output_catalog(self, clean_room_name, output_catalog):
        self.f.calls.append("rooms.create_output_catalog")
        self.f.fail.check("rooms.create_output_catalog")
        if self.f.quota:
            raise BadRequest(QUOTA_MSG)
        oc = {"catalog_name": output_catalog.catalog_name, "status": self.f.output_catalog_response_status}
        if oc["status"] == "CREATED":
            self.f.rooms[clean_room_name]["output_catalog"] = dict(oc)
        return CreateCleanRoomOutputCatalogResponse.from_dict({"output_catalog": oc})


class _Assets:
    def __init__(self, f: FakeWorkspace):
        self.f = f

    @staticmethod
    def _t(t) -> str:
        return getattr(t, "value", t)

    def get(self, room, asset_type, name):
        a = self.f.assets.get(room, {}).get((self._t(asset_type), name))
        if a is None:
            raise NotFound(f"asset {name} not found")
        seq = self.f.asset_status.get(name)
        if seq:
            a["status"] = seq.pop(0) if len(seq) > 1 else seq[0]
        return CleanRoomAsset.from_dict(json.loads(json.dumps(a)))

    def list(self, room, page_token=None):
        return [CleanRoomAsset.from_dict(json.loads(json.dumps(a))) for a in self.f.assets.get(room, {}).values()]

    def create(self, room, asset):
        t = self._t(asset.asset_type)
        self.f.calls.append(f"assets.create:{t}")
        self.f.fail.check(f"assets.create:{t}")
        d = asset.as_dict()
        d.update(status="ACTIVE", owner_collaborator_alias="creator", clean_room_name=room, added_at=1)
        self.f.assets[room][(t, d["name"])] = d
        return CleanRoomAsset.from_dict(d)

    def update(self, room, asset_type, name, asset):
        t = self._t(asset_type)
        self.f.calls.append(f"assets.update:{t}")
        old = self.f.assets[room].pop((t, name))
        d = {**old, **asset.as_dict(), "status": "ACTIVE"}
        self.f.assets[room][(t, d["name"])] = d
        return CleanRoomAsset.from_dict(d)

    def delete(self, room, asset_type, name):
        t = self._t(asset_type)
        self.f.calls.append(f"assets.delete:{t}")
        if self.f.assets.get(room, {}).pop((t, name), None) is None:
            raise NotFound(name)


class _Rules:
    def __init__(self, f: FakeWorkspace):
        self.f = f

    def list(self, room, page_size=None, page_token=None):
        return [CleanRoomAutoApprovalRule.from_dict(r) for r in self.f.rules.get(room, [])]

    def create(self, room, auto_approval_rule):
        self.f.calls.append("rules.create")
        d = {**auto_approval_rule.as_dict(), "rule_id": f"r{len(self.f.rules[room]) + 1}", "created_at": 1}
        self.f.rules[room].append(d)
        return CleanRoomAutoApprovalRule.from_dict(d)

    def delete(self, room, rule_id):
        self.f.calls.append("rules.delete")
        self.f.rules[room] = [r for r in self.f.rules[room] if r["rule_id"] != rule_id]


class _Grants:
    def __init__(self, f: FakeWorkspace):
        self.f = f

    def get(self, securable_type, full_name, **kwargs):
        assert securable_type == "CLEAN_ROOM"
        state = self.f.grant_state.get(full_name, {})
        return {"privilege_assignments": [{"principal": p, "privileges": sorted(v)}
                                          for p, v in sorted(state.items()) if v]}

    def update(self, securable_type, full_name, *, changes=None, **kwargs):
        assert securable_type == "CLEAN_ROOM"
        self.f.calls.append("grants.update")
        self.f.fail.check("grants.update")
        state = self.f.grant_state.setdefault(full_name, {})
        for c in changes or []:
            privs = state.setdefault(c.principal, set())
            privs.update(p.value for p in c.add or [])
            privs.difference_update(p.value for p in c.remove or [])
        return {}


class MemStore:
    def __init__(self):
        self.files: dict[str, str] = {}
        self.writes = 0

    def write_text(self, path: str, text: str) -> None:
        self.files[path] = text
        self.writes += 1


# ---------------------------------------------------------------------------------------- helpers

@pytest.fixture
def m(load):
    return load("two_party_approval", env="dev", **DEV_VARS)


@pytest.fixture
def fake():
    return FakeWorkspace()


def ctx_for(fake, run_id="20261209T120000Z-abcdef") -> RunContext:
    return RunContext(target="dev", catalog="main_cr", room=ROOM, run_id=run_id, client_factory=lambda: fake)


def make_plan(m, fake=None, allow_destructive=False):
    snap = LiveSnapshot(room=None) if fake is None else LiveSnapshot.read(fake, ROOM)
    return compute_plan(m, snap, AUTHOR, allow_destructive, creator_global_metastore_id=CREATOR_GMID,
                        notebook_exporter=exporter, created_at=CREATED_AT)


def gate(plan, **kw) -> GateResult:
    return GateResult(approval="not_required", plan_id=plan.plan_id, plan_sha256=plan.plan_sha256, **kw)


def run(m, fake, plan, store=None, run_id="20261209T120000Z-abcdef", **kw):
    store = store if store is not None else MemStore()
    res = ap.apply_plan(ctx_for(fake, run_id), plan, kw.pop("approval", None) or gate(plan), fake, manifest=m,
                        notebook_exporter=exporter, store=store, retry_opts=RETRY, poll_opts=POLL, **kw)
    return res, store


def record(store: MemStore, run_id="20261209T120000Z-abcdef") -> dict:
    return json.loads(store.files[f"/Volumes/main_cr/cleanrooms/{ROOM}/runs/{run_id}/run_record.json"])


def seeded(m, fake):
    """A fake that holds a room converged with the dev two_party_approval manifest."""
    res, _ = run(m, fake, make_plan(m))
    assert res.status == "ok"
    return fake


# ------------------------------------------------------------------------------- acceptance criteria

def test_fresh_create_applies_every_action_in_order_and_replan_is_noop(m, fake):
    plan = make_plan(m)
    res, store = run(m, fake, plan)
    assert res.status == "ok" and res.exit_code == 0
    assert [a.seq for a in res.actions] == [a.seq for a in plan.actions]
    assert all(a.status == ap.APPLIED for a in res.actions), res.counts()
    assert res.output_catalog_status == ap.OC_CREATED
    assert fake.count("rooms.create") == 1
    assert ROOM in fake.rooms and fake.rooms[ROOM]["output_catalog"]["status"] == "CREATED"
    rec = record(store)
    assert rec["status"] == "ok" and rec["plan_sha256"] == plan.plan_sha256
    for a in rec["actions"]:
        assert {"seq", "op", "status", "started_at", "ended_at", "sdk_request_id"} <= set(a)
    assert store.writes >= len(plan.actions) + 1        # rewritten after every action
    replan = make_plan(m, fake)
    assert replan.actions == () and not replan.fixed_drift


def test_rerun_with_resume_is_all_skipped_converged(m, fake):
    plan = make_plan(m)
    _, store = run(m, fake, plan)
    before = list(fake.calls)
    res, _ = run(m, fake, plan, run_id="20261209T120500Z-bbbbbb", resume_from=record(store))
    assert res.status == "ok" and res.applied_count == 0
    assert {a.status for a in res.actions} == {ap.SKIPPED_CONVERGED}
    assert res.resumed_from == "20261209T120000Z-abcdef"
    mutating = [c for c in fake.calls[len(before):] if c != "rooms.get"]
    assert mutating == [], mutating


def test_mid_run_failure_exits_50_then_resume_converges(m, fake):
    plan = make_plan(m)
    fake.fail.add("assets.create:VIEW", BadRequest("view is not shareable"))
    with pytest.raises(PartialApplyError) as ei:
        run(m, fake, plan, store=(store := MemStore()))
    assert ei.value.exit_code == ExitCode.PARTIAL_APPLY == 50
    rec = record(store)
    statuses = [a["status"] for a in rec["actions"]]
    failed_at = statuses.index(ap.FAILED)
    assert set(statuses[:failed_at]) == {ap.APPLIED}
    assert set(statuses[failed_at + 1:]) == {ap.NOT_RUN}
    assert rec["status"] == "partial" and rec["exit_code"] == 50 and rec["live_snapshot_sha256_after"]
    assert rec["actions"][failed_at]["type"] == "VIEW" and "not shareable" in rec["actions"][failed_at]["error"]

    res, _ = run(m, fake, plan, run_id="20261209T121000Z-cccccc", resume_from=rec)
    assert res.status == "ok"
    by_seq = {a.seq: a.status for a in res.actions}
    for a in rec["actions"][:failed_at]:
        assert by_seq[a["seq"]] == ap.SKIPPED_CONVERGED
    for a in rec["actions"][failed_at:]:
        assert by_seq[a["seq"]] == ap.APPLIED
    assert fake.count("rooms.create") == 1
    assert make_plan(m, fake).actions == ()


def test_stale_snapshot_exits_30_and_changes_nothing(m, fake):
    plan = make_plan(m)                        # made while the room was absent
    seeded(m, fake)                            # someone else created it meanwhile
    before = list(fake.calls)
    with pytest.raises(ApprovalRejected) as ei:
        run(m, fake, plan, store=(store := MemStore()), run_id="20261209T130000Z-dddddd")
    assert ei.value.reason == "stale" and ei.value.exit_code == ExitCode.APPROVAL == 30
    assert [c for c in fake.calls[len(before):] if c != "rooms.get"] == []
    rec = record(store, "20261209T130000Z-dddddd")
    assert rec["status"] == "failed" and rec["exit_code"] == 30


def test_resume_from_another_plan_is_rejected(m, fake):
    plan = make_plan(m)
    with pytest.raises(ApprovalRejected) as ei:
        run(m, fake, plan, resume_from={"plan_sha256": "0" * 64, "run_id": "x"})
    assert ei.value.reason == "hash_mismatch"


def test_output_catalog_quota_error_is_skipped_quota_with_exit_0(m, fake):
    fake.quota = True
    plan = make_plan(m)
    res, store = run(m, fake, plan)
    assert res.status == "ok" and res.exit_code == 0
    assert res.output_catalog_status == ap.OC_SKIPPED_QUOTA == "skipped_quota"
    oc = [a for a in res.actions if a.type == "output_catalog"]
    assert len(oc) == 1 and oc[0].status == ap.SKIPPED_QUOTA
    later = [a for a in res.actions if a.seq > oc[0].seq]
    assert later and all(a.status == ap.APPLIED for a in later)   # grants still applied after the skip
    rec = record(store)
    assert rec["output_catalog_status"] == "skipped_quota" and rec["exit_code"] == 0
    assert any("skipped" in w for w in rec["warnings"])
    # the no-op re-plan still carries the pending output catalog action, and only that (D4, plan 09)
    assert [(a.type, a.op) for a in make_plan(m, fake).actions] == [("output_catalog", "create")]


def test_output_catalog_not_eligible_fails(m, fake):
    fake.output_catalog_response_status = "NOT_ELIGIBLE"
    with pytest.raises(PartialApplyError):
        run(m, fake, make_plan(m), store=(store := MemStore()))
    rec = record(store)
    assert rec["output_catalog_status"] == ap.FAILED
    assert "NOT_ELIGIBLE" in next(a for a in rec["actions"] if a["type"] == "output_catalog")["error"]


def test_other_output_catalog_error_is_a_failure(m, fake):
    fake.fail.add("rooms.create_output_catalog", BadRequest("catalog name already exists"))
    with pytest.raises(PartialApplyError):
        run(m, fake, make_plan(m), store=(store := MemStore()))
    assert record(store)["output_catalog_status"] == ap.FAILED


# ------------------------------------------------------------------------------- behaviour details

def test_retryable_errors_are_retried(m, fake):
    fake.fail.add("grants.update", TemporarilyUnavailable("try again"), TemporarilyUnavailable("try again"))
    res, _ = run(m, fake, make_plan(m))
    assert res.status == "ok"
    assert fake.count("grants.update") >= 3


def test_failure_without_any_success_is_exit_40(m, fake):
    fake.fail.add("rooms.create", *[TemporarilyUnavailable("busy")] * 5)
    with pytest.raises(RemoteError) as ei:
        run(m, fake, make_plan(m), store=(store := MemStore()))
    assert ei.value.exit_code == ExitCode.REMOTE == 40
    assert record(store)["status"] == "failed"


def test_permission_denied_asset_fails_with_hint(m, fake):
    fake.asset_status["creator.study.cohort"] = ["PERMISSION_DENIED"]
    with pytest.raises(PartialApplyError) as ei:
        run(m, fake, make_plan(m), store=(store := MemStore()))
    assert "PERMISSION_DENIED" in str(ei.value) and "USE CATALOG" in str(ei.value)
    failed = next(a for a in record(store)["actions"] if a["status"] == ap.FAILED)
    assert failed["name"] == "creator.study.cohort"


def test_pending_asset_is_polled_until_active(m, fake):
    fake.asset_status["creator.study.cohort"] = ["PENDING", "PENDING", "ACTIVE"]
    res, _ = run(m, fake, make_plan(m))
    assert res.status == "ok"


def test_wait_active_times_out_with_remote_error(fake):
    fake.assets[ROOM] = {("TABLE", "a.b.c"): {"name": "a.b.c", "asset_type": "TABLE", "status": "PENDING"}}
    ticks = iter(range(0, 10_000, 100))
    with pytest.raises(RemoteError):
        asset_ops.wait_active(fake, ROOM, "TABLE", "a.b.c", interval=0, timeout=600, sleep=lambda _s: None,
                              clock=lambda: next(ticks))


def test_destructive_actions_skipped_unless_allowed(m, fake):
    seeded(m, fake)
    fake.assets[ROOM][("TABLE", "creator.study.legacy")] = {
        "name": "creator.study.legacy", "asset_type": "TABLE", "owner_collaborator_alias": "creator",
        "status": "ACTIVE", "table_local_details": {"local_name": "main_cr.study.legacy"}}
    plan = make_plan(m, fake, allow_destructive=False)
    assert [(a.op, a.name) for a in plan.actions] == [("remove", "creator.study.legacy")]
    res, _ = run(m, fake, plan, run_id="20261209T140000Z-eeeeee")
    assert res.status == "ok" and [a.status for a in res.actions] == [ap.SKIPPED_DESTRUCTIVE]
    assert ("TABLE", "creator.study.legacy") in fake.assets[ROOM]

    plan2 = make_plan(m, fake, allow_destructive=True)
    res2, _ = run(m, fake, plan2, run_id="20261209T140500Z-ffffff")
    assert [a.status for a in res2.actions] == [ap.APPLIED]
    assert ("TABLE", "creator.study.legacy") not in fake.assets[ROOM]


def test_room_update_sends_only_changed_fields(m, fake):
    seeded(m, fake)
    fake.rooms[ROOM]["comment"] = "stale comment"
    plan = make_plan(m, fake)
    assert [(a.type, a.op) for a in plan.actions] == [("room", "update")]
    res, _ = run(m, fake, plan, run_id="20261209T150000Z-aaaaaa")
    assert [a.status for a in res.actions] == [ap.APPLIED]
    assert set(fake.last_update) == {"comment"}
    assert make_plan(m, fake).actions == ()


def test_approval_is_required(m, fake):
    plan = make_plan(m)
    with pytest.raises(ApprovalError) as ei:
        ap.apply_plan(ctx_for(fake), plan, None, fake, manifest=m, notebook_exporter=exporter, store=MemStore())
    assert ei.value.exit_code == 30
    other = GateResult(approval="approved", plan_id=plan.plan_id, plan_sha256="f" * 64)
    with pytest.raises(ApprovalRejected) as ei2:
        ap.apply_plan(ctx_for(fake), plan, other, fake, manifest=m, notebook_exporter=exporter, store=MemStore())
    assert ei2.value.reason == "hash_mismatch"
    assert fake.calls == []


def test_edited_plan_json_is_rejected(m, fake):
    plan = make_plan(m)
    d = json.loads(plan.to_json())
    d["actions"][0]["name"] = "someone_elses_room"
    with pytest.raises(ValueError):
        ap.apply_plan(ctx_for(fake), d, gate(plan), fake, manifest=m, store=MemStore())


def test_fixed_drift_plan_exits_20(m, fake):
    seeded(m, fake)
    fake.rooms[ROOM]["remote_detailed_info"]["region"] = "us-west-2"
    plan = make_plan(m, fake)
    with pytest.raises(FixedDriftError) as ei:
        run(m, fake, plan, run_id="20261209T160000Z-aaaaaa")
    assert ei.value.exit_code == 20


def test_post_create_assertion_mismatch_exits_20(m, fake):
    fake.on_create = lambda d: d["remote_detailed_info"].update(region="eu-west-1")
    with pytest.raises(FixedDriftError) as ei:
        run(m, fake, make_plan(m), store=(store := MemStore()))
    assert ei.value.exit_code == 20 and "region" in str(ei.value)
    assert record(store)["exit_code"] == 20


def test_csp_mismatch_marks_collaborators_blocked(m, fake):
    fake.csp_mismatch = True
    res, store = run(m, fake, make_plan(m))
    assert res.status == "ok"
    assert res.blocked_collaborators == ["partner_a"]
    assert record(store)["blocked_collaborators"] == ["partner_a"]


def test_room_name_comes_from_the_plan_and_desired_assets_override(m, fake):
    """Session 12 reuse: the executor needs no manifest when desired asset bodies are passed."""
    from cleanroomsdk import builders

    plan = make_plan(m)
    bodies = {(b.asset_type.value, b.name): b for b in builders.build_assets(m, exporter)}
    res = ap.apply_plan(ctx_for(fake), plan, gate(plan), fake, desired_assets=bodies, store=MemStore(),
                        retry_opts=RETRY, poll_opts=POLL)
    assert res.status == "ok" and res.room == plan.room == ROOM


# ----------------------------------------------------------------------------- helper unit tests

def test_catalog_quota_error_classification():
    assert governance.is_catalog_quota_error(BadRequest(QUOTA_MSG))
    assert not governance.is_catalog_quota_error(BadRequest("catalog name already exists"))
    assert not governance.is_catalog_quota_error(BadRequest("NOT_ELIGIBLE"))


def test_apply_grants_is_idempotent(fake):
    fake.grant_state[ROOM] = {}
    st, change = governance.apply_grants(fake, ROOM, "runner@example.com", add=["EXECUTE_CLEAN_ROOM_TASK"])
    assert st == governance.APPLIED and change["add"] == ["EXECUTE_CLEAN_ROOM_TASK"]
    st2, _ = governance.apply_grants(fake, ROOM, "runner@example.com", add=["EXECUTE_CLEAN_ROOM_TASK"])
    assert st2 == governance.CONVERGED
    st3, change3 = governance.apply_grants(fake, ROOM, "runner@example.com", remove=["EXECUTE_CLEAN_ROOM_TASK"])
    assert st3 == governance.APPLIED and change3["remove"] == ["EXECUTE_CLEAN_ROOM_TASK"]
    assert fake.count("grants.update") == 2


def test_rule_add_and_delete_are_idempotent(fake):
    fake.rules[ROOM] = []
    rule = {"runner_collaborator_alias": "partner_a", "author_collaborator_alias": "creator"}
    st, live = governance.add_rule(fake, ROOM, rule)
    assert st == governance.APPLIED and live["rule_id"] == "r1"
    assert governance.add_rule(fake, ROOM, rule)[0] == governance.CONVERGED
    assert governance.delete_rule(fake, ROOM, rule_id="r1") == governance.APPLIED
    assert governance.delete_rule(fake, ROOM, rule_id="r1") == governance.CONVERGED


def test_remove_asset_absent_is_converged(fake):
    fake.assets[ROOM] = {}
    assert asset_ops.remove_asset(fake, ROOM, "TABLE", "creator.study.none") == asset_ops.CONVERGED
