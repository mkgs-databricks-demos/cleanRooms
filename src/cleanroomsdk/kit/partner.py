"""Collaborator (partner-side) commands of the kit (L200-D, L300 §2.2-§2.3, D2/D3/D4).

The partner runs the same wheel against **its own side** of the room. On a same-metastore self-invite
(dev workspace, spike runs 3-5) that side is the securable ``<room>_<alias>``; ``partner_room_name`` resolves it.

- ``collaborator_preflight``: room visible, ``ACTIVE``, not ``CSP_MISMATCH``, our alias matches, the caller
  can manage the room (owner or MANAGE), and every contributed asset is well formed and readable.
- ``collaborator_plan`` / ``collaborator_apply``: grants (BROWSE / MODIFY CLEAN ROOM / EXECUTE CLEAN ROOM
  TASK) to the partner's principals, the partner's output catalog (quota error -> ``skipped_quota``) and the
  partner's assets. The plan reuses ``room.diff`` (``diff_assets``, ``diff_output_catalog``,
  ``diff_grants``) and ``room.plan``; apply reuses ``room.apply.apply_plan`` unchanged. The room itself
  (fixed settings, owner, comment) belongs to the creator and is never diffed or changed here.
- ``collaborator_review``: list pending notebook / JAR versions and record approve or reject with
  ``create_clean_room_asset_review``. The author's own review never approves (L300 §2.3), so assets this
  side added are not reviewable here. The etag is re-read after the review.

No LLM or agent calls; every SDK call goes through an injected ``WorkspaceClient``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from cleanroomsdk import builders
from cleanroomsdk.approval.provider import GateResult
from cleanroomsdk.errors import CleanRoomSdkError, ExitCode, ManifestError
from cleanroomsdk.manifest.model import CollaboratorManifest, ResolvedManifest, resolve_policy
from cleanroomsdk.room.diff import diff_assets, diff_grants, diff_output_catalog
from cleanroomsdk.room.plan import Plan, compute_plan_sha256, make_plan_id, order_actions, utc_now_iso
from cleanroomsdk.room.snapshot import LiveSnapshot
from cleanroomsdk.util.retry import retry

REVIEWABLE_TYPES = ("NOTEBOOK_FILE", "JAR_ANALYSIS")
DECISIONS = {"approve": "APPROVED", "approved": "APPROVED", "reject": "REJECTED", "rejected": "REJECTED"}


class CollaboratorError(CleanRoomSdkError):
    """The partner side is not ready (room not visible, CSP_MISMATCH, bad review request)."""
    exit_code = ExitCode.VALIDATION


def _as_dict(obj: Any) -> dict:
    if obj is None:
        return {}
    if isinstance(obj, Mapping):
        return dict(obj)
    return obj.as_dict() if hasattr(obj, "as_dict") else dict(obj)


def _value(v: Any) -> Any:
    return getattr(v, "value", v)


def partner_room_name(room_name: str, alias: str, same_metastore: bool = False) -> str:
    """The partner-side securable: ``<room>_<alias>`` on a same-metastore self-invite, else ``room_name``."""
    suffix = f"_{alias}"
    if same_metastore and not room_name.endswith(suffix):
        return room_name + suffix
    return room_name


def partner_manifest(cm: CollaboratorManifest, room: str, live_room: Mapping[str, Any] | None,
                     env: str = "dev") -> ResolvedManifest:
    """Adapt the collaborator subset to a ``ResolvedManifest`` so the creator-side builders and diff run on
    the partner-side room unchanged: the partner alias plays ``creator_alias`` (in-room names are
    ``<alias>.<schema>.<object>``), the live owner is the owner (never granted or revoked), and the fixed
    settings are copied from the live room (they are not compared on this side)."""
    lr = dict(live_room or {})
    rdi = dict(lr.get("remote_detailed_info") or {})
    egress = _as_dict(_as_dict(rdi.get("egress_network_policy")).get("internet_access"))
    mode = str(_value(egress.get("restriction_mode")) or "")
    return ResolvedManifest(
        source=cm.source, sha256=cm.sha256, env=env, schema_version=cm.schema_version, regulated=False,
        name=room, type="packaged" if rdi.get("package_provider_collaborator_alias") else "approval",
        package_provider=rdi.get("package_provider_collaborator_alias"), cloud=str(rdi.get("cloud_vendor") or ""),
        region=str(rdi.get("region") or ""), egress="unrestricted" if mode == "FULL_ACCESS" else "restricted",
        egress_allowlist=(), shared_output=bool(lr.get("enable_shared_output", False)),
        owners=(str(lr.get("owner") or ""),), approvers=(), comment=None, expected_compliance_standards=(),
        creator_alias=cm.alias, collaborators=(), assets=cm.assets, grants=cm.grants, auto_approval_rules=(),
        output_catalog=cm.output_catalog, jobs=(), approval=resolve_policy({}, env), evidence={})


# ------------------------------------------------------------------------------------------- preflight

@dataclass
class Check:
    id: str
    ok: bool
    detail: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "ok": self.ok, "detail": self.detail}


@dataclass
class CollaboratorPreflight:
    room: str
    alias: str
    checks: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)

    @property
    def exit_code(self) -> int:
        return int(ExitCode.OK if self.ok else ExitCode.VALIDATION)

    def to_dict(self) -> dict:
        return {"room": self.room, "alias": self.alias, "ok": self.ok, "checks": [c.to_dict() for c in self.checks]}


def _get_room(w: Any, room: str, retry_opts: Mapping[str, Any] | None) -> dict | None:
    from databricks.sdk.errors import NotFound

    try:
        return _as_dict(retry(lambda: w.clean_rooms.get(room), **dict(retry_opts or {})))
    except NotFound:
        return None


def _current_user(w: Any) -> str | None:
    try:
        me = w.current_user.me()
    except Exception:  # noqa: BLE001 - reported as an unknown caller, not a crash
        return None
    return getattr(me, "user_name", None) or getattr(me, "application_id", None)


def _asset_readable(w: Any, m: ResolvedManifest, a: Any) -> str | None:
    """None when the asset's source is readable, else the problem."""
    try:
        if a.type in ("table", "view", "metric_view", "foreign_table"):
            w.tables.get(a.local_name)
        elif a.type == "volume":
            w.volumes.read(a.local_name)
        elif a.type == "notebook":
            from cleanroomsdk.util.workspace_paths import resolve_notebook

            resolve_notebook(w, builders.notebook_source_path(m, a.path or ""))  # x.ipynb FILE or x NOTEBOOK
        elif a.type == "jar_analysis":
            w.files.get_metadata(a.volume_path)
    except Exception as exc:  # noqa: BLE001 - every failure is a finding
        return f"{type(exc).__name__}: {exc}"
    return None


def collaborator_preflight(w: Any, cm: CollaboratorManifest, room: str, *, env: str = "dev",
                           check_sources: bool = True,
                           retry_opts: Mapping[str, Any] | None = None) -> CollaboratorPreflight:
    """K01-K06 on the partner-side room. Never raises for a failed check; see ``.ok`` / ``.exit_code``."""
    res = CollaboratorPreflight(room=room, alias=cm.alias)
    live = _get_room(w, room, retry_opts)
    res.checks.append(Check("K01_room_visible", live is not None,
                            "" if live is not None else f"clean room {room!r} is not visible in this metastore "
                            "(there is nothing to accept: check that the creator created it with this metastore's "
                            "sharing identifier; on a same-metastore self-invite use --same-metastore)"))
    if live is None:
        return res
    status = str(_value(live.get("status")) or "")
    res.checks.append(Check("K02_room_active", status == "ACTIVE", f"status {status or 'unknown'}"))
    restricted = str(_value(live.get("access_restricted")) or "NO_RESTRICTION")
    res.checks.append(Check("K03_not_csp_mismatch", restricted != "CSP_MISMATCH",
                            "compliance security profile differs from the room's standards"
                            if restricted == "CSP_MISMATCH" else restricted))
    local_alias = live.get("local_collaborator_alias")
    res.checks.append(Check("K04_alias_matches", not local_alias or local_alias == cm.alias,
                            f"room reports local alias {local_alias!r}, manifest alias {cm.alias!r}"))
    me = _current_user(w)
    owner = str(live.get("owner") or "")
    can_manage = bool(me) and me == owner
    if me and not can_manage:
        from cleanroomsdk import governance

        try:
            can_manage = "MANAGE" in governance.read_grants(w, room, retry_opts=retry_opts).get(me, set())
        except Exception:  # noqa: BLE001 - treated as not held
            can_manage = False
    res.checks.append(Check("K05_can_manage_room", can_manage,
                            f"caller {me or 'unknown'}; owner {owner or 'unknown'} (needs ownership or MANAGE to "
                            "grant and add assets)"))
    m = partner_manifest(cm, room, live, env)
    problems: list[str] = []
    for a in cm.assets:
        try:
            builders.build_asset(m, a, (lambda _p: "") if a.type == "notebook" else None)
        except ManifestError as e:
            problems.append(f"{a.key if hasattr(a, 'key') else a.type}: {e}")
            continue
        if check_sources:
            why = _asset_readable(w, m, a)
            if why:
                problems.append(f"{a.local_name or a.path or a.name}: not readable ({why})")
    res.checks.append(Check("K06_assets_valid", not problems, "; ".join(problems) or f"{len(cm.assets)} asset(s)"))
    return res


# ------------------------------------------------------------------------------------------ plan / apply

def collaborator_plan(w: Any, cm: CollaboratorManifest, room: str, author: str, *, env: str = "dev",
                      allow_destructive: bool = False, snapshot: LiveSnapshot | None = None,
                      notebook_exporter: Callable[[str], str] | None = None, created_at: str | None = None,
                      retry_opts: Mapping[str, Any] | None = None) -> Plan:
    """Ordered, hashed plan for the partner side: assets (phase 2), output catalog (3), grants (5)."""
    snap = snapshot if snapshot is not None else LiveSnapshot.read(w, room, retry_opts=retry_opts)
    if snap.room is None:
        raise CollaboratorError(f"clean room {room!r} is not visible in this metastore; run collaborator preflight")
    if str(_value(snap.room.get("access_restricted")) or "") == "CSP_MISMATCH":
        raise CollaboratorError(f"clean room {room!r} is CSP_MISMATCH; align the compliance security profile")
    m = partner_manifest(cm, room, snap.room, env)
    actions = diff_assets(m, list(snap.assets), notebook_exporter)
    oc_actions, warnings = diff_output_catalog(m, snap.output_catalog)
    actions += oc_actions + diff_grants(m, list(snap.grants))
    ordered = order_actions(actions)
    live_sha = snap.sha256()
    plan_sha = compute_plan_sha256(cm.sha256, live_sha, ordered, allow_destructive)
    created = created_at or utc_now_iso()
    return Plan(room=room, target=env, author=author, manifest_sha256=cm.sha256, live_snapshot_sha256=live_sha,
                room_exists=True, allow_destructive=bool(allow_destructive),
                fixed_settings={"alias": cm.alias, "side": "collaborator"}, fixed_drift=(),
                actions=tuple(ordered), warnings=tuple(warnings), plan_sha256=plan_sha, created_at=created,
                plan_id=make_plan_id(created, plan_sha))


def collaborator_gate(plan: Plan) -> GateResult:
    """The partner side has no creator approval policy: the partner's own run is its consent (L200-D).
    Destructive actions still need ``allow_destructive`` on the plan."""
    return GateResult(approval="not_required", plan_id=plan.plan_id, plan_sha256=plan.plan_sha256,
                      source="collaborator", allow_destructive=plan.allow_destructive)


def collaborator_apply(ctx: Any, cm: CollaboratorManifest, room: str, *, w: Any = None, plan: Plan | None = None,
                       author: str | None = None, allow_destructive: bool = False,
                       notebook_exporter: Callable[[str], str] | None = None, store: Any = None,
                       snapshot_reader: Callable[[Any, str], LiveSnapshot] | None = None,
                       retry_opts: Mapping[str, Any] | None = None, poll_opts: Mapping[str, Any] | None = None):
    """Plan (unless given) and apply through ``room.apply.apply_plan``. Returns its ``ApplyResult``
    (``output_catalog_status`` is ``skipped_quota`` on the D4 catalog quota) or raises its typed errors."""
    from cleanroomsdk.room.apply import apply_plan

    w = w if w is not None else ctx.w
    env = getattr(ctx, "target", "dev")
    reader = snapshot_reader or (lambda client, r: LiveSnapshot.read(client, r, retry_opts=retry_opts))
    if plan is None:
        plan = collaborator_plan(w, cm, room, author or _current_user(w) or "collaborator", env=env,
                                 allow_destructive=allow_destructive, snapshot=reader(w, room),
                                 notebook_exporter=notebook_exporter, retry_opts=retry_opts)
    live_room = (reader(w, room).room or {}) if any(a.op in ("add", "update") for a in plan.actions) else {}
    m = partner_manifest(cm, room, live_room, env)
    return apply_plan(ctx, plan, collaborator_gate(plan), w, manifest=m, notebook_exporter=notebook_exporter,
                      store=store, snapshot_reader=reader, retry_opts=retry_opts, poll_opts=poll_opts)


# ----------------------------------------------------------------------------------------------- reviews

def _version(asset: Mapping[str, Any]) -> tuple[str, dict]:
    t = str(_value(asset.get("asset_type")) or "")
    body = _as_dict(asset.get("notebook") if t == "NOTEBOOK_FILE" else asset.get("jar_analysis"))
    return t, body


def list_pending_reviews(w: Any, room: str, *, alias: str | None = None,
                         retry_opts: Mapping[str, Any] | None = None) -> list[dict]:
    """Notebook / JAR versions in ``PENDING`` review that another collaborator added (``alias`` = ours)."""
    out = []
    for raw in retry(lambda: list(w.clean_room_assets.list(room)), **dict(retry_opts or {})):
        a = _as_dict(raw)
        t, body = _version(a)
        if t not in REVIEWABLE_TYPES:
            continue
        if alias and a.get("owner_collaborator_alias") == alias:
            continue  # our own review never approves
        state = str(_value(body.get("review_state")) or "PENDING")
        if state == "PENDING":
            out.append({"name": a.get("name"), "asset_type": t, "etag": body.get("etag"), "review_state": state,
                        "owner_collaborator_alias": a.get("owner_collaborator_alias")})
    return sorted(out, key=lambda d: (d["asset_type"], str(d["name"])))


@dataclass
class ReviewResult:
    room: str
    asset: str
    asset_type: str
    decision: str
    etag_reviewed: str | None
    review_state: str | None
    etag_after: str | None

    def to_dict(self) -> dict:
        return dict(self.__dict__)


def collaborator_review(w: Any, room: str, asset: str, decision: str, comment: str | None = None, *,
                        alias: str | None = None, etag: str | None = None,
                        retry_opts: Mapping[str, Any] | None = None) -> ReviewResult:
    """Approve or reject the current (or the given ``etag``) version of notebook / JAR ``asset``."""
    from databricks.sdk.service.cleanrooms import (CleanRoomAssetAssetType, JarAnalysisVersionReview,
                                                   NotebookVersionReview)
    from databricks.sdk.service.cleanrooms import CleanRoomNotebookReviewNotebookReviewState as NbState
    from databricks.sdk.service.cleanrooms import CleanRoomJarAnalysisReviewJarAnalysisReviewState as JarState

    state = DECISIONS.get(decision.strip().lower())
    if state is None:
        raise CollaboratorError(f"review decision must be approve or reject, got {decision!r}")
    if state == "REJECTED" and not (comment or "").strip():
        raise CollaboratorError("a rejection needs a --comment explaining why")
    opts = dict(retry_opts or {})
    live = None
    for t in REVIEWABLE_TYPES:
        from databricks.sdk.errors import NotFound

        try:
            live = _as_dict(retry(lambda: w.clean_room_assets.get(room, CleanRoomAssetAssetType(t), asset), **opts))
            break
        except NotFound:
            continue
    if not live:
        raise CollaboratorError(f"no notebook or JAR analysis {asset!r} in clean room {room!r}")
    if alias and live.get("owner_collaborator_alias") == alias:
        raise CollaboratorError(f"{asset!r} was added by {alias!r}; the author's own review does not approve, the "
                                "other collaborator must review it")
    t, body = _version(live)
    use_etag = etag or body.get("etag")
    if not use_etag:
        raise CollaboratorError(f"{asset!r} reports no etag to review")
    atype = CleanRoomAssetAssetType(t)
    if t == "NOTEBOOK_FILE":
        kw = {"notebook_review": NotebookVersionReview(etag=use_etag, review_state=NbState(state), comment=comment)}
    else:
        kw = {"jar_analysis_review": JarAnalysisVersionReview(etag=use_etag, review_state=JarState(state),
                                                              comment=comment)}
    from databricks.sdk.errors import BadRequest

    try:
        resp = _as_dict(retry(lambda: w.clean_room_assets.create_clean_room_asset_review(room, atype, asset, **kw),
                              **opts))
    except BadRequest as e:
        # Already in the requested state for this collaborator (e.g. an auto-approval rule approved it):
        # the review has converged. Any other bad request is raised.
        if "matches the current review" not in str(e):
            raise
        resp = {}
    after = _as_dict(retry(lambda: w.clean_room_assets.get(room, atype, asset), **opts))
    _, after_body = _version(after)
    new_state = resp.get("notebook_review_state") or resp.get("jar_analysis_review_state") or after_body.get("review_state")
    return ReviewResult(room=room, asset=asset, asset_type=t, decision=state, etag_reviewed=use_etag,
                        review_state=str(_value(new_state)) if new_state else None, etag_after=after_body.get("etag"))
