"""Live two-party script (docs/demo/LIVE_SCRIPT.md): the partner manifests the kit notebook loads without --var values."""
from __future__ import annotations

from pathlib import Path

import pytest

from cleanroomsdk.manifest import load_collaborator_manifest

ROOT = Path(__file__).resolve().parents[2]
LIVE = ROOT / "examples" / "demo_oq" / "live"
SEED = ROOT / "examples" / "demo_oq" / "seed" / "partner_a_seed.sql"
FILES = {
    "partner_a.rehearsal.collaborator.yml": "crsdk_demo_20261213_live",
    "partner_a.live.collaborator.yml": "crsdk_demo_20261214_live",
}


@pytest.mark.parametrize("name,room", sorted(FILES.items()))
def test_partner_manifest_loads_without_vars(name: str, room: str) -> None:
    cm = load_collaborator_manifest(str(LIVE / name), env="dev", catalog="partner_cat")
    assert cm.room_name == room
    assert cm.alias == "partner_a"
    assert [a.local_name for a in cm.assets] == ["partner_cat.study.reference_features"]
    assert tuple(cm.grants) == ()
    assert cm.output_catalog == f"{room}_partner_a_output"


def test_partner_manifests_have_distinct_output_catalogs() -> None:
    cats = {load_collaborator_manifest(str(LIVE / n), env="dev", catalog="c").output_catalog for n in FILES}
    assert len(cats) == len(FILES)


def test_partner_asset_is_created_by_the_seed() -> None:
    assert "'.study.reference_features'" in SEED.read_text()
