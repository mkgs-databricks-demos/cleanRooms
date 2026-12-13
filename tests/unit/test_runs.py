"""Session 14: run-notebook, copy-out, runs CLI contract and the room_ops render (offline, fakes only)."""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import io
import pathlib
import zipfile

import pytest
from databricks.sdk.service import cleanrooms, jobs

from cleanroomsdk.context import RunContext
from cleanroomsdk.errors import ExitCode, ManifestError, RemoteError
from cleanroomsdk.manifest import load_manifest
from cleanroomsdk.manifest.model import JarUdf
from cleanroomsdk.runs import cli as runs_cli
from cleanroomsdk.runs.copy_out import copy_out, copy_statements, is_quota_or_absent, split_target
from cleanroomsdk.runs.notebook import (build_submit_task, find_task_run, merge_params, run_notebook,
                                        verify_notebook_jars)
from cleanroomsdk.runs.room_ops_render import render_room_ops, render_room_ops_yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
EX = ROOT / "examples"
RENDERED = ROOT / "bundles" / "room_ops" / "resources" / "two_party_approval.jobs.yml"
U = "matthew.giglia@databricks.com"
DEV_VARS = dict(room_name="example", regulated=False, expected_compliance_standards=[], owner_principal=U,
                approver_principal=U, runner_principal=U, reviewer_principal=U, browser_principal=U,
                partner_a_global_metastore_id="aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d",
                partner_a_workspace_id=7474657291520070, partner_a_email=U)
QUOTA_TEXT = "Failed to create catalog: estimated count: 5000, limit: 5000"


@pytest.fixture
def two_party():
    return load_manifest(EX / "two_party_approval" / "cleanroom.yml", DEV_VARS, env="dev", catalog="hls_fde_dev")


# Fixed zip entry time: writestr(name, ...) stamps the current time (2 s resolution), so two
# _jar() calls straddling a 2 s boundary hashed differently and P09 failed intermittently.
ZIP_TIME = (2026, 1, 1, 0, 0, 0)


def _jar(major: int = 61) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo("com/provider/Scorer.class", date_time=ZIP_TIME),
                   b"\xca\xfe\xba\xbe\x00\x00" + major.to_bytes(2, "big") + b"rest")
    return buf.getvalue()


@pytest.fixture
def jar_manifest():
    m = load_manifest(EX / "packaged_jar_provider" / "cleanroom.yml",
                      dict(room_name="example", partner_b_workspace_id=3456789012345678,
                           score_jar_sha256=hashlib.sha256(_jar()).hexdigest()), env="dev", catalog="hls_fde_dev")
    return dataclasses.replace(m, jobs=({"notebook": "score_cohort", "pin_etag": True,
                                         "copy_outputs_to": "hls_fde_dev.study_results"},
                                        {"notebook": "full_recalibration"}))


# --------------------------------------------------------------------------- fakes
class _Body:
    def __init__(self, data: bytes):
        self.contents = io.BytesIO(data)


class FakeFiles:
    def __init__(self, data: bytes):
        self.data = data

    def download(self, path):
        return _Body(self.data)


class FakeWaiter:
    def __init__(self, run):
        self.run_id = run.run_id
        self._run = run

    def result(self, timeout=None):
        return self._run


class FakeJobs:
    def __init__(self, result_state="SUCCESS"):
        self.submitted = []
        self.result_state = result_state

    def submit(self, **kw):
        self.submitted.append(kw)
        return FakeWaiter(jobs.Run(run_id=11, state=jobs.RunState(
            life_cycle_state=jobs.RunLifeCycleState.TERMINATED, result_state=jobs.RunResultState(self.result_state)),
            tasks=[jobs.RunTask(task_key="run_notebook", run_id=12)]))

    def get_run_output(self, run_id):
        assert run_id == 12
        return jobs.RunOutput(clean_rooms_notebook_output=jobs.CleanRoomsNotebookTaskCleanRoomsNotebookTaskOutput(
            clean_room_job_run_state=jobs.CleanRoomTaskRunState(
                life_cycle_state=jobs.CleanRoomTaskRunLifeCycleState.TERMINATED,
                result_state=jobs.CleanRoomTaskRunResultState(self.result_state)),
            output_schema_info=jobs.OutputSchemaInfo(catalog_name="example_output", schema_name="run_abc",
                                                     expiration_time=1767225600000)))


class FakeAssets:
    def __init__(self, etag="etag-current"):
        self.etag = etag
        self.calls = []

    def get(self, room, asset_type, name):
        self.calls.append((room, asset_type, name))
        # from_dict: some databricks-sdk versions make notebook_content a required constructor argument
        nb = cleanrooms.CleanRoomAssetNotebook.from_dict({"etag": self.etag})
        return cleanrooms.CleanRoomAsset(name=name, asset_type=asset_type, notebook=nb)


class FakeRooms:
    def __init__(self, status="CREATED", catalog="example_output", error=None):
        self.status, self.catalog, self.error = status, catalog, error

    def get(self, room):
        if self.error:
            raise self.error
        st = cleanrooms.CleanRoomOutputCatalogOutputCatalogStatus(self.status) if self.status else None
        return cleanrooms.CleanRoom(name=room, output_catalog=cleanrooms.CleanRoomOutputCatalog(catalog_name=self.catalog, status=st))


class FakeW:
    def __init__(self, **kw):
        self.jobs = kw.get("jobs") or FakeJobs()
        self.clean_room_assets = kw.get("assets") or FakeAssets()
        self.clean_rooms = kw.get("rooms") or FakeRooms()
        self.files = kw.get("files") or FakeFiles(_jar())


class FakeSql:
    def __init__(self, tables=("overlap_counts", "summary"), fail_on: dict | None = None):
        self.tables, self.fail_on, self.statements = tables, fail_on or {}, []

    def __call__(self, stmt):
        self.statements.append(stmt)
        for needle, exc in self.fail_on.items():
            if needle in stmt:
                raise exc
        if stmt.startswith("SHOW TABLES"):
            return [("run_abc", t, False) for t in self.tables]
        return []


def _ctx(w=None):
    return RunContext(target="dev", catalog="hls_fde_dev", room="example", run_id="20261209T101500Z-1a2b3c",
                      client_factory=lambda: w or FakeW())


# --------------------------------------------------------------------------- run-notebook
def test_submit_request_shape():
    t = build_submit_task("example", "overlap", "etag-1", {"min_cell_size": 11, "b": "x"})
    assert t.as_dict() == {"task_key": "run_notebook", "clean_rooms_notebook_task": {
        "clean_room_name": "example", "notebook_name": "overlap", "etag": "etag-1",
        "notebook_base_parameters": {"b": "x", "min_cell_size": "11"}}}
    bare = build_submit_task("example", "overlap").as_dict()["clean_rooms_notebook_task"]
    assert "etag" not in bare and "notebook_base_parameters" not in bare


def test_run_notebook_waits_and_reads_output():
    w = FakeW()
    r = run_notebook(w, "example", "overlap", "etag-1", {"min_cell_size": "11"})
    assert r.ok and r.run_id == 11 and r.task_run_id == 12
    assert (r.life_cycle_state, r.result_state) == ("TERMINATED", "SUCCESS")
    assert (r.output_catalog, r.output_schema_name, r.output_schema_expiration_time) == ("example_output", "run_abc", 1767225600000)
    task = w.jobs.submitted[0]["tasks"][0]
    assert task.clean_rooms_notebook_task.etag == "etag-1"


def test_run_notebook_no_wait_and_failed_run():
    w = FakeW()
    r = run_notebook(w, "example", "overlap", wait=False)
    assert r.run_id == 11 and r.result_state is None and r.ok
    bad = run_notebook(FakeW(jobs=FakeJobs("FAILED")), "example", "overlap")
    assert not bad.ok and bad.result_state == "FAILED"


def test_pin_etag_from_manifest(two_party):
    w = FakeW()
    r = run_notebook(w, "example", "overlap", manifest=two_party)
    assert r.etag == "etag-current"
    assert w.clean_room_assets.calls[0] == ("example", cleanrooms.CleanRoomAssetAssetType.NOTEBOOK_FILE, "overlap")
    assert w.jobs.submitted[0]["tasks"][0].clean_rooms_notebook_task.etag == "etag-current"
    with pytest.raises(RemoteError):
        run_notebook(FakeW(assets=FakeAssets(etag=None)), "example", "overlap", manifest=two_party)


def test_p09_recheck_passes_and_blocks_on_mismatch(jar_manifest):
    assert verify_notebook_jars(FakeW(), jar_manifest, "score_cohort") == []
    w = FakeW(files=FakeFiles(_jar() + b"tampered"))
    with pytest.raises(ManifestError) as e:
        run_notebook(w, "example", "score_cohort", "etag-1", manifest=jar_manifest)
    assert e.value.exit_code == ExitCode.VALIDATION and w.jobs.submitted == []
    old = FakeW(files=FakeFiles(_jar(major=52)))
    m = dataclasses.replace(jar_manifest, assets=tuple(
        dataclasses.replace(a, jar_udfs=tuple(dataclasses.replace(u, sha256=hashlib.sha256(_jar(52)).hexdigest())
                                               for u in a.jar_udfs)) for a in jar_manifest.assets))
    assert any("Java 17" in str(f) for f in verify_notebook_jars(old, m, "score_cohort"))


# --------------------------------------------------------------------------- copy-out
def test_copy_out_success_with_lineage():
    sql = FakeSql()
    r = copy_out(_ctx(), "example", "example_output", "run_abc", "hls_fde_dev.study_results", sql=sql, etag="etag-1")
    assert r.status == "copied" and r.exit_code == 0
    assert [t.target for t in r.tables] == ["hls_fde_dev.study_results.overlap_counts", "hls_fde_dev.study_results.summary"]
    assert sql.statements[0] == "SHOW TABLES IN `example_output`.`run_abc`"
    assert sql.statements[1] == ("CREATE OR REPLACE TABLE `hls_fde_dev`.`study_results`.`overlap_counts` "
                                 "DEEP CLONE `example_output`.`run_abc`.`overlap_counts`")
    props = sql.statements[3]
    assert "'cleanroomsdk.room' = 'example'" in props and "'cleanroomsdk.etag' = 'etag-1'" in props
    assert "'cleanroomsdk.run_id' = '20261209T101500Z-1a2b3c'" in props


def test_copy_out_falls_back_to_ctas_and_explicit_tables():
    sql = FakeSql(fail_on={"DEEP CLONE": RuntimeError("DEEP CLONE not supported for this table")})
    r = copy_out(_ctx(), "example", "example_output", "run_abc", "hls_fde_dev.study_results", ["summary"], sql=sql)
    assert r.status == "copied" and [t.method for t in r.tables] == ["ctas"]
    assert not any(s.startswith("SHOW TABLES") for s in sql.statements)


@pytest.mark.parametrize("rooms", [FakeRooms(status="NOT_CREATED", catalog=None), FakeRooms(status=None, catalog=None),
                                   FakeRooms(error=RuntimeError(QUOTA_TEXT))])
def test_copy_out_skips_on_missing_output_catalog(rooms):
    sql = FakeSql()
    r = copy_out(_ctx(FakeW(rooms=rooms)), "example", "example_output", "run_abc", "hls_fde_dev.study_results", sql=sql)
    assert r.status == "skipped" and r.reason.startswith("catalog quota") and r.exit_code == 0
    assert sql.statements == []


def test_copy_out_skips_on_empty_catalog_and_quota_text():
    r = copy_out(_ctx(), "example", "", "", "hls_fde_dev.study_results", sql=FakeSql(), check_room=False)
    assert r.status == "skipped" and r.exit_code == 0
    sql = FakeSql(fail_on={"SHOW TABLES": RuntimeError(QUOTA_TEXT)})
    r = copy_out(_ctx(), "example", "example_output", "run_abc", "hls_fde_dev.study_results", sql=sql)
    assert r.status == "skipped"
    assert is_quota_or_absent(RuntimeError("[NO_SUCH_CATALOG] Catalog 'x' was not found"))
    assert not is_quota_or_absent(RuntimeError("PERMISSION_DENIED: User does not have SELECT"))


@pytest.mark.parametrize("case", ["listing", "copy", "no_tables", "status", "room_read"])
def test_copy_out_other_errors_fail(case):
    w, sql = FakeW(), FakeSql()
    if case == "listing":
        sql = FakeSql(fail_on={"SHOW TABLES": RuntimeError("PERMISSION_DENIED: no USE SCHEMA")})
    elif case == "copy":
        sql = FakeSql(fail_on={"CREATE OR REPLACE": RuntimeError("PERMISSION_DENIED: no CREATE TABLE")})
    elif case == "no_tables":
        sql = FakeSql(tables=())
    elif case == "status":
        w = FakeW(rooms=FakeRooms(status="NOT_ELIGIBLE"))
    else:
        w = FakeW(rooms=FakeRooms(error=RuntimeError("INTERNAL_ERROR boom")))
    r = copy_out(_ctx(w), "example", "example_output", "run_abc", "hls_fde_dev.study_results", sql=sql)
    assert r.status == "failed" and r.exit_code == ExitCode.REMOTE


def test_copy_out_rejects_bad_names():
    for bad in ("study_results", "a.b.c", "a.`b`"):
        with pytest.raises(ManifestError):
            split_target(bad)
    with pytest.raises(ManifestError):
        copy_out(_ctx(), "example", "example_output", "run`x", "hls_fde_dev.study_results", sql=FakeSql())
    assert "\\'" in copy_statements("`a`", "`b`", "ctas", {"cleanroomsdk.room": "o'brien"})[2]


# --------------------------------------------------------------------------- session 10 (Build 1 wave 1-5) fixes
# Behaviour first proven only by the live integration runs 1464350058035 / 52598361315522 / 1036000276527012.

class FakeJobsNoOutputSchema(FakeJobs):
    """Run output without ``output_schema_info`` values (seen when a notebook writes nothing)."""

    def get_run_output(self, run_id):
        assert run_id == 12
        return jobs.RunOutput(clean_rooms_notebook_output=jobs.CleanRoomsNotebookTaskCleanRoomsNotebookTaskOutput(
            clean_room_job_run_state=jobs.CleanRoomTaskRunState(
                life_cycle_state=jobs.CleanRoomTaskRunLifeCycleState.TERMINATED,
                result_state=jobs.CleanRoomTaskRunResultState.SUCCESS),
            output_schema_info=jobs.OutputSchemaInfo()))


class FakeTaskRuns:
    def __init__(self, entries=()):
        self.entries, self.calls = list(entries), []

    def list(self, room, notebook_name=None):
        self.calls.append((room, notebook_name))
        return iter(self.entries)


def _task_run(task_run_id=None, job_run_id=None, start=0, notebook="", **kw):
    """A room task-run entry shaped like the live API (``notebook_name`` comes back empty)."""
    return cleanrooms.CleanRoomNotebookTaskRun(
        notebook_name=notebook, start_time=start,
        collaborator_job_run_info=cleanrooms.CollaboratorJobRunInfo(
            collaborator_task_run_id=task_run_id, collaborator_job_run_id=job_run_id, collaborator_alias="creator"),
        **kw)


def test_merge_params_caller_wins_and_stringifies():
    assert merge_params({"min_cell_size": 11, "a": "x"}, {"a": "y", "b": 2}) == {"min_cell_size": "11", "a": "y", "b": "2"}
    assert merge_params(None, None) == {} and merge_params({"k": 1}, None) == {"k": "1"}
    assert merge_params(None, {"k": 1}) == {"k": "1"}


def test_run_notebook_passes_manifest_job_parameters(two_party):
    # unbound :min_cell_size failed overlap as "Workload failed due to a user error" (run 1464350058035)
    w = FakeW()
    run_notebook(w, "example", "overlap", "etag-1", manifest=two_party)
    assert w.jobs.submitted[0]["tasks"][0].clean_rooms_notebook_task.notebook_base_parameters == {"min_cell_size": "11"}
    w2 = FakeW()
    run_notebook(w2, "example", "overlap", "etag-1", {"min_cell_size": "5"}, manifest=two_party)
    assert w2.jobs.submitted[0]["tasks"][0].clean_rooms_notebook_task.notebook_base_parameters == {"min_cell_size": "5"}
    w3 = FakeW()  # no manifest: only caller parameters
    run_notebook(w3, "example", "overlap", "etag-1")
    assert w3.jobs.submitted[0]["tasks"][0].clean_rooms_notebook_task.notebook_base_parameters is None


def test_find_task_run_matches_ids_then_latest():
    w = FakeW()
    w.clean_room_task_runs = FakeTaskRuns([
        _task_run(task_run_id=12, job_run_id=11, start=100, shared_output_schema_name="mine"),
        _task_run(task_run_id=99, job_run_id=98, start=500, shared_output_schema_name="newer"),
        _task_run(task_run_id=77, start=900, notebook="other_notebook")])
    assert find_task_run(w, "example", "overlap", task_run_id=12)["shared_output_schema_name"] == "mine"
    assert find_task_run(w, "example", "overlap", run_id=11)["shared_output_schema_name"] == "mine"
    # no id match: the most recent entry for this notebook; another notebook's entry is ignored
    assert find_task_run(w, "example", "overlap", task_run_id=1)["shared_output_schema_name"] == "newer"
    assert w.clean_room_task_runs.calls[0] == ("example", "overlap")
    w.clean_room_task_runs = FakeTaskRuns()
    assert find_task_run(w, "example", "overlap", task_run_id=12) == {}


def test_output_schema_falls_back_to_task_runs():
    w = FakeW(jobs=FakeJobsNoOutputSchema())
    w.clean_room_task_runs = FakeTaskRuns([_task_run(task_run_id=12, output_schema_name="output_schema_12",
                                                     output_schema_expiration_time=1799429042106)])
    r = run_notebook(w, "example", "overlap", "etag-1")
    assert (r.output_catalog, r.output_schema_name, r.output_schema_expiration_time) == (
        "example_output", "output_schema_12", 1799429042106)
    shared = FakeW(jobs=FakeJobsNoOutputSchema())
    shared.clean_room_task_runs = FakeTaskRuns([_task_run(task_run_id=12, shared_output_schema_name="shared_output_schema_12",
                                                          shared_output_schema_expiration_time=1799429448055)])
    r2 = run_notebook(shared, "example", "overlap", "etag-1")
    assert (r2.output_schema_name, r2.output_schema_expiration_time) == ("shared_output_schema_12", 1799429448055)
    none = FakeW(jobs=FakeJobsNoOutputSchema())
    none.clean_room_task_runs = FakeTaskRuns()
    r3 = run_notebook(none, "example", "overlap", "etag-1")
    assert r3.ok and r3.output_schema_name is None


def test_output_schema_from_run_output_skips_task_runs():
    w = FakeW()
    w.clean_room_task_runs = FakeTaskRuns([_task_run(task_run_id=12, output_schema_name="should_not_be_used")])
    r = run_notebook(w, "example", "overlap", "etag-1")
    assert r.output_schema_name == "run_abc" and w.clean_room_task_runs.calls == []


class OnceSql(FakeSql):
    """Raises ``exc`` the first time a statement contains ``needle``, then behaves normally."""

    def __init__(self, needle, exc, **kw):
        super().__init__(**kw)
        self.needle, self.exc, self.raised = needle, exc, False

    def __call__(self, stmt):
        if not self.raised and self.needle in stmt:
            self.statements.append(stmt)
            self.raised = True
            raise self.exc
        return super().__call__(stmt)


MISSING_TARGET = RuntimeError("[SCHEMA_NOT_FOUND] The schema `hls_fde_dev`.`study_results` cannot be found.")


def test_copy_out_creates_missing_target_schema_and_retries():
    # run 52598361315522: step 6 failed with SCHEMA_NOT_FOUND hls_fde_dev.study_results
    sql = OnceSql("DEEP CLONE", MISSING_TARGET, tables=("overlap_counts",))
    r = copy_out(_ctx(), "example", "example_output", "run_abc", "hls_fde_dev.study_results", sql=sql)
    assert r.status == "copied" and [t.method for t in r.tables] == ["deep_clone"]
    assert sql.statements.count("CREATE SCHEMA IF NOT EXISTS `hls_fde_dev`.`study_results`") == 1
    i = sql.statements.index("CREATE SCHEMA IF NOT EXISTS `hls_fde_dev`.`study_results`")
    assert "DEEP CLONE" in sql.statements[i - 1] and "DEEP CLONE" in sql.statements[i + 1]


def test_copy_out_schema_retry_limits():
    # a missing schema that is not the copy target is not created: CTAS fallback, then failure
    other = RuntimeError("[SCHEMA_NOT_FOUND] The schema `hls_fde_dev`.`elsewhere` cannot be found.")
    sql = FakeSql(tables=("overlap_counts",), fail_on={"CREATE OR REPLACE": other})
    r = copy_out(_ctx(), "example", "example_output", "run_abc", "hls_fde_dev.study_results", sql=sql)
    assert r.status == "failed" and not any(s.startswith("CREATE SCHEMA") for s in sql.statements)
    # the schema is created at most once: a still-missing target fails instead of looping
    sql = FakeSql(tables=("overlap_counts",), fail_on={"CREATE OR REPLACE": MISSING_TARGET})
    r = copy_out(_ctx(), "example", "example_output", "run_abc", "hls_fde_dev.study_results", sql=sql)
    assert r.status == "failed" and sum(s.startswith("CREATE SCHEMA") for s in sql.statements) == 1
    # CREATE SCHEMA itself denied: reported as the copy failure
    sql = FakeSql(tables=("overlap_counts",), fail_on={"CREATE OR REPLACE": MISSING_TARGET,
                                                       "CREATE SCHEMA": RuntimeError("PERMISSION_DENIED: CREATE SCHEMA")})
    r = copy_out(_ctx(), "example", "example_output", "run_abc", "hls_fde_dev.study_results", sql=sql)
    assert r.status == "failed" and r.reason.startswith("creating target schema") and r.exit_code == ExitCode.REMOTE


# --------------------------------------------------------------------------- CLI contract
def _parser():
    p = argparse.ArgumentParser(prog="cleanroomsdk")
    runs_cli.register(p.add_subparsers(dest="command", required=True))
    return p


def test_register_adds_commands_and_args():
    p = _parser()
    a = p.parse_args(["copy-out", "--room", "r", "--from-catalog", "c", "--from-schema", "s", "--to", "x.y",
                      "--tables", "a,b", "--tables", "c"])
    assert a.func is runs_cli.cmd_copy_out and runs_cli._tables(a.tables) == ["a", "b", "c"]
    b = p.parse_args(["run-notebook", "--room", "r", "--notebook", "n", "--etag", "e", "--param", "k=v",
                      "--wait-minutes", "0"])
    assert b.func is runs_cli.cmd_run_notebook and b.wait_minutes == 0 and b.param == ["k=v"]


def test_cli_copy_out_quota_skip_exits_zero(capsys):
    a = _parser().parse_args(["copy-out", "--room", "example", "--from-catalog", "", "--from-schema", "",
                              "--to", "hls_fde_dev.study_results", "--json"])
    rc = runs_cli.cmd_copy_out(a, client_factory=lambda: FakeW(rooms=FakeRooms(status="NOT_CREATED", catalog=None)),
                               sql=FakeSql())
    assert rc == 0 and '"status": "skipped"' in capsys.readouterr().out
    bad = _parser().parse_args(["copy-out", "--room", "example", "--to", "nodot"])
    assert runs_cli.cmd_copy_out(bad, client_factory=FakeW, sql=FakeSql()) == ExitCode.VALIDATION


def test_cli_run_notebook(capsys):
    a = _parser().parse_args(["run-notebook", "--room", "example", "--notebook", "overlap", "--etag", "e"])
    assert runs_cli.cmd_run_notebook(a, client_factory=FakeW) == 0
    f = _parser().parse_args(["run-notebook", "--room", "example", "--notebook", "overlap"])
    assert runs_cli.cmd_run_notebook(f, client_factory=lambda: FakeW(jobs=FakeJobs("FAILED"))) == ExitCode.REMOTE
    v = _parser().parse_args(["run-notebook", "--room", "example", "--notebook", "overlap", "--verify-jars-only"])
    assert runs_cli.cmd_run_notebook(v, client_factory=FakeW) == ExitCode.VALIDATION


# --------------------------------------------------------------------------- room_ops render
def test_room_ops_render_matches_committed_example(two_party):
    text = render_room_ops_yaml(two_party, catalog="hls_fde_dev", example="examples/two_party_approval/cleanroom.yml")
    assert text == RENDERED.read_text(), "re-render bundles/room_ops/resources/two_party_approval.jobs.yml"


def test_room_ops_render_structure(two_party):
    r = render_room_ops(two_party, catalog="hls_fde_dev")
    job = r.resources["resources"]["jobs"]["cr_run_overlap"]
    assert [t["task_key"] for t in job["tasks"]] == ["run_overlap", "copy_out"]
    assert job["tasks"][0]["clean_rooms_notebook_task"]["etag"] == "${var.overlap_etag}"
    params = job["tasks"][1]["python_wheel_task"]["parameters"]
    assert params[params.index("--to") + 1] == "${var.catalog}.study_results"
    assert "{{tasks.run_overlap.output.schema_name}}" in params
    assert r.etag_variables == ["overlap_etag"] and r.skipped == []
    unpinned = dataclasses.replace(two_party, jobs=({"notebook": "overlap", "pin_etag": False},))
    u = render_room_ops(unpinned).resources
    assert "variables" not in u and [t["task_key"] for t in u["resources"]["jobs"]["cr_run_overlap"]["tasks"]] == ["run_overlap"]
    assert "etag" not in u["resources"]["jobs"]["cr_run_overlap"]["tasks"][0]["clean_rooms_notebook_task"]


def test_room_ops_render_jar_udf_and_jar_analysis(jar_manifest):
    r = render_room_ops(jar_manifest, catalog="hls_fde_dev")
    tasks = r.resources["resources"]["jobs"]["cr_run_score_cohort"]["tasks"]
    assert [t["task_key"] for t in tasks] == ["verify_jars_score_cohort", "run_score_cohort", "copy_out"]
    assert "--verify-jars-only" in tasks[0]["python_wheel_task"]["parameters"]
    assert tasks[1]["depends_on"] == [{"task_key": "verify_jars_score_cohort"}]
    assert "cr_run_full_recalibration" not in r.resources["resources"]["jobs"]
    assert any("JAR analysis" in s for s in r.skipped)
