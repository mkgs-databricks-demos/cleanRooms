"""CLI contract for the runs commands (shared with session 08): ``register(subparsers)`` adds
``copy-out`` and ``run-notebook``. Handlers return an ``int`` exit code (``errors.ExitCode``).

- ``copy-out --room R --from-catalog C --from-schema S --to catalog.schema [--tables a,b]``: exit 0 when
  copied or skipped on the D4 catalog quota, 40 on any other failure, 10 on a bad ``--to``.
- ``run-notebook --room R --notebook N [--etag E] [--param k=v ...] [--wait-minutes M]``: ``M = 0``
  submits without waiting. With ``--manifest`` the P09 JAR re-check and ``pin_etag`` apply;
  ``--verify-jars-only`` runs P09 and exits (the room_ops ``verify_jars_<notebook>`` task).
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable

from ..errors import CleanRoomSdkError, ExitCode

TARGETS = ["dev", "tst", "uat", "prd"]


def _kv(pairs: list[str] | None, flag: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for p in pairs or []:
        k, sep, v = p.partition("=")
        if not sep or not k:
            raise SystemExit(f"{flag} expects key=value, got '{p}'")
        out[k] = v
    return out


def _tables(values: list[str] | None) -> list[str] | None:
    names = [t.strip() for v in values or [] for t in v.split(",") if t.strip()]
    return names or None


def _emit(a: argparse.Namespace, payload: dict, line: str) -> None:
    print(json.dumps(payload, indent=2, default=str) if getattr(a, "json", False) else line)


def _workspace_client():
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def cmd_copy_out(a: argparse.Namespace, *, client_factory: Callable[[], Any] = _workspace_client,
                 sql: Callable[[str], Any] | None = None) -> int:
    from ..context import RunContext
    from .copy_out import copy_out, split_target, warehouse_sql_executor

    try:
        to_catalog, _ = split_target(a.to)
        kw = {"run_id": a.run_id} if a.run_id else {}
        ctx = RunContext(target=a.target, catalog=a.catalog or to_catalog, room=a.room,
                         client_factory=client_factory, **kw)
        if sql is None and a.warehouse_id:
            sql = warehouse_sql_executor(ctx.w, a.warehouse_id)
        res = copy_out(ctx, a.room, a.from_catalog, a.from_schema, a.to, _tables(a.tables), sql=sql,
                       etag=a.etag, method=a.method, check_room=not a.no_room_check)
    except CleanRoomSdkError as e:
        print(f"error: {e}", file=sys.stderr)
        return int(e.exit_code)
    _emit(a, res.as_dict(), f"copy-out {res.status}: {res.source} -> {res.target}"
          + (f" ({len(res.tables)} tables)" if res.status == "copied" else f" ({res.reason})"))
    return res.exit_code


def cmd_run_notebook(a: argparse.Namespace, *, client_factory: Callable[[], Any] = _workspace_client) -> int:
    from .notebook import run_notebook, verify_notebook_jars

    try:
        m = None
        if a.manifest:
            from ..manifest import load_manifest

            m = load_manifest(a.manifest, _kv(a.var, "--var"), env=a.target, catalog=a.catalog)
        elif a.verify_jars_only:
            print("error: --verify-jars-only needs --manifest", file=sys.stderr)
            return int(ExitCode.VALIDATION)
        w = client_factory()
        if a.verify_jars_only:
            from ..manifest.rules import has_blocking

            findings = verify_notebook_jars(w, m, a.notebook)
            for f in findings:
                print(f"  {f}", file=sys.stderr)
            ok = not has_blocking(findings)
            _emit(a, {"notebook": a.notebook, "ok": ok, "findings": [str(f) for f in findings]},
                  f"P09 {a.notebook}: {'OK' if ok else 'FAILED'} ({len(findings)} findings)")
            return int(ExitCode.OK if ok else ExitCode.VALIDATION)
        res = run_notebook(w, a.room, a.notebook, a.etag, _kv(a.param, "--param"), wait=a.wait_minutes > 0,
                           wait_minutes=max(a.wait_minutes, 1), manifest=m)
    except CleanRoomSdkError as e:
        print(f"error: {e}", file=sys.stderr)
        for f in getattr(e, "findings", []):
            print(f"  {f}", file=sys.stderr)
        return int(e.exit_code)
    _emit(a, res.as_dict(), f"run-notebook {a.room}/{a.notebook} run_id={res.run_id} "
          f"state={res.life_cycle_state}/{res.result_state} etag={res.etag} output_schema={res.output_schema_name}")
    return int(ExitCode.OK if res.ok else ExitCode.REMOTE)


def register(subparsers: argparse._SubParsersAction) -> None:
    """Add ``copy-out`` and ``run-notebook`` to the top-level ``cleanroomsdk`` parser."""
    c = subparsers.add_parser("copy-out", help="copy a run's output tables to a governed schema (skips on catalog quota)")
    c.add_argument("--room", required=True)
    c.add_argument("--from-catalog", default="", help="output catalog; empty = no output catalog (skipped)")
    c.add_argument("--from-schema", default="")
    c.add_argument("--to", required=True, metavar="CATALOG.SCHEMA")
    c.add_argument("--tables", action="append", help="comma-separated table names (default: all)")
    c.add_argument("--etag", help="notebook etag recorded as lineage")
    c.add_argument("--run-id", help="run id recorded as lineage (default: a new run id)")
    c.add_argument("--method", choices=["deep_clone", "ctas"], default="deep_clone")
    c.add_argument("--warehouse-id", help="run SQL on this warehouse (default: the active Spark session)")
    c.add_argument("--no-room-check", action="store_true", help="do not read the room's output catalog status")
    c.add_argument("--target", "-t", default="dev", choices=TARGETS)
    c.add_argument("--catalog", help="run-context catalog (default: the --to catalog)")
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=cmd_copy_out)

    r = subparsers.add_parser("run-notebook", help="run a clean room notebook (pinned etag, P09 re-check)")
    r.add_argument("--room", required=True)
    r.add_argument("--notebook", required=True)
    r.add_argument("--etag", help="approved notebook etag to pin")
    r.add_argument("--param", action="append", default=[], metavar="KEY=VALUE")
    r.add_argument("--wait-minutes", type=int, default=120, help="0 = submit and return")
    r.add_argument("--manifest", "-m", help="enables the P09 JAR re-check and pin_etag")
    r.add_argument("--var", action="append", default=[], metavar="KEY=VALUE")
    r.add_argument("--target", "-t", default="dev", choices=TARGETS)
    r.add_argument("--catalog")
    r.add_argument("--verify-jars-only", action="store_true", help="run P09 for the notebook and exit")
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_run_notebook)
