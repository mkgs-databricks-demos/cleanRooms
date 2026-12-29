"""Parse a Clean Room sharing identifier.

Confirmed format (S2 spike, dev workspace, 2026-12-09): colon-delimited
``<cloud>:<region>:<metastore-uuid>:<workspace-id>:<email>``, e.g.
``aws:us-east-1:<metastore-id>:<workspace-id>:user@example.com``. The global metastore ID is itself
``cloud:region:uuid``. ``parse_sharing_identifier`` tries the exact format first, then falls back to the
tolerant shape-based parser for hand-edited values.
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


_EXACT = re.compile(
    r"^(?P<cloud>aws|azure|gcp):(?P<region>[a-z0-9-]+):(?P<uuid>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"
    r":(?P<ws>\d{1,20}):(?P<email>[^\s:@]+@[^\s:@]+\.[A-Za-z]{2,})$", re.I)


def parse_sharing_identifier(raw: str) -> SharingIdentifier:
    s = raw.strip()
    x = _EXACT.match(s)
    if x:
        return SharingIdentifier(
            global_metastore_id=f"{x.group('cloud')}:{x.group('region')}:{x.group('uuid')}".lower(),
            cloud=x.group("cloud").lower(), region=x.group("region").lower(),
            workspace_id=int(x.group("ws")), email=x.group("email"))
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
