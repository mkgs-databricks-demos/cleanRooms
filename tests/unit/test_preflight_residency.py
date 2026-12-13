"""Unit tests for the data residency preflight checks P10–P12 (Build 2 session 24, R2/R3).

Metastore and volume metadata are recorded SDK responses (`GetMetastoreSummaryResponse`,
`VolumeInfo` via `from_dict`); no network.
"""
from __future__ import annotations

import dataclasses

import pytest
from databricks.sdk.errors import NotFound, PermissionDenied
from databricks.sdk.service.catalog import GetMetastoreSummaryResponse, VolumeInfo

from cleanroomsdk.manifest import Severity
from cleanroomsdk.manifest import preflight as pf
from cleanroomsdk.manifest.model import Asset, Collaborator, DataResidency
from cleanroomsdk.manifest.regions import load_region_catalogue

CAT = "main_cr"
VOL = f"{CAT}.study.jars"
MS_ID = "11111111-aaaa-bbbb-cccc-000000000001"

# Recorded creator metastore summary (aws eu-west-1), trimmed to the fields the checks read.
SUMMARY_EU = {
    "cloud": "aws", "region": "eu-west-1", "metastore_id": MS_ID, "name": "metastore_aws_eu_west_1",
    "global_metastore_id": f"aws:eu-west-1:{MS_ID}", "owner": "metastore-admins",
    "delta_sharing_scope": "INTERNAL_AND_EXTERNAL",
    "storage_root": "s3://uc-root-eu-west-1/metastore",
}
# Recorded volume metadata.
VOL_MANAGED = {
    "catalog_name": CAT, "schema_name": "study", "name": "jars", "full_name": VOL, "volume_type": "MANAGED",
    "metastore_id": MS_ID, "storage_location": "s3://uc-root-eu-west-1/metastore/abc/volumes/def",
}
VOL_EXTERNAL = {
    **VOL_MANAGED, "volume_type": "EXTERNAL", "storage_location": "s3://study-files-bucket/jars",
}


class FakeW:
    def __init__(self, summary=None, volumes=None, volume_error=None):
        self.summary = GetMetastoreSummaryResponse.from_dict(summary or SUMMARY_EU)
        self.volumes_by_name = {k: VolumeInfo.from_dict(v) for k, v in ({VOL: VOL_MANAGED} if volumes is None else volumes).items()}
        fw = self

        class _Metastores:
            def summary(self):
                return fw.summary

        class _Volumes:
            def read(self, name, **_):
                if volume_error is not None:
                    raise volume_error
                if name not in fw.volumes_by_name:
                    raise NotFound(f"Volume '{name}' does not exist.")
                return fw.volumes_by_name[name]

        self.metastores, self.volumes = _Metastores(), _Volumes()


EU_DR = DataResidency(zone="eu", regime="gdpr", contributors=(("creator", "eu"), ("partner_b", "eu")))


@pytest.fixture
def manifest(load):
    """examples/packaged_jar_provider on prd (aws eu-west-1; partner_b aws eu-west-1; volume study.jars),
    with a schema 1.3 data_residency block (zone eu, gdpr)."""
    return dataclasses.replace(load("packaged_jar_provider"), data_residency=EU_DR)


def with_collabs(m, *gmids):
    return dataclasses.replace(m, collaborators=tuple(
        Collaborator(f"p{i}", "collaborator", g, 1000 + i, f"p{i}@example.com") for i, g in enumerate(gmids)))


def codes(findings, severity=Severity.ERROR):
    return [f.code for f in findings if f.severity is severity]


# ------------------------------------------------------------------ P10 (R2): central room region

def test_p10_pass_eu_region_in_eu_zone(manifest):
    assert pf.check_p10_room_region(FakeW(), manifest) == []


def test_p10_pass_explicit_region_list_and_any(manifest):
    for zone in (("eu-west-1",), "any"):
        m = dataclasses.replace(manifest, data_residency=dataclasses.replace(EU_DR, zone=zone))
        assert pf.check_p10_room_region(FakeW(), m) == []


def test_p10_fail_region_outside_zone(manifest):
    m = dataclasses.replace(manifest, region="us-east-1")
    w = FakeW({**SUMMARY_EU, "region": "us-east-1"})
    fs = pf.check_p10_room_region(w, m)
    assert codes(fs) == ["P10"] and "outside data_residency.zone eu" in fs[0].message
    assert load_region_catalogue().version in fs[0].message and fs[0].path == "data_residency.zone"


def test_p10_fail_closed_uncatalogued_and_collaborator_only(manifest):
    for region, kind in (("ap-south-2", "not in the catalogue"), ("eu-central-1", "collaborator-only")):
        m = dataclasses.replace(manifest, region=region)
        fs = pf.check_p10_room_region(FakeW({**SUMMARY_EU, "region": region}), m)
        assert codes(fs) == ["P10"] and kind in fs[0].message, region


def test_p10_checks_live_creator_metastore_region_too(manifest):
    # The manifest says eu-west-1, but the room would run in the creator's us-east-1 metastore.
    fs = pf.check_p10_room_region(FakeW({**SUMMARY_EU, "region": "us-east-1"}), manifest)
    assert codes(fs) == ["P10"] and "creator metastore" in fs[0].message


def test_p10_skipped_without_data_residency(load):
    assert pf.check_p10_room_region(FakeW({**SUMMARY_EU, "region": "us-east-1"}), load("packaged_jar_provider")) == []


# ------------------------------------------------------------------ P11 (R2/R3): party regions

def test_p11_pass_declared_zones_match(manifest):
    assert pf.check_p11_party_regions(FakeW(), manifest) == []


def test_p11_fail_collaborator_zone_mismatch(manifest):
    m = dataclasses.replace(manifest, collaborators=(dataclasses.replace(
        manifest.collaborators[0], global_metastore_id="aws:us-west-2:22222222-2222-2222-2222-222222222222"),))
    fs = pf.check_p11_party_regions(FakeW(), m)
    assert codes(fs) == ["P11"]
    assert "'partner_b'" in fs[0].message and "zone 'us'" in fs[0].message
    assert fs[0].path == "collaborators[0].global_metastore_id"


def test_p11_us_collaborator_without_declared_zone_is_allowed(manifest):
    # EU-hosted central room with a US sponsor (research note pattern): no contributors entry, no finding.
    dr = dataclasses.replace(EU_DR, contributors=(("creator", "eu"),))
    m = dataclasses.replace(with_collabs(manifest, "aws:us-east-1:x"), data_residency=dr)
    assert pf.check_p11_party_regions(FakeW(), m) == []


def test_p11_collaborator_only_catalogue_region_resolves(manifest):
    # eu-central-1 is a collaborator-only (central: false) entry: its zone still resolves to eu.
    dr = dataclasses.replace(EU_DR, contributors=(("p0", "eu"),))
    m = dataclasses.replace(with_collabs(manifest, "aws:eu-central-1:x"), data_residency=dr)
    assert pf.check_p11_party_regions(FakeW(), m) == []


def test_p11_unknown_region_warning_or_error(manifest):
    undeclared = dataclasses.replace(with_collabs(manifest, "aws:ap-south-2:x"),
                                     data_residency=dataclasses.replace(EU_DR, contributors=()))
    fs = pf.check_p11_party_regions(FakeW(), undeclared)
    assert codes(fs, Severity.WARNING) == ["P11"] and codes(fs) == [] and "zone is unknown" in fs[0].message
    declared = dataclasses.replace(undeclared, data_residency=dataclasses.replace(EU_DR, contributors=(("p0", "eu"),)))
    assert codes(pf.check_p11_party_regions(FakeW(), declared)) == ["P11"]


def test_p11_creator_zone_uses_live_metastore_region(manifest):
    # Creator declared eu, but its metastore is in us-east-1.
    fs = pf.check_p11_party_regions(FakeW({**SUMMARY_EU, "region": "us-east-1"}), manifest)
    errs = [f for f in fs if f.severity is Severity.ERROR]
    assert any("'creator'" in f.message and "zone 'us'" in f.message for f in errs)


def test_p11_r3_at_most_two_other_collaborator_regions(manifest):
    dr = dataclasses.replace(EU_DR, contributors=())
    ok = dataclasses.replace(with_collabs(manifest, "aws:eu-west-1:a", "aws:us-east-1:b", "aws:us-west-2:c"),
                             data_residency=dr)
    assert pf.check_p11_party_regions(FakeW(), ok) == []
    bad = dataclasses.replace(with_collabs(manifest, "aws:us-east-1:a", "aws:us-west-2:b", "azure:westeurope:c"),
                              data_residency=dr)
    fs = pf.check_p11_party_regions(FakeW(), bad)
    assert codes(fs) == ["P11"] and fs[0].path == "collaborators" and "at most 2" in fs[0].message


# ------------------------------------------------------------------ P12: volume storage cloud and region

def test_p12_pass_managed_volume_in_creator_metastore(manifest):
    assert pf.check_p12_volume_storage(FakeW(), manifest) == []


def test_p12_external_volume_with_resolved_region(manifest):
    w = FakeW(volumes={VOL: VOL_EXTERNAL})
    assert pf.check_p12_volume_storage(w, manifest, {"s3://study-files-bucket": "eu-west-1"}) == []
    fs = pf.check_p12_volume_storage(w, manifest, {"s3://study-files-bucket": "us-east-1"})
    assert codes(fs) == ["P12"] and "region 'us-east-1'" in fs[0].message and fs[0].path.startswith("assets[")


def test_p12_external_volume_unresolved_region_is_warning(manifest):
    fs = pf.check_p12_volume_storage(FakeW(volumes={VOL: VOL_EXTERNAL}), manifest)
    assert codes(fs) == [] and codes(fs, Severity.WARNING) == ["P12"] and "storage_regions" in fs[0].hint


def test_p12_region_from_access_point_arn_and_regional_host(manifest):
    for loc in ("arn:aws:s3:us-east-1:123456789012:accesspoint/study/jars",
                "s3://study-files.s3.us-east-1.amazonaws.com/jars"):
        fs = pf.check_p12_volume_storage(FakeW(volumes={VOL: {**VOL_EXTERNAL, "storage_location": loc}}), manifest)
        assert codes(fs) == ["P12"] and "us-east-1" in fs[0].message, loc


def test_p12_fail_other_cloud(manifest):
    loc = "abfss://jars@studyfiles.dfs.core.windows.net/jars"
    fs = pf.check_p12_volume_storage(FakeW(volumes={VOL: {**VOL_EXTERNAL, "storage_location": loc}}), manifest)
    assert codes(fs) == ["P12"] and "stored on 'azure'" in fs[0].message


def test_p12_fail_other_metastore_and_missing_volume(manifest):
    fs = pf.check_p12_volume_storage(FakeW(volumes={VOL: {**VOL_MANAGED, "metastore_id": "other-ms"}}), manifest)
    assert codes(fs) == ["P12"] and "not the creator metastore" in fs[0].message
    fs = pf.check_p12_volume_storage(FakeW(volumes={}), manifest)
    assert codes(fs) == ["P12"] and "does not exist" in fs[0].message


def test_p12_api_error_and_non_volume_assets_ignored(manifest):
    fs = pf.check_p12_volume_storage(FakeW(volume_error=PermissionDenied("no READ VOLUME")), manifest)
    assert codes(fs) == ["P12"] and "permission denied" in fs[0].message
    m = dataclasses.replace(manifest, assets=(Asset("table", f"{CAT}.study.reference_features"),))
    assert pf.check_p12_volume_storage(FakeW(volumes={}), m) == []


def test_storage_helpers():
    assert pf.storage_cloud("s3://b/p") == "aws" and pf.storage_cloud("gs://b/p") == "gcp"
    assert pf.storage_cloud("abfss://c@a.dfs.core.windows.net/p") == "azure" and pf.storage_cloud("/local") is None
    assert pf.storage_region("s3://b/p") is None
    assert pf.storage_region("s3://b/p/q", {"s3://b": "us-east-1", "s3://b/p": "eu-west-1"}) == "eu-west-1"


# ------------------------------------------------------------------ run_preflight / render_report

def test_run_preflight_adds_residency_checks_only_with_data_residency(load, manifest):
    from test_preflight import GOOD_SHA, FakeW as FullFakeW  # session 03's healthy-workspace fake

    def full_fake():
        w = FullFakeW()
        w.summary = GetMetastoreSummaryResponse.from_dict(SUMMARY_EU)
        w.effective[("metastore", MS_ID, pf._me(w)[0])] = ["CREATE_CLEAN_ROOM"]
        w.volumes.read = FakeW().volumes.read
        return w

    base = load("packaged_jar_provider", score_jar_sha256=GOOD_SHA)
    m13 = dataclasses.replace(base, data_residency=EU_DR)
    fs12 = pf.run_preflight(full_fake(), base, pf.PreflightOptions())
    assert fs12.checks_run == pf.BASE_CHECKS and "P10" not in codes(fs12) + codes(fs12, Severity.WARNING)
    fs13 = pf.run_preflight(full_fake(), m13)
    assert fs13.checks_run == pf.BASE_CHECKS + pf.RESIDENCY_CHECKS
    assert not any(f.code in pf.RESIDENCY_CHECKS for f in fs13)
    report, md = pf.render_report(fs13)
    assert [c["code"] for c in report["checks"]][-3:] == ["P10", "P11", "P12"]
    assert {c["code"]: c["result"] for c in report["checks"]}["P12"] == "pass" and "| P11 | pass |" in md
    forced = pf.run_preflight(full_fake(), base, pf.PreflightOptions(residency_checks=True))
    assert forced.checks_run[-3:] == pf.RESIDENCY_CHECKS


def test_residency_error_fails_report_and_exit(manifest):
    m = dataclasses.replace(manifest, region="us-east-1")
    fs = pf.check_p10_room_region(FakeW({**SUMMARY_EU, "region": "us-east-1"}), m)
    report, md = pf.render_report(fs, checks=pf.BASE_CHECKS + pf.RESIDENCY_CHECKS)
    assert pf.has_errors(fs) and not report["ok"] and "**Result: FAIL**" in md
    results = {c["code"]: c["result"] for c in report["checks"]}
    assert results["P10"] == "fail" and results["P11"] == "pass"
    assert report["findings"][0]["hint"] == pf.HINTS["P10"]


def test_render_report_plain_list_lists_base_checks_plus_finding_codes():
    f = pf.PreflightFinding("P12", Severity.WARNING, "m", "assets[1]", "h")
    report, _ = pf.render_report([f])
    assert [c["code"] for c in report["checks"]] == list(pf.BASE_CHECKS) + ["P12"]
    report, _ = pf.render_report(iter([]))
    assert [c["code"] for c in report["checks"]] == list(pf.BASE_CHECKS)


def test_residency_error_maps_to_validation_exit_10(manifest):
    """Errors from P10–P12 use the same has_errors -> ExitCode.VALIDATION (10) mapping as cmd_preflight."""
    from cleanroomsdk.errors import ExitCode
    fs = pf.check_p11_party_regions(FakeW({**SUMMARY_EU, "region": "us-east-1"}), manifest)
    assert int(ExitCode.VALIDATION if pf.has_errors(fs) else ExitCode.OK) == 10
