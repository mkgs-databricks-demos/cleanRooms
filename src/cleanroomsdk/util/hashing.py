"""Canonical JSON and SHA-256 hashing (L300 §3.1).

Every hash in the SDK (manifest_sha256, live snapshot sha256, plan_sha256) is computed over
the same canonical JSON form, so equal content always gives byte-identical output.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(obj: Any) -> str:
    """Serialize ``obj`` deterministically: sorted keys, no whitespace, ``str`` for non-JSON types."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=False)


def sha256_of(obj: Any) -> str:
    """Hex SHA-256 of ``obj``. ``bytes`` and ``str`` are hashed as-is; anything else via canonical JSON."""
    if isinstance(obj, bytes):
        data = obj
    elif isinstance(obj, str):
        data = obj.encode("utf-8")
    else:
        data = canonical_json(obj).encode("utf-8")
    return hashlib.sha256(data).hexdigest()
