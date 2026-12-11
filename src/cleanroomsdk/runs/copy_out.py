"""copy-out: copy a run's output tables into the governed ``copy_outputs_to`` schema (L300 §5, D4).

Output tables live in the room's output catalog, in a new schema per run, and expire after 30 days.
``copy_out`` lists the tables of ``<from_catalog>.<from_schema>``, deep-clones each one (CTAS when the
clone fails) into ``<to>`` and records lineage (room, run, etag, source) as a table comment and
``cleanroomsdk.*`` table properties.

D4 (FEVM probe 2026-12-09): ``create_output_catalog`` can fail with "estimated count: 5000, limit:
5000". Without an output catalog nothing is readable, so a missing / NOT_CREATED output catalog, an
empty ``--from-catalog`` (the job's ``{{tasks.<run>.output.catalog_name}}`` resolves to nothing) or that
quota error text returns ``CopyOutResult(status="skipped", reason="catalog quota")`` with exit 0.
Any other error is a failure (exit 40).

SQL goes through an injected executor (``sql(statement) -> list of rows``) so unit tests never touch
the network; ``spark_sql_executor`` and ``warehouse_sql_executor`` are the runtime choices.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Iterable, Sequence

from ..errors import ExitCode, ManifestError

SqlExecutor = Callable[[str], Sequence[Any]]

SKIP_REASON = "catalog quota"
QUOTA_RE = re.compile(r"estimated count:\s*\d+,\s*limit:\s*\d+", re.IGNORECASE)
_ABSENT_CODES = ("NO_SUCH_CATALOG", "CATALOG_DOES_NOT_EXIST", "CATALOG_NOT_FOUND")
_IDENT_RE = re.compile(r"^[^`.\s/]+$")


@dataclass
class TableCopy:
    source: str
    target: str
    method: str  # deep_clone | ctas


@dataclass
class CopyOutResult:
    status: str  # copied | skipped | failed
    room: str
    source: str
    target: str
    reason: str = ""
    tables: list[TableCopy] = field(default_factory=list)
    lineage: dict[str, str] = field(default_factory=dict)

    @property
    def exit_code(self) -> int:
        return int(ExitCode.OK if self.status in ("copied", "skipped") else ExitCode.REMOTE)

    def as_dict(self) -> dict:
        return asdict(self) | {"exit_code": self.exit_code}


def _ident(kind: str, value: str) -> str:
    if not value or not _IDENT_RE.match(value):
        raise ManifestError(f"invalid {kind} '{value}' (no dots, spaces, '/' or backticks)")
    return value


def q(*parts: str) -> str:
    """Backtick-quoted three-level name; parts are validated first."""
    return ".".join(f"`{p}`" for p in parts)


def _lit(value: str) -> str:
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"


def split_target(to: str) -> tuple[str, str]:
    """``catalog.schema`` (A18) -> (catalog, schema)."""
    parts = (to or "").split(".")
    if len(parts) != 2:
        raise ManifestError(f"--to must be exactly catalog.schema, got '{to}'")
    return _ident("catalog", parts[0]), _ident("schema", parts[1])


def is_quota_or_absent(err: BaseException | str, catalog: str | None = None) -> bool:
    """True for the D4 quota error text or a missing output catalog."""
    text = str(err)
    if QUOTA_RE.search(text):
        return True
    code = str(getattr(err, "error_code", "") or "")
    if code.upper() in _ABSENT_CODES or any(c in text for c in _ABSENT_CODES):
        return True
    return bool(catalog) and re.search(rf"catalog\s+'?`?{re.escape(catalog)}`?'?\s+(was not found|does not exist)",
                                       text, re.IGNORECASE) is not None


def output_catalog_state(w: Any, room: str) -> tuple[str | None, str | None]:
    """(catalog_name, status) of the room's output catalog, e.g. ``(None, "NOT_CREATED")``."""
    oc = getattr(w.clean_rooms.get(room), "output_catalog", None)
    if oc is None:
        return None, None
    return oc.catalog_name, getattr(oc.status, "value", oc.status)


def _row_table_name(row: Any) -> str:
    """``SHOW TABLES`` row (Spark Row, dict or tuple ``(database, tableName, isTemporary)``)."""
    if isinstance(row, dict):
        return row.get("tableName") or row.get("table_name") or row["name"]
    for attr in ("tableName", "table_name"):
        if hasattr(row, attr):
            return getattr(row, attr)
    return row[1] if len(row) > 1 else row[0]


def _target_schema_missing(err: BaseException | str, catalog: str, schema: str) -> bool:
    """True for ``SCHEMA_NOT_FOUND`` naming the copy target ``catalog.schema``."""
    text = str(err)
    return "SCHEMA_NOT_FOUND" in text and f"{catalog}.{schema}".replace("`", "") in text.replace("`", "")


def lineage_properties(room: str, source: str, run_id: str, etag: str | None) -> dict[str, str]:
    props = {"cleanroomsdk.room": room, "cleanroomsdk.source": source, "cleanroomsdk.run_id": run_id}
    if etag:
        props["cleanroomsdk.etag"] = etag
    return props


def copy_statements(source: str, target: str, method: str, props: dict[str, str]) -> list[str]:
    """SQL for one table: the copy, then the lineage comment and properties (pure)."""
    if method == "deep_clone":
        first = f"CREATE OR REPLACE TABLE {target} DEEP CLONE {source}"
    elif method == "ctas":
        first = f"CREATE OR REPLACE TABLE {target} AS SELECT * FROM {source}"
    else:
        raise ValueError(f"unknown copy method {method!r}")
    comment = "cleanroomsdk copy-out: " + ", ".join(f"{k.split('.', 1)[1]}={v}" for k, v in props.items())
    tblprops = ", ".join(f"{_lit(k)} = {_lit(v)}" for k, v in props.items())
    return [first, f"COMMENT ON TABLE {target} IS {_lit(comment)}",
            f"ALTER TABLE {target} SET TBLPROPERTIES ({tblprops})"]


def copy_out(ctx: Any, room: str, from_catalog: str | None, from_schema: str | None, to: str,
             tables: Iterable[str] | None = None, *, sql: SqlExecutor | None = None,
             etag: str | None = None, method: str = "deep_clone", check_room: bool = True) -> CopyOutResult:
    """Copy the run's output tables into ``to``. Never raises for remote errors; see ``status``.

    ``ctx`` is a RunContext (``ctx.w``, ``ctx.run_id``). ``check_room`` reads the room's output catalog
    status first (skip on missing / NOT_CREATED). An invalid ``to`` raises ``ManifestError`` (exit 10).
    """
    to_catalog, to_schema = split_target(to)
    source = f"{from_catalog or ''}.{from_schema or ''}"
    res = CopyOutResult(status="copied", room=room, source=source, target=to)

    def skipped(detail: str) -> CopyOutResult:
        res.status, res.reason = "skipped", f"{SKIP_REASON}: {detail}" if detail else SKIP_REASON
        return res

    def failed(detail: str) -> CopyOutResult:
        res.status, res.reason = "failed", detail
        return res

    if check_room:
        try:
            cat, status = output_catalog_state(ctx.w, room)
        except Exception as e:  # noqa: BLE001 - classified below
            return skipped(str(e)) if is_quota_or_absent(e) else failed(f"could not read room '{room}': {e}")
        if not cat or status == "NOT_CREATED":
            return skipped(f"room '{room}' has no output catalog (status {status})")
        if status not in (None, "CREATED"):
            return failed(f"room '{room}' output catalog status is {status}")
    if not from_catalog:
        return skipped("no output catalog name for this run")
    if not from_schema:
        return failed("no output schema name for this run")
    _ident("catalog", from_catalog)
    _ident("schema", from_schema)
    if sql is None:
        sql = spark_sql_executor()

    try:
        names = sorted(tables) if tables else sorted(_row_table_name(r) for r in sql(f"SHOW TABLES IN {q(from_catalog, from_schema)}"))
    except Exception as e:  # noqa: BLE001 - classified below
        return skipped(str(e)) if is_quota_or_absent(e, from_catalog) else failed(f"listing {source}: {e}")
    if not names:
        return failed(f"no output tables in {source}")

    run_id = str(getattr(ctx, "run_id", "") or "")
    res.lineage = lineage_properties(room, source, run_id, etag)
    for name in names:
        _ident("table", name)
        src, tgt = q(from_catalog, from_schema, name), q(to_catalog, to_schema, name)
        props = lineage_properties(room, f"{source}.{name}", run_id, etag)
        last: Exception | None = None
        schema_created = False
        methods = [method] if method == "ctas" else [method, "ctas"]
        i = 0
        while i < len(methods):
            m = methods[i]
            try:
                for stmt in copy_statements(src, tgt, m, props):
                    sql(stmt)
                res.tables.append(TableCopy(f"{source}.{name}", f"{to}.{name}", m))
                last = None
                break
            except Exception as e:  # noqa: BLE001 - try CTAS, then fail
                if is_quota_or_absent(e, from_catalog):
                    return skipped(str(e))
                if not schema_created and _target_schema_missing(e, to_catalog, to_schema):
                    # the governed target schema is created on first use (run-as needs CREATE SCHEMA on
                    # the catalog, tests/integration/README.md); retry the same method once
                    # (SCHEMA_NOT_FOUND `hls_fde_dev.study_results` in run 52598361315522)
                    schema_created = True
                    try:
                        sql(f"CREATE SCHEMA IF NOT EXISTS {q(to_catalog, to_schema)}")
                    except Exception as ce:  # noqa: BLE001 - reported as the copy failure
                        return failed(f"creating target schema {to}: {ce}")
                    continue
                last = e
                i += 1
        if last is not None:
            return failed(f"copying {source}.{name} to {to}: {last}")
    return res


# ---------------------------------------------------------------- runtime SQL executors

def spark_sql_executor() -> SqlExecutor:
    """Run SQL on the active Spark session (python_wheel_task on serverless)."""
    from pyspark.sql import SparkSession  # noqa: PLC0415 - only available at runtime

    spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    return lambda stmt: spark.sql(stmt).collect()


def warehouse_sql_executor(w: Any, warehouse_id: str, wait_timeout: str = "50s") -> SqlExecutor:
    """Run SQL on a SQL warehouse through the Statement Execution API; rows come back as lists."""
    from databricks.sdk.service.sql import StatementState  # noqa: PLC0415

    def run(stmt: str) -> list:
        r = w.statement_execution.execute_statement(statement=stmt, warehouse_id=warehouse_id, wait_timeout=wait_timeout)
        while r.status and r.status.state in (StatementState.PENDING, StatementState.RUNNING):
            r = w.statement_execution.get_statement(r.statement_id)
        if r.status and r.status.state != StatementState.SUCCEEDED:
            err = r.status.error
            raise RuntimeError(f"{getattr(err, 'error_code', '')} {getattr(err, 'message', r.status.state)}".strip())
        return list((r.result.data_array if r.result else None) or [])

    return run
