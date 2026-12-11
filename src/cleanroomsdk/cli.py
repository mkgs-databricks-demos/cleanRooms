"""cleanroomsdk command-line entry point (L100 §5, L300 §6, decision D1).

Commands owned here: `validate` (offline), `preflight`, `plan`, `approve`, `apply`. The other Build 1
command groups are registered through the shared `register(subparsers)` contract of their own modules:
`evidence` + `status` (`cleanroomsdk.evidence.cli`), `copy-out` + `run-notebook` (`cleanroomsdk.runs.cli`),
`collaborator` (`cleanroomsdk.kit.cli`) and `verify` (`cleanroomsdk.verify.cli`). This module never
re-implements them; it imports each module lazily when the parser is built.

Run artifacts live in the room's volume (`RunContext` paths). `--local-root DIR` maps those `/Volumes/...`
paths under a local directory instead, for offline use and tests.

Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply.
"""
from __future__ import annotations
import argparse
import importlib
import json
import sys
from typing import Any, Callable

from . import __version__
from .errors import CleanRoomSdkError, ExitCode
from .manifest import load_manifest, validate
from .manifest.rules import has_blocking

TARGETS = ["dev", "tst", "uat", "prd"]

# Command-group modules that expose `register(subparsers)`, in help order.
REGISTRAR_MODULES = (
    "cleanroomsdk.verify.cli",     # verify (session 15)
    "cleanroomsdk.evidence.cli",   # evidence, status (session 13)
    "cleanroomsdk.runs.cli",       # copy-out, run-notebook (session 14)
    "cleanroomsdk.kit.cli",        # collaborator (session 12)
)

PREFLIGHT_JSON = "preflight_report.json"
PREFLIGHT_MD = "preflight_report.md"


def _parse_vars(pairs: list[str]) -> dict:
    out = {}
    for p in pairs or []:
        if "=" not in p:
            raise SystemExit(f"--var expects key=value, got '{p}'")
        k, v = p.split("=", 1)
        out[k] = int(v) if v.isdigit() else v
    return out


def _common(p: argparse.ArgumentParser):
    p.add_argument("--manifest", "-m", required=True)
    p.add_argument("--target", "-t", default="dev", choices=TARGETS)
    p.add_argument("--catalog", help="defaults to <target>_cleanrooms")
    p.add_argument("--var", action="append", default=[], metavar="KEY=VALUE")
    p.add_argument("--json", action="store_true", help="machine-readable output")


def _live(p: argparse.ArgumentParser):
    """Options shared by the commands that read or write run artifacts."""
    _common(p)
    p.add_argument("--run-id", help="run id for the run folder (default: a new run id)")
    p.add_argument("--local-root", metavar="DIR",
                   help="store run artifacts under DIR instead of the UC volume (offline use and tests)")


# ------------------------------------------------------------------------------------ shared helpers
# Module-level so unit tests can monkeypatch them; no handler creates a client or a store directly.

def workspace_client():
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def make_store(a, w_factory: Callable[[], Any]):
    """FileStore for run artifacts: local (`--local-root`) or the UC volume via the Files API."""
    from .approval import LocalFileStore, VolumeFileStore

    root = getattr(a, "local_root", None)
    return LocalFileStore(root) if root else VolumeFileStore(w_factory())


def _load(a):
    return load_manifest(a.manifest, _parse_vars(a.var), env=a.target, catalog=a.catalog)


def _catalog(a) -> str:
    return a.catalog or f"{a.target}_cleanrooms"


def _context(a, room: str, w_factory: Callable[[], Any]):
    from .context import RunContext

    kw = {"run_id": a.run_id} if getattr(a, "run_id", None) else {}
    return RunContext(target=a.target, catalog=_catalog(a), room=room, client_factory=w_factory, **kw)


def _me(w) -> str:
    me = w.current_user.me()
    return me.user_name or me.application_id or ""


def _emit(a, payload: dict, lines: list[str]) -> None:
    if a.json:
        print(json.dumps(payload, indent=2, sort_keys=True, default=str))
    else:
        for line in lines:
            print(line)


def _read_plan(store, ctx, plan_id: str):
    from .room.plan import PLAN_JSON, Plan

    path = f"{ctx.plans_path(plan_id)}/{PLAN_JSON}"
    text = store.read_text(path)
    if text is None:
        raise CleanRoomSdkError(f"plan {plan_id!r} not found at {path}; run `cleanroomsdk plan` first")
    try:
        return Plan.from_json(text)
    except (ValueError, KeyError) as e:
        raise CleanRoomSdkError(f"plan {path} is not a valid plan.json: {e}") from e


def cmd_validate(a) -> int:
    m = load_manifest(a.manifest, _parse_vars(a.var), env=a.target, catalog=a.catalog)
    findings = validate(m)
    blocking = has_blocking(findings)
    if a.json:
        print(json.dumps({"manifest": m.source, "sha256": m.sha256, "room": m.name, "ok": not blocking,
                          "findings": [f.__dict__ | {"severity": f.severity.value} for f in findings]}, indent=2))
    else:
        print(f"manifest {m.source}  room={m.name}  type={m.type}  parties={len(m.aliases)}  sha256={m.sha256[:12]}")
        print("fixed after create: name, type, package_provider, cloud, region, egress, collaborators")
        for f in findings:
            print("  " + str(f))
        print("OK" if not blocking else "FAILED")
    return int(ExitCode.VALIDATION if blocking else ExitCode.OK)


def cmd_preflight(a, *, client_factory: Callable[[], Any] | None = None) -> int:
    """A05 + P01–P09 against the live workspace; writes preflight_report.json/.md to the run folder."""
    from .manifest.preflight import PreflightOptions, has_errors, render_report, run_preflight

    wf = client_factory or workspace_client
    m = _load(a)
    ctx = _context(a, m.name, wf)
    findings = run_preflight(ctx, m, PreflightOptions(principal=a.principal))
    report, md = render_report(findings)
    store = make_store(a, wf)
    paths = [f"{ctx.run_dir}/{PREFLIGHT_JSON}", f"{ctx.run_dir}/{PREFLIGHT_MD}"]
    store.write_text(paths[0], json.dumps(report, indent=2, sort_keys=True) + "\n")
    store.write_text(paths[1], md)
    _emit(a, report | {"run_id": ctx.run_id, "report_paths": paths},
          [md.rstrip("\n"), "", f"wrote {paths[0]}", f"wrote {paths[1]}"])
    return int(ExitCode.VALIDATION if has_errors(findings) else ExitCode.OK)


def cmd_plan(a, *, client_factory: Callable[[], Any] | None = None) -> int:
    """Diff the manifest against the live room (or `--snapshot FILE`, offline) and write plan.json/plan.md.

    Exit 20 when the room has fixed-setting drift (the plan is still written so the diff can be read)."""
    from .room.diff import compute_plan
    from .room.plan import write_plan
    from .room.snapshot import LiveSnapshot

    wf = client_factory or workspace_client
    m = _load(a)
    ctx = _context(a, m.name, wf)
    offline = bool(a.snapshot)
    if offline:
        with open(a.snapshot, encoding="utf-8") as fh:
            snap = LiveSnapshot.from_dict(json.load(fh))
    else:
        snap = LiveSnapshot.read(ctx.w, m.name)
    author = a.author or (None if offline else _me(ctx.w))
    if not author:
        raise CleanRoomSdkError("--author is required with --snapshot (offline mode has no current user)")
    gmid = a.creator_global_metastore_id
    if not gmid and not offline:
        gmid = ctx.w.metastores.summary().global_metastore_id
    plan = compute_plan(m, snap, author, a.allow_destructive, creator_global_metastore_id=gmid, target=a.target)
    store = make_store(a, wf)
    folder = ctx.plans_path(plan.plan_id)
    payload = {"plan_id": plan.plan_id, "plan_sha256": plan.plan_sha256, "room": plan.room,
               "target": plan.target, "room_exists": plan.room_exists, "actions": len(plan.actions),
               "destructive_actions": len(plan.destructive_actions), "fixed_drift": list(plan.fixed_drift),
               "noop": plan.is_noop, "plan_dir": folder}
    try:
        write_plan(plan, lambda name, text: store.write_text(f"{folder}/{name}", text))
    finally:
        _emit(a, payload, [f"plan {plan.plan_id}  room={plan.room}  actions={len(plan.actions)}  "
                           f"destructive={len(plan.destructive_actions)}  fixed_drift={len(plan.fixed_drift)}",
                           f"plan_sha256={plan.plan_sha256}", f"wrote {folder}/plan.json and plan.md",
                           "no changes" if plan.is_noop else "review plan.md, then approve"])
    return int(ExitCode.OK)


def cmd_approve(a, *, client_factory: Callable[[], Any] | None = None) -> int:
    """Offline approval (D1): write approval.json for `--plan-id` as the current user."""
    from .approval import FileApprovalProvider

    wf = client_factory or workspace_client
    m = _load(a)
    ctx = _context(a, m.name, wf)
    store = make_store(a, wf)
    plan = _read_plan(store, ctx, a.plan_id)
    approver = a.approver or _me(ctx.w)
    provider = FileApprovalProvider(store, ctx.catalog, room=plan.room, target=a.target, approvers=m.approvers)
    rec = provider.write(plan, approver, a.comment, a.allow_destructive)
    path = provider.path_for(plan)
    _emit(a, rec | {"approval_path": path},
          [f"approved plan {plan.plan_id} (sha256 {plan.plan_sha256[:12]}) as {approver}", f"wrote {path}",
           "the gate re-checks approvers, hash, staleness and time-to-live at apply"])
    return int(ExitCode.OK)


def _triggering_principal(a, w) -> str:
    """D1: the approver on the job-parameter path is the principal that triggered the job run."""
    if a.triggering_principal:
        return a.triggering_principal
    if a.job_run_id:
        run = w.jobs.get_run(int(a.job_run_id))
        if run.creator_user_name:
            return run.creator_user_name
    return _me(w)


def cmd_apply(a, *, client_factory: Callable[[], Any] | None = None) -> int:
    """Approval gate, then the apply executor. Exit 30 when neither `--approved-plan-sha256` nor
    approval.json approves the plan; 20/40/50 from the executor."""
    from .approval import FileApprovalProvider, GatePolicy
    from .room.apply import RUN_RECORD, apply_plan
    from .room.snapshot import LiveSnapshot

    wf = client_factory or workspace_client
    m = _load(a)
    ctx = _context(a, m.name, wf)
    store = make_store(a, wf)
    plan = _read_plan(store, ctx, a.plan_id)
    resume = None
    if a.resume_from_run_id:
        path = f"{ctx.runs_path(a.resume_from_run_id)}/{RUN_RECORD}"
        text = store.read_text(path)
        if text is None:
            raise CleanRoomSdkError(f"--resume-from-run-id: no run record at {path}")
        resume = json.loads(text)
    w = ctx.w
    provider = FileApprovalProvider(store, ctx.catalog, room=plan.room, target=a.target, approvers=m.approvers)
    live_sha = LiveSnapshot.read(w, plan.room).sha256()
    # On a resume the room is in the state the partial run left it in; the executor accepts that
    # recorded hash, so the gate's staleness check does too (only for the same plan).
    if resume and resume.get("plan_sha256") == plan.plan_sha256 and resume.get("live_snapshot_sha256_after"):
        if live_sha == resume["live_snapshot_sha256_after"]:
            live_sha = plan.live_snapshot_sha256
    principal = _triggering_principal(a, w) if a.approved_plan_sha256 else None
    gate = provider.check(plan, live_sha, GatePolicy.from_manifest(m), principal,
                          approved_plan_sha256=a.approved_plan_sha256, allow_destructive=a.allow_destructive,
                          job_run_id=a.job_run_id)
    result = apply_plan(ctx, plan, gate, w, manifest=m, resume_from=resume, store=store)
    _emit(a, result.to_dict(), [f"apply {result.status}  run={result.run_id}  plan={result.plan_id}  "
                                f"approval={gate.approval}  counts={result.counts()}",
                                f"output_catalog={result.output_catalog_status}",
                                f"run record {result.record_path}"])
    return int(result.exit_code)


def _register_groups(sub, modules=None) -> list[str]:
    """Call `register(sub)` of each command-group module (default `REGISTRAR_MODULES`). A module that is
    not part of this install (its own import is missing) is reported and skipped; any other import error
    propagates."""
    missing = []
    for name in REGISTRAR_MODULES if modules is None else modules:
        try:
            mod = importlib.import_module(name)
        except ModuleNotFoundError as e:
            if e.name and (name == e.name or name.startswith(e.name + ".")):
                missing.append(name)
                continue
            raise
        register = getattr(mod, "register", None)
        if not callable(register):
            raise TypeError(f"{name} does not expose register(subparsers) (CLI contract, plan 08)")
        register(sub)
    return missing


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cleanroomsdk", description="Deterministic Databricks Clean Rooms deployment")
    p.add_argument("--version", action="version", version=f"cleanroomsdk {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="schema + rules A01–A15 (offline)")
    _common(v)
    v.set_defaults(func=cmd_validate)

    pf = sub.add_parser("preflight", help="live checks A05, P01–P09; writes preflight_report.json/.md")
    _live(pf)
    pf.add_argument("--principal", help="principal whose CREATE CLEAN ROOM is checked (default: caller)")
    pf.set_defaults(func=cmd_preflight)

    pl = sub.add_parser("plan", help="diff manifest vs live room; writes plan.json/plan.md (exit 20 on fixed drift)")
    _live(pl)
    pl.add_argument("--snapshot", metavar="FILE", help="offline: diff against this LiveSnapshot JSON")
    pl.add_argument("--author", help="plan author (default: current user; required with --snapshot)")
    pl.add_argument("--creator-global-metastore-id", help="cloud:region:uuid (default: metastores.summary())")
    pl.add_argument("--allow-destructive", action="store_true")
    pl.set_defaults(func=cmd_plan)

    ap = sub.add_parser("approve", help="offline approval: write approval.json for a plan as the current user")
    _live(ap)
    ap.add_argument("--plan-id", required=True)
    ap.add_argument("--comment")
    ap.add_argument("--allow-destructive", action="store_true")
    ap.add_argument("--approver", help=argparse.SUPPRESS)  # offline/tests only; default current_user.me()
    ap.set_defaults(func=cmd_approve)

    ay = sub.add_parser("apply", help="approval gate, then ordered idempotent apply of a plan")
    _live(ay)
    ay.add_argument("--plan-id", required=True)
    ay.add_argument("--approved-plan-sha256", default="",
                    help="D1 job parameter: approve on run 2 as the triggering principal")
    ay.add_argument("--allow-destructive", action="store_true")
    ay.add_argument("--job-run-id", help="job run id (recorded; resolves the triggering principal)")
    ay.add_argument("--triggering-principal", help="override the triggering principal (default: from --job-run-id)")
    ay.add_argument("--resume-from-run-id", help="resume a partial apply from that run's run_record.json")
    ay.set_defaults(func=cmd_apply)

    missing = _register_groups(sub)
    if missing:
        p.epilog = "command groups not installed: " + ", ".join(missing)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except CleanRoomSdkError as e:
        print(f"error: {e}", file=sys.stderr)
        for f in getattr(e, "findings", []):
            print(f"  {f}", file=sys.stderr)
        return int(e.exit_code)


if __name__ == "__main__":
    sys.exit(main())
