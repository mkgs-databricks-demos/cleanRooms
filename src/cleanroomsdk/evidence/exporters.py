"""Evidence exporters: one function per L200-E artifact.

Each exporter returns ``Artifact(name, data, status, reason)`` (a tuple): ``data`` is the file's bytes when
``status == "present"`` and ``None`` when ``status == "skipped"`` (``reason`` says why). Live reads go
through an injected ``WorkspaceClient`` (fakes in unit tests) and are wrapped in ``util.retry``.

System tables (``system.access.clean_room_events`` is Public Preview; ``system.access.audit`` is optional)
are read through an injected ``sql(statement) -> list[dict]`` executor. When the executor is missing, the
table is unreadable, or no parquet encoder is available, the artifact is ``skipped`` with the reason;
the pack never fails for them.
"""
from __future__ import annotations

import io
import json
import re
from typing import Any, Callable, Iterable, Mapping, NamedTuple, Sequence

import yaml

from ..util.hashing import canonical_json
from ..util.retry import retry

PRESENT = "present"
SKIPPED = "skipped"

# Every artifact of the L200-E table, in summary order (summary.md itself is not listed in itself).
ARTIFACT_NAMES: tuple[str, ...] = (
    "manifest.resolved.yml", "preflight_report.json", "preflight_report.md", "plan.json", "plan.md",
    "approval.json", "room_snapshot.json", "assets.json", "revisions.json", "task_runs.json",
    "jar_udfs.json", "grants.json", "events.parquet", "audit.parquet", "verify_report.json",
    "status_board.json",
)

SqlExecutor = Callable[[str], list]
ParquetEncoder = Callable[[list], bytes]

_SAFE_ID = re.compile(r"^[A-Za-z0-9_.:\-]+$")


class Artifact(NamedTuple):
    name: str
    data: bytes | None
    status: str
    reason: str = ""


def present(name: str, data: bytes) -> Artifact:
    return Artifact(name, data, PRESENT, "")


def skipped(name: str, reason: str) -> Artifact:
    return Artifact(name, None, SKIPPED, reason)


def json_bytes(obj: Any) -> bytes:
    """Stable, readable JSON (sorted keys, indent 2, trailing newline)."""
    return (json.dumps(obj, indent=2, sort_keys=True, default=str) + "\n").encode("utf-8")


def as_dict(obj: Any) -> dict:
    if obj is None:
        return {}
    if isinstance(obj, Mapping):
        return json.loads(canonical_json(dict(obj)))
    return obj.as_dict()


def _enum_value(v: Any) -> Any:
    return getattr(v, "value", v)


def _call(fn: Callable[[], Any], retry_opts: Mapping[str, Any] | None) -> Any:
    return retry(fn, **dict(retry_opts or {}))


# ---------------------------------------------------------------------------------------------- L200-A/B/C

def export_manifest(manifest: Any) -> Artifact:
    """``manifest.resolved.yml``: the resolved manifest; its sha256 is ``manifest.sha256`` (in summary.md)."""
    text = f"# manifest_sha256: {manifest.sha256}\n# source: {manifest.source}\n" + yaml.safe_dump(
        manifest.raw, sort_keys=True, default_flow_style=False, allow_unicode=True)
    return present("manifest.resolved.yml", text.encode("utf-8"))


def export_preflight(findings: Iterable[Any] | None = None, *, report_json: bytes | None = None,
                     report_md: bytes | None = None) -> list[Artifact]:
    """``preflight_report.json/.md`` from findings (rendered with session 03's ``render_report``) or from
    files already written for this run."""
    if findings is not None:
        from ..manifest.preflight import render_report

        report, md = render_report(findings)
        return [present("preflight_report.json", json_bytes(report)), present("preflight_report.md", md.encode())]
    reason = "preflight was not run for this run"
    return [present("preflight_report.json", report_json) if report_json is not None
            else skipped("preflight_report.json", reason),
            present("preflight_report.md", report_md) if report_md is not None
            else skipped("preflight_report.md", reason)]


def export_plan(plan: Any | None) -> list[Artifact]:
    """``plan.json/.md`` (session 06 ``Plan``)."""
    if plan is None:
        reason = "no plan for this run"
        return [skipped("plan.json", reason), skipped("plan.md", reason)]
    return [present("plan.json", plan.to_json().encode("utf-8")),
            present("plan.md", plan.to_markdown().encode("utf-8"))]


def export_approval(approval: Mapping[str, Any] | None, *, reason: str = "no approval record") -> Artifact:
    """``approval.json`` (session 04 contract), or skipped (e.g. dev policy: approval not required)."""
    if approval is None:
        return skipped("approval.json", reason)
    return present("approval.json", json_bytes(dict(approval)))


# ---------------------------------------------------------------------------------------------- room reads

def read_room(w: Any, room: str, retry_opts: Mapping[str, Any] | None = None) -> dict | None:
    """Raw ``w.clean_rooms.get`` as a dict, or None when the room does not exist."""
    from databricks.sdk.errors import NotFound

    try:
        return as_dict(_call(lambda: w.clean_rooms.get(room), retry_opts))
    except NotFound:
        return None


def export_room_snapshot(room_raw: dict | None, live_snapshot_sha256: str | None = None) -> Artifact:
    """``room_snapshot.json``: the full room (fixed and mutable fields, collaborators, access_restricted)."""
    if room_raw is None:
        return skipped("room_snapshot.json", "room not found")
    return present("room_snapshot.json", json_bytes({"room": room_raw, "live_snapshot_sha256": live_snapshot_sha256}))


def read_assets(w: Any, room: str, retry_opts: Mapping[str, Any] | None = None) -> list[dict]:
    """``clean_room_assets.list`` then ``get`` per asset (get carries etags and the review history)."""
    from databricks.sdk.service.cleanrooms import CleanRoomAssetAssetType

    listed = _call(lambda: [as_dict(a) for a in w.clean_room_assets.list(room)], retry_opts)
    out = []
    for a in listed:
        # as_dict() gives the asset type as a string; the SDK's get() needs the enum (it reads .value)
        atype = CleanRoomAssetAssetType(str(a.get("asset_type")))
        full = _call(lambda a=a, atype=atype: as_dict(w.clean_room_assets.get(room, atype, a.get("name"))),
                     retry_opts)
        out.append(full or a)
    return sorted(out, key=lambda a: (str(a.get("asset_type", "")), str(a.get("name", ""))))


def export_assets(assets: list[dict] | None, room_exists: bool = True) -> Artifact:
    if not room_exists or assets is None:
        return skipped("assets.json", "room not found")
    return present("assets.json", json_bytes({"assets": assets}))


def export_revisions(w: Any, room: str, assets: list[dict] | None,
                     retry_opts: Mapping[str, Any] | None = None) -> Artifact:
    """``revisions.json``: ``clean_room_asset_revisions.list`` for every notebook asset."""
    if assets is None:
        return skipped("revisions.json", "room not found")
    api = getattr(w, "clean_room_asset_revisions", None)
    if api is None:
        return skipped("revisions.json", "clean_room_asset_revisions API not available in this SDK")
    out: dict[str, list] = {}
    for a in assets:
        if str(_enum_value(a.get("asset_type"))) != "NOTEBOOK_FILE":
            continue
        name = a.get("name")
        from databricks.sdk.service.cleanrooms import CleanRoomAssetAssetType

        # the SDK builds the URL from asset_type.value, so it needs the enum, not the string
        # (AttributeError in run 806723165099323 step 7)
        nb = CleanRoomAssetAssetType.NOTEBOOK_FILE
        out[name] = _call(lambda name=name: [as_dict(r) for r in api.list(room, nb, name)], retry_opts)
    return present("revisions.json", json_bytes({"revisions": out}))


def read_task_runs(w: Any, room: str, retry_opts: Mapping[str, Any] | None = None) -> list[dict]:
    """All task runs (notebook and JAR). Uses ``list_clean_room_task_runs_handler`` (L300 §5) when present,
    else the notebook-only ``list``."""
    api = w.clean_room_task_runs
    handler = getattr(api, "list_clean_room_task_runs_handler", None)
    fn = (lambda: [as_dict(r) for r in handler(room)]) if handler else (lambda: [as_dict(r) for r in api.list(room)])
    runs = _call(fn, retry_opts)
    return sorted(runs, key=lambda r: (str(r.get("start_time", "")), canonical_json(r)))


def export_task_runs(task_runs: list[dict] | None) -> Artifact:
    if task_runs is None:
        return skipped("task_runs.json", "room not found")
    return present("task_runs.json", json_bytes({"task_runs": task_runs}))


def _stem(name: str) -> str:
    return name.rsplit(".", 1)[0] if name.endswith((".ipynb", ".py", ".sql", ".scala", ".r")) else name


def _run_etag(r: dict) -> str | None:
    return r.get("notebook_etag") or (r.get("analysis_details") or {}).get("etag")


def _run_name(r: dict) -> str | None:
    return r.get("notebook_name") or r.get("name")


def export_jar_udfs(manifest: Any, assets: list[dict] | None, task_runs: list[dict] | None) -> Artifact:
    """``jar_udfs.json``: for each notebook using JAR UDFs, the live etag, each JAR's name + sha256, and the
    task runs at that etag (L300 §5: approval covers the notebook, not its JARs)."""
    nbs = [a for a in manifest.assets if a.type == "notebook" and a.jar_udfs]
    if not nbs:
        return skipped("jar_udfs.json", "no notebook in the manifest uses JAR UDFs")
    live = {_stem(str(a.get("name", ""))): a for a in assets or []}
    entries = []
    for nb in nbs:
        key = _stem(nb.key.rsplit("/", 1)[-1])
        etag = ((live.get(key) or {}).get("notebook") or {}).get("etag")
        runs = [r for r in task_runs or [] if _stem(str(_run_name(r) or "")) == key]
        entries.append({
            "notebook": key,
            "live_etag": etag,
            "jars": [{"jar": u.jar, "sha256": u.sha256, "handler": u.handler, "volume": u.volume} for u in nb.jar_udfs],
            "runs": [{"etag": _run_etag(r), "start_time": r.get("start_time"), "run_ids": sorted(task_run_ids(r))}
                     for r in runs],
        })
    return present("jar_udfs.json", json_bytes({"notebooks": sorted(entries, key=lambda e: e["notebook"])}))


def read_grants(w: Any, room: str, retry_opts: Mapping[str, Any] | None = None) -> list[dict]:
    """``w.grants.get("CLEAN_ROOM", room)``, following ``next_page_token``."""
    out: list[dict] = []
    token: str | None = None
    while True:
        kw = {"page_token": token} if token else {}
        resp = _call(lambda kw=kw: as_dict(w.grants.get("CLEAN_ROOM", room, **kw)), retry_opts)
        out.extend(resp.get("privilege_assignments") or [])
        token = resp.get("next_page_token")
        if not token:
            return sorted(out, key=lambda g: str(g.get("principal", "")))


def export_grants(grants: list[dict] | None) -> Artifact:
    if grants is None:
        return skipped("grants.json", "room not found")
    return present("grants.json", json_bytes({"privilege_assignments": grants}))


# ---------------------------------------------------------------------------------------------- system tables

def _safe(value: str, what: str) -> str:
    if not value or not _SAFE_ID.match(value):
        raise ValueError(f"unsafe {what} for a SQL literal: {value!r}")
    return value


def events_query(central_clean_room_id: str) -> str:
    return ("SELECT * FROM system.access.clean_room_events "
            f"WHERE central_clean_room_id = '{_safe(central_clean_room_id, 'central_clean_room_id')}'")


def audit_query(room: str) -> str:
    r = _safe(room, "room name")
    return ("SELECT * FROM system.access.audit WHERE service_name = 'clean-room' "
            f"AND (request_params['name'] = '{r}' OR request_params['clean_room_name'] = '{r}')")


def default_parquet_encoder() -> ParquetEncoder | None:
    """pyarrow-based encoder, or None when pyarrow is not installed (artifact is then skipped)."""
    try:
        import pyarrow as pa  # noqa: PLC0415
        import pyarrow.parquet as pq  # noqa: PLC0415
    except ImportError:
        return None

    def encode(rows: list) -> bytes:
        buf = io.BytesIO()
        pq.write_table(pa.Table.from_pylist([json.loads(json.dumps(r, default=str)) for r in rows]), buf)
        return buf.getvalue()

    return encode


def read_system_table(name: str, query: str | None, sql: SqlExecutor | None, *, enabled: bool = True,
                      disabled_reason: str = "disabled") -> tuple[list | None, str]:
    """(rows, reason). ``rows`` is None when the table was not read; ``reason`` then says why."""
    if not enabled:
        return None, disabled_reason
    if query is None:
        return None, "room not found (no central_clean_room_id)"
    if sql is None:
        return None, "no SQL executor (pass --warehouse-id or run on a cluster)"
    try:
        return list(sql(query)), ""
    except Exception as e:  # noqa: BLE001 - Public Preview / permissions: never fail the pack
        return None, f"{name} unreadable: {type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}".rstrip(": ")


def export_parquet(artifact: str, rows: list | None, reason: str, encoder: ParquetEncoder | None) -> Artifact:
    if rows is None:
        return skipped(artifact, reason)
    if encoder is None:
        return skipped(artifact, "pyarrow not installed (no parquet encoder)")
    return present(artifact, encoder(rows))


def export_verify_report(data: bytes | None) -> Artifact:
    if data is None:
        return skipped("verify_report.json", "verify not run for this run")
    return present("verify_report.json", data)


# ---------------------------------------------------------------------------------------------- run coverage

_RUN_ID_PREFIX = re.compile(r"^[A-Za-z]*RunId-")


def _norm_run_id(v: Any) -> str:
    """``TaskRunId-236885531169526`` (system.access.clean_room_events) -> ``236885531169526`` (task runs API)."""
    return _RUN_ID_PREFIX.sub("", str(v).strip())


def _ids_under(obj: Any, out: set[str]) -> None:
    """Collect values of every key ending in ``run_id`` (any depth; maps may be dicts or key/value lists).

    clean_room_events keeps run details in JSON *string* columns (``run_notebook_started_metadata``), so a
    string that parses as a JSON object is searched too; ids are normalized (``TaskRunId-<n>`` -> ``<n>``).
    """
    if isinstance(obj, str):
        s = obj.strip()
        if s.startswith("{"):
            try:
                _ids_under(json.loads(s), out)
            except ValueError:
                pass
        return
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            if str(k).endswith("run_id") and v not in (None, "") and not isinstance(v, (Mapping, list)):
                out.add(_norm_run_id(v))
            else:
                _ids_under(v, out)
    elif isinstance(obj, (list, tuple)):
        if len(obj) == 2 and isinstance(obj[0], str) and obj[0].endswith("run_id") and obj[1] not in (None, ""):
            out.add(_norm_run_id(obj[1]))
            return
        for v in obj:
            _ids_under(v, out)


def task_run_ids(run: Mapping[str, Any]) -> set[str]:
    """A task run's job/task run ids (``collaborator_job_run_info``)."""
    out: set[str] = set()
    _ids_under(run.get("collaborator_job_run_info") or {}, out)
    return out


def row_run_ids(rows: Sequence[Any]) -> set[str]:
    out: set[str] = set()
    _ids_under(list(rows), out)
    return out


# Sources whose rows never carry run ids, with the reason (L200-E coverage cannot join them by run id).
# system.access.audit, service_name 'clean-room': the rows are the clean room management and read API
# calls (getCleanRoom, getCleanRoomAsset, listCleanRoomTaskRuns, ...). Notebook runs are not audited by
# that service, so request_params never holds a run id (pack 20261212T125714Z-c3a684: 142 rows, none).
NO_RUN_ID_SOURCES: dict[str, str] = {
    "audit.parquet": ("not joinable by run id: system.access.audit rows for service clean-room are "
                      "management and read API calls and carry no run ids; runs are covered by events.parquet"),
}

_RUN_EVENT_COLUMNS = ("run_notebook_started_metadata", "run_notebook_completed_metadata")


def _json_obj(v: Any) -> dict:
    if isinstance(v, Mapping):
        return dict(v)
    if isinstance(v, str) and v.strip().startswith("{"):
        try:
            got = json.loads(v)
        except ValueError:
            return {}
        return got if isinstance(got, dict) else {}
    return {}


def _time_ms(v: Any) -> int | None:
    """Epoch ms from an int/float (already ms) or an ISO-8601 string such as ``2026-12-12T12:33:42.825Z``."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return int(v)
    from datetime import datetime  # noqa: PLC0415

    try:
        return int(datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def run_events(rows: Sequence[Any]) -> list[dict]:
    """clean_room_events notebook-run rows as ``{run_id, notebook, etag, alias, time_ms}``.

    Only ``RUN_NOTEBOOK_STARTED`` metadata carries ``notebook_etag``; completed rows have ``etag: None``.
    """
    out = []
    for row in rows or []:
        if not isinstance(row, Mapping):
            continue
        for col in _RUN_EVENT_COLUMNS:
            meta = _json_obj(row.get(col))
            if not meta.get("run_id"):
                continue
            out.append({"run_id": _norm_run_id(meta["run_id"]), "notebook": _stem(str(meta.get("notebook_name") or "")),
                        "etag": meta.get("notebook_etag"), "alias": row.get("initiator_collaborator_alias"),
                        "time_ms": _time_ms(row.get("event_time"))})
    return out


def match_runs_without_ids(runs: Sequence[Mapping[str, Any]], rows: Sequence[Any],
                           known_ids: set[str]) -> list[dict]:
    """Match task runs that have no run ids to notebook-run events by notebook name and etag.

    Partner-run task runs listed on the creator side carry only ``collaborator_alias`` in
    ``collaborator_job_run_info`` (pack 20261212T125714Z-c3a684: overlap, read_files, jar_greet), while
    clean_room_events records the same run with its id. Rule: same notebook name (stem) and same etag
    (task run ``analysis_details.etag`` vs ``RUN_NOTEBOOK_STARTED`` ``notebook_etag``), the same
    collaborator alias when both sides name one, and an event run id not already known from task runs.
    Several candidates: the event closest in time to the task run's ``start_time``. Each event run id is
    used once. Returns ``[{"index", "notebook", "run_id", "matched_by"}]``.
    """
    started = [e for e in run_events(rows) if e["etag"] and e["run_id"] not in known_ids]
    used: set[str] = set()
    out = []
    for i, r in enumerate(runs):
        if task_run_ids(r):
            continue
        name, etag = _stem(str(_run_name(r) or "")), _run_etag(r)
        if not name or not etag:
            continue
        alias = (r.get("collaborator_job_run_info") or {}).get("collaborator_alias")
        cands = [e for e in started if e["run_id"] not in used and e["notebook"] == name and e["etag"] == etag
                 and (not alias or not e["alias"] or e["alias"] == alias)]
        if not cands:
            continue
        t = _time_ms(r.get("start_time"))
        best = min(cands, key=lambda e: (abs(e["time_ms"] - t) if t is not None and e["time_ms"] is not None
                                         else float("inf"), e["run_id"]))
        used.add(best["run_id"])
        out.append({"index": i, "notebook": name, "run_id": best["run_id"], "matched_by": "notebook_name+etag"})
    return out


def coverage(task_runs: list[dict] | None, sources: Mapping[str, list | None],
             no_run_id_sources: Mapping[str, str] | None = None) -> dict:
    """Runs present in ``task_runs.json`` but not in a system-table source, and vice versa (L200-E).

    Rule: run ids are the values of keys ending in ``run_id``; a task run's ids come from its
    ``collaborator_job_run_info``. A task run without ids (a partner-run task run seen from the creator side)
    is matched to a notebook-run event by notebook name and etag (``match_runs_without_ids``); the matched
    event run id then counts as a task run id. Task runs still without ids are listed as ``unmatchable``.
    A source in ``no_run_id_sources`` (default ``NO_RUN_ID_SOURCES``) whose rows carry no run ids at all is
    reported as ``checked: False`` with the reason instead of flagging every task run.
    """
    runs = task_runs or []
    no_ids = NO_RUN_ID_SOURCES if no_run_id_sources is None else no_run_id_sources
    tr_ids = set().union(*(task_run_ids(r) for r in runs)) if runs else set()
    matched: list[dict] = []
    for rows in sources.values():
        if not rows:
            continue
        done = {m["index"] for m in matched}
        found = match_runs_without_ids(runs, rows, tr_ids | {m["run_id"] for m in matched})
        matched += [m for m in found if m["index"] not in done]
    tr_ids |= {m["run_id"] for m in matched}
    matched_idx = {m["index"] for m in matched}
    out: dict[str, Any] = {"task_run_ids": sorted(tr_ids),
                           "unmatchable_task_runs": sorted(str(_run_name(r)) for i, r in enumerate(runs)
                                                           if not task_run_ids(r) and i not in matched_idx),
                           "sources": {}}
    if matched:
        out["matched_task_runs"] = sorted(({k: m[k] for k in ("notebook", "run_id", "matched_by")} for m in matched),
                                          key=lambda m: (m["notebook"], m["run_id"]))
    for name, rows in sources.items():
        if rows is None:
            out["sources"][name] = {"checked": False}
            continue
        ids = row_run_ids(rows)
        if not ids and name in no_ids:
            out["sources"][name] = {"checked": False, "rows": len(rows), "reason": no_ids[name]}
            continue
        out["sources"][name] = {"checked": True, "only_in_task_runs": sorted(tr_ids - ids),
                                "only_in_source": sorted(ids - tr_ids)}
    return out
