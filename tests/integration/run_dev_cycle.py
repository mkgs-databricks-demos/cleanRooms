"""Dev integration cycle for cleanroomsdk (D5 bar + D6 sweep). Runs as the cleanroomsdk_integration_dev job.

Steps (examples/two_party_approval, room ``crsdk_build_<run tag>``, same-metastore self-invite on a dev workspace):

0. sweep       delete rooms owned by the run-as user named crsdk_build_* / crsdk_spike_* / crsdk_probe_*
               older than ``--sweep-hours`` (D6); log each
1. create      validate -> preflight -> plan -> gate (dev policy, not_required) -> apply creates the room
               (output catalog may be ``skipped_quota``, D4)
2. replan      re-plan is a no-op (a pending output_catalog action is ignored only after skipped_quota)
3. partner     collaborator generate; notebook mode on the partner side ``<room>_partner_a`` through the
               Python API (preflight, plan, apply: grant + contribute study.reference_features); then
               ``collaborator review --decision approve`` of the creator's ``overlap`` notebook; re-read etag
4. verify      ``verify --target dev`` (dev subset, plan 15) exits 0
5. run         ``run-notebook --notebook overlap --etag <approved etag>`` ends SUCCESS
6. copy_out    ``copy-out`` to ``<catalog>.study_results``: pass, or skipped (catalog quota)
7. evidence    ``evidence --warehouse-id <W>`` then ``status --json``: partner_a joined with >= 1 asset
               contributed; with ``--warehouse-id``, ``events.parquet`` and ``audit.parquet`` must be present
8. cleanup     ``finally``: delete the room and the partner-side securable; assert both are gone

``cycle_result.json`` (one entry per step: pass/skipped/fail + reason) is written to
``/Volumes/<catalog>/cleanrooms/runs/integration/<room>/cycle_result.json`` and printed. Exit 1 when
any step failed. ``--dry-run`` prints the step plan and makes no API calls.

Matthew Giglia | Field Engineering - cleanroomsdk Build 1 session 09 - 2026-12-09
"""
from __future__ import annotations

import argparse
import contextlib
import inspect
import io
import json
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable


def _this_file() -> Path:
    """Path of this script. Serverless spark_python_task execs the file without ``__file__``,
    but the compiled code object still carries the real filename."""
    try:
        return Path(__file__).resolve()
    except NameError:
        return Path(inspect.currentframe().f_code.co_filename).resolve()


REPO_ROOT = _this_file().parents[2]
EXAMPLE_DIR = REPO_ROOT / "examples" / "two_party_approval"
SWEEP_PREFIXES = ("crsdk_build_", "crsdk_spike_", "crsdk_probe_")
PARTNER_ALIAS = "partner_a"
NOTEBOOK = "overlap"

STEPS: tuple[tuple[int, str, str], ...] = (
    (0, "sweep", "delete leftover crsdk_build_/crsdk_spike_/crsdk_probe_ rooms older than the sweep window (D6)"),
    (1, "create", "validate, preflight, plan, gate (dev policy not_required), apply creates the room"),
    (2, "replan", "re-plan is a no-op (output_catalog ignored only when apply recorded skipped_quota)"),
    (3, "partner", "collaborator generate; partner notebook mode (grant + contribute); review approve; re-read etag"),
    (4, "verify", "verify --target dev passes its dev subset"),
    (5, "run", "run-notebook overlap with the approved etag ends SUCCESS"),
    (6, "copy_out", "copy-out to <catalog>.study_results passes or is skipped (catalog quota)"),
    (7, "evidence", "evidence pack written; status board shows partner_a joined with 1 asset"),
    (8, "cleanup", "delete the room and the partner-side securable; assert both are gone"),
)


class StepFailed(Exception):
    def __init__(self, message: str, detail: dict | None = None):
        super().__init__(message)
        self.detail = detail or {}


@dataclass
class StepResult:
    step: int
    name: str
    status: str  # pass | skipped | fail
    reason: str = ""
    detail: dict = field(default_factory=dict)
    seconds: float = 0.0


# ------------------------------------------------------------------------------------------- helpers

def room_name(run_tag: str) -> str:
    tag = re.sub(r"[^A-Za-z0-9_]", "_", str(run_tag)).lower()
    return f"crsdk_build_{tag}"


def partner_room(room: str, alias: str = PARTNER_ALIAS) -> str:
    """Same-metastore self-invite: the partner side of room R is securable R_<alias> (spike f)."""
    return f"{room}_{alias}"


def dev_vars(user: str, metastore_id: str, workspace_id: str | int, room: str) -> dict[str, str]:
    """examples/README.md dev variables for the self-invite (every principal is the run-as user, D7)."""
    return {
        "room_name": room, "regulated": "false", "expected_compliance_standards": "[]",
        "owner_principal": user, "approver_principal": user, "runner_principal": user,
        "reviewer_principal": user, "browser_principal": user,
        "partner_a_global_metastore_id": metastore_id, "partner_a_workspace_id": str(workspace_id),
        "partner_a_email": user,
    }


def var_args(v: dict[str, str]) -> list[str]:
    out: list[str] = []
    for k, val in v.items():
        out += ["--var", f"{k}={val}"]
    return out


def run_cli(argv: list[str]) -> tuple[int, str]:
    """``cleanroomsdk <argv>`` in-process (plan 08 contract); returns (exit code, stdout)."""
    from cleanroomsdk.cli import main

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            rc = main(argv)
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 2
    out = buf.getvalue()
    print(f"$ cleanroomsdk {' '.join(argv)}\n{out}", end="" if out.endswith("\n") else "\n")
    return int(rc or 0), out


def parse_json(out: str) -> Any:
    """The first JSON document in ``out`` that parses to the end ({} when none)."""
    for m in re.finditer(r"[\[{]", out):
        try:
            return json.loads(out[m.start():])
        except json.JSONDecodeError:
            continue
    return {}


def find_key(d: Any, key: str) -> Any:
    if isinstance(d, dict):
        if key in d:
            return d[key]
        d = list(d.values())
    if isinstance(d, list):
        for v in d:
            hit = find_key(v, key)
            if hit is not None:
                return hit
    return None


def pending_actions(plan_doc: Any, output_catalog_skipped: bool) -> list[dict]:
    """Plan actions left after a re-plan; output_catalog is ignored only after skipped_quota (D4).
    ``plan_doc`` is the plan.json document (``plan --json`` prints only the action count)."""
    actions = find_key(plan_doc, "actions") or []
    if not isinstance(actions, list):
        raise StepFailed(f"expected the plan.json action list, got {type(actions).__name__}")
    return [a for a in actions
            if not (output_catalog_skipped and "output_catalog" in str(a.get("type", "")) + str(a.get("op", "")))]


def sweep_candidates(rooms: list[dict], owner: str, now_ms: int, hours: float, keep: str = "") -> list[dict]:
    """D6: rooms owned by ``owner``, named with a sweep prefix, created more than ``hours`` ago."""
    cutoff = now_ms - int(hours * 3600 * 1000)
    out = []
    for r in rooms:
        name = r.get("name") or ""
        if name == keep or not name.startswith(SWEEP_PREFIXES) or r.get("owner") != owner:
            continue
        created = r.get("created_at")
        if created is not None and int(created) < cutoff:
            out.append(r)
    return out


SYSTEM_TABLE_ARTIFACTS = ("events.parquet", "audit.parquet")


def system_table_artifacts(pack: Any) -> dict:
    """``{artifact: {status, reason}}`` for the system-table artifacts of an ``evidence --json`` result."""
    arts = pack.get("artifacts") if isinstance(pack, dict) else None
    by_name = {a.get("name"): a for a in arts or [] if isinstance(a, dict)}
    return {n: {"status": (by_name.get(n) or {}).get("status", "missing"),
                "reason": (by_name.get(n) or {}).get("reason", "not in evidence output")}
            for n in SYSTEM_TABLE_ARTIFACTS}


def missing_system_tables(system: dict) -> list[str]:
    """System-table artifacts that are not present. ``audit.parquet`` disabled by the manifest
    (``include_audit_logs: false``) is not missing."""
    return [n for n, s in system.items()
            if s["status"] != "present" and not str(s.get("reason", "")).startswith("disabled")]


def step_plan(catalog: str, room: str, warehouse_id: str = "") -> list[dict]:
    """The dry-run plan: steps 0-8 in order."""
    proom = partner_room(room)
    cmds = {
        0: [f"list rooms; delete {'|'.join(p + '*' for p in SWEEP_PREFIXES)} owned by run-as, older than window"],
        1: ["validate", "preflight", "plan --json", f"apply --plan-id <plan_id> (target dev, catalog {catalog})"],
        2: ["plan --json  (expect no actions)"],
        3: ["collaborator generate", f"kit.partner preflight/plan/apply on {proom}",
            f"collaborator review --room {proom} --asset {NOTEBOOK} --decision approve", "re-read etag"],
        4: [f"verify --room {room} --catalog {catalog} --target dev"],
        5: [f"run-notebook --room {room} --notebook {NOTEBOOK} --etag <approved etag>"],
        6: [f"copy-out --room {room} --to {catalog}.study_results"],
        7: [f"evidence --room {room} --warehouse-id {warehouse_id or '<none: system tables skipped>'} --json",
            f"status --room {room} --json"],
        8: [f"delete {room}", f"delete {proom}", "assert both are gone"],
    }
    return [{"step": n, "name": name, "what": what, "commands": cmds[n]} for n, name, what in STEPS]


# ------------------------------------------------------------------------------------------- cycle

class DevCycle:
    def __init__(self, w: Any, catalog: str, run_tag: str, sweep_hours: float = 6.0, warehouse_id: str = "",
                 manifest: Path = EXAMPLE_DIR / "cleanroom.yml",
                 partner_manifest: Path = EXAMPLE_DIR / "partner_a.collaborator.yml"):
        self.w = w
        self.catalog = catalog
        self.room = room_name(run_tag)
        self.proom = partner_room(self.room)
        self.sweep_hours = sweep_hours
        self.warehouse_id = warehouse_id or ""
        self.manifest = str(manifest)
        self.partner_manifest = str(partner_manifest)
        self.user = w.current_user.me().user_name
        ms = w.metastores.summary()
        self.vars = dev_vars(self.user, ms.global_metastore_id, w.get_workspace_id(), self.room)
        self.common = ["--manifest", self.manifest, "--target", "dev", "--catalog", catalog, *var_args(self.vars)]
        self.results: list[StepResult] = []
        self.state: dict[str, Any] = {}

    # ---- bookkeeping
    def _run(self, n: int, name: str, fn: Callable[[], dict | None], blocked_by: str = "") -> bool:
        if blocked_by:
            self.results.append(StepResult(n, name, "skipped", f"blocked: {blocked_by}"))
            return False
        t0 = time.monotonic()
        try:
            detail = fn() or {}
            status, reason = detail.pop("_status", "pass"), detail.pop("_reason", "")
        except Exception as e:  # recorded, never swallowed: the cycle exits non-zero
            import traceback

            traceback.print_exc()  # the full stack goes to the task log for diagnosis
            status, reason, detail = "fail", f"{type(e).__name__}: {e}", dict(getattr(e, "detail", {}) or {})
        self.results.append(StepResult(n, name, status, reason, detail, round(time.monotonic() - t0, 1)))
        print(f"[step {n} {name}] {status} {reason}")
        return status != "fail"

    def _cli(self, argv: list[str], ok=(0,)) -> tuple[int, Any]:
        rc, out = run_cli(argv)
        if rc not in ok:
            raise StepFailed(f"cleanroomsdk {argv[0]} exited {rc}")
        return rc, parse_json(out)

    # ---- steps
    def sweep(self) -> dict:
        rooms = [r.as_dict() for r in self.w.clean_rooms.list()]
        now_ms = int(time.time() * 1000)
        deleted = []
        for r in sweep_candidates(rooms, self.user, now_ms, self.sweep_hours, keep=self.room):
            print(f"sweep: deleting {r['name']} (created_at={r.get('created_at')})")
            self.w.clean_rooms.delete(r["name"])
            deleted.append(r["name"])
        return {"deleted": deleted, "scanned": len(rooms)}

    def create(self) -> dict:
        self._cli(["validate", *self.common, "--json"])
        self._cli(["preflight", *self.common, "--json"])
        _, plan = self._cli(["plan", *self.common, "--json"])
        plan_id = find_key(plan, "plan_id")
        if not plan_id:
            raise StepFailed("plan --json printed no plan_id")
        _, applied = self._cli(["apply", *self.common, "--plan-id", plan_id, "--json"])
        gate = find_key(applied, "approval")
        oc = find_key(applied, "output_catalog_status")
        self.state["output_catalog_skipped"] = oc == "skipped_quota"
        self.w.clean_rooms.get(self.room)  # the room exists
        return {"plan_id": plan_id, "gate": gate, "output_catalog_status": oc}

    def replan(self) -> dict:
        _, plan = self._cli(["plan", *self.common, "--json"])
        plan_dir = find_key(plan, "plan_dir")
        if not plan_dir:
            raise StepFailed("plan --json printed no plan_dir")
        doc = json.loads(Path(str(plan_dir), "plan.json").read_text())
        left = pending_actions(doc, self.state.get("output_catalog_skipped", False))
        if left:
            raise StepFailed(f"re-plan not a no-op: {len(left)} action(s): "
                             f"{[(a.get('op'), a.get('type'), a.get('name'), a.get('note')) for a in left]}")
        return {"actions": 0, "warnings": list(doc.get("warnings") or [])}

    def partner(self) -> dict:
        self._cli(["collaborator", "generate", *self.common])
        from cleanroomsdk.context import RunContext
        from cleanroomsdk.kit import partner as kit
        from cleanroomsdk.manifest import load_collaborator_manifest

        cm = load_collaborator_manifest(self.partner_manifest,
                                        {"room_name": self.room, "partner_a_principal": self.user},
                                        catalog=self.catalog)
        pctx = RunContext(target="dev", catalog=self.catalog, room=self.proom, client_factory=lambda: self.w)
        kit.collaborator_preflight(self.w, cm, self.proom, env="dev")
        pplan = kit.collaborator_plan(self.w, cm, self.proom, self.user, env="dev")
        kit.collaborator_apply(pctx, cm, self.proom, w=self.w, plan=pplan, author=self.user)
        self._cli(["collaborator", "review", "--room", self.proom, "--catalog", self.catalog,
                   "--asset", NOTEBOOK, "--decision", "approve", "--comment", "dev integration cycle"])
        from cleanroomsdk.runs.notebook import current_etag

        etag = current_etag(self.w, self.room, NOTEBOOK)
        if not etag:
            raise StepFailed(f"no etag for notebook {NOTEBOOK} after review")
        self.state["etag"] = etag
        return {"partner_room": self.proom, "etag": etag}

    def verify(self) -> dict:
        _, rep = self._cli(["verify", "--room", self.room, *self.common, "--json"])
        return {"report": rep}

    def run(self) -> dict:
        # overlap's only runner is partner_a, so the run is submitted from the partner-side securable
        # (creator-side submit: "Caller collaborator is not permitted to run this notebook", seen in a dev run)
        # --manifest merges the job's parameters; min_cell_size is also passed explicitly (an unbound
        # :min_cell_size failed the overlap run in a dev run)
        try:
            _, res = self._cli(["run-notebook", "--room", self.proom, "--notebook", NOTEBOOK,
                                "--etag", self.state["etag"], "--param", "min_cell_size=11",
                                "--wait-minutes", "60", *self.common, "--json"])
        except StepFailed as e:
            raise StepFailed(str(e), {"diagnostics": self.run_diagnostics()}) from e
        state = str(find_key(res, "result_state") or "")
        if "SUCCESS" not in state.upper():
            raise StepFailed(f"notebook run result_state={state!r}", {"diagnostics": self.run_diagnostics()})
        self.state["run"] = res
        return {"result_state": state, "run_id": find_key(res, "run_id")}

    def run_diagnostics(self) -> dict:
        """Task-run entries and the clean room run's error text, read before cleanup deletes the room."""
        from cleanroomsdk.runs.notebook import _output_error

        out: dict[str, Any] = {}
        for name in (self.proom, self.room):
            try:
                entries = [r.as_dict() for r in self.w.clean_room_task_runs.list(name, notebook_name=NOTEBOOK)]
            except Exception as e:  # noqa: BLE001 - diagnostics only
                out[name] = {"error": f"{type(e).__name__}: {e}"}
                continue
            for ent in entries:
                info = ent.get("collaborator_job_run_info") or {}
                crun = info.get("collaborator_task_run_id") or info.get("collaborator_job_run_id")
                if crun:
                    try:
                        ent["run_error"] = _output_error(self.w, crun)
                    except Exception as e:  # noqa: BLE001 - diagnostics only
                        ent["run_error"] = f"unavailable: {type(e).__name__}: {e}"
            out[name] = {"task_runs": entries}
        print(f"[step 5 diagnostics] {json.dumps(out, default=str)[:6000]}")
        return out

    def copy_out(self) -> dict:
        res = self.state.get("run") or {}
        argv = ["copy-out", "--room", self.room, "--to", f"{self.catalog}.study_results",
                "--etag", self.state.get("etag", ""), "--catalog", self.catalog, "--target", "dev", "--json"]
        oc, schema = find_key(res, "output_catalog"), find_key(res, "output_schema_name")
        argv += ["--from-catalog", str(oc or ""), "--from-schema", str(schema or "")]
        _, doc = self._cli(argv)
        if str(find_key(doc, "status") or "").lower() == "skipped":
            return {"_status": "skipped", "_reason": "catalog quota", "detail": find_key(doc, "reason")}
        return {"copied": find_key(doc, "tables")}

    def evidence(self) -> dict:
        # P1-7: without --warehouse-id the system tables are skipped (no SQL executor), so events.parquet
        # and audit.parquet were missing from every cycle before Build 2
        argv = ["evidence", "--room", self.room, *self.common, "--json"]
        if self.warehouse_id:
            argv += ["--warehouse-id", self.warehouse_id]
        _, pack = self._cli(argv)
        system = system_table_artifacts(pack)
        missing = missing_system_tables(system) if self.warehouse_id else []
        if missing:
            raise StepFailed(f"evidence: {', '.join(missing)} not present", {"system_tables": system})
        # status resolves the manifest too, so it needs the same --var values (A01 in a dev run)
        _, board = self._cli(["status", "--room", self.room, *self.common, "--json"])
        rows = board if isinstance(board, list) else (find_key(board, "collaborators") or [])
        row = next((x for x in rows if isinstance(x, dict) and x.get("alias") == PARTNER_ALIAS), None)
        if not row or not row.get("joined"):
            raise StepFailed(f"status board: {PARTNER_ALIAS} not joined")
        n = row.get("assets_contributed", row.get("assets"))
        n = len(n) if isinstance(n, list) else int(n or 0)
        if n < 1:
            raise StepFailed(f"status board: {PARTNER_ALIAS} contributed {n} assets")
        return {"partner_assets": n, "system_tables": system}

    def cleanup(self) -> dict:
        from databricks.sdk.errors import NotFound

        gone = {}
        for name in (self.proom, self.room):
            # Delete only rooms that exist: deleting a missing room returns PermissionDenied, not NotFound.
            try:
                self.w.clean_rooms.get(name)
            except NotFound:
                continue
            try:
                self.w.clean_rooms.delete(name)
            except NotFound:
                pass
        for name in (self.proom, self.room):
            try:
                self.w.clean_rooms.get(name)
                gone[name] = False
            except NotFound:
                gone[name] = True
        if not all(gone.values()):
            raise StepFailed(f"rooms still present after delete: {[k for k, v in gone.items() if not v]}")
        return {"deleted": list(gone)}

    # ---- driver
    def execute(self) -> list[StepResult]:
        try:
            self._run(0, "sweep", self.sweep)
            ok1 = self._run(1, "create", self.create)
            b = "" if ok1 else "step 1 failed"
            self._run(2, "replan", self.replan, b)
            ok3 = self._run(3, "partner", self.partner, b)
            self._run(4, "verify", self.verify, b)
            b5 = b or ("" if ok3 else "step 3 failed (no approved etag)")
            ok5 = self._run(5, "run", self.run, b5)
            self._run(6, "copy_out", self.copy_out, b5 or ("" if ok5 else "step 5 failed"))
            self._run(7, "evidence", self.evidence, b)
        finally:
            self._run(8, "cleanup", self.cleanup)
        return self.results


def write_result(w: Any, catalog: str, room: str, results: list[StepResult]) -> str:
    doc = {"room": room, "ok": not any(r.status == "fail" for r in results),
           "steps": [asdict(r) for r in results]}
    text = json.dumps(doc, indent=2, default=str)
    print(text)
    path = f"/Volumes/{catalog}/cleanrooms/runs/integration/{room}/cycle_result.json"
    w.files.upload(path, io.BytesIO(text.encode()), overwrite=True)
    print(f"cycle_result.json written to {path}")
    return path


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run_dev_cycle", description=__doc__.split("\n")[0])
    p.add_argument("--catalog", required=True,
                   help="environment catalog (required; the job passes ${var.catalog})")
    p.add_argument("--run-tag", default="local")
    p.add_argument("--sweep-hours", type=float, default=6.0)
    p.add_argument("--warehouse-id", default="",
                   help="SQL warehouse for evidence system tables (events.parquet, audit.parquet); step 7 "
                        "fails when it is set and either is skipped")
    p.add_argument("--dry-run", action="store_true", help="print the step plan; no API calls")
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    room = room_name(a.run_tag)
    if a.dry_run:
        print(json.dumps({"dry_run": True, "room": room, "catalog": a.catalog,
                          "warehouse_id": a.warehouse_id,
                          "steps": step_plan(a.catalog, room, a.warehouse_id)}, indent=2))
        return 0
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient()
    cycle = DevCycle(w, a.catalog, a.run_tag, a.sweep_hours, warehouse_id=a.warehouse_id)
    results = cycle.execute()
    write_result(w, a.catalog, cycle.room, results)
    return 1 if any(r.status == "fail" for r in results) else 0


if __name__ == "__main__":
    # Serverless spark_python_task fails the task on any SystemExit, even code 0 (a dev run:
    # all steps pass, task FAILED with "SystemExit: 0"), so exit only on failure.
    _rc = main()
    if _rc:
        sys.exit(_rc)
