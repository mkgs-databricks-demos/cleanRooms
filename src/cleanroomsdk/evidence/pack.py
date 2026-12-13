"""Evidence pack writer (L200-E).

``write_pack`` writes every L200-E artifact to ``/Volumes/<catalog>/cleanrooms/<room>/evidence/<run_id>/``
through an injected ``EvidenceStore``. A run folder is never reused: if it exists, ``EvidenceExistsError``
is raised before anything is written. ``summary.md`` is written last and lists every artifact with its
sha256 (or ``skipped: <reason>``), plus the run-coverage cross-check between ``task_runs.json`` and the
system-table extracts.

Inputs that this run did not produce are read from the run folders when present:
``runs/<run_id>/preflight_report.{json,md}`` and ``runs/<run_id>/verify_report.json``.

When the manifest declares ``data_residency`` (schema 1.3, R6), the pack also contains ``residency.json``
(after the ``ARTIFACT_NAMES`` artifacts, hashed like them): the declared block, the live room region, each
collaborator's region (from its global metastore id), the region catalogue version and the residency
preflight results when a preflight report exists. ``summary.md`` always has a data residency section.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Iterable, Mapping

from ..errors import CleanRoomSdkError, ExitCode
from . import exporters as ex
from .exporters import Artifact
from .status import board_from, board_to_json, board_to_markdown
from .store import EvidenceStore

_USE_DEFAULT = object()

RESIDENCY_ARTIFACT = "residency.json"
# Preflight checks that existed before the residency checks (Build 1). Used only when the preflight module
# does not publish RESIDENCY_CHECKS.
_BASE_PREFLIGHT_CODES = frozenset(f"P0{i}" for i in range(1, 10))


class EvidenceExistsError(CleanRoomSdkError):
    """The evidence folder for this run already exists (packs are immutable)."""
    exit_code = ExitCode.VALIDATION


@dataclass
class PackResult:
    path: str
    artifacts: list[Artifact]
    hashes: dict[str, str] = field(default_factory=dict)
    coverage: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"path": self.path, "coverage": self.coverage,
                "artifacts": [{"name": a.name, "status": a.status, "reason": a.reason,
                               "sha256": self.hashes.get(a.name)} for a in self.artifacts]}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _utc(now: datetime | None) -> str:
    t = now or datetime.now(timezone.utc)
    t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def collect_artifacts(ctx: Any, manifest: Any, room: str, run_id: str, *, store: EvidenceStore, w: Any = None,
                      plan: Any = None, approval: Mapping[str, Any] | None = None,
                      approval_reason: str | None = None, preflight: Iterable[Any] | None = None,
                      sql: ex.SqlExecutor | None = None, include_audit: bool | None = None,
                      parquet_encoder: Any = _USE_DEFAULT, retry_opts: Mapping[str, Any] | None = None,
                      ) -> tuple[list[Artifact], dict, list]:
    """(artifacts in ``ARTIFACT_NAMES`` order, coverage, status board). No writes."""
    w = w if w is not None else ctx.w
    preflight = list(preflight) if preflight is not None else None
    encoder = ex.default_parquet_encoder() if parquet_encoder is _USE_DEFAULT else parquet_encoder
    if include_audit is None:
        include_audit = bool((manifest.evidence or {}).get("include_audit_logs", True))
    runs_dir = ctx.runs_path(run_id)

    room_raw = ex.read_room(w, room, retry_opts)
    exists = room_raw is not None
    assets = ex.read_assets(w, room, retry_opts) if exists else None
    task_runs = ex.read_task_runs(w, room, retry_opts) if exists else None
    grants = ex.read_grants(w, room, retry_opts) if exists else None
    live_sha = None
    if exists:
        from ..room.snapshot import LiveSnapshot

        rules = [ex.as_dict(r) for r in w.clean_room_auto_approval_rules.list(room)]
        live_sha = LiveSnapshot.from_raw(room_raw, assets, rules, grants).sha256()

    central_id = ((room_raw or {}).get("remote_detailed_info") or {}).get("central_clean_room_id")
    events, events_reason = ex.read_system_table(
        "system.access.clean_room_events", ex.events_query(central_id) if central_id else None, sql)
    audit, audit_reason = ex.read_system_table(
        "system.access.audit", ex.audit_query(room), sql, enabled=include_audit,
        disabled_reason="disabled (include_audit_logs: false)")

    if approval is None and approval_reason is None and not manifest.approval.required:
        approval_reason = f"approval not required ({manifest.env} policy)"
    board = board_from(manifest, room_raw, assets or [])
    arts: list[Artifact] = [ex.export_manifest(manifest)]
    arts += ex.export_preflight(preflight, report_json=store.read_bytes(f"{runs_dir}/preflight_report.json"),
                                report_md=store.read_bytes(f"{runs_dir}/preflight_report.md"))
    arts += ex.export_plan(plan)
    arts += [
        ex.export_approval(approval, reason=approval_reason or "no approval record"),
        ex.export_room_snapshot(room_raw, live_sha),
        ex.export_assets(assets, exists),
        ex.export_revisions(w, room, assets, retry_opts),
        ex.export_task_runs(task_runs),
        ex.export_jar_udfs(manifest, assets, task_runs),
        ex.export_grants(grants),
        ex.export_parquet("events.parquet", events, events_reason, encoder),
        ex.export_parquet("audit.parquet", audit, audit_reason, encoder),
        ex.export_verify_report(store.read_bytes(f"{runs_dir}/verify_report.json")),
        ex.present("status_board.json", board_to_json(board).encode("utf-8")),
    ]
    by_name = {a.name: a for a in arts}
    missing = [n for n in ex.ARTIFACT_NAMES if n not in by_name]
    if missing:  # pragma: no cover - guards the ARTIFACT_NAMES contract
        raise AssertionError(f"exporters did not produce {missing}")
    cov = ex.coverage(task_runs, {"events.parquet": events, "audit.parquet": audit})
    extras: list[Artifact] = []
    pf_art = by_name["preflight_report.json"]
    residency = build_residency(manifest, room_raw, json.loads(pf_art.data) if pf_art.data else None)
    if residency is not None:
        extras.append(ex.present(RESIDENCY_ARTIFACT, ex.json_bytes(residency)))
    return [by_name[n] for n in ex.ARTIFACT_NAMES] + extras, cov, board


# --------------------------------------------------------------------------- residency (R6)
def _is_residency_code(code: str) -> bool:
    from ..manifest import preflight as pf

    published = getattr(pf, "RESIDENCY_CHECKS", None)
    if published:
        return code in set(published)
    return bool(re.fullmatch(r"P\d+", code)) and code not in _BASE_PREFLIGHT_CODES


def _residency_preflight(report: Mapping[str, Any] | None) -> dict:
    if report is None:
        return {"source": None, "reason": "preflight was not run for this run", "checks": [], "findings": []}
    checks = [dict(c) for c in report.get("checks") or [] if _is_residency_code(str(c.get("code", "")))]
    findings = [dict(f) for f in report.get("findings") or [] if _is_residency_code(str(f.get("code", "")))]
    reason = "" if checks or findings else "the preflight report has no residency checks"
    return {"source": "preflight_report.json", "reason": reason, "checks": checks, "findings": findings}


def _split_metastore_id(gm: str | None) -> tuple[str | None, str | None]:
    parts = (gm or "").split(":")
    return (parts[0].lower() or None, parts[1] or None) if len(parts) >= 3 else (None, None)


def _zone_text(zone: Any) -> str:
    return ", ".join(zone) if isinstance(zone, (list, tuple)) else str(zone)


def build_residency(manifest: Any, room_raw: Mapping[str, Any] | None, preflight_report: Mapping[str, Any] | None,
                    catalogue: Any = None) -> dict | None:
    """The ``residency.json`` document, or None when the manifest declares no ``data_residency``.

    Regions come from the live room when it exists (``remote_detailed_info``), else from the manifest.
    ``flags`` lists every residency problem found in the evidence (also shown in ``summary.md``)."""
    dr = getattr(manifest, "data_residency", None)
    if dr is None:
        return None
    if catalogue is None:
        from ..manifest.regions import load_region_catalogue

        catalogue = load_region_catalogue()
    info = (room_raw or {}).get("remote_detailed_info") or {}
    flags: list[str] = []

    live_cloud, live_region = info.get("cloud_vendor"), info.get("region")
    if live_cloud and live_region:
        cloud, region, source = str(live_cloud).lower(), str(live_region), "live"
    else:
        cloud, region, source = str(manifest.cloud).lower(), str(manifest.region), "manifest"
    room = {"cloud": cloud, "region": region, "source": source,
            "manifest_cloud": manifest.cloud, "manifest_region": manifest.region,
            "zone": catalogue.zone_of(cloud, region), "central": catalogue.is_central(cloud, region),
            "allowed": catalogue.allows(dr.zone, cloud, region)}
    if source == "live" and (cloud, region) != (str(manifest.cloud).lower(), str(manifest.region)):
        flags.append(f"live room region {cloud}/{region} differs from the manifest {manifest.cloud}/{manifest.region}")
    if not room["central"]:
        flags.append(f"room region {cloud}/{region} is not a central region in catalogue {catalogue.version}")
    if not room["allowed"]:
        flags.append(f"room region {cloud}/{region} is not allowed by data_residency zone {_zone_text(dr.zone)}")

    if info.get("collaborators"):
        parties = [(c.get("collaborator_alias"), *_split_metastore_id(c.get("global_metastore_id")), "live")
                   for c in info["collaborators"]]
    else:
        parties = [(manifest.creator_alias, str(manifest.cloud).lower(), str(manifest.region), "manifest")]
        parties += [(c.alias, *_split_metastore_id(c.global_metastore_id), "manifest") for c in manifest.collaborators]
    collaborators = []
    for alias, c_cloud, c_region, c_source in parties:
        zone = catalogue.zone_of(c_cloud, c_region) if c_cloud and c_region else None
        declared = dr.contributor_zone(alias) if alias else None
        matches = None if zone is None or declared is None else zone == declared
        collaborators.append({"alias": alias, "cloud": c_cloud, "region": c_region, "source": c_source,
                              "zone": zone, "declared_zone": declared, "zone_matches_declared": matches})
        if zone is None:
            flags.append(f"collaborator {alias} region {c_cloud}/{c_region} is not in catalogue {catalogue.version}")
        elif matches is False:
            flags.append(f"collaborator {alias} region {c_cloud}/{c_region} is in zone {zone}, "
                         f"data_residency.contributors declares {declared}")

    pf = _residency_preflight(preflight_report)
    for f in pf["findings"]:
        if f.get("severity") == "error":
            flags.append(f"preflight {f.get('code')} error: {f.get('message')}")
    return {"declared": dr.to_dict(), "catalogue": {"version": catalogue.version, "verified_on": catalogue.verified_on},
            "room": room, "collaborators": collaborators, "preflight": pf, "flags": flags}


def _yn(v: Any) -> str:
    return "yes" if v else "no"


def _residency_lines(res: Mapping[str, Any] | None) -> list[str]:
    lines = ["## Data residency", ""]
    if not res:
        return lines + ["* Not declared: the manifest has no `data_residency` block (schema 1.3).", ""]
    d, cat, r = res["declared"], res["catalogue"], res["room"]
    lines += [f"* Declared: zone `{_zone_text(d.get('zone'))}`, regime `{d.get('regime') or '-'}`, GPU cross-geo "
              f"{'allowed' if d.get('allow_gpu_cross_geo') else 'not allowed'}",
              f"* Region catalogue: `{cat.get('version')}` (verified {cat.get('verified_on') or '-'})",
              f"* Room: `{r['cloud']}/{r['region']}` ({r['source']}), zone `{r.get('zone') or 'unknown'}`, "
              f"central {_yn(r.get('central'))}, allowed by zone {_yn(r.get('allowed'))}"]
    for c in res.get("collaborators") or []:
        lines.append(f"* Collaborator `{c['alias']}`: `{c['cloud']}/{c['region']}` ({c['source']}), "
                     f"zone `{c.get('zone') or 'unknown'}`, declared `{c.get('declared_zone') or '-'}`")
    pf = res.get("preflight") or {}
    if pf.get("checks"):
        lines.append("* Residency preflight: " + ", ".join(f"{c.get('code')} {c.get('result')}" for c in pf["checks"]))
    else:
        lines.append(f"* Residency preflight: {pf.get('reason') or 'no residency checks'}")
    lines += [f"* FLAG {f}" for f in res.get("flags") or []]
    return lines + [""]


def render_summary(*, room: str, run_id: str, target: str, created_at: str, manifest_sha256: str,
                   artifacts: list[Artifact], hashes: Mapping[str, str], coverage: dict, board: list,
                   live_snapshot_sha256: str | None = None, residency: Mapping[str, Any] | None = None) -> str:
    lines = [f"# Evidence pack: {room} / {run_id}", "",
             f"* Room: `{room}`", f"* Run id: `{run_id}`", f"* Target: `{target}`", f"* Created: {created_at}",
             f"* Manifest sha256: `{manifest_sha256}`",
             f"* Live snapshot sha256: `{live_snapshot_sha256 or '-'}`", "",
             "## Artifacts", "",
             "| Artifact | Status | sha256 | Bytes |", "| --- | --- | --- | --- |"]
    for a in artifacts:
        if a.status == ex.PRESENT:
            lines.append(f"| `{a.name}` | present | `{hashes[a.name]}` | {len(a.data or b'')} |")
        else:
            lines.append(f"| `{a.name}` | skipped: {a.reason.replace('|', '/')} | - | - |")
    lines += ["", "`summary.md` (this file) is not hashed in itself.", "",
              "## Run coverage: task_runs.json vs system tables", "",
              f"* Task run ids: {', '.join(coverage.get('task_run_ids') or []) or 'none'}"]
    if coverage.get("unmatchable_task_runs"):
        lines.append(f"* FLAG task runs without a run id: {', '.join(coverage['unmatchable_task_runs'])}")
    for src, c in (coverage.get("sources") or {}).items():
        if not c.get("checked"):
            lines.append(f"* `{src}`: not checked (artifact skipped)")
            continue
        only_tr, only_src = c.get("only_in_task_runs") or [], c.get("only_in_source") or []
        if not only_tr and not only_src:
            lines.append(f"* `{src}`: consistent with task_runs.json")
        if only_tr:
            lines.append(f"* FLAG in task_runs.json but not in `{src}`: {', '.join(only_tr)}")
        if only_src:
            lines.append(f"* FLAG in `{src}` but not in task_runs.json: {', '.join(only_src)}")
    lines += ["", *_residency_lines(residency)]
    lines += ["## Collaborator status", "", board_to_markdown(board).rstrip("\n"), ""]
    return "\n".join(lines)


def write_pack(ctx: Any, manifest: Any, room: str, run_id: str | None = None, *, store: EvidenceStore,
               now: datetime | None = None, **kwargs: Any) -> PackResult:
    """Write the pack and return its path and artifact hashes. Raises ``EvidenceExistsError`` if the run's
    evidence folder already exists. ``kwargs`` go to ``collect_artifacts``."""
    run_id = run_id or ctx.run_id
    path = ctx.evidence_path(run_id)
    if store.dir_exists(path):
        raise EvidenceExistsError(f"evidence for run {run_id} already exists at {path}; packs are never overwritten")
    artifacts, cov, board = collect_artifacts(ctx, manifest, room, run_id, store=store, **kwargs)
    hashes = {a.name: _sha(a.data) for a in artifacts if a.status == ex.PRESENT and a.data is not None}
    live_sha = None
    snap = next((a for a in artifacts if a.name == "room_snapshot.json" and a.data), None)
    if snap is not None:
        live_sha = json.loads(snap.data).get("live_snapshot_sha256")
    res_art = next((a for a in artifacts if a.name == RESIDENCY_ARTIFACT and a.data), None)
    residency = json.loads(res_art.data) if res_art is not None else None
    summary = render_summary(room=room, run_id=run_id, target=ctx.target, created_at=_utc(now),
                             manifest_sha256=manifest.sha256, artifacts=artifacts, hashes=hashes, coverage=cov,
                             board=board, live_snapshot_sha256=live_sha, residency=residency)
    for a in artifacts:
        if a.status == ex.PRESENT and a.data is not None:
            store.write_bytes(str(PurePosixPath(path) / a.name), a.data)
    store.write_bytes(str(PurePosixPath(path) / "summary.md"), summary.encode("utf-8"))
    return PackResult(path=path, artifacts=artifacts, hashes=hashes, coverage=cov)
