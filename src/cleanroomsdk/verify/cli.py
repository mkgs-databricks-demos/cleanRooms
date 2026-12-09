"""CLI contract for ``verify`` (shared with session 08): ``register(subparsers)`` adds ``verify``.

``verify --room R --catalog C --manifest M [--tests V01,V02,...] [--target dev] [--var K=V] [--run-id ID]
[--warehouse-id W] [--wait-minutes N] [--egress-probe-host H] [--json]``

Writes ``/Volumes/<C>/cleanrooms/<R>/runs/<ID>/verify_report.json``. Returns 0 when every applicable
test passed or was skipped for a recorded reason, 10 otherwise (also for unknown test ids or an
invalid manifest), 40 on a remote error outside the tests.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable

from ..errors import CleanRoomSdkError

TARGETS = ["dev", "tst", "uat", "prd"]


def _kv(pairs: list[str] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for p in pairs or []:
        k, sep, v = p.partition("=")
        if not sep or not k:
            raise SystemExit(f"--var expects key=value, got '{p}'")
        out[k] = int(v) if v.isdigit() else v
    return out


def _workspace_client():
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def _default_sql(w: Any, warehouse_id: str | None):
    """Warehouse when given, else the active Spark session when there is one, else None (tests skip)."""
    from ..runs.copy_out import spark_sql_executor, warehouse_sql_executor

    if warehouse_id:
        return warehouse_sql_executor(w, warehouse_id)
    try:
        return spark_sql_executor()
    except Exception:  # noqa: BLE001 - no Spark outside a Databricks runtime; SQL tests are skipped
        return None


def cmd_verify(a: argparse.Namespace, *, client_factory: Callable[[], Any] = _workspace_client,
               store: Any = None, sql: Any = None, reviewer: Any = None, run_notebook_fn: Any = None,
               notebook_encoder: Any = None) -> int:
    from ..context import RunContext
    from ..manifest import load_manifest
    from .suite import run_verify

    try:
        m = load_manifest(a.manifest, _kv(a.var), env=a.target, catalog=a.catalog)
        kw = {"run_id": a.run_id} if a.run_id else {}
        ctx = RunContext(target=a.target, catalog=a.catalog, room=a.room, client_factory=client_factory, **kw)
        if sql is None:
            sql = _default_sql(ctx.w, a.warehouse_id)
        report = run_verify(ctx, m, a.room, a.target, a.tests, sql=sql, reviewer=reviewer,
                            run_notebook_fn=run_notebook_fn, notebook_encoder=notebook_encoder, store=store,
                            wait_minutes=a.wait_minutes, egress_probe_host=a.egress_probe_host)
    except CleanRoomSdkError as e:
        print(f"error: {e}", file=sys.stderr)
        return int(e.exit_code)
    if a.json:
        print(report.to_json(), end="")
    else:
        for r in report.results:
            print(f"{r.id} {r.status:<14} {r.title}: {r.reason}")
        print(f"verify {'OK' if report.ok else 'FAILED'} {json.dumps(report.counts)} report={report.path}")
    return report.exit_code


def register(subparsers: argparse._SubParsersAction) -> None:
    """Add ``verify`` to the top-level ``cleanroomsdk`` parser."""
    v = subparsers.add_parser("verify", help="run the L200-E negative-test suite (V01-V09) with disposable probes")
    v.add_argument("--room", required=True)
    v.add_argument("--catalog", required=True)
    v.add_argument("--manifest", "-m", required=True)
    v.add_argument("--var", action="append", default=[], metavar="KEY=VALUE")
    v.add_argument("--target", "-t", default="dev", choices=TARGETS)
    v.add_argument("--tests", help="comma-separated ids, e.g. V01,V02 (default: all)")
    v.add_argument("--run-id", help="run id (default: a new run id); the report goes to runs/<id>/")
    v.add_argument("--warehouse-id", help="SQL warehouse for V04/V08 (default: the active Spark session)")
    v.add_argument("--wait-minutes", type=int, default=30, help="per probe run")
    v.add_argument("--egress-probe-host", default="example.com", help="non-allowlisted host for V06")
    v.add_argument("--json", action="store_true")
    v.set_defaults(func=cmd_verify)
