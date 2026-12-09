"""Desired-state builders: pure functions from ResolvedManifest to databricks-sdk request objects.

L300 \u00a72.1-\u00a72.3, updated by the S2 spike (docs/research/2026-12-09_sdk_spike_1209080189a3.md):
- `remote_detailed_info.creator` is output-only and never set. `collaborators` holds the creator entry
  (alias + the creator's OWN global metastore id, no invite fields) plus each invitee with
  global metastore id, invite email and invite workspace id (shape S2).
- In-room UC asset names use the adding collaborator's alias as the catalog
  (`<alias>.<schema>.<object>`); `*_local_details.local_name` is the real `catalog.schema.object`.
  In-room volume paths are `/Volumes/<alias>/<schema>/<volume>/...`.
- Compliance standards are never set on create (the room inherits the workspace profile; preflight P07).
- Auto-approval rules are rejected in packaged rooms.
- D3: the room owner is `m.owner` (first of `owners`); the other owners get MANAGE.
- D4: the output catalog is `m.output_catalog` (default `<room>_output`).

No SDK calls are made here; the only I/O is the injected `notebook_exporter`.
"""
from __future__ import annotations

from pathlib import PurePosixPath
from typing import Callable

from databricks.sdk.service import catalog
from databricks.sdk.service.cleanrooms import (
    CleanRoom,
    CleanRoomAsset,
    CleanRoomAssetAssetType,
    CleanRoomAssetForeignTableLocalDetails,
    CleanRoomAssetJarAnalysis,
    CleanRoomAssetNotebook,
    CleanRoomAssetTableLocalDetails,
    CleanRoomAssetViewLocalDetails,
    CleanRoomAssetVolumeLocalDetails,
    CleanRoomAutoApprovalRule,
    CleanRoomCollaborator,
    CleanRoomOutputCatalog,
    CleanRoomRemoteDetail,
)
from databricks.sdk.service.settings import (
    EgressNetworkPolicy,
    EgressNetworkPolicyInternetAccessPolicy as IAP,
    EgressNetworkPolicyInternetAccessPolicyInternetDestination as Dest,
    EgressNetworkPolicyInternetAccessPolicyInternetDestinationInternetDestinationFilteringProtocol as Proto,
    EgressNetworkPolicyInternetAccessPolicyInternetDestinationInternetDestinationType as DestType,
    EgressNetworkPolicyInternetAccessPolicyRestrictionMode as Mode,
)
from databricks.sdk.service.sharing import Partition

from .errors import ManifestError
from .manifest.model import Asset, ResolvedManifest

NotebookExporter = Callable[[str], str]
"""`notebook_exporter(path) -> base64` (e.g. `w.workspace.export(path, format=ExportFormat.HTML).content`)."""

# Manifest asset `type` -> CleanRoomAsset.asset_type (L300 \u00a72.2)
ASSET_TYPES: dict[str, CleanRoomAssetAssetType] = {
    "table": CleanRoomAssetAssetType.TABLE,
    "view": CleanRoomAssetAssetType.VIEW,
    "metric_view": CleanRoomAssetAssetType.VIEW,
    "foreign_table": CleanRoomAssetAssetType.FOREIGN_TABLE,
    "volume": CleanRoomAssetAssetType.VOLUME,
    "notebook": CleanRoomAssetAssetType.NOTEBOOK_FILE,
    "jar_analysis": CleanRoomAssetAssetType.JAR_ANALYSIS,
}

# Add order: data first, then volumes (JARs), then code that depends on them (L300 \u00a73.3).
ASSET_RANK: dict[CleanRoomAssetAssetType, int] = {
    CleanRoomAssetAssetType.TABLE: 0,
    CleanRoomAssetAssetType.VIEW: 0,
    CleanRoomAssetAssetType.FOREIGN_TABLE: 0,
    CleanRoomAssetAssetType.VOLUME: 1,
    CleanRoomAssetAssetType.NOTEBOOK_FILE: 2,
    CleanRoomAssetAssetType.JAR_ANALYSIS: 3,
}


def asset_rank(asset_type: CleanRoomAssetAssetType | str) -> int:
    """Ordering rank: TABLE/VIEW/FOREIGN_TABLE 0, VOLUME 1, NOTEBOOK_FILE 2, JAR_ANALYSIS 3.

    Accepts the SDK enum, its value (`"NOTEBOOK_FILE"`) or a manifest type (`"notebook"`).
    """
    if isinstance(asset_type, str):
        asset_type = ASSET_TYPES.get(asset_type) or CleanRoomAssetAssetType(asset_type)
    return ASSET_RANK[asset_type]


# ---------------------------------------------------------------------------------------------- room

def build_egress_policy(m: ResolvedManifest) -> EgressNetworkPolicy:
    return EgressNetworkPolicy(internet_access=IAP(
        restriction_mode=Mode.RESTRICTED_ACCESS if m.egress == "restricted" else Mode.FULL_ACCESS,
        allowed_internet_destinations=[
            Dest(destination=fqdn, type=DestType.FQDN, protocol=Proto.TCP)
            for fqdn in m.egress_allowlist] or None))


def build_collaborators(m: ResolvedManifest, creator_global_metastore_id: str) -> list[CleanRoomCollaborator]:
    """Creator (alias + own GMID, no invite fields) followed by every invitee (shape S2)."""
    if not creator_global_metastore_id:
        raise ManifestError("creator_global_metastore_id is required (S2: creator entry needs its own GMID)")
    return [CleanRoomCollaborator(collaborator_alias=m.creator_alias,
                                  global_metastore_id=creator_global_metastore_id)] + [
        CleanRoomCollaborator(
            collaborator_alias=c.alias,
            global_metastore_id=c.global_metastore_id,
            invite_recipient_email=c.email,
            invite_recipient_workspace_id=int(c.workspace_id))
        for c in m.collaborators]


def build_clean_room(m: ResolvedManifest, *, creator_global_metastore_id: str) -> CleanRoom:
    """The `create_room` request (L300 \u00a72.1).

    `creator_global_metastore_id` is the creating workspace's own `cloud:region:uuid` (a runtime fact,
    e.g. from `w.metastores.summary().global_metastore_id`); the manifest does not carry it.
    """
    return CleanRoom(
        name=m.name,
        owner=m.owner,
        comment=m.comment,
        enable_shared_output=m.shared_output,
        remote_detailed_info=CleanRoomRemoteDetail(
            cloud_vendor=m.cloud,
            region=m.region,
            collaborators=build_collaborators(m, creator_global_metastore_id),
            egress_network_policy=build_egress_policy(m),
            package_provider_collaborator_alias=m.package_provider))  # None => approval-based


# -------------------------------------------------------------------------------------------- assets

def _split3(full_name: str) -> tuple[str, str, str]:
    parts = full_name.split(".")
    if len(parts) != 3 or not all(parts):
        raise ManifestError(f"asset local_name must be catalog.schema.object, got {full_name!r}")
    return parts[0], parts[1], parts[2]


def in_room_name(alias: str, local_name: str) -> str:
    """`<alias>.<schema>.<object>` for a UC asset whose real name is `catalog.schema.object`."""
    _, schema, obj = _split3(local_name)
    return f"{alias}.{schema}.{obj}"


def in_room_volume_path(alias: str, volume_path: str) -> str:
    """`/Volumes/<catalog>/<schema>/<volume>/<file>` -> `/Volumes/<alias>/<schema>/<volume>/<file>`."""
    parts = volume_path.split("/")
    if len(parts) < 6 or parts[0] != "" or parts[1] != "Volumes":
        raise ManifestError(f"volume_path must be /Volumes/<catalog>/<schema>/<volume>/<file>, got {volume_path!r}")
    parts[2] = alias
    return "/".join(parts)


def notebook_name(path: str) -> str:
    """In-room notebook name: the file name without extension."""
    return PurePosixPath(path).stem


def notebook_source_path(m: ResolvedManifest, path: str) -> str:
    """Relative notebook paths are relative to the manifest's directory."""
    p = PurePosixPath(path)
    if p.is_absolute():
        return str(p)
    base = PurePosixPath(m.source).parent if m.source else PurePosixPath(".")
    parts: list[str] = list(base.parts)
    for part in p.parts:
        if part == ".":
            continue
        if part == ".." and parts and parts[-1] not in ("/", ".."):
            parts.pop()
        else:
            parts.append(part)
    return str(PurePosixPath(*parts)) if parts else "."


def asset_name(m: ResolvedManifest, a: Asset) -> str:
    """In-room name of a manifest asset (creator assets use `m.creator_alias`)."""
    if a.type == "notebook":
        return notebook_name(a.path or "")
    if a.type == "jar_analysis":
        if not a.name:
            raise ManifestError("jar_analysis asset needs a name")
        return a.name
    if not a.local_name:
        raise ManifestError(f"{a.type} asset needs a local_name")
    return in_room_name(m.creator_alias, a.local_name)


def build_asset(m: ResolvedManifest, a: Asset, notebook_exporter: NotebookExporter | None = None) -> CleanRoomAsset:
    """One CleanRoomAsset (L300 \u00a72.2 table)."""
    if a.type not in ASSET_TYPES:
        raise ManifestError(f"unknown asset type {a.type!r}")
    asset_type = ASSET_TYPES[a.type]
    out = CleanRoomAsset(name=asset_name(m, a), asset_type=asset_type)
    if a.type == "table":
        out.table_local_details = CleanRoomAssetTableLocalDetails(
            local_name=a.local_name,
            partitions=[Partition.from_dict(p) for p in a.partitions] or None)
    elif a.type in ("view", "metric_view"):
        out.view_local_details = CleanRoomAssetViewLocalDetails(local_name=a.local_name)
    elif a.type == "foreign_table":
        out.foreign_table_local_details = CleanRoomAssetForeignTableLocalDetails(local_name=a.local_name)
    elif a.type == "volume":
        out.volume_local_details = CleanRoomAssetVolumeLocalDetails(local_name=a.local_name)
    elif a.type == "notebook":
        if notebook_exporter is None:
            raise ManifestError("build_assets needs a notebook_exporter for notebook assets")
        out.notebook = CleanRoomAssetNotebook(
            notebook_content=notebook_exporter(notebook_source_path(m, a.path or "")),
            runner_collaborator_aliases=list(a.runners) or None,
            environment_version=a.environment_version,
            description=a.description)
    else:  # jar_analysis
        if not a.volume_path:
            raise ManifestError(f"jar_analysis {a.name!r} needs a volume_path")
        out.jar_analysis = CleanRoomAssetJarAnalysis(
            main_class_name=a.main_class,
            central_jar_file_paths=[in_room_volume_path(m.creator_alias, a.volume_path)],
            runner_collaborator_aliases=list(a.runners) or None,
            environment_version=a.environment_version,
            description=a.description)
    return out


def build_assets(m: ResolvedManifest, notebook_exporter: NotebookExporter | None = None) -> list[CleanRoomAsset]:
    """All manifest assets in deterministic add order: (rank, name). `notebook_exporter(path) -> base64`."""
    built = [build_asset(m, a, notebook_exporter) for a in m.assets]
    return sorted(built, key=lambda x: (asset_rank(x.asset_type), x.name))


# ---------------------------------------------------------------------------------------- governance

def build_rules(m: ResolvedManifest) -> list[CleanRoomAutoApprovalRule]:
    """Auto-approval rules. Packaged rooms reject them (S2 c), so any rule there is a validation error."""
    if m.is_packaged and m.auto_approval_rules:
        raise ManifestError("auto-approval rules are not supported in packaged clean rooms (A06)")
    return [CleanRoomAutoApprovalRule(
        runner_collaborator_alias=r.runner_collaborator_alias,
        author_scope=r.author_scope,
        author_collaborator_alias=r.author_collaborator_alias)
        for r in m.auto_approval_rules]


def privilege(name: str) -> catalog.Privilege:
    """Manifest privilege (`EXECUTE CLEAN ROOM TASK`) -> catalog.Privilege (`EXECUTE_CLEAN_ROOM_TASK`)."""
    try:
        return catalog.Privilege(name.strip().upper().replace(" ", "_"))
    except ValueError as e:
        raise ManifestError(f"unknown clean room privilege {name!r}") from e


def desired_grants(m: ResolvedManifest) -> dict[str, tuple[catalog.Privilege, ...]]:
    """principal -> privileges: manifest grants plus MANAGE for every owner after the first (D3).
    Order-preserving and de-duplicated. The room owner itself gets no grant (it owns the room)."""
    out: dict[str, list[catalog.Privilege]] = {}
    for g in m.grants:
        privs = out.setdefault(g.principal, [])
        for p in g.privileges:
            pv = privilege(p)
            if pv not in privs:
                privs.append(pv)
    for owner in m.owners[1:]:
        privs = out.setdefault(owner, [])
        if catalog.Privilege.MANAGE not in privs:
            privs.append(catalog.Privilege.MANAGE)
    return {k: tuple(v) for k, v in out.items()}


def build_grant_changes(m: ResolvedManifest) -> list[catalog.PermissionsChange]:
    """`w.grants.update(securable_type="CLEAN_ROOM", full_name=room, changes=...)` adds for the desired
    state. Removals of live-only grants are computed by the diff (session 06), not here."""
    return [catalog.PermissionsChange(principal=p, add=list(privs))
            for p, privs in desired_grants(m).items()]


def build_output_catalog(m: ResolvedManifest) -> CleanRoomOutputCatalog:
    """`w.clean_rooms.create_output_catalog(room, ...)` request (D4: default `<room>_output`)."""
    return CleanRoomOutputCatalog(catalog_name=m.output_catalog)
