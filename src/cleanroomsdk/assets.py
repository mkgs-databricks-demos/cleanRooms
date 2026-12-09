"""Clean room asset operations: add, update, remove and wait until ACTIVE (L200-B, L300 §2.2).

Every SDK call goes through ``util.retry.retry``. Helpers are idempotent so the apply executor, the
collaborator kit (session 12) and verify probes (session 15) can re-run them:

- ``add_asset``: an asset that already exists is not re-created (``converged``); it is still waited on.
- ``remove_asset``: an absent asset is ``converged``.
- ``wait_active``: polls ``w.clean_room_assets.get`` every 30 s for up to 10 minutes (restricted-egress
  rooms can take that long). ``PENDING`` keeps polling; ``PERMISSION_DENIED`` fails at once with a fix
  hint (``AssetPermissionDenied``); the ceiling raises ``RemoteError`` (exit 40).

The clock and sleep are injectable (``poll_opts``) so tests run instantly.
"""
from __future__ import annotations

import time
from enum import Enum
from typing import Any, Callable, Mapping

from cleanroomsdk.errors import CleanRoomSdkError, ExitCode, RemoteError
from cleanroomsdk.util.retry import retry

CONVERGED = "converged"
APPLIED = "applied"

POLL_INTERVAL_SECONDS = 30.0
POLL_TIMEOUT_SECONDS = 600.0

PERMISSION_HINT = ("the adding principal needs SELECT (tables/views), READ VOLUME (volumes) or read access "
                   "to the notebook, plus USE CATALOG / USE SCHEMA on the parent objects; grant them and re-run "
                   "apply (it resumes)")


class AssetPermissionDenied(CleanRoomSdkError):
    """The asset reached ``PERMISSION_DENIED``. Not retryable without a grant change."""
    exit_code = ExitCode.REMOTE


def _as_dict(obj: Any) -> dict:
    if obj is None:
        return {}
    if isinstance(obj, Mapping):
        return dict(obj)
    return obj.as_dict()


def _value(v: Any) -> Any:
    return v.value if isinstance(v, Enum) else v


def _asset_type(t: Any):
    from databricks.sdk.service.cleanrooms import CleanRoomAssetAssetType

    return t if isinstance(t, CleanRoomAssetAssetType) else CleanRoomAssetAssetType(str(_value(t)))


def _to_asset(asset: Any):
    from databricks.sdk.service.cleanrooms import CleanRoomAsset

    return asset if isinstance(asset, CleanRoomAsset) else CleanRoomAsset.from_dict(dict(asset))


def _call(fn, retry_opts: Mapping[str, Any] | None):
    return retry(fn, **dict(retry_opts or {}))


def get_asset(w: Any, room: str, asset_type: Any, name: str, *,
              retry_opts: Mapping[str, Any] | None = None) -> dict | None:
    """The live asset as a dict, or ``None`` when it does not exist."""
    from databricks.sdk.errors import NotFound

    try:
        return _as_dict(_call(lambda: w.clean_room_assets.get(room, _asset_type(asset_type), name), retry_opts))
    except NotFound:
        return None


def wait_active(w: Any, room: str, asset_type: Any, name: str, *, interval: float = POLL_INTERVAL_SECONDS,
                timeout: float = POLL_TIMEOUT_SECONDS, sleep: Callable[[float], None] = time.sleep,
                clock: Callable[[], float] = time.monotonic,
                retry_opts: Mapping[str, Any] | None = None) -> dict:
    """Poll until the asset is ``ACTIVE`` and return it."""
    deadline = clock() + timeout
    while True:
        live = get_asset(w, room, asset_type, name, retry_opts=retry_opts)
        status = str(_value((live or {}).get("status")) or "")
        if status == "ACTIVE":
            return live or {}
        if status == "PERMISSION_DENIED":
            raise AssetPermissionDenied(f"asset {name!r} in clean room {room!r} is PERMISSION_DENIED: "
                                        f"{PERMISSION_HINT}")
        if clock() >= deadline:
            raise RemoteError(f"asset {name!r} in clean room {room!r} not ACTIVE after {timeout:.0f}s "
                              f"(status {status or 'absent'}); re-run apply to resume")
        sleep(interval)


def _wait(w: Any, room: str, asset_type: Any, name: str, poll_opts: Mapping[str, Any] | None,
          retry_opts: Mapping[str, Any] | None) -> dict:
    return wait_active(w, room, asset_type, name, retry_opts=retry_opts, **dict(poll_opts or {}))


def add_asset(w: Any, room: str, asset: Any, *, wait: bool = True, poll_opts: Mapping[str, Any] | None = None,
              retry_opts: Mapping[str, Any] | None = None) -> tuple[str, dict]:
    """Add ``asset`` (``CleanRoomAsset`` or its dict) unless it exists; then wait until ``ACTIVE``.
    Returns ``(status, live_asset)``."""
    a = _to_asset(asset)
    status = CONVERGED
    live = get_asset(w, room, a.asset_type, a.name, retry_opts=retry_opts)
    if live is None:
        live = _as_dict(_call(lambda: w.clean_room_assets.create(room, a), retry_opts))
        status = APPLIED
    if wait:
        live = _wait(w, room, a.asset_type, a.name, poll_opts, retry_opts)
    return status, live


def update_asset(w: Any, room: str, asset: Any, *, live_name: str | None = None, wait: bool = True,
                 poll_opts: Mapping[str, Any] | None = None,
                 retry_opts: Mapping[str, Any] | None = None) -> dict:
    """Update an existing asset in place (runners, partitions, notebook content, JAR fields).
    ``live_name`` is the name the room reports when it differs (``overlap.ipynb`` vs ``overlap``)."""
    a = _to_asset(asset)
    name = live_name or a.name
    updated = _as_dict(_call(lambda: w.clean_room_assets.update(room, a.asset_type, name, a), retry_opts))
    if wait:
        updated = _wait(w, room, a.asset_type, name, poll_opts, retry_opts)
    return updated


def remove_asset(w: Any, room: str, asset_type: Any, name: str, *,
                 retry_opts: Mapping[str, Any] | None = None) -> str:
    """Remove the asset. Absent -> ``converged``."""
    from databricks.sdk.errors import NotFound

    if get_asset(w, room, asset_type, name, retry_opts=retry_opts) is None:
        return CONVERGED
    try:
        _call(lambda: w.clean_room_assets.delete(room, _asset_type(asset_type), name), retry_opts)
    except NotFound:
        return CONVERGED
    return APPLIED
