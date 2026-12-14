# demo_oq seed data

Everything the `examples/demo_oq` room shares, created from files in this folder. Each side runs its own seed in its own workspace and metastore before the room is created (creator) or joined (partner). All data is synthetic and non-personal.

| File | Side | Creates |
|---|---|---|
| `creator_seed` (notebook) + `creator_seed.sql` | creator | `<catalog>.study.cohort` (1,000 rows), view `<catalog>.study.cohort_summary` (cells of 11 or more), volumes `<catalog>.study.files` and `<catalog>.study.jars`, and the files in `seed_files.json` |
| `seed_files.json` | creator | The list of files to copy: `data/site_reference.csv`, `data/lab_reference_ranges.csv` into `study.files`; `jars/crsdk-spike-udf-1.0.0.jar` into `study.jars` (a copy of the JAR built in `spikes/udf`; its sha256 must equal the `jar_udfs` pin in `../cleanroom.yml`); `jars/crsdk-cohort-stats-1.0.0.jar` into `study.jars` (the `cohort_stats` JAR analysis, built by `../jar_analysis/build.sh`; pinned here, since the manifest has no sha256 field for JAR analyses) |
| `partner_a_seed.sql` | partner_a | `<catalog>.study.reference_features` (20 rows, `rand(42)`) |

Names matter: in the room, each collaborator's catalog is replaced by its alias, so the notebooks read `creator.study.*` and `partner_a.study.reference_features`. Keep the schema `study` and the table and volume names. The catalog can be any catalog you can write to.

## Creator

1. Open `creator_seed` from this folder in a Git folder of the repository (it reads its files from the same folder).
2. Set `catalog` (an existing catalog) and run it with `dry_run=true`; check the printed plan.
3. Run it again with `dry_run=false`. Existing objects are kept; a file that exists with different content stops the run.
4. Create the room from `../cleanroom.yml` with `--catalog <catalog>` (see the repository README).

## Partner (`partner_a`)

1. In your own workspace, open a SQL editor (or import `partner_a_seed.sql` as a SQL file) and run `partner_a_seed.sql`; enter your catalog when asked for `catalog`. The last query shows `feature_rows = 20`.
2. There is no invitation to accept: once the creator names your sharing identifier, the room appears under Catalog > Clean Rooms. Add `<catalog>.study.reference_features` as a data asset, keeping its default name. With the collaborator kit, it is the asset in `../partner_a.collaborator.yml`; the kit notebook loads manifests without `--var` values, so use `../live/partner_a.live.collaborator.yml` (or `partner_a.rehearsal.collaborator.yml`) there. Step by step: [docs/demo/LIVE_SCRIPT.md](../../../docs/demo/LIVE_SCRIPT.md).
3. Wait until the asset is Active before running `overlap`.

The same seed is used for the creator's own same-metastore test partner: run `partner_a_seed.sql` with the same catalog as the creator seed.

## Checks

`tests/unit/test_demo_oq_seed.py` fails if a table, view, volume or file that the demo_oq manifests or notebooks reference is not created by a seed here, or if the JAR does not match its pin.
