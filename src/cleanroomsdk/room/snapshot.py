"""LiveSnapshot: normalized, hashable view of a clean room's live state (L300 §3.1).

Volatile fields are stripped and every list is sorted, so an unchanged re-read always gives the
same ``sha256()``. The approval gate's staleness check (exit 30) depends on this.

Reads (all wrapped in ``util.retry``):

- ``w.clean_rooms.get(name)``                       -> ``room`` (NotFound -> ``None``) and ``output_catalog``
- ``w.clean_room_assets.list(room)``                -> ``assets``
- ``w.clean_room_auto_approval_rules.list(room)``   -> ``rules``
- ``w.grants.get("CLEAN_ROOM", room)``              -> ``grants``

Kept on purpose: asset ``etag`` and ``status``, runner aliases, ``local_name``; the room's
``remote_detailed_info.creator`` and ``central_clean_room_id`` (identifying: a recreated room
with the same name gets a new id, which must change the hash).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping

from cleanroomsdk.errors import RemoteError
from cleanroomsdk.util.hashing import sha256_of
from cleanroomsdk.util.retry import is_retryable, retry

SNAPSHOT_VERSION = 1

# Top-level room fields that change without any declared change (L300 §3.1).
ROOM_VOLATILE_FIELDS = frozenset({"created_at", "updated_at", "status"})
ASSET_VOLATILE_FIELDS = frozenset({"added_at"})
RULE_VOLATILE_FIELDS = frozenset({"created_at"})


def _as_dict(obj: Any) -> dict:
    if obj is None:
        return {}
    if isinstance(obj, Mapping):
        return copy.deepcopy(dict(obj))
    return obj.as_dict()


def _without(d: Mapping[str, Any], keys: Iterable[str]) -> dict:
    drop = set(keys)
    return {k: v for k, v in d.items() if k not in drop}


def _sorted_value(value: Any) -> Any:
    """Sort lists of scalars and lists of collaborator dicts so SDK ordering never changes the hash."""
    if isinstance(value, dict):
        return {k: _sorted_value(v) for k, v in value.items()}
    if isinstance(value, list):
        items = [_sorted_value(v) for v in value]
        if all(isinstance(v, (str, int, float, bool)) for v in items):
            return sorted(items, key=lambda v: (type(v).__name__, v))
        if all(isinstance(v, dict) for v in items):
            return sorted(items, key=lambda v: (str(v.get("collaborator_alias", "")), sha256_of(v)))
        return items
    return value


def normalize_room(raw: Mapping[str, Any] | None) -> tuple[dict | None, dict | None]:
    """Return ``(room, output_catalog)`` with volatile fields removed and lists sorted."""
    if raw is None:
        return None, None
    room = _without(raw, ROOM_VOLATILE_FIELDS)
    output_catalog = room.pop("output_catalog", None) or None
    return _sorted_value(room), (_sorted_value(dict(output_catalog)) if output_catalog else None)


def normalize_assets(raw: Iterable[Mapping[str, Any]]) -> list[dict]:
    assets = [_sorted_value(_without(a, ASSET_VOLATILE_FIELDS)) for a in raw]
    return sorted(assets, key=lambda a: (str(a.get("asset_type", "")), str(a.get("name", ""))))


def normalize_rules(raw: Iterable[Mapping[str, Any]]) -> list[dict]:
    rules = [_sorted_value(_without(r, RULE_VOLATILE_FIELDS)) for r in raw]
    return sorted(rules, key=lambda r: (str(r.get("rule_id", "")), sha256_of(r)))


def normalize_grants(privilege_assignments: Iterable[Mapping[str, Any]]) -> list[dict]:
    merged: dict[str, set[str]] = {}
    for pa in privilege_assignments:
        principal = str(pa.get("principal", ""))
        merged.setdefault(principal, set()).update(str(p) for p in pa.get("privileges") or [])
    return [{"principal": p, "privileges": sorted(privs)} for p, privs in sorted(merged.items())]


@dataclass(frozen=True)
class LiveSnapshot:
    room: dict | None
    assets: list[dict] = field(default_factory=list)
    rules: list[dict] = field(default_factory=list)
    grants: list[dict] = field(default_factory=list)
    output_catalog: dict | None = None

    @property
    def exists(self) -> bool:
        return self.room is not None

    def to_dict(self) -> dict:
        return {
            "version": SNAPSHOT_VERSION,
            "room": copy.deepcopy(self.room),
            "assets": copy.deepcopy(self.assets),
            "rules": copy.deepcopy(self.rules),
            "grants": copy.deepcopy(self.grants),
            "output_catalog": copy.deepcopy(self.output_catalog),
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "LiveSnapshot":
        """Load a snapshot written by ``to_dict`` (re-normalized, so hand-edited files hash consistently)."""
        version = d.get("version", SNAPSHOT_VERSION)
        if version != SNAPSHOT_VERSION:
            raise ValueError(f"unsupported snapshot version {version!r}")
        room = d.get("room")
        return cls(
            room=_sorted_value(_without(room, ROOM_VOLATILE_FIELDS | {"output_catalog"})) if room is not None else None,
            assets=normalize_assets(d.get("assets") or []),
            rules=normalize_rules(d.get("rules") or []),
            grants=normalize_grants(d.get("grants") or []),
            output_catalog=_sorted_value(dict(d["output_catalog"])) if d.get("output_catalog") else None,
        )

    @classmethod
    def from_raw(
        cls,
        room: Mapping[str, Any] | None,
        assets: Iterable[Mapping[str, Any]] = (),
        rules: Iterable[Mapping[str, Any]] = (),
        privilege_assignments: Iterable[Mapping[str, Any]] = (),
    ) -> "LiveSnapshot":
        """Build from raw SDK ``.as_dict()`` payloads (recorded fixtures or live reads)."""
        norm_room, output_catalog = normalize_room(room)
        if norm_room is None:
            return cls(room=None)
        return cls(
            room=norm_room,
            assets=normalize_assets(assets),
            rules=normalize_rules(rules),
            grants=normalize_grants(privilege_assignments),
            output_catalog=output_catalog,
        )

    def sha256(self) -> str:
        return sha256_of(self.to_dict())

    @classmethod
    def read(cls, w: Any, room_name: str, *, retry_opts: Mapping[str, Any] | None = None) -> "LiveSnapshot":
        """Read the live state of ``room_name``. An absent room gives ``room=None`` and empty lists.

        Retryable errors (429/5xx) are retried; if they persist a ``RemoteError`` (exit 40) is raised.
        """
        from databricks.sdk.errors import NotFound

        opts = dict(retry_opts or {})

        def call(fn: Callable[[], Any]) -> Any:
            try:
                return retry(fn, **opts)
            except NotFound:
                raise
            except Exception as exc:  # noqa: BLE001
                if is_retryable(exc):
                    raise RemoteError(f"live snapshot read of clean room {room_name!r} failed: {exc}") from exc
                raise

        try:
            room = _as_dict(call(lambda: w.clean_rooms.get(room_name)))
        except NotFound:
            return cls(room=None)
        assets = call(lambda: _read_assets(w, room_name))
        rules = call(lambda: [_as_dict(r) for r in w.clean_room_auto_approval_rules.list(room_name)])
        assignments = call(lambda: _read_grants(w, room_name))
        return cls.from_raw(room, assets, rules, assignments)


def _read_assets(w: Any, room_name: str) -> list[dict]:
    """Every asset in full. ``clean_room_assets.list`` omits the notebook details (runners, etag,
    content), so each listed asset is re-read with ``get`` (checked live 2026-12-09)."""
    out: list[dict] = []
    for a in w.clean_room_assets.list(room_name):
        listed = _as_dict(a)
        out.append(_as_dict(w.clean_room_assets.get(room_name, a.asset_type, a.name))
                   if hasattr(a, "asset_type") else listed)
    return out


def _read_grants(w: Any, room_name: str) -> list[dict]:
    """All privilege assignments on the clean room, following ``next_page_token``."""
    out: list[dict] = []
    page_token: str | None = None
    while True:
        kwargs = {"page_token": page_token} if page_token else {}
        resp = _as_dict(w.grants.get("CLEAN_ROOM", room_name, **kwargs))
        out.extend(resp.get("privilege_assignments") or [])
        page_token = resp.get("next_page_token")
        if not page_token:
            return out
