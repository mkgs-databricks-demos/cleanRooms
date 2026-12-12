"""Evidence run coverage matches clean_room_events rows to task runs.

Regression for evidence pack crsdk_demo_20261213/20261212T124215Z-eecb11: every task run was flagged
"not in events.parquet" because clean_room_events keeps the run in a JSON string column
(run_notebook_started_metadata) and writes the id as ``TaskRunId-<n>``, while task runs use ``<n>``.
"""
from __future__ import annotations

import json

from cleanroomsdk.evidence.exporters import coverage, row_run_ids

EVENT = {"event_type": "RUN_NOTEBOOK_STARTED", "run_notebook_completed_metadata": None,
         "run_notebook_started_metadata": json.dumps({"notebook_name": "overlap",
                                                      "run_id": "TaskRunId-236885531169526"})}
TASK_RUN = {"notebook_name": "overlap",
            "collaborator_job_run_info": {"collaborator_alias": "creator",
                                          "collaborator_task_run_id": 236885531169526}}


def test_ids_inside_json_string_columns_are_found_and_normalized():
    assert row_run_ids([EVENT]) == {"236885531169526"}


def test_plain_ids_unchanged_and_bad_json_ignored():
    assert row_run_ids([{"run_id": 42}, {"meta": "{not json"}]) == {"42"}


def test_coverage_matches_event_to_task_run():
    out = coverage([TASK_RUN], {"events": [EVENT]})
    assert out["sources"]["events"] == {"checked": True, "only_in_task_runs": [], "only_in_source": []}
