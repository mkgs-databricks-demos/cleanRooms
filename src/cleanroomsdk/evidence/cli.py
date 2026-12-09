"""CLI contract for the evidence commands (shared with session 08): ``register(subparsers)`` adds
``evidence`` and ``status``. Handlers return an ``int`` exit code (``errors.ExitCode``).

- ``evidence --room R --manifest M [--run-id ID] [--catalog C] [--plan-id P] [--include-audit|--no-include-audit]
  [--warehouse-id W] [--json]``: writes the L200-E pack to ``/Volumes/<C>/cleanrooms/<R>/evidence/<ID>/``.
  Exit 0 on success, 10 when the run folder exists or the manifest is invalid, 40 on a remote error.
- ``status --room R --manifest M [--json]``: prints the collaborator status board (markdown or JSON).
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable

from ..errors import CleanRoomSdkError, ExitCode

TARGETS = ["dev", "tst", "uat", "prd"]


def _kv(pairs: list[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for p in pairs or []:
        k, sep, v = p.partition("=")
        if not sep or not k:
            raise SystemExit(f"--var expects key=value, got '{p}'")
        out[k] = v
    return out


def _workspace_client():
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def warehouse_dict_executor(w: Any, warehouse_id: str, wait_timeout: str = "50s") -> Callable[[str], list]:
    """Run SQL on a warehouse (Statement Execution API) and return rows as dicts keyed by column name."""
    from databricks.sdk.service.sql import StatementState  # noqa: PLC0415

    def run(stmt: str) -> list:
        r = w.statement_execution.execute_statement(statement=stmt, warehouse_id=warehouse_id, wait_timeout=wait_timeout)
        while r.status and r.status.state in (StatementState.PENDING, StatementState.RUNNING):
            r = w.statement_execution.get_statement(r.statement_id)
        if r.status and r.status.state != StatementState.SUCCEEDED:
            err = r.status.error
            raise RuntimeError(f"{getattr(err, 'error_code', '')} {getattr(err, 'message', r.status.state)}".strip())
        cols = [c.name for c in ((r.manifest.schema.columns if r.manifest and r.manifest.schema else None) or [])]
        rows = list((r.result.data_array if r.result else None) or [])
        nxt = r.result.next_chunk_index if r.result else None
        while nxt is not None:
            chunk = w.statement_execution.get_statement_result_chunk_n(r.statement_id, nxt)
            rows.extend(chunk.data_array or [])
            nxt = chunk.next_chunk_index
        return [dict(zip(cols, row)) for row in rows]

    return run


def _load(a: argparse.Namespace):
    from ..manifest import load_manifest

    return load_manifest(a.manifest, _kv(a.var), env=a.target, catalog=a.catalog)


def cmd_evidence(a: argparse.Namespace, *, client_factory: Callable[[], Any] = _workspace_client,
                 store: Any = None, sql: Callable[[str], list] | None = None) -> int:
    from ..context import RunContext
    from .pack import write_pack
    from .store import VolumeEvidenceStore

    try:
        m = _load(a)
        kw = {"run_id": a.run_id} if a.run_id else {}
        ctx = RunContext(target=a.target, catalog=a.catalog, room=a.room, client_factory=client_factory, **kw)
        store = store if store is not None else VolumeEvidenceStore(ctx.w)
        if sql is None and a.warehouse_id:
            sql = warehouse_dict_executor(ctx.w, a.warehouse_id)
        plan = approval = None
        if a.plan_id:
            from ..room.plan import Plan

            raw = store.read_bytes(f"{ctx.plans_path(a.plan_id)}/plan.json")
            plan = Plan.from_json(raw.decode("utf-8")) if raw is not None else None
            ap = store.read_bytes(f"{ctx.approvals_path(a.plan_id)}/approval.json")
            approval = json.loads(ap) if ap is not None else None
        res = write_pack(ctx, m, a.room, ctx.run_id, store=store, plan=plan, approval=approval, sql=sql,
                         include_audit=a.include_audit)
    except CleanRoomSdkError as e:
        print(f"error: {e}", file=sys.stderr)
        return int(e.exit_code)
    if a.json:
        print(json.dumps(res.as_dict(), indent=2, default=str))
    else:
        n_skip = sum(1 for x in res.artifacts if x.status != "present")
        print(f"evidence written: {res.path} ({len(res.artifacts) - n_skip} present, {n_skip} skipped)")
    return int(ExitCode.OK)


def cmd_status(a: argparse.Namespace, *, client_factory: Callable[[], Any] = _workspace_client) -> int:
    from .status import board_to_json, board_to_markdown, status_board

    try:
        m = _load(a)
        board = status_board(client_factory(), m, a.room)
    except CleanRoomSdkError as e:
        print(f"error: {e}", file=sys.stderr)
        return int(e.exit_code)
    print(board_to_json(board) if a.json else board_to_markdown(board), end="")
    return int(ExitCode.OK)


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--room", required=True)
    p.add_argument("--manifest", "-m", required=True)
    p.add_argument("--var", action="append", default=[], metavar="KEY=VALUE")
    p.add_argument("--target", "-t", default="dev", choices=TARGETS)
    p.add_argument("--catalog", required=True)
    p.add_argument("--json", action="store_true")


def register(subparsers: argparse._SubParsersAction) -> None:
    """Add ``evidence`` and ``status`` to the top-level ``cleanroomsdk`` parser."""
    e = subparsers.add_parser("evidence", help="write the immutable L200-E evidence pack for a run")
    _common(e)
    e.add_argument("--run-id", help="run id (default: a new run id); its evidence folder must not exist")
    e.add_argument("--plan-id", help="include plans/<id>/plan.json and approvals/<id>/approval.json")
    e.add_argument("--include-audit", action=argparse.BooleanOptionalAction, default=None,
                   help="extract system.access.audit (default: manifest evidence.include_audit_logs)")
    e.add_argument("--warehouse-id", help="read system tables on this SQL warehouse")
    e.set_defaults(func=cmd_evidence)

    s = subparsers.add_parser("status", help="show the collaborator status board")
    _common(s)
    s.set_defaults(func=cmd_status)
