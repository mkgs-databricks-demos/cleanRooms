"""tests/fixtures/example_vars.json covers every ${var.*} the example manifests use.

CI 'Validate examples' and the README quick start take their --var values from that fixture, so a
new or renamed manifest variable without a fixture value fails here instead of in CI (A01 exit 10).
"""
from __future__ import annotations

import importlib.util
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
EXAMPLES = sorted((ROOT / "examples").glob("*/cleanroom.yml"))
VAR_RE = re.compile(r"\$\{var\.([A-Za-z0-9_]+)\}")

SPEC = importlib.util.spec_from_file_location("example_vars", ROOT / "scripts" / "example_vars.py")
ev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ev)


def test_examples_found():
    assert {p.parent.name for p in EXAMPLES} >= {"two_party_approval", "packaged_jar_provider"}


@pytest.mark.parametrize("manifest", EXAMPLES, ids=lambda p: p.parent.name)
def test_fixture_covers_manifest_vars(manifest):
    used = set(VAR_RE.findall(manifest.read_text(encoding="utf-8")))
    missing = used - set(ev.example_vars(manifest.parent.name))
    assert not missing, f"add {sorted(missing)} to tests/fixtures/example_vars.json"


def test_cli_values():
    assert ev.as_cli_value(True) == "true"
    assert ev.as_cli_value(["HIPAA"]) == '["HIPAA"]'
    assert ev.as_cli_value(1234567890123456) == "1234567890123456"
