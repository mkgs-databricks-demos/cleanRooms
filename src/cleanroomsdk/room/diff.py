"""Diff engine: ResolvedManifest vs LiveSnapshot -> deterministic Plan (L200-B, L300 §3.2-§3.3).

``FIELD_CLASS`` is the single source of truth for how each changed field is treated. Every action's
``field_class`` and ``destructive`` flag is read from it.

- FIXED drift (name, cloud, region, egress, package provider, collaborators) is reported in
  ``plan.fixed_drift`` and never turned into an action; ``write_plan`` raises exit 20 after rendering.
- Destructive actions (asset remove, asset ``local_name`` change, grant revoke, rule delete) are always
  listed; apply runs them only when the plan was made with ``allow_destructive``.
- Only assets owned by the creator alias are diffed; a partner's assets are never removed.
- The output catalog is create-once and never deleted.

Pure: no SDK calls. Desired state comes from ``cleanroomsdk.builders`` (session 05); the only I/O is the
optional injected ``notebook_exporter`` used to hash notebook content.
"""
from __future__ import annotations

from enum import Enum
from pathlib import PurePosixPath
from typing import Any, Mapping

from cleanroomsdk import builders
from cleanroomsdk.errors import ManifestError
from cleanroomsdk.manifest.model import ResolvedManifest
from cleanroomsdk.room import default_rules
from cleanroomsdk.room.plan import (
    PHASE_ASSETS,
    PHASE_CREATE_ROOM,
    PHASE_GRANTS,
    PHASE_OUTPUT_CATALOG,
    PHASE_ROOM_UPDATE,
    PHASE_RULES,
    Action,
    Plan,
    compute_plan_sha256,
    make_plan_id,
    order_actions,
    utc_now_iso,
)
from cleanroomsdk.room.snapshot import LiveSnapshot
from cleanroomsdk.util.hashing import sha256_of


class FieldClass(str, Enum):
    FIXED = "FIXED"
    MUTABLE_ROOM = "MUTABLE_ROOM"
    MUTABLE_ASSET = "MUTABLE_ASSET"
    MUTABLE_GOV = "MUTABLE_GOV"
    DESTRUCTIVE = "DESTRUCTIVE"


F = FieldClass

# L300 §3.2: the single classification table. Room paths are CleanRoom.as_dict() paths; the others
# are "<object>.<change>" keys used by the diff below.
FIELD_CLASS: dict[str, tuple[FieldClass, ...]] = {
    "name": (F.FIXED,),
    "remote_detailed_info.cloud_vendor": (F.FIXED,),
    "remote_detailed_info.region": (F.FIXED,),
    "remote_detailed_info.egress_network_policy": (F.FIXED,),
    "remote_detailed_info.package_provider_collaborator_alias": (F.FIXED,),
    "remote_detailed_info.collaborators": (F.FIXED,),
    "enable_shared_output": (F.MUTABLE_ROOM,),
    "owner": (F.MUTABLE_ROOM,),
    "comment": (F.MUTABLE_ROOM,),
    "room.create": (F.MUTABLE_ROOM,),
    "asset.add": (F.MUTABLE_ASSET,),
    "asset.update": (F.MUTABLE_ASSET,),
    "asset.remove": (F.MUTABLE_ASSET, F.DESTRUCTIVE),
    "asset.local_name": (F.MUTABLE_ASSET, F.DESTRUCTIVE),
    "grant.add": (F.MUTABLE_GOV,),
    "grant.remove": (F.MUTABLE_GOV, F.DESTRUCTIVE),
    "rule.add": (F.MUTABLE_GOV,),
    "rule.update": (F.MUTABLE_GOV,),
    "rule.delete": (F.MUTABLE_GOV, F.DESTRUCTIVE),
    "output_catalog.create": (F.MUTABLE_GOV,),
}

FIXED_PATHS: tuple[str, ...] = tuple(p for p, c in FIELD_CLASS.items() if c == (F.FIXED,))
ROOM_MUTABLE_PATHS: tuple[str, ...] = ("comment", "enable_shared_output", "owner")


def classify(key: str) -> tuple[FieldClass, ...]:
    try:
        return FIELD_CLASS[key]
    except KeyError as e:  # a missing key is a bug in this module, never a manifest problem
        raise KeyError(f"no FIELD_CLASS entry for {key!r}") from e


def is_destructive(key: str) -> bool:
    return F.DESTRUCTIVE in classify(key)


def _action(key: str, *, phase: int, op: str, type: str, name: str, rank: int = 0,
            detail: dict | None = None, note: str = "") -> Action:
    classes = classify(key)
    return Action(phase=phase, op=op, type=type, name=name, rank=rank, field_class=tuple(c.value for c in classes),
                  destructive=F.DESTRUCTIVE in classes, detail=detail or {}, note=note)


# ------------------------------------------------------------------------------------- helpers

def _enum_value(v: Any) -> Any:
    return v.value if isinstance(v, Enum) else v


def _fold(v: Any) -> Any:
    return v.casefold() if isinstance(v, str) else v


def _egress_view(policy: Mapping[str, Any] | None) -> dict:
    """Comparable egress: restriction mode plus sorted FQDN allowlist (absent list == empty)."""
    ia = (policy or {}).get("internet_access") or {}
    dests = sorted(str(d.get("destination", "")).casefold() for d in ia.get("allowed_internet_destinations") or [])
    return {"restriction_mode": ia.get("restriction_mode"), "allowed_internet_destinations": dests}


def _collaborators_view(rdi: Mapping[str, Any]) -> list[dict]:
    """Live collaborators by alias (creator included), with global metastore id and invite email."""
    by_alias: dict[str, dict] = {}
    for c in list(rdi.get("collaborators") or []) + ([rdi["creator"]] if rdi.get("creator") else []):
        alias = str(c.get("collaborator_alias", ""))
        entry = by_alias.setdefault(alias, {"alias": alias})
        if c.get("global_metastore_id"):
            entry["global_metastore_id"] = c["global_metastore_id"]
        if c.get("invite_recipient_email"):
            entry["email"] = c["invite_recipient_email"]
    return [by_alias[a] for a in sorted(by_alias)]


def _desired_collaborators(m: ResolvedManifest, creator_gmid: str | None) -> list[dict]:
    out = [{"alias": m.creator_alias, **({"global_metastore_id": creator_gmid} if creator_gmid else {})}]
    out += [{"alias": c.alias, "global_metastore_id": c.global_metastore_id, "email": c.email}
            for c in m.collaborators]
    return sorted(out, key=lambda c: c["alias"])


def _collaborators_match(desired: list[dict], live: list[dict]) -> bool:
    """Same alias set; per alias the metastore id matches, and the email when both sides carry it
    (the live creator entry has no invite email, and live invitees carry no workspace id)."""
    d_by, l_by = {c["alias"]: c for c in desired}, {c["alias"]: c for c in live}
    if set(d_by) != set(l_by):
        return False
    for alias, d in d_by.items():
        lv = l_by[alias]
        for k in ("global_metastore_id", "email"):
            if k in d and k in lv and _fold(d[k]) != _fold(lv[k]):
                return False
    return True


def desired_fixed_settings(m: ResolvedManifest, creator_gmid: str | None = None) -> dict[str, Any]:
    """The manifest's value for every FIXED path, in comparable form (also rendered in plan.md)."""
    egress = builders.build_egress_policy(m).as_dict()
    return {
        "name": m.name,
        "remote_detailed_info.cloud_vendor": m.cloud,
        "remote_detailed_info.region": m.region,
        "remote_detailed_info.egress_network_policy": _egress_view(egress),
        "remote_detailed_info.package_provider_collaborator_alias": m.package_provider,
        "remote_detailed_info.collaborators": _desired_collaborators(m, creator_gmid),
    }


def live_fixed_settings(room: Mapping[str, Any]) -> dict[str, Any]:
    rdi = room.get("remote_detailed_info") or {}
    return {
        "name": room.get("name"),
        "remote_detailed_info.cloud_vendor": rdi.get("cloud_vendor"),
        "remote_detailed_info.region": rdi.get("region"),
        "remote_detailed_info.egress_network_policy": _egress_view(rdi.get("egress_network_policy")),
        "remote_detailed_info.package_provider_collaborator_alias": rdi.get("package_provider_collaborator_alias"),
        "remote_detailed_info.collaborators": _collaborators_view(rdi),
    }


def diff_fixed(m: ResolvedManifest, room: Mapping[str, Any], creator_gmid: str | None = None) -> list[dict]:
    """FIXED drift entries ``{path, field_class, desired, live}``, in FIELD_CLASS order."""
    desired, live = desired_fixed_settings(m, creator_gmid), live_fixed_settings(room)
    drift = []
    for path in FIXED_PATHS:
        d, lv = desired[path], live[path]
        if path == "remote_detailed_info.collaborators":
            same = _collaborators_match(d, lv)
        elif path == "remote_detailed_info.egress_network_policy":
            same = d == lv
        else:
            same = _fold(d or None) == _fold(lv or None)
        if not same:
            drift.append({"path": path, "field_class": F.FIXED.value, "desired": d, "live": lv})
    return drift


def _room_mutable(room: Mapping[str, Any]) -> dict[str, Any]:
    rdi = room.get("remote_detailed_info") or {}
    shared = room.get("enable_shared_output", rdi.get("enable_shared_output"))
    return {"comment": room.get("comment") or None, "enable_shared_output": bool(shared),
            "owner": room.get("owner") or None}


def diff_room(m: ResolvedManifest, room: Mapping[str, Any]) -> list[Action]:
    """One ``update room`` action covering every changed MUTABLE_ROOM field."""
    desired = {"comment": m.comment or None, "enable_shared_output": bool(m.shared_output), "owner": m.owner}
    live = _room_mutable(room)
    changes = {k: {"from": live[k], "to": desired[k]} for k in ROOM_MUTABLE_PATHS if live[k] != desired[k]}
    if not changes:
        return []
    # all three fields share one class; the key names the first changed field for the lookup
    return [_action(next(iter(changes)), phase=PHASE_ROOM_UPDATE, op="update", type="room", name=m.name,
                    detail={"changes": changes}, note="update " + ", ".join(changes))]


# --------------------------------------------------------------------------------------- assets

def _asset_key_name(asset_type: str, name: str) -> str:
    """Match key for an asset name. Notebooks may come back with their file extension
    (`overlap.ipynb`) while the builders name them by stem (`overlap`)."""
    return PurePosixPath(name).stem if asset_type == "NOTEBOOK_FILE" else name


_LOCAL_DETAILS = ("table_local_details", "view_local_details", "foreign_table_local_details",
                  "volume_local_details")


def _local_name(a: Mapping[str, Any]) -> str | None:
    for k in _LOCAL_DETAILS:
        if a.get(k) and a[k].get("local_name"):
            return a[k]["local_name"]
    return None


def _asset_view(a: Mapping[str, Any], *, content_known: bool) -> dict:
    """Comparable mutable fields of one asset (desired builder output or live ``as_dict()``)."""
    t = str(_enum_value(a.get("asset_type")))
    view: dict[str, Any] = {}
    if t == "TABLE":
        view["partitions"] = sorted((sha256_of(p) for p in (a.get("table_local_details") or {}).get("partitions") or []))
    if t == "NOTEBOOK_FILE":
        nb = a.get("notebook") or {}
        view["runners"] = sorted(nb.get("runner_collaborator_aliases") or [])
        for k in ("environment_version", "description"):
            if nb.get(k) is not None:
                view[k] = nb[k]
        if content_known and nb.get("notebook_content"):
            view["content_sha256"] = sha256_of(nb["notebook_content"])
    if t == "JAR_ANALYSIS":
        ja = a.get("jar_analysis") or {}
        view["runners"] = sorted(ja.get("runner_collaborator_aliases") or [])
        view["main_class_name"] = ja.get("main_class_name")
        view["central_jar_file_paths"] = sorted(ja.get("central_jar_file_paths") or [])
        for k in ("environment_version", "description"):
            if ja.get(k) is not None:
                view[k] = ja[k]
    return view


def _asset_detail(a: Mapping[str, Any], view: Mapping[str, Any]) -> dict:
    detail: dict[str, Any] = {"asset_type": str(_enum_value(a.get("asset_type")))}
    if _local_name(a):
        detail["local_name"] = _local_name(a)
    detail.update({k: v for k, v in view.items() if v not in (None, [], "")})
    return detail


def _changed_fields(desired: Mapping[str, Any], live: Mapping[str, Any]) -> dict:
    """Fields that differ. A field the live side does not report (description, environment_version,
    notebook content) is only compared when present on both sides, so a re-plan stays a no-op."""
    out = {}
    for k in sorted(set(desired) | set(live)):
        if k in ("runners", "partitions", "main_class_name", "central_jar_file_paths"):
            if desired.get(k) != live.get(k):
                out[k] = {"from": live.get(k), "to": desired.get(k)}
        elif k in desired and k in live and desired[k] != live[k]:
            out[k] = {"from": live[k], "to": desired[k]}
    return out


def diff_assets(m: ResolvedManifest, live_assets: list[dict], notebook_exporter=None) -> list[Action]:
    content_known = notebook_exporter is not None
    exporter = notebook_exporter or (lambda _path: "")
    desired: dict[tuple[str, str], dict] = {}
    for built in builders.build_assets(m, exporter):
        d = built.as_dict()
        t = str(_enum_value(d["asset_type"]))
        desired[(t, _asset_key_name(t, d["name"]))] = d
    live: dict[tuple[str, str], dict] = {}
    for a in live_assets:
        owner = a.get("owner_collaborator_alias")
        if owner and owner != m.creator_alias:
            continue  # a collaborator's asset: not ours to manage
        t = str(_enum_value(a.get("asset_type")))
        live[(t, _asset_key_name(t, str(a.get("name", ""))))] = a

    actions: list[Action] = []
    for key in sorted(set(desired) | set(live)):
        t, _ = key
        rank = builders.asset_rank(t)
        d, lv = desired.get(key), live.get(key)
        if d is not None:
            dview = _asset_view(d, content_known=content_known)
        if lv is None:
            actions.append(_action("asset.add", phase=PHASE_ASSETS, op="add", type=t, name=d["name"], rank=rank,
                                   detail=_asset_detail(d, dview)))
        elif d is None:
            lname = str(lv.get("name", ""))
            actions.append(_action("asset.remove", phase=PHASE_ASSETS, op="remove", type=t, name=lname, rank=rank,
                                   detail=_asset_detail(lv, {}),
                                   note="not in the manifest; removing it breaks runs that use it"))
        elif _local_name(d) != _local_name(lv):
            note = f"local_name {_local_name(lv)} -> {_local_name(d)} cannot change in place: remove + add"
            actions.append(_action("asset.local_name", phase=PHASE_ASSETS, op="remove", type=t,
                                   name=str(lv.get("name", "")), rank=rank, detail=_asset_detail(lv, {}), note=note))
            actions.append(_action("asset.local_name", phase=PHASE_ASSETS, op="add", type=t, name=d["name"],
                                   rank=rank, detail=_asset_detail(d, dview), note=note))
        else:
            changes = _changed_fields(dview, _asset_view(lv, content_known=content_known))
            if changes:
                note = "update " + ", ".join(changes)
                if t in ("NOTEBOOK_FILE", "JAR_ANALYSIS") and "content_sha256" in changes:
                    note += "; new version, approvals reset"
                detail = {**_asset_detail(d, dview), "changes": changes}
                if str(lv.get("name", "")) != d["name"]:
                    detail["live_name"] = lv.get("name")
                actions.append(_action("asset.update", phase=PHASE_ASSETS, op="update", type=t, name=d["name"],
                                       rank=rank, detail=detail, note=note))
    return actions


# ----------------------------------------------------------------------------------- governance

def diff_output_catalog(m: ResolvedManifest, live: Mapping[str, Any] | None) -> tuple[list[Action], list[str]]:
    """Create-once. A live catalog with another name is a warning, never a change."""
    live = live or {}
    name, status = live.get("catalog_name"), str(_enum_value(live.get("status")) or "")
    if name and status != "NOT_CREATED":
        if name != m.output_catalog:
            return [], [f"output catalog is {name!r} but the manifest names {m.output_catalog!r}; the output "
                        "catalog is create-once and is not changed"]
        return [], []
    return [_action("output_catalog.create", phase=PHASE_OUTPUT_CATALOG, op="create", type="output_catalog",
                    name=m.output_catalog, detail={"catalog_name": m.output_catalog},
                    note="create-once; skipped (not failed) on the metastore catalog quota")], []


_RULE_FIELDS = ("runner_collaborator_alias", "author_scope", "author_collaborator_alias")


def _rule_key(r: Mapping[str, Any]) -> tuple:
    return tuple(str(_enum_value(r.get(k)) or "") for k in _RULE_FIELDS)


def _rule_name(key: tuple) -> str:
    runner, scope, author = key
    return f"{author or scope or '*'}->{runner}"


UNMANAGED_RULE_WARNING = default_rules.UNMANAGED_RULE_WARNING


def diff_rules(m: ResolvedManifest, live_rules: list[dict]) -> tuple[list[Action], list[str]]:
    """Rules declared in the manifest are added when missing. D8 (owner, 2026-12-09): a live rule the
    manifest does not declare (e.g. the platform's ``partner_a->creator`` rule after a same-metastore
    self-invite) is never deleted; it is reported as an ``unmanaged_auto_approval_rule`` warning.
    Session 22: each such rule is classified ``platform_default`` or ``undeclared``
    (``cleanroomsdk.room.default_rules``, by shape: the snapshot carries no rule timestamps); platform
    defaults are listed first, then undeclared rules, then one removal runbook note."""
    desired = {_rule_key(r.as_dict()): r.as_dict() for r in builders.build_rules(m)}
    live: dict[tuple, dict] = {}
    for r in live_rules:
        live.setdefault(_rule_key(r), r)
    actions: list[Action] = []
    unmanaged: list[dict] = []
    for key in sorted(set(desired) | set(live)):
        detail = {k: v for k, v in zip(_RULE_FIELDS, key) if v}
        if key not in live:
            actions.append(_action("rule.add", phase=PHASE_RULES, op="add", type="rule", name=_rule_name(key),
                                   detail=detail))
        elif key not in desired:
            unmanaged.append(live[key])
    aliases = {m.creator_alias, *(c.alias for c in m.collaborators)}
    classified = default_rules.classify_rules(unmanaged, aliases=aliases)
    warnings = [default_rules.warning_for(c) for c in classified]
    if warnings:
        warnings.append(default_rules.removal_warning())
    return actions, warnings


def diff_grants(m: ResolvedManifest, live_grants: list[dict]) -> list[Action]:
    """Per principal: one ``grant`` (adds) and one destructive ``revoke`` (removals) when needed.
    The room owner holds no grant (it owns the room) and is never revoked."""
    desired = {p: sorted(str(_enum_value(x)) for x in privs) for p, privs in builders.desired_grants(m).items()}
    # The owner holds every privilege by ownership and the Grants API never lists it, so the owner is
    # left out on both sides (dev runs every role as the owner; dev integration run, attempt 4).
    desired.pop(m.owner, None)
    live = {g["principal"]: sorted(g.get("privileges") or []) for g in live_grants if g.get("principal") != m.owner}
    actions = []
    for principal in sorted(set(desired) | set(live)):
        want, have = set(desired.get(principal, ())), set(live.get(principal, ()))
        if want - have:
            actions.append(_action("grant.add", phase=PHASE_GRANTS, op="grant", type="grant", name=principal,
                                   detail={"principal": principal, "add": sorted(want - have)}))
        if have - want:
            actions.append(_action("grant.remove", phase=PHASE_GRANTS, op="revoke", type="grant", name=principal,
                                   detail={"principal": principal, "remove": sorted(have - want)},
                                   note="privilege not in the manifest"))
    return actions


# ----------------------------------------------------------------------------------------- plan

def compute_plan(manifest: ResolvedManifest, snapshot: LiveSnapshot, author: str, allow_destructive: bool = False,
                 *, creator_global_metastore_id: str | None = None, target: str | None = None,
                 notebook_exporter=None, created_at: str | None = None) -> Plan:
    """Diff ``manifest`` against ``snapshot`` and return the ordered, hashed Plan.

    ``creator_global_metastore_id`` (the creating workspace's ``cloud:region:uuid``) is required to
    plan a create; for an existing room it is optional and, when given, also checked as fixed.
    ``notebook_exporter(path) -> base64`` enables notebook content comparison (otherwise content is
    not compared). ``created_at`` (UTC ``YYYY-MM-DDTHH:MM:SSZ``) defaults to now; it feeds ``plan_id``
    but not ``plan_sha256``. Fixed drift is returned in the plan, not raised: call ``write_plan``.
    """
    m = manifest
    actions: list[Action] = []
    fixed_drift: list[dict] = []
    warnings: list[str] = list(m.deprecations)
    room = snapshot.room
    if room is None:
        if not creator_global_metastore_id:
            raise ManifestError("creator_global_metastore_id is required to plan the creation of "
                                f"clean room {m.name!r}")
        create = builders.build_clean_room(m, creator_global_metastore_id=creator_global_metastore_id).as_dict()
        actions.append(_action("room.create", phase=PHASE_CREATE_ROOM, op="create", type="room", name=m.name,
                               detail=create, note="create_and_wait, then assert fixed settings"))
    else:
        fixed_drift = diff_fixed(m, room, creator_global_metastore_id)
        actions += diff_room(m, room)
    actions += diff_assets(m, list(snapshot.assets) if room is not None else [], notebook_exporter)
    oc_actions, oc_warnings = diff_output_catalog(m, snapshot.output_catalog if room is not None else None)
    actions += oc_actions
    warnings += oc_warnings
    rule_actions, rule_warnings = diff_rules(m, list(snapshot.rules) if room is not None else [])
    actions += rule_actions
    warnings += rule_warnings
    actions += diff_grants(m, list(snapshot.grants) if room is not None else [])

    ordered = order_actions(actions)
    live_sha = snapshot.sha256()
    plan_sha = compute_plan_sha256(m.sha256, live_sha, ordered, allow_destructive)
    created = created_at or utc_now_iso()
    return Plan(room=m.name, target=target or m.env, author=author, manifest_sha256=m.sha256,
                live_snapshot_sha256=live_sha, room_exists=room is not None, allow_destructive=bool(allow_destructive),
                fixed_settings=desired_fixed_settings(m, creator_global_metastore_id), fixed_drift=tuple(fixed_drift),
                actions=tuple(ordered), warnings=tuple(warnings), plan_sha256=plan_sha, created_at=created,
                plan_id=make_plan_id(created, plan_sha))
