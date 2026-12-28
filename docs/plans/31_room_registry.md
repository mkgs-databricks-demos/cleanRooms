# Session 31: Room registry and recorded inputs

**Build 3, wave 3-1 · mode: edit · depends on: — · owned paths: `src/cleanroomsdk/registry/**`, `src/cleanroomsdk/room/apply.py` (registry write only), `src/cleanroomsdk/cli.py` (register `rooms`), `tests/unit/test_registry*.py`**

## Why
The Sunday status check (2026-12-13) found that the variables each room was created with are not stored anywhere. The primary and two-party demo rooms had to be reconstructed from the spare's deploy-job parameters, and their `manifest_sha256` did not match. A skill must be able to say "status of the demo room" without anyone retyping `--var` values.

## Work
1. On every successful `apply`, write `registry/<room>.json` to the state volume (`/Volumes/<catalog>/cleanrooms/registry/`): room name, manifest path and sha256, source commit if known, target, catalog, resolved non-secret variables, plan id, apply run id, created/updated times, SDK version.
2. Mirror the same record into a Delta table `<catalog>.cleanrooms.room_registry` (one row per room, merged by room name, history kept by Delta).
3. `cleanroomsdk rooms list|show --room R [--json]`.
4. `status`, `evidence`, `verify`, `run-notebook` and `copy-out` accept `--room R` alone and load manifest, target, catalog and variables from the registry. Explicit flags still override.
5. `cleanroomsdk rooms register --room R -m M --var ...` for rooms created before Build 3. It refuses unless the given inputs reproduce the room's last plan `manifest_sha256`, and only writes the registry (never the room).
6. Never store secrets: reject variable names matching `token|secret|password|key` and values that look like tokens.

## Done when
* Unit tests: write/read/merge, override precedence, secret rejection, `register` refuses on a hash mismatch.
* `run_tests.sh` passes.

## Owner step after merge
* Register `crsdk_demo_20261213`, `crsdk_demo_20261212_spare` and `crsdk_demo_20261213_twoparty`. Finding inputs that reproduce the primary and two-party hashes is part of this step (the principal variables are the likely difference).
