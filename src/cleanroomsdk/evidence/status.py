"""Collaborator status board (L200-D "Status loop back to the creator").

One row per alias (the manifest's creator and collaborators, plus any extra alias the live room lists):

- ``invited``: the alias is in ``remote_detailed_info.collaborators`` (the creator row is always invited).
- ``joined``: the Clean Rooms API exposes no join state for a remote collaborator (spike run 5:
  ``CleanRoomRemoteDetail`` collaborators carry only alias, email, organization and metastore id). Rule
  used: a collaborator has **joined** when the room holds at least one asset whose
  ``owner_collaborator_alias`` is that alias, because only a joined collaborator can contribute assets.
  ``False`` therefore means "not observed", not "declined". The creator has joined when the room exists.
- ``assets_contributed``: count and names of assets owned by the alias.
- ``csp_mismatch``: the room's ``access_restricted == CSP_MISMATCH``. The API reports this for the local
  metastore only, so it is set on the local alias row (``local_collaborator_alias``).
- ``pending_reviews``: notebooks owned by another alias whose ``review_state`` is not ``APPROVED`` and
  that this alias has not approved in ``notebook.reviews``.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping


@dataclass(frozen=True)
class CollaboratorStatus:
    alias: str
    role: str
    invited: bool
    joined: bool
    assets_contributed: int
    asset_names: tuple[str, ...]
    csp_mismatch: bool
    pending_reviews: tuple[str, ...]
    invite_recipient_email: str | None = None
    organization_name: str | None = None

    def as_dict(self) -> dict:
        d = asdict(self)
        d["asset_names"] = list(self.asset_names)
        d["pending_reviews"] = list(self.pending_reviews)
        return d


def _v(x: Any) -> Any:
    return getattr(x, "value", x)


def _approved_by(notebook: Mapping[str, Any], alias: str) -> bool:
    for r in notebook.get("reviews") or []:
        if r.get("reviewer_collaborator_alias") == alias and str(_v(r.get("review_state"))) == "APPROVED":
            return True
    return False


def board_from(manifest: Any, room: Mapping[str, Any] | None, assets: Iterable[Mapping[str, Any]] | None
               ) -> list[CollaboratorStatus]:
    """Pure: build the board from a raw room dict and asset dicts (``.as_dict()`` shapes)."""
    assets = list(assets or [])
    remote = (room or {}).get("remote_detailed_info") or {}
    live = {c.get("collaborator_alias"): c for c in remote.get("collaborators") or [] if c.get("collaborator_alias")}
    creator = manifest.creator_alias
    local = (room or {}).get("local_collaborator_alias") or creator
    csp = str(_v((room or {}).get("access_restricted"))) == "CSP_MISMATCH"
    aliases = list(dict.fromkeys(list(manifest.aliases) + sorted(a for a in live if a not in manifest.aliases)))
    rows = []
    for alias in aliases:
        owned = sorted(str(a.get("name")) for a in assets if a.get("owner_collaborator_alias") == alias)
        pending = sorted(
            str(a.get("name")) for a in assets
            if str(_v(a.get("asset_type"))) == "NOTEBOOK_FILE" and a.get("owner_collaborator_alias") != alias
            and str(_v((a.get("notebook") or {}).get("review_state"))) != "APPROVED"
            and not _approved_by(a.get("notebook") or {}, alias))
        is_creator = alias == creator
        entry = live.get(alias) or {}
        rows.append(CollaboratorStatus(
            alias=alias, role="creator" if is_creator else "collaborator",
            invited=room is not None and (is_creator or alias in live),
            joined=room is not None and (is_creator or bool(owned)),
            assets_contributed=len(owned), asset_names=tuple(owned),
            csp_mismatch=room is not None and csp and alias == local,
            pending_reviews=tuple(pending) if room is not None else (),
            invite_recipient_email=entry.get("invite_recipient_email"),
            organization_name=entry.get("organization_name")))
    return rows


def status_board(w: Any, manifest: Any, room: str) -> list[CollaboratorStatus]:
    """Read the room and its assets (``clean_rooms.get`` + ``clean_room_assets.list/get``) and build the board."""
    from .exporters import read_assets, read_room

    raw = read_room(w, room)
    return board_from(manifest, raw, read_assets(w, room) if raw is not None else [])


def board_to_json(board: Iterable[CollaboratorStatus]) -> str:
    return json.dumps([r.as_dict() for r in board], indent=2, sort_keys=True) + "\n"


def _yn(b: bool) -> str:
    return "yes" if b else "no"


def board_to_markdown(board: Iterable[CollaboratorStatus]) -> str:
    lines = ["| Alias | Role | Invited | Joined | Assets contributed | CSP_MISMATCH | Pending reviews |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in board:
        names = f" ({', '.join(r.asset_names)})" if r.asset_names else ""
        lines.append(f"| {r.alias} | {r.role} | {_yn(r.invited)} | {_yn(r.joined)} | {r.assets_contributed}{names} "
                     f"| {_yn(r.csp_mismatch)} | {', '.join(r.pending_reviews) or '-'} |")
    return "\n".join(lines) + "\n"
