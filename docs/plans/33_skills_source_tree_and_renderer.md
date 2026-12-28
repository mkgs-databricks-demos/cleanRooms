# Session 33: Skills source tree and renderer

**Build 3, wave 3-1 · mode: edit · depends on: — · owned paths: `src/cleanroomsdk/skills/**` (except `publish.py`), `skills/templates/**`, `tests/unit/test_skills_render*.py`**

## Why
The existing `skills/cleanroom-operator/SKILL.md` hard-codes the dev environment (for example the `hls_fde_dev` catalog). Published skills must work in any catalog and deployment (L200-G principle 4).

## Work
1. Move published skills to `skills/templates/<skill>/` (`SKILL.md` plus text scripts and references). Keep `skills/cleanroomsdk-builder/` as a development-only skill outside `templates/`.
2. `cleanroomsdk.skills.render(template_dir, inputs) -> {relative_path: text}` using the placeholders in L200-G (`{{catalog}}`, `{{skills_fqn}}`, `{{deploy_job_id}}`, ...). Fail on unfilled placeholders, unknown placeholders, and values that look like secrets.
3. Write `skill_manifest.json` into each rendered skill: SDK version, wheel sha256, source commit, render inputs, sha256 of every file.
4. `validate_skill(files)`: text-only (UTF-8, no NUL bytes), at most 50 files or folders, at most 3 folders deep, front matter with `name` equal to the folder and a `description`, skill id format, total size limit.
5. `cleanroomsdk skills render --out DIR [--input K=V ...]` for local review.
6. Ship the templates in the wheel (pyproject `artifacts` patterns, as the kit templates are).
7. Port `tests/unit/test_operator_skill.py` checks (allowed commands, forbidden API patterns) to run on rendered output for every skill.

## Done when
* Rendering every template with fixture inputs passes `validate_skill`; a missing input fails with the placeholder name; the wheel contains the templates.
* `run_tests.sh` passes.
