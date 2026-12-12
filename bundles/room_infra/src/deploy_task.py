"""Task driver for the cleanroomsdk_deploy job (Bundle 1, D1). One phase per job task.

Phases: preflight -> plan -> approval_gate -> create_room -> share_assets -> governance -> kits -> evidence.
Every phase calls the cleanroomsdk CLI in-process (plan 08 contract) and exits with its exit code
(0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply).

D1: run 1 writes the plan and stops at approval_gate with exit 30. Run 2 passes
`approved_plan_sha256`; the triggering principal of *this* run (Jobs API `creator_user_name`) is the
approver and must be in `approval.approvers` (and not the planner with separation of duties); the
gate then writes approval.json itself as evidence. The dev policy (`required: false`) skips the gate.
The plan id is handed from `plan` to later tasks through `runs/job-<job run id>/plan_ref.json` under
the room folder. Run 2 re-plans (new plan id, same plan_sha256), so the planner used for separation of
duties is recorded once per plan hash in `plans/by-sha256/<plan_sha256>.json`: the triggering principal
of the first run that produced that plan (normally run 1). No LLM/agent calls (deterministic).

Matthew Giglia | Field Engineering - cleanroomsdk Build 1 session 09 - 2026-12-09
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from datetime import datetime, timezone

PHASES = ("preflight", "plan", "approval_gate", "create_room", "share_assets", "governance", "kits", "evidence")
APPROVAL = 30


def parse_vars(text: str) -> list[str]:
    """`k=v,k2=v2` -> ['--var', 'k=v', '--var', 'k2=v2'] (empty -> [])."""
    out: list[str] = []
    for pair in [p.strip() for p in (text or "").split(",") if p.strip()]:
        if "=" not in pair:
            raise SystemExit(f"--vars expects k=v pairs, got {pair!r}")
        out += ["--var", pair]
    return out


def run_cli(argv: list[str]) -> tuple[int, str]:
    """Run `cleanroomsdk <argv>` in-process; returns (exit code, captured stdout). Stdout is echoed."""
    from cleanroomsdk.cli import main

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            rc = main(argv)
        except SystemExit as e:  # argparse errors
            rc = e.code if isinstance(e.code, int) else 2
    out = buf.getvalue()
    print(out, end="")
    return int(rc or 0), out


def parse_json(out: str) -> dict:
    """Last JSON object printed by a `--json` command ({} when none)."""
    start = out.find("{")
    while start != -1:
        try:
            return json.loads(out[start:])
        except json.JSONDecodeError:
            start = out.find("{", start + 1)
    return {}


def find_key(d, key: str):
    """First value of `key` at any depth of a JSON document."""
    if isinstance(d, dict):
        if key in d:
            return d[key]
        for v in d.values():
            hit = find_key(v, key)
            if hit is not None:
                return hit
    elif isinstance(d, list):
        for v in d:
            hit = find_key(v, key)
            if hit is not None:
                return hit
    return None


def _w():
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def _ref_path(catalog: str, room: str, job_run_id: str) -> str:
    from cleanroomsdk.context import VOLUME_SCHEMA

    return f"/Volumes/{catalog}/{VOLUME_SCHEMA}/{room}/runs/job-{job_run_id}/plan_ref.json"


def write_ref(w, path: str, ref: dict) -> None:
    w.files.upload(path, io.BytesIO(json.dumps(ref, indent=2, sort_keys=True).encode()), overwrite=True)


def read_ref(w, path: str) -> dict:
    return json.loads(w.files.download(path).contents.read().decode())


def triggering_principal(w, job_run_id: str) -> str:
    """D1: the principal that triggered this job run."""
    return w.jobs.get_run(int(job_run_id)).creator_user_name or ""


def _planner_path(catalog: str, room: str, plan_sha256: str) -> str:
    from cleanroomsdk.context import VOLUME_SCHEMA

    return f"/Volumes/{catalog}/{VOLUME_SCHEMA}/{room}/plans/by-sha256/{plan_sha256}.json"


def record_planner(w, path: str, rec: dict) -> dict:
    """Keep the first planner of a plan hash: return the existing record, or write ``rec`` and return it.

    Run 1 writes it; run 2 re-plans the same content and must not replace run 1's planner, or the
    approver of run 2 would always be "the planner" and separation of duties could never pass.
    """
    from databricks.sdk.errors import NotFound

    try:
        return read_ref(w, path)
    except NotFound:
        write_ref(w, path, rec)
        return rec


def gate(a, manifest, ref: dict, w) -> int:
    """approval_gate phase. Returns 0 (not required / approved) or 30."""
    policy = manifest.approval
    if not getattr(policy, "required", True):
        print(f"approval not required on target {a.target} (policy)")
        return 0
    sha = (a.approved_plan_sha256 or "").strip()
    if not sha:
        print("approval_gate: no approved_plan_sha256 job parameter; the apply step reads approval.json "
              "(cleanroomsdk approve). Re-run with approved_plan_sha256 to approve as the triggering principal.")
        return 0 if ref.get("approval_file") else APPROVAL
    if sha != ref.get("plan_sha256"):
        print(f"approval_gate: approved_plan_sha256 {sha[:12]} does not match plan {str(ref.get('plan_sha256'))[:12]}")
        return APPROVAL
    approver = triggering_principal(w, a.job_run_id)
    approvers = tuple(manifest.approvers)
    if approver not in approvers:
        print(f"approval_gate: triggering principal {approver!r} is not in approval.approvers")
        return APPROVAL
    if getattr(policy, "separation_of_duties", False):
        planner = str(ref.get("planner") or "").strip()
        if not planner:
            print("approval_gate: separation of duties is on but the plan has no recorded planner")
            return APPROVAL
        if approver.casefold() == planner.casefold():
            print(f"approval_gate: separation of duties - {approver} planned this plan "
                  f"(job run {ref.get('planner_job_run_id')}) and cannot approve it")
            return APPROVAL
    if not ref.get("plan_path"):
        # fail closed: without plan.json the TTL and staleness fields (created_at, live_snapshot_sha256)
        # are unknown, so the approval record would not be evidence of the reviewed plan
        print("approval_gate: plan_ref.json has no plan_path; cannot record the approval")
        return APPROVAL
    from cleanroomsdk.approval.file_provider import VolumeFileStore, approval_path, record_job_parameter_approval

    path = approval_path(a.catalog, manifest.name, ref["plan_id"])
    plan = json.loads(w.files.download(ref["plan_path"]).contents.read().decode())
    record_job_parameter_approval(VolumeFileStore(w), path, plan, room=manifest.name, target=a.target,
                                  approver=approver, approvers=approvers, allow_destructive=a.allow_destructive,
                                  job_run_id=a.job_run_id, now=datetime.now(timezone.utc))
    print(f"approval_gate: approved by {approver} via job parameter; approval.json written to {path}")
    return 0


def volume_grants(w, manifest, catalog: str, run_as: str) -> None:
    """D3: approvers WRITE (and READ) on approvals/; the run-as identity READ only. Runtime grants."""
    from databricks.sdk.service.catalog import PermissionsChange, Privilege

    from cleanroomsdk.context import VOLUME_SCHEMA

    changes = [PermissionsChange(principal=p, add=[Privilege.READ_VOLUME, Privilege.WRITE_VOLUME])
               for p in manifest.approvers if p != run_as]
    if run_as:
        changes.append(PermissionsChange(principal=run_as, add=[Privilege.READ_VOLUME]))
    if changes:
        w.grants.update(securable_type="volume", full_name=f"{catalog}.{VOLUME_SCHEMA}.approvals", changes=changes)
    print(f"governance: approvals volume grants for {len(changes)} principal(s)")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="deploy_task")
    p.add_argument("--phase", required=True, choices=PHASES)
    p.add_argument("--manifest", required=True)
    p.add_argument("--target", default="dev")
    p.add_argument("--catalog", required=True)
    p.add_argument("--vars", default="")
    p.add_argument("--job-run-id", required=True)
    p.add_argument("--approved-plan-sha256", default="")
    p.add_argument("--allow-destructive", default="false", type=lambda s: str(s).lower() in ("1", "true", "yes"))
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    from cleanroomsdk.manifest import load_manifest

    var_args = parse_vars(a.vars)
    var_map = dict(v.split("=", 1) for v in var_args[1::2])
    manifest = load_manifest(a.manifest, var_map, env=a.target, catalog=a.catalog)
    common = ["--manifest", a.manifest, "--target", a.target, "--catalog", a.catalog, *var_args]
    w = _w()
    ref_path = _ref_path(a.catalog, manifest.name, a.job_run_id)

    if a.phase == "preflight":
        return run_cli(["preflight", *common])[0]
    if a.phase == "plan":
        rc, out = run_cli(["plan", *common, "--json"])
        doc = parse_json(out)
        plan_dir = find_key(doc, "plan_dir")  # `plan --json` emits plan_dir; plan.json is inside it
        ref = {"plan_id": find_key(doc, "plan_id"), "plan_sha256": find_key(doc, "plan_sha256"),
               "plan_path": f"{plan_dir}/plan.json" if plan_dir else None,
               "job_run_id": a.job_run_id, "exit_code": rc}
        if rc == 0:
            # D1 separation of duties: the planner is the human or SP who triggered the planning run,
            # not the job's run-as identity (which is the same principal for every run)
            first = record_planner(w, _planner_path(a.catalog, manifest.name, ref["plan_sha256"]),
                                   {"planner": triggering_principal(w, a.job_run_id), "job_run_id": a.job_run_id,
                                    "plan_id": ref["plan_id"], "plan_sha256": ref["plan_sha256"]})
            ref["planner"], ref["planner_job_run_id"] = first.get("planner"), first.get("job_run_id")
            write_ref(w, ref_path, ref)
            print(f"plan {ref['plan_id']} sha256={ref['plan_sha256']}; approve run 2 with approved_plan_sha256")
        return rc
    ref = read_ref(w, ref_path)
    if a.phase == "approval_gate":
        return gate(a, manifest, ref, w)
    if a.phase == "create_room":
        argv = ["apply", *common, "--plan-id", ref["plan_id"], "--json"]
        if a.approved_plan_sha256:
            argv += ["--approved-plan-sha256", a.approved_plan_sha256]
        if a.allow_destructive:
            argv.append("--allow-destructive")
        return run_cli(argv)[0]
    if a.phase == "share_assets":
        from cleanroomsdk.assets import wait_active

        for asset_type, name in manifest_asset_keys(manifest):
            wait_active(w, manifest.name, asset_type, name)
        print(f"share_assets: {len(manifest.assets)} manifest asset(s) ACTIVE")
        return 0
    if a.phase == "governance":
        volume_grants(w, manifest, a.catalog, w.current_user.me().user_name)
        return 0
    if a.phase == "kits":
        return run_cli(["collaborator", "generate", *common])[0]
    return run_cli(["evidence", "--room", manifest.name, *common, "--plan-id", ref["plan_id"]])[0]


def manifest_asset_keys(manifest) -> list[tuple]:
    """``(asset_type, name)`` of every manifest asset, in add order. Only names are needed to wait for the
    assets, so notebooks are not exported (deploy run 187031066407525: share_assets failed with
    "build_assets needs a notebook_exporter for notebook assets")."""
    from cleanroomsdk.builders import build_assets

    return [(x.asset_type, x.name) for x in build_assets(manifest, notebook_exporter=lambda _path: "")]


def entrypoint(argv: list[str] | None = None) -> None:
    """Serverless spark_python_task fails the task on any SystemExit, even code 0 (deploy run
    733004480964290: preflight PASS, task FAILED with "SystemExit: 0"), so exit only on a non-zero code."""
    rc = main(argv)
    if rc:
        sys.exit(rc)


if __name__ == "__main__":
    entrypoint()
