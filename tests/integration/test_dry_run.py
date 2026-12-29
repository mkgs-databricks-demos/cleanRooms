"""Offline smoke tests for tests/integration/run_dev_cycle.py (no `integration` marker: no API calls)."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).with_name("run_dev_cycle.py")
_spec = importlib.util.spec_from_file_location("run_dev_cycle", _PATH)
cycle = importlib.util.module_from_spec(_spec)
sys.modules["run_dev_cycle"] = cycle  # dataclasses resolve the defining module through sys.modules
_spec.loader.exec_module(cycle)

EXPECTED = ["sweep", "create", "replan", "partner", "verify", "run", "copy_out", "evidence", "cleanup"]


def test_dry_run_lists_steps_0_to_8_in_order(capsys, monkeypatch):
    def no_client(*a, **k):
        raise AssertionError("dry run must not create a WorkspaceClient")

    monkeypatch.setattr("databricks.sdk.WorkspaceClient", no_client, raising=False)
    assert cycle.main(["--dry-run", "--run-tag", "123", "--catalog", "example_dev"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["dry_run"] is True and doc["room"] == "crsdk_build_123"
    assert [s["step"] for s in doc["steps"]] == list(range(9))
    assert [s["name"] for s in doc["steps"]] == EXPECTED


def test_dry_run_step_7_passes_warehouse_id(capsys):
    assert cycle.main(["--dry-run", "--run-tag", "1", "--catalog", "example_dev",
                       "--warehouse-id", "0000aaaa0000aaaa"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["warehouse_id"] == "0000aaaa0000aaaa"
    assert "--warehouse-id 0000aaaa0000aaaa" in doc["steps"][7]["commands"][0]


def test_system_table_artifacts_and_missing():
    pack = {"artifacts": [{"name": "events.parquet", "status": "present", "reason": ""},
                          {"name": "audit.parquet", "status": "skipped",
                           "reason": "no SQL executor (pass --warehouse-id or run on a cluster)"}]}
    system = cycle.system_table_artifacts(pack)
    assert system["events.parquet"]["status"] == "present"
    assert cycle.missing_system_tables(system) == ["audit.parquet"]
    disabled = {"artifacts": [{"name": "events.parquet", "status": "present"},
                              {"name": "audit.parquet", "status": "skipped",
                               "reason": "disabled (include_audit_logs: false)"}]}
    assert cycle.missing_system_tables(cycle.system_table_artifacts(disabled)) == []
    assert cycle.missing_system_tables(cycle.system_table_artifacts({})) == ["events.parquet", "audit.parquet"]


def test_room_names():
    assert cycle.room_name("98765") == "crsdk_build_98765"
    assert cycle.partner_room("crsdk_build_1") == "crsdk_build_1_partner_a"


def test_sweep_candidates_owner_prefix_and_age():
    now, hour = 100 * 3600 * 1000, 3600 * 1000
    rooms = [
        {"name": "crsdk_build_old", "owner": "me", "created_at": now - 7 * hour},
        {"name": "crsdk_spike_old", "owner": "me", "created_at": now - 8 * hour},
        {"name": "crsdk_probe_new", "owner": "me", "created_at": now - 1 * hour},
        {"name": "crsdk_build_other", "owner": "someone", "created_at": now - 9 * hour},
        {"name": "customer_room", "owner": "me", "created_at": now - 99 * hour},
        {"name": "crsdk_build_current", "owner": "me", "created_at": now - 9 * hour},
    ]
    got = cycle.sweep_candidates(rooms, "me", now, 6, keep="crsdk_build_current")
    assert [r["name"] for r in got] == ["crsdk_build_old", "crsdk_spike_old"]


@pytest.mark.parametrize("skipped,expected", [(True, 0), (False, 1)])
def test_replan_ignores_output_catalog_only_after_quota_skip(skipped, expected):
    plan = {"actions": [{"op": "create", "type": "output_catalog", "name": "x_output"}]}
    assert len(cycle.pending_actions(plan, skipped)) == expected


def test_dev_vars_self_invite():
    v = cycle.dev_vars("u@x.com", "aws:us-east-1:abc", 42, "crsdk_build_1")
    assert v["partner_a_email"] == v["owner_principal"] == "u@x.com"
    assert v["partner_a_workspace_id"] == "42" and v["room_name"] == "crsdk_build_1"
