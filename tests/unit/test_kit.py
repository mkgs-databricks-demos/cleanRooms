"""Collaborator kit (session 12, L200-D, D2). Offline only: an in-memory fake of the partner-side clean room,
asset, grants and output catalog APIs returning real databricks-sdk dataclasses. Sockets are blocked.
"""
from __future__ import annotations

import argparse
import json
import socket
from pathlib import Path

import pytest
import yaml
from databricks.sdk.errors import BadRequest, NotFound
from databricks.sdk.service.cleanrooms import CleanRoom, CleanRoomAsset

from cleanroomsdk.approval.file_provider import LocalFileStore
from cleanroomsdk.context import RunContext
from cleanroomsdk.errors import ExitCode
from cleanroomsdk.kit import cli as kit_cli
from cleanroomsdk.kit import generator, partner
from cleanroomsdk.manifest import load_collaborator_manifest, load_manifest

REPO = Path(__file__).resolve().parents[2]
ROOM = "crsdk_build_kit"
ALIAS = "partner_a"
PROOM = f"{ROOM}_{ALIAS}"
ME = "steward@partner-a.example.com"
RUNNER = "runner@partner-a.example.com"
QUOTA_MSG = ("Cannot create 1 Catalog(s) in Metastore 3f1c (estimated count: 5000, limit: 5000). "
             "Please delete unused catalogs.")
RETRY = {"sleep": lambda _s: None, "rand": lambda: 0.5}
POLL = {"sleep": lambda _s: None, "interval": 0}
DEV_VARS = dict(
    room_name=ROOM, owner_principal="owner@example.com", approver_principal="approver@example.com",
    runner_principal="runner@example.com", reviewer_principal="reviewer@example.com",
    browser_principal="browser@example.com",
    partner_a_global_metastore_id="aws:us-east-1:11111111-1111-1111-1111-111111111111",
    partner_a_workspace_id=1234567890, partner_a_email=ME, regulated=False, expected_compliance_standards=[])


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def guard(*_a, **_k):
        raise AssertionError("network access in a unit test")
    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(socket, "create_connection", guard)


# ------------------------------------------------------------------------------------- fake client

class _Obj:
    def __init__(self, d):
        self._d = d

    def as_dict(self):
        return json.loads(json.dumps(self._d))


class FakePartner:
    def __init__(self, *, csp_mismatch=False, quota=False, owner=ME):
        self.room = {
            "name": PROOM, "owner": owner, "status": "ACTIVE", "local_collaborator_alias": ALIAS,
            "access_restricted": "CSP_MISMATCH" if csp_mismatch else "NO_RESTRICTION",
            "output_catalog": {"status": "NOT_CREATED"},
            "remote_detailed_info": {"cloud_vendor": "aws", "region": "us-east-1", "egress_network_policy": {
                "internet_access": {"restriction_mode": "RESTRICTED_ACCESS"}}}}
        self.assets: dict[tuple[str, str], dict] = {}
        self.grant_state: dict[str, set[str]] = {}
        self.quota = quota
        self.calls: list[str] = []
        self.reviews: list[dict] = []
        self.clean_rooms = _Rooms(self)
        self.clean_room_assets = _Assets(self)
        self.clean_room_auto_approval_rules = _Rules()
        self.grants = _Grants(self)
        self.current_user = _Me()
        self.tables = _Tables()


class _Me:
    def me(self):
        return type("U", (), {"user_name": ME})()


class _Tables:
    missing: set[str] = set()

    def get(self, name):
        if name in self.missing:
            raise NotFound(f"table {name} not found")
        return _Obj({"full_name": name})


class _Rooms:
    def __init__(self, f):
        self.f = f

    def get(self, name):
        if name != PROOM:
            raise NotFound(f"clean room {name} not found")
        return CleanRoom.from_dict(json.loads(json.dumps(self.f.room)))

    def create_output_catalog(self, clean_room_name, output_catalog):
        self.f.calls.append("create_output_catalog")
        if self.f.quota:
            raise BadRequest(QUOTA_MSG)
        oc = {"catalog_name": output_catalog.catalog_name, "status": "CREATED"}
        self.f.room["output_catalog"] = oc
        return _Obj({"output_catalog": oc})


class _Rules:
    def list(self, room):
        return []


class _Assets:
    def __init__(self, f):
        self.f = f

    def list(self, room):
        return [CleanRoomAsset.from_dict(json.loads(json.dumps(a))) for _, a in sorted(self.f.assets.items())]

    def get(self, room, asset_type, name):
        key = (getattr(asset_type, "value", asset_type), name)
        if key not in self.f.assets:
            raise NotFound(f"asset {name} not found")
        return CleanRoomAsset.from_dict(json.loads(json.dumps(self.f.assets[key])))

    def create(self, room, asset):
        self.f.calls.append("assets.create")
        d = asset.as_dict()
        d.update(status="ACTIVE", owner_collaborator_alias=ALIAS, added_at=1)
        self.f.assets[(d["asset_type"], d["name"])] = d
        return CleanRoomAsset.from_dict(d)

    def create_clean_room_asset_review(self, room, asset_type, name, *, notebook_review=None,
                                       jar_analysis_review=None):
        rv = notebook_review or jar_analysis_review
        self.f.reviews.append({"name": name, **rv.as_dict()})
        a = self.f.assets[(asset_type.value, name)]
        body = a["notebook"] if asset_type.value == "NOTEBOOK_FILE" else a["jar_analysis"]
        body["review_state"] = rv.review_state.value
        body["etag"] = body["etag"] + "-reviewed"
        return _Obj({"notebook_review_state": rv.review_state.value})


class _Grants:
    def __init__(self, f):
        self.f = f

    def get(self, securable_type, full_name, **_kw):
        return _Obj({"privilege_assignments": [{"principal": p, "privileges": sorted(v)}
                                               for p, v in sorted(self.f.grant_state.items()) if v]})

    def update(self, securable_type, full_name, changes):
        self.f.calls.append("grants.update")
        for c in changes:
            privs = self.f.grant_state.setdefault(c.principal, set())
            privs |= {p.value for p in c.add or []}
            privs -= {p.value for p in c.remove or []}


class MemStore:
    def __init__(self):
        self.files: dict[str, str] = {}

    def write_text(self, path, text):
        self.files[path] = text


def _cm(tmp_path: Path, **extra):
    doc = {"schema_version": "1.2", "room_name": ROOM, "alias": ALIAS,
           "assets": [{"type": "table", "local_name": "partner_cat.study.reference_features"}],
           "grants": [{"principal": RUNNER, "privileges": ["EXECUTE CLEAN ROOM TASK"]}], **extra}
    p = tmp_path / "cleanroom.collaborator.yml"
    p.write_text(yaml.safe_dump(doc))
    return load_collaborator_manifest(p, env="dev", catalog="partner_cat")


def _ctx():
    return RunContext(target="dev", catalog="partner_cat", room=PROOM, run_id="20261209T120000Z-abcdef")


def _apply(f, cm, **kw):
    return partner.collaborator_apply(_ctx(), cm, PROOM, w=f, author=ME, store=MemStore(), retry_opts=RETRY,
                                      poll_opts=POLL, **kw)


# ------------------------------------------------------------------------------------------ generator

def _creator_manifest():
    return load_manifest(REPO / "examples/two_party_approval/cleanroom.yml", DEV_VARS, env="dev",
                         catalog="example_dev")


def test_generate_kits_writes_every_file(tmp_path):
    m = _creator_manifest()
    ctx = RunContext(target="dev", catalog="example_dev", room=m.name)
    kits = generator.generate_kits(ctx, m, LocalFileStore(tmp_path))
    assert [str(k) for k in kits] == [f"/Volumes/example_dev/cleanrooms/{ROOM}/kits/partner_a"]
    root = tmp_path / kits[0].relative_to("/")
    files = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())
    assert files == ["README.md", "bundle/.gitignore", "bundle/README.md", "bundle/cleanroom.collaborator.yml",
                     "bundle/databricks.yml",
                     "bundle/resources/collaborator_apply.job.yml", "cleanroom.collaborator.yml",
                     "notebook/collaborator_setup.ipynb"]
    # the partner's variable-overrides.json (catalog, run_as) must never be committed from the kit bundle
    assert ".databricks/" in (root / "bundle/.gitignore").read_text().splitlines()
    readme = (root / "README.md").read_text()
    for needle in (ROOM, "us-east-1", "restricted", "`partner_a`", "How to approve", "overlap",
                   "bundle/.databricks/bundle/dev/variable-overrides.json"):
        assert needle in readme
    # an invited collaborator's room just appears; there is no invitation to accept
    assert "accept the invitation" not in readme.lower() and "nothing to accept" in readme
    # the pre-filled subset validates against the collaborator schema
    cm = load_collaborator_manifest(root / "cleanroom.collaborator.yml", env="dev", catalog="example_dev")
    assert (cm.room_name, cm.alias, cm.output_catalog) == (ROOM, ALIAS, f"{ROOM}_partner_a_output")
    json.loads((root / "notebook/collaborator_setup.ipynb").read_text())


def test_generate_rejects_unknown_alias(tmp_path):
    m = _creator_manifest()
    ctx = RunContext(target="dev", catalog="example_dev", room=m.name)
    with pytest.raises(ValueError):
        generator.generate_kits(ctx, m, LocalFileStore(tmp_path), aliases=["nobody"])


def test_packaged_bundle_matches_repo_bundle():
    packaged = generator.bundle_template_files()
    repo_dir = REPO / "bundles/collaborator_kit"
    repo = {
        str(p.relative_to(repo_dir)): p.read_text()
        for p in sorted(repo_dir.rglob("*"))
        if p.is_file() and ".databricks" not in p.relative_to(repo_dir).parts
    }
    assert packaged == repo
    job = yaml.safe_load(packaged["resources/collaborator_apply.job.yml"])["resources"]["jobs"]["collaborator_apply"]
    params = job["tasks"][1]["python_wheel_task"]["parameters"]
    assert params[:2] == ["collaborator", "apply"]
    assert set(yaml.safe_load(packaged["databricks.yml"])["variables"]) >= {"room_name", "alias", "catalog",
                                                                           "collaborator_manifest"}


def test_notebook_template_is_valid_and_not_hardcoded():
    nb = json.loads(generator.notebook_template())
    assert nb["nbformat"] == 4 and nb["cells"]
    src = "".join("".join(c["source"]) for c in nb["cells"])
    for forbidden in ("example_dev", "crsdk_", "@", "partner_a", ROOM):
        assert forbidden not in src
    for call in ("collaborator_preflight", "collaborator_plan", "collaborator_apply", "list_pending_reviews",
                 "collaborator_review", "dbutils.widgets"):
        assert call in src


# --------------------------------------------------------------------------------------- partner side

def test_partner_room_name():
    assert partner.partner_room_name(ROOM, ALIAS, True) == PROOM
    assert partner.partner_room_name(PROOM, ALIAS, True) == PROOM
    assert partner.partner_room_name(ROOM, ALIAS, False) == ROOM


def test_preflight_ok(tmp_path):
    res = partner.collaborator_preflight(FakePartner(), _cm(tmp_path), PROOM, retry_opts=RETRY)
    assert res.ok and res.exit_code == 0
    assert [c.id for c in res.checks] == ["K01_room_visible", "K02_room_active", "K03_not_csp_mismatch",
                                          "K04_alias_matches", "K05_can_manage_room", "K06_assets_valid"]


def test_preflight_failures(tmp_path):
    cm = _cm(tmp_path)
    res = partner.collaborator_preflight(FakePartner(), cm, ROOM, retry_opts=RETRY)
    assert not res.ok and res.exit_code == ExitCode.VALIDATION and res.checks[0].id == "K01_room_visible"
    assert "nothing to accept" in res.checks[0].detail and "accept the invitation" not in res.checks[0].detail
    res = partner.collaborator_preflight(FakePartner(csp_mismatch=True), cm, PROOM, retry_opts=RETRY)
    assert {c.id for c in res.checks if not c.ok} == {"K03_not_csp_mismatch"}
    res = partner.collaborator_preflight(FakePartner(owner="someone@else.com"), cm, PROOM, retry_opts=RETRY)
    assert {c.id for c in res.checks if not c.ok} == {"K05_can_manage_room"}
    f = FakePartner()
    f.tables.missing = {"partner_cat.study.reference_features"}
    res = partner.collaborator_preflight(f, cm, PROOM, retry_opts=RETRY)
    f.tables.missing = set()
    assert {c.id for c in res.checks if not c.ok} == {"K06_assets_valid"}


def test_plan_uses_partner_alias_and_skips_creator_assets(tmp_path):
    f = FakePartner()
    f.assets[("TABLE", "creator.study.cohort")] = {
        "name": "creator.study.cohort", "asset_type": "TABLE", "status": "ACTIVE",
        "owner_collaborator_alias": "creator", "table_local_details": {"local_name": "c.study.cohort"}}
    plan = partner.collaborator_plan(f, _cm(tmp_path), PROOM, ME, retry_opts=RETRY, created_at="2026-12-09T12:00:00Z")
    labels = [(a.op, a.type, a.name) for a in plan.actions]
    assert labels == [("add", "TABLE", "partner_a.study.reference_features"),
                      ("create", "output_catalog", f"{ROOM}_partner_a_output"),
                      ("grant", "grant", RUNNER)]
    assert not plan.fixed_drift and plan.room == PROOM


def test_apply_creates_then_rerun_converges(tmp_path):
    f, cm = FakePartner(), _cm(tmp_path)
    res = _apply(f, cm)
    assert res.status == "ok" and res.exit_code == 0 and res.output_catalog_status == "created"
    assert f.grant_state[RUNNER] == {"EXECUTE_CLEAN_ROOM_TASK"}
    assert ("TABLE", "partner_a.study.reference_features") in f.assets
    calls = list(f.calls)
    again = partner.collaborator_plan(f, cm, PROOM, ME, retry_opts=RETRY)
    assert again.is_noop
    res2 = _apply(f, cm)
    assert res2.status == "ok" and f.calls == calls  # nothing re-executed


def test_apply_skips_output_catalog_on_quota(tmp_path):
    f = FakePartner(quota=True)
    res = _apply(f, _cm(tmp_path))
    assert res.exit_code == 0 and res.output_catalog_status == "skipped_quota"
    assert any(a.status == "skipped_quota" for a in res.actions)
    assert f.grant_state[RUNNER] == {"EXECUTE_CLEAN_ROOM_TASK"}


def _with_notebook(f, owner="creator"):
    f.assets[("NOTEBOOK_FILE", "overlap")] = {
        "name": "overlap", "asset_type": "NOTEBOOK_FILE", "status": "ACTIVE", "owner_collaborator_alias": owner,
        "notebook": {"etag": "e1", "review_state": "PENDING", "notebook_content": "x"}}


def test_review_approve_and_reject():
    f = FakePartner()
    _with_notebook(f)
    pending = partner.list_pending_reviews(f, PROOM, alias=ALIAS, retry_opts=RETRY)
    assert [(p["name"], p["etag"]) for p in pending] == [("overlap", "e1")]
    r = partner.collaborator_review(f, PROOM, "overlap", "approve", "ok", alias=ALIAS, retry_opts=RETRY)
    assert (r.decision, r.review_state, r.etag_reviewed, r.etag_after) == ("APPROVED", "APPROVED", "e1", "e1-reviewed")
    assert f.reviews[-1]["etag"] == "e1" and f.reviews[-1]["comment"] == "ok"
    assert partner.list_pending_reviews(f, PROOM, alias=ALIAS, retry_opts=RETRY) == []
    f2 = FakePartner()
    _with_notebook(f2)
    with pytest.raises(partner.CollaboratorError):
        partner.collaborator_review(f2, PROOM, "overlap", "reject", "", alias=ALIAS, retry_opts=RETRY)
    r = partner.collaborator_review(f2, PROOM, "overlap", "reject", "suppression too low", alias=ALIAS,
                                    retry_opts=RETRY)
    assert r.review_state == "REJECTED"


def test_review_refuses_own_asset():
    f = FakePartner()
    _with_notebook(f, owner=ALIAS)
    assert partner.list_pending_reviews(f, PROOM, alias=ALIAS, retry_opts=RETRY) == []
    with pytest.raises(partner.CollaboratorError):
        partner.collaborator_review(f, PROOM, "overlap", "approve", "x", alias=ALIAS, retry_opts=RETRY)


# ------------------------------------------------------------------------------------------------ CLI

def _parser():
    p = argparse.ArgumentParser(prog="cleanroomsdk")
    kit_cli.register(p.add_subparsers(dest="command"))
    return p


def test_register_adds_five_subcommands():
    p = _parser()
    sub = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction))
    collab = sub.choices["collaborator"]
    inner = next(a for a in collab._actions if isinstance(a, argparse._SubParsersAction))
    assert sorted(inner.choices) == ["apply", "generate", "plan", "preflight", "review"]
    a = p.parse_args(["collaborator", "apply", "--room", ROOM, "--alias", ALIAS, "-m", "x.yml",
                      "--same-metastore", "true", "--catalog", "c"])
    assert a.func is kit_cli.cmd_apply and a.same_metastore is True
    assert p.parse_args(["collaborator", "preflight", "-m", "x.yml", "--same-metastore"]).same_metastore is True
    assert p.parse_args(["collaborator", "preflight", "-m", "x.yml", "--same-metastore", "false"]).same_metastore is False


def test_cli_preflight_and_review(tmp_path, capsys):
    cm_path = tmp_path / "cleanroom.collaborator.yml"
    _cm(tmp_path)
    f = FakePartner()
    _with_notebook(f)
    p = _parser()
    a = p.parse_args(["collaborator", "preflight", "-m", str(cm_path), "--same-metastore", "--catalog", "partner_cat"])
    assert a.func(a, client_factory=lambda: f) == 0
    a = p.parse_args(["collaborator", "review", "--room", ROOM, "--alias", ALIAS, "--same-metastore", "--list"])
    assert a.func(a, client_factory=lambda: f) == 0
    assert "overlap" in capsys.readouterr().out
    a = p.parse_args(["collaborator", "review", "--room", ROOM, "--alias", ALIAS, "--same-metastore",
                      "--asset", "overlap"])
    assert a.func(a, client_factory=lambda: f) == ExitCode.VALIDATION
    a = p.parse_args(["collaborator", "apply", "-m", str(cm_path), "--same-metastore"])
    assert a.func(a, client_factory=lambda: f) == ExitCode.VALIDATION  # --catalog required


def test_cli_generate(tmp_path):
    # CLI --var values are strings and the loader does not coerce integers, so the integer workspace id is a
    # literal in a temporary copy of the example manifest (see the session 12 summary, request to session 11).
    src = (REPO / "examples/two_party_approval/cleanroom.yml").read_text()
    man = tmp_path / "cleanroom.yml"
    man.write_text(src.replace("${var.partner_a_workspace_id}", "1234567890"))
    p = _parser()
    vars_ = {k: v for k, v in DEV_VARS.items() if k != "partner_a_workspace_id"}
    args = ["collaborator", "generate", "-m", str(man), "--catalog", "example_dev"] + [
        x for k, v in vars_.items() for x in ("--var", f"{k}={json.dumps(v) if not isinstance(v, str) else v}")]
    a = p.parse_args(args)
    assert a.func(a, store=LocalFileStore(tmp_path)) == 0
    assert (tmp_path / f"Volumes/example_dev/cleanrooms/{ROOM}/kits/partner_a/README.md").is_file()
