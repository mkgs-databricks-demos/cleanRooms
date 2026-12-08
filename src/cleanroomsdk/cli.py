"""cleanroomsdk command-line entry point.

Build 1 S1 implements `validate`. Other commands are wired with their final arguments and exit
with a clear message until their session lands (S3 plan, S4 approve/apply, S5 preflight).
"""
from __future__ import annotations
import argparse
import json
import sys

from . import __version__
from .errors import CleanRoomSdkError, ExitCode
from .manifest import load_manifest, validate
from .manifest.rules import has_blocking

_PENDING = {"preflight": "S5", "plan": "S3", "approve": "S4", "apply": "S4", "verify": "Build 2",
            "evidence": "Build 2", "copy-out": "Build 2", "collaborator": "Build 2"}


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
    p.add_argument("--target", "-t", default="dev", choices=["dev", "tst", "uat", "prd"])
    p.add_argument("--catalog", help="defaults to <target>_cleanrooms")
    p.add_argument("--var", action="append", default=[], metavar="KEY=VALUE")
    p.add_argument("--json", action="store_true", help="machine-readable output")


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


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cleanroomsdk", description="Deterministic Databricks Clean Rooms deployment")
    p.add_argument("--version", action="version", version=f"cleanroomsdk {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="schema + rules A01–A15 (offline)")
    _common(v)
    v.set_defaults(func=cmd_validate)
    for name, when in _PENDING.items():
        s = sub.add_parser(name, help=f"not yet implemented (planned: {when})")
        _common(s)
        s.set_defaults(func=lambda a, n=name, w=when: (print(f"'{n}' lands in {w}", file=sys.stderr), 2)[1])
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
