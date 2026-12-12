"""Platform default auto-approval rules (Build 2 session 22, D8).

Every new clean room gets a platform-created auto-approval rule about 100 ms after creation, one per
side of a self-invite: the other collaborator is the author and the rule owner is the runner
(documented: "Auto-approval is the default for notebooks uploaded by another collaborator when you
are the designated runner"). A live rule the manifest does not declare is never deleted (D8); this
module only decides whether such a rule is a ``platform_default`` or an ``undeclared`` rule so plans
and evidence can list the two separately.

A rule is ``platform_default`` when it has the default shape (an author alias and a runner alias, both
room collaborators, different from each other, no ``author_scope``, and a rule owner equal to the
runner when the owner is reported) and, when both timestamps are known, was created within
``window_ms`` of the room. ``LiveSnapshot`` drops ``created_at`` from rooms and rules, so the plan
classifies by shape only (``basis: shape``); callers holding raw SDK payloads (the evidence pack) also
compare the times (``basis: shape+timing``).

Removing a rule is a manual, approved action, never an SDK step: see ``REMOVAL_STEPS``.

Pure: no SDK calls.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Iterable, Mapping

UNMANAGED_RULE_WARNING = "unmanaged_auto_approval_rule"
PLATFORM_DEFAULT = "platform_default"
UNDECLARED = "undeclared"
DEFAULT_WINDOW_MS = 60_000  # observed: ~100 ms after room creation; one minute leaves room for clock skew

REMOVAL_STEPS = (
    "Removing an auto-approval rule is a manual, approved action (D8): get the room owner's written "
    "approval, record it with the evidence pack, then run "
    "`databricks clean-room-auto-approval-rules delete <room> <rule_id>` as the rule owner and re-run "
    "`cleanroomsdk plan` to confirm the warning is gone. To keep the rule, declare it in the manifest."
)


@dataclass(frozen=True)
class RuleClassification:
    rule_id: str | None
    name: str             # "<author or scope>-><runner>", same as the plan's rule names
    kind: str             # PLATFORM_DEFAULT | UNDECLARED
    basis: str            # "shape+timing" | "shape" (times unknown) | the reason it is not a default
    author: str
    runner: str

    def as_dict(self) -> dict:
        return {"rule_id": self.rule_id, "name": self.name, "kind": self.kind, "basis": self.basis,
                "author": self.author, "runner": self.runner}


def _value(v: Any) -> Any:
    return v.value if isinstance(v, Enum) else v


def _s(v: Any) -> str:
    return str(_value(v) or "")


def rule_name(rule: Mapping[str, Any]) -> str:
    author = _s(rule.get("author_collaborator_alias")) or _s(rule.get("author_scope")) or "*"
    return f"{author}->{_s(rule.get('runner_collaborator_alias'))}"


def to_epoch_ms(v: Any) -> int | None:
    """Epoch milliseconds from an int/float (SDK ``created_at``) or an ISO-8601 string; None if unknown."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    try:
        return int(datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def collaborator_aliases(room: Mapping[str, Any] | None) -> set[str]:
    """Every collaborator alias of a raw or normalized room (creator included)."""
    rdi = (room or {}).get("remote_detailed_info") or {}
    people = list(rdi.get("collaborators") or []) + ([rdi["creator"]] if rdi.get("creator") else [])
    return {str(c.get("collaborator_alias")) for c in people if c.get("collaborator_alias")}


def shape_mismatch(rule: Mapping[str, Any], aliases: Iterable[str] = ()) -> str | None:
    """None when the rule has the platform default shape, else the first reason it does not."""
    author, runner = _s(rule.get("author_collaborator_alias")), _s(rule.get("runner_collaborator_alias"))
    owner, scope = _s(rule.get("rule_owner_collaborator_alias")), _s(rule.get("author_scope"))
    known = set(aliases)
    if scope:
        return f"author_scope {scope} (a default rule names one author)"
    if not author or not runner:
        return "author or runner alias missing"
    if author == runner:
        return "author is the runner"
    if known and (author not in known or runner not in known):
        return "author or runner is not a room collaborator"
    if owner and owner != runner:
        return f"rule owner {owner} is not the runner"
    return None


def classify_rule(rule: Mapping[str, Any], *, aliases: Iterable[str] = (), room_created_at: Any = None,
                  window_ms: int = DEFAULT_WINDOW_MS) -> RuleClassification:
    """Classify one live rule that the manifest does not declare."""
    rid = rule.get("rule_id")
    base = dict(rule_id=str(rid) if rid else None, name=rule_name(rule),
                author=_s(rule.get("author_collaborator_alias")), runner=_s(rule.get("runner_collaborator_alias")))
    reason = shape_mismatch(rule, aliases)
    if reason:
        return RuleClassification(kind=UNDECLARED, basis=reason, **base)
    rule_ms, room_ms = to_epoch_ms(rule.get("created_at")), to_epoch_ms(room_created_at)
    if rule_ms is None or room_ms is None:
        return RuleClassification(kind=PLATFORM_DEFAULT, basis="shape", **base)
    delta = rule_ms - room_ms
    if abs(delta) > window_ms:
        return RuleClassification(kind=UNDECLARED, basis=f"created {delta} ms after the room (window "
                                                          f"{window_ms} ms)", **base)
    return RuleClassification(kind=PLATFORM_DEFAULT, basis="shape+timing", **base)


def classify_rules(rules: Iterable[Mapping[str, Any]], *, aliases: Iterable[str] = (), room_created_at: Any = None,
                   window_ms: int = DEFAULT_WINDOW_MS) -> list[RuleClassification]:
    """Platform defaults first, then undeclared rules; each group by name and rule id."""
    al = tuple(aliases)
    out = [classify_rule(r, aliases=al, room_created_at=room_created_at, window_ms=window_ms) for r in rules]
    return sorted(out, key=lambda c: (c.kind != PLATFORM_DEFAULT, c.name, c.rule_id or ""))


def warning_for(c: RuleClassification) -> str:
    """Plan warning. Keeps the D8 ``unmanaged_auto_approval_rule`` prefix and names the kind."""
    head = f"{UNMANAGED_RULE_WARNING} ({c.kind}): {c.name} (rule_id {c.rule_id})"
    if c.kind == PLATFORM_DEFAULT:
        what = f"matches the platform default rule ({c.basis})"
    else:
        what = f"is not a platform default ({c.basis})"
    return (f"{head} is on the live room but not in the manifest and {what}; left unchanged (D8). "
            f"Removal is a manual, approved action (see {REMOVAL_WARNING})")


REMOVAL_WARNING = "auto_approval_rule_removal"


def removal_warning() -> str:
    """The runbook note the plan adds once after its unmanaged rule warnings."""
    return f"{REMOVAL_WARNING}: {REMOVAL_STEPS}"


def summary_section(classified: Iterable[RuleClassification]) -> list[str]:
    """Markdown lines for the evidence ``summary.md``: defaults and undeclared rules listed separately."""
    items = list(classified)
    lines = ["## Auto-approval rules not in the manifest", ""]
    if not items:
        return lines + ["* none", ""]
    for kind, title in ((PLATFORM_DEFAULT, "Platform default rules"), (UNDECLARED, "Undeclared rules")):
        group = [c for c in items if c.kind == kind]
        lines.append(f"### {title}")
        lines.append("")
        lines += [f"* `{c.name}` (rule_id `{c.rule_id}`): {c.basis}" for c in group] or ["* none"]
        lines.append("")
    return lines + [f"Nothing was deleted (D8). {REMOVAL_STEPS}", ""]
