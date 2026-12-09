"""Load cleanroom.yml, resolve ${...} variables, validate against the JSON Schema (rule A01).

Also loads the collaborator manifest subset (cleanroom.collaborator.yml, L200-D) used by the kit.
"""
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
from referencing import Registry, Resource

from ..errors import ManifestError

_VAR = re.compile(r"\$\{(var\.[A-Za-z0-9_]+|env|catalog|room_name)\}")
RESERVED = ("env", "catalog", "room_name")
MANIFEST_SCHEMA = "cleanroom.schema.json"
COLLABORATOR_SCHEMA = "cleanroom.collaborator.schema.json"
# Whole-string variables given as text (e.g. CLI --var) that are JSON literals keep their JSON type,
# so `--var regulated=false` or `--var expected_compliance_standards=[]` work like typed values.
# Integers too: every --var arrives as a string, and a whole-string ${var.x} for an integer field
# (collaborators[].workspace_id) must resolve to an int whichever CLI parsed the --var (A01).
_JSON_LITERAL = re.compile(r"^\s*(true|false|null|-?[0-9]+|\[.*\]|\{.*\})\s*$", re.S)


def load_schema(name: str = MANIFEST_SCHEMA) -> dict:
    return json.loads(resources.files("cleanroomsdk.manifest").joinpath(f"schema/{name}").read_text())


def _registry() -> Registry:
    """Both schemas, keyed by $id, so the collaborator schema can $ref the manifest $defs."""
    resources_ = [Resource.from_contents(load_schema(n)) for n in (MANIFEST_SCHEMA, COLLABORATOR_SCHEMA)]
    return Registry().with_resources((r.id(), r) for r in resources_)


def _typed(value: Any) -> Any:
    if isinstance(value, str) and _JSON_LITERAL.match(value):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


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
        if full:  # whole-string reference keeps the variable's type (e.g. int workspace_id, list, bool)
            key = full.group(1)
            if key in values:
                return _typed(values[key])
            missing.add(key)
            return s

        def rep(m):
            key = m.group(1)
            if key in values:
                return str(values[key])
            missing.add(key)
            return m.group(0)

        return _VAR.sub(rep, s)

    # room_name depends on clean_room.name (or a collaborator manifest's room_name), which may use ${var.*}
    first = _walk(copy.deepcopy(raw), sub)
    room_name = (first.get("clean_room") or {}).get("name") or first.get("room_name")
    if isinstance(room_name, str) and not _VAR.search(room_name):
        values["room_name"] = room_name
        missing.discard("room_name")
        first = _walk(first, sub)
    if missing:
        raise ManifestError("A01 unresolved variables: " + ", ".join(sorted("${%s}" % m for m in missing)))
    return first


def schema_errors(doc: dict, schema: str = MANIFEST_SCHEMA) -> list[str]:
    v = Draft202012Validator(load_schema(schema), registry=_registry())
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
            for e in sorted(v.iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))]


def manifest_sha256(doc: dict) -> str:
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _read_resolved(path: str | Path, variables: Mapping[str, Any] | None, *, env: str, catalog: str | None,
                   check_schema: bool, schema: str) -> tuple[Path, dict]:
    p = Path(path)
    try:
        raw = yaml.safe_load(p.read_text())
    except (OSError, yaml.YAMLError) as e:
        raise ManifestError(f"A01 cannot read manifest {p}: {e}") from e
    if not isinstance(raw, dict):
        raise ManifestError("A01 manifest must be a YAML mapping")
    if check_schema:  # validate the unresolved document too, so ${...} placeholders are checked in place
        errs = schema_errors(raw, schema)
        if errs:
            raise ManifestError("A01 schema validation failed", errs)
    resolved = resolve_variables(raw, variables or {}, env=env, catalog=catalog or f"{env}_cleanrooms")
    if check_schema:
        errs = schema_errors(resolved, schema)
        if errs:
            raise ManifestError("A01 schema validation failed after variable resolution", errs)
    return p, resolved


def load_manifest(path: str | Path, variables: Mapping[str, Any] | None = None, *,
                  env: str = "dev", catalog: str | None = None, check_schema: bool = True):
    """Return a ResolvedManifest. Raises ManifestError on YAML, variable or schema problems (A01)."""
    from .model import ResolvedManifest

    p, resolved = _read_resolved(path, variables, env=env, catalog=catalog, check_schema=check_schema,
                                 schema=MANIFEST_SCHEMA)
    return ResolvedManifest.from_dict(resolved, source=str(p), sha256=manifest_sha256(resolved), env=env)


def load_collaborator_manifest(path: str | Path, variables: Mapping[str, Any] | None = None, *,
                               env: str = "dev", catalog: str | None = None, check_schema: bool = True):
    """Return a CollaboratorManifest (L200-D subset). Same variable rules and A01 errors as load_manifest."""
    from .model import CollaboratorManifest

    p, resolved = _read_resolved(path, variables, env=env, catalog=catalog, check_schema=check_schema,
                                 schema=COLLABORATOR_SCHEMA)
    return CollaboratorManifest.from_dict(resolved, source=str(p), sha256=manifest_sha256(resolved))
