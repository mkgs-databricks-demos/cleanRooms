"""Binary file stores for the evidence pack (L200-E).

The approval gate's ``FileStore`` (session 04) is text-only and has no existence check; the evidence pack
writes bytes (parquet) and must refuse to reuse a run folder, so it uses this small store protocol.
``LocalEvidenceStore`` is for tests (temp-dir root); ``VolumeEvidenceStore`` uses the Files API of an
injected ``WorkspaceClient`` and is not exercised by unit tests.
"""
from __future__ import annotations

import io
import posixpath
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class EvidenceStore(Protocol):
    def dir_exists(self, path: str) -> bool:
        """True when ``path`` exists as a directory (or as a file)."""
        ...

    def read_bytes(self, path: str) -> bytes | None:
        """The file's bytes, or None when it does not exist."""
        ...

    def write_bytes(self, path: str, data: bytes) -> None:
        """Create ``path`` (and its parents). Never overwrites an existing file."""
        ...


class LocalEvidenceStore:
    """Local filesystem store. With ``root``, absolute paths (e.g. ``/Volumes/...``) are placed under it."""

    def __init__(self, root: str | Path | None = None):
        self._root = Path(root) if root is not None else None

    def _p(self, path: str) -> Path:
        return self._root / path.lstrip("/") if self._root is not None else Path(path)

    def dir_exists(self, path: str) -> bool:
        return self._p(path).exists()

    def read_bytes(self, path: str) -> bytes | None:
        p = self._p(path)
        return p.read_bytes() if p.is_file() else None

    def write_bytes(self, path: str, data: bytes) -> None:
        p = self._p(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "xb") as fh:  # "x": fail if the file exists
            fh.write(data)


class VolumeEvidenceStore:
    """Unity Catalog volume store over the Files API of an injected ``WorkspaceClient``."""

    def __init__(self, w: Any):
        self._w = w

    def dir_exists(self, path: str) -> bool:
        from databricks.sdk.errors import NotFound
        try:
            self._w.files.get_directory_metadata(path)
            return True
        except NotFound:
            return False

    def read_bytes(self, path: str) -> bytes | None:
        from databricks.sdk.errors import NotFound
        try:
            resp = self._w.files.download(path)
        except NotFound:
            return None
        return resp.contents.read()

    def write_bytes(self, path: str, data: bytes) -> None:
        self._w.files.create_directory(posixpath.dirname(path))
        self._w.files.upload(path, io.BytesIO(data), overwrite=False)
