"""Diff engine and deterministic plan (session 06, L200-B, L300 §3.2-§3.3). Offline only.

Golden plans live in tests/golden/plans/<case>.plan.json / .plan.md. To regenerate them after an
intended change, run with CRSDK_UPDATE_GOLDEN=1 and review the diff.
"""
from __future__ import annotations

import copy
import json
import os
import pathlib
import random

import pytest

from cleanroomsdk.approval.provider import plan_field
from cleanroomsdk.errors import ExitCode, FixedDriftError, ManifestError
from cleanroomsdk.room.diff import FIELD_CLASS, FieldClass, compute_plan, is_destructive
from cleanroomsdk.room.plan import Plan, write_plan
from cleanroomsdk.room.snapshot import LiveSnapshot
from cleanroomsdk.util.hashing import sha256_of

GOLDEN = pathlib.Path(__file__).resolve().parents[1] / "golden" / "plans"
CREATOR_GMID = "aws:us-east-1:00000000-0000-0000-0000-000000000000"
PARTNER_GMID = "aws:us-east-1:11111111-1111-1111-1111-111111111111"
CREATED_AT = "2026-12-09T12:00:00Z"
AUTHOR = "planner@example.com"
DEV_VARS = dict(
    owner_principal="owner@example.com", approver_principal="approver@example.com",
    runner_principal="runner@example.com", reviewer_principal="reviewer@example.com",
    browser_principal="browser@example.com", partner_a_global_metastore_id=PARTNER_GMID,
    partner_a_email="steward@partner-a.example.com", regulated=False, expected_compliance_standards=[])


def exporter(path: str) -> str:
    return "B64:" + path.rsplit("/", 1)[-1]


@pytest.fixture
def m(load):
    return load("two_party_approval", env="dev", **DEV_VARS)


def converged_raw() -> dict:
    """Raw SDK as_dict() payloads for a room that matches the dev two_party_approval manifest
    (shapes as in tests/fixtures/live/room_with_assets.json)."""
    creator = {"collaborator_alias": "creator", "display_name": "study_xyz", "global_metastore_id": CREATOR_GMID,
               "organization_name": "creator-org"}
    return {
        "room": {
            "name": "study_xyz", "owner": "owner@example.com", "comment": "Cohort overlap study between creator and partner_a",
            "local_collaborator_alias": "creator", "status": "ACTIVE", "created_at": 1796809340078,
            "updated_at": 1796809517184,
            "output_catalog": {"catalog_name": "study_xyz_output", "status": "CREATED"},
            "remote_detailed_info": {
                "central_clean_room_id": "0f7e1c2a-3b4d-4e5f-8a9b-c0d1e2f3a4b5",
                "cloud_vendor": "aws", "region": "us-east-1",
                "collaborators": [dict(creator), {
                    "collaborator_alias": "partner_a", "display_name": "study_xyz_partner_a",
                    "global_metastore_id": PARTNER_GMID, "invite_recipient_email": "steward@partner-a.example.com",
                    "organization_name": "Partner A"}],
                "compliance_security_profile": {"is_enabled": False},
                "creator": dict(creator),
                "egress_network_policy": {"internet_access": {"restriction_mode": "RESTRICTED_ACCESS"}},
                "enable_shared_output": True,
            },
        },
        "assets": [
            {"name": "creator.study.cohort", "asset_type": "TABLE", "owner_collaborator_alias": "creator",
             "status": "ACTIVE", "added_at": 1, "table_local_details": {"local_name": "main_cr.study.cohort"}},
            {"name": "creator.study.cohort_summary", "asset_type": "VIEW", "owner_collaborator_alias": "creator",
             "status": "ACTIVE", "added_at": 2,
             "view_local_details": {"local_name": "main_cr.study.cohort_summary"}},
            {"name": "overlap.ipynb", "asset_type": "NOTEBOOK_FILE", "owner_collaborator_alias": "creator",
             "status": "ACTIVE", "added_at": 3,
             "notebook": {"etag": "e1", "notebook_content": exporter("overlap.ipynb"),
                          "runner_collaborator_aliases": ["partner_a"], "review_state": "APPROVED"}},
            {"name": "partner_a.shared.keys", "asset_type": "TABLE", "owner_collaborator_alias": "partner_a",
             "status": "ACTIVE", "added_at": 4},
        ],
        "rules": [],
        "grants": [
            {"principal": "runner@example.com", "privileges": ["EXECUTE_CLEAN_ROOM_TASK"]},
            {"principal": "reviewer@example.com", "privileges": ["MODIFY_CLEAN_ROOM"]},
            {"principal": "browser@example.com", "privileges": ["BROWSE"]},
        ],
    }


def snap(raw: dict) -> LiveSnapshot:
    return LiveSnapshot.from_raw(raw["room"], raw["assets"], raw["rules"], raw["grants"])


def plan_for(m, raw: dict | None, allow_destructive: bool = False, **kw) -> Plan:
    s = LiveSnapshot(room=None) if raw is None else snap(raw)
    return compute_plan(m, s, AUTHOR, allow_destructive, creator_global_metastore_id=CREATOR_GMID,
                        notebook_exporter=exporter, created_at=CREATED_AT, **kw)


# ------------------------------------------------------------------------------- golden scenarios

def case_create_from_scratch(m):
    return plan_for(m, None)


def case_no_op(m):
    return plan_for(m, converged_raw())


def case_add_asset(m):
    raw = converged_raw()
    raw["assets"] = [a for a in raw["assets"] if a["asset_type"] != "VIEW"]
    return plan_for(m, raw)


def case_remove_asset(m):
    raw = converged_raw()
    raw["assets"].append({"name": "creator.study.legacy", "asset_type": "TABLE", "owner_collaborator_alias": "creator",
                          "status": "ACTIVE", "table_local_details": {"local_name": "main_cr.study.legacy"}})
    return plan_for(m, raw, allow_destructive=False)


def case_fixed_drift(m):
    raw = converged_raw()
    rdi = raw["room"]["remote_detailed_info"]
    rdi["region"] = "us-west-2"
    rdi["egress_network_policy"] = {"internet_access": {"restriction_mode": "FULL_ACCESS"}}
    return plan_for(m, raw)


CASES = {
    "create_from_scratch": case_create_from_scratch,
    "no_op": case_no_op,
    "add_asset": case_add_asset,
    "remove_asset": case_remove_asset,
    "fixed_drift": case_fixed_drift,
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_golden_plan(m, case):
    plan = CASES[case](m)
    rendered = {"plan.json": plan.to_json(), "plan.md": plan.to_markdown()}
    for kind, text in rendered.items():
        path = GOLDEN / f"{case}.{kind}"
        if os.environ.get("CRSDK_UPDATE_GOLDEN"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        assert path.exists(), f"missing golden {path}; run with CRSDK_UPDATE_GOLDEN=1"
        assert text == path.read_text(encoding="utf-8"), f"{case}.{kind} differs from golden"


# ----------------------------------------------------------------------------------- scenarios

def test_create_from_scratch(m):
    plan = case_create_from_scratch(m)
    ops = [(a.seq, a.phase, a.op, a.type, a.name) for a in plan.actions]
    assert ops[0] == (1, 0, "create", "room", "study_xyz")
    assert [o[3] for o in ops[1:4]] == ["TABLE", "VIEW", "NOTEBOOK_FILE"]
    assert ops[4][3] == "output_catalog" and ops[4][4] == "study_xyz_output"
    assert [o[4] for o in ops[5:]] == ["browser@example.com", "reviewer@example.com", "runner@example.com"]
    assert not plan.room_exists and not plan.fixed_drift and not plan.destructive_actions
    assert plan.actions[0].detail["remote_detailed_info"]["collaborators"][0]["global_metastore_id"] == CREATOR_GMID


def test_create_needs_creator_gmid(m):
    with pytest.raises(ManifestError):
        compute_plan(m, LiveSnapshot(room=None), AUTHOR)


def test_no_op_ignores_partner_assets(m):
    plan = case_no_op(m)
    assert plan.is_noop and plan.actions == ()
    assert plan.to_markdown().count("No changes.") == 1


def test_no_op_without_exporter(m):
    plan = compute_plan(m, snap(converged_raw()), AUTHOR, created_at=CREATED_AT)
    assert plan.is_noop


def test_add_asset(m):
    plan = case_add_asset(m)
    assert [(a.op, a.type, a.name) for a in plan.actions] == [("add", "VIEW", "creator.study.cohort_summary")]
    assert plan.actions[0].field_class == ("MUTABLE_ASSET",) and not plan.actions[0].destructive


def test_remove_asset_is_destructive_and_not_applied(m):
    plan = case_remove_asset(m)
    (a,) = plan.actions
    assert (a.op, a.name, a.destructive) == ("remove", "creator.study.legacy", True)
    assert plan.destructive_actions == ({"seq": 1, "op": "remove", "type": "TABLE", "name": "creator.study.legacy"},)
    assert plan.applicable_actions() == ()
    assert "NOT applied" in plan.to_markdown()
    allowed = plan_for(m, _with_legacy(), allow_destructive=True)
    assert allowed.applicable_actions() == allowed.actions
    assert allowed.plan_sha256 != plan.plan_sha256


def _with_legacy() -> dict:
    raw = converged_raw()
    raw["assets"].append({"name": "creator.study.legacy", "asset_type": "TABLE", "owner_collaborator_alias": "creator",
                          "table_local_details": {"local_name": "main_cr.study.legacy"}})
    return raw


def test_local_name_change_is_remove_plus_add(m):
    raw = converged_raw()
    raw["assets"][0]["table_local_details"]["local_name"] = "other_cat.study.cohort"
    plan = plan_for(m, raw)
    assert [(a.op, a.type, a.destructive) for a in plan.actions] == [("remove", "TABLE", True), ("add", "TABLE", True)]
    assert plan.actions[0].seq < plan.actions[1].seq


def test_notebook_updates(m):
    raw = converged_raw()
    nb = raw["assets"][2]["notebook"]
    nb["runner_collaborator_aliases"] = ["creator", "partner_a"]
    nb["notebook_content"] = "B64:old"
    (a,) = plan_for(m, raw).actions
    assert (a.op, a.type, a.name) == ("update", "NOTEBOOK_FILE", "overlap")
    assert set(a.detail["changes"]) == {"runners", "content_sha256"}
    assert "approvals reset" in a.note and a.detail["live_name"] == "overlap.ipynb"


def test_room_mutable_update(m):
    raw = converged_raw()
    raw["room"]["comment"] = "old"
    raw["room"]["remote_detailed_info"]["enable_shared_output"] = False
    (a,) = plan_for(m, raw).actions
    assert (a.phase, a.op, a.type) == (1, "update", "room")
    assert a.detail["changes"] == {"comment": {"from": "old", "to": "Cohort overlap study between creator and partner_a"},
                                   "enable_shared_output": {"from": False, "to": True}}
    assert a.field_class == ("MUTABLE_ROOM",)


def test_grants_add_and_revoke(m):
    raw = converged_raw()
    raw["grants"] = [{"principal": "runner@example.com", "privileges": ["EXECUTE_CLEAN_ROOM_TASK", "BROWSE"]},
                     {"principal": "reviewer@example.com", "privileges": ["MODIFY_CLEAN_ROOM"]},
                     {"principal": "owner@example.com", "privileges": ["MANAGE"]}]
    plan = plan_for(m, raw)
    got = [(a.op, a.name, a.destructive, a.detail.get("add") or a.detail.get("remove")) for a in plan.actions]
    assert got == [("grant", "browser@example.com", False, ["BROWSE"]),
                   ("revoke", "runner@example.com", True, ["BROWSE"])]  # room owner never revoked


def test_undeclared_rule_is_warned_not_deleted(m):
    # D8 (owner, 2026-12-09): a live auto-approval rule the manifest does not declare is never deleted;
    # the plan reports it as an unmanaged_auto_approval_rule warning and stays a no-op.
    raw = converged_raw()
    raw["rules"] = [{"rule_id": "r1", "author_collaborator_alias": "creator", "runner_collaborator_alias": "partner_a",
                     "created_at": 5}]
    plan = plan_for(m, raw)
    assert plan.actions == ()
    assert any(w.startswith("unmanaged_auto_approval_rule") and "r1" in w for w in plan.warnings)


def test_output_catalog_create_once(m):
    raw = converged_raw()
    raw["room"]["output_catalog"] = {"status": "NOT_CREATED"}
    (a,) = plan_for(m, raw).actions
    assert (a.phase, a.op, a.name) == (3, "create", "study_xyz_output")
    raw["room"]["output_catalog"] = {"catalog_name": "other_output", "status": "CREATED"}
    plan = plan_for(m, raw)
    assert plan.actions == () and any("create-once" in w for w in plan.warnings)


# ---------------------------------------------------------------------------------- fixed drift

def test_fixed_drift_reported_not_applied(m):
    plan = case_fixed_drift(m)
    assert [d["path"] for d in plan.fixed_drift] == ["remote_detailed_info.region",
                                                      "remote_detailed_info.egress_network_policy"]
    assert plan.actions == ()
    assert "**DRIFT**" in plan.to_markdown()


def test_fixed_drift_exit_20_after_render(m):
    plan = case_fixed_drift(m)
    written: dict[str, str] = {}
    with pytest.raises(FixedDriftError) as ei:
        write_plan(plan, lambda name, text: written.__setitem__(name, text))
    assert ei.value.exit_code == ExitCode.FIXED_DRIFT == 20
    assert set(written) == {"plan.json", "plan.md"}
    assert json.loads(written["plan.json"])["fixed_drift"]


@pytest.mark.parametrize("mutate,path", [
    (lambda r: r["room"]["remote_detailed_info"]["collaborators"].pop(), "remote_detailed_info.collaborators"),
    (lambda r: r["room"]["remote_detailed_info"]["collaborators"][1].update(global_metastore_id="aws:us-east-1:x"),
     "remote_detailed_info.collaborators"),
    (lambda r: r["room"]["remote_detailed_info"].update(package_provider_collaborator_alias="creator"),
     "remote_detailed_info.package_provider_collaborator_alias"),
    (lambda r: r["room"]["remote_detailed_info"].update(cloud_vendor="azure"), "remote_detailed_info.cloud_vendor"),
    (lambda r: r["room"].update(name="other"), "name"),
])
def test_each_fixed_field(m, mutate, path):
    raw = converged_raw()
    mutate(raw)
    plan = plan_for(m, raw)
    assert [d["path"] for d in plan.fixed_drift] == [path]
    with pytest.raises(FixedDriftError):
        plan.raise_for_fixed_drift()


def test_no_drift_write_plan_ok(m):
    out = write_plan(case_add_asset(m), lambda *_: None)
    assert set(out) == {"plan.json", "plan.md"}


# ------------------------------------------------------------------------------- determinism

def test_same_inputs_byte_identical(m):
    assert case_remove_asset(m).to_json() == case_remove_asset(m).to_json()
    assert case_create_from_scratch(m).to_markdown() == case_create_from_scratch(m).to_markdown()


def test_live_order_does_not_change_plan(m):
    raw = _with_legacy()
    shuffled = copy.deepcopy(raw)
    rng = random.Random(7)
    for k in ("assets", "grants"):
        rng.shuffle(shuffled[k])
    shuffled["room"]["remote_detailed_info"]["collaborators"].reverse()
    assert plan_for(m, raw).to_json() == plan_for(m, shuffled).to_json()


def test_plan_sha256_formula_and_inputs(m):
    plan = case_add_asset(m)
    later = compute_plan(m, snap(_without_view()), "someone@else.com", creator_global_metastore_id=CREATOR_GMID,
                         notebook_exporter=exporter, created_at="2027-01-01T00:00:00Z")
    assert later.plan_sha256 == plan.plan_sha256  # author and created_at are not hashed
    assert later.plan_id != plan.plan_id
    assert plan.plan_id == f"2026-12-09T12-00-00Z_{plan.plan_sha256[:6]}"
    from cleanroomsdk.util.hashing import canonical_json
    expected = sha256_of(plan.manifest_sha256 + plan.live_snapshot_sha256
                         + canonical_json([a.to_dict() for a in plan.actions]) + "false")
    assert plan.plan_sha256 == expected


def _without_view() -> dict:
    raw = converged_raw()
    raw["assets"] = [a for a in raw["assets"] if a["asset_type"] != "VIEW"]
    return raw


def test_json_round_trip_and_tamper_check(m):
    plan = case_remove_asset(m)
    again = Plan.from_json(plan.to_json())
    assert again.to_json() == plan.to_json()
    d = json.loads(plan.to_json())
    d["actions"][0]["destructive"] = False
    with pytest.raises(ValueError):
        Plan.from_dict(d)


def test_ordering_by_phase_and_rank(m):
    plan = case_create_from_scratch(m)
    keys = [(a.phase, a.rank) for a in plan.actions]
    assert keys == sorted(keys)
    assert [a.seq for a in plan.actions] == list(range(1, len(plan.actions) + 1))


# ------------------------------------------------------------------------- classification & gate

def test_field_class_table():
    assert FIELD_CLASS["remote_detailed_info.egress_network_policy"] == (FieldClass.FIXED,)
    for key in ("asset.remove", "asset.local_name", "grant.remove", "rule.delete"):
        assert is_destructive(key)
    for key in ("asset.add", "asset.update", "grant.add", "rule.add", "output_catalog.create", "owner"):
        assert not is_destructive(key)


def test_plan_fields_read_by_approval_gate(m):
    plan = case_remove_asset(m)
    for obj in (plan, plan.to_dict()):
        assert plan_field(obj, "plan_sha256") == plan.plan_sha256
        assert plan_field(obj, "live_snapshot_sha256") == plan.live_snapshot_sha256
        assert plan_field(obj, "plan_id") == plan.plan_id
        assert plan_field(obj, "author") == AUTHOR
        assert plan_field(obj, "created_at") == CREATED_AT
        assert plan_field(obj, "room") == "study_xyz"
        assert len(tuple(plan_field(obj, "destructive_actions"))) == 1


def test_markdown_fixed_settings_first(m):
    md = case_create_from_scratch(m).to_markdown()
    assert md.index("## Settings you can't change later") < md.index("## Destructive actions") < md.index("## Actions")


def test_packaged_rules_rejected(load):
    pk = load("packaged_jar_provider")
    if not pk.auto_approval_rules:
        pk = pk.__class__(**{**pk.__dict__, "auto_approval_rules": (
            __import__("cleanroomsdk.manifest.model", fromlist=["AutoApprovalRule"]).AutoApprovalRule("partner_b"),)})
    with pytest.raises(ManifestError):
        compute_plan(pk, LiveSnapshot(room=None), AUTHOR, creator_global_metastore_id="aws:eu-west-1:0",
                     notebook_exporter=exporter)
