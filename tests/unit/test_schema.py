"""Schema contract tests for cleanroom.schema.json and cleanroom.collaborator.schema.json (schema 1.2).
Run: pytest tests/unit/test_schema.py"""
import copy, json, pathlib, re
import pytest, yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA_DIR = ROOT / "src/cleanroomsdk/manifest/schema"
SCHEMA = json.loads((SCHEMA_DIR / "cleanroom.schema.json").read_text())
COLLAB_SCHEMA = json.loads((SCHEMA_DIR / "cleanroom.collaborator.schema.json").read_text())
REGISTRY = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in (SCHEMA, COLLAB_SCHEMA))
V = Draft202012Validator(SCHEMA)
VC = Draft202012Validator(COLLAB_SCHEMA, registry=REGISTRY)
EXAMPLES = {p.parent.name: yaml.safe_load(p.read_text()) for p in (ROOT / "examples").glob("*/cleanroom.yml")}
COLLAB_EXAMPLES = {p.name: yaml.safe_load(p.read_text()) for p in (ROOT / "examples").glob("*/*.collaborator.yml")}
OVERLAP = ROOT / "examples/two_party_approval/analyses/overlap.ipynb"


@pytest.mark.parametrize("schema", [SCHEMA, COLLAB_SCHEMA], ids=["manifest", "collaborator"])
def test_schema_is_valid_draft_2020_12(schema):
    Draft202012Validator.check_schema(schema)


def test_schema_version_1_3():
    assert SCHEMA["x-schema-version"] == "1.3"
    assert SCHEMA["properties"]["schema_version"]["enum"] == ["1.0", "1.1", "1.2", "1.3"]
    assert {d["schema_version"] for d in EXAMPLES.values()} == {"1.2"}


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
    ("A11 regulated without standards", "packaged_jar_provider",
     lambda d: d["clean_room"].__setitem__("expected_compliance_standards", [])),
    ("A07 full egress with allowlist", "packaged_jar_provider", lambda d: d["clean_room"].__setitem__("egress", "full")),
    ("A07 bad FQDN", "packaged_jar_provider", lambda d: d["clean_room"].__setitem__("egress_allowlist", ["not a host"])),
    ("A10 room name with period", "two_party_approval", lambda d: d["clean_room"].__setitem__("name", "study.xyz")),
    ("collaborator missing identity", "two_party_approval", lambda d: d["collaborators"][0].pop("email")),
    ("unknown privilege", "two_party_approval", lambda d: d["grants"][0].__setitem__("privileges", ["SELECT"])),
    ("approval room with provider", "two_party_approval", lambda d: d["clean_room"].__setitem__("package_provider", "partner_a")),
    ("1.2 without owners", "packaged_jar_provider", lambda d: d["clean_room"].pop("owners")),
    ("1.2 with owner_group", "packaged_jar_provider", lambda d: d["clean_room"].__setitem__("owner_group", "g")),
    ("1.1 with owners", "packaged_jar_provider", lambda d: d.__setitem__("schema_version", "1.1")),
    ("empty owners", "packaged_jar_provider", lambda d: d["clean_room"].__setitem__("owners", [])),
    ("empty principal", "packaged_jar_provider", lambda d: d["approval"].__setitem__("approvers", [""])),
    ("unknown policy target", "two_party_approval", lambda d: d["policies"].__setitem__("qa", {"required": True})),
    ("policy approvers not allowed", "two_party_approval", lambda d: d["policies"]["prd"].__setitem__("approvers", ["x"])),
    ("bad literal metastore id", "two_party_approval",
     lambda d: d["collaborators"][0].__setitem__("global_metastore_id", "aws:us-east-1:not-a-uuid")),
    ("regulated not a var or bool", "two_party_approval", lambda d: d.__setitem__("regulated", "yes")),
    ("unknown schema version", "two_party_approval", lambda d: d.__setitem__("schema_version", "1.4")),
]


@pytest.mark.parametrize("label,base,mutate", NEGATIVE, ids=[n[0] for n in NEGATIVE])
def test_negative_cases_rejected(label, base, mutate):
    doc = copy.deepcopy(EXAMPLES[base])
    mutate(doc)
    assert not V.is_valid(doc), f"schema accepted invalid manifest: {label}"


def test_v11_owner_group_document_is_valid():
    doc = copy.deepcopy(EXAMPLES["packaged_jar_provider"])
    doc["schema_version"] = "1.1"
    doc["clean_room"]["owner_group"] = doc["clean_room"].pop("owners")[0]
    assert not [e.message for e in V.iter_errors(doc)]


# ---- collaborator subset -----------------------------------------------------------------------------

def test_collaborator_examples_exist_and_validate():
    assert "partner_a.collaborator.yml" in COLLAB_EXAMPLES
    for name, doc in COLLAB_EXAMPLES.items():
        assert not [e.message for e in VC.iter_errors(doc)], name


COLLAB_NEGATIVE = [
    ("missing alias", lambda d: d.pop("alias")),
    ("missing room_name", lambda d: d.pop("room_name")),
    ("bad alias", lambda d: d.__setitem__("alias", "Partner A")),
    ("unknown privilege", lambda d: d["grants"][0].__setitem__("privileges", ["SELECT"])),
    ("asset without local_name", lambda d: d["assets"][0].pop("local_name")),
    ("two-part asset name", lambda d: d["assets"][0].__setitem__("local_name", "study.reference_features")),
    ("unknown field", lambda d: d.__setitem__("collaborators", [])),
]


@pytest.mark.parametrize("label,mutate", COLLAB_NEGATIVE, ids=[n[0] for n in COLLAB_NEGATIVE])
def test_collaborator_negative_cases_rejected(label, mutate):
    doc = copy.deepcopy(COLLAB_EXAMPLES["partner_a.collaborator.yml"])
    mutate(doc)
    assert not VC.is_valid(doc), f"schema accepted invalid collaborator manifest: {label}"


# ---- example clean room notebook ---------------------------------------------------------------------

def test_overlap_notebook_is_valid_nbformat():
    nb = json.loads(OVERLAP.read_text())
    assert nb["nbformat"] == 4 and isinstance(nb["metadata"], dict) and nb["cells"]
    for c in nb["cells"]:
        assert c["cell_type"] in ("markdown", "code") and isinstance(c["source"], list)
        if c["cell_type"] == "code":
            assert c["outputs"] == [] and "execution_count" in c and "metadata" in c
    try:
        import nbformat
    except ImportError:  # structural checks above still apply
        return
    nbformat.validate(nbformat.reads(OVERLAP.read_text(), as_version=4))


def test_overlap_notebook_uses_in_room_names_only():
    nb = json.loads(OVERLAP.read_text())
    meta = nb["metadata"]["application/vnd.databricks.v1+notebook"]
    assert meta["environmentMetadata"]["environment_version"] == "4"
    assert meta["widgets"]["min_cell_size"]["widgetInfo"]["defaultValue"] == "11"
    sql = "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    sql_no_comments = re.sub(r"--[^\n]*", "", sql)
    # every three-part name read from (CTEs and IDENTIFIER(...) outputs are not three-part literals)
    tables = set(re.findall(r"\b(?:FROM|JOIN)\s+([A-Za-z_]\w*\.\w+\.\w+)", sql_no_comments, re.I))
    assert tables == {"creator.study.cohort_summary", "partner_a.study.reference_features"}
    assert "IDENTIFIER(:cr_output_catalog || '.' || :cr_output_schema || '.overlap_counts')" in sql
    assert ":min_cell_size" in sql
    params = set(re.findall(r":([a-z_]+)", sql_no_comments))
    assert params == {"cr_output_catalog", "cr_output_schema", "min_cell_size"}
    for banned in ("http", "hls_fde_dev", "@", "${"):
        assert banned not in sql_no_comments
