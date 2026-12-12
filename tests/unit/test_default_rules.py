"""Platform default auto-approval rules (Build 2 session 22, D8). Offline only.

Recorded rule lists follow the wave 2-0 finding: a self-invite room gets one platform rule per side
about 100 ms after creation (author = the other collaborator, rule owner = runner).
"""
from __future__ import annotations

import pytest

from cleanroomsdk.room import default_rules as dr
from cleanroomsdk.room.diff import compute_plan
from cleanroomsdk.room.snapshot import LiveSnapshot

ROOM_CREATED_MS = 1796809340078
CREATOR_GMID = "aws:us-east-1:00000000-0000-0000-0000-000000000000"
PARTNER_GMID = "aws:us-east-1:11111111-1111-1111-1111-111111111111"
DEV_VARS = dict(
    owner_principal="owner@example.com", approver_principal="approver@example.com",
    runner_principal="runner@example.com", reviewer_principal="reviewer@example.com",
    browser_principal="browser@example.com", partner_a_global_metastore_id=PARTNER_GMID,
    partner_a_email="steward@partner-a.example.com", regulated=False, expected_compliance_standards=[])
ALIASES = {"creator", "partner_a"}

# Recorded shape of the two platform rules on a self-invite room (rule ids shortened).
RECORDED_DEFAULTS = [
    {"rule_id": "r-creator", "clean_room_name": "crsdk_demo", "author_collaborator_alias": "partner_a",
     "runner_collaborator_alias": "creator", "rule_owner_collaborator_alias": "creator",
     "created_at": ROOM_CREATED_MS + 98},
    {"rule_id": "r-partner", "clean_room_name": "crsdk_demo", "author_collaborator_alias": "creator",
     "runner_collaborator_alias": "partner_a", "rule_owner_collaborator_alias": "partner_a",
     "created_at": ROOM_CREATED_MS + 104},
]


def test_recorded_defaults_are_platform_default_with_timing():
    got = dr.classify_rules(RECORDED_DEFAULTS, aliases=ALIASES, room_created_at=ROOM_CREATED_MS)
    assert [(c.name, c.kind, c.basis) for c in got] == [
        ("creator->partner_a", dr.PLATFORM_DEFAULT, "shape+timing"),
        ("partner_a->creator", dr.PLATFORM_DEFAULT, "shape+timing"),
    ]


def test_shape_only_when_times_unknown():
    rule = {k: v for k, v in RECORDED_DEFAULTS[0].items() if k != "created_at"}
    c = dr.classify_rule(rule, aliases=ALIASES, room_created_at=ROOM_CREATED_MS)
    assert (c.kind, c.basis) == (dr.PLATFORM_DEFAULT, "shape")
    assert dr.classify_rule(RECORDED_DEFAULTS[0], aliases=ALIASES).basis == "shape"


def test_late_rule_is_undeclared():
    late = {**RECORDED_DEFAULTS[0], "created_at": ROOM_CREATED_MS + 2 * 3600 * 1000}
    c = dr.classify_rule(late, aliases=ALIASES, room_created_at=ROOM_CREATED_MS)
    assert c.kind == dr.UNDECLARED and "after the room" in c.basis


def test_iso_timestamps_are_compared():
    rule = {**RECORDED_DEFAULTS[0], "created_at": "2026-12-12T10:00:00.100Z"}
    c = dr.classify_rule(rule, aliases=ALIASES, room_created_at="2026-12-12T10:00:00Z")
    assert (c.kind, c.basis) == (dr.PLATFORM_DEFAULT, "shape+timing")
    assert dr.to_epoch_ms("not a time") is None and dr.to_epoch_ms(None) is None


@pytest.mark.parametrize("change, reason", [
    ({"author_scope": "ANY_AUTHOR", "author_collaborator_alias": None}, "author_scope"),
    ({"author_collaborator_alias": "creator"}, "author is the runner"),
    ({"author_collaborator_alias": "partner_z"}, "not a room collaborator"),
    ({"rule_owner_collaborator_alias": "partner_a"}, "not the runner"),
    ({"runner_collaborator_alias": None}, "missing"),
])
def test_non_default_shapes_are_undeclared(change, reason):
    c = dr.classify_rule({**RECORDED_DEFAULTS[0], **change}, aliases=ALIASES, room_created_at=ROOM_CREATED_MS)
    assert c.kind == dr.UNDECLARED and reason in c.basis


def test_defaults_sort_before_undeclared_and_aliases_from_room():
    odd = {"rule_id": "r-odd", "author_scope": "ANY_AUTHOR", "runner_collaborator_alias": "creator"}
    room = {"remote_detailed_info": {"creator": {"collaborator_alias": "creator"},
                                     "collaborators": [{"collaborator_alias": "partner_a"}]}}
    assert dr.collaborator_aliases(room) == ALIASES
    got = dr.classify_rules([odd, *RECORDED_DEFAULTS], aliases=dr.collaborator_aliases(room))
    assert [c.kind for c in got] == [dr.PLATFORM_DEFAULT, dr.PLATFORM_DEFAULT, dr.UNDECLARED]


def test_summary_section_lists_groups_separately():
    odd = {"rule_id": "r-odd", "author_scope": "ANY_AUTHOR", "runner_collaborator_alias": "creator"}
    lines = dr.summary_section(dr.classify_rules([odd, *RECORDED_DEFAULTS], aliases=ALIASES,
                                                 room_created_at=ROOM_CREATED_MS))
    text = "\n".join(lines)
    assert text.index("### Platform default rules") < text.index("`partner_a->creator`")
    assert text.index("### Undeclared rules") < text.index("`ANY_AUTHOR->creator`")
    assert "Nothing was deleted (D8)" in text and "clean-room-auto-approval-rules delete" in text
    assert dr.summary_section([])[-2] == "* none"


# ------------------------------------------------------------------------------------------ plan

def _raw_room() -> dict:
    creator = {"collaborator_alias": "creator", "display_name": "study_xyz", "global_metastore_id": CREATOR_GMID,
               "organization_name": "creator-org"}
    return {
        "name": "study_xyz", "owner": "owner@example.com", "comment": "Cohort overlap study between creator and partner_a",
        "local_collaborator_alias": "creator", "status": "ACTIVE", "created_at": ROOM_CREATED_MS,
        "output_catalog": {"catalog_name": "study_xyz_output", "status": "CREATED"},
        "remote_detailed_info": {
            "central_clean_room_id": "0f7e1c2a-3b4d-4e5f-8a9b-c0d1e2f3a4b5", "cloud_vendor": "aws",
            "region": "us-east-1",
            "collaborators": [dict(creator), {
                "collaborator_alias": "partner_a", "display_name": "study_xyz_partner_a",
                "global_metastore_id": PARTNER_GMID, "invite_recipient_email": "steward@partner-a.example.com",
                "organization_name": "Partner A"}],
            "creator": dict(creator),
            "egress_network_policy": {"internet_access": {"restriction_mode": "RESTRICTED_ACCESS"}},
            "enable_shared_output": True,
        },
    }


def _plan(m, rules):
    s = LiveSnapshot.from_raw(_raw_room(), [], rules, [])
    return compute_plan(m, s, "planner@example.com", creator_global_metastore_id=CREATOR_GMID,
                        created_at="2026-12-12T12:00:00Z")


@pytest.fixture
def m(load):
    return load("two_party_approval", env="dev", **DEV_VARS)


def test_plan_lists_defaults_then_undeclared_and_never_deletes(m):
    odd = {"rule_id": "r-odd", "author_scope": "ANY_AUTHOR", "runner_collaborator_alias": "creator"}
    plan = _plan(m, [odd, *RECORDED_DEFAULTS])
    assert not [a for a in plan.actions if a.type == "rule"]
    rule_w = [w for w in plan.warnings if w.startswith(dr.UNMANAGED_RULE_WARNING)]
    assert [w.split(":")[0] for w in rule_w] == [
        "unmanaged_auto_approval_rule (platform_default)", "unmanaged_auto_approval_rule (platform_default)",
        "unmanaged_auto_approval_rule (undeclared)"]
    assert "r-odd" in rule_w[2]
    assert plan.warnings[-1].startswith(dr.REMOVAL_WARNING)
    md = plan.to_markdown()
    assert "unmanaged_auto_approval_rule (platform_default): creator->partner_a (rule_id r-partner)" in md
    assert "clean-room-auto-approval-rules delete" in md


def test_plan_without_unmanaged_rules_has_no_rule_warnings(m):
    plan = _plan(m, [])
    assert not [w for w in plan.warnings if w.startswith((dr.UNMANAGED_RULE_WARNING, dr.REMOVAL_WARNING))]
