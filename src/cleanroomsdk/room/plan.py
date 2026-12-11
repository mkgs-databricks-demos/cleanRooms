"""Plan model, deterministic ordering, plan_sha256 and plan.json / plan.md rendering (L200-B, L300 §3.3).

A ``Plan`` is pure data. ``compute_plan`` (``room/diff.py``) builds it; the approval gate (L200-C) signs
``plan_sha256``; the apply executor (session 07) loads it back with ``Plan.from_json``.

- Action sort key: ``(phase, asset_rank, type, name, op)``. Phases: 0 create_room, 1 room_update,
  2 assets, 3 output_catalog, 4 rules, 5 grants. Asset rank: TABLE/VIEW/FOREIGN_TABLE 0, VOLUME 1,
  NOTEBOOK_FILE 2, JAR_ANALYSIS 3 (``builders.asset_rank``); non-asset actions rank 0.
- ``plan_sha256 = sha256(manifest_sha256 + live_snapshot_sha256 + canonical(actions) + allow_destructive)``.
  ``plan_id``, ``created_at``, ``author`` and the rendered views are not hashed, so two plans of the same
  inputs sign the same value.
- ``to_json()`` is byte-stable: sorted keys, 2-space indent, trailing newline.
- ``write_plan`` writes plan.json and plan.md first and only then raises ``FixedDriftError`` (exit 20).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from cleanroomsdk.errors import FixedDriftError
from cleanroomsdk.util.hashing import canonical_json, sha256_of

PLAN_VERSION = 1

# Phase per action type group (L300 §3.3).
PHASE_CREATE_ROOM = 0
PHASE_ROOM_UPDATE = 1
PHASE_ASSETS = 2
PHASE_OUTPUT_CATALOG = 3
PHASE_RULES = 4
PHASE_GRANTS = 5
PHASE_NAMES = {
    PHASE_CREATE_ROOM: "create_room",
    PHASE_ROOM_UPDATE: "room_update",
    PHASE_ASSETS: "assets",
    PHASE_OUTPUT_CATALOG: "output_catalog",
    PHASE_RULES: "rules",
    PHASE_GRANTS: "grants",
}

# Tie-breaker inside one (phase, rank, type, name): remove before update before add, so a
# remove + add replacement of the same asset runs in that order.
OP_ORDER = {"remove": 0, "revoke": 0, "delete": 0, "create": 1, "update": 1, "add": 2, "grant": 2}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_plan_id(created_at: str, plan_sha256: str) -> str:
    """``2026-12-07T15-02-11Z_ab12cd``: the creation time (``:`` -> ``-``) and the first 6 hash chars."""
    return f"{created_at.replace(':', '-')}_{plan_sha256[:6]}"


@dataclass(frozen=True)
class Action:
    """One ordered plan step. ``seq`` is assigned after sorting (1-based)."""
    phase: int
    op: str                      # create | update | add | remove | delete | grant | revoke
    type: str                    # room | TABLE | VIEW | ... | output_catalog | rule | grant
    name: str
    field_class: tuple[str, ...]
    destructive: bool = False
    rank: int = 0
    detail: dict = field(default_factory=dict)
    note: str = ""
    seq: int = 0

    def sort_key(self) -> tuple:
        return (self.phase, self.rank, self.type, self.name, OP_ORDER.get(self.op, 9), self.op)

    def to_dict(self) -> dict:
        return {
            "seq": self.seq,
            "phase": self.phase,
            "op": self.op,
            "type": self.type,
            "name": self.name,
            "rank": self.rank,
            "field_class": list(self.field_class),
            "destructive": self.destructive,
            "detail": self.detail,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Action":
        return cls(phase=int(d["phase"]), op=d["op"], type=d["type"], name=d["name"],
                   field_class=tuple(d.get("field_class") or ()), destructive=bool(d.get("destructive", False)),
                   rank=int(d.get("rank", 0)), detail=dict(d.get("detail") or {}), note=d.get("note") or "",
                   seq=int(d.get("seq", 0)))

    @property
    def label(self) -> str:
        return f"{self.op} {self.type} {self.name}"


def order_actions(actions: list[Action]) -> list[Action]:
    """Sort by ``(phase, asset_rank, type, name, op)`` and number them 1..n."""
    ordered = sorted(actions, key=lambda a: a.sort_key())
    return [Action(**{**a.__dict__, "seq": i}) for i, a in enumerate(ordered, start=1)]


def compute_plan_sha256(manifest_sha256: str, live_snapshot_sha256: str, actions: list[Action],
                        allow_destructive: bool) -> str:
    """L300 §3.3: ``sha256(manifest_sha256 + live_snapshot_sha256 + canonical(actions) + allow_destructive)``."""
    payload = (manifest_sha256 + live_snapshot_sha256 + canonical_json([a.to_dict() for a in actions])
               + ("true" if allow_destructive else "false"))
    return sha256_of(payload)


@dataclass(frozen=True)
class Plan:
    room: str
    target: str
    author: str
    manifest_sha256: str
    live_snapshot_sha256: str
    room_exists: bool
    allow_destructive: bool
    fixed_settings: dict
    fixed_drift: tuple[dict, ...]
    actions: tuple[Action, ...]
    warnings: tuple[str, ...]
    plan_sha256: str
    created_at: str
    plan_id: str
    plan_version: int = PLAN_VERSION

    # ------------------------------------------------------------------------------ derived views
    @property
    def destructive_actions(self) -> tuple[dict, ...]:
        """Destructive actions (``{seq, op, type, name}``); applied only when ``allow_destructive``."""
        return tuple({"seq": a.seq, "op": a.op, "type": a.type, "name": a.name}
                     for a in self.actions if a.destructive)

    @property
    def has_fixed_drift(self) -> bool:
        return bool(self.fixed_drift)

    @property
    def is_noop(self) -> bool:
        return not self.actions and not self.fixed_drift

    def applicable_actions(self) -> tuple[Action, ...]:
        """Actions apply may execute: destructive ones only when the plan allows them."""
        return tuple(a for a in self.actions if self.allow_destructive or not a.destructive)

    def raise_for_fixed_drift(self) -> None:
        if self.fixed_drift:
            paths = ", ".join(d["path"] for d in self.fixed_drift)
            raise FixedDriftError(f"clean room {self.room!r} has fixed-setting drift ({paths}); fixed settings "
                                  "are never changed, delete-and-recreate is a manual decision")

    # ---------------------------------------------------------------------------------- JSON form
    def to_dict(self) -> dict:
        return {
            "plan_version": self.plan_version,
            "plan_id": self.plan_id,
            "created_at": self.created_at,
            "room": self.room,
            "target": self.target,
            "author": self.author,
            "manifest_sha256": self.manifest_sha256,
            "live_snapshot_sha256": self.live_snapshot_sha256,
            "room_exists": self.room_exists,
            "allow_destructive": self.allow_destructive,
            "fixed_settings": self.fixed_settings,
            "fixed_drift": list(self.fixed_drift),
            "actions": [a.to_dict() for a in self.actions],
            "destructive_actions": list(self.destructive_actions),
            "warnings": list(self.warnings),
            "plan_sha256": self.plan_sha256,
        }

    def to_json(self) -> str:
        """Byte-stable plan.json: same Plan -> identical bytes."""
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False, default=str) + "\n"

    @classmethod
    def from_dict(cls, d: Mapping[str, Any], *, verify: bool = True) -> "Plan":
        """Load a plan.json. With ``verify`` (default) the recomputed plan_sha256 must match."""
        version = d.get("plan_version", PLAN_VERSION)
        if version != PLAN_VERSION:
            raise ValueError(f"unsupported plan_version {version!r}")
        actions = tuple(Action.from_dict(a) for a in d.get("actions") or [])
        plan = cls(room=d["room"], target=d.get("target") or "", author=d.get("author") or "",
                   manifest_sha256=d["manifest_sha256"], live_snapshot_sha256=d["live_snapshot_sha256"],
                   room_exists=bool(d.get("room_exists", False)), allow_destructive=bool(d.get("allow_destructive")),
                   fixed_settings=dict(d.get("fixed_settings") or {}), fixed_drift=tuple(d.get("fixed_drift") or ()),
                   actions=actions, warnings=tuple(d.get("warnings") or ()), plan_sha256=d["plan_sha256"],
                   created_at=d.get("created_at") or "", plan_id=d.get("plan_id") or "", plan_version=version)
        if verify:
            expected = compute_plan_sha256(plan.manifest_sha256, plan.live_snapshot_sha256, list(actions),
                                           plan.allow_destructive)
            if expected != plan.plan_sha256:
                raise ValueError(f"plan_sha256 {plan.plan_sha256!r} does not match its content ({expected!r}); "
                                 "plan.json was edited")
        return plan

    @classmethod
    def from_json(cls, text: str, *, verify: bool = True) -> "Plan":
        return cls.from_dict(json.loads(text), verify=verify)

    # ------------------------------------------------------------------------------ Markdown form
    def to_markdown(self) -> str:
        """plan.md: settings you can't change later first, then destructive actions, then all actions."""
        lines: list[str] = [
            f"# Clean room plan: `{self.room}` ({self.target})",
            "",
            f"Plan `{self.plan_id}` · author `{self.author}` · created {self.created_at}",
            "",
            f"* plan_sha256: `{self.plan_sha256}`",
            f"* manifest_sha256: `{self.manifest_sha256}`",
            f"* live_snapshot_sha256: `{self.live_snapshot_sha256}`",
            f"* room exists: {'yes' if self.room_exists else 'no (will be created)'}",
            f"* allow_destructive: {'yes' if self.allow_destructive else 'no'}",
            f"* actions: {len(self.actions)} ({len(self.destructive_actions)} destructive)",
            "",
            "## Settings you can't change later",
            "",
            "These are fixed once the room exists. A change is reported as drift (exit 20) and never applied; "
            "delete-and-recreate is a manual decision.",
            "",
            "| Setting | Manifest | Live | Status |",
            "| --- | --- | --- | --- |",
        ]
        drift_by_path = {d["path"]: d for d in self.fixed_drift}
        for path in sorted(self.fixed_settings):
            desired = self.fixed_settings[path]
            if not self.room_exists:
                live, status = "(absent)", "set on create"
            elif path in drift_by_path:
                live, status = _md_value(drift_by_path[path].get("live")), "**DRIFT**"
            else:
                live, status = _md_value(desired), "match"
            lines.append(f"| `{path}` | {_md_value(desired)} | {live} | {status} |")
        lines.append("")
        if self.fixed_drift:
            lines += [
                "> **Fixed-setting drift: this plan cannot be applied (exit 20).** "
                f"{len(self.fixed_drift)} fixed setting(s) differ from the manifest: "
                + ", ".join(f"`{d['path']}`" for d in self.fixed_drift) + ".",
                "",
            ]

        lines += ["## Destructive actions", ""]
        destructive = [a for a in self.actions if a.destructive]
        if not destructive:
            lines += ["None.", ""]
        else:
            verdict = ("applied (plan made with --allow-destructive; the approval must allow them)"
                       if self.allow_destructive else
                       "**recorded but NOT applied** (re-plan with --allow-destructive to apply them)")
            lines += [f"> **WARNING: {len(destructive)} destructive action(s)**, {verdict}.", ""]
            for a in destructive:
                lines.append(f"* **DESTRUCTIVE** #{a.seq} `{a.op}` {a.type} `{a.name}`" + (f": {a.note}" if a.note else ""))
            lines.append("")

        lines += ["## Actions", ""]
        if not self.actions and self.fixed_drift:
            lines += ["No mutable changes. The fixed-setting drift above blocks apply.", ""]
        elif not self.actions:
            lines += ["No changes. The room matches the manifest.", ""]
        else:
            for phase in sorted({a.phase for a in self.actions}):
                lines += [f"### {phase}. {PHASE_NAMES.get(phase, str(phase))}", "",
                          "| # | Op | Type | Name | Class | Note |", "| --- | --- | --- | --- | --- | --- |"]
                for a in (x for x in self.actions if x.phase == phase):
                    op = f"**{a.op}** (destructive)" if a.destructive else a.op
                    lines.append(f"| {a.seq} | {op} | {a.type} | `{a.name}` | {', '.join(a.field_class)} | "
                                 f"{_md_escape(a.note)} |")
                lines.append("")

        if self.warnings:
            lines += ["## Warnings", ""] + [f"* {_md_escape(w)}" for w in self.warnings] + [""]
        return "\n".join(lines).rstrip("\n") + "\n"


def _md_escape(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _md_value(v: Any) -> str:
    if v is None:
        return "(none)"
    if isinstance(v, (dict, list)):
        return "`" + _md_escape(canonical_json(v)) + "`"
    return f"`{_md_escape(v)}`"


PLAN_JSON = "plan.json"
PLAN_MD = "plan.md"


def write_plan(plan: Plan, write_text: Callable[[str, str], Any]) -> dict[str, str]:
    """Write plan.json and plan.md via ``write_text(file_name, text)``, then raise ``FixedDriftError``
    (exit 20) if the plan has fixed drift. The plan is always rendered before the error, so the
    operator can read the diff. Returns ``{file_name: text}``."""
    out = {PLAN_JSON: plan.to_json(), PLAN_MD: plan.to_markdown()}
    for name, text in out.items():
        write_text(name, text)
    plan.raise_for_fixed_drift()
    return out
