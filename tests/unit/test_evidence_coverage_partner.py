"""Evidence coverage: partner-run task runs (no ids on the creator side) and the audit join.

Recorded rows, trimmed, from evidence pack crsdk_demo_20261213/20261212T125714Z-c3a684 (wave 2-0):
* creator-side ``task_runs`` for partner_a's runs carry only ``collaborator_alias``; clean_room_events
  records the same runs with ``TaskRunId-<n>`` and the notebook etag (RUN_NOTEBOOK_STARTED only);
* the 142 ``system.access.audit`` rows (service clean-room) are API calls with no run id at all.
"""
from __future__ import annotations

import json

from cleanroomsdk.evidence.exporters import NO_RUN_ID_SOURCES, coverage, match_runs_without_ids, run_events

OVERLAP_ETAG = "1d4d41e1505aa0bba1a2e228e0c20d17e418a3a046f6da636da087a642a0c219"
READ_FILES_ETAG = "66dbeacf5aab93583f9a3b5b6a45d1e25c83f2b8b6cd93dab42d5b80c78cbefc"

CREATOR_RUN = {"name": "", "start_time": 1797078471765, "analysis_details": {},
               "collaborator_job_run_info": {"collaborator_alias": "creator", "collaborator_job_id": 970496127461136,
                                             "collaborator_task_run_id": 236885531169526}}
PARTNER_OVERLAP = {"name": "overlap", "start_time": 1797078822794,
                   "analysis_details": {"etag": OVERLAP_ETAG, "updated_at": 1797035075237},
                   "collaborator_job_run_info": {"collaborator_alias": "partner_a"}}
PARTNER_READ_FILES = {"name": "read_files", "start_time": 1797079045862,
                      "analysis_details": {"etag": READ_FILES_ETAG, "updated_at": 1797035084232},
                      "collaborator_job_run_info": {"collaborator_alias": "partner_a"}}


def _event(event_type: str, alias: str, when: str, **meta) -> dict:
    col = "run_notebook_started_metadata" if event_type == "RUN_NOTEBOOK_STARTED" else "run_notebook_completed_metadata"
    row = {"event_type": event_type, "initiator_collaborator_alias": alias, "event_time": when,
           "clean_room_name": "crsdk_demo_20261213", "run_notebook_started_metadata": None,
           "run_notebook_completed_metadata": None}
    row[col] = json.dumps(meta)
    return row


EVENTS = [
    _event("RUN_NOTEBOOK_STARTED", "creator", "2026-12-12T12:27:51.795Z",
           notebook_name="crsdk_verify_20261212t122157z_0f8ba3_v06", run_id="TaskRunId-236885531169526",
           notebook_etag="ef3a4ab488fe"),
    _event("RUN_NOTEBOOK_STARTED", "partner_a", "2026-12-12T12:33:42.825Z", notebook_name="overlap",
           run_id="TaskRunId-616704287754113", notebook_etag=OVERLAP_ETAG),
    _event("RUN_NOTEBOOK_COMPLETED", "partner_a", "2026-12-12T12:36:10.974Z", notebook_name="overlap",
           run_id="TaskRunId-616704287754113", state="SUCCESS"),
    _event("RUN_NOTEBOOK_STARTED", "partner_a", "2026-12-12T12:37:25.898Z", notebook_name="read_files",
           run_id="TaskRunId-920809754484427", notebook_etag=READ_FILES_ETAG),
    {"event_type": "CLEAN_ROOM_ASSETS_UPDATED", "initiator_collaborator_alias": "creator",
     "event_time": "2026-12-12T12:33:00.539Z",
     "clean_room_assets_updated_metadata": json.dumps({"added_assets": [{"name": "x", "notebook_metadata": {"etag": "e"}}]})},
]

AUDIT = [
    {"service_name": "clean-room", "action_name": "getCleanRoom",
     "request_params": json.dumps({"clean_room_name": "crsdk_demo_20261213", "workspace_id": "7474657291520070"})},
    {"service_name": "clean-room", "action_name": "listCleanRoomNotebookTaskRuns",
     "request_params": json.dumps({"clean_room_name": "crsdk_demo_20261213", "notebook_name": "overlap"})},
]


def test_run_events_parse_started_and_completed():
    evs = run_events(EVENTS)
    assert [e["run_id"] for e in evs] == ["236885531169526", "616704287754113", "616704287754113", "920809754484427"]
    assert evs[1]["etag"] == OVERLAP_ETAG and evs[2]["etag"] is None and evs[1]["alias"] == "partner_a"
    assert evs[1]["time_ms"] == 1797078822825


def test_partner_runs_matched_by_notebook_name_and_etag():
    runs = [CREATOR_RUN, PARTNER_OVERLAP, PARTNER_READ_FILES]
    cov = coverage(runs, {"events.parquet": EVENTS})
    assert cov["unmatchable_task_runs"] == []
    assert cov["matched_task_runs"] == [
        {"notebook": "overlap", "run_id": "616704287754113", "matched_by": "notebook_name+etag"},
        {"notebook": "read_files", "run_id": "920809754484427", "matched_by": "notebook_name+etag"},
    ]
    assert cov["sources"]["events.parquet"] == {"checked": True, "only_in_task_runs": [], "only_in_source": []}


def test_wrong_etag_or_alias_does_not_match():
    stale = dict(PARTNER_OVERLAP, analysis_details={"etag": "0" * 64})
    other = dict(PARTNER_OVERLAP, collaborator_job_run_info={"collaborator_alias": "partner_b"})
    for run in (stale, other):
        cov = coverage([run], {"events.parquet": EVENTS})
        assert cov["unmatchable_task_runs"] == ["overlap"] and "matched_task_runs" not in cov
        assert "616704287754113" in cov["sources"]["events.parquet"]["only_in_source"]


def test_each_event_used_once_closest_in_time():
    second = dict(PARTNER_OVERLAP, start_time=1797079500000)
    later = _event("RUN_NOTEBOOK_STARTED", "partner_a", "2026-12-12T12:45:00.100Z", notebook_name="overlap",
                   run_id="TaskRunId-777", notebook_etag=OVERLAP_ETAG)
    got = match_runs_without_ids([second, PARTNER_OVERLAP], EVENTS + [later], set())
    assert {m["index"]: m["run_id"] for m in got} == {0: "777", 1: "616704287754113"}


def test_event_id_already_known_from_task_runs_is_not_reused():
    got = match_runs_without_ids([PARTNER_OVERLAP], EVENTS, {"616704287754113"})
    assert got == []


def test_audit_without_run_ids_is_reported_not_joinable():
    cov = coverage([CREATOR_RUN, PARTNER_OVERLAP], {"events.parquet": EVENTS, "audit.parquet": AUDIT})
    assert cov["sources"]["audit.parquet"] == {"checked": False, "rows": 2,
                                               "reason": NO_RUN_ID_SOURCES["audit.parquet"]}


def test_audit_rows_with_run_ids_are_still_compared():
    cov = coverage([CREATOR_RUN], {"audit.parquet": [{"request_params": {"run_id": "999"}}]})
    assert cov["sources"]["audit.parquet"] == {"checked": True, "only_in_task_runs": ["236885531169526"],
                                               "only_in_source": ["999"]}


def test_events_without_run_ids_still_flag_every_task_run():
    cov = coverage([CREATOR_RUN], {"events.parquet": [EVENTS[-1]]})
    assert cov["sources"]["events.parquet"]["only_in_task_runs"] == ["236885531169526"]
