import pathlib
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
EX = ROOT / "examples"
VARS = {
    "room_name": "study_xyz",
    "partner_a_workspace_id": 1234567890123456,
    "vendor_x_workspace_id": 2345678901234567,
    "partner_b_workspace_id": 3456789012345678,
    "partner_c_workspace_id": 4567890123456789,
    "score_jar_sha256": "a" * 64,
}


@pytest.fixture
def load():
    from cleanroomsdk.manifest import load_manifest

    def _load(name, env="prd", **extra):
        return load_manifest(EX / name / "cleanroom.yml", {**VARS, **extra}, env=env, catalog="main_cr")
    return _load
