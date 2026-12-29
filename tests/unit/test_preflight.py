"""Unit tests for live preflight checks A05, P01–P09 (session 03). A fake WorkspaceClient; no network."""
from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import zipfile
from types import SimpleNamespace as NS

import pytest
from databricks.sdk.errors import NotFound, PermissionDenied

from cleanroomsdk.manifest import Severity
from cleanroomsdk.manifest import preflight as pf
from cleanroomsdk.manifest.model import Asset

OWNER = "cr-owner@provider.example.com"
COOWNER = "cr-coowner@provider.example.com"
ME = "builder@provider.example.com"
CAT = "main_cr"


def _class(major: int) -> bytes:
    return b"\xca\xfe\xba\xbe" + (0).to_bytes(2, "big") + major.to_bytes(2, "big") + b"\x00" * 8


# Fixed zip entry time so the same arguments always give the same bytes (and sha256);
# writestr(name, ...) would stamp the current time.
ZIP_TIME = (2026, 1, 1, 0, 0, 0)


def make_jar(major: int = 61, n_classes: int = 1) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo("META-INF/MANIFEST.MF", date_time=ZIP_TIME), "Manifest-Version: 1.0\n")
        for i in range(n_classes):
            z.writestr(zipfile.ZipInfo(f"com/provider/C{i}.class", date_time=ZIP_TIME), _class(major))
    return buf.getvalue()


GOOD_JAR = make_jar(61)
GOOD_SHA = hashlib.sha256(GOOD_JAR).hexdigest()
UDF_PATH = f"/Volumes/{CAT}/study/jars/score-1.4.2.jar"
ANALYSIS_PATH = f"/Volumes/{CAT}/study/jars/recalibrate-2.0.0.jar"


class FakeW:
    """Minimal WorkspaceClient stand-in. Defaults describe a healthy creator workspace."""

    def __init__(self, **kw):
        self.summary = NS(cloud="aws", region="eu-west-1", owner="metastore-admins", metastore_id="ms-1",
                          name="example-metastore", delta_sharing_scope="INTERNAL_AND_EXTERNAL")
        self.me = NS(user_name=ME, groups=[NS(display="users")])
        self.effective: dict[tuple, list[str]] = {("metastore", "ms-1", ME): ["CREATE_CLEAN_ROOM"]}
        for p in (OWNER, COOWNER):
            self.effective[("catalog", CAT, p)] = ["USE_CATALOG"]
            self.effective[("schema", f"{CAT}.study", p)] = ["USE_SCHEMA"]
            self.effective[("table", f"{CAT}.study.reference_features", p)] = ["SELECT"]
            self.effective[("volume", f"{CAT}.study.jars", p)] = ["READ_VOLUME"]
        self.tables_by_name = {f"{CAT}.study.reference_features": NS(table_type="MANAGED", data_source_format="DELTA",
                                                                       owner="someone")}
        self.files_by_path = {UDF_PATH: GOOD_JAR, ANALYSIS_PATH: make_jar(61)}
        self.workspace_paths: set[str] = set()
        self.csp = NS(is_enabled=True, compliance_standards=["HIPAA"])
        self.serverless = True
        self.calls: list[tuple] = []
        self.__dict__.update(kw)
        fw = self

        class _Metastores:
            def summary(self):
                return fw.summary

        class _CurrentUser:
            def me(self):
                return fw.me

        class _Grants:
            def get_effective(self, securable_type, full_name, *, principal=None, **_):
                fw.calls.append(("grants.get_effective", securable_type, full_name, principal))
                privs = fw.effective.get((securable_type, full_name, principal), [])
                return NS(privilege_assignments=[NS(principal=principal,
                                                    privileges=[NS(privilege=p) for p in privs])])

        class _Tables:
            def get(self, full_name, **_):
                if full_name not in fw.tables_by_name:
                    raise NotFound(f"Table '{full_name}' does not exist.")
                return fw.tables_by_name[full_name]

        class _Owned:
            def get(self, name):
                raise NotFound(name)

            read = get

        class _Warehouses:
            def list(self):
                return [NS(enable_serverless_compute=fw.serverless)]

        class _CSP:
            def get(self, **_):
                return NS(compliance_security_profile_workspace=fw.csp)

        class _Workspace:
            def get_status(self, path):
                if path not in fw.workspace_paths:
                    raise NotFound(path)
                return NS(path=path)

        class _Files:
            def get_metadata(self, path):
                if path not in fw.files_by_path:
                    raise NotFound(path)
                return NS(content_length=len(fw.files_by_path[path]))

            def download(self, path):
                if path not in fw.files_by_path:
                    raise NotFound(path)
                return NS(contents=io.BytesIO(fw.files_by_path[path]))

        self.metastores, self.current_user, self.grants = _Metastores(), _CurrentUser(), _Grants()
        self.tables, self.catalogs, self.schemas, self.volumes = _Tables(), _Owned(), _Owned(), _Owned()
        self.warehouses, self.settings = _Warehouses(), NS(compliance_security_profile=_CSP())
        self.workspace, self.files = _Workspace(), _Files()


@pytest.fixture
def manifest(load, tmp_path):
    """examples/packaged_jar_provider on prd (aws eu-west-1, HIPAA, owners x2, table + volume + notebook
    with one JAR UDF + one JAR analysis), relocated so its notebook exists under tmp_path."""
    m = load("packaged_jar_provider", score_jar_sha256=GOOD_SHA)
    (tmp_path / "analyses").mkdir()
    (tmp_path / "analyses" / "score_cohort.ipynb").write_text("{}")
    return dataclasses.replace(m, source=str(tmp_path / "cleanroom.yml"))


def codes(findings, severity=Severity.ERROR):
    return [f.code for f in findings if f.severity is severity]


# ------------------------------------------------------------------ A05

def test_a05_pass(manifest):
    assert pf.check_a05_cloud(FakeW(), manifest) == []


def test_a05_fail_cloud_mismatch(manifest):
    w = FakeW()
    w.summary.cloud = "azure"
    fs = pf.check_a05_cloud(w, manifest)
    assert codes(fs) == ["A05"] and "azure" in fs[0].message and fs[0].hint


# ------------------------------------------------------------------ P01

def test_p01_pass_with_privilege(manifest):
    assert pf.check_p01_create_clean_room(FakeW(), manifest) == []


def test_p01_pass_metastore_admin_via_group(manifest):
    w = FakeW(effective={})
    w.me = NS(user_name=ME, groups=[NS(display="metastore-admins")])
    assert pf.check_p01_create_clean_room(w, manifest) == []


def test_p01_accepts_space_separated_privilege_names(manifest):
    w = FakeW(effective={("metastore", "ms-1", ME): ["CREATE CLEAN ROOM"]})
    assert pf.check_p01_create_clean_room(w, manifest) == []


def test_p01_fail(manifest):
    w = FakeW(effective={})
    fs = pf.check_p01_create_clean_room(w, manifest)
    assert codes(fs) == ["P01"]
    assert f"TO `{ME}`" in fs[0].hint


def test_p01_explicit_principal(manifest):
    w = FakeW()
    assert codes(pf.check_p01_create_clean_room(w, manifest, principal="sp-app-id")) == ["P01"]


# ------------------------------------------------------------------ P02

def test_p02_pass(manifest):
    assert pf.check_p02_open_sharing(FakeW(), manifest) == []


def test_p02_fail_internal_only(manifest):
    w = FakeW()
    w.summary.delta_sharing_scope = "INTERNAL"
    assert codes(pf.check_p02_open_sharing(w, manifest)) == ["P02"]


# ------------------------------------------------------------------ P03

def test_p03_pass(manifest):
    assert pf.check_p03_serverless(FakeW(), manifest) == []


def test_p03_unknown_is_warning(manifest):
    fs = pf.check_p03_serverless(FakeW(serverless=False), manifest)
    assert codes(fs, Severity.WARNING) == ["P03"] and codes(fs) == []


def test_p03_fail_from_probe(manifest):
    fs = pf.check_p03_serverless(FakeW(), manifest, probe=lambda w: False)
    assert codes(fs) == ["P03"] and "account admin" in fs[0].hint


# ------------------------------------------------------------------ P04

def test_p04_pass(manifest):
    assert pf.check_p04_region(FakeW(), manifest) == []


def test_p04_fail_unsupported_region(manifest):
    m = dataclasses.replace(manifest, region="mars-north-1")
    w = FakeW()
    w.summary.region = "mars-north-1"
    fs = pf.check_p04_region(w, m)
    assert codes(fs) == ["P04"] and "not a supported" in fs[0].message


def test_p04_override_list(manifest):
    m = dataclasses.replace(manifest, region="mars-north-1")
    w = FakeW()
    w.summary.region = "mars-north-1"
    assert pf.check_p04_region(w, m, supported={"aws": ["mars-north-1"]}) == []


def test_p04_fail_metastore_region_mismatch(manifest):
    w = FakeW()
    w.summary.region = "us-east-1"
    fs = pf.check_p04_region(w, manifest)
    assert codes(fs) == ["P04"] and "us-east-1" in fs[0].message


# ------------------------------------------------------------------ P05

def test_p05_pass_delta_and_managed_iceberg(manifest):
    assert pf.check_p05_tables(FakeW(), manifest) == []
    w = FakeW()
    w.tables_by_name[f"{CAT}.study.reference_features"] = NS(table_type="MANAGED", data_source_format="ICEBERG")
    assert pf.check_p05_tables(w, manifest) == []


def test_p05_fail_missing(manifest):
    fs = pf.check_p05_tables(FakeW(tables_by_name={}), manifest)
    assert codes(fs) == ["P05"] and "does not exist" in fs[0].message and fs[0].path == "assets[0]"


@pytest.mark.parametrize("ttype,fmt", [("EXTERNAL", "PARQUET"), ("FOREIGN", "ICEBERG"), ("EXTERNAL", "ICEBERG")])
def test_p05_fail_format(manifest, ttype, fmt):
    w = FakeW()
    w.tables_by_name[f"{CAT}.study.reference_features"] = NS(table_type=ttype, data_source_format=fmt)
    assert codes(pf.check_p05_tables(w, manifest)) == ["P05"]


def test_p05_view_asset(manifest):
    view = Asset("view", local_name=f"{CAT}.study.v")
    m = dataclasses.replace(manifest, assets=(view,))
    w = FakeW(tables_by_name={f"{CAT}.study.v": NS(table_type="VIEW", data_source_format=None)})
    assert pf.check_p05_tables(w, m) == []
    w.tables_by_name[f"{CAT}.study.v"] = NS(table_type="MANAGED", data_source_format="DELTA")
    assert codes(pf.check_p05_tables(w, m), Severity.WARNING) == ["P05"]


# ------------------------------------------------------------------ P06

def test_p06_pass_all_owners(manifest):
    w = FakeW()
    assert pf.check_p06_owner_privileges(w, manifest) == []
    checked = {c[3] for c in w.calls if c[0] == "grants.get_effective"}
    assert checked == {OWNER, COOWNER}


def test_p06_fail_missing_select_for_coowner(manifest):
    w = FakeW()
    w.effective[("table", f"{CAT}.study.reference_features", COOWNER)] = []
    fs = pf.check_p06_owner_privileges(w, manifest)
    assert codes(fs) == ["P06"]
    assert COOWNER in fs[0].message and fs[0].hint == f"GRANT SELECT ON TABLE {CAT}.study.reference_features TO `{COOWNER}`"


def test_p06_fail_missing_read_volume_and_use_schema(manifest):
    w = FakeW()
    w.effective[("volume", f"{CAT}.study.jars", OWNER)] = []
    w.effective[("schema", f"{CAT}.study", OWNER)] = []
    msgs = [f.message for f in pf.check_p06_owner_privileges(w, manifest)]
    assert any("READ VOLUME" in s for s in msgs) and any("USE SCHEMA" in s for s in msgs)


def test_p06_all_privileges_and_ownership_count(manifest):
    w = FakeW()
    w.effective[("table", f"{CAT}.study.reference_features", OWNER)] = ["ALL_PRIVILEGES"]
    w.effective[("table", f"{CAT}.study.reference_features", COOWNER)] = []
    w.tables_by_name[f"{CAT}.study.reference_features"].owner = COOWNER
    assert pf.check_p06_owner_privileges(w, manifest) == []


# ------------------------------------------------------------------ P07

def test_p07_pass_hipaa(manifest):
    assert pf.check_p07_compliance(FakeW(), manifest) == []


def test_p07_pass_dev_disabled_and_empty_expected(manifest):
    m = dataclasses.replace(manifest, expected_compliance_standards=())
    assert pf.check_p07_compliance(FakeW(csp=NS(is_enabled=False, compliance_standards=[])), m) == []


def test_p07_fail_disabled_but_expected(manifest):
    fs = pf.check_p07_compliance(FakeW(csp=NS(is_enabled=False, compliance_standards=None)), manifest)
    assert codes(fs) == ["P07"] and "disabled" in fs[0].message


def test_p07_extra_standard_is_warning(manifest):
    fs = pf.check_p07_compliance(FakeW(csp=NS(is_enabled=True, compliance_standards=["HIPAA", "PCI_DSS"])), manifest)
    assert codes(fs) == [] and codes(fs, Severity.WARNING) == ["P07"]


# ------------------------------------------------------------------ P08

def test_p08_pass(manifest):
    assert pf.check_p08_paths(FakeW(), manifest) == []


def test_p08_fail_missing_notebook_and_jar_analysis(manifest, tmp_path):
    (tmp_path / "analyses" / "score_cohort.ipynb").unlink()
    w = FakeW()
    del w.files_by_path[ANALYSIS_PATH]
    fs = pf.check_p08_paths(w, manifest)
    assert codes(fs) == ["P08", "P08"]
    assert "score_cohort.ipynb" in fs[0].message and "recalibrate-2.0.0.jar" in fs[1].message


def test_p08_workspace_notebook_without_extension(manifest):
    m = dataclasses.replace(manifest, source="/Workspace/Users/x@example.com/proj/cleanroom.yml")
    w = FakeW(workspace_paths={"/Users/x@example.com/proj/analyses/score_cohort"})
    assert pf.check_p08_paths(w, m) == []


def test_p08_fail_jar_analysis_outside_volume(manifest):
    assets = tuple(dataclasses.replace(a, volume_path="/Workspace/x-2.0.0.jar") if a.type == "jar_analysis" else a
                   for a in manifest.assets)
    fs = pf.check_p08_paths(FakeW(), dataclasses.replace(manifest, assets=assets))
    assert codes(fs) == ["P08"] and "not in a UC volume" in fs[0].message


# ------------------------------------------------------------------ P09 (standalone)

def test_p09_pass(manifest):
    assert pf.verify_jar_udfs(FakeW(), manifest) == []
    assert pf.check_jar(FakeW(), UDF_PATH, GOOD_SHA) == []


def test_p09_jar_volume_path():
    assert pf.jar_volume_path("c.s.v", "a-1.0.0.jar") == "/Volumes/c/s/v/a-1.0.0.jar"


def test_p09_fail_sha_mismatch_after_overwrite(manifest):
    w = FakeW()
    w.files_by_path[UDF_PATH] = make_jar(61, n_classes=2)  # overwritten in place
    fs = pf.verify_jar_udfs(w, manifest)
    assert codes(fs) == ["P09"] and "sha256" in fs[0].message and fs[0].path == "assets[2].jar_udfs[0]"


def test_p09_fail_missing(manifest):
    w = FakeW()
    del w.files_by_path[UDF_PATH]
    fs = pf.verify_jar_udfs(w, manifest)
    assert codes(fs) == ["P09"] and "not found" in fs[0].message


def test_p09_fail_old_bytecode():
    old = make_jar(52)  # Java 8
    w = FakeW(files_by_path={UDF_PATH: old})
    fs = pf.check_jar(w, UDF_PATH, hashlib.sha256(old).hexdigest())
    assert codes(fs) == ["P09"] and "Java 8" in fs[0].message


def test_p09_fail_not_a_jar_and_no_classes():
    w = FakeW(files_by_path={UDF_PATH: b"not a zip"})
    assert any("not a valid JAR" in f.message for f in pf.check_jar(w, UDF_PATH, hashlib.sha256(b"not a zip").hexdigest()))
    empty = make_jar(61, n_classes=0)
    w = FakeW(files_by_path={UDF_PATH: empty})
    assert ["no class files" in f.message for f in pf.check_jar(w, UDF_PATH, hashlib.sha256(empty).hexdigest())] == [True]


def test_class_file_major_uses_highest():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("shaded/Old.class", _class(52))
        z.writestr("com/provider/New.class", _class(61))
    assert pf.class_file_major(buf.getvalue()) == 61


# ------------------------------------------------------------------ run_preflight / render_report

def test_run_preflight_all_pass_and_context_client(manifest):
    ctx = NS(workspace_client=lambda: FakeW())  # RunContext-style factory
    fs = pf.run_preflight(ctx, manifest)
    assert fs == []
    report, md = pf.render_report(fs)
    assert report["ok"] and all(c["result"] == "pass" for c in report["checks"])
    assert [c["code"] for c in report["checks"]] == ["A05"] + [f"P0{i}" for i in range(1, 10)]
    assert "**Result: PASS**" in md and "## Failures" not in md
    json.dumps(report)


def test_run_preflight_api_error_becomes_finding(manifest):
    w = FakeW()

    def boom(**_):
        raise PermissionDenied("no access to settings")
    w.settings.compliance_security_profile.get = boom
    fs = pf.run_preflight(w, manifest)
    assert codes(fs) == ["P07"] and "no access" in fs[0].message


def test_render_report_failures_first_with_hints(manifest):
    w = FakeW(serverless=False, effective={})  # P01 error, P03 warning, P06 errors
    w.summary.delta_sharing_scope = "INTERNAL"  # P02 error
    fs = pf.run_preflight(w, manifest)
    assert pf.has_errors(fs)
    report, md = pf.render_report(fs)
    sev = [f["severity"] for f in report["findings"]]
    assert sev == sorted(sev, key=lambda s: s != "error")  # errors before warnings
    assert report["findings"][0]["code"] == "P01" and all(f["hint"] for f in report["findings"])
    results = {c["code"]: c["result"] for c in report["checks"]}
    assert results["P01"] == "fail" and results["P03"] == "warn" and results["P05"] == "pass"
    assert md.index("## Failures") < md.index("## Checks")
    assert "**Result: FAIL**" in md and HINTS_IN(md)


def HINTS_IN(md: str) -> bool:
    return pf.HINTS["P02"].split("(")[0].strip() in md


def test_run_preflight_with_session_02_run_context(manifest):
    from cleanroomsdk.context import RunContext
    ctx = RunContext(target="prd", catalog=CAT, room="study_xyz", client_factory=FakeW)
    assert pf.run_preflight(ctx, manifest) == []


def test_preflight_finding_is_a_rules_finding():
    from cleanroomsdk.manifest.rules import Finding
    f = pf.PreflightFinding("P01", Severity.ERROR, "m", "", "h")
    assert isinstance(f, Finding) and str(f) == "P01 error: m"
