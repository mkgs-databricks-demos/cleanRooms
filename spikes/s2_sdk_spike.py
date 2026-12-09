# Databricks notebook source
# MAGIC %md
# MAGIC # Clean Rooms SDK — Build 1 S2 SDK spike (throwaway)
# MAGIC **Matthew Giglia | Field Engineering** · 2026-12-07 · databricks-sdk >= 0.172.0
# MAGIC
# MAGIC Settles the open L300 §8 unknowns **before** the plan/apply engine is built. Each probe is independent,
# MAGIC records a finding, and never raises past its own cell. Run top to bottom on **FEVM** (a same-metastore
# MAGIC test room is supported by the docs). The last cell writes `docs/research/<date>_sdk_spike_<run>.md`.
# MAGIC
# MAGIC | Probe | Question | L300 ref |
# MAGIC |---|---|---|
# MAGIC | a | Can we create a same-metastore test room (creator invites own metastore) and reach ACTIVE? | S2a |
# MAGIC | b | Is `compliance_security_profile` on create accepted, ignored, or rejected? | Q2 |
# MAGIC | c | Does `package_provider_collaborator_alias` alone create a packaged room? | S2c |
# MAGIC | d | Does `w.grants.update(securable_type="CLEAN_ROOM")` work end to end? | Q4 |
# MAGIC | e | Restricted egress with an FQDN allowlist round-trips? | S2e |
# MAGIC | f | JAR UDF in a notebook run via `clean_rooms_notebook_task`; does replacing the JAR reset approval? | §5.1 |
# MAGIC | g | JAR UDF in a packaged room, consumer-triggered | §5.1 |
# MAGIC | h | Capture this workspace's sharing identifier components (S1 fixture) | S1 |
# MAGIC
# MAGIC **Cost / safety:** every room is named `crsdk_spike_<run>_<probe>`; the cleanup cell deletes them. Nothing
# MAGIC outside the rooms is modified except the optional scratch volume in probe f and a group grant in probe d.

# COMMAND ----------

# MAGIC %pip install -q "databricks-sdk>=0.172.0"
# MAGIC %restart_python

# COMMAND ----------

dbutils.widgets.text("region", "", "Central room region (blank = this metastore's region)")
dbutils.widgets.text("test_group", "account users", "Probe d: existing group to grant (blank = skip)")
dbutils.widgets.text("egress_fqdn", "pypi.org", "Probe e: FQDN for allowlist")
dbutils.widgets.text("jar_volume", "hls_fde_dev.study.jars", "Probe f/g: volume catalog.schema.volume holding a UDF JAR (blank = skip)")
dbutils.widgets.text("jar_v1", "crsdk-spike-udf-1.0.0.jar", "Probe f: JAR file name in jar_volume")
dbutils.widgets.text("jar_handler", "com.databricks.crsdk.spike.HelloUdf.greet", "Probe f: Java handler class.method")
dbutils.widgets.dropdown("cleanup", "true", ["true", "false"], "Delete spike rooms at the end")

# COMMAND ----------

import base64, datetime as dt, hashlib, json, time, traceback, uuid
from datetime import timedelta

import databricks.sdk.version as sdkv
from databricks.sdk import WorkspaceClient
from databricks.sdk.service import cleanrooms as cr, catalog as uc, jobs, settings, workspace as ws

w = WorkspaceClient()
RUN = dt.datetime.utcnow().strftime("%m%d%H%M") + uuid.uuid4().hex[:4]
ME = w.current_user.me().user_name
MS = w.metastores.summary()
GMID = MS.global_metastore_id                     # cloud:region:uuid
CLOUD, MS_REGION = GMID.split(":")[0], GMID.split(":")[1]
REGION = dbutils.widgets.get("region") or MS_REGION
WSID = w.get_workspace_id()
FINDINGS: dict[str, dict] = {}
CREATED: list[str] = []

print(f"sdk={sdkv.__version__} user={ME} metastore={GMID} workspace={WSID} region={REGION} run={RUN}")


def in_room_name(local_fqn, alias="creator"):
    """Run 3 finding: an asset's in-room name must use the adding collaborator's alias as its catalog
    ("catalog name should match collaborator alias creator"); local_name keeps the real catalog.schema.object."""
    _, schema, obj = local_fqn.split(".", 2)
    return f"{alias}.{schema}.{obj}"


SHAPES = {}


def record(probe, status, summary, **detail):
    FINDINGS[probe] = {"status": status, "summary": summary, "detail": detail,
                       "at": dt.datetime.utcnow().isoformat() + "Z"}
    print(f"[{probe}] {status}: {summary}")


def self_collab(alias="partner_self"):
    """Invite our own metastore/workspace/user: the documented same-metastore test pattern."""
    return cr.CleanRoomCollaborator(collaborator_alias=alias, global_metastore_id=GMID,
                                    invite_recipient_email=ME, invite_recipient_workspace_id=WSID)


def egress(mode="RESTRICTED_ACCESS", fqdns=()):
    IAP = settings.EgressNetworkPolicyInternetAccessPolicy
    Dest = settings.EgressNetworkPolicyInternetAccessPolicyInternetDestination
    DT = settings.EgressNetworkPolicyInternetAccessPolicyInternetDestinationInternetDestinationType
    PR = settings.EgressNetworkPolicyInternetAccessPolicyInternetDestinationInternetDestinationFilteringProtocol
    return settings.EgressNetworkPolicy(internet_access=IAP(
        restriction_mode=settings.EgressNetworkPolicyInternetAccessPolicyRestrictionMode[mode],
        allowed_internet_destinations=[Dest(destination=f, type=DT.FQDN, protocol=PR.TCP) for f in fqdns] or None))


def _alias_only(alias):
    return cr.CleanRoomCollaborator(collaborator_alias=alias)


def _with_gmid(alias):
    return cr.CleanRoomCollaborator(collaborator_alias=alias, global_metastore_id=GMID)


def _invitee_no_gmid(alias="partner_self"):
    return cr.CleanRoomCollaborator(collaborator_alias=alias, invite_recipient_email=ME, invite_recipient_workspace_id=WSID)


# Run 1 (no `creator`): "Missing required field: ...creator.collaborator_alias".
# Run 2 (`creator` set):  "Request must leave creator field empty."
# => `creator` is output-only; the server derives it from `collaborators`. Probe a0 tries candidate
#    collaborator shapes (each create fails in ~1 s if rejected) and make_room() reuses the winner.
SHAPE_CANDIDATES = [
    ("S1 creator(alias)+invitee(gmid,email,ws)",        lambda: [_alias_only("creator"), self_collab()]),
    ("S2 creator(alias,gmid)+invitee(gmid,email,ws)",   lambda: [_with_gmid("creator"), self_collab()]),
    ("S3 creator(alias)+invitee(email,ws; no gmid)",    lambda: [_alias_only("creator"), _invitee_no_gmid()]),
    ("S4 creator(alias,gmid)+invitee(email,ws; no gmid)", lambda: [_with_gmid("creator"), _invitee_no_gmid()]),
    ("S5 invitee(gmid,email,ws) only",                  lambda: [self_collab()]),
]
WINNER = {}


def _create(name, collabs, egress_policy, remote_kw, probe):
    remote = cr.CleanRoomRemoteDetail(cloud_vendor=CLOUD, region=REGION, collaborators=collabs,
                                      egress_network_policy=egress_policy, **remote_kw)
    return w.clean_rooms.create_and_wait(cr.CleanRoom(name=name, remote_detailed_info=remote,
                                                      comment=f"cleanroomsdk S2 spike {probe}"),
                                         timeout=timedelta(minutes=25))


def make_room(probe, **remote_kw):
    """Create a spike room with the collaborator shape probe a0 found to work (never sets `creator`)."""
    if not WINNER:
        raise RuntimeError("no working collaborator shape (probe a0 found none)")
    name = f"crsdk_spike_{RUN}_{probe}"
    egress_policy = remote_kw.pop("egress_network_policy", egress())
    t0 = time.time()
    room = _create(name, WINNER["build"](), egress_policy, remote_kw, probe)
    CREATED.append(name)
    SHAPES[probe] = WINNER["label"]
    return room, round(time.time() - t0)

# COMMAND ----------

# MAGIC %md ## h — sharing identifier components (S1 fixture)
# MAGIC The SDK has no API that returns the UI's copy-paste string. Record the parts here, then **also paste the
# MAGIC string from Catalog → Clean Rooms → (org name) → Copy Clean Room sharing identifier** into the widget below
# MAGIC and re-run this cell, so the parser fixture matches the real delimiter.

# COMMAND ----------

dbutils.widgets.text("pasted_sharing_identifier", "aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d:7474657291520070:matthew.giglia@databricks.com", "Probe h: paste the UI sharing identifier")
pasted = dbutils.widgets.get("pasted_sharing_identifier").strip()
record("h", "captured" if pasted else "partial",
       "components recorded" + ("; UI string captured" if pasted else "; paste the UI string to finish"),
       global_metastore_id=GMID, workspace_id=WSID, email=ME, pasted=pasted or None,
       delimiter_guess=(None if not pasted else sorted({c for c in pasted if not c.isalnum() and c not in "-@._"})))

# COMMAND ----------

# MAGIC %md ## a0 — collaborator shape discovery
# MAGIC Learns the create-request shape two ways: (1) reads the collaborator layout of existing rooms on this metastore
# MAGIC (emails masked), (2) tries each candidate shape; rejected shapes fail in about a second. The first accepted
# MAGIC shape is kept for probes a–g. Its room becomes probe a's room (no second create).

# COMMAND ----------

def _mask(s):
    return None if s is None else (s.split("@")[0][:2] + "***@" + s.split("@")[1] if "@" in s else "***")

observed = []
try:
    for r in list(w.clean_rooms.list())[:8]:
        try:
            full = w.clean_rooms.get(r.name)
            rd = full.remote_detailed_info
            observed.append({
                "local_alias": full.local_collaborator_alias,
                "creator": rd.creator.as_dict() if rd and rd.creator else None,
                "collaborators": [{k: (_mask(v) if k == "invite_recipient_email" else ("<gmid>" if k == "global_metastore_id" else v))
                                   for k, v in c.as_dict().items()} for c in (rd.collaborators or [])] if rd else None,
                "package_provider": rd.package_provider_collaborator_alias if rd else None,
            })
        except Exception as ex:
            observed.append({"error": f"{type(ex).__name__}: {str(ex)[:120]}"})
except Exception as ex:
    observed.append({"list_error": f"{type(ex).__name__}: {str(ex)[:200]}"})

attempts = []
for label, build in SHAPE_CANDIDATES:
    name = f"crsdk_spike_{RUN}_a"
    t0 = time.time()
    try:
        room_a0 = _create(name, build(), egress(), {}, "a")
        CREATED.append(name)
        WINNER.update(label=label, build=build, secs=round(time.time() - t0))
        attempts.append({"shape": label, "result": "ACCEPTED", "secs": WINNER["secs"]})
        break
    except Exception as ex:
        attempts.append({"shape": label, "result": f"{type(ex).__name__}: {str(ex)[:200]}", "secs": round(time.time() - t0)})
        print(f"[a0] {label}: {str(ex)[:160]}")

record("a0", "pass" if WINNER else "fail",
       f"accepted shape: {WINNER.get('label')}" if WINNER else "no candidate shape accepted; see attempts + observed",
       attempts=attempts, observed_existing_rooms=observed)

# COMMAND ----------

# MAGIC %md ## a — same-metastore test room

# COMMAND ----------

try:
    if not WINNER:
        raise RuntimeError("skipped: probe a0 found no accepted collaborator shape")
    room_a, secs = room_a0, WINNER["secs"]   # a0's accepted create is probe a's room
    SHAPES["a"] = WINNER["label"]
    record("a", "pass", f"ACTIVE in {secs}s with shape {WINNER['label']}", room_status=str(room_a.status),
           access_restricted=str(room_a.access_restricted),
           local_alias=room_a.local_collaborator_alias,
           remote=room_a.remote_detailed_info.as_dict() if room_a.remote_detailed_info else None)
except Exception as e:
    record("a", "fail", f"{type(e).__name__}: {e}", trace=traceback.format_exc()[-1500:])

# COMMAND ----------

# MAGIC %md ## b — compliance security profile on create

# COMMAND ----------

try:
    ws_csp = None
    try:
        ws_csp = w.settings.compliance_security_profile.get().as_dict()
    except Exception as e:  # setting API may be unavailable to non-admins
        ws_csp = f"unreadable: {type(e).__name__}"
    requested = cr.ComplianceSecurityProfile(is_enabled=True, compliance_standards=[settings.ComplianceStandard.HIPAA])
    try:
        room_b, secs = make_room("b", compliance_security_profile=requested)
        got = room_b.remote_detailed_info.compliance_security_profile
        got_d = got.as_dict() if got else None
        verdict = "accepted" if got_d and got_d.get("compliance_standards") == ["HIPAA"] and got_d.get("is_enabled") else "ignored/inherited"
        record("b", verdict, f"requested HIPAA; room reports {got_d}", workspace_csp=ws_csp, returned=got_d)
    except Exception as e:
        record("b", "rejected", f"{type(e).__name__}: {e}", workspace_csp=ws_csp)
except Exception as e:
    record("b", "error", f"{type(e).__name__}: {e}")

# COMMAND ----------

# MAGIC %md ## c — packaged room via provider alias only

# COMMAND ----------

try:
    room_c, secs = make_room("c", package_provider_collaborator_alias="partner_self")
    rd = room_c.remote_detailed_info
    record("c", "pass" if rd and rd.package_provider_collaborator_alias == "partner_self" else "unexpected",
           f"provider alias on room = {rd.package_provider_collaborator_alias if rd else None}", secs=secs)
    # packaged rooms must reject auto-approval rules (A06)
    try:
        w.clean_room_auto_approval_rules.create(room_c.name, cr.CleanRoomAutoApprovalRule(
            author_scope=cr.CleanRoomAutoApprovalRuleAuthorScope.ANY_AUTHOR, runner_collaborator_alias="creator"))
        FINDINGS["c"]["detail"]["auto_approval_rule"] = "ACCEPTED (A06 assumption wrong)"
    except Exception as e:
        FINDINGS["c"]["detail"]["auto_approval_rule"] = f"rejected: {type(e).__name__}: {str(e)[:200]}"
except Exception as e:
    record("c", "fail", f"{type(e).__name__}: {e}")

# COMMAND ----------

# MAGIC %md ## d — grants on `CLEAN_ROOM`

# COMMAND ----------

grp = dbutils.widgets.get("test_group").strip()
target = next((n for n in CREATED if n.endswith("_a")), None)
if not grp or not target:
    record("d", "skipped", "set test_group widget and make sure probe a passed")
else:
    try:
        before = w.grants.get(securable_type="CLEAN_ROOM", full_name=target).as_dict()
        w.grants.update(securable_type="CLEAN_ROOM", full_name=target,
                        changes=[uc.PermissionsChange(principal=grp, add=[uc.Privilege.EXECUTE_CLEAN_ROOM_TASK])])
        after = w.grants.get(securable_type="CLEAN_ROOM", full_name=target).as_dict()
        sql_ok = None
        try:
            spark.sql(f"SHOW GRANTS ON CLEAN ROOM `{target}`").collect(); sql_ok = True
        except Exception as e:
            sql_ok = f"{type(e).__name__}: {str(e)[:150]}"
        w.grants.update(securable_type="CLEAN_ROOM", full_name=target,
                        changes=[uc.PermissionsChange(principal=grp, remove=[uc.Privilege.EXECUTE_CLEAN_ROOM_TASK])])
        record("d", "pass", "grant + revoke via grants API", before=before, after=after, show_grants_sql=sql_ok)
    except Exception as e:
        record("d", "fail", f"{type(e).__name__}: {e}")

# COMMAND ----------

# MAGIC %md ## e — restricted egress with an allowlist

# COMMAND ----------

fqdn = dbutils.widgets.get("egress_fqdn").strip()
try:
    room_e, secs = make_room("e", egress_network_policy=egress("RESTRICTED_ACCESS", [fqdn]))
    ia = room_e.remote_detailed_info.egress_network_policy.internet_access
    dests = [d.destination for d in (ia.allowed_internet_destinations or [])]
    record("e", "pass" if fqdn in dests and ia.restriction_mode.value == "RESTRICTED_ACCESS" else "unexpected",
           f"mode={ia.restriction_mode.value} allowlist={dests}", secs=secs)
except Exception as e:
    record("e", "fail", f"{type(e).__name__}: {e}")

# COMMAND ----------

# MAGIC %md ## f — JAR UDF inside a notebook run by `clean_rooms_notebook_task`
# MAGIC Needs a small Java UDF JAR (Java 17+) already uploaded to `jar_volume`. Steps: share the volume, upload a
# MAGIC notebook that registers + calls the UDF, approve it (if the self-collaborator can), run it as a one-time
# MAGIC job, then **overwrite the JAR in place** and check whether the notebook's review state or etag changes.

# COMMAND ----------

vol, jar1, handler = (dbutils.widgets.get(k).strip() for k in ("jar_volume", "jar_v1", "jar_handler"))
room_f = next((n for n in CREATED if n.endswith("_a")), None)
if not (vol and jar1 and handler and room_f):
    record("f", "skipped", "set jar_volume, jar_v1, jar_handler and ensure probe a passed")
else:
    det = {}
    try:
        w.clean_room_assets.create(room_f, cr.CleanRoomAsset(name=in_room_name(vol), asset_type=cr.CleanRoomAssetAssetType.VOLUME,
                                   volume_local_details=cr.CleanRoomAssetVolumeLocalDetails(local_name=vol)))
        vol_asset = next(a for a in w.clean_room_assets.list(room_f) if a.asset_type.value == "VOLUME")
        det["volume_asset_name_in_room"] = vol_asset.name
        alias_path = "/Volumes/" + vol_asset.name.replace(".", "/") + "/" + jar1   # in-room alias path
        det["dependencies_path"] = alias_path
        # Documented form (Scala and Java UDFs in Unity Catalog): java_dependencies + environment_version '4',
        # single-quoted HANDLER. TEMPORARY first (no catalog write needed inside the room); failure is itself a finding.
        ddl = ("CREATE OR REPLACE TEMPORARY FUNCTION spike_udf(x STRING) RETURNS STRING LANGUAGE JAVA DETERMINISTIC "
               f"ENVIRONMENT (java_dependencies = '[\"{alias_path}\"]', environment_version = '4') "
               f"HANDLER '{handler}'")
        det["udf_ddl"] = ddl
        src = ("# Databricks notebook source\n"
               f"spark.sql({ddl!r})\n"
               "# COMMAND ----------\n"
               "display(spark.sql(\"SELECT spike_udf('clean rooms') AS out\"))\n")
        tmp_path = f"/Users/{ME}/crsdk_spike_{RUN}_udf"
        w.workspace.import_(tmp_path, content=base64.b64encode(src.encode()).decode(),
                            format=ws.ImportFormat.SOURCE, language=ws.Language.PYTHON, overwrite=True)
        html = w.workspace.export(tmp_path, format=ws.ExportFormat.HTML).content
        w.clean_room_assets.create(room_f, cr.CleanRoomAsset(name="spike_udf", asset_type=cr.CleanRoomAssetAssetType.NOTEBOOK_FILE,
                                   notebook=cr.CleanRoomAssetNotebook(notebook_content=html, environment_version="4",
                                                                      runner_collaborator_aliases=["creator"])))
        nb = w.clean_room_assets.get(room_f, cr.CleanRoomAssetAssetType.NOTEBOOK_FILE, "spike_udf")
        det["etag_v1"], det["review_v1"] = nb.notebook.etag, str(nb.notebook.review_state)
        try:
            w.clean_room_assets.create_clean_room_asset_review(room_f, cr.CleanRoomAssetAssetType.NOTEBOOK_FILE, "spike_udf",
                notebook_review=cr.NotebookVersionReview(etag=nb.notebook.etag,
                    review_state=cr.CleanRoomNotebookReviewNotebookReviewState.APPROVED, comment="S2 spike"))
            det["self_review"] = "accepted"
        except Exception as e:
            det["self_review"] = f"rejected: {type(e).__name__}: {str(e)[:200]}"
        run = w.jobs.submit_and_wait(run_name=f"crsdk_spike_{RUN}_f", tasks=[jobs.SubmitTask(
            task_key="udf", clean_rooms_notebook_task=jobs.CleanRoomsNotebookTask(
                clean_room_name=room_f, notebook_name="spike_udf", etag=nb.notebook.etag))],
            timeout=timedelta(minutes=30))
        det["run_result"] = str(run.state.result_state)
        # overwrite the JAR in place (same name) and re-check review state / etag
        local_jar = f"/Volumes/{vol.replace('.', '/')}/{jar1}"
        data = w.files.download(local_jar).contents.read()
        w.files.upload(local_jar, contents=__import__("io").BytesIO(data + b"\n"), overwrite=True)  # bytes change, name same
        time.sleep(30)
        nb2 = w.clean_room_assets.get(room_f, cr.CleanRoomAssetAssetType.NOTEBOOK_FILE, "spike_udf")
        det["etag_after_jar_overwrite"], det["review_after_jar_overwrite"] = nb2.notebook.etag, str(nb2.notebook.review_state)
        reset = (nb2.notebook.etag != det["etag_v1"]) or ("APPROVED" not in det["review_after_jar_overwrite"])
        record("f", "pass" if "SUCCESS" in det["run_result"] else "run_failed",
               f"run={det['run_result']}; JAR overwrite {'RESET' if reset else 'did NOT reset'} notebook approval", **det)
    except Exception as e:
        det["trace"] = traceback.format_exc()[-1500:]
        record("f", "fail", f"{type(e).__name__}: {e}", **det)

# COMMAND ----------

# MAGIC %md ## g — JAR UDF in a packaged room (consumer-triggered)
# MAGIC A true consumer trigger needs a **second metastore** (the provider's code must be hidden from the consumer).
# MAGIC On a single metastore this probe only checks that the packaged room accepts the volume + UDF notebook.
# MAGIC Full test moves to the Build 2 `tst` target.

# COMMAND ----------

room_g = next((n for n in CREATED if n.endswith("_c")), None)
if not (vol and room_g):
    record("g", "skipped", "needs jar_volume and probe c; full consumer test deferred to Build 2 tst (second metastore)")
else:
    try:
        w.clean_room_assets.create(room_g, cr.CleanRoomAsset(name=in_room_name(vol), asset_type=cr.CleanRoomAssetAssetType.VOLUME,
                                   volume_local_details=cr.CleanRoomAssetVolumeLocalDetails(local_name=vol)))
        record("g", "partial", "packaged room accepted the JAR volume; consumer-triggered run needs a second metastore")
    except Exception as e:
        record("g", "fail", f"{type(e).__name__}: {e}")

# COMMAND ----------

# MAGIC %md ## Contract check — SDK field shapes the SDK design depends on

# COMMAND ----------

import dataclasses
EXPECT = {
    cr.CleanRoom: {"name", "owner", "comment", "enable_shared_output", "remote_detailed_info", "access_restricted", "status", "output_catalog"},
    cr.CleanRoomRemoteDetail: {"cloud_vendor", "region", "creator", "collaborators", "egress_network_policy", "package_provider_collaborator_alias", "compliance_security_profile"},
    cr.CleanRoomCollaborator: {"collaborator_alias", "global_metastore_id", "invite_recipient_email", "invite_recipient_workspace_id"},
    cr.CleanRoomAssetNotebook: {"notebook_content", "runner_collaborator_aliases", "environment_version", "etag", "review_state"},
    jobs.CleanRoomsNotebookTask: {"clean_room_name", "notebook_name", "etag", "notebook_base_parameters"},
}
missing = {c.__name__: sorted(f - {x.name for x in dataclasses.fields(c)}) for c, f in EXPECT.items()}
missing = {k: v for k, v in missing.items() if v}
record("contract", "pass" if not missing else "fail", "SDK field shapes match L300" if not missing else f"missing: {missing}",
       sdk_version=sdkv.__version__, clean_rooms_jar_task_present=any(("clean_room" in f.name and "jar" in f.name) for f in dataclasses.fields(jobs.Task)),
       remote_detail_fields=sorted(f.name for f in dataclasses.fields(cr.CleanRoomRemoteDetail)),
       create_shapes_used=SHAPES)

# COMMAND ----------

# MAGIC %md ## Write findings to `docs/research` and clean up

# COMMAND ----------

import os
nb_path = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
repo_docs = "/Workspace" + nb_path.rsplit("/spikes/", 1)[0] + "/docs/research"
os.makedirs(repo_docs, exist_ok=True)
out = f"{repo_docs}/{dt.date.today().isoformat()}_sdk_spike_{RUN}.md"
lines = [f"# S2 SDK spike findings — {dt.date.today().isoformat()}", "",
         f"Matthew Giglia | Field Engineering · databricks-sdk {sdkv.__version__} · metastore region {MS_REGION} · run {RUN}", "",
         "| Probe | Status | Summary |", "|---|---|---|"]
lines += [f"| {k} | {v['status']} | {v['summary'].replace('|', '/')} |" for k, v in sorted(FINDINGS.items())]
lines += ["", "## Detail", "```json", json.dumps(FINDINGS, indent=2, default=str), "```", "",
          "## L300 updates to make", "- Q2 (probe b), Q4 (probe d), packaged mode (c), egress (e), JAR UDF + approval reset (f), sharing-id fixture (h)."]
open(out, "w").write("\n".join(lines))
print("findings ->", out)

if dbutils.widgets.get("cleanup") == "true":
    for n in CREATED:
        try:
            w.clean_rooms.delete(n); print("deleted", n)
        except Exception as e:
            print("could not delete", n, e)
