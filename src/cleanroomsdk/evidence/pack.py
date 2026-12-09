"""Evidence pack writer (L200-E).

``write_pack`` writes every L200-E artifact to ``/Volumes/<catalog>/cleanrooms/<room>/evidence/<run_id>/``
through an injected ``EvidenceStore``. A run folder is never reused: if it exists, ``EvidenceExistsError``
is raised before anything is written. ``summary.md`` is written last and lists every artifact with its
sha256 (or ``skipped: <reason>``), plus the run-coverage cross-check between ``task_runs.json`` and the
system-table extracts.

Inputs that this run did not produce are read from the run folders when present:
``runs/<run_id>/preflight_report.{json,md}`` and ``runs/<run_id>/verify_report.json``.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Iterable, Mapping

from ..errors import CleanRoomSdkError, ExitCode
from . import exporters as ex
from .exporters import Artifact
from .status import board_from, board_to_json, board_to_markdown
from .store import EvidenceStore

_USE_DEFAULT = object()


class EvidenceExistsError(CleanRoomSdkError):
    """The evidence folder for this run already exists (packs are immutable)."""
    exit_code = ExitCode.VALIDATION


@dataclass
class PackResult:
    path: str
    artifacts: list[Artifact]
    hashes: dict[str, str] = field(default_factory=dict)
    coverage: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"path": self.path, "coverage": self.coverage,
                "artifacts": [{"name": a.name, "status": a.status, "reason": a.reason,
                               "sha256": self.hashes.get(a.name)} for a in self.artifacts]}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _utc(now: datetime | None) -> str:
    t = now or datetime.now(timezone.utc)
    t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def collect_artifacts(ctx: Any, manifest: Any, room: str, run_id: str, *, store: EvidenceStore, w: Any = None,
                      plan: Any = None, approval: Mapping[str, Any] | None = None,
                      approval_reason: str | None = None, preflight: Iterable[Any] | None = None,
                      sql: ex.SqlExecutor | None = None, include_audit: bool | None = None,
                      parquet_encoder: Any = _USE_DEFAULT, retry_opts: Mapping[str, Any] | None = None,
                      ) -> tuple[list[Artifact], dict, list]:
    """(artifacts in ``ARTIFACT_NAMES`` order, coverage, status board). No writes."""
    w = w if w is not None else ctx.w
    encoder = ex.default_parquet_encoder() if parquet_encoder is _USE_DEFAULT else parquet_encoder
    if include_audit is None:
        include_audit = bool((manifest.evidence or {}).get("include_audit_logs", True))
    runs_dir = ctx.runs_path(run_id)

    room_raw = ex.read_room(w, room, retry_opts)
    exists = room_raw is not None
    assets = ex.read_assets(w, room, retry_opts) if exists else None
    task_runs = ex.read_task_runs(w, room, retry_opts) if exists else None
    grants = ex.read_grants(w, room, retry_opts) if exists else None
    live_sha = None
    if exists:
        from ..room.snapshot import LiveSnapshot

        rules = [ex.as_dict(r) for r in w.clean_room_auto_approval_rules.list(room)]
        live_sha = LiveSnapshot.from_raw(room_raw, assets, rules, grants).sha256()

    central_id = ((room_raw or {}).get("remote_detailed_info") or {}).get("central_clean_room_id")
    events, events_reason = ex.read_system_table(
        "system.access.clean_room_events", ex.events_query(central_id) if central_id else None, sql)
    audit, audit_reason = ex.read_system_table(
        "system.access.audit", ex.audit_query(room), sql, enabled=include_audit,
        disabled_reason="disabled (include_audit_logs: false)")

    if approval is None and approval_reason is None and not manifest.approval.required:
        approval_reason = f"approval not required ({manifest.env} policy)"
    board = board_from(manifest, room_raw, assets or [])
    arts: list[Artifact] = [ex.export_manifest(manifest)]
    arts += ex.export_preflight(preflight, report_json=store.read_bytes(f"{runs_dir}/preflight_report.json"),
                                report_md=store.read_bytes(f"{runs_dir}/preflight_report.md"))
    arts += ex.export_plan(plan)
    arts += [
        ex.export_approval(approval, reason=approval_reason or "no approval record"),
        ex.export_room_snapshot(room_raw, live_sha),
        ex.export_assets(assets, exists),
        ex.export_revisions(w, room, assets, retry_opts),
        ex.export_task_runs(task_runs),
        ex.export_jar_udfs(manifest, assets, task_runs),
        ex.export_grants(grants),
        ex.export_parquet("events.parquet", events, events_reason, encoder),
        ex.export_parquet("audit.parquet", audit, audit_reason, encoder),
        ex.export_verify_report(store.read_bytes(f"{runs_dir}/verify_report.json")),
        ex.present("status_board.json", board_to_json(board).encode("utf-8")),
    ]
    by_name = {a.name: a for a in arts}
    missing = [n for n in ex.ARTIFACT_NAMES if n not in by_name]
    if missing:  # pragma: no cover - guards the ARTIFACT_NAMES contract
        raise AssertionError(f"exporters did not produce {missing}")
    cov = ex.coverage(task_runs, {"events.parquet": events, "audit.parquet": audit})
    return [by_name[n] for n in ex.ARTIFACT_NAMES], cov, board


def render_summary(*, room: str, run_id: str, target: str, created_at: str, manifest_sha256: str,
                   artifacts: list[Artifact], hashes: Mapping[str, str], coverage: dict, board: list,
                   live_snapshot_sha256: str | None = None) -> str:
    lines = [f"# Evidence pack: {room} / {run_id}", "",
             f"* Room: `{room}`", f"* Run id: `{run_id}`", f"* Target: `{target}`", f"* Created: {created_at}",
             f"* Manifest sha256: `{manifest_sha256}`",
             f"* Live snapshot sha256: `{live_snapshot_sha256 or '-'}`", "",
             "## Artifacts", "",
             "| Artifact | Status | sha256 | Bytes |", "| --- | --- | --- | --- |"]
    for a in artifacts:
        if a.status == ex.PRESENT:
            lines.append(f"| `{a.name}` | present | `{hashes[a.name]}` | {len(a.data or b'')} |")
        else:
            lines.append(f"| `{a.name}` | skipped: {a.reason.replace('|', '/')} | - | - |")
    lines += ["", "`summary.md` (this file) is not hashed in itself.", "",
              "## Run coverage: task_runs.json vs system tables", "",
              f"* Task run ids: {', '.join(coverage.get('task_run_ids') or []) or 'none'}"]
    if coverage.get("unmatchable_task_runs"):
        lines.append(f"* FLAG task runs without a run id: {', '.join(coverage['unmatchable_task_runs'])}")
    for src, c in (coverage.get("sources") or {}).items():
        if not c.get("checked"):
            lines.append(f"* `{src}`: not checked (artifact skipped)")
            continue
        only_tr, only_src = c.get("only_in_task_runs") or [], c.get("only_in_source") or []
        if not only_tr and not only_src:
            lines.append(f"* `{src}`: consistent with task_runs.json")
        if only_tr:
            lines.append(f"* FLAG in task_runs.json but not in `{src}`: {', '.join(only_tr)}")
        if only_src:
            lines.append(f"* FLAG in `{src}` but not in task_runs.json: {', '.join(only_src)}")
    lines += ["", "## Collaborator status", "", board_to_markdown(board).rstrip("\n"), ""]
    return "\n".join(lines)


def write_pack(ctx: Any, manifest: Any, room: str, run_id: str | None = None, *, store: EvidenceStore,
               now: datetime | None = None, **kwargs: Any) -> PackResult:
    """Write the pack and return its path and artifact hashes. Raises ``EvidenceExistsError`` if the run's
    evidence folder already exists. ``kwargs`` go to ``collect_artifacts``."""
    run_id = run_id or ctx.run_id
    path = ctx.evidence_path(run_id)
    if store.dir_exists(path):
        raise EvidenceExistsError(f"evidence for run {run_id} already exists at {path}; packs are never overwritten")
    artifacts, cov, board = collect_artifacts(ctx, manifest, room, run_id, store=store, **kwargs)
    hashes = {a.name: _sha(a.data) for a in artifacts if a.status == ex.PRESENT and a.data is not None}
    live_sha = None
    snap = next((a for a in artifacts if a.name == "room_snapshot.json" and a.data), None)
    if snap is not None:
        import json

        live_sha = json.loads(snap.data).get("live_snapshot_sha256")
    summary = render_summary(room=room, run_id=run_id, target=ctx.target, created_at=_utc(now),
                             manifest_sha256=manifest.sha256, artifacts=artifacts, hashes=hashes, coverage=cov,
                             board=board, live_snapshot_sha256=live_sha)
    for a in artifacts:
        if a.status == ex.PRESENT and a.data is not None:
            store.write_bytes(str(PurePosixPath(path) / a.name), a.data)
    store.write_bytes(str(PurePosixPath(path) / "summary.md"), summary.encode("utf-8"))
    return PackResult(path=path, artifacts=artifacts, hashes=hashes, coverage=cov)
