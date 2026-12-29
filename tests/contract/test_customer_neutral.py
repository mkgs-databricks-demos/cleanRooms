"""The repo is customer-neutral: no people, customers, internal workspaces or environment identifiers.

Scans every tracked or untracked-but-not-ignored file (``git ls-files -co --exclude-standard``; a directory
walk when there is no ``.git``) and fails on:

* email addresses at the Databricks corporate domain;
* internal workspace / environment terms (case-insensitive);
* 13-16 digit identifiers (workspace, job, run ids) outside ``tests/fixtures/``. Epoch-millisecond
  timestamps (13 digits, 2017-2033) and obviously fictitious ids (3 or fewer distinct digits, or listed in
  ``KNOWN_FAKE_IDS``) are allowed;
* Delta Sharing identifiers ``<cloud>:<region>:<uuid>`` whose uuid is not a placeholder (5 or fewer
  distinct hex digits, or listed in ``KNOWN_FAKE_UUIDS``);
* denylisted names, checked as sha256 hashes of lowercase alphabetic tokens so the names are not in the repo.

Not scanned: ``*.jar``, ``uv.lock``, ``PROJECT_MEMORY.local.md`` (git-ignored, holds your own environment
values), binary files, and the renamed originals in ``RENAMED_ORIGINALS`` (``test_renamed_originals_deleted``
fails until they are deleted). Exceptions go in ``ALLOWLIST`` with a reason.

scripts/run_tests.sh tests a /tmp copy without docs/, so it sets ``CLEANROOMSDK_SCAN_ROOT`` to the real repo.
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import re
import subprocess

import pytest

ROOT = pathlib.Path(os.environ.get("CLEANROOMSDK_SCAN_ROOT") or pathlib.Path(__file__).resolve().parents[2])

SKIP_NAMES = {"uv.lock", "PROJECT_MEMORY.local.md"}
SKIP_SUFFIXES = {".jar"}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "build", "dist", ".build-status", "node_modules"}

# Old copies of files renamed on 2026-12-28 (the tools could not rename or delete). Delete them by hand.
RENAMED_ORIGINALS = {
    "docs/plans/P1_" + "f" + "evm_dev_setup.md": "docs/plans/P1_dev_setup.md",
    "docs/research/" + "f" + "evm_dev_setup_report.md": "docs/research/dev_setup_report.md",
    "setup/" + "f" + "evm_dev_setup.py": "setup/dev_setup.py",
    "docs/sessions/2026-12-10_build1-" + "de" + "vin-report.md": "docs/sessions/2026-12-10_build1-external-monitor-report.md",
}

# (relative path, rule) -> reason. Keep this small; prefer fixing the file.
_SANITIZE_LOG = "docs/sessions/2026-12-28_customer-neutral-sanitize.md"
ALLOWLIST: dict[tuple[str, str], str] = {
    (_SANITIZE_LOG, "internal-term"): "names the old file paths the owner deletes or renames",
    (_SANITIZE_LOG, "denylisted-name"): "names the old file paths the owner deletes or renames",
}

# Patterns are split so this file does not match itself.
EMAIL = re.compile(r"[A-Za-z0-9._%+*-]+@" + "data" + r"bricks\.com", re.IGNORECASE)
INTERNAL = re.compile("f" + "evm" + "|" + "log" + "food", re.IGNORECASE)
LONG_ID = re.compile(r"(?<![0-9A-Za-z.\-])([0-9]{13,16})(?![0-9A-Za-z])")
SHARING_ID = re.compile(r"(?<![A-Za-z])(?:aws|azure|gcp):[a-z0-9-]+:"
                        r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", re.IGNORECASE)
TOKEN = re.compile(r"[a-z]+")
NOTEBOOK_COMMAND_ID = re.compile(r'^\s*"commandId":\s*[0-9]+,?\s*$')

KNOWN_FAKE_IDS = {"1234567890123456", "3456789012345678"}
KNOWN_FAKE_UUIDS = {"0a1b2c3d-4e5f-6071-8293-a4b5c6d7e8f9"}  # tests/unit/test_sharing_id_format.py
# sha256 of lowercase name tokens: people, customers and internal org names that must not appear.
DENYLIST_SHA256 = {
    "55579b557896d0ce1764c47fed644f9b35f58bad620674af23f356d80ed0c503",
    "5792d2981981be5a2677cd353db6f55cd9d2779570061ae8d86176635b3cc745",
    "8d5dc22fea4f1b1ff718ef0e2cbadfdb1d94ee3a947ce5f4e0c2c859a2bde5af",
    "b9b078974bf715865cfd1f26463a96372742c35c3c65c5ae72d59099240f1514",
    "58ade0e77397f28abda8424b15d775f6db3ddcb7ae82686f4e9d04a5d731c1a4",
    "36d88e6006ad295efcc946c4da4e37b06a408cd248087c83c696d83c4e9210a1",
    # third-party room aliases seen on a shared metastore
    "71f566aba763fb7636f03bfeb321c6d4934d4a6d5cb777c49b1c1595260c573b",
    "c0dc5f7bebc81328193cd310a12dcc08a778a53374067c6532170e629ba20a76",
    "2a31579fa4f5f133539195e23d955067b15eebe4175d710c382b2ce9c092d142",
}


def _files() -> list[str]:
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT, check=True,
                             capture_output=True, timeout=120).stdout.decode("utf-8")
        paths = sorted({p for p in out.split("\0") if p})
    except (OSError, subprocess.SubprocessError):
        paths = []
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")]
            paths += [str(pathlib.Path(dirpath, f).relative_to(ROOT)) for f in filenames]
    keep = []
    for p in paths:
        pp = pathlib.PurePosixPath(p)
        if pp.name in SKIP_NAMES or pp.suffix in SKIP_SUFFIXES or p in RENAMED_ORIGINALS:
            continue
        if SKIP_DIRS.intersection(pp.parts) or not (ROOT / p).is_file():
            continue
        keep.append(p)
    return keep


def _text(path: str) -> str | None:
    try:
        return (ROOT / path).read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def _fake_id(digits: str) -> bool:
    if digits in KNOWN_FAKE_IDS or len(set(digits)) <= 3:
        return True
    return len(digits) == 13 and 1_500_000_000_000 <= int(digits) < 2_000_000_000_000  # epoch ms


def _fake_uuid(u: str) -> bool:
    return u.lower() in KNOWN_FAKE_UUIDS or len(set(u.lower().replace("-", ""))) <= 5


def _denied(text: str) -> bool:
    return any(hashlib.sha256(t.encode()).hexdigest() in DENYLIST_SHA256 for t in set(TOKEN.findall(text.lower())))


def findings_for(path: str, text: str) -> list[str]:
    """Findings as ``path:line rule`` (values are not echoed)."""
    found = []
    in_fixtures = path.startswith("tests/fixtures/")
    is_ipynb = path.endswith(".ipynb")
    for n, line in enumerate(text.splitlines(), 1):
        rules = []
        # Notebook execution metadata (a per-run command counter) is not an environment id.
        ipynb_command_id = is_ipynb and NOTEBOOK_COMMAND_ID.search(line) is not None
        if EMAIL.search(line):
            rules.append("corporate-email")
        if INTERNAL.search(line):
            rules.append("internal-term")
        if not in_fixtures and not ipynb_command_id and any(not _fake_id(m.group(1)) for m in LONG_ID.finditer(line)):
            rules.append("long-id")
        if any(not _fake_uuid(m.group(1)) for m in SHARING_ID.finditer(line)):
            rules.append("sharing-id")
        if _denied(line):
            rules.append("denylisted-name")
        found += [f"{path}:{n} {r}" for r in rules if (path, r) not in ALLOWLIST]
    return found


def test_scan_finds_files():
    files = _files()
    assert "README.md" in files and "pyproject.toml" in files, ROOT


def test_rules_catch_known_bad_values():
    bad = ("x@" + "data" + "bricks.com", "F" + "EVM dev", "run 83920174" + "65102938",
           "aws:us-east-1:9f3a7c21-5b6e-4d08-" + "a1c4-7e2b9d0f6a13")  # synthetic, realistic-looking
    for value in bad:
        assert findings_for("docs/x.md", value), value
    for ok in ("owner@example.com", "id 1234567890123456", "at 1797078822825 ms", "run 1000000000001",
               "aws:us-east-1:11111111-2222-3333-4444-555555555555", "<sharing-identifier>",
               "Matthew Giglia | Field Engineering"):
        assert not findings_for("docs/x.md", ok), ok
    assert findings_for("tests/fixtures/x.json", "83920174" + "65102938") == []


def test_paths_are_neutral():
    bad = [p for p in _files() if INTERNAL.search(p) or _denied(p)]
    assert not bad, "rename these files: " + ", ".join(bad)


def test_contents_are_neutral():
    found = []
    for p in _files():
        text = _text(p)
        if text is not None:
            found += findings_for(p, text)
    assert not found, f"{len(found)} customer-specific values (fix the file or add an ALLOWLIST reason):\n" + \
        "\n".join(found[:200])


def test_renamed_originals_deleted():
    left = [f"{old} (now {new})" for old, new in RENAMED_ORIGINALS.items() if (ROOT / old).exists()]
    assert not left, "delete the old copies of renamed files: " + "; ".join(left)


@pytest.mark.parametrize("name", ["PROJECT_MEMORY.local.md"])
def test_local_memory_is_git_ignored(name):
    assert name in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def bundle_dirs_without_ignore(files: list[str], read) -> list[str]:
    """Bundle folders (a ``databricks.yml``) whose ``.databricks/`` no repo ``.gitignore`` ignores.

    ``read(path)`` returns a ``.gitignore``'s text or None. The ``.gitignore`` the CLI writes inside
    ``.databricks/`` itself does not count: it only exists after a first bundle command, so a
    ``variable-overrides.json`` created by hand in a fresh clone would not be ignored.
    """
    missing = []
    for f in files:
        p = pathlib.PurePosixPath(f)
        if p.name != "databricks.yml":
            continue
        candidates = [".gitignore"] + [str(a / ".gitignore") for a in reversed(p.parents) if str(a) != "."]
        if not any({".databricks/", ".databricks"} & set((read(c) or "").splitlines()) for c in candidates):
            missing.append(str(p.parent))
    return missing


def test_bundle_override_files_are_git_ignored():
    def read(rel):
        path = ROOT / rel
        return path.read_text(encoding="utf-8") if path.is_file() else None
    bundles = [f for f in _files() if pathlib.PurePosixPath(f).name == "databricks.yml"]
    assert len(bundles) >= 4
    missing = bundle_dirs_without_ignore(bundles, read)
    assert not missing, "add .databricks/ to a .gitignore for: " + ", ".join(missing)


def test_bundle_ignore_rule_catches_missing():
    files = ["b/databricks.yml", "c/d/databricks.yml", "e/databricks.yml"]
    texts = {".gitignore": "*.pyc\n", "c/.gitignore": ".databricks/\n", "e/.databricks/.gitignore": "*\n"}
    assert bundle_dirs_without_ignore(files, texts.get) == ["b", "e"]
    assert bundle_dirs_without_ignore(files, {".gitignore": ".databricks/\n"}.get) == []
