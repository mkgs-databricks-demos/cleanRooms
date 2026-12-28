"""Offline checks for the cleanroom-operator skill (session 16, D5 offline check).

The skill is interactive tooling at the edge: it may only call the wheel CLI, never clean room APIs,
and never approve on anyone's behalf (L200-F, INDEX D1).
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
from pathlib import Path

import pytest

from cleanroomsdk.errors import ExitCode

REPO = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO / "skills" / "cleanroom-operator"
SKILL_MD = SKILL_DIR / "SKILL.md"
SCRIPTS = SKILL_DIR / "scripts"

# CLI contract (INDEX "Cross-Session Dependencies", plan 08).
CLI_CONTRACT = {"validate", "preflight", "plan", "approve", "apply", "verify", "evidence", "status",
                "copy-out", "run-notebook", "collaborator"}

# Direct clean room / asset / grant API use and SDK clean room clients are forbidden in the skill.
FORBIDDEN = [
    re.compile(r"\bw\.clean_rooms\b"),
    re.compile(r"\.clean_rooms\."),
    re.compile(r"clean_room_assets"),
    re.compile(r"clean_room_task_runs"),
    re.compile(r"\.grants\."),
    re.compile(r"\bdatabricks\.sdk\b"),
    re.compile(r"\bWorkspaceClient\b"),
    re.compile(r"GRANT\s+\w+\s+ON\s+CLEAN\s+ROOM", re.IGNORECASE),
]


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


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"cleanroom_operator_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _skill_files() -> list[Path]:
    return sorted(p for p in SKILL_DIR.rglob("*") if p.is_file())


def test_front_matter_name_and_triggers():
    fm = _front_matter(SKILL_MD.read_text())
    assert fm["name"] == "cleanroom-operator"
    desc = fm["description"].lower()
    for trigger in ("deploy", "update", "status", "clean room"):
        assert trigger in desc


def test_every_mentioned_command_is_in_the_cli_contract():
    pat_text = re.compile(r"\bcleanroomsdk\s+([a-z][a-z-]*)")
    pat_argv = re.compile(r"""["']cleanroomsdk["']\s*,\s*["']([a-z][a-z-]*)["']""")
    seen: set[str] = set()
    for f in [SKILL_MD, *SCRIPTS.glob("*.py")]:
        text = f.read_text()
        seen |= set(pat_text.findall(text)) | set(pat_argv.findall(text))
    unknown = seen - CLI_CONTRACT
    assert not unknown, f"commands outside the CLI contract: {sorted(unknown)}"
    # The skill lists the whole contract it operates with.
    listed = set(pat_text.findall(_section(SKILL_MD.read_text(), "Commands you may run")))
    assert listed == CLI_CONTRACT


def test_no_direct_clean_room_or_grant_api_calls():
    for f in _skill_files():
        text = f.read_text()
        for pat in FORBIDDEN:
            assert not pat.search(text), f"{f.relative_to(REPO)} matches forbidden pattern {pat.pattern}"


def test_scripts_import_only_the_standard_library():
    allowed = {"__future__", "importlib", "json", "subprocess", "sys", "pathlib", "argparse", "re", "os"}
    for f in SCRIPTS.glob("*.py"):
        for m in re.finditer(r"^\s*(?:from|import)\s+([A-Za-z_][\w.]*)", f.read_text(), re.MULTILINE):
            assert m.group(1).split(".")[0] in allowed, f"{f.name} imports {m.group(1)}"


def test_never_does_section_names_approvals():
    never = _section(SKILL_MD.read_text(), "Never does").lower()
    assert "approval" in never
    assert "approval.json" in never
    assert "apply" in never
    assert "fixed settings" in never


def test_d1_approval_rules_are_stated():
    text = SKILL_MD.read_text()
    for needle in ("approval.approvers", "approved_plan_sha256", "plan_sha256", "separation_of_duties",
                   "author", "required: false"):
        assert needle in text, f"SKILL.md does not mention {needle}"


def test_src_never_imports_the_skill():
    for f in (REPO / "src").rglob("*.py"):
        assert "cleanroom-operator" not in f.read_text() and "cleanroom_operator" not in f.read_text(), f


def test_exit_codes_match_errors_module_and_skill_table():
    mod = _load("explain_exit")
    assert set(mod.EXIT_CODES) == {int(c) for c in ExitCode}
    table = _section(SKILL_MD.read_text(), "Exit codes")
    for c in ExitCode:
        assert re.search(rf"^\| {int(c)} \|", table, re.MULTILINE), f"exit {int(c)} missing from SKILL.md"
    assert "never 'fix'" in mod.explain(20).lower()
    assert "resumes" in mod.explain(50)
    assert "not permitted" in mod.explain(40) and "room rule" in mod.explain(40)  # not always transient
    assert re.search(r"^\| 40 \|.*not permitted.*do not retry", table, re.MULTILINE)
    assert "unexpected" in mod.explain(99)
    assert mod.main(["30"]) == 0


def _plan(**over) -> dict:
    plan = {"plan_id": "2026-12-09T10-00-00Z_abc123", "room": "crsdk_demo", "target": "prd",
            "author": "planner@example.com", "room_exists": True, "allow_destructive": False,
            "fixed_drift": [], "warnings": [], "plan_sha256": "a" * 64,
            "actions": [{"seq": 1, "phase": "assets", "op": "remove", "type": "TABLE", "name": "old",
                         "destructive": True},
                        {"seq": 2, "phase": "assets", "op": "add", "type": "NOTEBOOK_FILE", "name": "overlap",
                         "destructive": False}]}
    plan.update(over)
    return plan


def test_plan_summary_shows_hash_destructive_and_drift(tmp_path):
    mod = _load("plan_summary")
    out = mod.summarize(_plan(fixed_drift=[{"path": "egress", "desired": "RESTRICTED", "live": "OPEN"}]))
    assert "a" * 64 in out
    assert "[DESTRUCTIVE]" in out and "destructive actions: 1" in out
    assert "FIXED DRIFT" in out and "egress" in out
    assert "No changes" in mod.summarize(_plan(actions=[]))
    f = tmp_path / "plan.json"
    f.write_text(json.dumps(_plan()))
    assert mod.main([str(f)]) == 0
    assert mod._extract_plan({"plan": _plan()})["plan_sha256"] == "a" * 64
    with pytest.raises(ValueError):
        mod._extract_plan({"ok": True})


def test_plan_summary_runs_only_the_wheel_cli(monkeypatch, capsys):
    mod = _load("plan_summary")
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 20, stdout=json.dumps(_plan()), stderr="")

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    assert mod.main(["--", "--manifest", "m.yml"]) == 20  # exit code passes through
    assert calls == [["cleanroomsdk", "plan", "--manifest", "m.yml", "--json"]]
    assert "plan_sha256" in capsys.readouterr().out


def test_plan_summary_reads_plan_json_from_cli_payload(tmp_path, monkeypatch, capsys):
    """`cleanroomsdk plan --json` prints counts (actions=int) and plan_dir; the full plan is plan_dir/plan.json."""
    mod = _load("plan_summary")
    plan = _plan(actions=[{"seq": 1, "phase": 0, "op": "create", "type": "room", "name": "crsdk_demo",
                           "destructive": False},
                          {"seq": 2, "phase": 2, "op": "add", "type": "TABLE", "name": "creator.study.cohort",
                           "destructive": False}])
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    payload = {"plan_id": plan["plan_id"], "plan_sha256": plan["plan_sha256"], "room": plan["room"],
               "target": plan["target"], "room_exists": False, "actions": 2, "destructive_actions": 0,
               "fixed_drift": [], "noop": False, "plan_dir": str(tmp_path)}
    assert mod._extract_plan(payload) == plan
    monkeypatch.setattr(mod.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr=""))
    assert mod.main(["--", "--manifest", "m.yml"]) == 0
    out = capsys.readouterr().out
    assert "phase 0: 1 action(s)" in out and "phase -" not in out and "a" * 64 in out
    with pytest.raises(ValueError):
        mod._extract_plan(dict(payload, plan_sha256="b" * 64))


def test_status_board_renders_rows_and_runs_only_the_wheel_cli(monkeypatch, capsys):
    mod = _load("status_board")
    rows = [{"alias": "creator", "role": "creator", "invited": True, "joined": True, "assets_contributed": 2,
             "csp_mismatch": False, "pending_reviews": []},
            {"alias": "partner_self", "role": "collaborator", "invited": True, "joined": False,
             "assets_contributed": 0, "csp_mismatch": True, "pending_reviews": ["overlap"]}]
    out = mod.render(rows)
    assert "| partner_self | collaborator | yes | no | 0 | yes | overlap |" in out
    assert "not observed as joined" in out and "CSP_MISMATCH" in out
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(rows), stderr="")

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    assert mod.main(["--", "--room", "r", "--manifest", "m.yml", "--catalog", "c"]) == 0
    assert calls == [["cleanroomsdk", "status", "--room", "r", "--manifest", "m.yml", "--catalog", "c", "--json"]]
    assert "partner_self" in capsys.readouterr().out
