"""Approval gate interface (L200-C, L300 §4, diagram 03; decisions D1 and D3).

The gate is fail-closed: every rejection raises `ApprovalRejected` (an `ApprovalError`, exit 30) with a
specific reason code. Checks run in the order of diagram 03:

1. approval source present   -> `missing`        (job parameter `approved_plan_sha256`, else approval.json)
2. plan hash matches         -> `hash_mismatch`
3. live snapshot unchanged   -> `stale`
4. within the time-to-live   -> `expired`
5. approver in approvers     -> `not_an_approver` (manifest `approval.approvers`, case-insensitive, D3)
6. separation of duties      -> `self_approval`   (approver != plan author, when the policy turns it on)
7. destructive flag matches  -> `destructive_not_allowed`

A policy with `required: false` (dev) passes without any approval and records `approval: not_required`.
Destructive actions in a plan computed without `allow_destructive` are not a rejection: diagram 03 applies
the non-destructive actions only and logs the destructive ones as skipped (`GateResult.skipped_destructive`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, Sequence, runtime_checkable

from ..errors import ApprovalError

REASONS = ("missing", "hash_mismatch", "stale", "expired", "not_an_approver", "self_approval",
           "destructive_not_allowed")

SOURCE_JOB_PARAMETER = "job_parameter"
SOURCE_APPROVE_COMMAND = "approve_command"


class ApprovalRejected(ApprovalError):
    """The gate refused the plan. `reason` is one of `REASONS`; exit code 30."""

    def __init__(self, reason: str, message: str):
        if reason not in REASONS:
            raise ValueError(f"unknown approval rejection reason {reason!r}")
        super().__init__(f"approval {reason}: {message}")
        self.reason = reason
        self.detail = message


@dataclass(frozen=True)
class GatePolicy:
    """What the gate enforces: the resolved `ApprovalPolicy` plus the manifest's approver principals (D3)."""
    required: bool
    separation_of_duties: bool
    ttl_hours: int | None
    allow_destructive: bool
    approvers: tuple[str, ...] = ()

    @classmethod
    def from_manifest(cls, m: Any) -> "GatePolicy":
        """Build from a `ResolvedManifest` (`m.approval` policy and `m.approvers`)."""
        return cls.from_policy(m.approval, m.approvers)

    @classmethod
    def from_policy(cls, policy: Any, approvers: Sequence[str] = ()) -> "GatePolicy":
        if isinstance(policy, GatePolicy):
            return policy if not approvers else GatePolicy(policy.required, policy.separation_of_duties,
                                                           policy.ttl_hours, policy.allow_destructive,
                                                           tuple(approvers))
        return cls(bool(policy.required), bool(policy.separation_of_duties), policy.ttl_hours,
                   bool(policy.allow_destructive), tuple(approvers))

    def is_approver(self, principal: str | None) -> bool:
        """Case-insensitive match on user name or service principal application ID (D3: no groups)."""
        if not principal:
            return False
        p = principal.strip().casefold()
        return any(p == a.strip().casefold() for a in self.approvers)


@dataclass(frozen=True)
class GateResult:
    """Outcome of a passed gate. Rejections raise `ApprovalRejected` instead."""
    approval: str                                   # "approved" | "not_required"
    plan_id: str | None
    plan_sha256: str | None
    source: str | None = None                       # "job_parameter" | "approve_command" | None
    approver: str | None = None
    approved_at: str | None = None
    allow_destructive: bool = False
    skipped_destructive: tuple[Any, ...] = ()       # destructive actions apply must log as skipped
    approval_path: str | None = None                # approval.json read, or written for the job-parameter path
    record: dict = field(default_factory=dict)      # the approval.json content (evidence)

    @property
    def approved(self) -> bool:
        return self.approval in ("approved", "not_required")

    def to_dict(self) -> dict:
        return {"approval": self.approval, "plan_id": self.plan_id, "plan_sha256": self.plan_sha256,
                "source": self.source, "approver": self.approver, "approved_at": self.approved_at,
                "allow_destructive": self.allow_destructive,
                "skipped_destructive": [_jsonable(a) for a in self.skipped_destructive],
                "approval_path": self.approval_path}


@runtime_checkable
class ApprovalProvider(Protocol):
    """Swappable approval backend (file today; ServiceNow/Jira later behind the same interface)."""

    def write(self, plan: Any, approver: str, comment: str | None, allow_destructive: bool) -> dict:
        """Record an offline approval of `plan` by `approver` (the `approve` command). Returns the record."""
        ...

    def check(self, plan: Any, live_sha: str, policy: Any, triggering_principal: str | None, *,
              approved_plan_sha256: str | None = None, allow_destructive: bool = False,
              job_run_id: str | int | None = None, now: datetime | None = None) -> GateResult:
        """Run every gate check; return a `GateResult` or raise `ApprovalRejected` (exit 30)."""
        ...


def plan_field(plan: Any, name: str, default: Any = None) -> Any:
    """Read a field from a Plan object (session 06) or its `to_dict()`/JSON form."""
    if isinstance(plan, dict):
        return plan.get(name, default)
    return getattr(plan, name, default)


def _jsonable(a: Any) -> Any:
    if isinstance(a, (str, int, float, bool, dict, list)) or a is None:
        return a
    to_dict = getattr(a, "to_dict", None)
    return to_dict() if callable(to_dict) else repr(a)
