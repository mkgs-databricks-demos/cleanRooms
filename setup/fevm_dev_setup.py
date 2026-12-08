# Databricks notebook source
# MAGIC %md
# MAGIC # Clean Rooms SDK — FEVM dev setup (manual prerequisite P1)
# MAGIC **Matthew Giglia | Field Engineering** · 2026-12-07
# MAGIC
# MAGIC Creates or checks everything Build 1 needs on the FEVM **dev** target, then writes
# MAGIC `docs/research/fevm_dev_setup_report.md`. Idempotent: safe to re-run. Starts in **dry run** (prints the SQL only).
# MAGIC
# MAGIC | Step | Creates / checks |
# MAGIC |---|---|
# MAGIC | 1 | Catalog `<catalog>` (default `dev_cleanrooms`) and schema `cleanrooms` |
# MAGIC | 2 | Volumes `runs`, `plans`, `approvals`, `evidence`, `kits`, `artifacts` |
# MAGIC | 3 | Groups `cr_owners_dev`, `cr_approvers_dev`, `cr_runners_dev`, `cr_reviewers_dev` (+ approver membership) |
# MAGIC | 4 | Grants (approvals volume writable by approvers only; the run-as SP can read approvals but not write them) |
# MAGIC | 5 | `CREATE CLEAN ROOM` on the metastore for the run-as SP and `cr_owners_dev` (needs metastore admin) |
# MAGIC | 6 | Example data for both example manifests: `<catalog>.study.cohort`, `cohort_summary` view, `reference_features`, volumes `study.files` and `study.jars` |
# MAGIC | 7 | Read-only checks: serverless, OpenSharing / Delta Sharing on the metastore |
# MAGIC
# MAGIC Group creation here is **workspace-local** (SCIM) as a fallback. Account-level groups are preferred for Unity Catalog; create them in the account console if you can, then re-run with `create_groups=false`.

# COMMAND ----------

dbutils.widgets.text("catalog", "dev_cleanrooms", "SDK state + example data catalog")
dbutils.widgets.text("run_as_sp", "", "Run-as service principal application ID")
dbutils.widgets.text("approvers", "", "Approver emails, comma-separated (two or more)")
dbutils.widgets.text("runners", "", "Runner emails, comma-separated (optional)")
dbutils.widgets.dropdown("create_groups", "true", ["true", "false"], "Create missing groups (workspace-local)")
dbutils.widgets.dropdown("dry_run", "true", ["true", "false"], "Dry run (print SQL only)")

# COMMAND ----------

import datetime as dt, os
from databricks.sdk import WorkspaceClient
from databricks.sdk.service import iam

w = WorkspaceClient()
CAT = dbutils.widgets.get("catalog").strip()
SP = dbutils.widgets.get("run_as_sp").strip()
APPROVERS = [a.strip() for a in dbutils.widgets.get("approvers").split(",") if a.strip()]
RUNNERS = [a.strip() for a in dbutils.widgets.get("runners").split(",") if a.strip()]
CREATE_GROUPS = dbutils.widgets.get("create_groups") == "true"
DRY = dbutils.widgets.get("dry_run") == "true"
ME = w.current_user.me().user_name
GROUPS = ["cr_owners_dev", "cr_approvers_dev", "cr_runners_dev", "cr_reviewers_dev"]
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
print(f"user={ME} catalog={CAT} sp={SP or '(none)'} approvers={APPROVERS} dry_run={DRY}")
if len(APPROVERS) < 2:
    print("WARNING: separation of duties needs at least two approvers")

# COMMAND ----------

# MAGIC %md ## 1–2. Catalog, schema, volumes

# COMMAND ----------

step("catalog", f"CREATE CATALOG IF NOT EXISTS {q(CAT)}")
step("schema cleanrooms", f"CREATE SCHEMA IF NOT EXISTS {q(CAT)}.cleanrooms")
for v in VOLUMES:
    step(f"volume cleanrooms.{v}", f"CREATE VOLUME IF NOT EXISTS {q(CAT)}.cleanrooms.{v}")

# COMMAND ----------

# MAGIC %md ## 3. Groups and membership

# COMMAND ----------

def ensure_group(name):
    found = list(w.groups.list(filter=f'displayName eq "{name}"'))
    if found:
        return f"exists ({found[0].id})"
    if not CREATE_GROUPS:
        raise RuntimeError("missing and create_groups=false")
    if DRY:
        return "would create (dry run)"
    g = w.groups.create(display_name=name)
    return f"created workspace-local group {g.id}"


def add_members(group, emails):
    if not emails:
        return "no members requested"
    g = next(iter(w.groups.list(filter=f'displayName eq "{group}"')), None)
    if not g:
        raise RuntimeError(f"group {group} not found")
    ids = []
    for e in emails:
        u = next(iter(w.users.list(filter=f'userName eq "{e}"')), None)
        if not u:
            raise RuntimeError(f"user {e} not found in workspace")
        ids.append(u.id)
    if DRY:
        return f"would add {emails}"
    w.groups.patch(g.id, operations=[iam.Patch(op=iam.PatchOp.ADD, path="members",
                                               value=[{"value": i} for i in ids])],
                   schemas=[iam.PatchSchema.URN_IETF_PARAMS_SCIM_API_MESSAGES_2_0_PATCH_OP])
    return f"added {emails}"


for g in GROUPS:
    step(f"group {g}", fn=lambda g=g: ensure_group(g))
step("approver membership", fn=lambda: add_members("cr_approvers_dev", APPROVERS))
step("runner membership", fn=lambda: add_members("cr_runners_dev", RUNNERS), required=False)

# COMMAND ----------

# MAGIC %md ## 4. Grants
# MAGIC The approvals volume is the approval gate's trust anchor: only `cr_approvers_dev` may write it.

# COMMAND ----------

principals = ["cr_owners_dev", "cr_approvers_dev", "cr_runners_dev", "cr_reviewers_dev"] + ([SP] if SP else [])
for p in principals:
    step(f"USE CATALOG → {p}", f"GRANT USE CATALOG ON CATALOG {q(CAT)} TO {q(p)}")
    step(f"USE SCHEMA cleanrooms → {p}", f"GRANT USE SCHEMA ON SCHEMA {q(CAT)}.cleanrooms TO {q(p)}")
for v in ["runs", "plans", "evidence", "kits", "artifacts"]:
    for p in (["cr_owners_dev"] + ([SP] if SP else [])):
        step(f"READ+WRITE {v} → {p}", f"GRANT READ VOLUME, WRITE VOLUME ON VOLUME {q(CAT)}.cleanrooms.{v} TO {q(p)}")
    for p in ["cr_approvers_dev", "cr_reviewers_dev"]:
        step(f"READ {v} → {p}", f"GRANT READ VOLUME ON VOLUME {q(CAT)}.cleanrooms.{v} TO {q(p)}")
step("WRITE approvals → cr_approvers_dev", f"GRANT READ VOLUME, WRITE VOLUME ON VOLUME {q(CAT)}.cleanrooms.approvals TO `cr_approvers_dev`")
for p in (["cr_owners_dev"] + ([SP] if SP else [])):
    step(f"READ approvals → {p}", f"GRANT READ VOLUME ON VOLUME {q(CAT)}.cleanrooms.approvals TO {q(p)}")

# COMMAND ----------

# MAGIC %md ## 5. CREATE CLEAN ROOM on the metastore (needs metastore admin)

# COMMAND ----------

for p in (["cr_owners_dev"] + ([SP] if SP else [])):
    step(f"CREATE CLEAN ROOM → {p}", f"GRANT CREATE CLEAN ROOM ON METASTORE TO {q(p)}", required=False)

# COMMAND ----------

# MAGIC %md ## 6. Example data for the two example manifests

# COMMAND ----------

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
for p in (["cr_owners_dev"] + ([SP] if SP else [])):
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
lines = [f"# FEVM dev setup report — {dt.date.today().isoformat()}", "",
         f"Run by {ME} · catalog `{CAT}` · run-as SP `{SP or 'not set'}` · dry run: {DRY}", "",
         f"**Result:** {'FAIL' if fails else ('DRY RUN' if DRY else 'PASS')} ({len(fails)} failures)", "",
         "| Step | Status | Detail |", "|---|---|---|"]
lines += [f"| {n} | {s} | {str(d).replace('|', '/').replace(chr(10), ' ')[:240]} |" for n, s, d in REPORT]
out = f"{repo}/docs/research/fevm_dev_setup_report.md"
if DRY:
    print("\n".join(lines)); print("\nDry run: report not written. Re-run with dry_run=false.")
else:
    open(out, "w").write("\n".join(lines)); print("report ->", out)
