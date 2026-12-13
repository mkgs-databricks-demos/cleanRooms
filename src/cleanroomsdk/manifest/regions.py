"""Approved-region catalogue (R7): central clean room regions mapped to residency zones.

The catalogue ships with the wheel as `regions.json` next to this module. It is versioned
(`catalogue_version`, `verified_on`) because supported regions change; each entry keeps its own
`source` and `verified_on`. Entries are approved central clean room regions unless they carry
`"central": false`, which only maps a collaborator (metastore) region to its zone. Rule A19 checks
`clean_room.region` against the central entries, and schema 1.3 `data_residency` zones resolve
through `RegionCatalogue.allows` (used by the residency preflight checks and the evidence pack in
later sessions).
"""
from __future__ import annotations
import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Iterable

ZONES = ("eu", "us", "other")
ANY_ZONE = "any"


@dataclass(frozen=True)
class RegionEntry:
    cloud: str
    region: str
    zone: str
    notes: str = ""
    source: str = ""
    verified_on: str = ""
    central: bool = True


@dataclass(frozen=True)
class RegionCatalogue:
    version: str
    verified_on: str
    entries: tuple[RegionEntry, ...]

    @classmethod
    def from_dict(cls, d: dict) -> "RegionCatalogue":
        entries = tuple(RegionEntry(e["cloud"], e["region"], e["zone"], e.get("notes", ""), e.get("source", ""),
                                    e.get("verified_on", d.get("verified_on", "")), bool(e.get("central", True)))
                        for e in d["regions"])
        bad = sorted({e.zone for e in entries} - set(ZONES))
        if bad:
            raise ValueError(f"region catalogue uses unknown zones {bad}; allowed {list(ZONES)}")
        return cls(str(d["catalogue_version"]), str(d.get("verified_on", "")), entries)

    def lookup(self, cloud: str, region: str) -> RegionEntry | None:
        for e in self.entries:
            if e.cloud == cloud and e.region == region:
                return e
        return None

    def contains(self, cloud: str, region: str) -> bool:
        """True when (cloud, region) is mapped to a zone (central or collaborator-only entry)."""
        return self.lookup(cloud, region) is not None

    def is_central(self, cloud: str, region: str) -> bool:
        """True when (cloud, region) is an approved central clean room region (rule A19)."""
        e = self.lookup(cloud, region)
        return bool(e and e.central)

    def zone_of(self, cloud: str, region: str) -> str | None:
        e = self.lookup(cloud, region)
        return e.zone if e else None

    def regions(self, cloud: str | None = None, zone: str | None = None, *, central_only: bool = False) -> tuple[str, ...]:
        return tuple(e.region for e in self.entries
                     if (cloud is None or e.cloud == cloud) and (zone is None or e.zone == zone)
                     and (e.central or not central_only))

    def allows(self, zone_spec: str | Iterable[str], cloud: str, region: str) -> bool:
        """True when (cloud, region) satisfies a data_residency zone: `any` (any catalogued region),
        a zone name (`eu`, `us`, `other`: the region's catalogue zone), or an explicit list of regions
        (the region is listed and catalogued)."""
        e = self.lookup(cloud, region)
        if e is None:
            return False
        if isinstance(zone_spec, str):
            return zone_spec == ANY_ZONE or e.zone == zone_spec
        return region in set(zone_spec)


def catalogue_from_file(text: str) -> RegionCatalogue:
    return RegionCatalogue.from_dict(json.loads(text))


@lru_cache(maxsize=1)
def load_region_catalogue() -> RegionCatalogue:
    """The catalogue shipped with the wheel (`cleanroomsdk/manifest/regions.json`)."""
    return catalogue_from_file(resources.files("cleanroomsdk.manifest").joinpath("regions.json").read_text())
