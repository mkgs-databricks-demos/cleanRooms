"""Offline checks for the draft cleanroom-collaborator skill (L200-G, plan 37).

The skill is the partner-side counterpart of cleanroom-operator: it may only call the partner-side wheel
commands, never clean room APIs, never creator commands, and never decide a review on anyone's behalf.
"""
from __future__ import annotations

import re
from pathlib import Path

from cleanroomsdk.errors import ExitCode

REPO = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO / "skills" / "cleanroom-collaborator"
SKILL_MD = SKILL_DIR / "SKILL.md"

# Partner side of the CLI contract: top-level commands and `collaborator` subcommands.
ALLOWED_COMMANDS = {"collaborator", "run-notebook", "copy-out"}
ALLOWED_SUBCOMMANDS = {"preflight", "plan", "apply", "review"}

FORBIDDEN = [
    re.compile(r"\bw\.clean_rooms\b"),
    re.compile(r"\.clean_rooms\."),
    re.compile(r"clean_room_assets"),
    re.compile(r"clean_room_task_runs"),
    re.compile(r"\.grants\."),
    re.compile(r"\bdatabricks\.sdk\b"),
    re.compile(r"\bWorkspaceClient\b"),
    re.compile(r"GRANT\s+\w+\s+ON", re.IGNORECASE),
]


def _text() -> str:
    return SKILL_MD.read_text()


def _front_matter(text: str) -> dict[str, str]:
    assert text.startswith("---\n"), "SKILL.md must start with YAML front matter"
    block = text.split("---\n", 2)[1]
    out: dict[str, str] = {}
    for line in block.splitlines():
        if line.strip() and not line.startswith(" "):
            key, _, value = line.partition(":")
            out[key.strip()] = value.strip()
    return out


def _section(text: str, title: str) -> str:
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    assert m, f"section '## {title}' missing"
    return m.group(1)


def test_front_matter_name_and_triggers():
    fm = _front_matter(_text())
    assert fm["name"] == "cleanroom-collaborator" == SKILL_DIR.name
    desc = fm["description"].lower()
    for trigger in ("partner", "collaborator", "clean room", "preflight", "review", "never approves"):
        assert trigger in desc


def test_only_partner_side_commands():
    text = _text()
    commands = set(re.findall(r"\bcleanroomsdk\s+([a-z][a-z-]*)", text))
    assert commands <= ALLOWED_COMMANDS, f"commands outside the partner side: {sorted(commands - ALLOWED_COMMANDS)}"
    subs = set(re.findall(r"\bcleanroomsdk\s+collaborator\s+([a-z][a-z-]*)", text))
    assert subs <= ALLOWED_SUBCOMMANDS, f"creator-only subcommands: {sorted(subs - ALLOWED_SUBCOMMANDS)}"
    listed = _section(text, "Commands you may run")
    assert set(re.findall(r"\bcleanroomsdk\s+collaborator\s+([a-z]+)", listed)) == ALLOWED_SUBCOMMANDS
    assert set(re.findall(r"\bcleanroomsdk\s+([a-z][a-z-]*)", listed)) == ALLOWED_COMMANDS


def test_no_direct_clean_room_or_grant_api_calls():
    for f in sorted(p for p in SKILL_DIR.rglob("*") if p.is_file()):
        text = f.read_text()
        for pat in FORBIDDEN:
            assert not pat.search(text), f"{f.relative_to(REPO)} matches forbidden pattern {pat.pattern}"


def test_review_decisions_need_the_users_exact_decision():
    rules = _section(_text(), "Review decisions").lower()
    for needle in ("explicitly", "exact asset", "full etag", "--comment", "author"):
        assert needle in rules, f"review rules do not mention {needle!r}"
    never = _section(_text(), "Never does").lower()
    assert "approves or rejects" in never and "approval file" in never and "grants" in never
    assert "creator commands" in never


def test_preflight_checks_and_exit_codes_are_explained():
    text = _text()
    for check in ("K01", "K02", "K03", "K04", "K05", "K06"):
        assert check in _section(text, "Workflow"), f"preflight check {check} not explained"
    table = _section(text, "Exit codes")
    for c in ExitCode:
        assert re.search(rf"^\| {int(c)} \|", table, re.MULTILINE), f"exit {int(c)} missing from SKILL.md"


def test_seed_matches_the_example_seed_and_creates_the_cleanrooms_schema():
    text = _text()
    seed = (REPO / "examples" / "demo_oq" / "seed" / "partner_a_seed.sql").read_text()
    for fragment in ("CAST(id AS INT) AS feature_id", "concat('f_', id) AS feature_name", "rand(42) AS weight",
                     "range(20)"):
        assert fragment in text and fragment in seed, fragment
    assert "CREATE SCHEMA IF NOT EXISTS <catalog>.cleanrooms" in text


def test_src_never_imports_the_skill():
    for f in (REPO / "src").rglob("*.py"):
        body = f.read_text()
        assert "cleanroom-collaborator" not in body and "cleanroom_collaborator" not in body, f
