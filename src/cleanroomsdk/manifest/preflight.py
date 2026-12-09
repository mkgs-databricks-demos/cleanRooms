"""Live preflight checks P01–P09 plus A05 (L200-A "Live preflight checks"; L300 §5.1 for P09).

Every check is a function `(w, manifest, ...) -> list[PreflightFinding]` over an injected
`WorkspaceClient` (or any object with the same attributes). Checks only read: no clean room is
created or changed here. `run_preflight(ctx, manifest)` runs them all; `render_report(findings)`
returns the `preflight_report.json` dict and the `preflight_report.md` text. Any error stops the run.

P09 (`check_jar` / `verify_jar_udfs`) is importable on its own: the run job re-verifies every JAR's
sha256 immediately before each run, because overwriting a JAR in place does not reset notebook
approval (S2 run 5).
"""
from __future__ import annotations

import hashlib
import io
import pathlib
import zipfile
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from .model import Asset, ResolvedManifest
from .rules import Finding, Severity

try:  # databricks-sdk is a runtime dependency; keep the module importable for static tooling
    from databricks.sdk.errors import DatabricksError, NotFound, PermissionDenied
except ImportError:  # pragma: no cover
    class DatabricksError(Exception):  # type: ignore[no-redef]
        pass

    class NotFound(DatabricksError):  # type: ignore[no-redef]
        pass

    class PermissionDenied(DatabricksError):  # type: ignore[no-redef]
        pass


# Java 17 = class-file major version 61 (Scala 2.13 on Java 17 emits the same).
MIN_CLASS_MAJOR = 61

# P04: regions where a central clean room can run. Static and overridable (PreflightOptions).
SUPPORTED_REGIONS: dict[str, frozenset[str]] = {
    "aws": frozenset({
        "us-east-1", "us-east-2", "us-west-2", "ca-central-1", "sa-east-1",
        "eu-west-1", "eu-west-2", "eu-central-1",
        "ap-south-1", "ap-southeast-1", "ap-southeast-2", "ap-northeast-1", "ap-northeast-2",
    }),
    "azure": frozenset({
        "eastus", "eastus2", "westus", "westus2", "westus3", "centralus", "northcentralus",
        "southcentralus", "canadacentral", "brazilsouth", "northeurope", "westeurope", "uksouth",
        "francecentral", "germanywestcentral", "switzerlandnorth", "swedencentral", "norwayeast",
        "centralindia", "southeastasia", "eastasia", "australiaeast", "japaneast", "koreacentral",
        "uaenorth",
    }),
    "gcp": frozenset({"us-central1", "us-east1", "us-east4", "us-west1", "europe-west1", "europe-west2",
                      "europe-west3", "asia-southeast1", "australia-southeast1"}),
}

# Check codes in report order, with a one-line title.
CHECKS: dict[str, str] = {
    "A05": "Manifest cloud matches the creator workspace's metastore cloud",
    "P01": "Caller has CREATE CLEAN ROOM on the metastore (or is a metastore admin)",
    "P02": "OpenSharing (Delta Sharing to external parties) is enabled on the metastore",
    "P03": "Serverless compute is available",
    "P04": "Central room region is supported",
    "P05": "Table/view assets exist and are Delta or managed Iceberg",
    "P06": "Owner principals hold USE CATALOG / USE SCHEMA / SELECT / READ VOLUME on every asset",
    "P07": "Workspace compliance profile matches expected_compliance_standards",
    "P08": "Notebook paths exist; JAR-analysis paths exist in a shared volume",
    "P09": "UDF JARs exist, sha256 matches, class files target Java 17+",
}

HINTS: dict[str, str] = {
    "A05": "Create the room from a workspace on the manifest's cloud, or fix clean_room.cloud.",
    "P01": "Ask a metastore admin to run: GRANT CREATE CLEAN ROOM ON METASTORE TO `<principal>`.",
    "P02": "A metastore admin must enable Delta Sharing to external organizations "
           "(Catalog > metastore > Delta Sharing: 'Allow Delta Sharing with parties outside your organization').",
    "P03": "An account admin must enable serverless compute and accept the serverless terms "
           "(account console > Settings > Feature enablement).",
    "P04": "Use a supported region (or pass supported_regions if the static list is out of date).",
    "P05": "Share only Delta tables, managed Iceberg tables and views; convert or replace the asset.",
    "P06": "Grant the owner the missing privileges, e.g. GRANT SELECT ON TABLE <t> TO `<owner>`.",
    "P07": "Compliance profile is workspace-derived and never applied by the SDK: create the room from a "
           "workspace with the expected profile, or correct expected_compliance_standards.",
    "P08": "Fix the asset path, or upload the notebook/JAR, before planning.",
    "P09": "Upload a new versioned JAR built for Java 17+ (never overwrite) and update its sha256.",
}


@dataclass(frozen=True)
class PreflightFinding(Finding):
    """A rules.Finding with a fix hint."""
    hint: str = ""


@dataclass(frozen=True)
class PreflightOptions:
    supported_regions: dict[str, Iterable[str]] | None = None
    # Returns True (available), False (not available) or None (unknown). Default: _default_serverless_probe.
    serverless_probe: Callable[[Any], bool | None] | None = None
    # Principal whose CREATE CLEAN ROOM is checked (P01). Default: the caller (current_user.me()).
    principal: str | None = None


def _err(code: str, msg: str, path: str = "", hint: str | None = None) -> PreflightFinding:
    return PreflightFinding(code, Severity.ERROR, msg, path, HINTS[code] if hint is None else hint)


def _warn(code: str, msg: str, path: str = "", hint: str | None = None) -> PreflightFinding:
    return PreflightFinding(code, Severity.WARNING, msg, path, HINTS[code] if hint is None else hint)


def _name(v: Any) -> str:
    """Enum or string -> upper snake name ('CREATE CLEAN ROOM' / Privilege.CREATE_CLEAN_ROOM -> CREATE_CLEAN_ROOM)."""
    if v is None:
        return ""
    v = getattr(v, "value", v)
    return str(v).strip().upper().replace(" ", "_")


def _api_error(code: str, what: str, e: Exception, path: str = "") -> PreflightFinding:
    kind = "permission denied" if isinstance(e, PermissionDenied) else type(e).__name__
    return _err(code, f"could not check {what}: {kind}: {e}", path)


# ---------------------------------------------------------------- A05, P01–P04: metastore/workspace

def check_a05_cloud(w, m: ResolvedManifest) -> list[PreflightFinding]:
    s = w.metastores.summary()
    cloud = (getattr(s, "cloud", None) or "").lower()
    if not cloud:
        return [_warn("A05", "metastore summary does not report a cloud; cannot confirm clean_room.cloud")]
    if cloud != m.cloud:
        return [_err("A05", f"manifest cloud '{m.cloud}' differs from the creator workspace cloud '{cloud}'",
                     "clean_room.cloud")]
    return []


def _me(w):
    me = w.current_user.me()
    groups = {getattr(g, "display", None) for g in (getattr(me, "groups", None) or [])}
    return me.user_name, groups - {None}


def check_p01_create_clean_room(w, m: ResolvedManifest, principal: str | None = None) -> list[PreflightFinding]:
    s = w.metastores.summary()
    groups: set[str] = set()
    if principal is None:
        principal, groups = _me(w)
    if s.owner and (s.owner == principal or s.owner in groups):
        return []  # metastore admin
    eff = w.grants.get_effective("metastore", s.metastore_id, principal=principal)
    privs = {_name(p.privilege) for a in (eff.privilege_assignments or []) for p in (a.privileges or [])}
    if privs & {"CREATE_CLEAN_ROOM", "ALL_PRIVILEGES"}:
        return []
    return [_err("P01", f"'{principal}' has no CREATE CLEAN ROOM on metastore '{s.name or s.metastore_id}' "
                        "and is not a metastore admin", hint=HINTS["P01"].replace("<principal>", principal))]


def check_p02_open_sharing(w, m: ResolvedManifest) -> list[PreflightFinding]:
    s = w.metastores.summary()
    scope = _name(getattr(s, "delta_sharing_scope", None))
    if scope != "INTERNAL_AND_EXTERNAL":
        return [_err("P02", f"metastore Delta Sharing scope is '{scope or 'unset'}'; clean rooms need "
                            "INTERNAL_AND_EXTERNAL")]
    return []


def _default_serverless_probe(w) -> bool | None:
    """Light probe: a serverless SQL warehouse exists. None when none is visible (not proof of absence)."""
    for wh in w.warehouses.list():
        if getattr(wh, "enable_serverless_compute", False):
            return True
    return None


def check_p03_serverless(w, m: ResolvedManifest, probe: Callable[[Any], bool | None] | None = None
                         ) -> list[PreflightFinding]:
    ok = (probe or _default_serverless_probe)(w)
    if ok is True:
        return []
    if ok is False:
        return [_err("P03", "serverless compute is not available in the creator workspace")]
    return [_warn("P03", "could not confirm serverless compute (no serverless SQL warehouse visible)")]


def check_p04_region(w, m: ResolvedManifest, supported: dict[str, Iterable[str]] | None = None
                     ) -> list[PreflightFinding]:
    regions = {k: set(v) for k, v in (supported or SUPPORTED_REGIONS).items()}
    out = []
    if m.region not in regions.get(m.cloud, set()):
        out.append(_err("P04", f"region '{m.region}' is not a supported clean room region on '{m.cloud}'",
                        "clean_room.region"))
    ms_region = getattr(w.metastores.summary(), "region", None)
    if ms_region and ms_region != m.region:
        out.append(_err("P04", f"manifest region '{m.region}' differs from the creator metastore region "
                               f"'{ms_region}'; the central room runs in the creator's region", "clean_room.region",
                        hint="Set clean_room.region to the creator metastore region."))
    return out


# ---------------------------------------------------------------- P05, P06: data assets

_DATA_TYPES = ("table", "view")
_VIEW_TYPES = {"VIEW", "MATERIALIZED_VIEW", "METRIC_VIEW"}


def _asset_path(i: int) -> str:
    return f"assets[{i}]"


def check_p05_tables(w, m: ResolvedManifest) -> list[PreflightFinding]:
    out = []
    for i, a in enumerate(m.assets):
        if a.type not in _DATA_TYPES or not a.local_name:
            continue
        try:
            t = w.tables.get(a.local_name)
        except NotFound:
            out.append(_err("P05", f"{a.type} '{a.local_name}' does not exist", _asset_path(i)))
            continue
        except DatabricksError as e:
            out.append(_api_error("P05", f"{a.type} '{a.local_name}'", e, _asset_path(i)))
            continue
        ttype, fmt = _name(t.table_type), _name(t.data_source_format)
        if a.type == "view":
            if ttype not in _VIEW_TYPES:
                out.append(_warn("P05", f"'{a.local_name}' is declared as a view but is a {ttype or 'unknown'} "
                                        "securable", _asset_path(i), hint="Declare the asset with its real type."))
            continue
        if ttype in _VIEW_TYPES:
            out.append(_warn("P05", f"'{a.local_name}' is declared as a table but is a {ttype}", _asset_path(i),
                             hint="Declare the asset as type: view."))
        elif fmt in ("DELTA", "DELTA_UNIFORM_ICEBERG"):
            pass
        elif fmt == "ICEBERG" and ttype == "MANAGED":
            pass
        else:
            out.append(_err("P05", f"table '{a.local_name}' is {ttype or '?'} {fmt or '?'}; only Delta or managed "
                                   "Iceberg tables can be shared", _asset_path(i)))
    return out


def _required_privileges(a: Asset) -> list[tuple[str, str, set[str]]]:
    """(securable_type, full_name, accepted privilege names) a principal needs for one data asset."""
    parts = (a.local_name or "").split(".")
    if len(parts) != 3:
        return []
    cat, sch = parts[0], ".".join(parts[:2])
    need = [("catalog", cat, {"USE_CATALOG"}), ("schema", sch, {"USE_SCHEMA"})]
    if a.type in _DATA_TYPES:
        need.append(("table", a.local_name, {"SELECT"}))
    elif a.type == "volume":
        need.append(("volume", a.local_name, {"READ_VOLUME"}))
    return need


def _owner_of(w, securable_type: str, full_name: str) -> str | None:
    try:
        api = {"catalog": w.catalogs.get, "schema": w.schemas.get, "table": w.tables.get,
               "volume": w.volumes.read}[securable_type]
        return getattr(api(full_name), "owner", None)
    except (DatabricksError, AttributeError, KeyError):
        return None


def check_p06_owner_privileges(w, m: ResolvedManifest) -> list[PreflightFinding]:
    """D3: every principal in clean_room.owners needs read access to every data asset."""
    out = []
    for i, a in enumerate(m.assets):
        if a.type not in _DATA_TYPES + ("volume",):
            continue
        for securable_type, full_name, accepted in _required_privileges(a):
            for p in m.owners:
                if _owner_of(w, securable_type, full_name) == p:
                    continue
                try:
                    eff = w.grants.get_effective(securable_type, full_name, principal=p)
                except DatabricksError as e:
                    out.append(_api_error("P06", f"privileges of '{p}' on {securable_type} '{full_name}'", e,
                                          _asset_path(i)))
                    continue
                have = {_name(x.privilege) for pa in (eff.privilege_assignments or []) for x in (pa.privileges or [])}
                if not have & (accepted | {"ALL_PRIVILEGES"}):
                    priv = " ".join(sorted(accepted)).replace("_", " ")
                    out.append(_err("P06", f"owner '{p}' lacks {priv} on {securable_type} '{full_name}'",
                                    _asset_path(i),
                                    hint=f"GRANT {priv} ON {securable_type.upper()} {full_name} TO `{p}`"))
    return out


# ---------------------------------------------------------------- P07: compliance profile

def check_p07_compliance(w, m: ResolvedManifest) -> list[PreflightFinding]:
    """Workspace-derived compliance profile vs expected_compliance_standards (compare, never apply)."""
    setting = w.settings.compliance_security_profile.get()
    csp = getattr(setting, "compliance_security_profile_workspace", None)
    enabled = bool(getattr(csp, "is_enabled", False))
    actual = {_name(s) for s in (getattr(csp, "compliance_standards", None) or [])} if enabled else set()
    actual.discard("NONE")
    expected = {_name(s) for s in m.expected_compliance_standards}
    out = []
    missing = sorted(expected - actual)
    if missing:
        state = "disabled" if not enabled else f"enabled with {sorted(actual) or 'no standards'}"
        out.append(_err("P07", f"workspace compliance profile is {state}; missing expected standards {missing}",
                        "clean_room.expected_compliance_standards"))
    extra = sorted(actual - expected)
    if extra:
        out.append(_warn("P07", f"workspace compliance profile also enforces {extra}, which the manifest does not "
                                "list; the room will report them", "clean_room.expected_compliance_standards",
                         hint="Add them to expected_compliance_standards so the manifest matches the room."))
    return out


# ---------------------------------------------------------------- P08: notebook and JAR-analysis paths

def _resolve_local(m: ResolvedManifest, path: str) -> pathlib.Path:
    p = pathlib.Path(path)
    return p if p.is_absolute() else (pathlib.Path(m.source).parent / p).resolve()


def _workspace_exists(w, path: pathlib.Path) -> bool:
    s = str(path)
    if not (s.startswith("/Workspace/") or s.startswith("/Users/") or s.startswith("/Shared/")
            or s.startswith("/Repos/")):
        return False
    ws_path = s[len("/Workspace"):] if s.startswith("/Workspace/") else s
    candidates = [ws_path] + ([ws_path[: -len(path.suffix)]] if path.suffix in (".ipynb", ".py", ".sql") else [])
    for c in candidates:
        try:
            w.workspace.get_status(c)
            return True
        except NotFound:
            continue
    return False


def _volume_file_exists(w, path: str) -> bool:
    try:
        w.files.get_metadata(path)
        return True
    except NotFound:
        return False


def check_p08_paths(w, m: ResolvedManifest) -> list[PreflightFinding]:
    out = []
    for i, a in enumerate(m.assets):
        try:
            if a.type == "notebook" and a.path:
                p = _resolve_local(m, a.path)
                if not (p.exists() or _workspace_exists(w, p)):
                    out.append(_err("P08", f"notebook '{a.path}' not found (resolved to {p})", _asset_path(i)))
            elif a.type == "jar_analysis" and a.volume_path:
                if not a.volume_path.startswith("/Volumes/"):
                    out.append(_err("P08", f"JAR analysis '{a.key}' path '{a.volume_path}' is not in a UC volume",
                                    _asset_path(i)))
                elif not _volume_file_exists(w, a.volume_path):
                    out.append(_err("P08", f"JAR analysis '{a.key}' file '{a.volume_path}' not found", _asset_path(i)))
        except DatabricksError as e:
            out.append(_api_error("P08", f"path of asset '{a.key}'", e, _asset_path(i)))
    return out


# ---------------------------------------------------------------- P09: JAR UDFs (standalone)

def jar_volume_path(volume: str, jar: str) -> str:
    """`catalog.schema.volume` + `name-X.Y.Z.jar` -> `/Volumes/catalog/schema/volume/name-X.Y.Z.jar`."""
    return "/Volumes/" + "/".join(volume.split(".")) + "/" + jar


def class_file_major(jar_bytes: bytes) -> int | None:
    """Highest class-file major version in the JAR (None when it holds no class files).

    The highest version is the code the JAR was built for; shaded dependencies may be older.
    Raises zipfile.BadZipFile for a non-JAR."""
    best = None
    with zipfile.ZipFile(io.BytesIO(jar_bytes)) as z:
        for name in z.namelist():
            if not name.endswith(".class"):
                continue
            with z.open(name) as f:
                head = f.read(8)
            if len(head) == 8 and head[:4] == b"\xca\xfe\xba\xbe":
                major = int.from_bytes(head[6:8], "big")
                best = major if best is None else max(best, major)
    return best


def _read_file(w, path: str) -> bytes:
    resp = w.files.download(path)
    body = resp.contents
    return body.read() if hasattr(body, "read") else bytes(body)


def check_jar(w, path: str, expected_sha256: str, *, where: str = "") -> list[PreflightFinding]:
    """P09 for one JAR: exists, sha256 matches, built for Java 17+. Call right before every run."""
    try:
        data = _read_file(w, path)
    except NotFound:
        return [_err("P09", f"JAR '{path}' not found", where)]
    except DatabricksError as e:
        return [_api_error("P09", f"JAR '{path}'", e, where)]
    out = []
    actual = hashlib.sha256(data).hexdigest()
    if actual != (expected_sha256 or "").lower():
        out.append(_err("P09", f"JAR '{path}' sha256 {actual} does not match the manifest ({expected_sha256}); "
                               "the file may have been overwritten", where))
    try:
        major = class_file_major(data)
    except zipfile.BadZipFile:
        return out + [_err("P09", f"'{path}' is not a valid JAR (zip) file", where)]
    if major is None:
        out.append(_err("P09", f"JAR '{path}' contains no class files", where))
    elif major < MIN_CLASS_MAJOR:
        out.append(_err("P09", f"JAR '{path}' targets class-file major {major} (Java {major - 44}); "
                               f"needs >= {MIN_CLASS_MAJOR} (Java 17)", where))
    return out


def verify_jar_udfs(w, m: ResolvedManifest) -> list[PreflightFinding]:
    """P09 for every `jar_udfs` entry of every notebook asset."""
    out = []
    for i, a in enumerate(m.assets):
        for j, u in enumerate(a.jar_udfs):
            where = f"assets[{i}].jar_udfs[{j}]"
            if not u.volume:
                continue  # A14 already reports the missing volume
            out.extend(check_jar(w, jar_volume_path(u.volume, u.jar), u.sha256, where=where))
    return out


check_p09_jars = verify_jar_udfs


# ---------------------------------------------------------------- orchestration and report

def _client(ctx):
    """Accept a RunContext (session 02) or a WorkspaceClient."""
    for attr in ("w", "workspace_client", "client"):
        c = getattr(ctx, attr, None)
        if c is not None:
            return c() if callable(c) and not hasattr(c, "metastores") else c
    return ctx


def run_preflight(ctx, manifest: ResolvedManifest, options: PreflightOptions | None = None) -> list[PreflightFinding]:
    """Run A05 and P01–P09 in order. A check that fails with an API error yields an error finding."""
    o = options or PreflightOptions()
    w = _client(ctx)
    steps: list[tuple[str, Callable[[], list[PreflightFinding]]]] = [
        ("A05", lambda: check_a05_cloud(w, manifest)),
        ("P01", lambda: check_p01_create_clean_room(w, manifest, o.principal)),
        ("P02", lambda: check_p02_open_sharing(w, manifest)),
        ("P03", lambda: check_p03_serverless(w, manifest, o.serverless_probe)),
        ("P04", lambda: check_p04_region(w, manifest, o.supported_regions)),
        ("P05", lambda: check_p05_tables(w, manifest)),
        ("P06", lambda: check_p06_owner_privileges(w, manifest)),
        ("P07", lambda: check_p07_compliance(w, manifest)),
        ("P08", lambda: check_p08_paths(w, manifest)),
        ("P09", lambda: verify_jar_udfs(w, manifest)),
    ]
    findings: list[PreflightFinding] = []
    for code, fn in steps:
        try:
            findings.extend(fn())
        except DatabricksError as e:
            findings.append(_api_error(code, CHECKS[code].lower(), e))
    return findings


def has_errors(findings: Iterable[Finding]) -> bool:
    return any(f.severity is Severity.ERROR for f in findings)


def _order(f: Finding) -> tuple:
    codes = list(CHECKS)
    return (0 if f.severity is Severity.ERROR else 1, codes.index(f.code) if f.code in codes else len(codes),
            f.path, f.message)


def render_report(findings: Iterable[Finding]) -> tuple[dict, str]:
    """(preflight_report.json dict, preflight_report.md). Failures first (errors, then warnings) with hints."""
    fs = sorted(findings, key=_order)
    status: dict[str, str] = {}
    for code in CHECKS:
        sev = {f.severity for f in fs if f.code == code}
        status[code] = "fail" if Severity.ERROR in sev else "warn" if sev else "pass"
    errors = sum(f.severity is Severity.ERROR for f in fs)
    warnings = len(fs) - errors
    report = {
        "ok": errors == 0,
        "errors": errors,
        "warnings": warnings,
        "checks": [{"code": c, "title": t, "result": status[c]} for c, t in CHECKS.items()],
        "findings": [{"code": f.code, "severity": f.severity.value, "message": f.message, "path": f.path,
                      "hint": getattr(f, "hint", "") or HINTS.get(f.code, "")} for f in fs],
    }
    lines = ["# Preflight report", "",
             f"**Result: {'PASS' if errors == 0 else 'FAIL'}** · {errors} error(s), {warnings} warning(s)", ""]
    if fs:
        lines += ["## Failures", "", "| Check | Severity | Finding | Fix |", "|---|---|---|---|"]
        for f in report["findings"]:
            loc = f" `{f['path']}`" if f["path"] else ""
            lines.append(f"| {f['code']} | {f['severity']} | {_md(f['message'])}{loc} | {_md(f['hint'])} |")
        lines.append("")
    lines += ["## Checks", "", "| Check | Result | Description |", "|---|---|---|"]
    lines += [f"| {c['code']} | {c['result']} | {c['title']} |" for c in report["checks"]]
    return report, "\n".join(lines) + "\n"


def _md(s: str) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ")


__all__ = ["CHECKS", "HINTS", "MIN_CLASS_MAJOR", "SUPPORTED_REGIONS", "PreflightFinding", "PreflightOptions",
           "check_a05_cloud", "check_p01_create_clean_room", "check_p02_open_sharing", "check_p03_serverless",
           "check_p04_region", "check_p05_tables", "check_p06_owner_privileges", "check_p07_compliance",
           "check_p08_paths", "check_p09_jars", "check_jar", "verify_jar_udfs", "jar_volume_path",
           "class_file_major", "run_preflight", "render_report", "has_errors"]
