"""deploy_task.py: exits only on a non-zero code; share_assets lists assets without exporting notebooks.

Regression for deploy run 733004480964290 (first live run of cleanroomsdk_deploy): preflight passed but the
serverless spark_python_task was marked FAILED with "SystemExit: 0", because ``sys.exit(main())`` raises
SystemExit even for code 0. Exit 30 (approval required) must still fail the task so run 1 stops at the gate.
"""
from __future__ import annotations

import ast
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "bundles" / "room_infra" / "src" / "deploy_task.py"
SPEC = importlib.util.spec_from_file_location("deploy_task_exit", SRC)
dt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dt)


def test_success_does_not_raise_system_exit(monkeypatch):
    monkeypatch.setattr(dt, "main", lambda argv=None: 0)
    assert dt.entrypoint([]) is None


@pytest.mark.parametrize("rc", [10, 20, 30, 40, 50])
def test_non_zero_codes_still_exit(monkeypatch, rc):
    monkeypatch.setattr(dt, "main", lambda argv=None: rc)
    with pytest.raises(SystemExit) as e:
        dt.entrypoint([])
    assert e.value.code == rc


def test_main_block_uses_entrypoint_not_sys_exit_main():
    tree = ast.parse(SRC.read_text())
    guard = next(n for n in tree.body if isinstance(n, ast.If) and "__main__" in ast.unparse(n.test))
    body = ast.unparse(guard)
    assert "entrypoint()" in body and "sys.exit(main())" not in body


def test_share_assets_keys_need_no_notebook_exporter():
    """Regression for deploy run 187031066407525 (share_assets: "build_assets needs a notebook_exporter")."""
    import sys

    from databricks.sdk.service.cleanrooms import CleanRoomAssetAssetType as T

    from cleanroomsdk.manifest import load_manifest

    sys.path.insert(0, str(ROOT / "scripts"))
    from example_vars import example_vars

    m = load_manifest(str(ROOT / "examples" / "demo_oq" / "cleanroom.yml"), example_vars("demo_oq"),
                      env="dev", catalog="main_cr")
    keys = dt.manifest_asset_keys(m)
    assert len(keys) == len(m.assets) == 8
    assert (T.JAR_ANALYSIS, "cohort_stats") in keys
    assert {n for t, n in keys if t == T.NOTEBOOK_FILE} == {"overlap", "read_files", "jar_greet"}
    assert (T.VOLUME, "creator.study.files") in keys
