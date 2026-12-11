"""RunContext: workspace client factory, target, run id, volume paths and logger (L300 §1).

All run artifacts live under ``/Volumes/<catalog>/cleanrooms/<room>/``:

- ``runs/<run_id>/``        per-run working folder (L200 index)
- ``plans/<plan_id>/``      plan.json / plan.md (L200-C)
- ``evidence/<run_id>/``    evidence pack (L200-E)
- ``kits/<alias>/``         collaborator kits (L200-D)

Approvals are the exception: approval.json lives in the shared approvals volume,
``/Volumes/<catalog>/cleanrooms/approvals/<room>/<plan_id>/``, so only approvers can write it (L300 §4).

The catalog sets the environment; nothing else is hardcoded.
"""
from __future__ import annotations

import logging
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:  # pragma: no cover
    from databricks.sdk import WorkspaceClient

VOLUME_SCHEMA = "cleanrooms"
_RUN_ID_RE = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{6}$")


def new_run_id(now: datetime | None = None, token: str | None = None) -> str:
    """``<UTC yyyymmddThhmmssZ>-<6 hex>``, e.g. ``20261209T101500Z-1a2b3c``."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    token = token if token is not None else secrets.token_hex(3)
    return f"{now:%Y%m%dT%H%M%SZ}-{token}"


def is_run_id(value: str) -> bool:
    return bool(_RUN_ID_RE.match(value))


def _default_client_factory() -> "WorkspaceClient":
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient()


def _check_part(name: str, value: str) -> str:
    if not value or "/" in value or value in (".", ".."):
        raise ValueError(f"invalid {name} for a volume path: {value!r}")
    return value


@dataclass
class RunContext:
    """Everything a command needs about the current run. The workspace client is created lazily."""

    target: str
    catalog: str
    room: str
    run_id: str = field(default_factory=new_run_id)
    client_factory: Callable[[], "WorkspaceClient"] = field(default=_default_client_factory, repr=False)
    logger: logging.Logger = field(default_factory=lambda: logging.getLogger("cleanroomsdk"), repr=False)
    _client: "WorkspaceClient | None" = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _check_part("catalog", self.catalog)
        _check_part("room", self.room)
        _check_part("run_id", self.run_id)

    @property
    def w(self) -> "WorkspaceClient":
        """The workspace client, created on first use from ``client_factory``."""
        if self._client is None:
            self._client = self.client_factory()
        return self._client

    @property
    def room_root(self) -> str:
        return f"/Volumes/{self.catalog}/{VOLUME_SCHEMA}/{self.room}"

    @property
    def run_dir(self) -> str:
        return self.runs_path(self.run_id)

    def runs_path(self, run_id: str | None = None) -> str:
        return f"{self.room_root}/runs/{_check_part('run_id', run_id or self.run_id)}"

    def plans_path(self, plan_id: str) -> str:
        return f"{self.room_root}/plans/{_check_part('plan_id', plan_id)}"

    def approvals_path(self, plan_id: str) -> str:
        """Shared approvals volume (approvers WRITE, run-as READ), not the room volume."""
        return f"/Volumes/{self.catalog}/{VOLUME_SCHEMA}/approvals/{self.room}/{_check_part('plan_id', plan_id)}"

    def evidence_path(self, run_id: str | None = None) -> str:
        return f"{self.room_root}/evidence/{_check_part('run_id', run_id or self.run_id)}"

    def kits_path(self, alias: str) -> str:
        return f"{self.room_root}/kits/{_check_part('alias', alias)}"
