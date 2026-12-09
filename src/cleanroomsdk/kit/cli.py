"""CLI contract for the collaborator kit (shared with session 08): ``register(subparsers)`` adds the
``collaborator`` command with sub-commands ``generate``, ``preflight``, ``plan``, ``apply`` and ``review``.
Handlers return an ``int`` exit code (``errors.ExitCode``) and raise only ``cleanroomsdk.errors`` types.

- ``collaborator generate --manifest <cleanroom.yml> [--alias A ...] --catalog C``: creator side; writes one kit
  per invited alias to ``/Volumes/<catalog>/cleanrooms/<room>/kits/<alias>/``.
- ``collaborator preflight|plan|apply --room R --alias A --manifest <cleanroom.collaborator.yml>
  [--same-metastore [true|false]] --catalog C``: partner side. ``--same-metastore`` resolves ``<room>_<alias>``.
- ``collaborator review --room R [--alias A] (--list | --asset N --decision approve|reject [--comment T])``.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable

from ..errors import CleanRoomSdkError, ExitCode

TARGETS = ["dev", "tst", "uat", "prd"]


def _bool(v: str | bool) -> bool:
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in ("1", "true", "yes", "y"):
        return True
    if s in ("0", "false", "no", "n", ""):
        return False
    raise argparse.ArgumentTypeError(f"expected true or false, got {v!r}")


def _kv(pairs: list[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for p in pairs or []:
        k, sep, v = p.partition("=")
        if not sep or not k:
            raise SystemExit(f"--var expects key=value, got '{p}'")
        out[k] = v
    return out


def _emit(a: argparse.Namespace, payload: Any, line: str) -> None:
    print(json.dumps(payload, indent=2, default=str) if getattr(a, "json", False) else line)


def _workspace_client():
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def _err(e: CleanRoomSdkError) -> int:
    print(f"error: {e}", file=sys.stderr)
    for f in getattr(e, "findings", []) or []:
        print(f"  {f}", file=sys.stderr)
    return int(e.exit_code)


def _partner(a: argparse.Namespace):
    from ..manifest import load_collaborator_manifest
    from .partner import partner_room_name

    cm = load_collaborator_manifest(a.manifest, _kv(a.var), env=a.target, catalog=a.catalog)
    if a.alias and a.alias != cm.alias:
        from ..errors import ManifestError

        raise ManifestError(f"--alias {a.alias!r} does not match the manifest alias {cm.alias!r}")
    room = partner_room_name(a.room or cm.room_name, cm.alias, a.same_metastore)
    return cm, room


def cmd_generate(a: argparse.Namespace, *, client_factory: Callable[[], Any] = _workspace_client,
                 store: Any = None) -> int:
    from ..context import RunContext
    from ..manifest import load_manifest
    from .generator import generate_kits

    try:
        m = load_manifest(a.manifest, _kv(a.var), env=a.target, catalog=a.catalog)
        ctx = RunContext(target=a.target, catalog=a.catalog, room=m.name, client_factory=client_factory)
        kits = generate_kits(ctx, m, store, a.alias or None)
    except CleanRoomSdkError as e:
        return _err(e)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return int(ExitCode.VALIDATION)
    _emit(a, {"room": m.name, "kits": [str(k) for k in kits]},
          "\n".join(f"kit written: {k}" for k in kits) or "no collaborators to generate kits for")
    return int(ExitCode.OK)


def cmd_preflight(a: argparse.Namespace, *, client_factory: Callable[[], Any] = _workspace_client) -> int:
    from .partner import collaborator_preflight

    try:
        cm, room = _partner(a)
        res = collaborator_preflight(client_factory(), cm, room, env=a.target)
    except CleanRoomSdkError as e:
        return _err(e)
    lines = [f"collaborator preflight {room} ({cm.alias}): {'OK' if res.ok else 'FAILED'}"]
    lines += [f"  {'ok  ' if c.ok else 'FAIL'} {c.id}: {c.detail}" for c in res.checks]
    _emit(a, res.to_dict(), "\n".join(lines))
    return res.exit_code


def cmd_plan(a: argparse.Namespace, *, client_factory: Callable[[], Any] = _workspace_client) -> int:
    from .partner import _current_user, collaborator_plan

    try:
        cm, room = _partner(a)
        w = client_factory()
        plan = collaborator_plan(w, cm, room, a.author or _current_user(w) or "collaborator", env=a.target,
                                 allow_destructive=a.allow_destructive)
    except CleanRoomSdkError as e:
        return _err(e)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(plan.to_json())
    _emit(a, plan.to_dict(), plan.to_markdown())
    return int(ExitCode.OK)


def cmd_apply(a: argparse.Namespace, *, client_factory: Callable[[], Any] = _workspace_client,
              store: Any = None) -> int:
    from ..context import RunContext
    from .partner import collaborator_apply

    try:
        cm, room = _partner(a)
        if not a.catalog:
            from ..errors import ManifestError

            raise ManifestError("collaborator apply needs --catalog (run records go to /Volumes/<catalog>/cleanrooms/)")
        kw = {"run_id": a.run_id} if a.run_id else {}
        ctx = RunContext(target=a.target, catalog=a.catalog, room=room, client_factory=client_factory, **kw)
        res = collaborator_apply(ctx, cm, room, author=a.author, allow_destructive=a.allow_destructive, store=store)
    except CleanRoomSdkError as e:
        return _err(e)
    _emit(a, res.to_dict(), f"collaborator apply {room} ({cm.alias}): {res.status} {res.counts()} "
          f"output_catalog={res.output_catalog_status} record={res.record_path}")
    return int(res.exit_code)


def cmd_review(a: argparse.Namespace, *, client_factory: Callable[[], Any] = _workspace_client) -> int:
    from .partner import CollaboratorError, collaborator_review, list_pending_reviews, partner_room_name

    try:
        room = partner_room_name(a.room, a.alias, a.same_metastore) if a.alias else a.room
        w = client_factory()
        if a.list or not a.asset:
            pending = list_pending_reviews(w, room, alias=a.alias)
            _emit(a, pending, "\n".join(f"{p['asset_type']} {p['name']} etag={p['etag']} ({p['review_state']})"
                                        for p in pending) or f"no pending reviews in {room}")
            return int(ExitCode.OK)
        if not a.decision:
            raise CollaboratorError("--asset needs --decision approve|reject")
        res = collaborator_review(w, room, a.asset, a.decision, a.comment, alias=a.alias, etag=a.etag)
    except CleanRoomSdkError as e:
        return _err(e)
    _emit(a, res.to_dict(), f"review {room}/{res.asset}: {res.decision} -> state {res.review_state} "
          f"(etag {res.etag_reviewed} -> {res.etag_after})")
    return int(ExitCode.OK)


def _common(p: argparse.ArgumentParser, *, manifest: bool = True) -> None:
    if manifest:
        p.add_argument("--manifest", "-m", required=True, help="cleanroom.collaborator.yml")
        p.add_argument("--var", action="append", default=[], metavar="KEY=VALUE")
    p.add_argument("--room", help="room name (default: room_name from the manifest)")
    p.add_argument("--alias", help="this collaborator's alias (checked against the manifest)")
    p.add_argument("--same-metastore", type=_bool, nargs="?", const=True, default=False,
                   help="same-metastore self-invite: the partner side is <room>_<alias>")
    p.add_argument("--target", "-t", default="dev", choices=TARGETS)
    p.add_argument("--catalog", help="environment catalog (run records live in its cleanrooms schema)")
    p.add_argument("--json", action="store_true")


def register(subparsers: argparse._SubParsersAction) -> None:
    """Add ``collaborator`` (generate | preflight | plan | apply | review) to the ``cleanroomsdk`` parser."""
    c = subparsers.add_parser("collaborator", help="collaborator kit: generate kits; partner-side preflight, "
                                                   "plan, apply and review")
    sub = c.add_subparsers(dest="collaborator_command", required=True)

    g = sub.add_parser("generate", help="write one kit per invited alias to the room's kits volume folder")
    g.add_argument("--manifest", "-m", required=True, help="the creator's cleanroom.yml")
    g.add_argument("--var", action="append", default=[], metavar="KEY=VALUE")
    g.add_argument("--alias", action="append", help="only these aliases (default: all invited)")
    g.add_argument("--target", "-t", default="dev", choices=TARGETS)
    g.add_argument("--catalog", required=True)
    g.add_argument("--json", action="store_true")
    g.set_defaults(func=cmd_generate)

    p = sub.add_parser("preflight", help="room visible, not CSP_MISMATCH, privileges held, assets valid")
    _common(p)
    p.set_defaults(func=cmd_preflight)

    pl = sub.add_parser("plan", help="plan grants, output catalog and assets on the partner side")
    _common(pl)
    pl.add_argument("--author")
    pl.add_argument("--allow-destructive", action="store_true")
    pl.add_argument("--out", help="also write plan.json here")
    pl.set_defaults(func=cmd_plan)

    ap = sub.add_parser("apply", help="plan and apply the partner side (output catalog quota -> skipped)")
    _common(ap)
    ap.add_argument("--author")
    ap.add_argument("--allow-destructive", action="store_true")
    ap.add_argument("--run-id")
    ap.set_defaults(func=cmd_apply)

    r = sub.add_parser("review", help="list pending notebook/JAR versions, or approve/reject one")
    _common(r, manifest=False)
    r.add_argument("--list", action="store_true")
    r.add_argument("--asset")
    r.add_argument("--decision", choices=["approve", "reject"])
    r.add_argument("--comment")
    r.add_argument("--etag", help="review this version (default: the current etag)")
    r.set_defaults(func=cmd_review)
