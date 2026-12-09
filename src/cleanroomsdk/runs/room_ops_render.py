"""Render Bundle 2 (``bundles/room_ops``) job resources from a manifest's ``jobs[]`` (L300 §5).

One job per ``jobs[]`` entry, key ``cr_run_<notebook>``:

1. ``verify_jars_<notebook>`` (only for notebooks with ``jar_udfs``): ``cleanroomsdk run-notebook
   --verify-jars-only`` re-runs P09 before every run (§5.1, spike f).
2. ``run_<notebook>``: ``clean_rooms_notebook_task``; with ``pin_etag`` (default true) the etag is the
   bundle variable ``<notebook>_etag``, which has no default outside ``dev`` so a regulated target
   cannot deploy an unpinned job.
3. ``copy_out`` (only with ``copy_outputs_to``): ``cleanroomsdk copy-out`` fed by
   ``{{tasks.run_<notebook>.output.catalog_name}}`` / ``schema_name``.

JAR analyses have no Jobs task type, so a ``jobs[]`` entry naming one (or anything that is not a
notebook asset) is skipped and reported. Output is pure and deterministic.

Regenerate the committed example::

    python -m cleanroomsdk.runs.room_ops_render -m examples/two_party_approval/cleanroom.yml \\
        --catalog hls_fde_dev --var room_name=example -o bundles/room_ops/resources/two_party_approval.jobs.yml
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from typing import Any, Mapping

import yaml

from ..builders import notebook_name
from ..manifest.model import ResolvedManifest

ENV_KEY = "cleanroomsdk"


@dataclass
class RenderResult:
    resources: dict
    etag_variables: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _bundle_catalog(value: str, catalog: str | None) -> str:
    """``hls_fde_dev.study_results`` -> ``${var.catalog}.study_results`` when it uses the render catalog."""
    if catalog and value.startswith(catalog + "."):
        return "${var.catalog}." + value[len(catalog) + 1:]
    return value


def etag_variable(notebook: str) -> str:
    return f"{notebook}_etag"


def _wheel_task(key: str, params: list[str], depends_on: str | None) -> dict:
    t: dict[str, Any] = {"task_key": key}
    if depends_on:
        t["depends_on"] = [{"task_key": depends_on}]
    t["environment_key"] = ENV_KEY
    t["python_wheel_task"] = {"package_name": "cleanroomsdk", "entry_point": "cleanroomsdk", "parameters": params}
    return t


def render_room_ops(m: ResolvedManifest, *, catalog: str | None = None) -> RenderResult:
    notebooks = {notebook_name(a.path): a for a in m.assets if a.type == "notebook" and a.path}
    jar_analyses = {a.name or notebook_name(a.path or "") for a in m.assets if a.type == "jar_analysis"}
    out = RenderResult(resources={"variables": {}, "resources": {"jobs": {}}})
    variables = out.resources["variables"]
    jobs = out.resources["resources"]["jobs"]
    for i, j in enumerate(m.jobs):
        nb = j["notebook"]
        if nb in jar_analyses:
            out.skipped.append(f"jobs[{i}] '{nb}': JAR analysis, no Jobs task type (run from the UI)")
            continue
        asset = notebooks.get(nb)
        if asset is None:
            out.skipped.append(f"jobs[{i}] '{nb}': not a notebook asset of this manifest")
            continue
        run_key = f"run_{nb}"
        tasks: list[dict] = []
        prev: str | None = None
        if asset.jar_udfs:
            prev = f"verify_jars_{nb}"
            tasks.append(_wheel_task(prev, [
                "run-notebook", "--room", "${var.room_name}", "--notebook", nb, "--verify-jars-only",
                "--manifest", "${var.room_manifest}", "--target", "${bundle.target}", "--catalog", "${var.catalog}"], None))
        nb_task: dict[str, Any] = {"clean_room_name": "${var.room_name}", "notebook_name": nb}
        pinned = bool(j.get("pin_etag", True))
        if pinned:
            nb_task["etag"] = "${var." + etag_variable(nb) + "}"
            out.etag_variables.append(etag_variable(nb))
            variables[etag_variable(nb)] = {"description": f"Approved etag of notebook '{nb}' (pin_etag); "
                                                           "no default: set it per target"}
        if j.get("parameters"):
            nb_task["notebook_base_parameters"] = {str(k): str(v) for k, v in sorted(j["parameters"].items())}
        run_task: dict[str, Any] = {"task_key": run_key}
        if prev:
            run_task["depends_on"] = [{"task_key": prev}]
        run_task["clean_rooms_notebook_task"] = nb_task
        tasks.append(run_task)
        if j.get("copy_outputs_to"):
            params = ["copy-out", "--room", "${var.room_name}",
                      "--from-catalog", "{{tasks." + run_key + ".output.catalog_name}}",
                      "--from-schema", "{{tasks." + run_key + ".output.schema_name}}",
                      "--to", _bundle_catalog(j["copy_outputs_to"], catalog),
                      "--target", "${bundle.target}", "--run-id", "{{job.run_id}}"]
            if pinned:
                params += ["--etag", "${var." + etag_variable(nb) + "}"]
            tasks.append(_wheel_task("copy_out", params, run_key))
        job: dict[str, Any] = {"name": "cr-${var.room_name}-" + nb,
                               "tags": {"cleanroomsdk_room": "${var.room_name}", "cleanroomsdk_notebook": nb}}
        if j.get("schedule"):
            job["schedule"] = {"quartz_cron_expression": j["schedule"], "timezone_id": "UTC"}
        if any("python_wheel_task" in t for t in tasks):
            job["environments"] = [{"environment_key": ENV_KEY,
                                    "spec": {"environment_version": "4", "dependencies": ["${var.cleanroomsdk_wheel}"]}}]
        job["tasks"] = tasks
        jobs[f"cr_run_{nb}"] = job
    if not variables:
        del out.resources["variables"]
    return out


def render_room_ops_yaml(m: ResolvedManifest, *, catalog: str | None = None, example: str = "") -> str:
    r = render_room_ops(m, catalog=catalog)
    head = ["# Generated by cleanroomsdk.runs.room_ops_render - do not edit by hand."]
    if example:
        head.append(f"# Source manifest: {example}")
    if r.etag_variables:
        head.append("# Pinned etag variables (set per target): " + ", ".join(r.etag_variables))
    for s in r.skipped:
        head.append(f"# skipped {s}")
    return "\n".join(head) + "\n" + yaml.safe_dump(r.resources, sort_keys=False, default_flow_style=False, width=120)


def _parse_vars(pairs: list[str]) -> dict:
    out: dict[str, Any] = {}
    for p in pairs or []:
        k, sep, v = p.partition("=")
        if not sep:
            raise SystemExit(f"--var expects key=value, got '{p}'")
        out[k] = v
    return out


def main(argv: list[str] | None = None) -> int:
    from ..manifest import load_manifest

    p = argparse.ArgumentParser(prog="python -m cleanroomsdk.runs.room_ops_render")
    p.add_argument("--manifest", "-m", required=True)
    p.add_argument("--target", "-t", default="dev")
    p.add_argument("--catalog", required=True)
    p.add_argument("--var", action="append", default=[])
    p.add_argument("--output", "-o")
    a = p.parse_args(argv)
    m = load_manifest(a.manifest, _parse_vars(a.var), env=a.target, catalog=a.catalog, check_schema=False)
    text = render_room_ops_yaml(m, catalog=a.catalog, example=a.manifest)
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
