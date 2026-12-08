"""ResolvedManifest: the normalized, typed view every other component consumes."""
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
    owner_group: str
    comment: str | None
    expected_compliance_standards: tuple[str, ...]
    creator_alias: str
    collaborators: tuple[Collaborator, ...]
    assets: tuple[Asset, ...]
    grants: tuple[Grant, ...]
    auto_approval_rules: tuple[AutoApprovalRule, ...]
    output_catalog: str | None
    jobs: tuple[dict, ...]
    approval: ApprovalPolicy
    evidence: dict
    acknowledgements: tuple[str, ...] = ()
    raw: dict = field(default_factory=dict, repr=False, compare=False)

    @property
    def aliases(self) -> tuple[str, ...]:
        return (self.creator_alias,) + tuple(c.alias for c in self.collaborators)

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
        assets = []
        for a in d.get("assets", []):
            udfs = tuple(JarUdf(u["jar"], u["handler"], u["sha256"], u.get("volume"), u.get("language", "JAVA"),
                                u.get("function_name")) for u in a.get("jar_udfs", []))
            assets.append(Asset(a["type"], a.get("local_name"), a.get("path"), a.get("name"), tuple(a.get("runners", [])),
                                a.get("environment_version"), a.get("volume_path"), a.get("main_class"),
                                a.get("description"), tuple(a.get("partitions", [])), udfs))
        default = _POLICY_DEFAULTS.get(env, _POLICY_DEFAULTS["prd"])
        ap = d.get("approval", {})
        policy = ApprovalPolicy(ap.get("required", default.required),
                                ap.get("separation_of_duties", default.separation_of_duties),
                                ap.get("ttl_hours", default.ttl_hours),
                                ap.get("allow_destructive", default.allow_destructive))
        return cls(
            source=source, sha256=sha256, env=env, schema_version=d["schema_version"],
            regulated=bool(d.get("regulated", False)), name=cr["name"], type=cr["type"],
            package_provider=cr.get("package_provider"), cloud=cr["cloud"], region=cr["region"],
            egress=cr["egress"], egress_allowlist=tuple(cr.get("egress_allowlist", [])),
            shared_output=bool(cr.get("shared_output", False)), owner_group=cr["owner_group"],
            comment=cr.get("comment"), expected_compliance_standards=tuple(cr.get("expected_compliance_standards", [])),
            creator_alias=d.get("creator_alias", "creator"), collaborators=tuple(collabs), assets=tuple(assets),
            grants=tuple(Grant(g["principal"], tuple(g["privileges"])) for g in d.get("grants", [])),
            auto_approval_rules=tuple(AutoApprovalRule(r["runner_collaborator_alias"], r.get("author_scope"),
                                                       r.get("author_collaborator_alias")) for r in d.get("auto_approval_rules", [])),
            output_catalog=d.get("output_catalog"), jobs=tuple(d.get("jobs", [])), approval=policy,
            evidence=d.get("evidence", {}), acknowledgements=tuple(d.get("acknowledgements", [])), raw=d)
