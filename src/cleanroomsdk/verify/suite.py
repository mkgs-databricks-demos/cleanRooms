"""Verify suite: applicability matrix, ``run_verify`` and ``verify_report.json`` (L200-E).

Applicability (decided before any test runs):

- V03, V07 need a real second party: ``not_applicable`` on single-party targets (``dev``: a
  same-metastore self-invite has one human identity) or when the room has no collaborator.
- V06 applies only to rooms with ``egress: restricted``.
- V04, V05 need a readable output catalog; they are runnable and end ``skipped (catalog quota)`` at run
  time when the room's output catalog is not ``CREATED`` (metastore catalog quota, D4).
- Everything else is runnable on every target.

The report goes to ``<ctx.run_dir>/verify_report.json`` (never overwritten). Exit 0 when every
applicable test passed or was skipped for a recorded reason, else 10.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping

from ..errors import CleanRoomSdkError, ExitCode
from ..manifest.model import ResolvedManifest
from .tests import (FAIL, NOT_APPLICABLE, PASS, SKIPPED, TEST_IDS, TITLES, NotebookEncoder, Reviewer,
                    SqlExecutor, VerifyEnv, VerifyResult, partner_room_reviewer, run_test, run_token,
                    workspace_notebook_encoder)

RUNNABLE = "runnable"
REPORT_NAME = "verify_report.json"
SINGLE_PARTY_TARGETS = frozenset({"dev"})
SECOND_PARTY_TESTS = ("V03", "V07")
OUTPUT_CATALOG_TESTS = ("V04", "V05")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_tests(tests: str | Iterable[str] | None) -> list[str]:
    """``"V01,v02"`` or ``["V01"]`` -> ordered, de-duplicated ids; ``None``/empty -> all. Unknown ids raise."""
    if tests is None:
        return list(TEST_IDS)
    items = tests.split(",") if isinstance(tests, str) else list(tests)
    wanted = {t.strip().upper() for t in items if t and t.strip()}
    unknown = sorted(wanted - set(TEST_IDS))
    if unknown:
        raise CleanRoomSdkError(f"unknown verify test id(s): {', '.join(unknown)}; expected {', '.join(TEST_IDS)}")
    return [t for t in TEST_IDS if t in wanted] or list(TEST_IDS)


def is_single_party(m: ResolvedManifest, target: str, same_metastore: bool | None = None) -> bool:
    if same_metastore is not None:
        return same_metastore
    return target in SINGLE_PARTY_TARGETS


def applicability(m: ResolvedManifest, target: str, *, same_metastore: bool | None = None) -> dict[str, dict]:
    """``{test_id: {"status": runnable|not_applicable, "reason": ...}}`` for every test."""
    single = is_single_party(m, target, same_metastore)
    out: dict[str, dict] = {}
    for t in TEST_IDS:
        status, reason = RUNNABLE, ""
        if t in SECOND_PARTY_TESTS and (single or not m.collaborators):
            status = NOT_APPLICABLE
            reason = (f"needs a real second party (target {target} is a same-metastore, single-identity room)"
                      if single else "the room has no invited collaborator")
        elif t == "V06" and m.egress != "restricted":
            status, reason = NOT_APPLICABLE, f"egress is {m.egress}, not restricted"
        elif t in OUTPUT_CATALOG_TESTS:
            reason = "needs a CREATED output catalog; skipped (catalog quota) otherwise"
        out[t] = {"status": status, "reason": reason}
    return out


@dataclass
class VerifyReport:
    room: str
    target: str
    run_id: str
    manifest_sha256: str
    started_at: str
    ended_at: str = ""
    results: list[VerifyResult] = field(default_factory=list)
    applicability: dict = field(default_factory=dict)
    path: str | None = None

    @property
    def counts(self) -> dict[str, int]:
        c = {s: 0 for s in (PASS, FAIL, NOT_APPLICABLE, SKIPPED)}
        for r in self.results:
            c[r.status] = c.get(r.status, 0) + 1
        return c

    @property
    def ok(self) -> bool:
        return all(r.status in (PASS, SKIPPED, NOT_APPLICABLE) for r in self.results)

    @property
    def exit_code(self) -> int:
        return int(ExitCode.OK if self.ok else ExitCode.VALIDATION)

    def as_dict(self) -> dict:
        return {"room": self.room, "target": self.target, "run_id": self.run_id,
                "manifest_sha256": self.manifest_sha256, "started_at": self.started_at, "ended_at": self.ended_at,
                "ok": self.ok, "exit_code": self.exit_code, "counts": self.counts,
                "applicability": self.applicability, "results": [r.as_dict() for r in self.results]}

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), indent=2, sort_keys=True, default=str) + "\n"


def default_reviewer(w: Any, m: ResolvedManifest, room: str, single_party: bool) -> Reviewer | None:
    """Single-party (same-metastore) rooms approve from the partner securable ``<room>_<alias>``;
    elsewhere the other party must be injected by the caller."""
    others = [c.alias for c in m.collaborators if c.alias != m.creator_alias]
    if single_party and others:
        return partner_room_reviewer(w, f"{room}_{others[0]}")
    return None


def run_verify(ctx: Any, manifest: ResolvedManifest, room: str | None = None, target: str | None = None,
               tests: str | Iterable[str] | None = None, *, sql: SqlExecutor | None = None,
               reviewer: Reviewer | None = None, collaborator_sql: SqlExecutor | None = None,
               run_notebook_fn: Callable[..., Any] | None = None, notebook_encoder: NotebookEncoder | None = None,
               store: Any = None, same_metastore: bool | None = None, poll_opts: Mapping[str, Any] | None = None,
               retry_opts: Mapping[str, Any] | None = None, wait_minutes: int = 30,
               egress_probe_host: str = "example.com", write_report: bool = True,
               now: Callable[[], str] = _utc_now) -> VerifyReport:
    """Run the selected tests (default: all) in id order and write ``verify_report.json``."""
    room = room or ctx.room
    target = target or ctx.target
    selected = parse_tests(tests)
    matrix = applicability(manifest, target, same_metastore=same_metastore)
    single = is_single_party(manifest, target, same_metastore)
    w = ctx.w
    if run_notebook_fn is None:
        from ..runs.notebook import run_notebook as run_notebook_fn  # noqa: PLC0415
    env = VerifyEnv(
        w=w, room=room, manifest=manifest, target=target, run_token=run_token(ctx.run_id),
        run_notebook=run_notebook_fn, notebook_encoder=notebook_encoder or workspace_notebook_encoder(w),
        reviewer=reviewer if reviewer is not None else default_reviewer(w, manifest, room, single),
        sql=sql, collaborator_sql=collaborator_sql, poll_opts=poll_opts, retry_opts=retry_opts,
        wait_minutes=wait_minutes, egress_probe_host=egress_probe_host)
    report = VerifyReport(room=room, target=target, run_id=ctx.run_id, manifest_sha256=manifest.sha256,
                          started_at=now(), applicability={t: matrix[t] for t in selected})
    for t in selected:
        if matrix[t]["status"] == NOT_APPLICABLE:
            report.results.append(VerifyResult(t, NOT_APPLICABLE, matrix[t]["reason"], {}, TITLES[t]))
            continue
        ctx.logger.info("verify %s: %s", t, TITLES[t])
        report.results.append(run_test(env, t))
    report.ended_at = now()
    if write_report:
        if store is None:
            from ..evidence.store import VolumeEvidenceStore  # noqa: PLC0415

            store = VolumeEvidenceStore(w)
        report.path = f"{ctx.run_dir}/{REPORT_NAME}"
        store.write_bytes(report.path, report.to_json().encode("utf-8"))
    return report
