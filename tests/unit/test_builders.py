"""Desired-state builders (session 05, L300 \u00a72.1-\u00a72.3): `.as_dict()` compared to expected JSON."""
from __future__ import annotations

import dataclasses

import pytest
from databricks.sdk.service.cleanrooms import CleanRoomAssetAssetType as T

from cleanroomsdk import builders as b
from cleanroomsdk.errors import ManifestError
from cleanroomsdk.manifest.model import Asset, AutoApprovalRule

CREATOR_GMID_US = "aws:us-east-1:00000000-0000-0000-0000-000000000000"
CREATOR_GMID_EU = "aws:eu-west-1:00000000-0000-0000-0000-000000000000"
PARTNER_A_GMID = "aws:us-east-1:11111111-1111-1111-1111-111111111111"
TWO_PARTY_VARS = dict(
    owner_principal="owner@example.com", approver_principal="approver@example.com",
    runner_principal="runner@example.com", reviewer_principal="reviewer@example.com",
    browser_principal="browser@example.com", partner_a_global_metastore_id=PARTNER_A_GMID,
    partner_a_email="steward@partner-a.example.com", regulated=True, expected_compliance_standards=["HIPAA"])


def fake_exporter(path: str) -> str:
    return "B64:" + path.rsplit("/", 1)[-1]


@pytest.fixture
def two_party(load):
    return load("two_party_approval", **TWO_PARTY_VARS)


@pytest.fixture
def packaged(load):
    return load("packaged_jar_provider")


# ------------------------------------------------------------------------------------------ room

def test_two_party_clean_room(two_party):
    assert b.build_clean_room(two_party, creator_global_metastore_id=CREATOR_GMID_US).as_dict() == {
        "name": "study_xyz",
        "owner": "owner@example.com",
        "comment": "Cohort overlap study between creator and partner_a",
        "enable_shared_output": True,
        "remote_detailed_info": {
            "cloud_vendor": "aws",
            "region": "us-east-1",
            "collaborators": [
                {"collaborator_alias": "creator", "global_metastore_id": CREATOR_GMID_US},
                {"collaborator_alias": "partner_a", "global_metastore_id": PARTNER_A_GMID,
                 "invite_recipient_email": "steward@partner-a.example.com",
                 "invite_recipient_workspace_id": 1234567890123456},
            ],
            "egress_network_policy": {"internet_access": {"restriction_mode": "RESTRICTED_ACCESS"}},
        },
    }


def test_packaged_clean_room(packaged):
    d = b.build_clean_room(packaged, creator_global_metastore_id=CREATOR_GMID_EU).as_dict()
    assert d == {
        "name": "study_xyz",
        "owner": "cr-owner@provider.example.com",
        "comment": "Packaged risk-scoring room; provider logic hidden from the consumer",
        "enable_shared_output": False,
        "remote_detailed_info": {
            "cloud_vendor": "aws",
            "region": "eu-west-1",
            "package_provider_collaborator_alias": "creator",
            "collaborators": [
                {"collaborator_alias": "creator", "global_metastore_id": CREATOR_GMID_EU},
                {"collaborator_alias": "partner_b",
                 "global_metastore_id": "aws:eu-west-1:22222222-2222-2222-2222-222222222222",
                 "invite_recipient_email": "steward@partner-b.example.com",
                 "invite_recipient_workspace_id": 3456789012345678},
            ],
            "egress_network_policy": {"internet_access": {
                "restriction_mode": "RESTRICTED_ACCESS",
                "allowed_internet_destinations": [
                    {"destination": "api.provider.example.com", "type": "FQDN", "protocol": "TCP"}],
            }},
        },
    }
    # packaged rooms are two-party: exactly one invited collaborator
    invited = [c for c in d["remote_detailed_info"]["collaborators"] if "invite_recipient_email" in c]
    assert len(invited) == 1


def test_room_never_sets_output_only_or_ignored_fields(two_party, packaged):
    for m in (two_party, packaged):
        room = b.build_clean_room(m, creator_global_metastore_id=CREATOR_GMID_US)
        rd = room.remote_detailed_info
        assert rd.creator is None                        # output-only (S2)
        assert rd.compliance_security_profile is None    # ignored on create; preflight P07
        assert room.status is None and room.output_catalog is None
        creator = rd.collaborators[0]
        assert creator.invite_recipient_email is None and creator.invite_recipient_workspace_id is None


def test_full_egress_and_missing_creator_gmid(two_party):
    m = dataclasses.replace(two_party, egress="full")
    assert b.build_egress_policy(m).as_dict() == {"internet_access": {"restriction_mode": "FULL_ACCESS"}}
    with pytest.raises(ManifestError):
        b.build_clean_room(two_party, creator_global_metastore_id="")


# ---------------------------------------------------------------------------------------- assets

def test_two_party_assets(two_party):
    assert [a.as_dict() for a in b.build_assets(two_party, fake_exporter)] == [
        {"name": "creator.study.cohort", "asset_type": "TABLE",
         "table_local_details": {"local_name": "main_cr.study.cohort"}},
        {"name": "creator.study.cohort_summary", "asset_type": "VIEW",
         "view_local_details": {"local_name": "main_cr.study.cohort_summary"}},
        {"name": "overlap", "asset_type": "NOTEBOOK_FILE",
         "notebook": {"notebook_content": "B64:overlap.ipynb", "runner_collaborator_aliases": ["partner_a"],
                      "environment_version": "4",
                      "description": "Patient-key overlap counts with small-cell suppression"}},
    ]


def test_packaged_assets(packaged):
    assert [a.as_dict() for a in b.build_assets(packaged, fake_exporter)] == [
        {"name": "creator.study.reference_features", "asset_type": "TABLE",
         "table_local_details": {"local_name": "main_cr.study.reference_features"}},
        {"name": "creator.study.jars", "asset_type": "VOLUME",
         "volume_local_details": {"local_name": "main_cr.study.jars"}},
        {"name": "score_cohort", "asset_type": "NOTEBOOK_FILE",
         "notebook": {"notebook_content": "B64:score_cohort.ipynb", "runner_collaborator_aliases": ["partner_b"],
                      "environment_version": "4",
                      "description": "Scores the consumer's cohort with the provider's UDF"}},
        {"name": "full_recalibration", "asset_type": "JAR_ANALYSIS",
         "jar_analysis": {"main_class_name": "com.provider.Recalibrate",
                          "central_jar_file_paths": ["/Volumes/creator/study/jars/recalibrate-2.0.0.jar"],
                          "runner_collaborator_aliases": ["partner_b"],
                          "environment_version": "4-scala-preview"}},
    ]


def test_notebook_exporter_gets_path_relative_to_manifest(two_party):
    seen: list[str] = []
    b.build_assets(two_party, lambda p: seen.append(p) or "x")
    assert seen == [str(b.notebook_source_path(two_party, "./analyses/overlap.ipynb"))]
    assert seen[0].endswith("examples/two_party_approval/analyses/overlap.ipynb")
    assert b.notebook_source_path(two_party, "/Workspace/abs/nb") == "/Workspace/abs/nb"


def test_notebook_without_exporter_raises(two_party):
    with pytest.raises(ManifestError):
        b.build_assets(two_party)


def test_other_asset_types(two_party):
    m = dataclasses.replace(two_party, assets=(
        Asset("metric_view", local_name="main_cr.study.kpis"),
        Asset("foreign_table", local_name="pg.public.visits"),
        Asset("table", local_name="main_cr.study.claims",
              partitions=({"values": [{"name": "region", "op": "EQUAL", "value": "us"}]},)),
    ))
    assert [a.as_dict() for a in b.build_assets(m)] == [
        {"name": "creator.public.visits", "asset_type": "FOREIGN_TABLE",
         "foreign_table_local_details": {"local_name": "pg.public.visits"}},
        {"name": "creator.study.claims", "asset_type": "TABLE",
         "table_local_details": {"local_name": "main_cr.study.claims", "partitions": [
             {"values": [{"name": "region", "op": "EQUAL", "value": "us"}]}]}},
        {"name": "creator.study.kpis", "asset_type": "VIEW",
         "view_local_details": {"local_name": "main_cr.study.kpis"}},
    ]


def test_bad_names_raise(two_party):
    with pytest.raises(ManifestError):
        b.in_room_name("creator", "study.cohort")
    with pytest.raises(ManifestError):
        b.in_room_volume_path("creator", "/tmp/x.jar")
    with pytest.raises(ManifestError):
        b.build_asset(two_party, Asset("model", local_name="a.b.c"))


def test_asset_rank():
    assert [b.asset_rank(t) for t in (T.TABLE, T.VIEW, T.FOREIGN_TABLE, T.VOLUME, T.NOTEBOOK_FILE,
                                      T.JAR_ANALYSIS)] == [0, 0, 0, 1, 2, 3]
    assert b.asset_rank("NOTEBOOK_FILE") == 2 and b.asset_rank("volume") == 1


# ------------------------------------------------------------------------------------ governance

def test_two_party_governance(two_party):
    assert b.build_rules(two_party) == []
    assert [c.as_dict() for c in b.build_grant_changes(two_party)] == [
        {"principal": "runner@example.com", "add": ["EXECUTE_CLEAN_ROOM_TASK"]},
        {"principal": "reviewer@example.com", "add": ["MODIFY_CLEAN_ROOM"]},
        {"principal": "browser@example.com", "add": ["BROWSE"]},
    ]
    assert b.build_output_catalog(two_party).as_dict() == {"catalog_name": "study_xyz_output"}


def test_packaged_governance(packaged):
    assert b.build_rules(packaged) == []
    # D3: the first owner owns the room; the other owners get MANAGE
    assert [c.as_dict() for c in b.build_grant_changes(packaged)] == [
        {"principal": "cr-reviewer@provider.example.com", "add": ["MODIFY_CLEAN_ROOM"]},
        {"principal": "cr-coowner@provider.example.com", "add": ["MANAGE"]},
    ]
    assert b.build_output_catalog(packaged).as_dict() == {"catalog_name": "main_cr_cr_output"}


def test_grants_merge_per_principal(two_party):
    m = dataclasses.replace(two_party, owners=("owner@example.com", "runner@example.com"))
    m = dataclasses.replace(m, grants=m.grants + (type(m.grants[0])("runner@example.com", ("BROWSE", "EXECUTE CLEAN ROOM TASK")),))
    assert [c.as_dict() for c in b.build_grant_changes(m)][0] == {
        "principal": "runner@example.com", "add": ["EXECUTE_CLEAN_ROOM_TASK", "BROWSE", "MANAGE"]}
    with pytest.raises(ManifestError):
        b.privilege("SELECT EVERYTHING")


def test_rules(two_party, packaged):
    rule = AutoApprovalRule(runner_collaborator_alias="partner_a", author_collaborator_alias="creator")
    m = dataclasses.replace(two_party, auto_approval_rules=(rule,))
    assert [r.as_dict() for r in b.build_rules(m)] == [
        {"runner_collaborator_alias": "partner_a", "author_collaborator_alias": "creator"}]
    with pytest.raises(ManifestError):  # rejected in packaged rooms (S2 c)
        b.build_rules(dataclasses.replace(packaged, auto_approval_rules=(rule,)))
