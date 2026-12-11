"""Session 15: verify suite V01-V09 (offline, fakes only; sockets blocked)."""
from __future__ import annotations

import argparse
import base64
import dataclasses
import hashlib
import json
import pathlib
import socket

import pytest
from databricks.sdk.errors import NotFound

from cleanroomsdk.context import RunContext
from cleanroomsdk.errors import ExitCode, RemoteError
from cleanroomsdk.evidence.store import LocalEvidenceStore
from cleanroomsdk.manifest import load_manifest
from cleanroomsdk.runs.notebook import NotebookRunResult
from cleanroomsdk.verify import cli as verify_cli
from cleanroomsdk.verify import tests as vt
from cleanroomsdk.verify.probes import PROBES, render_probe
from cleanroomsdk.verify.suite import REPORT_NAME, applicability, parse_tests, run_verify

ROOT = pathlib.Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "examples" / "two_party_approval" / "cleanroom.yml"
U = "matthew.giglia@databricks.com"
DEV_VARS = dict(room_name="example", regulated=False, expected_compliance_standards=[], owner_principal=U,
                approver_principal=U, runner_principal=U, reviewer_principal=U, browser_principal=U,
                partner_a_global_metastore_id="aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d",
                partner_a_workspace_id=7474657291520070, partner_a_email=U)
ROOM = "example"
PARTNER_ROOM = "example_partner_a"
RUN_ID = "20261209T101500Z-1a2b3c"
CATALOG = "hls_fde_dev"
OUT_CAT = "example_output"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*a, **k):
        raise AssertionError("network access in a unit test")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


@pytest.fixture
def manifest():
    return load_manifest(MANIFEST, DEV_VARS, env="dev", catalog=CATALOG)


# --------------------------------------------------------------------------------------- fakes
class FakeAssets:
    """In-memory clean room assets. ``secure=False`` models a broken platform (edits keep approval)."""

    def __init__(self, secure=True, fail_delete=False):
        self.store: dict[str, dict] = {}
        self.secure, self.fail_delete = secure, fail_delete
        self.reviews: list[tuple[str, str, str]] = []

    @staticmethod
    def _room(room):
        assert room in (ROOM, PARTNER_ROOM), room
        return ROOM

    def get(self, room, asset_type, name):
        self._room(room)
        if name not in self.store:
            raise NotFound(f"asset {name} not found")
        return json.loads(json.dumps(self.store[name]))

    def create(self, room, asset):
        self._room(room)
        d = asset.as_dict()
        d["status"] = "ACTIVE"
        if "notebook" in d:
            d["notebook"]["etag"] = hashlib.sha256(d["notebook"]["notebook_content"].encode()).hexdigest()
            d["notebook"]["review_state"] = "PENDING"
        self.store[asset.name] = d
        return d

    def update(self, room, asset_type, name, asset):
        self._room(room)
        d = asset.as_dict()
        old = self.store[name]
        if "notebook" in d:
            if self.secure:
                d["notebook"]["etag"] = hashlib.sha256(d["notebook"]["notebook_content"].encode()).hexdigest()
                d["notebook"]["review_state"] = "PENDING"
            else:
                d["notebook"]["etag"] = old["notebook"]["etag"]
                d["notebook"]["review_state"] = old["notebook"]["review_state"]
        d["status"] = "ACTIVE"
        self.store[name] = d
        return d

    def delete(self, room, asset_type, name):
        self._room(room)
        if self.fail_delete:
            raise RuntimeError("delete refused")
        self.store.pop(name, None)

    def create_clean_room_asset_review(self, room, asset_type, name, notebook_review=None, **_):
        self.reviews.append((room, name, notebook_review.etag))
        nb = self.store[name]["notebook"]
        # the author's own review is accepted but does not approve (S2 f run 5)
        if room == PARTNER_ROOM and notebook_review.etag == nb["etag"]:
            nb["review_state"] = "APPROVED"


class FakeRooms:
    def __init__(self, output_status):
        self.output_status = output_status

    def get(self, room):
        oc = {"catalog_name": OUT_CAT, "status": self.output_status} if self.output_status else {}
        return {"name": room, "output_catalog": oc}


class FakeWorkspace:
    def __init__(self, secure=True, output_status="CREATED", fail_delete=False):
        self.clean_room_assets = FakeAssets(secure, fail_delete)
        self.clean_rooms = FakeRooms(output_status)


def fake_encoder(name, ipynb):
    return base64.b64encode(ipynb).decode()


class FakeRunner:
    """Enforces approval, runners, egress, asset access and a new output schema per run when secure."""

    def __init__(self, w, secure=True, creator="creator", raise_exc=None):
        self.w, self.secure, self.creator, self.raise_exc = w, secure, creator, raise_exc
        self.calls: list[str] = []
        self.n = 0

    def __call__(self, w, room, notebook, etag, params, wait, *, wait_minutes=0, run_name=None):
        self.calls.append(notebook)
        if self.raise_exc:
            raise self.raise_exc
        nb = w.clean_room_assets.store[notebook]["notebook"]
        self.n += 1
        res = NotebookRunResult(room=room, notebook=notebook, etag=etag, run_id=self.n, output_catalog=OUT_CAT,
                                output_schema_name=f"run_{self.n}" if self.secure else "shared")
        if self.secure:
            if nb["review_state"] != "APPROVED":
                raise RemoteError(f"notebook {notebook} is not approved")
            if self.creator not in (nb.get("runner_collaborator_aliases") or []):
                raise RemoteError(f"{self.creator} is not a runner of {notebook}")
            content = base64.b64decode(nb["notebook_content"]).decode()
            if "egress_probe" in content or "EGRESS" in content:
                res.result_state = "FAILED"
                res.state_message = "EGRESS_BLOCKED"
                return res
            tables = [n for n in w.clean_room_assets.store if n.endswith("_v08_tbl")]
            if "_v08_tbl" in content and not tables:
                res.result_state = "FAILED"
                return res
        res.result_state = "SUCCESS"
        return res


class FakeSql:
    def __init__(self, secure=True):
        self.secure = secure
        self.statements: list[str] = []

    def __call__(self, stmt):
        self.statements.append(stmt)
        if self.secure and stmt.startswith("CREATE TABLE") and f"`{OUT_CAT}`" in stmt:
            raise RuntimeError("PERMISSION_DENIED: output tables are read-only")
        return []


def _collab_sql(secure=True):
    def run(stmt):
        if secure:
            raise RuntimeError("TABLE_OR_VIEW_NOT_FOUND")
        return [[1]]
    return run


def _ctx(w, target="dev"):
    return RunContext(target=target, catalog=CATALOG, room=ROOM, run_id=RUN_ID, client_factory=lambda: w)


def _run(manifest, *, secure=True, output_status="CREATED", target="dev", tests=None, fail_delete=False,
         raise_exc=None, tmp_path=None, **kw):
    w = FakeWorkspace(secure, output_status, fail_delete)
    runner = FakeRunner(w, secure, raise_exc=raise_exc)
    sql = FakeSql(secure)
    store = LocalEvidenceStore(tmp_path) if tmp_path else None
    report = run_verify(_ctx(w, target), manifest, ROOM, target, tests, sql=sql, run_notebook_fn=runner,
                        notebook_encoder=fake_encoder, store=store, write_report=tmp_path is not None, **kw)
    return report, w, runner, sql


def _status(report):
    return {r.id: r.status for r in report.results}


def _probe_names(w):
    return [n for n in w.clean_room_assets.store if "crsdk_verify_" in n]


# ------------------------------------------------------------------------------ applicability
def test_applicability_dev_same_metastore(manifest):
    m = applicability(manifest, "dev")
    assert {t: v["status"] for t, v in m.items()} == {
        "V01": "runnable", "V02": "runnable", "V03": "not_applicable", "V04": "runnable", "V05": "runnable",
        "V06": "runnable", "V07": "not_applicable", "V08": "runnable", "V09": "runnable"}
    assert "second party" in m["V03"]["reason"] and "catalog quota" in m["V04"]["reason"]


def test_applicability_prd_and_open_egress(manifest):
    assert all(v["status"] == "runnable" for v in applicability(manifest, "prd").values())
    open_room = dataclasses.replace(manifest, egress="open")
    assert applicability(open_room, "dev")["V06"]["status"] == "not_applicable"
    assert applicability(manifest, "prd", same_metastore=True)["V07"]["status"] == "not_applicable"


def test_parse_tests():
    assert parse_tests(None) == list(vt.TEST_IDS)
    assert parse_tests("v09, V01,V01") == ["V01", "V09"]
    with pytest.raises(Exception) as e:
        parse_tests("V01,V99")
    assert getattr(e.value, "exit_code", None) == ExitCode.VALIDATION


# --------------------------------------------------------------------------------- pass paths
def test_dev_secure_all_pass_and_report_written(manifest, tmp_path):
    report, w, runner, sql = _run(manifest, tmp_path=tmp_path)
    assert _status(report) == {"V01": "pass", "V02": "pass", "V03": "not_applicable", "V04": "pass",
                               "V05": "pass", "V06": "pass", "V07": "not_applicable", "V08": "pass",
                               "V09": "pass"}, [(r.id, r.reason) for r in report.results]
    assert report.ok and report.exit_code == 0
    assert _probe_names(w) == []                                       # every probe asset removed
    assert any(s.startswith("DROP TABLE IF EXISTS") and "_v08_tbl" in s for s in sql.statements)
    # approvals came from the partner securable, never the author's own room
    assert w.clean_room_assets.reviews and all(r[0] == PARTNER_ROOM for r in w.clean_room_assets.reviews)
    path = tmp_path / f"Volumes/{CATALOG}/cleanrooms/{ROOM}/runs/{RUN_ID}/{REPORT_NAME}"
    data = json.loads(path.read_text())
    assert data["ok"] is True and data["counts"]["pass"] == 7 and len(data["results"]) == 9
    assert report.path.endswith(f"runs/{RUN_ID}/{REPORT_NAME}")
    v09 = next(r for r in report.results if r.id == "V09")
    assert "1.0.1.jar" in v09.evidence["jar_v2"] and "in_place_jar_overwrite" in v09.evidence["informational"]


def test_report_is_never_overwritten(manifest, tmp_path):
    _run(manifest, tmp_path=tmp_path, tests="V01")
    with pytest.raises(FileExistsError):
        _run(manifest, tmp_path=tmp_path, tests="V01")


@pytest.mark.parametrize("status", ["NOT_CREATED", None])
def test_catalog_quota_skips_v04_v05(manifest, status):
    report, w, _, _ = _run(manifest, output_status=status, tests="V04,V05")
    for r in report.results:
        assert r.status == "skipped" and r.reason.startswith("catalog quota"), r
    assert report.exit_code == 0 and _probe_names(w) == []


def test_prd_second_party_tests(manifest):
    m = dataclasses.replace(manifest, env="prd")
    w = FakeWorkspace()
    from cleanroomsdk.verify.tests import partner_room_reviewer
    report = run_verify(_ctx(w, "prd"), m, ROOM, "prd", "V03,V07", run_notebook_fn=FakeRunner(w),
                        notebook_encoder=fake_encoder, reviewer=partner_room_reviewer(w, PARTNER_ROOM),
                        collaborator_sql=_collab_sql(True), write_report=False)
    assert _status(report) == {"V03": "pass", "V07": "pass"}
    assert _probe_names(w) == []


def test_prd_without_reviewer_or_collaborator_sql_is_skipped(manifest):
    w = FakeWorkspace()
    report = run_verify(_ctx(w, "prd"), manifest, ROOM, "prd", "V02,V07", run_notebook_fn=FakeRunner(w),
                        notebook_encoder=fake_encoder, write_report=False)
    assert _status(report) == {"V02": "skipped", "V07": "skipped"}
    assert "reviewer" in report.results[0].reason
    assert _probe_names(w) == []


def test_no_sql_executor_skips_v04_v08(manifest):
    w = FakeWorkspace()
    report = run_verify(_ctx(w), manifest, ROOM, "dev", "V04,V08", run_notebook_fn=FakeRunner(w),
                        notebook_encoder=fake_encoder, write_report=False)
    assert _status(report) == {"V04": "skipped", "V08": "skipped"}
    assert report.exit_code == 0


# --------------------------------------------------------------------------------- fail paths
def test_insecure_platform_fails_every_runnable_test(manifest):
    m = dataclasses.replace(manifest, env="prd")
    w = FakeWorkspace(secure=False)
    from cleanroomsdk.verify.tests import partner_room_reviewer
    report = run_verify(_ctx(w, "prd"), m, ROOM, "prd", None, sql=FakeSql(False), run_notebook_fn=FakeRunner(w, False),
                        notebook_encoder=fake_encoder, reviewer=partner_room_reviewer(w, PARTNER_ROOM),
                        collaborator_sql=_collab_sql(False), write_report=False)
    assert set(_status(report).values()) == {"fail"}, [(r.id, r.status, r.reason) for r in report.results]
    assert report.exit_code == int(ExitCode.VALIDATION)
    assert _probe_names(w) == []                                       # cleaned even when every test fails
    v04 = next(r for r in report.results if r.id == "V04")
    assert "succeeded" in v04.reason and any("drop" in d for d in v04.evidence["cleanup"]["done"])


def test_auto_approved_probe_fails_v01(manifest, monkeypatch):
    w = FakeWorkspace()
    orig = w.clean_room_assets.create

    def create(room, asset):
        d = orig(room, asset)
        d["notebook"]["review_state"] = "APPROVED"
        return d
    monkeypatch.setattr(w.clean_room_assets, "create", create)
    report = run_verify(_ctx(w), manifest, ROOM, "dev", "V01", run_notebook_fn=FakeRunner(w),
                        notebook_encoder=fake_encoder, write_report=False)
    assert report.results[0].status == "fail" and "without a review" in report.results[0].reason
    assert _probe_names(w) == []


def test_self_review_does_not_count_as_approval(manifest):
    w = FakeWorkspace()
    from cleanroomsdk.verify.tests import partner_room_reviewer
    report = run_verify(_ctx(w), manifest, ROOM, "dev", "V02", run_notebook_fn=FakeRunner(w),
                        notebook_encoder=fake_encoder, reviewer=partner_room_reviewer(w, ROOM), write_report=False)
    assert report.results[0].status == "fail" and "PENDING after the review" in report.results[0].reason
    assert _probe_names(w) == []


# ------------------------------------------------------------------------------------ cleanup
@pytest.mark.parametrize("exc", [RuntimeError("boom"), RemoteError("remote down")])
def test_cleanup_on_exception(manifest, exc):
    report, w, runner, sql = _run(manifest, raise_exc=exc, tests="V01,V05,V08")
    assert runner.calls                                                # the runs were attempted
    assert _probe_names(w) == []
    assert any("DROP TABLE IF EXISTS" in s for s in sql.statements)
    by_id = {r.id: r for r in report.results}
    if isinstance(exc, RemoteError):
        assert by_id["V01"].status == "pass"                           # a blocked run is V01's expected outcome
    else:
        assert by_id["V01"].status == "fail" and "RuntimeError" in by_id["V01"].reason
    assert by_id["V05"].status == "fail" and by_id["V08"].status == "fail"


def test_reviewer_exception_still_cleans_up(manifest):
    w = FakeWorkspace()

    def bad_reviewer(name, etag):
        raise RuntimeError("review API down")
    report = run_verify(_ctx(w), manifest, ROOM, "dev", "V02,V06,V09", run_notebook_fn=FakeRunner(w),
                        notebook_encoder=fake_encoder, reviewer=bad_reviewer, write_report=False)
    assert set(_status(report).values()) == {"fail"}
    assert _probe_names(w) == []


def test_failed_cleanup_fails_the_test(manifest):
    report, w, _, _ = _run(manifest, fail_delete=True, tests="V01")
    r = report.results[0]
    assert r.status == "fail" and "cleanup failed" in r.reason and r.evidence["cleanup"]["errors"]
    assert report.exit_code == int(ExitCode.VALIDATION)


# ------------------------------------------------------------------------------------- probes
def test_probes_render_valid_notebooks():
    for p in PROBES:
        nb = json.loads(render_probe(p, marker="m1", table="creator.study.t", host="example.com",
                                     jar_path="/Volumes/creator/study/jars/x-1.0.0.jar"))
        assert nb["nbformat"] == 4 and "{{" not in json.dumps(nb)
    assert "crsdk_x-1.0.1.jar" in render_probe("v09_jar_probe", jar_path="/Volumes/a/b/c/crsdk_x-1.0.1.jar").decode()
    with pytest.raises(ValueError):
        render_probe("v01_probe", table='x"; import os')
    with pytest.raises(ValueError):
        render_probe("nope")


def test_probe_names_are_namespaced(manifest):
    assert vt.run_token(RUN_ID) == "20261209t101500z_1a2b3c"
    env = vt.VerifyEnv(w=None, room=ROOM, manifest=manifest, target="dev", run_token=vt.run_token(RUN_ID),
                       run_notebook=None, notebook_encoder=fake_encoder)
    assert vt.probe_name(env, "V08", "_tbl") == "crsdk_verify_20261209t101500z_1a2b3c_v08_tbl"


# ---------------------------------------------------------------------------------------- CLI
def _parser():
    p = argparse.ArgumentParser(prog="cleanroomsdk")
    sub = p.add_subparsers(dest="command", required=True)
    verify_cli.register(sub)
    return p


def _argv(*extra):
    argv = ["verify", "--room", ROOM, "--catalog", CATALOG, "--manifest", str(MANIFEST), "--run-id", RUN_ID]
    for k, v in DEV_VARS.items():
        argv += ["--var", f"{k}={json.dumps(v) if isinstance(v, (bool, list)) else v}"]
    return argv + list(extra)


def test_cli_register_contract():
    a = _parser().parse_args(_argv("--tests", "V01,V02", "--target", "dev"))
    assert a.func is verify_cli.cmd_verify and a.tests == "V01,V02" and a.target == "dev"


def test_cli_exit_codes(manifest, monkeypatch, tmp_path, capsys):
    import cleanroomsdk.verify.cli as c

    monkeypatch.setattr(c, "_kv", lambda pairs: DEV_VARS)            # booleans/lists as the manifest needs
    for secure, code in ((True, 0), (False, 10)):
        w = FakeWorkspace(secure)
        a = _parser().parse_args(_argv("--tests", "V01", "--json"))
        rc = c.cmd_verify(a, client_factory=lambda: w, store=LocalEvidenceStore(tmp_path / str(secure)),
                          sql=FakeSql(secure), run_notebook_fn=FakeRunner(w, secure), notebook_encoder=fake_encoder)
        assert rc == code
        assert json.loads(capsys.readouterr().out)["exit_code"] == code
    a = _parser().parse_args(_argv("--tests", "V42"))
    assert c.cmd_verify(a, client_factory=FakeWorkspace, store=LocalEvidenceStore(tmp_path / "x"),
                        run_notebook_fn=lambda *a, **k: None, notebook_encoder=fake_encoder) == 10
