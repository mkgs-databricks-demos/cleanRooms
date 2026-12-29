"""Apply executor: ordered, idempotent execution of an approved Plan (L200-B, L300 §2, §3.4).

``apply_plan(ctx, plan, approval_result, w)`` is the only code path that changes a clean room.

1. **Gate.** ``approval_result`` must be a passed ``GateResult`` (``approved`` or ``not_required``) for this
   plan's ``plan_sha256``; anything else is exit 30. Fixed drift in the plan is exit 20.
2. **Staleness pre-check.** The live snapshot is re-read; a hash other than the plan's
   ``live_snapshot_sha256`` is exit 30 (``ApprovalRejected("stale")``). On a **resume** (``resume_from`` =
   the previous run's ``run_record.json`` for the same plan) the snapshot recorded at the end of that run
   (``live_snapshot_sha256_after``) is accepted too, because the partial run changed the room.
3. **Per action, in ``seq`` order.** Re-read the target; already converged -> ``skipped_converged``;
   otherwise execute through ``util/retry.retry``. Destructive actions in a plan made without
   ``allow_destructive`` -> ``skipped_destructive``. The output catalog quota error -> ``skipped_quota``
   (exit 0; exposed as ``ApplyResult.output_catalog_status``, D4).
4. **run_record.json** (``<run_dir>/run_record.json``) is rewritten after every action with
   ``seq, op, type, name, status, started_at, ended_at, sdk_request_id`` per action.
5. **Failure.** Execution stops at the first failed action (later actions depend on earlier ones) and the
   rest are ``not_run``. After at least one applied action: ``PartialApplyError`` (exit 50). With none:
   ``RemoteError`` (exit 40), or the action's own typed error (e.g. exit 20 from the post-create
   assertion). Every action is idempotent, so re-running with ``resume_from`` converges.

The room name always comes from the plan (session 12 reuses this on the partner-side room). Desired
asset bodies are rebuilt from ``manifest`` with ``builders.build_assets`` (the plan stores only the
comparable fields), or passed directly as ``desired_assets``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import timedelta
from enum import Enum
from typing import Any, Callable, Mapping

from cleanroomsdk import assets as asset_ops
from cleanroomsdk import governance
from cleanroomsdk.approval.provider import ApprovalRejected
from cleanroomsdk.errors import ApprovalError, CleanRoomSdkError, ExitCode, FixedDriftError, PartialApplyError, RemoteError
from cleanroomsdk.room.diff import _asset_view, _collaborators_match, _fold, live_fixed_settings
from cleanroomsdk.room.plan import Action, Plan, utc_now_iso
from cleanroomsdk.room.snapshot import LiveSnapshot
from cleanroomsdk.util.retry import is_retryable, retry

RUN_RECORD_VERSION = 1
RUN_RECORD = "run_record.json"
CREATE_ROOM_TIMEOUT = timedelta(minutes=20)

# Action statuses in run_record.json
APPLIED = "applied"
SKIPPED_CONVERGED = "skipped_converged"
SKIPPED_DESTRUCTIVE = "skipped_destructive"
SKIPPED_QUOTA = "skipped_quota"
FAILED = "failed"
NOT_RUN = "not_run"

# Output catalog status on the result (D4): created | exists | skipped_quota | not_planned | failed | not_run
OC_CREATED, OC_EXISTS, OC_SKIPPED_QUOTA, OC_NOT_PLANNED = "created", "exists", "skipped_quota", "not_planned"


class ApplyActionError(CleanRoomSdkError):
    """An action cannot run as planned (missing desired body, unknown action, absent target)."""
    exit_code = ExitCode.REMOTE


# ----------------------------------------------------------------------------------------- results

@dataclass
class ActionRecord:
    seq: int
    op: str
    type: str
    name: str
    status: str = NOT_RUN
    started_at: str | None = None
    ended_at: str | None = None
    sdk_request_id: str | None = None
    destructive: bool = False
    error: str | None = None
    detail: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"seq": self.seq, "op": self.op, "type": self.type, "name": self.name, "status": self.status,
                "started_at": self.started_at, "ended_at": self.ended_at, "sdk_request_id": self.sdk_request_id,
                "destructive": self.destructive, "error": self.error, "detail": self.detail}


@dataclass
class ApplyResult:
    run_id: str
    room: str
    target: str
    plan_id: str
    plan_sha256: str
    started_at: str
    status: str = "running"                 # running | ok | partial | failed
    exit_code: int = int(ExitCode.OK)
    ended_at: str | None = None
    approval: dict = field(default_factory=dict)
    resumed_from: str | None = None
    live_snapshot_sha256_before: str | None = None
    live_snapshot_sha256_after: str | None = None
    output_catalog_status: str = OC_NOT_PLANNED
    blocked_collaborators: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    actions: list[ActionRecord] = field(default_factory=list)
    record_path: str | None = None
    error: str | None = None

    @property
    def applied_count(self) -> int:
        return sum(1 for a in self.actions if a.status == APPLIED)

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for a in self.actions:
            out[a.status] = out.get(a.status, 0) + 1
        return dict(sorted(out.items()))

    def to_dict(self) -> dict:
        return {
            "run_record_version": RUN_RECORD_VERSION, "run_id": self.run_id, "room": self.room,
            "target": self.target, "plan_id": self.plan_id, "plan_sha256": self.plan_sha256,
            "started_at": self.started_at, "ended_at": self.ended_at, "status": self.status,
            "exit_code": self.exit_code, "approval": self.approval, "resumed_from": self.resumed_from,
            "live_snapshot_sha256_before": self.live_snapshot_sha256_before,
            "live_snapshot_sha256_after": self.live_snapshot_sha256_after,
            "output_catalog_status": self.output_catalog_status,
            "blocked_collaborators": list(self.blocked_collaborators), "warnings": list(self.warnings),
            "counts": self.counts(), "actions": [a.to_dict() for a in self.actions], "error": self.error,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False, default=str) + "\n"


# ----------------------------------------------------------------------------------------- helpers

def _as_dict(obj: Any) -> dict:
    if obj is None:
        return {}
    if isinstance(obj, Mapping):
        return dict(obj)
    return obj.as_dict()


def _value(v: Any) -> Any:
    return v.value if isinstance(v, Enum) else v


def _load_plan(plan: Plan | Mapping[str, Any] | str) -> Plan:
    if isinstance(plan, Plan):
        return plan
    if isinstance(plan, str):
        return Plan.from_json(plan)
    return Plan.from_dict(plan)


def _request_id(exc: BaseException | None) -> str | None:
    """Best-effort request id from an SDK error (the SDK does not expose it on success responses)."""
    if exc is None:
        return None
    for attr in ("request_id", "x_request_id"):
        v = getattr(exc, attr, None)
        if isinstance(v, str) and v:
            return v
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None) or {}
    try:
        return headers.get("x-request-id") or headers.get("X-Request-Id")
    except AttributeError:
        return None


def _check_gate(plan: Plan, approval_result: Any) -> dict:
    if approval_result is None:
        raise ApprovalError(f"apply of plan {plan.plan_id!r} needs a passed approval gate result")
    if not getattr(approval_result, "approved", False):
        raise ApprovalError(f"approval for plan {plan.plan_id!r} did not pass "
                            f"({getattr(approval_result, 'approval', None)!r})")
    signed = getattr(approval_result, "plan_sha256", None)
    if signed and signed.lower() != plan.plan_sha256.lower():
        raise ApprovalRejected("hash_mismatch", f"gate result is for plan_sha256 {signed!r}, not {plan.plan_sha256!r}")
    to_dict = getattr(approval_result, "to_dict", None)
    return to_dict() if callable(to_dict) else {"approval": getattr(approval_result, "approval", None)}


def fixed_settings_mismatch(desired: Mapping[str, Any], room: Mapping[str, Any]) -> list[dict]:
    """Post-create assertion: compare the plan's ``fixed_settings`` with the re-read room (same rules as the
    diff). Returns ``[{path, desired, live}]`` for every mismatch."""
    live = live_fixed_settings(room)
    out = []
    for path, d in sorted(desired.items()):
        lv = live.get(path)
        if path == "remote_detailed_info.collaborators":
            same = _collaborators_match(list(d or []), list(lv or []))
        elif path == "remote_detailed_info.egress_network_policy":
            same = d == lv
        else:
            same = _fold(d or None) == _fold(lv or None)
        if not same:
            out.append({"path": path, "desired": d, "live": lv})
    return out


def _default_exporter(w: Any) -> Callable[[str], str]:
    """Export a notebook as HTML (base64). A raw ``.ipynb`` FILE (e.g. in a Git folder with files-as-files)
    cannot be exported as HTML, so it is imported into a temporary notebook first and deleted after.
    The manifest path may name ``x.ipynb`` while the workspace holds a NOTEBOOK at ``x`` (a Git folder
    re-materializes committed notebooks on pull), so the path is resolved first."""

    def export(path: str) -> str:
        from databricks.sdk.service.workspace import ExportFormat, ImportFormat, ObjectType

        from cleanroomsdk.util.workspace_paths import resolve_notebook

        path, status = resolve_notebook(w, path)
        if status.object_type != ObjectType.FILE:
            return retry(lambda: w.workspace.export(path, format=ExportFormat.HTML).content)
        raw = retry(lambda: w.workspace.export(path, format=ExportFormat.AUTO).content)
        folder = f"/Users/{w.current_user.me().user_name}/.cleanroomsdk_apply"
        tmp = f"{folder}/{path.rstrip('/').rsplit('/', 1)[-1].removesuffix('.ipynb')}"
        w.workspace.mkdirs(folder)
        w.workspace.import_(tmp, content=raw, format=ImportFormat.JUPYTER, overwrite=True)
        try:
            return retry(lambda: w.workspace.export(tmp, format=ExportFormat.HTML).content)
        finally:
            w.workspace.delete(tmp)
    return export


class _VolumeWriter:
    """``write_text(path, text)`` on UC Volumes via the Files API (lazy, so tests never need it)."""

    def __init__(self, w: Any):
        self._w = w

    def write_text(self, path: str, text: str) -> None:
        from cleanroomsdk.approval.file_provider import VolumeFileStore

        VolumeFileStore(self._w).write_text(path, text)


# ------------------------------------------------------------------------------------------ executor

class _Executor:
    def __init__(self, w: Any, plan: Plan, result: ApplyResult, *, desired_assets: Callable[[], dict],
                 retry_opts: Mapping[str, Any] | None, poll_opts: Mapping[str, Any] | None):
        self.w, self.plan, self.result = w, plan, result
        self.room = plan.room
        self._desired_assets = desired_assets
        self.ro, self.po = retry_opts, poll_opts

    def call(self, fn):
        return retry(fn, **dict(self.ro or {}))

    # -- dispatch -------------------------------------------------------------------------------
    def run(self, a: Action) -> tuple[str, dict]:
        key = (a.type, a.op)
        if key == ("room", "create"):
            return self.create_room(a)
        if key == ("room", "update"):
            return self.update_room(a)
        if a.type == "output_catalog" and a.op == "create":
            return self.output_catalog(a)
        if a.type == "rule":
            return self.rule(a)
        if a.type == "grant":
            return self.grant(a)
        if a.op in ("add", "update", "remove"):
            return self.asset(a)
        raise ApplyActionError(f"no executor for action #{a.seq} {a.label!r}")

    # -- room -----------------------------------------------------------------------------------
    def _get_room(self) -> dict | None:
        from databricks.sdk.errors import NotFound

        try:
            return _as_dict(self.call(lambda: self.w.clean_rooms.get(self.room)))
        except NotFound:
            return None

    def create_room(self, a: Action) -> tuple[str, dict]:
        from databricks.sdk.service.cleanrooms import CleanRoom

        status = SKIPPED_CONVERGED
        live = self._get_room()
        if live is None:
            request = CleanRoom.from_dict(a.detail)
            if request.enable_shared_output is not None and request.remote_detailed_info is not None:
                # The room reports (and honors) enable_shared_output under remote_detailed_info; the
                # top-level field alone left a created room at false (dev integration run, attempt 4).
                request.remote_detailed_info.enable_shared_output = request.enable_shared_output
            self.call(lambda: self._create_or_wait(request))
            status = APPLIED
        elif str(_value(live.get("status")) or "") == "PROVISIONING":
            self.call(lambda: self.w.clean_rooms.wait_get_clean_room_active(self.room, timeout=CREATE_ROOM_TIMEOUT))
        live = self._get_room() or {}
        room_status = str(_value(live.get("status")) or "")
        if room_status != "ACTIVE":
            raise RemoteError(f"clean room {self.room!r} is {room_status or 'absent'} after create")
        mismatch = fixed_settings_mismatch(self.plan.fixed_settings, live)
        if mismatch:
            raise FixedDriftError(f"clean room {self.room!r} fixed settings differ after create: "
                                  + ", ".join(m["path"] for m in mismatch))
        detail: dict[str, Any] = {"room_status": room_status}
        if str(_value(live.get("access_restricted")) or "") == "CSP_MISMATCH":
            local = live.get("local_collaborator_alias")
            rdi = live.get("remote_detailed_info") or {}
            blocked = sorted(str(c.get("collaborator_alias")) for c in rdi.get("collaborators") or []
                             if c.get("collaborator_alias") and c.get("collaborator_alias") != local)
            self.result.blocked_collaborators = blocked
            self.result.warnings.append(f"clean room {self.room!r} access_restricted=CSP_MISMATCH: collaborators "
                                        f"{', '.join(blocked) or '(none)'} are blocked until the compliance "
                                        "security profiles match")
            detail["blocked_collaborators"] = blocked
        return status, detail

    def _create_or_wait(self, request: Any) -> Any:
        """Retry-safe create: a retried attempt first checks whether the room now exists."""
        live = self._get_room()
        if live is not None:
            if str(_value(live.get("status")) or "") == "ACTIVE":
                return live
            return self.w.clean_rooms.wait_get_clean_room_active(self.room, timeout=CREATE_ROOM_TIMEOUT)
        return self.w.clean_rooms.create_and_wait(request, timeout=CREATE_ROOM_TIMEOUT)

    def update_room(self, a: Action) -> tuple[str, dict]:
        from databricks.sdk.service.cleanrooms import CleanRoom

        live = self._get_room()
        if live is None:
            raise ApplyActionError(f"clean room {self.room!r} does not exist; cannot update it")
        rdi = live.get("remote_detailed_info") or {}
        current = {"comment": live.get("comment") or None, "owner": live.get("owner") or None,
                   "enable_shared_output": bool(live.get("enable_shared_output", rdi.get("enable_shared_output")))}
        pending = {k: c["to"] for k, c in (a.detail.get("changes") or {}).items() if current.get(k) != c["to"]}
        if not pending:
            return SKIPPED_CONVERGED, {}
        body = CleanRoom(**{k: v for k, v in pending.items()})
        if "enable_shared_output" in pending:
            # the live room carries this flag under remote_detailed_info (see snapshot / builders)
            from databricks.sdk.service.cleanrooms import CleanRoomRemoteDetail

            body.remote_detailed_info = CleanRoomRemoteDetail(enable_shared_output=pending["enable_shared_output"])
        self.call(lambda: self.w.clean_rooms.update(self.room, clean_room=body))
        return APPLIED, {"updated": sorted(pending)}

    # -- assets ---------------------------------------------------------------------------------
    def _desired(self, a: Action) -> Any:
        desired = self._desired_assets()
        body = desired.get((a.type, a.name))
        if body is None:
            raise ApplyActionError(f"action #{a.seq} {a.label!r}: no desired asset body (pass the manifest or "
                                   "desired_assets)")
        return body

    def asset(self, a: Action) -> tuple[str, dict]:
        if a.op == "remove":
            st = asset_ops.remove_asset(self.w, self.room, a.type, a.name, retry_opts=self.ro)
            return (APPLIED if st == asset_ops.APPLIED else SKIPPED_CONVERGED), {}
        body = self._desired(a)
        if a.op == "add":
            st, live = asset_ops.add_asset(self.w, self.room, body, poll_opts=self.po, retry_opts=self.ro)
            return (APPLIED if st == asset_ops.APPLIED else SKIPPED_CONVERGED), {"status": live.get("status")}
        # update
        live_name = a.detail.get("live_name") or a.name
        live = asset_ops.get_asset(self.w, self.room, a.type, live_name, retry_opts=self.ro)
        if live is None:
            raise ApplyActionError(f"asset {live_name!r} is not in clean room {self.room!r}; cannot update it")
        changes = a.detail.get("changes") or {}
        view = _asset_view(live, content_known="content_sha256" in changes)
        if changes and all(view.get(k) == c.get("to") for k, c in changes.items()):
            return SKIPPED_CONVERGED, {}
        updated = asset_ops.update_asset(self.w, self.room, body, live_name=live_name, poll_opts=self.po,
                                         retry_opts=self.ro)
        return APPLIED, {"status": updated.get("status"), "updated": sorted(changes)}

    # -- governance -----------------------------------------------------------------------------
    def output_catalog(self, a: Action) -> tuple[str, dict]:
        name = a.detail.get("catalog_name") or a.name
        try:
            res = governance.create_output_catalog(self.w, self.room, name, retry_opts=self.ro)
        except Exception:
            self.result.output_catalog_status = FAILED
            raise
        if res.status == governance.SKIPPED_QUOTA:
            self.result.output_catalog_status = OC_SKIPPED_QUOTA
            self.result.warnings.append(f"output catalog {name!r} skipped: {res.detail}")
            return SKIPPED_QUOTA, res.to_dict()
        if res.status == governance.CONVERGED:
            self.result.output_catalog_status = OC_EXISTS
            return SKIPPED_CONVERGED, res.to_dict()
        self.result.output_catalog_status = OC_CREATED
        return APPLIED, res.to_dict()

    def rule(self, a: Action) -> tuple[str, dict]:
        if a.op == "add":
            st, live = governance.add_rule(self.w, self.room, a.detail, retry_opts=self.ro)
            return (APPLIED if st == governance.APPLIED else SKIPPED_CONVERGED), {"rule_id": live.get("rule_id")}
        if a.op == "delete":
            st = governance.delete_rule(self.w, self.room, rule_id=a.detail.get("rule_id"), rule=a.detail,
                                        retry_opts=self.ro)
            return (APPLIED if st == governance.APPLIED else SKIPPED_CONVERGED), {}
        raise ApplyActionError(f"no executor for action #{a.seq} {a.label!r}")

    def grant(self, a: Action) -> tuple[str, dict]:
        principal = a.detail.get("principal") or a.name
        st, change = governance.apply_grants(self.w, self.room, principal, add=a.detail.get("add") or (),
                                             remove=a.detail.get("remove") or (), retry_opts=self.ro)
        return (APPLIED if st == governance.APPLIED else SKIPPED_CONVERGED), change


# ------------------------------------------------------------------------------------- entry point

def apply_plan(ctx: Any, plan: Plan | Mapping[str, Any] | str, approval_result: Any, w: Any = None, *,
               manifest: Any = None, desired_assets: Mapping[tuple[str, str], Any] | None = None,
               notebook_exporter: Callable[[str], str] | None = None, resume_from: Mapping[str, Any] | None = None,
               store: Any = None, snapshot_reader: Callable[[Any, str], LiveSnapshot] | None = None,
               retry_opts: Mapping[str, Any] | None = None, poll_opts: Mapping[str, Any] | None = None,
               now: Callable[[], str] = utc_now_iso) -> ApplyResult:
    """Apply ``plan`` to its room. Returns the ``ApplyResult`` (also written as ``run_record.json``) or
    raises a typed error (exit 20 / 30 / 40 / 50) after writing the record.

    ``ctx``: ``RunContext`` (``run_id``, ``run_dir``; its ``w`` is used when ``w`` is None).
    ``approval_result``: the gate's ``GateResult``. ``manifest`` / ``desired_assets``: full asset bodies
    for add/update actions, keyed by ``(asset_type, in-room name)``. ``resume_from``: the previous
    ``run_record.json`` (dict) of this plan. ``store``: object with ``write_text(path, text)`` (default:
    UC Volume via the Files API). ``snapshot_reader(w, room)``: default ``LiveSnapshot.read``.
    """
    w = w if w is not None else ctx.w
    p = _load_plan(plan)
    result = ApplyResult(run_id=ctx.run_id, room=p.room, target=p.target, plan_id=p.plan_id,
                         plan_sha256=p.plan_sha256, started_at=now())
    result.approval = _check_gate(p, approval_result)
    p.raise_for_fixed_drift()

    store = store if store is not None else _VolumeWriter(w)
    record_path = f"{ctx.run_dir}/{RUN_RECORD}"
    result.record_path = record_path

    def write_record() -> None:
        store.write_text(record_path, result.to_json())

    # -- staleness pre-check (exit 30) --------------------------------------------------------
    reader = snapshot_reader or (lambda client, room: LiveSnapshot.read(client, room, retry_opts=retry_opts))
    accepted = {p.live_snapshot_sha256}
    if resume_from:
        if resume_from.get("plan_sha256") != p.plan_sha256:
            raise ApprovalRejected("hash_mismatch", "resume_from is the run record of another plan")
        result.resumed_from = resume_from.get("run_id")
        if resume_from.get("live_snapshot_sha256_after"):
            accepted.add(resume_from["live_snapshot_sha256_after"])
    live_sha = reader(w, p.room).sha256()
    result.live_snapshot_sha256_before = live_sha
    if live_sha not in accepted:
        result.status, result.exit_code, result.ended_at = "failed", int(ExitCode.APPROVAL), now()
        result.error = "stale: live snapshot changed since the plan was made; re-plan and re-approve"
        write_record()
        raise ApprovalRejected("stale", f"live snapshot of {p.room!r} is {live_sha}, plan was made on "
                                        f"{p.live_snapshot_sha256}; re-plan and re-approve")

    # -- desired asset bodies (lazy) ----------------------------------------------------------
    cache: dict[tuple[str, str], Any] = {}

    def desired() -> dict:
        if not cache:
            if desired_assets is not None:
                cache.update({(str(_value(t)), n): b for (t, n), b in desired_assets.items()})
            elif manifest is not None:
                from cleanroomsdk import builders

                exporter = notebook_exporter or _default_exporter(w)
                for built in builders.build_assets(manifest, exporter):
                    cache[(str(_value(built.asset_type)), built.name)] = built
        return cache

    if any(a.op == "create" and a.type == "output_catalog" for a in p.actions):
        result.output_catalog_status = NOT_RUN
    result.actions = [ActionRecord(seq=a.seq, op=a.op, type=a.type, name=a.name, destructive=a.destructive)
                      for a in p.actions]
    skipped_by_gate = {int(d.get("seq")) for d in (getattr(approval_result, "skipped_destructive", ()) or ())
                       if isinstance(d, Mapping) and d.get("seq") is not None}
    ex = _Executor(w, p, result, desired_assets=desired, retry_opts=retry_opts, poll_opts=poll_opts)
    failure: BaseException | None = None
    write_record()

    for a, rec in zip(p.actions, result.actions):
        rec.started_at = now()
        if a.destructive and (not p.allow_destructive or a.seq in skipped_by_gate):
            rec.status, rec.ended_at = SKIPPED_DESTRUCTIVE, now()
            write_record()
            continue
        try:
            rec.status, rec.detail = ex.run(a)
        except Exception as exc:  # noqa: BLE001 - recorded, then classified below
            rec.status, rec.error, rec.sdk_request_id = FAILED, f"{type(exc).__name__}: {exc}", _request_id(exc)
            failure = exc
        rec.ended_at = now()
        write_record()
        if failure is not None:
            break

    try:
        result.live_snapshot_sha256_after = reader(w, p.room).sha256()
    except Exception as exc:  # noqa: BLE001 - the after-hash only speeds up a resume; record why it is missing
        result.warnings.append(f"could not re-read the live snapshot after apply: {type(exc).__name__}: {exc}")
    result.ended_at = now()

    if failure is None:
        result.status, result.exit_code = "ok", int(ExitCode.OK)
        write_record()
        return result

    failed = next(r for r in result.actions if r.status == FAILED)
    message = (f"apply of plan {p.plan_id!r} failed at action #{failed.seq} {failed.op} {failed.type} "
               f"{failed.name!r}: {failure}")
    result.error = message
    if result.applied_count:
        result.status, result.exit_code = "partial", int(ExitCode.PARTIAL_APPLY)
        write_record()
        raise PartialApplyError(message + f"; {result.applied_count} action(s) applied, re-run with resume_from "
                                "to resume") from failure
    result.status = "failed"
    if isinstance(failure, CleanRoomSdkError):
        result.exit_code = int(failure.exit_code)
        write_record()
        raise failure
    result.exit_code = int(ExitCode.REMOTE)
    write_record()
    hint = " (retryable; re-run)" if is_retryable(failure) else ""
    raise RemoteError(message + hint) from failure
