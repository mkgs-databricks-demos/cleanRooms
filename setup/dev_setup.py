# Databricks notebook source
# DBTITLE 1,Overview
# MAGIC %md
# MAGIC # Clean Rooms SDK — Dev setup (manual prerequisite P1)
# MAGIC **Matthew Giglia | Field Engineering** · 2026-12-07
# MAGIC
# MAGIC Creates or checks everything Build 1 needs on the **dev** target, then writes
# MAGIC `docs/research/dev_setup_report.md`. Idempotent: safe to re-run. Starts in **dry run** (prints the SQL only).
# MAGIC
# MAGIC | Step | Creates / checks |
# MAGIC |---|---|
# MAGIC | 1 | Checks the existing catalog `<catalog>` (required; the notebook never creates a catalog — it must already exist) and creates schema `cleanrooms` |
# MAGIC | 2 | Volumes `runs`, `plans`, `approvals`, `evidence`, `kits`, `artifacts` |
# MAGIC | 3 | Checks that each role principal (owners, approvers, runners, reviewers) resolves in Unity Catalog; optionally removes the v1 workspace-local `cr_*_dev` groups |
# MAGIC | 4 | Grants (approvals volume writable by approvers only; the run-as SP can read approvals but not write them) |
# MAGIC | 5 | `CREATE CLEAN ROOM` on the metastore for the run-as SP and the owner principals (needs metastore admin) |
# MAGIC | 6 | Example data for both example manifests: `<catalog>.study.cohort`, `cohort_summary` view, `reference_features`, volumes `study.files` and `study.jars` |
# MAGIC | 7 | Read-only checks: serverless, OpenSharing / Delta Sharing on the metastore |
# MAGIC
# MAGIC **v2 (2026-12-08):** no longer creates workspace-local groups; UC only resolves account-level principals. Each role widget takes account-level group names or user emails, comma-separated.

# COMMAND ----------

# DBTITLE 1,Widgets
dbutils.widgets.text("catalog", "", "SDK state + example data catalog (required; must already exist)")
dbutils.widgets.text("run_as_sp", "", "Run-as service principal application ID")
# Role principals: comma-separated ACCOUNT-level group names or user emails
dbutils.widgets.text("owners", "cr_owners_dev", "Owners (account groups / user emails)")
dbutils.widgets.text("approver_principals", "cr_approvers_dev", "Approvers (account groups / user emails)")
dbutils.widgets.text("runner_principals", "cr_runners_dev", "Runners (account groups / user emails)")
dbutils.widgets.text("reviewer_principals", "cr_reviewers_dev", "Reviewers (account groups / user emails)")
dbutils.widgets.dropdown("remove_workspace_local_groups", "false", ["true", "false"], "Remove v1 workspace-local cr_*_dev groups")
dbutils.widgets.dropdown("dry_run", "true", ["true", "false"], "Dry run (print SQL only)")

# COMMAND ----------

# DBTITLE 1,Config and step helper
import datetime as dt, os
from databricks.sdk import WorkspaceClient
from databricks.sdk.service import iam

w = WorkspaceClient()
CAT = dbutils.widgets.get("catalog").strip()
assert CAT, "set the catalog widget"
SP = dbutils.widgets.get("run_as_sp").strip()
REMOVE_LOCAL = dbutils.widgets.get("remove_workspace_local_groups") == "true"
DRY = dbutils.widgets.get("dry_run") == "true"
ME = w.current_user.me().user_name
# v1 created these as workspace-local groups; Unity Catalog cannot grant to them
V1_LOCAL_GROUPS = ["cr_owners_dev", "cr_approvers_dev", "cr_runners_dev", "cr_reviewers_dev"]
VOLUMES = ["runs", "plans", "approvals", "evidence", "kits", "artifacts"]
REPORT = []


def step(name, sql=None, fn=None, required=True):
    """Run one SQL statement or function; record PASS / FAIL / DRY / WARN."""
    try:
        if sql:
            if DRY:
                REPORT.append((name, "DRY", sql)); print("DRY  ", sql); return
            spark.sql(sql)
        if fn:
            detail = fn()
            REPORT.append((name, "PASS", detail or sql or "")); print("PASS ", name, detail or ""); return
        REPORT.append((name, "PASS", sql)); print("PASS ", name)
    except Exception as e:
        status = "FAIL" if required else "WARN"
        REPORT.append((name, status, f"{type(e).__name__}: {str(e)[:300]}")); print(status, name, e)


q = lambda s: "`" + s.replace("`", "``") + "`"


def _csv(widget):
    return [a.strip() for a in dbutils.widgets.get(widget).split(",") if a.strip()]


ROLE = {
    "owners": _csv("owners"),
    "approvers": _csv("approver_principals"),
    "runners": _csv("runner_principals"),
    "reviewers": _csv("reviewer_principals"),
}
OWN = list(dict.fromkeys(ROLE["owners"] + ([SP] if SP else [])))

print(f"user={ME} catalog={CAT} sp={SP or '(none)'} dry_run={DRY}")
for role, principals in ROLE.items():
    print(f"  {role}: {principals}")
if not ROLE["approvers"]:
    print("WARNING: no approver principals set; nobody will be able to write the approvals volume")
elif len(ROLE["approvers"]) == 1 and "@" in ROLE["approvers"][0]:
    print("WARNING: approvers is a single user email; separation of duties needs two people (use an account-level group with 2+ members)")
if SP and SP in ROLE["approvers"]:
    print("WARNING: the run-as SP is listed as an approver; it will NOT be granted WRITE on approvals")

# COMMAND ----------

# DBTITLE 1,Section 1-2
# MAGIC %md ## 1–2. Catalog check, schema, volumes

# COMMAND ----------

# DBTITLE 1,Catalog check, schema, volumes
def check_catalog():
    """Read-only: never create a catalog (the dev metastore's catalog quota may be exhausted)."""
    c = w.catalogs.get(CAT)
    return f"exists; owner={c.owner}"


step("catalog", fn=check_catalog)
step("schema cleanrooms", f"CREATE SCHEMA IF NOT EXISTS {q(CAT)}.cleanrooms")
for v in VOLUMES:
    step(f"volume cleanrooms.{v}", f"CREATE VOLUME IF NOT EXISTS {q(CAT)}.cleanrooms.{v}")

# COMMAND ----------

# DBTITLE 1,Section 3
# MAGIC %md ## 3. Role principals
# MAGIC Each principal must resolve in Unity Catalog (account-level group or user email). Workspace-local groups do not.

# COMMAND ----------

# DBTITLE 1,Role principal checks
def check_principal(p):
    """A real (idempotent) grant is the only reliable test that UC can resolve the principal."""
    try:
        spark.sql(f"GRANT USE SCHEMA ON SCHEMA {q(CAT)}.cleanrooms TO {q(p)}")
    except Exception as e:
        if "PRINCIPAL_DOES_NOT_EXIST" in str(e):
            raise RuntimeError(f"{p} not found in Unity Catalog: create it as an ACCOUNT-level group/user, or use a user email") from None
        raise
    return "resolves in Unity Catalog"


for role, principals in ROLE.items():
    for p in principals:
        name = f"principal check {role}: {p}"
        if DRY:
            step(name, f"GRANT USE SCHEMA ON SCHEMA {q(CAT)}.cleanrooms TO {q(p)}")
        else:
            step(name, fn=lambda p=p: check_principal(p))


def remove_v1_local_groups():
    """Delete only workspace-local groups with the v1 names; never touch account groups."""
    out = []
    for name in V1_LOCAL_GROUPS:
        for g in w.groups.list(filter=f'displayName eq "{name}"'):
            kind = getattr(g.meta, "resource_type", None) if g.meta else None
            if kind != "WorkspaceGroup":
                out.append(f"kept {name} ({g.id}): type {kind or 'unknown'}, not workspace-local")
            elif DRY:
                out.append(f"would delete {name} ({g.id})")
            else:
                w.groups.delete(g.id)
                out.append(f"deleted {name} ({g.id})")
    return "; ".join(out) or "none found"


if REMOVE_LOCAL:
    step("remove v1 workspace-local groups", fn=remove_v1_local_groups, required=False)

# COMMAND ----------

# DBTITLE 1,Section 4
# MAGIC %md ## 4. Grants
# MAGIC The approvals volume is the approval gate's trust anchor: only the approver principals may write it. The run-as SP never gets WRITE on approvals.

# COMMAND ----------

# DBTITLE 1,Grants from ROLE
ALL = list(dict.fromkeys([p for ps in ROLE.values() for p in ps] + ([SP] if SP else [])))
READERS = list(dict.fromkeys(ROLE["approvers"] + ROLE["reviewers"]))
APPROVAL_WRITERS = [p for p in ROLE["approvers"] if p != SP]  # the run-as SP never writes approvals

for p in ALL:
    step(f"USE CATALOG → {p}", f"GRANT USE CATALOG ON CATALOG {q(CAT)} TO {q(p)}")
    step(f"USE SCHEMA cleanrooms → {p}", f"GRANT USE SCHEMA ON SCHEMA {q(CAT)}.cleanrooms TO {q(p)}")
for v in ["runs", "plans", "evidence", "kits", "artifacts"]:
    for p in OWN:
        step(f"READ+WRITE {v} → {p}", f"GRANT READ VOLUME, WRITE VOLUME ON VOLUME {q(CAT)}.cleanrooms.{v} TO {q(p)}")
    for p in READERS:
        step(f"READ {v} → {p}", f"GRANT READ VOLUME ON VOLUME {q(CAT)}.cleanrooms.{v} TO {q(p)}")
for p in APPROVAL_WRITERS:
    step(f"WRITE approvals → {p}", f"GRANT READ VOLUME, WRITE VOLUME ON VOLUME {q(CAT)}.cleanrooms.approvals TO {q(p)}")
for p in OWN:
    step(f"READ approvals → {p}", f"GRANT READ VOLUME ON VOLUME {q(CAT)}.cleanrooms.approvals TO {q(p)}")

# COMMAND ----------

# MAGIC %md ## 5. CREATE CLEAN ROOM on the metastore (needs metastore admin)

# COMMAND ----------

# DBTITLE 1,CREATE CLEAN ROOM grants
for p in OWN:
    step(f"CREATE CLEAN ROOM → {p}", f"GRANT CREATE CLEAN ROOM ON METASTORE TO {q(p)}", required=False)

# COMMAND ----------

# MAGIC %md ## 6. Example data for the two example manifests

# COMMAND ----------

# DBTITLE 1,Example data
step("schema study", f"CREATE SCHEMA IF NOT EXISTS {q(CAT)}.study")
step("table study.cohort", f"""CREATE TABLE IF NOT EXISTS {q(CAT)}.study.cohort AS
SELECT concat('pk_', lpad(cast(id AS STRING), 6, '0')) AS patient_key,
       element_at(array('F','M'), cast(id % 2 AS INT) + 1) AS sex,
       cast(18 + id % 70 AS INT) AS age,
       element_at(array('NE','SE','MW','W'), cast(id % 4 AS INT) + 1) AS region,
       to_json(named_struct('bmi', 20 + id % 15, 'a1c', 5 + (id % 40) / 10.0)) AS features
FROM range(1000)""")
step("view study.cohort_summary", f"""CREATE VIEW IF NOT EXISTS {q(CAT)}.study.cohort_summary AS
SELECT region, sex, count(*) AS n FROM {q(CAT)}.study.cohort GROUP BY region, sex HAVING count(*) >= 11""")
step("table study.reference_features", f"""CREATE TABLE IF NOT EXISTS {q(CAT)}.study.reference_features AS
SELECT cast(id AS INT) AS feature_id, concat('f_', id) AS feature_name, rand(42) AS weight FROM range(20)""")
step("volume study.files", f"CREATE VOLUME IF NOT EXISTS {q(CAT)}.study.files")
step("volume study.jars", f"CREATE VOLUME IF NOT EXISTS {q(CAT)}.study.jars")
for p in OWN:
    step(f"USE+SELECT study → {p}", f"GRANT USE SCHEMA, SELECT, READ VOLUME ON SCHEMA {q(CAT)}.study TO {q(p)}")

# COMMAND ----------

# MAGIC %md ## 7. Read-only platform checks

# COMMAND ----------

def check_sharing():
    s = w.metastores.summary()
    scope = getattr(s, "delta_sharing_scope", None)
    return f"metastore {s.global_metastore_id}; delta_sharing_scope={scope}"
step("OpenSharing / Delta Sharing", fn=check_sharing, required=False)
step("serverless SQL available", fn=lambda: str(spark.sql("SELECT current_version()").collect()[0][0]), required=False)
step("Clean Rooms API reachable", fn=lambda: f"{len(list(w.clean_rooms.list()))} rooms visible", required=False)

# COMMAND ----------

# MAGIC %md ## Report

# COMMAND ----------

nb_path = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
repo = "/Workspace" + nb_path.rsplit("/setup/", 1)[0]
os.makedirs(f"{repo}/docs/research", exist_ok=True)
fails = [r for r in REPORT if r[1] == "FAIL"]
lines = [f"# Dev setup report — {dt.date.today().isoformat()}", "",
         f"Run by {ME} · catalog `{CAT}` · run-as SP `{SP or 'not set'}` · dry run: {DRY}", "",
         f"**Result:** {'FAIL' if fails else ('DRY RUN' if DRY else 'PASS')} ({len(fails)} failures)", "",
         "| Step | Status | Detail |", "|---|---|---|"]
lines += [f"| {n} | {s} | {str(d).replace('|', '/').replace(chr(10), ' ')[:240]} |" for n, s, d in REPORT]
out = f"{repo}/docs/research/dev_setup_report.md"
if DRY:
    print("\n".join(lines)); print("\nDry run: report not written. Re-run with dry_run=false.")
else:
    open(out, "w").write("\n".join(lines)); print("report ->", out)
