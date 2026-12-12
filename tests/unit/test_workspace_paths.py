"""Notebook path resolution: a manifest's ``x.ipynb`` may be a FILE at ``x.ipynb`` or a NOTEBOOK at ``x``.

Regression for integration run 222268218481498: after a Git folder pull re-materialized
``examples/two_party_approval/analyses/overlap.ipynb`` as a NOTEBOOK at ``.../overlap``, apply failed with
"Path (.../overlap.ipynb) doesn't exist" (exit 50).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from databricks.sdk.errors import NotFound
from databricks.sdk.service.workspace import ObjectType

from cleanroomsdk.room.apply import _default_exporter
from cleanroomsdk.util.workspace_paths import notebook_path_candidates, resolve_notebook

NB = "/Workspace/Users/u@example.com/repo/examples/x/analyses/overlap"


class FakeWorkspace:
    def __init__(self, objects: dict[str, ObjectType]):
        self.objects = objects
        self.exported: list[tuple[str, str]] = []
        self.imported: list[str] = []
        self.deleted: list[str] = []

    def get_status(self, path):
        if path not in self.objects:
            raise NotFound(f"Path ({path}) doesn't exist.")
        return SimpleNamespace(object_type=self.objects[path], path=path)

    def export(self, path, format):
        if path not in self.objects:
            raise NotFound(f"Path ({path}) doesn't exist.")
        self.exported.append((path, format.value))
        return SimpleNamespace(content=f"B64:{path}:{format.value}")

    def mkdirs(self, path):
        pass

    def import_(self, path, content, format, overwrite):
        self.objects[path] = ObjectType.NOTEBOOK
        self.imported.append(path)

    def delete(self, path):
        self.objects.pop(path, None)
        self.deleted.append(path)


def make_w(objects):
    return SimpleNamespace(workspace=FakeWorkspace(objects),
                           current_user=SimpleNamespace(me=lambda: SimpleNamespace(user_name="u@example.com")))


@pytest.mark.parametrize("path, expected", [
    (f"{NB}.ipynb", [f"{NB}.ipynb", NB]),
    (f"{NB}.py", [f"{NB}.py", NB]),
    (NB, [NB]),
    ("/a/b.txt", ["/a/b.txt"]),
])
def test_candidates(path, expected):
    assert notebook_path_candidates(path) == expected


def test_resolve_prefers_path_as_given():
    w = make_w({f"{NB}.ipynb": ObjectType.FILE, NB: ObjectType.NOTEBOOK})
    assert resolve_notebook(w, f"{NB}.ipynb")[0] == f"{NB}.ipynb"


def test_resolve_falls_back_to_notebook_without_extension():
    w = make_w({NB: ObjectType.NOTEBOOK})
    path, status = resolve_notebook(w, f"{NB}.ipynb")
    assert path == NB and status.object_type == ObjectType.NOTEBOOK


def test_resolve_missing_raises_for_the_manifest_path():
    with pytest.raises(NotFound, match=r"overlap\.ipynb"):
        resolve_notebook(make_w({}), f"{NB}.ipynb")


def test_exporter_exports_notebook_object_when_manifest_names_ipynb():
    w = make_w({NB: ObjectType.NOTEBOOK})
    out = _default_exporter(w)(f"{NB}.ipynb")
    assert out == f"B64:{NB}:HTML"
    assert w.workspace.imported == []  # a NOTEBOOK object exports directly, no temp import


def test_exporter_still_converts_raw_ipynb_file():
    w = make_w({f"{NB}.ipynb": ObjectType.FILE})
    out = _default_exporter(w)(f"{NB}.ipynb")
    tmp = "/Users/u@example.com/.cleanroomsdk_apply/overlap"
    assert w.workspace.imported == [tmp] and w.workspace.deleted == [tmp]
    assert out == f"B64:{tmp}:HTML"


def test_partner_readability_accepts_notebook_without_extension():
    from cleanroomsdk.kit.partner import _asset_readable

    m = SimpleNamespace(source=f"{NB.rsplit('/analyses', 1)[0]}/cleanroom.yml")
    a = SimpleNamespace(type="notebook", path="./analyses/overlap.ipynb")
    assert _asset_readable(make_w({NB: ObjectType.NOTEBOOK}), m, a) is None
    assert "NotFound" in (_asset_readable(make_w({}), m, a) or "")
