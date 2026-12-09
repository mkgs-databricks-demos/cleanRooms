"""run-notebook: submit a ``clean_rooms_notebook_task`` with a pinned etag and wait (L300 §5, §5.1).

- The etag pins the exact approved notebook version. When the manifest job has ``pin_etag: true`` and
  no etag is given, the current etag is read from the room (``clean_room_assets.get``) and pinned.
- Spike f (S2 run 5): overwriting a JAR in place does not reset approval, so a notebook that uses
  ``jar_udfs`` gets session 03's P09 check (exists, sha256, Java 17+) right before every submit; any
  P09 error stops the run (exit 10) before anything is submitted.
- The result carries the task run state, the run's output schema and its expiry (30 days), and the
  etag that ran, so ``copy-out`` and ``evidence`` can tie outputs to a code version.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import timedelta
from typing import Any, Mapping

from databricks.sdk.service.jobs import CleanRoomsNotebookTask, SubmitTask

from ..builders import notebook_name
from ..errors import CleanRoomSdkError, ManifestError, RemoteError
from ..manifest.model import Asset, ResolvedManifest
from ..manifest.preflight import check_jar, jar_volume_path
from ..manifest.rules import has_blocking

TASK_KEY = "run_notebook"
_SUCCESS = {"SUCCESS", "SUCCESS_WITH_FAILURES"}


@dataclass
class NotebookRunResult:
    room: str
    notebook: str
    etag: str | None
    run_id: int | None = None
    task_run_id: int | None = None
    life_cycle_state: str | None = None
    result_state: str | None = None
    state_message: str | None = None
    output_catalog: str | None = None
    output_schema_name: str | None = None
    output_schema_expiration_time: int | None = None
    jar_checks: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when the run succeeded, or was submitted without waiting."""
        return self.result_state is None or self.result_state in _SUCCESS

    def as_dict(self) -> dict:
        return asdict(self)


def _val(x: Any) -> Any:
    """Enum -> its value; anything else unchanged."""
    return getattr(x, "value", x)


def build_submit_task(room: str, notebook: str, etag: str | None = None,
                      params: Mapping[str, str] | None = None) -> SubmitTask:
    """The one-task ``jobs.submit`` request body (pure)."""
    return SubmitTask(task_key=TASK_KEY, clean_rooms_notebook_task=CleanRoomsNotebookTask(
        clean_room_name=room, notebook_name=notebook, etag=etag or None,
        notebook_base_parameters={str(k): str(v) for k, v in sorted((params or {}).items())} or None))


def find_notebook_asset(m: ResolvedManifest, notebook: str) -> Asset | None:
    for a in m.assets:
        if a.type == "notebook" and a.path and notebook_name(a.path) == notebook:
            return a
    return None


def find_job(m: ResolvedManifest, notebook: str) -> dict | None:
    return next((j for j in m.jobs if j.get("notebook") == notebook), None)


def verify_notebook_jars(w: Any, m: ResolvedManifest, notebook: str) -> list:
    """P09 for every ``jar_udfs`` entry of one notebook (empty when it has none)."""
    a = find_notebook_asset(m, notebook)
    out: list = []
    if a is None:
        return out
    for j, u in enumerate(a.jar_udfs):
        if not u.volume:
            continue  # A14 reports a JAR outside a listed volume at validate time
        out.extend(check_jar(w, jar_volume_path(u.volume, u.jar), u.sha256, where=f"{notebook}.jar_udfs[{j}]"))
    return out


def current_etag(w: Any, room: str, notebook: str) -> str | None:
    from databricks.sdk.service.cleanrooms import CleanRoomAssetAssetType

    asset = w.clean_room_assets.get(room, CleanRoomAssetAssetType.NOTEBOOK_FILE, notebook)
    nb = getattr(asset, "notebook", None)
    return getattr(nb, "etag", None)


def run_notebook(w: Any, room: str, notebook: str, etag: str | None = None,
                 params: Mapping[str, str] | None = None, wait: bool = True, *,
                 wait_minutes: int = 120, manifest: ResolvedManifest | None = None,
                 run_name: str | None = None) -> NotebookRunResult:
    """Submit one clean room notebook run. ``wait=False`` returns right after submit.

    With a manifest: P09 re-check for ``jar_udfs`` notebooks (raises ``ManifestError``, exit 10) and
    etag pinning when the job has ``pin_etag`` (default true) and no ``etag`` was passed.
    SDK errors become ``RemoteError`` (exit 40).
    """
    jar_checks: list[str] = []
    if manifest is not None:
        findings = verify_notebook_jars(w, manifest, notebook)
        jar_checks = [str(f) for f in findings]
        if has_blocking(findings):
            raise ManifestError(f"P09 failed for notebook '{notebook}'; run not submitted", findings)
        job = find_job(manifest, notebook) or {}
        if not etag and job.get("pin_etag", True):
            try:
                etag = current_etag(w, room, notebook)
            except Exception as e:  # noqa: BLE001 - mapped to exit 40
                raise RemoteError(f"could not read the etag of notebook '{notebook}' in '{room}': {e}") from e
            if not etag:
                raise RemoteError(f"notebook '{notebook}' in '{room}' has no etag to pin")
    result = NotebookRunResult(room=room, notebook=notebook, etag=etag, jar_checks=jar_checks)
    task = build_submit_task(room, notebook, etag, params)
    try:
        waiter = w.jobs.submit(run_name=run_name or f"cleanroomsdk {room} {notebook}", tasks=[task])
        result.run_id = getattr(waiter, "run_id", None) or getattr(getattr(waiter, "response", None), "run_id", None)
        if not wait:
            return result
        run = waiter.result(timeout=timedelta(minutes=wait_minutes))
    except CleanRoomSdkError:
        raise
    except Exception as e:  # noqa: BLE001 - submit / wait failures (including a failed run) are remote
        raise RemoteError(f"run of notebook '{notebook}' in '{room}' failed: {e}"
                          f"{_task_error(w, result.run_id)}") from e
    _fill_from_run(w, run, result)
    return result


def _task_error(w: Any, run_id: int | None) -> str:
    """The failed task's own error text (the wait error only says "see run output"); '' if unreadable."""
    if not run_id:
        return ""
    try:
        tasks = getattr(w.jobs.get_run(run_id), "tasks", None) or []
        if not tasks:
            return ""
        out = w.jobs.get_run_output(tasks[0].run_id)
    except Exception as e:  # noqa: BLE001 - diagnostics only; the run failure is still raised
        return f" (task output unavailable: {e})"
    err = (getattr(out, "error", None) or "").strip()
    trace = (getattr(out, "error_trace", None) or "").strip()
    return (f"; task error: {err}" if err else "") + (f"; trace tail: {trace[-1500:]}" if trace else "")


def _fill_from_run(w: Any, run: Any, result: NotebookRunResult) -> None:
    result.run_id = getattr(run, "run_id", None) or result.run_id
    state = getattr(run, "state", None)
    result.life_cycle_state = _val(getattr(state, "life_cycle_state", None))
    result.result_state = _val(getattr(state, "result_state", None))
    result.state_message = getattr(state, "state_message", None)
    tasks = getattr(run, "tasks", None) or []
    if not tasks:
        return
    result.task_run_id = getattr(tasks[0], "run_id", None)
    if result.task_run_id is None:
        return
    try:
        out = w.jobs.get_run_output(result.task_run_id).clean_rooms_notebook_output
    except Exception as e:  # noqa: BLE001 - the run itself finished; record and carry on
        result.state_message = f"{result.state_message or ''} (run output unavailable: {e})".strip()
        return
    if out is None:
        return
    crs = getattr(out, "clean_room_job_run_state", None)
    if crs is not None:
        result.life_cycle_state = _val(crs.life_cycle_state) or result.life_cycle_state
        result.result_state = _val(crs.result_state) or result.result_state
    osi = getattr(out, "output_schema_info", None)
    if osi is not None:
        result.output_catalog = osi.catalog_name
        result.output_schema_name = osi.schema_name
        result.output_schema_expiration_time = osi.expiration_time
