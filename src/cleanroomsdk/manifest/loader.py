"""Load cleanroom.yml, resolve ${...} variables, validate against the JSON Schema (rule A01)."""
from __future__ import annotations
import copy
import hashlib
import json
import re
from importlib import resources
from pathlib import Path
from typing import Any, Mapping

import yaml
from jsonschema import Draft202012Validator

from ..errors import ManifestError

_VAR = re.compile(r"\$\{(var\.[A-Za-z0-9_]+|env|catalog|room_name)\}")
RESERVED = ("env", "catalog", "room_name")


def load_schema() -> dict:
    return json.loads(resources.files("cleanroomsdk.manifest").joinpath("schema/cleanroom.schema.json").read_text())


def _walk(obj: Any, fn):
    if isinstance(obj, dict):
        return {k: _walk(v, fn) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_walk(v, fn) for v in obj]
    if isinstance(obj, str):
        return fn(obj)
    return obj


def resolve_variables(raw: dict, variables: Mapping[str, Any], *, env: str, catalog: str) -> dict:
    """Resolve ${var.x}, ${env}, ${catalog}, ${room_name}. Unresolved references raise (A01)."""
    values: dict[str, Any] = {f"var.{k}": v for k, v in variables.items()}
    values["env"], values["catalog"] = env, catalog
    missing: set[str] = set()

    def sub(s: str):
        full = _VAR.fullmatch(s)
        if full:  # whole-string reference keeps the variable's type (e.g. int workspace_id)
            key = full.group(1)
            if key in values:
                return values[key]
            missing.add(key)
            return s

        def rep(m):
            key = m.group(1)
            if key in values:
                return str(values[key])
            missing.add(key)
            return m.group(0)

        return _VAR.sub(rep, s)

    # room_name depends on clean_room.name, which may itself use ${var.*}
    first = _walk(copy.deepcopy(raw), sub)
    room_name = (first.get("clean_room") or {}).get("name")
    if isinstance(room_name, str) and not _VAR.search(room_name):
        values["room_name"] = room_name
        missing.discard("room_name")
        first = _walk(first, sub)
    if missing:
        raise ManifestError("A01 unresolved variables: " + ", ".join(sorted("${%s}" % m for m in missing)))
    return first


def schema_errors(doc: dict) -> list[str]:
    v = Draft202012Validator(load_schema())
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
            for e in sorted(v.iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))]


def manifest_sha256(doc: dict) -> str:
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def load_manifest(path: str | Path, variables: Mapping[str, Any] | None = None, *,
                  env: str = "dev", catalog: str | None = None, check_schema: bool = True):
    """Return a ResolvedManifest. Raises ManifestError on YAML, variable or schema problems (A01)."""
    from .model import ResolvedManifest

    p = Path(path)
    try:
        raw = yaml.safe_load(p.read_text())
    except (OSError, yaml.YAMLError) as e:
        raise ManifestError(f"A01 cannot read manifest {p}: {e}") from e
    if not isinstance(raw, dict):
        raise ManifestError("A01 manifest must be a YAML mapping")
    if check_schema:  # validate the unresolved document too, so ${...} placeholders are checked in place
        errs = schema_errors(raw)
        if errs:
            raise ManifestError("A01 schema validation failed", errs)
    resolved = resolve_variables(raw, variables or {}, env=env, catalog=catalog or f"{env}_cleanrooms")
    if check_schema:
        errs = schema_errors(resolved)
        if errs:
            raise ManifestError("A01 schema validation failed after variable resolution", errs)
    return ResolvedManifest.from_dict(resolved, source=str(p), sha256=manifest_sha256(resolved), env=env)
