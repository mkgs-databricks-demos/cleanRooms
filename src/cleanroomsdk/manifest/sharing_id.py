"""Parse a Clean Room sharing identifier.

Docs: "global metastore ID + workspace ID + username (email)". The exact delimiter is not
documented (L300 §8), so this parser is tolerant: it locates the three parts by shape instead of
by position. Replace the heuristics with the real format once an FEVM fixture is captured (S1).
"""
from __future__ import annotations
import re
from dataclasses import dataclass

_METASTORE = re.compile(r"(?P<cloud>aws|azure|gcp):(?P<region>[a-z0-9-]+):(?P<uuid>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", re.I)
_EMAIL = re.compile(r"[^\s:;,|/@]+@[^\s:;,|/@]+\.[A-Za-z]{2,}")
_WORKSPACE = re.compile(r"(?<![0-9a-f-])(\d{6,20})(?![0-9a-f-])")


@dataclass(frozen=True)
class SharingIdentifier:
    global_metastore_id: str
    cloud: str
    region: str
    workspace_id: int
    email: str


class SharingIdentifierError(ValueError):
    pass


def parse_sharing_identifier(raw: str) -> SharingIdentifier:
    s = raw.strip()
    m = _METASTORE.search(s)
    if not m:
        raise SharingIdentifierError("no global metastore ID (cloud:region:uuid) found")
    e = _EMAIL.search(s[m.end():]) or _EMAIL.search(s)
    if not e:
        raise SharingIdentifierError("no email address found")
    rest = (s[:m.start()] + " " + s[m.end():]).replace(e.group(0), " ")
    w = _WORKSPACE.findall(rest)
    if len(w) != 1:
        raise SharingIdentifierError(f"expected exactly one workspace ID, found {len(w)}")
    return SharingIdentifier(
        global_metastore_id=m.group(0).lower(),
        cloud=m.group("cloud").lower(),
        region=m.group("region").lower(),
        workspace_id=int(w[0]),
        email=e.group(0),
    )
