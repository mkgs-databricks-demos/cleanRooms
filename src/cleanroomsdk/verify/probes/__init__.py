"""Probe notebook templates for ``cleanroomsdk verify`` (shipped as package data, see pyproject artifacts).

Templates carry ``{{NAME}}`` placeholders (``MARKER``, ``TABLE``, ``HOST``, ``JAR_PATH``). Values are
restricted to a safe character set so they cannot break out of the JSON / Python string they land in.
Unset placeholders render as an empty string.
"""
from __future__ import annotations

import json
import re
from importlib import resources

PROBES = ("v01_probe", "v04_output_probe", "v06_egress_probe", "v09_jar_probe")
_PLACEHOLDER_RE = re.compile(r"\{\{([A-Z_]+)\}\}")
_SAFE_VALUE_RE = re.compile(r"^[A-Za-z0-9_.:/\-]*$")


def probe_template(name: str) -> str:
    """The raw ``.ipynb`` text of one probe."""
    if name not in PROBES:
        raise ValueError(f"unknown probe {name!r}; expected one of {', '.join(PROBES)}")
    return resources.files(__name__).joinpath(f"{name}.ipynb").read_text(encoding="utf-8")


def render_probe(name: str, **values: str) -> bytes:
    """Fill the placeholders (keys are case-insensitive) and return valid ``.ipynb`` JSON bytes."""
    vals = {k.upper(): "" if v is None else str(v) for k, v in values.items()}
    for k, v in vals.items():
        if not _SAFE_VALUE_RE.match(v):
            raise ValueError(f"unsafe value for probe placeholder {k}: {v!r}")
    text = _PLACEHOLDER_RE.sub(lambda m: vals.get(m.group(1), ""), probe_template(name))
    json.loads(text)  # the rendered notebook must still be valid JSON
    return text.encode("utf-8")
