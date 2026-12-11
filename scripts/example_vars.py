"""Print `--var KEY=VALUE` arguments for an example manifest, one per line.

Values come from tests/fixtures/example_vars.json (`shared` plus the example's own block). Booleans
print as true/false and lists as JSON, the forms `cleanroomsdk validate --var` accepts.

Usage (bash):
    mapfile -t VARS < <(python scripts/example_vars.py two_party_approval)
    cleanroomsdk validate -m examples/two_party_approval/cleanroom.yml -t prd --catalog main_cr "${VARS[@]}"
"""
from __future__ import annotations

import json
import pathlib
import sys

FIXTURE = pathlib.Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "example_vars.json"


def example_vars(example: str) -> dict:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return {**data["shared"], **data.get(example, {})}


def as_cli_value(value) -> str:
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (list, dict)):
        return json.dumps(value, separators=(",", ":"))
    return str(value)


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: example_vars.py <example folder name>", file=sys.stderr)
        return 2
    for key, value in example_vars(argv[0]).items():
        print("--var")
        print(f"{key}={as_cli_value(value)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
