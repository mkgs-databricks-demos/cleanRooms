"""Resolve a manifest notebook path to the workspace object that holds it.

A Git folder can store a committed ``analyses/overlap.ipynb`` either as a raw FILE at
``.../overlap.ipynb`` or, after a pull re-materializes it, as a NOTEBOOK object at ``.../overlap`` (no
extension). Manifests name the file on disk, so every workspace lookup tries the path as given and then
the path without a notebook extension (the same rule as preflight P08).
"""
from __future__ import annotations

from typing import Any

from databricks.sdk.errors import NotFound

from cleanroomsdk.util.retry import retry

NOTEBOOK_SUFFIXES = (".ipynb", ".py", ".sql", ".scala", ".r")


def notebook_path_candidates(path: str) -> list[str]:
    """``path``, then ``path`` without a notebook extension when it has one."""
    out = [path]
    for suffix in NOTEBOOK_SUFFIXES:
        if path.endswith(suffix) and len(path) > len(suffix):
            out.append(path[: -len(suffix)])
            break
    return out


def resolve_notebook(w: Any, path: str) -> tuple[str, Any]:
    """``(workspace path, get_status result)`` of the first candidate that exists.

    Raises the first ``NotFound`` when no candidate exists, so the caller's error names the manifest path.
    """
    first: NotFound | None = None
    for candidate in notebook_path_candidates(path):
        try:
            return candidate, retry(lambda c=candidate: w.workspace.get_status(c))
        except NotFound as exc:
            first = first or exc
    assert first is not None
    raise first
