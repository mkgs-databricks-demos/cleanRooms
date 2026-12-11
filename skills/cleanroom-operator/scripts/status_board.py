#!/usr/bin/env python3
"""Show the collaborator status board (cleanroom-operator skill).

Usage:
    status_board.py -- --room <room> --manifest <cleanroom.yml> --catalog <catalog> [--target dev] [--var K=V]
    status_board.py <status.json>     # format saved `cleanroomsdk status --json` output

Runs `cleanroomsdk status ... --json` (session 13 contract: a JSON list of collaborator rows) and prints a
table plus one line of follow-ups per collaborator. Standard library only. Calls nothing but the
``cleanroomsdk`` CLI.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _yn(v: object) -> str:
    return "yes" if v else "no"


def render(rows: list[dict]) -> str:
    """Render status rows as a markdown table followed by follow-up notes."""
    lines = ["| Alias | Role | Invited | Joined | Assets contributed | CSP mismatch | Pending reviews |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    notes: list[str] = []
    for r in rows:
        pending = list(r.get("pending_reviews") or [])
        lines.append(f"| {r.get('alias')} | {r.get('role')} | {_yn(r.get('invited'))} | {_yn(r.get('joined'))} "
                     f"| {r.get('assets_contributed', 0)} | {_yn(r.get('csp_mismatch'))} | {', '.join(pending) or '-'} |")
        if r.get("invited") and not r.get("joined"):
            notes.append(f"{r.get('alias')}: not observed as joined yet (no contributed assets); the partner runs "
                         f"the collaborator kit.")
        if r.get("csp_mismatch"):
            notes.append(f"{r.get('alias')}: CSP_MISMATCH, the room is restricted for this metastore; the workspace "
                         f"compliance profile must match the room's.")
        if pending:
            notes.append(f"{r.get('alias')}: notebooks waiting for this collaborator's review: {', '.join(pending)}.")
    if not rows:
        notes.append("No collaborators reported.")
    return "\n".join(lines + [""] + notes) if notes else "\n".join(lines)


def run_status(args: list[str]) -> tuple[int, str]:
    """Run ``cleanroomsdk status <args> --json``; return (exit code, stdout)."""
    cmd = ["cleanroomsdk", "status", *args]
    if "--json" not in args:
        cmd.append("--json")
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if proc.stderr:
        print(proc.stderr, file=sys.stderr, end="")
    return proc.returncode, proc.stdout


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--"]:
        code, out = run_status(argv[1:])
        if code != 0 or not out.strip():
            return code
    elif len(argv) == 1:
        code, out = 0, Path(argv[0]).read_text()
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(render(json.loads(out)))
    return code


if __name__ == "__main__":
    sys.exit(main())
