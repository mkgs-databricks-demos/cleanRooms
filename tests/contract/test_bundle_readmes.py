"""Every bundle (a folder with ``databricks.yml``) has a README that says how to deploy it.

The README must sit next to ``databricks.yml``, name every target the bundle defines (as `` `<target>` ``),
explain the Deployments-panel override file (``variable-overrides.json``) and include the Genie Code set-up
steps. scripts/run_tests.sh tests a /tmp copy without ``basic_clean_room/``, so like the customer-neutral
guard this scans ``CLEANROOMSDK_SCAN_ROOT`` (the real repo) when it is set.
"""
from __future__ import annotations

import os
import pathlib
import subprocess

import yaml

ROOT = pathlib.Path(os.environ.get("CLEANROOMSDK_SCAN_ROOT") or pathlib.Path(__file__).resolve().parents[2])
SKIP_DIRS = {".git", ".databricks", "node_modules", ".venv", "build", "dist"}


def _bundle_files() -> list[str]:
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT, check=True,
                             capture_output=True, timeout=120).stdout.decode("utf-8")
        paths = [p for p in out.split("\0") if p]
    except (OSError, subprocess.SubprocessError):
        paths = []
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")]
            paths += [str(pathlib.Path(dirpath, f).relative_to(ROOT)) for f in filenames]
    return sorted(p for p in paths if pathlib.PurePosixPath(p).name == "databricks.yml"
                  and not SKIP_DIRS.intersection(pathlib.PurePosixPath(p).parts) and (ROOT / p).is_file())


def readme_problems(bundle_yml: str, read) -> list[str]:
    """Problems with the README next to ``bundle_yml``. ``read(path)`` returns a file's text or None."""
    folder = pathlib.PurePosixPath(bundle_yml).parent
    readme_path = str(folder / "README.md")
    readme = read(readme_path)
    if readme is None:
        return [f"{readme_path} missing"]
    targets = sorted(((yaml.safe_load(read(bundle_yml) or "") or {}).get("targets") or {}).keys())
    problems = [f"{readme_path} does not name target `{t}`" for t in targets if f"`{t}`" not in readme]
    if "variable-overrides.json" not in readme:
        problems.append(f"{readme_path} does not explain variable-overrides.json")
    if "Genie Code" not in readme:
        problems.append(f"{readme_path} has no Genie Code set-up steps")
    return problems


def _read(rel: str) -> str | None:
    path = ROOT / rel
    return path.read_text(encoding="utf-8") if path.is_file() else None


def test_finds_every_bundle():
    bundles = _bundle_files()
    for expected in ("bundles/room_infra/databricks.yml", "bundles/room_ops/databricks.yml",
                     "bundles/collaborator_kit/databricks.yml"):
        assert expected in bundles, (expected, ROOT)


def test_every_bundle_has_a_deploy_readme():
    problems = [p for b in _bundle_files() for p in readme_problems(b, _read)]
    assert not problems, "fix the bundle READMEs:\n" + "\n".join(problems)


def test_readme_check_catches_gaps():
    yml = "targets:\n  dev: {}\n  prd: {}\n"
    good = "`dev` and `prd`; .databricks/bundle/<target>/variable-overrides.json; Quick start with Genie Code"
    assert readme_problems("b/databricks.yml", {"b/databricks.yml": yml}.get) == ["b/README.md missing"]
    assert readme_problems("b/databricks.yml", {"b/databricks.yml": yml, "b/README.md": good}.get) == []
    gaps = readme_problems("b/databricks.yml", {"b/databricks.yml": yml, "b/README.md": "`dev` only"}.get)
    assert gaps == ["b/README.md does not name target `prd`", "b/README.md does not explain variable-overrides.json",
                    "b/README.md has no Genie Code set-up steps"]
