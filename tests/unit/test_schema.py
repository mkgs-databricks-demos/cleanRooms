"""Schema contract tests for cleanroom.schema.json (Build 1 S1). Run: pytest tests/unit/test_schema.py"""
import copy, json, pathlib
import pytest, yaml
from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "src/cleanroomsdk/manifest/schema/cleanroom.schema.json").read_text())
V = Draft202012Validator(SCHEMA)
EXAMPLES = {p.parent.name: yaml.safe_load(p.read_text()) for p in (ROOT / "examples").glob("*/cleanroom.yml")}


def test_schema_is_valid_draft_2020_12():
    Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_examples_validate(name):
    errors = [e.message for e in V.iter_errors(EXAMPLES[name])]
    assert not errors, errors


NEGATIVE = [
    ("A06 packaged without provider", "packaged_jar_provider", lambda d: d["clean_room"].pop("package_provider")),
    ("A06 packaged with auto-approval", "packaged_jar_provider",
     lambda d: d.__setitem__("auto_approval_rules", [{"author_scope": "ANY_AUTHOR", "runner_collaborator_alias": "partner_b"}])),
    ("A06 packaged with two invited collaborators", "packaged_jar_provider",
     lambda d: d["collaborators"].append(dict(d["collaborators"][0], alias="partner_c"))),
    ("A02 ten collaborators", "two_party_approval", lambda d: d.__setitem__("collaborators", d["collaborators"] * 10)),
    ("A13 jar_udfs on env 3", "packaged_jar_provider", lambda d: d["assets"][2].__setitem__("environment_version", "3")),
    ("A15 unversioned jar", "packaged_jar_provider", lambda d: d["assets"][2]["jar_udfs"][0].__setitem__("jar", "score.jar")),
    ("A11 regulated without standards", "two_party_approval",
     lambda d: d["clean_room"].__setitem__("expected_compliance_standards", [])),
    ("A07 full egress with allowlist", "packaged_jar_provider", lambda d: d["clean_room"].__setitem__("egress", "full")),
    ("A07 bad FQDN", "packaged_jar_provider", lambda d: d["clean_room"].__setitem__("egress_allowlist", ["not a host"])),
    ("A10 room name with period", "two_party_approval", lambda d: d["clean_room"].__setitem__("name", "study.xyz")),
    ("collaborator missing identity", "two_party_approval", lambda d: d["collaborators"][0].pop("email")),
    ("unknown privilege", "two_party_approval", lambda d: d["grants"][0].__setitem__("privileges", ["SELECT"])),
    ("approval room with provider", "two_party_approval", lambda d: d["clean_room"].__setitem__("package_provider", "partner_a")),
]


@pytest.mark.parametrize("label,base,mutate", NEGATIVE, ids=[n[0] for n in NEGATIVE])
def test_negative_cases_rejected(label, base, mutate):
    doc = copy.deepcopy(EXAMPLES[base])
    mutate(doc)
    assert not V.is_valid(doc), f"schema accepted invalid manifest: {label}"
