"""Governance calls for one clean room: output catalog, auto-approval rules and UC grants (L300 §2.3).

Every SDK call goes through ``util.retry.retry`` (HTTP 429/5xx, TEMPORARILY_UNAVAILABLE). Every helper
is idempotent: it re-reads live state first and returns ``"converged"`` when nothing is left to do,
so the apply executor (``room/apply.py``), the collaborator kit (session 12) and verify (session 15)
can call them on a re-run without side effects.

- Output catalog: create-once, never deleted. ``NOT_ELIGIBLE`` fails. The dev metastore's catalog quota
  (``Cannot create 1 Catalog(s) in Metastore ... (estimated count: 5000, limit: 5000)``, probe D4
  2026-12-09) is reported as ``skipped_quota``: recorded, not a failure. Any other error fails.
- Grants: ``w.grants.update(securable_type="CLEAN_ROOM", ...)`` only. There is no SQL fallback:
  ``SHOW GRANTS ON CLEAN ROOM`` is not valid SQL (S2 probe d).
- Auto-approval rules: matched on ``(runner_collaborator_alias, author_scope, author_collaborator_alias)``,
  the same key the diff uses.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterable, Mapping

from cleanroomsdk.errors import CleanRoomSdkError, ExitCode
from cleanroomsdk.util.retry import retry

CLEAN_ROOM_SECURABLE = "CLEAN_ROOM"

CONVERGED = "converged"
APPLIED = "applied"
SKIPPED_QUOTA = "skipped_quota"

# The metastore catalog-limit error seen on the dev workspace (D4). Matched on the message, not the error class,
# because the SDK raises a plain BadRequest for it.
_CATALOG_QUOTA_RE = re.compile(
    r"cannot create \d+ catalog\(s\) in metastore|estimated count:\s*\d+,\s*limit:\s*\d+", re.IGNORECASE)


class GovernanceError(CleanRoomSdkError):
    """A governance action cannot succeed as requested (e.g. output catalog ``NOT_ELIGIBLE``)."""
    exit_code = ExitCode.REMOTE


def _as_dict(obj: Any) -> dict:
    if obj is None:
        return {}
    if isinstance(obj, Mapping):
        return dict(obj)
    return obj.as_dict()


def _value(v: Any) -> Any:
    return v.value if isinstance(v, Enum) else v


def _call(fn, retry_opts: Mapping[str, Any] | None):
    return retry(fn, **dict(retry_opts or {}))


# ---------------------------------------------------------------------------------- output catalog

def is_catalog_quota_error(exc: BaseException) -> bool:
    """True for the metastore catalog-limit error (``estimated count: 5000, limit: 5000``)."""
    return bool(_CATALOG_QUOTA_RE.search(str(exc)))


@dataclass(frozen=True)
class OutputCatalogResult:
    status: str                 # converged | applied | skipped_quota
    catalog_name: str
    live_status: str | None = None
    detail: str = ""

    def to_dict(self) -> dict:
        return {"status": self.status, "catalog_name": self.catalog_name, "live_status": self.live_status,
                "detail": self.detail}


def read_output_catalog(w: Any, room: str, *, retry_opts: Mapping[str, Any] | None = None) -> dict:
    """The room's ``output_catalog`` as a dict (``{}`` when the room reports none)."""
    return _as_dict(_as_dict(_call(lambda: w.clean_rooms.get(room), retry_opts)).get("output_catalog"))


def create_output_catalog(w: Any, room: str, catalog_name: str, *,
                          retry_opts: Mapping[str, Any] | None = None) -> OutputCatalogResult:
    """Create the room's output catalog once.

    Already ``CREATED`` (any name) -> ``converged`` (create-once; another name is the diff's warning).
    The catalog quota error -> ``skipped_quota``. ``NOT_ELIGIBLE`` (live or in the response) and any
    other error raise.
    """
    from databricks.sdk.service.cleanrooms import CleanRoomOutputCatalog

    live = read_output_catalog(w, room, retry_opts=retry_opts)
    live_status = str(_value(live.get("status")) or "") or None
    if live.get("catalog_name") and live_status not in (None, "NOT_CREATED", "NOT_ELIGIBLE"):
        return OutputCatalogResult(CONVERGED, str(live["catalog_name"]), live_status)
    if live_status == "NOT_ELIGIBLE":
        raise GovernanceError(f"clean room {room!r} is NOT_ELIGIBLE for an output catalog")
    try:
        resp = _as_dict(_call(lambda: w.clean_rooms.create_output_catalog(
            room, CleanRoomOutputCatalog(catalog_name=catalog_name)), retry_opts))
    except Exception as exc:  # noqa: BLE001 - classified below, re-raised otherwise
        if is_catalog_quota_error(exc):
            return OutputCatalogResult(SKIPPED_QUOTA, catalog_name, live_status,
                                       f"metastore catalog quota reached: {exc}")
        raise
    created = _as_dict(resp.get("output_catalog"))
    status = str(_value(created.get("status")) or "") or None
    if status == "NOT_ELIGIBLE":
        raise GovernanceError(f"clean room {room!r} is NOT_ELIGIBLE for an output catalog")
    return OutputCatalogResult(APPLIED, str(created.get("catalog_name") or catalog_name), status)


# ------------------------------------------------------------------------------ auto-approval rules

RULE_KEY_FIELDS = ("runner_collaborator_alias", "author_scope", "author_collaborator_alias")


def rule_key(rule: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(str(_value(rule.get(k)) or "") for k in RULE_KEY_FIELDS)


def list_rules(w: Any, room: str, *, retry_opts: Mapping[str, Any] | None = None) -> list[dict]:
    return _call(lambda: [_as_dict(r) for r in w.clean_room_auto_approval_rules.list(room)], retry_opts)


def add_rule(w: Any, room: str, rule: Mapping[str, Any], *,
             retry_opts: Mapping[str, Any] | None = None) -> tuple[str, dict]:
    """Create the rule unless one with the same key exists. Returns ``(status, rule)``."""
    from databricks.sdk.service.cleanrooms import CleanRoomAutoApprovalRule

    want = {k: rule[k] for k in RULE_KEY_FIELDS if rule.get(k)}
    for live in list_rules(w, room, retry_opts=retry_opts):
        if rule_key(live) == rule_key(want):
            return CONVERGED, live
    created = _call(lambda: w.clean_room_auto_approval_rules.create(
        room, CleanRoomAutoApprovalRule.from_dict(want)), retry_opts)
    return APPLIED, _as_dict(created)


def delete_rule(w: Any, room: str, *, rule_id: str | None = None, rule: Mapping[str, Any] | None = None,
                retry_opts: Mapping[str, Any] | None = None) -> str:
    """Delete by ``rule_id`` (or by key when the id is unknown). Absent -> ``converged``."""
    live_rules = list_rules(w, room, retry_opts=retry_opts)
    target = None
    for live in live_rules:
        if rule_id and live.get("rule_id") == rule_id:
            target = live
            break
        if not rule_id and rule is not None and rule_key(live) == rule_key(rule):
            target = live
            break
    if target is None:
        return CONVERGED
    _call(lambda: w.clean_room_auto_approval_rules.delete(room, target["rule_id"]), retry_opts)
    return APPLIED


# ------------------------------------------------------------------------------------------- grants

def read_grants(w: Any, room: str, *, retry_opts: Mapping[str, Any] | None = None) -> dict[str, set[str]]:
    """principal -> privileges on the clean room, following ``next_page_token``."""
    out: dict[str, set[str]] = {}
    page_token: str | None = None
    while True:
        kwargs = {"page_token": page_token} if page_token else {}
        resp = _as_dict(_call(lambda: w.grants.get(CLEAN_ROOM_SECURABLE, room, **kwargs), retry_opts))
        for pa in resp.get("privilege_assignments") or []:
            out.setdefault(str(pa.get("principal", "")), set()).update(
                str(_value(p)) for p in pa.get("privileges") or [])
        page_token = resp.get("next_page_token")
        if not page_token:
            return out


def apply_grants(w: Any, room: str, principal: str, *, add: Iterable[str] = (), remove: Iterable[str] = (),
                 retry_opts: Mapping[str, Any] | None = None) -> tuple[str, dict]:
    """Grant ``add`` and revoke ``remove`` on the clean room for ``principal`` via the Grants API.

    Only the privileges still missing (or still present, for ``remove``) are sent; when nothing is
    left the call is skipped and ``("converged", {...})`` is returned. Privileges are names such as
    ``EXECUTE_CLEAN_ROOM_TASK`` (``catalog.Privilege`` values).
    """
    from databricks.sdk.service import catalog

    have = read_grants(w, room, retry_opts=retry_opts).get(principal, set())
    to_add = sorted({str(_value(p)) for p in add} - have)
    to_remove = sorted({str(_value(p)) for p in remove} & have)
    change = {"principal": principal, "add": to_add, "remove": to_remove}
    if not to_add and not to_remove:
        return CONVERGED, change
    pc = catalog.PermissionsChange(principal=principal,
                                   add=[catalog.Privilege(p) for p in to_add] or None,
                                   remove=[catalog.Privilege(p) for p in to_remove] or None)
    _call(lambda: w.grants.update(securable_type=CLEAN_ROOM_SECURABLE, full_name=room, changes=[pc]), retry_opts)
    return APPLIED, change
