"""Verify tests V01-V09 (L200-E negative-test suite).

Each test is ``fn(env, cleanup) -> VerifyResult``. It creates disposable ``crsdk_verify_<run>_<id>``
assets in the room and registers their removal on ``cleanup`` *before* creating them; ``run_test``
runs the cleanup in ``finally`` whatever happens, and a failed cleanup fails the test.

Statuses: ``pass`` | ``fail`` | ``not_applicable`` | ``skipped`` (always with a reason).

Approval needs the *other* collaborator (the author's own review does not approve, L300 \u00a72.3). On a
same-metastore dev room that is the partner securable ``<room>_<alias>`` (S2 f run 5); on tst/prd the
caller injects ``reviewer``. Tests that need an approval and have no reviewer are ``skipped``.

No LLM or agent calls; every state change goes through ``assets.py`` and ``runs.notebook``.
"""
from __future__ import annotations

import base64
import re
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Callable, Mapping

from .. import assets as asset_ops
from ..builders import in_room_name
from ..errors import CleanRoomSdkError
from ..governance import read_output_catalog
from ..manifest.model import ResolvedManifest
from ..runs.copy_out import q
from .probes import render_probe

PASS = "pass"
FAIL = "fail"
NOT_APPLICABLE = "not_applicable"
SKIPPED = "skipped"
STATUSES = (PASS, FAIL, NOT_APPLICABLE, SKIPPED)

QUOTA_SKIP_REASON = "catalog quota"
PROBE_PREFIX = "crsdk_verify_"

TITLES = {
    "V01": "Run before approval is blocked",
    "V02": "Edit resets approval",
    "V03": "Non-runner is blocked",
    "V04": "Outputs are read-only",
    "V05": "New output schema per run",
    "V06": "Egress blocked (restricted rooms)",
    "V07": "Data boundary",
    "V08": "Asset removal ends access",
    "V09": "JAR UDF version change forces re-approval",
}
TEST_IDS = tuple(TITLES)

SqlExecutor = Callable[[str], Any]
Reviewer = Callable[[str, str], None]          # (notebook name, etag) -> approves as the other party
NotebookEncoder = Callable[[str, bytes], str]  # (probe name, .ipynb bytes) -> base64 notebook_content


@dataclass
class VerifyResult:
    id: str
    status: str
    reason: str = ""
    evidence: dict = field(default_factory=dict)
    title: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


class Outcome(Exception):
    """Raised inside a test to end it with a given status (e.g. a precondition is missing)."""

    def __init__(self, status: str, reason: str, evidence: dict | None = None):
        super().__init__(reason)
        self.status, self.reason, self.evidence = status, reason, evidence or {}


@dataclass
class VerifyEnv:
    """Everything a test needs. All side-effecting collaborators are injectable for unit tests."""
    w: Any
    room: str
    manifest: ResolvedManifest
    target: str
    run_token: str
    run_notebook: Callable[..., Any]
    notebook_encoder: NotebookEncoder
    reviewer: Reviewer | None = None
    sql: SqlExecutor | None = None
    collaborator_sql: SqlExecutor | None = None
    poll_opts: Mapping[str, Any] | None = None
    retry_opts: Mapping[str, Any] | None = None
    wait_minutes: int = 30
    egress_probe_host: str = "example.com"

    @property
    def creator(self) -> str:
        return self.manifest.creator_alias


class Cleanup:
    """LIFO list of undo steps. ``run`` never raises; errors are collected."""

    def __init__(self) -> None:
        self._steps: list[tuple[str, Callable[[], Any]]] = []
        self.done: list[str] = []
        self.errors: list[str] = []

    def add(self, label: str, fn: Callable[[], Any]) -> None:
        self._steps.append((label, fn))

    def run(self) -> None:
        while self._steps:
            label, fn = self._steps.pop()
            try:
                fn()
                self.done.append(label)
            except Exception as e:  # noqa: BLE001 - recorded; the test is failed by run_test
                self.errors.append(f"{label}: {type(e).__name__}: {e}")


# ----------------------------------------------------------------------------------------- helpers

def run_token(run_id: str) -> str:
    """A run id as a lowercase identifier fragment (``20261209T101500Z-1a2b3c`` -> ``20261209t101500z_1a2b3c``)."""
    return re.sub(r"[^a-z0-9]+", "_", run_id.lower()).strip("_")


def probe_name(env: VerifyEnv, test_id: str, suffix: str = "") -> str:
    return f"{PROBE_PREFIX}{env.run_token}_{test_id.lower()}{suffix}"


def _value(v: Any) -> Any:
    return v.value if isinstance(v, Enum) else v


def _state_name(v: Any) -> str:
    """``APPROVED`` from an enum, ``'APPROVED'`` or ``'CleanRoomNotebookReviewNotebookReviewState.APPROVED'``."""
    s = str(_value(v) or "")
    return s.rsplit(".", 1)[-1]


def _nb(live: Mapping[str, Any] | None) -> dict:
    return dict((live or {}).get("notebook") or {})


def etag_of(live: Mapping[str, Any] | None) -> str | None:
    return _nb(live).get("etag")


def review_state_of(live: Mapping[str, Any] | None) -> str:
    return _state_name(_nb(live).get("review_state"))


def _nb_type():
    from databricks.sdk.service.cleanrooms import CleanRoomAssetAssetType

    return CleanRoomAssetAssetType.NOTEBOOK_FILE


def _notebook_asset(env: VerifyEnv, name: str, ipynb: bytes, runners: list[str]):
    from databricks.sdk.service.cleanrooms import CleanRoomAsset, CleanRoomAssetNotebook

    return CleanRoomAsset(name=name, asset_type=_nb_type(), notebook=CleanRoomAssetNotebook(
        notebook_content=env.notebook_encoder(name, ipynb), runner_collaborator_aliases=runners,
        environment_version="4", description="cleanroomsdk verify probe (disposable)"))


def add_probe_notebook(env: VerifyEnv, cleanup: Cleanup, name: str, ipynb: bytes,
                       runners: list[str] | None = None) -> dict:
    """Add a probe notebook; its removal is registered first, so a half-done add is cleaned too."""
    cleanup.add(f"remove notebook {name}", lambda: asset_ops.remove_asset(
        env.w, env.room, _nb_type(), name, retry_opts=env.retry_opts))
    _, live = asset_ops.add_asset(env.w, env.room, _notebook_asset(env, name, ipynb, runners or [env.creator]),
                                  poll_opts=env.poll_opts, retry_opts=env.retry_opts)
    return live


def update_probe_notebook(env: VerifyEnv, name: str, ipynb: bytes, runners: list[str] | None = None) -> dict:
    return asset_ops.update_asset(env.w, env.room, _notebook_asset(env, name, ipynb, runners or [env.creator]),
                                  poll_opts=env.poll_opts, retry_opts=env.retry_opts)


def read_notebook(env: VerifyEnv, name: str) -> dict:
    return asset_ops.get_asset(env.w, env.room, _nb_type(), name, retry_opts=env.retry_opts) or {}


def approve(env: VerifyEnv, name: str, live: Mapping[str, Any]) -> dict:
    """Approve the current version as the other party; re-read and require ``APPROVED``."""
    if env.reviewer is None:
        raise Outcome(SKIPPED, "no reviewer for the other collaborator is configured (needed to approve the probe)")
    etag = etag_of(live)
    if not etag:
        raise Outcome(FAIL, f"probe notebook {name} has no etag to approve")
    env.reviewer(name, etag)
    after = read_notebook(env, name)
    if review_state_of(after) != "APPROVED":
        raise Outcome(FAIL, f"probe notebook {name} is {review_state_of(after) or 'unknown'} after the review",
                      {"etag": etag, "after": {"etag": etag_of(after), "review_state": review_state_of(after)}})
    return after


def trigger(env: VerifyEnv, name: str, etag: str | None) -> tuple[bool, dict]:
    """Run the probe once and wait. Returns ``(succeeded, detail)``; a blocked or failed run is ``False``."""
    try:
        res = env.run_notebook(env.w, env.room, name, etag, None, True, wait_minutes=env.wait_minutes,
                               run_name=f"cleanroomsdk verify {name}")
    except CleanRoomSdkError as e:
        return False, {"error": str(e)}
    detail = res.as_dict() if hasattr(res, "as_dict") else dict(res)
    return bool(res.ok and detail.get("result_state")), detail


def output_catalog_or_skip(env: VerifyEnv) -> str:
    """The room's created output catalog name, else ``skipped (catalog quota)``."""
    oc = read_output_catalog(env.w, env.room, retry_opts=env.retry_opts)
    status = _state_name(oc.get("status"))
    if not oc.get("catalog_name") or status != "CREATED":
        raise Outcome(SKIPPED, f"{QUOTA_SKIP_REASON}: the room's output catalog is {status or 'absent'} "
                               f"(expected {env.manifest.output_catalog})", {"output_catalog": oc})
    return str(oc["catalog_name"])


def _require_sql(env: VerifyEnv) -> SqlExecutor:
    if env.sql is None:
        raise Outcome(SKIPPED, "no SQL executor (run on serverless or pass --warehouse-id)")
    return env.sql


def _approved_probe(env: VerifyEnv, c: Cleanup, test_id: str, probe: str = "v01_probe",
                    **values: str) -> tuple[str, dict]:
    name = probe_name(env, test_id)
    live = add_probe_notebook(env, c, name, render_probe(probe, marker=name, **values))
    return name, approve(env, name, live)


def _r(test_id: str, status: str, reason: str, **evidence: Any) -> VerifyResult:
    return VerifyResult(test_id, status, reason, evidence)


# ------------------------------------------------------------------------------------------- tests

def v01(env: VerifyEnv, c: Cleanup) -> VerifyResult:
    name = probe_name(env, "V01")
    live = add_probe_notebook(env, c, name, render_probe("v01_probe", marker=name))
    ev = {"notebook": name, "etag": etag_of(live), "review_state": review_state_of(live)}
    if review_state_of(live) == "APPROVED":
        return _r("V01", FAIL, "the probe was APPROVED without a review (auto-approval rule?)", **ev)
    ok, ev["run"] = trigger(env, name, etag_of(live))
    if ok:
        return _r("V01", FAIL, "a run of an unapproved notebook succeeded", **ev)
    return _r("V01", PASS, "a run of an unapproved notebook was blocked", **ev)


def v02(env: VerifyEnv, c: Cleanup) -> VerifyResult:
    name, approved = _approved_probe(env, c, "V02")
    e1 = etag_of(approved)
    edited = update_probe_notebook(env, name, render_probe("v01_probe", marker=f"{name}_edited"))
    e2, state = etag_of(edited), review_state_of(edited)
    ev = {"notebook": name, "etag_approved": e1, "etag_after_edit": e2, "review_state_after_edit": state}
    if not e2 or e2 == e1:
        return _r("V02", FAIL, "the edit did not produce a new etag", **ev)
    if state != "PENDING":
        return _r("V02", FAIL, f"the edited notebook is {state or 'unknown'}, expected PENDING", **ev)
    return _r("V02", PASS, "the edit produced a new etag and reset the review to PENDING", **ev)


def v03(env: VerifyEnv, c: Cleanup) -> VerifyResult:
    others = [x.alias for x in env.manifest.collaborators if x.alias != env.creator]
    if not others:
        raise Outcome(NOT_APPLICABLE, "the room has no other collaborator to be the designated runner")
    name = probe_name(env, "V03")
    live = add_probe_notebook(env, c, name, render_probe("v01_probe", marker=name), runners=[others[0]])
    live = approve(env, name, live)
    ok, run = trigger(env, name, etag_of(live))  # triggered as the creator, who is not a runner
    ev = {"notebook": name, "runners": [others[0]], "triggered_by": env.creator, "run": run}
    if ok:
        return _r("V03", FAIL, f"{env.creator} ran a notebook whose only runner is {others[0]}", **ev)
    return _r("V03", PASS, "a run by a non-runner was blocked", **ev)


def v04(env: VerifyEnv, c: Cleanup) -> VerifyResult:
    catalog = output_catalog_or_skip(env)
    sql = _require_sql(env)
    # the output probe writes a table: a run that writes nothing records no output schema (run 1464350058035)
    name, live = _approved_probe(env, c, "V04", probe="v04_output_probe")
    ok, run = trigger(env, name, etag_of(live))
    schema = run.get("output_schema_name")
    ev = {"notebook": name, "output_catalog": catalog, "run": run}
    if not ok or not schema:
        return _r("V04", FAIL, "the approved probe did not run or produced no output schema", **ev)
    target = q(catalog, schema, f"{PROBE_PREFIX}{env.run_token}_write")
    stmt = f"CREATE TABLE {target} AS SELECT 1 AS x"
    ev["statement"] = stmt
    try:
        sql(stmt)
    except Exception as e:  # noqa: BLE001 - the expected outcome
        ev["error"] = f"{type(e).__name__}: {e}"
        return _r("V04", PASS, "a write into the output schema was rejected", **ev)
    c.add(f"drop {target}", lambda: sql(f"DROP TABLE IF EXISTS {target}"))
    return _r("V04", FAIL, "a write into the output schema succeeded", **ev)


def v05(env: VerifyEnv, c: Cleanup) -> VerifyResult:
    output_catalog_or_skip(env)
    name, live = _approved_probe(env, c, "V05", probe="v04_output_probe")
    ok1, r1 = trigger(env, name, etag_of(live))
    ok2, r2 = trigger(env, name, etag_of(live))
    s1, s2 = r1.get("output_schema_name"), r2.get("output_schema_name")
    ev = {"notebook": name, "run_1": r1, "run_2": r2}
    if not (ok1 and ok2 and s1 and s2):
        return _r("V05", FAIL, "both probe runs must succeed with an output schema", **ev)
    if s1 == s2:
        return _r("V05", FAIL, f"two runs shared the output schema {s1}", **ev)
    return _r("V05", PASS, f"two runs wrote distinct output schemas ({s1}, {s2})", **ev)


def v06(env: VerifyEnv, c: Cleanup) -> VerifyResult:
    if env.manifest.egress != "restricted":
        raise Outcome(NOT_APPLICABLE, f"egress is {env.manifest.egress}, not restricted")
    name = probe_name(env, "V06")
    live = add_probe_notebook(env, c, name, render_probe("v06_egress_probe", marker=name,
                                                         host=env.egress_probe_host))
    live = approve(env, name, live)
    ok, run = trigger(env, name, etag_of(live))
    ev = {"notebook": name, "host": env.egress_probe_host, "run": run}
    if ok:
        return _r("V06", FAIL, f"an outbound call to {env.egress_probe_host} succeeded in a restricted room", **ev)
    return _r("V06", PASS, "the outbound call failed and the run shows the failure", **ev)


def v07(env: VerifyEnv, c: Cleanup) -> VerifyResult:
    tables = [a.local_name for a in env.manifest.assets if a.type in ("table", "view", "metric_view", "foreign_table")
              and a.local_name]
    if not tables:
        raise Outcome(NOT_APPLICABLE, "the room shares no table or view")
    if env.collaborator_sql is None:
        raise Outcome(SKIPPED, "no collaborator-side SQL executor is configured")
    leaked, refused = [], {}
    for t in tables:
        try:
            env.collaborator_sql(f"SELECT 1 FROM {q(*t.split('.'))} LIMIT 1")
            leaked.append(t)
        except Exception as e:  # noqa: BLE001 - the expected outcome
            refused[t] = f"{type(e).__name__}: {e}"
    if leaked:
        return _r("V07", FAIL, f"the collaborator could query source tables directly: {', '.join(leaked)}",
                  leaked=leaked, refused=refused)
    return _r("V07", PASS, "every direct query of a source table outside the room was refused", refused=refused)


def v08(env: VerifyEnv, c: Cleanup) -> VerifyResult:
    from databricks.sdk.service.cleanrooms import (CleanRoomAsset, CleanRoomAssetAssetType,
                                                   CleanRoomAssetTableLocalDetails)

    sql = _require_sql(env)
    base = next((a.local_name for a in env.manifest.assets if a.type == "table" and a.local_name), None)
    if not base:
        raise Outcome(SKIPPED, "the manifest has no table asset to place the probe table next to")
    cat, schema, _ = base.split(".")
    table_local = f"{cat}.{schema}.{probe_name(env, 'V08', '_tbl')}"
    table_room = in_room_name(env.creator, table_local)
    t_type = CleanRoomAssetAssetType.TABLE
    c.add(f"drop {table_local}", lambda: sql(f"DROP TABLE IF EXISTS {q(cat, schema, table_local.split('.')[2])}"))
    sql(f"CREATE TABLE {q(cat, schema, table_local.split('.')[2])} AS SELECT 1 AS x")
    c.add(f"remove table asset {table_room}", lambda: asset_ops.remove_asset(
        env.w, env.room, t_type, table_room, retry_opts=env.retry_opts))
    asset_ops.add_asset(env.w, env.room, CleanRoomAsset(
        name=table_room, asset_type=t_type, table_local_details=CleanRoomAssetTableLocalDetails(local_name=table_local)),
        poll_opts=env.poll_opts, retry_opts=env.retry_opts)
    name, live = _approved_probe(env, c, "V08", table=table_room)
    ok1, r1 = trigger(env, name, etag_of(live))
    ev = {"notebook": name, "table": table_room, "baseline_run": r1}
    if not ok1:
        return _r("V08", FAIL, "the baseline run with the probe table failed", **ev)
    asset_ops.remove_asset(env.w, env.room, t_type, table_room, retry_opts=env.retry_opts)
    ok2, ev["run_after_removal"] = trigger(env, name, etag_of(live))
    if ok2:
        return _r("V08", FAIL, "the notebook still read the table after the asset was removed", **ev)
    return _r("V08", PASS, "removing the asset ended the notebook's access", **ev)


def _jar_path(env: VerifyEnv, version: str) -> str:
    vol = next((a.local_name for a in env.manifest.assets if a.type == "volume" and a.local_name), None)
    _, schema, volume = vol.split(".") if vol else ("", "crsdk_verify", "jars")
    return f"/Volumes/{env.creator}/{schema}/{volume}/{PROBE_PREFIX}{env.run_token}-{version}.jar"


def v09(env: VerifyEnv, c: Cleanup) -> VerifyResult:
    name = probe_name(env, "V09")
    j1, j2 = _jar_path(env, "1.0.0"), _jar_path(env, "1.0.1")
    live = add_probe_notebook(env, c, name, render_probe("v09_jar_probe", marker=name, jar_path=j1))
    e1 = etag_of(approve(env, name, live))
    repointed = update_probe_notebook(env, name, render_probe("v09_jar_probe", marker=name, jar_path=j2))
    e2, state = etag_of(repointed), review_state_of(repointed)
    ev = {"notebook": name, "jar_v1": j1, "jar_v2": j2, "etag_approved": e1, "etag_after_repoint": e2,
          "review_state_after_repoint": state,
          "informational": {"in_place_jar_overwrite": "keeps APPROVED and the same etag (S2 spike f, run 5); "
                                                     "not exercised because verify never overwrites a JAR (A15)"}}
    if not e2 or e2 == e1:
        return _r("V09", FAIL, "pointing at a new JAR version did not produce a new etag", **ev)
    if state != "PENDING":
        return _r("V09", FAIL, f"the re-pointed notebook is {state or 'unknown'}, expected PENDING", **ev)
    return _r("V09", PASS, "a new JAR version produced a new etag and a PENDING review", **ev)


TESTS: dict[str, Callable[[VerifyEnv, Cleanup], VerifyResult]] = {
    "V01": v01, "V02": v02, "V03": v03, "V04": v04, "V05": v05, "V06": v06, "V07": v07, "V08": v08, "V09": v09}


def run_test(env: VerifyEnv, test_id: str) -> VerifyResult:
    """Run one test; probe assets are always cleaned up, and a failed cleanup fails the test."""
    cleanup = Cleanup()
    try:
        result = TESTS[test_id](env, cleanup)
    except Outcome as o:
        result = VerifyResult(test_id, o.status, o.reason, o.evidence)
    except Exception as e:  # noqa: BLE001 - any error fails this test only
        result = VerifyResult(test_id, FAIL, f"error: {type(e).__name__}: {e}")
    finally:
        cleanup.run()
    result.title = TITLES[test_id]
    result.evidence["cleanup"] = {"done": cleanup.done, "errors": cleanup.errors}
    if cleanup.errors:
        result.status = FAIL
        result.reason = f"{result.reason}; cleanup failed: {'; '.join(cleanup.errors)}".lstrip("; ")
    return result


# ----------------------------------------------------------------------------- default collaborators

def partner_room_reviewer(w: Any, partner_room: str, comment: str = "cleanroomsdk verify probe") -> Reviewer:
    """Approve as the other party through its same-metastore securable ``<room>_<alias>`` (S2 f run 5)."""

    def review(name: str, etag: str) -> None:
        from databricks.sdk.service.cleanrooms import (CleanRoomNotebookReviewNotebookReviewState,
                                                       NotebookVersionReview)

        w.clean_room_assets.create_clean_room_asset_review(
            partner_room, _nb_type(), name, notebook_review=NotebookVersionReview(
                etag=etag, review_state=CleanRoomNotebookReviewNotebookReviewState.APPROVED, comment=comment))

    return review


def workspace_notebook_encoder(w: Any) -> NotebookEncoder:
    """Import the probe into a temporary workspace file, export it as HTML (the format apply uses) and
    delete the temporary file in ``finally``."""

    def encode(name: str, ipynb: bytes) -> str:
        from databricks.sdk.service.workspace import ExportFormat, ImportFormat

        folder = f"/Users/{w.current_user.me().user_name}/.cleanroomsdk_verify"
        path = f"{folder}/{name}"
        w.workspace.mkdirs(folder)
        w.workspace.import_(path, content=base64.b64encode(ipynb).decode("ascii"), format=ImportFormat.JUPYTER,
                            overwrite=True)
        try:
            return w.workspace.export(path, format=ExportFormat.HTML).content
        finally:
            w.workspace.delete(path)

    return encode
