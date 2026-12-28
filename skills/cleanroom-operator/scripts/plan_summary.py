#!/usr/bin/env python3
"""Summarize a cleanroomsdk plan for a human approver (cleanroom-operator skill).

Usage:
    plan_summary.py <plan.json>             # summarize a plan file from the run folder
    plan_summary.py -- <cleanroomsdk plan args>  # run `cleanroomsdk plan ... --json`, then summarize

Prints actions grouped by phase, destructive actions, fixed drift and the full plan_sha256 the approver
must quote. Exits with the plan command's exit code (or 0 for a file), so 20 still means fixed drift.
Standard library only. Calls nothing but the ``cleanroomsdk`` CLI.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _extract_plan(doc: object) -> dict:
    """Accept a plan dict, ``{"plan": {...}}``, ``{"plan_json"|"plan_path": <file>}``, or the
    ``cleanroomsdk plan --json`` payload, whose ``actions`` is a count and whose ``plan_dir`` holds plan.json."""
    if isinstance(doc, dict):
        if isinstance(doc.get("actions"), list) and "plan_sha256" in doc:
            return doc
        if isinstance(doc.get("plan"), dict):
            return doc["plan"]
        for key in ("plan_json", "plan_path"):
            if isinstance(doc.get(key), str):
                return json.loads(Path(doc[key]).read_text())
        if isinstance(doc.get("plan_dir"), str):
            plan = json.loads((Path(doc["plan_dir"]) / "plan.json").read_text())
            if doc.get("plan_sha256") and plan.get("plan_sha256") != doc["plan_sha256"]:
                raise ValueError(f"plan.json in {doc['plan_dir']} does not match the CLI plan_sha256")
            return plan
    raise ValueError("output is not a cleanroomsdk plan (no actions / plan_sha256)")


def summarize(plan: dict) -> str:
    """Render the approver-facing summary of a plan dict (plan.json shape, L300 §3.3)."""
    actions = list(plan.get("actions") or [])
    drift = list(plan.get("fixed_drift") or [])
    lines = [
        f"room: {plan.get('room')}  target: {plan.get('target')}  plan_id: {plan.get('plan_id')}",
        f"author: {plan.get('author')}  room_exists: {plan.get('room_exists')}  "
        f"allow_destructive: {plan.get('allow_destructive')}",
        f"plan_sha256: {plan.get('plan_sha256')}",
    ]
    if not actions and not drift:
        lines.append("No changes: the room already matches the manifest.")
    phases: dict[str, list[dict]] = {}
    for a in actions:
        phase = a.get("phase")
        phases.setdefault("-" if phase is None or phase == "" else str(phase), []).append(a)
    for phase, items in phases.items():
        lines.append(f"phase {phase}: {len(items)} action(s)")
        for a in items:
            mark = "  [DESTRUCTIVE]" if a.get("destructive") else ""
            lines.append(f"  {a.get('seq')}. {a.get('op')} {a.get('type')} {a.get('name')}{mark}")
    destructive = [a for a in actions if a.get("destructive")]
    if destructive:
        lines.append(f"destructive actions: {len(destructive)} (applied only with allow_destructive)")
    if drift:
        lines.append("FIXED DRIFT (exit 20): these settings cannot change after create. Revert the manifest or "
                     "create a new room; applying will not fix them.")
        for d in drift:
            lines.append(f"  {d.get('path')}: desired={d.get('desired')!r} live={d.get('live')!r}")
    for w in plan.get("warnings") or []:
        lines.append(f"warning: {w}")
    lines.append("To approve, an approver from approval.approvers must state this exact plan_sha256.")
    return "\n".join(lines)


def run_plan(args: list[str]) -> tuple[int, str]:
    """Run ``cleanroomsdk plan <args> --json``; return (exit code, stdout)."""
    cmd = ["cleanroomsdk", "plan", *args]
    if "--json" not in args:
        cmd.append("--json")
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if proc.stderr:
        print(proc.stderr, file=sys.stderr, end="")
    return proc.returncode, proc.stdout


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--"]:
        code, out = run_plan(argv[1:])
        if not out.strip():
            return code
    elif len(argv) == 1:
        code, out = 0, Path(argv[0]).read_text()
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(summarize(_extract_plan(json.loads(out))))
    return code


if __name__ == "__main__":
    sys.exit(main())
