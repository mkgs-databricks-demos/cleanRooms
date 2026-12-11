"""File-based approval gate (L200-C, L300 §4; D1 job-parameter path, D3 principal lists).

approval.json lives in the shared approvals volume at
`/Volumes/<catalog>/cleanrooms/approvals/<room>/<plan_id>/approval.json`. Grants are per volume, so a
dedicated volume lets only the manifest's approvers have WRITE VOLUME on it (bundle `storage.yml` and
`deploy_task.py` governance); the job's run-as identity has READ only, and approvers get no write access
to the room's plans or evidence.

Two ways to approve (D1):
- **Job parameter (main path):** run 2 of `cleanroomsdk_deploy` passes `approved_plan_sha256`; the run's
  triggering principal is the approver; the TTL counts from the plan's `created_at`. When every check passes,
  the gate writes approval.json itself (`source: "job_parameter"`, `job_run_id`) as evidence.
- **approval.json (offline):** `cleanroomsdk approve` writes it (`source: "approve_command"`); run 2 reads it
  when no job parameter is given; the TTL counts from `approved_at`.

File I/O goes through an injectable `FileStore`, so unit tests use a temp dir and never touch the network.
"""
from __future__ import annotations

import hashlib
import io
import json
import posixpath
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Protocol, Sequence, runtime_checkable

from .provider import (SOURCE_APPROVE_COMMAND, SOURCE_JOB_PARAMETER, ApprovalRejected, GatePolicy, GateResult,
                       plan_field)

APPROVAL_VERSION = 1
APPROVAL_FILE = "approval.json"


# ---------------------------------------------------------------------------------------------- storage

@runtime_checkable
class FileStore(Protocol):
    def read_text(self, path: str) -> str | None:
        """Return the file's text, or None when it does not exist."""
        ...

    def write_text(self, path: str, text: str) -> None:
        ...


class LocalFileStore:
    """Local filesystem store. With `root`, absolute paths (e.g. `/Volumes/...`) are placed under it (tests)."""

    def __init__(self, root: str | Path | None = None):
        self._root = Path(root) if root is not None else None

    def _p(self, path: str) -> Path:
        return self._root / path.lstrip("/") if self._root is not None else Path(path)

    def read_text(self, path: str) -> str | None:
        p = self._p(path)
        return p.read_text(encoding="utf-8") if p.is_file() else None

    def write_text(self, path: str, text: str) -> None:
        p = self._p(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


class VolumeFileStore:
    """Unity Catalog volume store over the Files API of an injected `WorkspaceClient`."""

    def __init__(self, w: Any):
        self._w = w

    def read_text(self, path: str) -> str | None:
        from databricks.sdk.errors import NotFound
        try:
            resp = self._w.files.download(path)
        except NotFound:
            return None
        return resp.contents.read().decode("utf-8")

    def write_text(self, path: str, text: str) -> None:
        from databricks.sdk.errors import NotFound
        try:
            self._w.files.create_directory(posixpath.dirname(path))
        except NotFound:
            # The target volume (e.g. `<catalog>.cleanrooms.approvals` or a room volume) is created on first write.
            self._ensure_volume(path)
            self._w.files.create_directory(posixpath.dirname(path))
        self._w.files.upload(path, io.BytesIO(text.encode("utf-8")), overwrite=True)

    def _ensure_volume(self, path: str) -> None:
        """Create the managed volume named by `/Volumes/<catalog>/<schema>/<volume>/...` if it is missing."""
        from databricks.sdk.errors import AlreadyExists, ResourceAlreadyExists
        from databricks.sdk.service.catalog import VolumeType
        parts = path.split("/")
        if len(parts) < 5 or parts[0] != "" or parts[1] != "Volumes":
            raise ValueError(f"not a UC volume path: {path!r}")
        catalog, schema, volume = parts[2], parts[3], parts[4]
        try:
            self._w.volumes.create(catalog_name=catalog, schema_name=schema, name=volume,
                                   volume_type=VolumeType.MANAGED)
        except (AlreadyExists, ResourceAlreadyExists):
            pass


# ---------------------------------------------------------------------------------------------- helpers

def approval_path(catalog: str, room: str, plan_id: str) -> str:
    return f"/Volumes/{catalog}/cleanrooms/approvals/{room}/{plan_id}/{APPROVAL_FILE}"


def approvers_list_sha256(approvers: Sequence[str]) -> str:
    """Hash of the approver list in force (D3: replaces the L300 `approver_groups` field)."""
    canon = sorted({a.strip().casefold() for a in approvers})
    return hashlib.sha256(json.dumps(canon, separators=(",", ":")).encode("utf-8")).hexdigest()


def utc_iso(t: datetime) -> str:
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(v: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp (or datetime); naive values are UTC. None when absent or unparseable."""
    if isinstance(v, datetime):
        t = v
    elif isinstance(v, str) and v.strip():
        try:
            t = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return t if t.tzinfo is not None else t.replace(tzinfo=timezone.utc)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def build_approval_record(plan: Any, *, room: str, target: str | None, approver: str, approved_at: datetime,
                          allow_destructive: bool, comment: str | None, source: str,
                          approvers: Sequence[str] = (), job_run_id: str | int | None = None) -> dict:
    """The approval.json contract (L300 §4, with D1 `source`/`job_run_id` and D3 `approvers_list_sha256`)."""
    rec = {
        "approval_version": APPROVAL_VERSION,
        "plan_id": plan_field(plan, "plan_id"),
        "plan_sha256": plan_field(plan, "plan_sha256"),
        "room": room,
        "target": target if target is not None else plan_field(plan, "target"),
        "approver": approver,
        "approvers_list_sha256": approvers_list_sha256(approvers),
        "approved_at": utc_iso(approved_at),
        "allow_destructive": bool(allow_destructive),
        "comment": comment,
        "source": source,
    }
    if job_run_id is not None:
        rec["job_run_id"] = str(job_run_id)
    return rec


def _dump(rec: dict) -> str:
    return json.dumps(rec, indent=2, sort_keys=True) + "\n"


def record_job_parameter_approval(store: FileStore, path: str, plan: Any, *, room: str, target: str | None,
                                  approver: str, approvers: Sequence[str], allow_destructive: bool,
                                  job_run_id: str | int | None, now: datetime) -> dict:
    """D1: after the gate passed on `approved_plan_sha256`, write approval.json as evidence."""
    rec = build_approval_record(plan, room=room, target=target, approver=approver, approved_at=now,
                                allow_destructive=allow_destructive, comment="approved via job parameter",
                                source=SOURCE_JOB_PARAMETER, approvers=approvers, job_run_id=job_run_id)
    store.write_text(path, _dump(rec))
    return rec


# ---------------------------------------------------------------------------------------------- provider

class FileApprovalProvider:
    """`ApprovalProvider` over approval.json files in the room's `approvals/` volume path."""

    def __init__(self, store: FileStore, catalog: str, room: str | None = None, target: str | None = None, *,
                 approvers: Sequence[str] = (), clock: Callable[[], datetime] = _utcnow):
        self.store = store
        self.catalog = catalog
        self.room = room
        self.target = target
        self.approvers = tuple(approvers)
        self.clock = clock

    # -- paths and I/O
    def _room(self, plan: Any) -> str:
        room = plan_field(plan, "room") or self.room
        if not room:
            raise ValueError("room name unknown: pass room= or use a plan with a 'room' field")
        return room

    def path_for(self, plan: Any) -> str:
        plan_id = plan_field(plan, "plan_id")
        if not plan_id:
            raise ValueError("plan has no plan_id")
        return approval_path(self.catalog, self._room(plan), plan_id)

    def read(self, plan: Any) -> dict | None:
        """The approval.json for `plan`, or None when absent or unreadable (the gate treats both as missing)."""
        text = self.store.read_text(self.path_for(plan))
        if text is None:
            return None
        try:
            rec = json.loads(text)
        except json.JSONDecodeError:
            return None
        return rec if isinstance(rec, dict) else None

    # -- ApprovalProvider
    def write(self, plan: Any, approver: str, comment: str | None, allow_destructive: bool) -> dict:
        """Offline `approve` path (D1): write approval.json as `approver` (from `current_user.me()`)."""
        if not approver:
            raise ValueError("approver is required")
        rec = build_approval_record(plan, room=self._room(plan), target=self.target, approver=approver,
                                    approved_at=self.clock(), allow_destructive=allow_destructive,
                                    comment=comment, source=SOURCE_APPROVE_COMMAND, approvers=self.approvers)
        self.store.write_text(self.path_for(plan), _dump(rec))
        return rec

    def check(self, plan: Any, live_sha: str, policy: Any, triggering_principal: str | None, *,
              approved_plan_sha256: str | None = None, allow_destructive: bool = False,
              job_run_id: str | int | None = None, now: datetime | None = None) -> GateResult:
        gp = GatePolicy.from_policy(policy, () if getattr(policy, "approvers", ()) else self.approvers)
        now = now or self.clock()
        plan_id = plan_field(plan, "plan_id")
        plan_sha = plan_field(plan, "plan_sha256")
        plan_allow = bool(plan_field(plan, "allow_destructive", False))
        destructive = tuple(plan_field(plan, "destructive_actions", ()) or ())
        skipped = () if plan_allow else destructive

        if not gp.required:  # dev policy (D1): no approval needed
            return GateResult("not_required", plan_id, plan_sha, allow_destructive=plan_allow,
                              skipped_destructive=skipped,
                              record={"approval": "not_required", "plan_id": plan_id, "plan_sha256": plan_sha})

        # 1. approval source present: job parameter first, else approval.json
        param = (approved_plan_sha256 or "").strip()
        path = self.path_for(plan)
        if param:
            source, approver, approved_hash = SOURCE_JOB_PARAMETER, (triggering_principal or "").strip(), param
            approve_allow, ttl_from, rec = bool(allow_destructive), plan_field(plan, "created_at"), None
        else:
            rec = self.read(plan)
            if rec is None:
                raise ApprovalRejected("missing", f"no approved_plan_sha256 job parameter and no approval at {path}")
            if rec.get("approval_version") != APPROVAL_VERSION:
                raise ApprovalRejected("missing", f"unsupported approval_version {rec.get('approval_version')!r} "
                                                  f"in {path}")
            source = rec.get("source") or SOURCE_APPROVE_COMMAND
            approver = str(rec.get("approver") or "").strip()
            approved_hash = str(rec.get("plan_sha256") or "").strip()
            approve_allow, ttl_from = bool(rec.get("allow_destructive", False)), rec.get("approved_at")
            if rec.get("plan_id") != plan_id:
                raise ApprovalRejected("hash_mismatch", f"approval is for plan {rec.get('plan_id')!r}, "
                                                        f"not {plan_id!r}; re-approve")

        # 2. plan hash matches
        if not plan_sha or approved_hash.casefold() != str(plan_sha).casefold():
            raise ApprovalRejected("hash_mismatch", f"approved sha256 {approved_hash!r} does not match plan_sha256 "
                                                    f"{plan_sha!r}; plan changed, re-approve")

        # 3. live snapshot unchanged since plan
        planned_live = plan_field(plan, "live_snapshot_sha256")
        if not planned_live or live_sha != planned_live:
            raise ApprovalRejected("stale", f"live snapshot {live_sha!r} differs from the planned snapshot "
                                            f"{planned_live!r}; room drifted, re-plan")

        # 4. within the time-to-live (fail closed when the start time cannot be read)
        if gp.ttl_hours is not None:
            start = parse_utc(ttl_from)
            if start is None:
                raise ApprovalRejected("expired", f"cannot read the approval start time {ttl_from!r}")
            if now - start > timedelta(hours=gp.ttl_hours):
                raise ApprovalRejected("expired", f"approval from {utc_iso(start)} is older than the "
                                                  f"{gp.ttl_hours}h time-to-live")

        # 5. approver in approval.approvers (D3: principal list, no groups)
        if not gp.is_approver(approver):
            who = approver or "the triggering principal (unknown)"
            raise ApprovalRejected("not_an_approver", f"{who} is not in approval.approvers")

        # 6. separation of duties
        if gp.separation_of_duties:
            author = str(plan_field(plan, "author") or "").strip()
            if not author:
                raise ApprovalRejected("self_approval", "separation_of_duties is on but the plan has no author")
            if author.casefold() == approver.casefold():
                raise ApprovalRejected("self_approval", f"{approver} authored the plan and cannot approve it")

        # 7. destructive flag matches: a plan computed to apply destructive actions needs an approval that allows them
        if destructive and plan_allow and not approve_allow:
            raise ApprovalRejected("destructive_not_allowed", f"plan includes {len(destructive)} destructive "
                                                              "action(s) but the approval does not allow them")

        if source == SOURCE_JOB_PARAMETER and rec is None:
            rec = record_job_parameter_approval(self.store, path, plan, room=self._room(plan), target=self.target,
                                                approver=approver, approvers=gp.approvers,
                                                allow_destructive=approve_allow, job_run_id=job_run_id, now=now)
        return GateResult("approved", plan_id, plan_sha, source=source, approver=approver,
                          approved_at=rec.get("approved_at"), allow_destructive=approve_allow and plan_allow,
                          skipped_destructive=skipped, approval_path=path, record=rec)
