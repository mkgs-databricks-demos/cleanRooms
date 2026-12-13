"""Schema 1.3 (R1 data_residency) and the approved-region catalogue (R7, rules A19/A20). Offline.

Based on examples/two_party_approval/cleanroom.yml (schema 1.2) with the fictitious variables in
tests/fixtures/example_vars.json; each test writes a mutated copy to tmp_path.
"""
from __future__ import annotations
import copy
import json
import pathlib

import pytest
import yaml

from cleanroomsdk.errors import ManifestError
from cleanroomsdk.manifest import DataResidency, load_manifest, load_region_catalogue, validate
from cleanroomsdk.manifest.loader import load_schema, schema_errors
from cleanroomsdk.manifest.regions import RegionCatalogue
from cleanroomsdk.manifest.rules import Severity, has_blocking

ROOT = pathlib.Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples/two_party_approval/cleanroom.yml"
_FIXTURE = json.loads((ROOT / "tests/fixtures/example_vars.json").read_text())
VARS = {**_FIXTURE["shared"], **_FIXTURE["two_party_approval"]}
BASE = yaml.safe_load(EXAMPLE.read_text())

RESIDENCY = {
    "regime": "hipaa",
    "zone": "us",
    "contributors": {"creator": "us", "partner_a": "us"},
    "allow_gpu_cross_geo": False,
}


def _doc(version="1.3", residency=None, region=None):
    d = copy.deepcopy(BASE)
    d["schema_version"] = version
    if residency is not None:
        d["data_residency"] = copy.deepcopy(residency)
    if region is not None:
        d["clean_room"]["region"] = region
    return d


def _load(tmp_path, doc, env="dev"):
    p = tmp_path / "cleanroom.yml"
    p.write_text(yaml.safe_dump(doc, sort_keys=False))
    return load_manifest(p, VARS, env=env)


def _codes(m, code):
    return [f for f in validate(m) if f.code == code]


# ---- schema -----------------------------------------------------------------------------------------

def test_schema_lists_1_3():
    s = load_schema()
    assert s["x-schema-version"] == "1.3"
    assert s["properties"]["schema_version"]["enum"] == ["1.0", "1.1", "1.2", "1.3"]
    assert "data_residency" in s["properties"]


def test_1_2_example_still_valid_and_unchanged(tmp_path):
    assert BASE["schema_version"] == "1.2" and "data_residency" not in BASE
    assert schema_errors(BASE) == []
    m = _load(tmp_path, BASE)
    assert m.schema_version == "1.2" and m.data_residency is None
    assert _codes(m, "A19") == [] and _codes(m, "A20") == []


def test_1_2_rejects_data_residency():
    errs = schema_errors(_doc("1.2", RESIDENCY))
    assert errs and any("'zone': 'us'" in e for e in errs), errs  # the data_residency value is refused
    assert schema_errors(_doc("1.3", RESIDENCY)) == []


def test_1_3_without_data_residency(tmp_path):
    doc = _doc("1.3")
    assert schema_errors(doc) == []
    m = _load(tmp_path, doc)
    assert m.schema_version == "1.3" and m.data_residency is None
    assert _codes(m, "A19") == [] and _codes(m, "A20") == []


def test_1_3_with_data_residency(tmp_path):
    doc = _doc("1.3", RESIDENCY)
    assert schema_errors(doc) == []
    m = _load(tmp_path, doc)
    dr = m.data_residency
    assert isinstance(dr, DataResidency)
    assert (dr.regime, dr.zone, dr.allow_gpu_cross_geo) == ("hipaa", "us", False)
    assert dr.contributor_zone("partner_a") == "us" and dr.contributor_zone("nobody") is None
    assert dr.to_dict() == {**RESIDENCY, "notes": None}
    assert _codes(m, "A19") == [] and _codes(m, "A20") == []


def test_1_3_minimal_and_region_list(tmp_path):
    m = _load(tmp_path, _doc("1.3", {"zone": ["us-east-1", "us-west-2"]}))
    assert m.data_residency.zone == ("us-east-1", "us-west-2")
    assert m.data_residency.allowed_regions == ("us-east-1", "us-west-2")
    assert m.data_residency.contributors == () and m.data_residency.allow_gpu_cross_geo is False
    assert _codes(m, "A20") == []


@pytest.mark.parametrize("label,residency", [
    ("missing zone", {"regime": "gdpr"}),
    ("unknown zone", {"zone": "apac"}),
    ("empty region list", {"zone": []}),
    ("unknown contributor zone", {"zone": "eu", "contributors": {"partner_a": "emea"}}),
    ("bad contributor alias", {"zone": "eu", "contributors": {"Partner A": "eu"}}),
    ("unknown field", {"zone": "eu", "min_cell_size": 11}),
    ("gpu not bool", {"zone": "eu", "allow_gpu_cross_geo": "yes"}),
    ("regime not an id", {"zone": "eu", "regime": "EU GDPR"}),
])
def test_1_3_schema_negative(label, residency):
    assert schema_errors(_doc("1.3", residency)), label


def test_schema_error_surfaces_as_a01(tmp_path):
    with pytest.raises(ManifestError, match="A01"):
        _load(tmp_path, _doc("1.2", RESIDENCY))


# ---- A19 region catalogue -----------------------------------------------------------------------------

def test_1_3_region_outside_catalogue_rejected(tmp_path):
    m = _load(tmp_path, _doc("1.3", region="ap-south-2"))
    (f,) = _codes(m, "A19")
    assert f.severity is Severity.ERROR and "ap-south-2" in f.message and f.path == "clean_room.region"
    assert has_blocking(validate(m))


def test_1_3_collaborator_only_region_rejected_as_central(tmp_path):
    m = _load(tmp_path, _doc("1.3", region="eu-central-1"))
    (f,) = _codes(m, "A19")
    assert f.severity is Severity.ERROR


def test_1_2_region_outside_catalogue_is_a_warning(tmp_path):
    m = _load(tmp_path, _doc("1.2", region="ap-south-2"))
    (f,) = _codes(m, "A19")
    assert f.severity is Severity.WARNING
    assert not has_blocking([f])


def test_1_3_eu_room(tmp_path):
    m = _load(tmp_path, _doc("1.3", {"regime": "gdpr", "zone": "eu", "contributors": {"creator": "us", "partner_a": "eu"}},
                             region="eu-west-1"))
    assert _codes(m, "A19") == [] and _codes(m, "A20") == []


# ---- A20 data_residency references --------------------------------------------------------------------

def test_a20_unknown_contributor_alias(tmp_path):
    m = _load(tmp_path, _doc("1.3", {"zone": "us", "contributors": {"partner_z": "us"}}))
    (f,) = _codes(m, "A20")
    assert f.severity is Severity.ERROR and "partner_z" in f.message


def test_a20_zone_region_not_catalogued(tmp_path):
    m = _load(tmp_path, _doc("1.3", {"zone": ["us-east-1", "eu-central-1", "mars-1"]}))
    msgs = [f.message for f in _codes(m, "A20")]
    assert len(msgs) == 2 and any("eu-central-1" in s for s in msgs) and any("mars-1" in s for s in msgs)


# ---- catalogue ----------------------------------------------------------------------------------------

def test_catalogue_is_versioned_and_complete():
    cat = load_region_catalogue()
    assert cat.version and cat.verified_on
    keys = [(e.cloud, e.region) for e in cat.entries]
    assert len(keys) == len(set(keys)), "duplicate (cloud, region) entries"
    for e in cat.entries:
        assert e.cloud in ("aws", "azure", "gcp") and e.zone in ("eu", "us", "other")
        assert e.source and e.verified_on, e
    # research note 2026-12-09 section 3 lists these central regions
    for cloud, region in [("aws", "us-east-1"), ("aws", "eu-west-1"), ("azure", "westeurope"),
                          ("azure", "germanywestcentral"), ("azure", "eastus")]:
        assert cat.is_central(cloud, region), (cloud, region)


def test_catalogue_allows():
    cat = load_region_catalogue()
    assert cat.allows("eu", "aws", "eu-west-1") and not cat.allows("eu", "aws", "us-east-1")
    assert cat.allows("us", "aws", "us-west-2") and cat.allows("any", "azure", "japaneast")
    assert cat.allows(["us-east-1"], "aws", "us-east-1") and not cat.allows(["us-east-1"], "aws", "us-east-2")
    assert not cat.allows("any", "aws", "mars-1")
    assert cat.zone_of("aws", "eu-central-1") == "eu" and not cat.is_central("aws", "eu-central-1")
    assert cat.zone_of("aws", "eu-west-2") == "other"  # UK is not EU
    assert cat.zone_of("aws", "mars-1") is None


def test_catalogue_rejects_unknown_zone():
    with pytest.raises(ValueError, match="unknown zones"):
        RegionCatalogue.from_dict({"catalogue_version": "x", "regions": [{"cloud": "aws", "region": "r", "zone": "apac"}]})


def test_all_examples_pass_a19(tmp_path):
    for p in sorted((ROOT / "examples").glob("*/cleanroom.yml")):
        d = yaml.safe_load(p.read_text())
        cat = load_region_catalogue()
        assert cat.is_central(d["clean_room"]["cloud"], d["clean_room"]["region"]), p
