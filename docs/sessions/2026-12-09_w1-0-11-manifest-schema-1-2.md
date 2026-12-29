# Wave 1-0 · Session 11: Manifest schema 1.2 (principals, approvers, outputs)

Matthew Giglia | Field Engineering · 2026-12-09 · build job `<job-id>`, run `<run-id>` · branch `mg-clean-rooms-sdk-build` · mode `edit`

## Scope
Schema 1.2 for D3/D4: `clean_room.owners` and `approval.approvers` principal lists (no groups), `output_catalog` default `<room>_output`, `copy_outputs_to` as `catalog.schema`, rules A16–A18, the collaborator manifest subset, and a runnable `examples/two_party_approval` for the dev workspace. A01–A15 unchanged.

## Changes
* `schema/cleanroom.schema.json`: `schema_version` enum adds `1.2` (`x-schema-version` 1.2). Root `allOf`: 1.0/1.1 require `clean_room.owner_group` and forbid `owners`; 1.2 requires `owners` (non-empty, unique principals) and forbids `owner_group`. New `approval.approvers`, top-level `policies.{dev,tst,uat,prd}` (approval overrides), `$defs` `var_ref`, `principal`, `approval_overrides`. `regulated`, `expected_compliance_standards`, collaborator `global_metastore_id` and `email` also accept a whole `${var.*}` placeholder (checked again after resolution).
* `schema/cleanroom.collaborator.schema.json` (new): `schema_version`, `room_name`, `alias`, `assets[]` and grant principals (`$ref` into the manifest schema `$defs`), `grants[]`, `output_catalog`.
* `loader.py`: `load_schema(name)`, a `referencing` registry for the cross-schema `$ref`, `schema_errors(doc, schema)`, shared `_read_resolved`, new `load_collaborator_manifest(path, vars, *, env, catalog)`. Whole-string variables whose text is a JSON literal (`true`, `false`, `null`, `[...]`, `{...}`) are decoded, so CLI `--var regulated=false` / `--var expected_compliance_standards=[]` work. `${room_name}` also resolves from a collaborator manifest's `room_name`.
* `model.py`: `ResolvedManifest.owners`, `.approvers` (tuples), `.owner` property (= `owners[0]`), `output_catalog: str` (default `<name>_output`), `deprecations`, `principals_by_role()` (owners, approvers, runners = EXECUTE CLEAN ROOM TASK, reviewers = MODIFY CLEAN ROOM, browsers = BROWSE). `owner_group` field removed (replaced, per plan); 1.1 `owner_group` maps to `owners = (owner_group,)`. `resolve_policy(d, env)`: built-in target defaults, then `approval`, then `policies.<env>`. New `CollaboratorManifest` (output catalog default `<room_name>_<alias>_output`, so a same-metastore self-invite does not collide with the creator's).
* `rules.py`: A01 deprecation warning (non-blocking) for `owner_group`; A16 (required policy needs approvers: error; separation of duties with only the sole owner approving: warning); A17 (output_catalog plain name: no dots, spaces, `/`, backticks); A18 (`copy_outputs_to` exactly `catalog.schema`). A01–A15 bodies and messages unchanged.
* `__init__.py`: exports `load_collaborator_manifest`, `CollaboratorManifest`.
* Examples: `two_party_approval/cleanroom.yml` migrated to 1.2 with `${var.*}` owners/approvers/grant principals, partner GMID/workspace/email, `regulated` and `expected_compliance_standards`; `output_catalog` omitted (default); `policies` dev `required: false`, prd `required: true, separation_of_duties: true`. New `analyses/overlap.ipynb` (SQL, environment 4, widgets `min_cell_size`=11, `cr_output_catalog`, `cr_output_schema`; reads `creator.study.cohort_summary` + `partner_a.study.reference_features`, drops cells below `min_cell_size`, writes `overlap_counts` via `IDENTIFIER(:cr_output_catalog || '.' || :cr_output_schema || '.overlap_counts')`). New `partner_a.collaborator.yml`. `packaged_jar_provider/cleanroom.yml` migrated to 1.2 with fictitious principals (no new variables, so `tests/unit/test_cli.py` still passes with conftest VARS). `examples/README.md`: schema 1.2 summary, dev-variables table (the dev metastore `<sharing-identifier>`, workspace `<workspace-id>`) and the validate commands.
* Tests: `test_schema.py` (both schemas valid, version 1.2, 11 new negative manifest cases, 1.1 document valid, collaborator positive + 7 negative cases, `overlap.ipynb` nbformat + in-room-names check); `test_loader_rules.py` (module `load` fixture adds the two-party dev variables, examples on dev and prd, typed CLI-style vars, policy resolution per target, 1.1 back-compat with deprecation, 1.2 rejects `owner_group` / requires `owners`, `principals_by_role`, A16/A17/A18 pass and fail, collaborator loader + errors). The A11 schema negative case moved to `packaged_jar_provider` (two-party `regulated` is now a variable).

## Decisions
* The `owner_group` deprecation is reported as an **A01 warning** (schema/loading concern) rather than a new rule code.
* Per-target approval comes from a `policies` block (plan option 1). Per-target variables were not usable because `cleanroomsdk validate --var` passes text; the loader's JSON-literal decoding covers the remaining typed variables.
* `owners`/`approvers` are tuples (the plan says `list[str]`), consistent with the frozen dataclass's other collections.
* The example keeps alias `partner_a` (plan 11 and plan 09 `<room>_partner_a`); D5 mentions `partner_self` from the spike rooms only.
* `overlap.ipynb`: the dev workspace data has no shared patient key between `cohort_summary` (region, sex, n) and `reference_features` (feature_id, feature_name, weight), so the output is the creator's released cells with partner feature totals, not a key-level overlap.

## Checks
| Check | Result |
|---|---|
| `python -B -m pytest -q tests/unit` (copy in /tmp) | pass, 92 tests |
| `scripts/run_tests.sh` (session 01, from build_root) | pass, 105 tests, exit 0 |
| `cleanroomsdk validate` both examples, `-t dev` and `-t prd`, README dev variables, `--catalog `<catalog>`` | pass, exit 0 (prd two-party: expected A16 self-approval warning, non-blocking) |
| A 1.1 manifest with `owner_group` validates with a deprecation warning | pass (`test_v11_owner_group_still_loads_with_deprecation`) |
| `overlap.ipynb` valid nbformat (`nbformat.validate`), only `creator.*` / `partner_a.*` + `cr_output_*` / `min_cell_size` | pass |
| `bundle validate` | skipped: no bundle YAML touched |

## Notes for other sessions
* 03/04/05/12/14: use `m.owners`, `m.owner`, `m.approvers`, `m.output_catalog` (always a string), `m.principals_by_role()`, `load_collaborator_manifest`, `CollaboratorManifest`. `owner_group` no longer exists on `ResolvedManifest`.
* 05 (grants): `owners[1:]` need `MANAGE`. On dev every role variable is the same user as the owner, so grant changes should skip or de-duplicate grants to the room owner.
* 08 (CLI): the `validate` help text still says "rules A01–A15"; it is A01–A18 now.
* `packaged_jar_provider` references `./analyses/score_cohort.ipynb`, which does not exist (out of this session's scope; that example is validate-only).
* `skills/cleanroomsdk-builder/SKILL.md` still says "use the `cr_*_<env>` groups" (pre-D3).

## Files modified
`src/cleanroomsdk/manifest/{schema/cleanroom.schema.json, schema/cleanroom.collaborator.schema.json (new), model.py, loader.py, rules.py, __init__.py}`, `examples/{README.md, two_party_approval/cleanroom.yml, two_party_approval/partner_a.collaborator.yml (new), two_party_approval/analyses/overlap.ipynb (new), packaged_jar_provider/cleanroom.yml}`, `tests/unit/{test_schema.py, test_loader_rules.py}`.
