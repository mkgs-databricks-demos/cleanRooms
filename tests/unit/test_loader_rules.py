import dataclasses
import pytest
import yaml

from cleanroomsdk.errors import ManifestError
from cleanroomsdk.manifest import load_collaborator_manifest, load_manifest, validate
from cleanroomsdk.manifest.rules import Severity, has_blocking
from conftest import EX, VARS

OWNER = "owner@example.com"
# The dev variables of examples/README.md, with fictitious principals (self-invite: partner = creator).
TWO_PARTY_VARS = {
    "regulated": False,
    "expected_compliance_standards": [],
    "owner_principal": OWNER,
    "approver_principal": OWNER,
    "runner_principal": OWNER,
    "reviewer_principal": OWNER,
    "browser_principal": OWNER,
    "partner_a_global_metastore_id": "aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d",
    "partner_a_email": OWNER,
}


@pytest.fixture
def load(load):
    """conftest `load`, plus the two_party_approval variables (VARS has the shared ones)."""
    def _load(name, env="prd", **extra):
        base = TWO_PARTY_VARS if name == "two_party_approval" else {}
        return load(name, env=env, **{**base, **extra})
    return _load


@pytest.mark.parametrize("env", ["dev", "prd"])
@pytest.mark.parametrize("name", ["two_party_approval", "packaged_jar_provider"])
def test_examples_load_and_pass_rules(load, name, env):
    m = load(name, env=env)
    findings = validate(m)
    assert not has_blocking(findings), [str(f) for f in findings]
    assert m.name == "study_xyz"
    assert m.schema_version == "1.2"
    assert all("${" not in a.key for a in m.assets)


def test_variable_types_preserved(load):
    m = load("two_party_approval")
    assert m.collaborators[0].workspace_id == 1234567890123456
    assert m.owners == (OWNER,) and m.owner == OWNER
    assert m.approvers == (OWNER,)
    assert m.regulated is False and m.expected_compliance_standards == ()
    assert m.assets[0].local_name == "main_cr.study.cohort"


def test_cli_style_string_vars_are_typed(load):
    # CLI --var passes text; JSON literals keep their JSON type after a whole-string reference
    # (the CLI itself turns all-digit values into int, e.g. partner_a_workspace_id)
    m = load("two_party_approval", regulated="true", expected_compliance_standards='["HIPAA"]')
    assert m.regulated is True
    assert m.expected_compliance_standards == ("HIPAA",)
    m = load("two_party_approval", regulated="false", expected_compliance_standards="[]")
    assert m.regulated is False and m.expected_compliance_standards == ()


def test_missing_var_raises(tmp_path):
    from cleanroomsdk.manifest import load_manifest
    from conftest import EX
    with pytest.raises(ManifestError, match="A01 unresolved"):
        load_manifest(EX / "two_party_approval" / "cleanroom.yml", {"room_name": "x"}, env="prd", catalog="c")


def test_policy_defaults_by_env(load):
    prd = load("two_party_approval", env="prd").approval
    assert prd.required is True and prd.separation_of_duties is True and prd.ttl_hours == 24
    # policies.dev overrides the built-in dev default and the approval block
    dev = load("two_party_approval", env="dev").approval
    assert dev.required is False and dev.separation_of_duties is False
    assert dev.ttl_hours == 24 and dev.allow_destructive is False  # from the approval block
    # a target without a policies entry uses built-in defaults + approval block
    tst = load("two_party_approval", env="tst").approval
    assert tst.required is True and tst.separation_of_duties is False and tst.ttl_hours == 24
    # explicit approval block in the packaged example overrides env defaults
    assert load("packaged_jar_provider", env="dev").approval.required is True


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
    m = _with(load("two_party_approval", regulated=True, expected_compliance_standards=["HIPAA"]),
              auto_approval_rules=(AutoApprovalRule("partner_a", "ANY_AUTHOR"),))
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


# ---- schema 1.2: owners, back-compat ---------------------------------------------------------------

def _write_variant(tmp_path, name, mutate):
    doc = yaml.safe_load((EX / name / "cleanroom.yml").read_text())
    mutate(doc)
    p = tmp_path / "cleanroom.yml"
    p.write_text(yaml.safe_dump(doc, sort_keys=False))
    return p


def _as_v11(doc):
    doc["schema_version"] = "1.1"
    doc["clean_room"].pop("owners")
    doc["clean_room"]["owner_group"] = "cr_owners_${env}"


def test_v11_owner_group_still_loads_with_deprecation(tmp_path):
    m = load_manifest(_write_variant(tmp_path, "packaged_jar_provider", _as_v11), VARS, env="prd", catalog="main_cr")
    assert m.owners == ("cr_owners_prd",) and m.owner == "cr_owners_prd"
    findings = validate(m)
    dep = [f for f in findings if f.code == "A01"]
    assert dep and dep[0].severity is Severity.WARNING and "deprecated" in dep[0].message
    assert not has_blocking(findings), [str(f) for f in findings]


def test_v12_rejects_owner_group(tmp_path):
    def mutate(d):
        d["clean_room"]["owner_group"] = "cr_owners"
    with pytest.raises(ManifestError, match="A01 schema"):
        load_manifest(_write_variant(tmp_path, "packaged_jar_provider", mutate), VARS, env="prd", catalog="c")


def test_v12_requires_owners(tmp_path):
    with pytest.raises(ManifestError, match="A01 schema"):
        load_manifest(_write_variant(tmp_path, "packaged_jar_provider", lambda d: d["clean_room"].pop("owners")),
                      VARS, env="prd", catalog="c")


def test_owners_order_and_principals_by_role(load):
    m = load("packaged_jar_provider")
    assert m.owners == ("cr-owner@provider.example.com", "cr-coowner@provider.example.com")
    assert m.owner == "cr-owner@provider.example.com"
    roles = m.principals_by_role()
    assert roles == {
        "owners": ("cr-owner@provider.example.com", "cr-coowner@provider.example.com"),
        "approvers": ("cr-approver@provider.example.com",),
        "runners": (),
        "reviewers": ("cr-reviewer@provider.example.com",),
        "browsers": (),
    }
    two = load("two_party_approval", runner_principal="runner@example.com").principals_by_role()
    assert two["runners"] == ("runner@example.com",) and two["reviewers"] == (OWNER,) and two["browsers"] == (OWNER,)


# ---- A16 approvers ----------------------------------------------------------------------------------

def _a16(m):
    return [f for f in validate(m, only=["A16"])]


def test_a16_required_policy_needs_approvers(load):
    m = load("two_party_approval", env="prd", approver_principal="approver@example.com")
    assert _a16(m) == []
    bad = _a16(_with(m, approvers=()))
    assert [f.severity for f in bad] == [Severity.ERROR]
    assert "A16" in codes(_with(m, approvers=()))


def test_a16_not_required_on_dev(load):
    m = load("two_party_approval", env="dev")
    assert m.approval.required is False
    assert _a16(_with(m, approvers=())) == []


def test_a16_sod_self_approval_is_a_warning(load):
    m = load("two_party_approval", env="prd")  # dev variables: approver == the only owner
    f = _a16(m)
    assert [x.severity for x in f] == [Severity.WARNING]
    assert not has_blocking(f)
    # a second owner or a distinct approver clears it
    assert _a16(_with(m, owners=(OWNER, "co@example.com"))) == []
    assert _a16(_with(m, approvers=(OWNER, "other@example.com"))) == []


# ---- A17 output_catalog -----------------------------------------------------------------------------

def test_a17_output_catalog_default_and_override(load):
    assert load("two_party_approval").output_catalog == "study_xyz_output"
    assert load("packaged_jar_provider").output_catalog == "main_cr_cr_output"
    assert "A17" not in codes(load("two_party_approval"))


@pytest.mark.parametrize("bad", ["main.output", "has space", "a/b", "`x`", ""])
def test_a17_rejects_non_plain_names(load, bad):
    assert "A17" in codes(_with(load("two_party_approval"), output_catalog=bad))


# ---- A18 copy_outputs_to ----------------------------------------------------------------------------

def test_a18_copy_outputs_to_catalog_schema(load):
    m = load("two_party_approval")
    assert m.jobs[0]["copy_outputs_to"] == "main_cr.study_results"
    assert "A18" not in codes(m)


@pytest.mark.parametrize("bad", ["main_cr", "main_cr.study.results", "main_cr.", ".study", "main cr.study"])
def test_a18_rejects_other_shapes(load, bad):
    m = load("two_party_approval")
    jobs = (dict(m.jobs[0], copy_outputs_to=bad),)
    assert "A18" in codes(_with(m, jobs=jobs))


# ---- collaborator manifest subset (L200-D) ----------------------------------------------------------

COLLAB = EX / "two_party_approval" / "partner_a.collaborator.yml"


def test_collaborator_manifest_loads():
    c = load_collaborator_manifest(COLLAB, {"room_name": "study_xyz", "partner_a_principal": "p@example.com"},
                                   catalog="hls_fde_dev")
    assert (c.room_name, c.alias, c.schema_version) == ("study_xyz", "partner_a", "1.2")
    assert [a.local_name for a in c.assets] == ["hls_fde_dev.study.reference_features"]
    assert c.grants[0].principal == "p@example.com" and c.grants[0].privileges == ("EXECUTE CLEAN ROOM TASK",)
    assert c.output_catalog == "study_xyz_partner_a_output"
    assert len(c.sha256) == 64


def test_collaborator_manifest_errors(tmp_path):
    with pytest.raises(ManifestError, match="A01 unresolved"):
        load_collaborator_manifest(COLLAB, {"room_name": "x"})
    doc = yaml.safe_load(COLLAB.read_text())
    doc["grants"][0]["privileges"] = ["SELECT"]
    p = tmp_path / "c.yml"
    p.write_text(yaml.safe_dump(doc))
    with pytest.raises(ManifestError, match="A01 schema"):
        load_collaborator_manifest(p, {"room_name": "x", "partner_a_principal": "p"})
