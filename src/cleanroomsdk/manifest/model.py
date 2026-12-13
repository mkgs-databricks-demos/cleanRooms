"""ResolvedManifest: the normalized, typed view every other component consumes.

Schema 1.2 (D3/D4): `owners` and `approvers` are principal lists (user emails or service principal
application IDs, no groups); `output_catalog` defaults to `<room>_output`. A 1.0/1.1 `owner_group`
loads as `owners = (owner_group,)` and is reported as a deprecation (rule A01 warning).

Schema 1.3 (R1): the optional `data_residency` block loads as `DataResidency`; it is None when the
manifest has none (always for 1.0-1.2).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

from .sharing_id import parse_sharing_identifier

FIXED_FIELDS = ("name", "type", "package_provider", "cloud", "region", "egress", "collaborators")


@dataclass(frozen=True)
class Collaborator:
    alias: str
    role: str
    global_metastore_id: str
    workspace_id: int | str
    email: str
    organization_name: str | None = None

    @property
    def cloud(self) -> str:
        return self.global_metastore_id.split(":")[0]

    @property
    def region(self) -> str:
        return self.global_metastore_id.split(":")[1]


@dataclass(frozen=True)
class JarUdf:
    jar: str
    handler: str
    sha256: str
    volume: str | None = None
    language: str = "JAVA"
    function_name: str | None = None


@dataclass(frozen=True)
class Asset:
    type: str
    local_name: str | None = None
    path: str | None = None
    name: str | None = None
    runners: tuple[str, ...] = ()
    environment_version: str | None = None
    volume_path: str | None = None
    main_class: str | None = None
    description: str | None = None
    partitions: tuple[dict, ...] = ()
    jar_udfs: tuple[JarUdf, ...] = ()

    @property
    def key(self) -> str:
        return self.local_name or self.name or self.path or ""


@dataclass(frozen=True)
class Grant:
    principal: str
    privileges: tuple[str, ...]


@dataclass(frozen=True)
class AutoApprovalRule:
    runner_collaborator_alias: str
    author_scope: str | None = None
    author_collaborator_alias: str | None = None


@dataclass(frozen=True)
class DataResidency:
    """Schema 1.3 `data_residency` (R1). `zone` is `eu`, `us`, `any` or a tuple of allowed central
    regions; `contributors` maps party alias -> zone of the data it contributes."""
    zone: str | tuple[str, ...]
    regime: str | None = None
    contributors: tuple[tuple[str, str], ...] = ()
    allow_gpu_cross_geo: bool = False
    notes: str | None = None

    @property
    def allowed_regions(self) -> tuple[str, ...]:
        """The explicit region list when `zone` is a list, else ()."""
        return self.zone if isinstance(self.zone, tuple) else ()

    def contributor_zone(self, alias: str) -> str | None:
        return dict(self.contributors).get(alias)

    def to_dict(self) -> dict[str, Any]:
        return {"regime": self.regime, "zone": list(self.zone) if isinstance(self.zone, tuple) else self.zone,
                "contributors": dict(self.contributors), "allow_gpu_cross_geo": self.allow_gpu_cross_geo,
                "notes": self.notes}

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "DataResidency | None":
        if not d:
            return None
        zone = d["zone"]
        return cls(zone=tuple(zone) if isinstance(zone, list) else zone, regime=d.get("regime"),
                   contributors=tuple((d.get("contributors") or {}).items()),
                   allow_gpu_cross_geo=bool(d.get("allow_gpu_cross_geo", False)), notes=d.get("notes"))


@dataclass(frozen=True)
class ApprovalPolicy:
    required: bool
    separation_of_duties: bool
    ttl_hours: int | None
    allow_destructive: bool


_POLICY_DEFAULTS = {
    "dev": ApprovalPolicy(False, False, None, True),
    "tst": ApprovalPolicy(True, False, 72, False),
    "prd": ApprovalPolicy(True, True, 24, False),
}
_POLICY_FIELDS = ("required", "separation_of_duties", "ttl_hours", "allow_destructive")

# Grant privilege -> principal role (principals_by_role)
ROLE_PRIVILEGES = {
    "runners": "EXECUTE CLEAN ROOM TASK",
    "reviewers": "MODIFY CLEAN ROOM",
    "browsers": "BROWSE",
}


def _dedup(items) -> tuple[str, ...]:
    return tuple(dict.fromkeys(items))


def resolve_policy(d: dict[str, Any], env: str) -> ApprovalPolicy:
    """Built-in target defaults, then the `approval` block, then `policies.<env>`."""
    default = _POLICY_DEFAULTS.get(env, _POLICY_DEFAULTS["prd"])
    merged = {f: getattr(default, f) for f in _POLICY_FIELDS}
    for layer in (d.get("approval") or {}, (d.get("policies") or {}).get(env) or {}):
        merged.update({k: v for k, v in layer.items() if k in _POLICY_FIELDS})
    return ApprovalPolicy(**merged)


def _asset_from_dict(a: dict[str, Any]) -> "Asset":
    udfs = tuple(JarUdf(u["jar"], u["handler"], u["sha256"], u.get("volume"), u.get("language", "JAVA"),
                        u.get("function_name")) for u in a.get("jar_udfs", []))
    return Asset(a["type"], a.get("local_name"), a.get("path"), a.get("name"), tuple(a.get("runners", [])),
                 a.get("environment_version"), a.get("volume_path"), a.get("main_class"),
                 a.get("description"), tuple(a.get("partitions", [])), udfs)


def _grants_from(items) -> tuple["Grant", ...]:
    return tuple(Grant(g["principal"], tuple(g["privileges"])) for g in items or [])


@dataclass(frozen=True)
class ResolvedManifest:
    source: str
    sha256: str
    env: str
    schema_version: str
    regulated: bool
    name: str
    type: str
    package_provider: str | None
    cloud: str
    region: str
    egress: str
    egress_allowlist: tuple[str, ...]
    shared_output: bool
    owners: tuple[str, ...]
    approvers: tuple[str, ...]
    comment: str | None
    expected_compliance_standards: tuple[str, ...]
    creator_alias: str
    collaborators: tuple[Collaborator, ...]
    assets: tuple[Asset, ...]
    grants: tuple[Grant, ...]
    auto_approval_rules: tuple[AutoApprovalRule, ...]
    output_catalog: str
    jobs: tuple[dict, ...]
    approval: ApprovalPolicy
    evidence: dict
    acknowledgements: tuple[str, ...] = ()
    deprecations: tuple[str, ...] = ()
    data_residency: DataResidency | None = None
    raw: dict = field(default_factory=dict, repr=False, compare=False)

    @property
    def owner(self) -> str:
        """The room owner: the first entry of `owners`."""
        return self.owners[0]

    @property
    def aliases(self) -> tuple[str, ...]:
        return (self.creator_alias,) + tuple(c.alias for c in self.collaborators)

    def principals_by_role(self) -> dict[str, tuple[str, ...]]:
        """Principals per role: owners, approvers, and from grants runners (EXECUTE CLEAN ROOM TASK),
        reviewers (MODIFY CLEAN ROOM) and browsers (BROWSE). Order-preserving, de-duplicated."""
        out = {"owners": self.owners, "approvers": self.approvers}
        for role, priv in ROLE_PRIVILEGES.items():
            out[role] = _dedup(g.principal for g in self.grants if priv in g.privileges)
        return out

    @property
    def is_packaged(self) -> bool:
        return self.type == "packaged"

    @classmethod
    def from_dict(cls, d: dict[str, Any], *, source: str, sha256: str, env: str) -> "ResolvedManifest":
        cr = d["clean_room"]
        collabs = []
        for c in d.get("collaborators", []):
            if c.get("sharing_identifier"):
                sid = parse_sharing_identifier(c["sharing_identifier"])
                gm, ws, em = sid.global_metastore_id, sid.workspace_id, sid.email
            else:
                gm, ws, em = c["global_metastore_id"], c["workspace_id"], c["email"]
            collabs.append(Collaborator(c["alias"], c.get("role", "collaborator"), gm, ws, em, c.get("organization_name")))
        assets = [_asset_from_dict(a) for a in d.get("assets", [])]
        policy = resolve_policy(d, env)
        deprecations: list[str] = []
        if cr.get("owners"):
            owners = _dedup(cr["owners"])
        else:  # schema 1.0/1.1
            owners = (cr["owner_group"],)
            deprecations.append("clean_room.owner_group is deprecated (schema 1.1); use clean_room.owners "
                                "(schema 1.2, principals not groups)")
        return cls(
            source=source, sha256=sha256, env=env, schema_version=d["schema_version"],
            regulated=bool(d.get("regulated", False)), name=cr["name"], type=cr["type"],
            package_provider=cr.get("package_provider"), cloud=cr["cloud"], region=cr["region"],
            egress=cr["egress"], egress_allowlist=tuple(cr.get("egress_allowlist", [])),
            shared_output=bool(cr.get("shared_output", False)), owners=owners,
            approvers=_dedup((d.get("approval") or {}).get("approvers", [])),
            comment=cr.get("comment"), expected_compliance_standards=tuple(cr.get("expected_compliance_standards", [])),
            creator_alias=d.get("creator_alias", "creator"), collaborators=tuple(collabs), assets=tuple(assets),
            grants=_grants_from(d.get("grants")),
            auto_approval_rules=tuple(AutoApprovalRule(r["runner_collaborator_alias"], r.get("author_scope"),
                                                       r.get("author_collaborator_alias")) for r in d.get("auto_approval_rules", [])),
            output_catalog=d.get("output_catalog") or f"{cr['name']}_output", jobs=tuple(d.get("jobs", [])),
            approval=policy, evidence=d.get("evidence", {}), acknowledgements=tuple(d.get("acknowledgements", [])),
            deprecations=tuple(deprecations), data_residency=DataResidency.from_dict(d.get("data_residency")), raw=d)


@dataclass(frozen=True)
class CollaboratorManifest:
    """L200-D subset: one invited collaborator's side of a room (consumed by the kit, session 12)."""
    source: str
    sha256: str
    schema_version: str
    room_name: str
    alias: str
    assets: tuple[Asset, ...]
    grants: tuple[Grant, ...]
    output_catalog: str
    raw: dict = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any], *, source: str, sha256: str) -> "CollaboratorManifest":
        return cls(source=source, sha256=sha256, schema_version=d.get("schema_version", "1.2"),
                   room_name=d["room_name"], alias=d["alias"],
                   assets=tuple(_asset_from_dict(a) for a in d.get("assets", [])),
                   grants=_grants_from(d.get("grants")),
                   output_catalog=d.get("output_catalog") or f"{d['room_name']}_{d['alias']}_output", raw=d)
