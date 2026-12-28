#!/usr/bin/env python3
"""Explain an exit code of the wheel CLI in plain language (cleanroom-operator skill).

Usage:
    explain_exit.py <code>              # explain a code you already have
    explain_exit.py -- <command> [args]  # run `cleanroomsdk <command> [args]`, then explain its exit code

Standard library only. Calls nothing but the ``cleanroomsdk`` CLI.
"""
from __future__ import annotations

import subprocess
import sys

# Mirrors cleanroomsdk.errors.ExitCode (L200 index, shared conventions).
EXIT_CODES: dict[int, tuple[str, str]] = {
    0: ("OK", "Done. Summarize the result."),
    10: ("validation", "The manifest, an input or the evidence folder is wrong. List the findings and fix them; "
                       "retrying unchanged will fail again."),
    20: ("fixed drift", "A setting that cannot change after create (name, type, package provider, cloud, region, "
                        "egress, collaborators) differs from live. Revert the manifest to the live value or create a "
                        "new room under a new name. Never 'fix' it by applying."),
    30: ("approval", "No valid approval for this exact plan (missing, expired, wrong plan_sha256, self-approval or "
                     "stale live state). Name who can approve from approval.approvers; re-plan if the live state "
                     "changed. Never approve on the approver's behalf."),
    40: ("retryable remote", "A transient API or permission error. Retry once; if it repeats, show the error and its "
                             "fix hint (permission gaps are fixed by an admin). Do not retry when the text says the "
                             "caller is not permitted (for example 'Caller collaborator is not permitted to run this "
                             "notebook'): that is a room rule, not a transient error."),
    50: ("partial apply", "Some actions were applied before a failure. Fix the cause, then re-run the same apply: it "
                          "resumes from run_record.json."),
}


def explain(code: int) -> str:
    """Return a one-paragraph explanation of ``code``."""
    if code in EXIT_CODES:
        name, advice = EXIT_CODES[code]
        return f"exit {code} ({name}): {advice}"
    return f"exit {code} (unexpected): not an exit code of the wheel CLI. Show stderr and stop."


def run_cli(args: list[str]) -> int:
    """Run ``cleanroomsdk <args>`` and return its exit code (output passes through)."""
    return subprocess.run(["cleanroomsdk", *args], check=False).returncode


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--"]:
        code = run_cli(argv[1:])
    elif len(argv) == 1 and argv[0].lstrip("-").isdigit():
        code = int(argv[0])
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(explain(code))
    return 0


if __name__ == "__main__":
    sys.exit(main())
