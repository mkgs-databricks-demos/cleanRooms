import dataclasses
import pytest

from cleanroomsdk.errors import ManifestError
from cleanroomsdk.manifest import validate
from cleanroomsdk.manifest.rules import has_blocking


@pytest.mark.parametrize("name", ["two_party_approval", "packaged_jar_provider"])
def test_examples_load_and_pass_rules(load, name):
    m = load(name)
    findings = validate(m)
    assert not has_blocking(findings), [str(f) for f in findings]
    assert m.name == "study_xyz"
    assert all("${" not in a.key for a in m.assets)


def test_variable_types_preserved(load):
    m = load("two_party_approval")
    assert m.collaborators[0].workspace_id == 1234567890123456
    assert m.owner_group == "cr_owners_prd"
    assert m.assets[0].local_name == "main_cr.study.cohort"


def test_missing_var_raises(tmp_path):
    from cleanroomsdk.manifest import load_manifest
    from conftest import EX
    with pytest.raises(ManifestError, match="A01 unresolved"):
        load_manifest(EX / "two_party_approval" / "cleanroom.yml", {"room_name": "x"}, env="prd", catalog="c")


def test_policy_defaults_by_env(load):
    assert load("two_party_approval", env="prd").approval.separation_of_duties is True
    # explicit approval block in the example overrides env defaults
    assert load("two_party_approval", env="dev").approval.required is True


def _with(m, **kw):
    return dataclasses.replace(m, **kw)


def codes(m):
    return {f.code for f in validate(m) if f.severity.value == "error" or f.code == "A12"}


def test_a03_duplicate_alias(load):
    m = load("two_party_approval")
    c = m.collaborators[0]
    assert "A03" in codes(_with(m, collaborators=(c, dataclasses.replace(c, alias="partner_a"))))


def test_a04_too_many_regions(load):
    m = load("two_party_approval")
    c = m.collaborators[0]
    uuid = c.global_metastore_id.split(":")[2]
    regs = ["eu-west-1", "ap-south-1", "eu-central-1"]
    new = tuple(dataclasses.replace(c, alias=f"p{i}", global_metastore_id=f"aws:{r}:{uuid}") for i, r in enumerate(regs))
    assert "A04" in codes(_with(m, collaborators=new))


def test_a06_provider_must_be_collaborator(load):
    assert "A06" in codes(_with(load("packaged_jar_provider"), package_provider="nobody"))


def test_a08_unknown_runner(load):
    m = load("two_party_approval")
    a = m.assets
    bad = (a[0], a[1], dataclasses.replace(a[2], runners=("ghost",)))
    assert "A08" in codes(_with(m, assets=bad))


def test_a12_requires_ack(load):
    from cleanroomsdk.manifest.model import AutoApprovalRule
    m = _with(load("two_party_approval"), auto_approval_rules=(AutoApprovalRule("partner_a", "ANY_AUTHOR"),))
    assert "A12" in codes(m)
    assert "A12" not in codes(_with(m, acknowledgements=("A12_auto_approval_on_regulated_room",)))


def test_a14_udf_volume_must_be_asset(load):
    m = load("packaged_jar_provider")
    assets = tuple(a for a in m.assets if a.type != "volume")
    assert "A14" in codes(_with(m, assets=assets))


def test_a06_packaged_is_two_party(load):
    m = load("packaged_jar_provider")
    c = m.collaborators[0]
    assert "A06" in codes(_with(m, collaborators=(c, dataclasses.replace(c, alias="partner_c"))))


def test_a06_provider_cannot_run(load):
    m = load("packaged_jar_provider")
    a = m.assets
    bad = tuple(dataclasses.replace(x, runners=("creator",)) if x.type == "notebook" else x for x in a)
    assert "A06" in codes(_with(m, assets=bad))
