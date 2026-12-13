"""Cross-field validation rules A02–A18 (L200-A). Schema-level checks live in cleanroom.schema.json (A01).

Each rule returns Findings; errors block, warnings block unless acknowledged where noted.
Schema 1.2 adds A16 (approvers), A17 (output_catalog) and A18 (copy_outputs_to); A01 also reports
deprecations (owner_group in 1.0/1.1 manifests) as non-blocking warnings.
Schema 1.3 adds A19 (clean_room.region is an approved central region in the region catalogue, R7;
error on 1.3, warning on 1.0-1.2 so older manifests keep validating) and A20 (data_residency
references: contributor aliases and explicit zone regions, R1).
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Iterable

from .model import ResolvedManifest
from .regions import load_region_catalogue

_UC_NAME = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
_FQDN = re.compile(r"^(?=.{1,253}$)(\*\.)?([A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,63}$")
_VERSIONED_JAR = re.compile(r"-\d+\.\d+\.\d+\.jar$")
_ROOM_NAME_BAD = re.compile(r"[\s./]")
_PLAIN_IDENT = re.compile(r"^[^.\s/`]{1,255}$")
_CATALOG_SCHEMA = re.compile(r"^[^.\s/`]+\.[^.\s/`]+$")


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class Finding:
    code: str
    severity: Severity
    message: str
    path: str = ""

    def __str__(self) -> str:
        loc = f" [{self.path}]" if self.path else ""
        return f"{self.code} {self.severity.value}: {self.message}{loc}"


Rule = Callable[[ResolvedManifest], Iterable[Finding]]
RULES: dict[str, Rule] = {}


def rule(code: str):
    def deco(fn: Rule) -> Rule:
        RULES[code] = fn
        return fn
    return deco


def _err(code, msg, path=""):
    return Finding(code, Severity.ERROR, msg, path)


def _warn(code, msg, path=""):
    return Finding(code, Severity.WARNING, msg, path)


@rule("A01")
def deprecations(m):
    for d in m.deprecations:
        yield _warn("A01", d, "clean_room.owner_group")


@rule("A02")
def party_count(m):
    n = len(m.collaborators)
    if not 1 <= n <= 9:
        yield _err("A02", f"need 1–9 invited collaborators (10 parties incl. creator); found {n}", "collaborators")


@rule("A03")
def unique_aliases(m):
    seen = set()
    for i, a in enumerate(m.aliases):
        if not _UC_NAME.match(a):
            yield _err("A03", f"alias '{a}' is not UC-name-safe (lowercase, start with a letter, [a-z0-9_])")
        if a in seen:
            yield _err("A03", f"duplicate alias '{a}'", "collaborators")
        seen.add(a)


@rule("A04")
def region_count(m):
    other = sorted({c.region for c in m.collaborators if c.region != m.region})
    if len(other) > 2:
        yield _err("A04", f"at most 2 collaborator regions other than {m.region}; found {other}", "collaborators")


@rule("A05")
def collaborator_cloud_known(m):
    # Creator-workspace cloud match needs a live workspace: checked again in preflight.
    for c in m.collaborators:
        if c.cloud not in ("aws", "azure", "gcp"):
            yield _err("A05", f"collaborator '{c.alias}' has unknown cloud '{c.cloud}'")


@rule("A06")
def packaged_room(m):
    if m.is_packaged:
        if len(m.collaborators) != 1:
            yield _err("A06", f"packaged rooms are two-party (provider + consumer); found {len(m.collaborators)} invited collaborators", "collaborators")
        if not m.package_provider:
            yield _err("A06", "packaged room must name package_provider", "clean_room.package_provider")
        elif m.package_provider not in m.aliases:
            yield _err("A06", f"package_provider '{m.package_provider}' is not a party alias")
        if m.auto_approval_rules:
            yield _err("A06", "packaged rooms cannot have auto-approval rules", "auto_approval_rules")
        provider = m.package_provider
        for a in m.assets:
            if provider and provider in a.runners:
                yield _err("A06", f"the package provider cannot run analyses ('{a.key}'); runners must be the consumer", "assets")
    elif m.package_provider:
        yield _err("A06", "package_provider is only allowed when type=packaged", "clean_room.package_provider")


@rule("A07")
def egress_allowlist(m):
    if m.egress == "full" and m.egress_allowlist:
        yield _err("A07", "egress_allowlist only applies to restricted egress", "clean_room.egress_allowlist")
    for h in m.egress_allowlist:
        if not _FQDN.match(h):
            yield _err("A07", f"'{h}' is not a valid FQDN", "clean_room.egress_allowlist")


@rule("A08")
def runners_exist(m):
    aliases = set(m.aliases)
    for a in m.assets:
        for r in a.runners:
            if r not in aliases:
                yield _err("A08", f"runner '{r}' on asset '{a.key}' is not a party alias", "assets")
    for r in m.auto_approval_rules:
        for alias in filter(None, (r.runner_collaborator_alias, r.author_collaborator_alias)):
            if alias not in aliases:
                yield _err("A08", f"auto-approval rule references unknown alias '{alias}'", "auto_approval_rules")


@rule("A09")
def notebook_env_hint(m):
    for a in m.assets:
        if a.type == "notebook" and not a.jar_udfs and a.environment_version and a.environment_version.isdigit() \
                and int(a.environment_version) < 4:
            yield _warn("A09", f"notebook '{a.key}' uses environment {a.environment_version}; JAR UDFs need 4+")


@rule("A10")
def room_name(m):
    if _ROOM_NAME_BAD.search(m.name):
        yield _err("A10", f"room name '{m.name}' must not contain spaces, periods or '/'", "clean_room.name")


@rule("A11")
def regulated_standards(m):
    if m.regulated and not m.expected_compliance_standards:
        yield _err("A11", "regulated room must list expected_compliance_standards", "clean_room")


@rule("A12")
def auto_approval_regulated(m):
    if m.regulated and m.auto_approval_rules and "A12_auto_approval_on_regulated_room" not in m.acknowledgements:
        yield _warn("A12", "auto-approval rules on a regulated room need explicit acknowledgement", "auto_approval_rules")


@rule("A13")
def jar_udf_env(m):
    for a in m.assets:
        if a.jar_udfs:
            ev = a.environment_version or ""
            if not (ev.isdigit() and int(ev) >= 4):
                yield _err("A13", f"notebook '{a.key}' declares jar_udfs; environment_version must be >= 4", "assets")


@rule("A14")
def jar_udf_volume_shared(m):
    volumes = {a.local_name for a in m.assets if a.type == "volume"}
    for a in m.assets:
        for u in a.jar_udfs:
            if not u.volume:
                yield _err("A14", f"JAR UDF '{u.jar}' must name its volume", "assets")
            elif u.volume not in volumes:
                yield _err("A14", f"volume '{u.volume}' for JAR '{u.jar}' is not listed as a volume asset", "assets")
    for a in m.assets:
        if a.type == "jar_analysis" and a.volume_path:
            parts = a.volume_path.split("/")
            vol = ".".join(parts[2:5]) if len(parts) > 5 else None
            if vol not in volumes:
                yield _err("A14", f"JAR analysis '{a.key}' lives in volume '{vol}', which is not listed as an asset")


@rule("A15")
def jar_versioned(m):
    for a in m.assets:
        for u in a.jar_udfs:
            if not _VERSIONED_JAR.search(u.jar):
                yield _err("A15", f"JAR '{u.jar}' must carry a version (name-X.Y.Z.jar)", "assets")
        if a.type == "jar_analysis" and a.volume_path and not _VERSIONED_JAR.search(a.volume_path):
            yield _err("A15", f"JAR analysis path '{a.volume_path}' must carry a version", "assets")


@rule("A16")
def approvers(m):
    if not m.approval.required:
        return
    if not m.approvers:
        yield _err("A16", f"the '{m.env}' policy requires approval; approval.approvers must list at least one principal",
                   "approval.approvers")
    elif m.approval.separation_of_duties and len(m.owners) == 1 and all(a == m.owner for a in m.approvers):
        yield _warn("A16", f"separation_of_duties is on but the only approver is the only owner '{m.owner}'; "
                           "a self-approval will be rejected", "approval.approvers")


@rule("A17")
def output_catalog_name(m):
    if not _PLAIN_IDENT.match(m.output_catalog or ""):
        yield _err("A17", f"output_catalog '{m.output_catalog}' must be a plain catalog name (no dots, spaces, '/' or backticks)",
                   "output_catalog")


@rule("A18")
def copy_outputs_target(m):
    for i, j in enumerate(m.jobs):
        t = j.get("copy_outputs_to")
        if t is not None and not _CATALOG_SCHEMA.match(t):
            yield _err("A18", f"copy_outputs_to '{t}' must be exactly catalog.schema", f"jobs[{i}].copy_outputs_to")


def _schema_at_least(m: ResolvedManifest, version: tuple[int, int]) -> bool:
    try:
        return tuple(int(p) for p in m.schema_version.split(".")[:2]) >= version
    except ValueError:
        return False


@rule("A19")
def region_catalogue(m):
    cat = load_region_catalogue()
    if cat.is_central(m.cloud, m.region):
        return
    known = ", ".join(cat.regions(m.cloud, central_only=True)) or "none"
    msg = (f"clean_room.region '{m.region}' is not an approved central clean room region for {m.cloud} in region "
           f"catalogue {cat.version} (verified {cat.verified_on}); approved: {known}")
    if _schema_at_least(m, (1, 3)):
        yield _err("A19", msg, "clean_room.region")
    else:
        yield _warn("A19", msg + " (warning before schema 1.3)", "clean_room.region")


@rule("A20")
def data_residency_refs(m):
    dr = m.data_residency
    if dr is None:
        return
    aliases = set(m.aliases)
    for alias, _ in dr.contributors:
        if alias not in aliases:
            yield _err("A20", f"data_residency.contributors names '{alias}', which is not a party alias",
                       "data_residency.contributors")
    cat = load_region_catalogue()
    for r in dr.allowed_regions:
        if not cat.is_central(m.cloud, r):
            yield _err("A20", f"data_residency.zone region '{r}' is not an approved central clean room region for "
                              f"{m.cloud} in region catalogue {cat.version}", "data_residency.zone")


def validate(m: ResolvedManifest, only: Iterable[str] | None = None) -> list[Finding]:
    codes = list(only) if only else sorted(RULES)
    out: list[Finding] = []
    for c in codes:
        out.extend(RULES[c](m))
    return out


def has_blocking(findings: Iterable[Finding]) -> bool:
    return any(f.severity is Severity.ERROR or f.code == "A12" for f in findings)
