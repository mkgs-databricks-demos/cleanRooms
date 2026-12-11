"""Session 02: hashing, retry, RunContext and LiveSnapshot (offline; fake WorkspaceClient)."""
from __future__ import annotations

import copy
import json
import pathlib
from datetime import datetime, timezone

import pytest
from databricks.sdk.errors import NotFound, PermissionDenied, TemporarilyUnavailable, TooManyRequests

from cleanroomsdk.context import RunContext, is_run_id, new_run_id
from cleanroomsdk.errors import ExitCode, RemoteError
from cleanroomsdk.room import LiveSnapshot
from cleanroomsdk.util.hashing import canonical_json, sha256_of
from cleanroomsdk.util.retry import backoff_delay, is_retryable, retry

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "live"


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text())


# --------------------------------------------------------------------------- fake client
class _Obj:
    """Stands in for an SDK dataclass: only ``as_dict()`` is used."""

    def __init__(self, d: dict):
        self._d = d

    def as_dict(self) -> dict:
        return copy.deepcopy(self._d)


class FakeWorkspaceClient:
    """Serves one recorded fixture. ``fail`` maps a call name to a list of exceptions raised first."""

    def __init__(self, fx: dict, fail: dict | None = None, grant_pages: list[dict] | None = None):
        self.fx = copy.deepcopy(fx)
        self.fail = {k: list(v) for k, v in (fail or {}).items()}
        self.grant_pages = grant_pages
        self.calls: list[str] = []
        outer = self

        class Rooms:
            def get(self, name):
                outer._hit("rooms.get")
                if outer.fx["room"] is None or outer.fx["room"]["name"] != name:
                    raise NotFound(f"Clean room {name} does not exist")
                return _Obj(outer.fx["room"])

        class Assets:
            def list(self, clean_room_name, page_token=None):
                outer._hit("assets.list")
                return iter([_Obj(a) for a in outer.fx["assets"]])

        class Rules:
            def list(self, clean_room_name, page_size=None, page_token=None):
                outer._hit("rules.list")
                return iter([_Obj(r) for r in outer.fx["rules"]])

        class Grants:
            def get(self, securable_type, full_name, page_token=None, **_):
                outer._hit("grants.get")
                assert securable_type == "CLEAN_ROOM"
                if outer.grant_pages is not None:
                    return _Obj(outer.grant_pages[int(page_token or 0)])
                return _Obj(outer.fx["grants"])

        self.clean_rooms = Rooms()
        self.clean_room_assets = Assets()
        self.clean_room_auto_approval_rules = Rules()
        self.grants = Grants()

    def _hit(self, name: str) -> None:
        self.calls.append(name)
        pending = self.fail.get(name)
        if pending:
            raise pending.pop(0)


NO_SLEEP = {"sleep": lambda s: None, "rand": lambda: 0.5}


def read(fx: dict, **kw) -> LiveSnapshot:
    return LiveSnapshot.read(FakeWorkspaceClient(fx, **kw), fx["room_name"], retry_opts=NO_SLEEP)


# --------------------------------------------------------------------------- hashing
def test_canonical_json_is_key_order_independent_and_compact():
    a = {"b": 1, "a": [1, {"y": 2, "x": 1}]}
    b = {"a": [1, {"x": 1, "y": 2}], "b": 1}
    assert canonical_json(a) == canonical_json(b) == '{"a":[1,{"x":1,"y":2}],"b":1}'
    assert sha256_of(a) == sha256_of(b)


def test_sha256_of_known_value_and_non_json_default():
    assert sha256_of("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert sha256_of(b"abc") == sha256_of("abc")
    dt = datetime(2026, 12, 9, tzinfo=timezone.utc)
    assert canonical_json({"t": dt}) == json.dumps({"t": str(dt)}, separators=(",", ":"))


# --------------------------------------------------------------------------- retry
def test_is_retryable_classification():
    assert is_retryable(TooManyRequests("slow down"))
    assert is_retryable(TemporarilyUnavailable("later"))
    assert is_retryable(PermissionDenied("no", error_code="TEMPORARILY_UNAVAILABLE"))
    http503 = RuntimeError("x")
    http503.status_code = 503
    assert is_retryable(http503)
    assert not is_retryable(PermissionDenied("no"))
    assert not is_retryable(NotFound("gone"))
    assert not is_retryable(ValueError("bug"))


def test_retry_backs_off_with_fake_clock_then_succeeds():
    slept: list[float] = []
    errors = [TooManyRequests("1"), TemporarilyUnavailable("2"), TooManyRequests("3")]

    def fn():
        if errors:
            raise errors.pop(0)
        return "ok"

    assert retry(fn, sleep=slept.append, rand=lambda: 0.5) == "ok"
    assert slept == [1.0, 2.0, 4.0]  # base**n, jitter neutral at rand=0.5


def test_retry_gives_up_after_attempts_and_never_retries_non_retryable():
    slept: list[float] = []
    calls = {"n": 0}

    def always_429():
        calls["n"] += 1
        raise TooManyRequests("no")

    with pytest.raises(TooManyRequests):
        retry(always_429, attempts=3, sleep=slept.append, rand=lambda: 0.5)
    assert calls["n"] == 3 and len(slept) == 2

    calls["n"] = 0

    def denied():
        calls["n"] += 1
        raise PermissionDenied("no")

    with pytest.raises(PermissionDenied):
        retry(denied, sleep=slept.append)
    assert calls["n"] == 1


def test_backoff_delay_is_capped_and_jittered():
    assert backoff_delay(10, rand=lambda: 0.5) == 32.0
    assert backoff_delay(3, jitter=0.2, rand=lambda: 1.0) == pytest.approx(8 * 1.2)
    assert backoff_delay(3, jitter=0.2, rand=lambda: 0.0) == pytest.approx(8 * 0.8)


# --------------------------------------------------------------------------- RunContext
def test_run_id_format_and_paths():
    rid = new_run_id(datetime(2026, 12, 9, 10, 15, 0, tzinfo=timezone.utc), token="1a2b3c")
    assert rid == "20261209T101500Z-1a2b3c" and is_run_id(rid)
    assert is_run_id(new_run_id())
    made = []
    ctx = RunContext(target="dev", catalog="hls_fde_dev", room="study_xyz", run_id=rid,
                     client_factory=lambda: made.append(1) or "client")
    root = "/Volumes/hls_fde_dev/cleanrooms/study_xyz"
    assert ctx.room_root == root
    assert ctx.run_dir == f"{root}/runs/{rid}"
    assert ctx.plans_path("p1") == f"{root}/plans/p1"
    assert ctx.approvals_path("p1") == "/Volumes/hls_fde_dev/cleanrooms/approvals/study_xyz/p1"
    assert ctx.evidence_path() == f"{root}/evidence/{rid}"
    assert ctx.kits_path("partner_a") == f"{root}/kits/partner_a"
    assert made == []  # client is lazy
    assert ctx.w == "client" and ctx.w == "client" and made == [1]
    with pytest.raises(ValueError):
        RunContext(target="dev", catalog="a/b", room="r")
    with pytest.raises(ValueError):
        ctx.plans_path("../x")


# --------------------------------------------------------------------------- LiveSnapshot
def test_absent_room_gives_none_and_skips_other_reads():
    fake = FakeWorkspaceClient(fixture("absent_room"))
    snap = LiveSnapshot.read(fake, "crsdk_fixture_absent", retry_opts=NO_SLEEP)
    assert snap.room is None and not snap.exists
    assert snap.assets == [] and snap.rules == [] and snap.grants == [] and snap.output_catalog is None
    assert fake.calls == ["rooms.get"]


def test_empty_active_room_strips_volatile_fields_and_keeps_creator():
    snap = read(fixture("empty_active_room"))
    assert snap.exists
    for volatile in ("created_at", "updated_at", "status"):
        assert volatile not in snap.room
    remote = snap.room["remote_detailed_info"]
    assert remote["creator"]["collaborator_alias"] == "creator"
    assert remote["central_clean_room_id"] == "8da55ffb-a9e5-4e8d-af68-b4297cc7bdfd"
    assert [c["collaborator_alias"] for c in remote["collaborators"]] == ["creator", "partner_self"]
    assert snap.assets == snap.rules == snap.grants == [] and snap.output_catalog is None


def test_full_room_normalization():
    snap = read(fixture("room_with_assets"))
    assert [(a["asset_type"], a["name"]) for a in snap.assets] == [
        ("NOTEBOOK_FILE", "overlap.ipynb"), ("TABLE", "creator.study.members")]
    assert all("added_at" not in a for a in snap.assets)
    nb = snap.assets[0]["notebook"]
    assert nb["etag"].startswith("9937883a") and nb["runner_collaborator_aliases"] == ["creator", "partner_self"]
    assert snap.assets[0]["status"] == "ACTIVE"
    assert snap.assets[1]["table_local_details"]["local_name"] == "hls_fde_dev.study.members"
    assert len(snap.rules) == 1 and "created_at" not in snap.rules[0]
    assert snap.grants == [
        {"principal": "account users", "privileges": ["BROWSE"]},
        {"principal": "cr_runners_dev", "privileges": ["BROWSE", "EXECUTE_CLEAN_ROOM_TASK"]},
    ]
    assert snap.output_catalog == {"catalog_name": "crsdk_fixture_full_output", "status": "CREATED"}
    assert "output_catalog" not in snap.room


def test_unchanged_reread_gives_identical_hash():
    fx = fixture("room_with_assets")
    assert read(fx).sha256() == read(fx).sha256()
    for name in ("absent_room", "empty_active_room"):
        assert read(fixture(name)).sha256() == read(fixture(name)).sha256()


def test_volatile_and_ordering_changes_do_not_change_hash():
    fx = fixture("room_with_assets")
    base = read(fx).sha256()
    fx2 = copy.deepcopy(fx)
    fx2["room"]["updated_at"] += 99_000
    fx2["room"]["created_at"] += 1
    fx2["room"]["status"] = "PROVISIONING"
    for a in fx2["assets"]:
        a["added_at"] += 5
    fx2["rules"][0]["created_at"] += 7
    fx2["assets"].reverse()
    fx2["grants"]["privilege_assignments"].reverse()
    fx2["grants"]["privilege_assignments"][1]["privileges"].reverse()
    fx2["room"]["remote_detailed_info"]["collaborators"].reverse()
    assert read(fx2).sha256() == base


@pytest.mark.parametrize("mutate", [
    lambda fx: fx["assets"][0]["notebook"].__setitem__("etag", "f" * 64),
    lambda fx: fx["assets"][1].__setitem__("status", "PERMISSION_DENIED"),
    lambda fx: fx["grants"]["privilege_assignments"][0]["privileges"].append("MODIFY_CLEAN_ROOM"),
    lambda fx: fx["rules"].clear(),
    lambda fx: fx["room"]["output_catalog"].__setitem__("status", "NOT_CREATED"),
    lambda fx: fx["room"]["remote_detailed_info"].__setitem__("central_clean_room_id", "new-id"),
], ids=["asset_etag", "asset_status", "grant", "rule_removed", "output_catalog", "recreated_room"])
def test_real_changes_change_hash(mutate):
    fx = fixture("room_with_assets")
    base = read(fx).sha256()
    fx2 = copy.deepcopy(fx)
    mutate(fx2)
    assert read(fx2).sha256() != base


def test_to_dict_from_dict_round_trip_is_stable():
    snap = read(fixture("room_with_assets"))
    d = json.loads(json.dumps(snap.to_dict()))
    again = LiveSnapshot.from_dict(d)
    assert again == snap and again.sha256() == snap.sha256()
    assert LiveSnapshot.from_dict(LiveSnapshot(room=None).to_dict()) == LiveSnapshot(room=None)
    with pytest.raises(ValueError):
        LiveSnapshot.from_dict({**d, "version": 99})


def test_snapshot_is_frozen():
    snap = read(fixture("empty_active_room"))
    with pytest.raises(Exception):
        snap.room = None  # type: ignore[misc]


def test_read_retries_transient_errors_and_follows_grant_pages():
    fx = fixture("room_with_assets")
    pages = [
        {"privilege_assignments": fx["grants"]["privilege_assignments"][:1], "next_page_token": "1"},
        {"privilege_assignments": fx["grants"]["privilege_assignments"][1:]},
    ]
    fake = FakeWorkspaceClient(fx, fail={"rooms.get": [TooManyRequests("a")], "assets.list": [TemporarilyUnavailable("b")]},
                               grant_pages=pages)
    snap = LiveSnapshot.read(fake, fx["room_name"], retry_opts=NO_SLEEP)
    assert snap.sha256() == read(fx).sha256()
    assert fake.calls.count("rooms.get") == 2 and fake.calls.count("grants.get") == 2


def test_persistent_remote_error_maps_to_exit_40_and_others_propagate():
    fx = fixture("room_with_assets")
    fake = FakeWorkspaceClient(fx, fail={"rules.list": [TooManyRequests(str(i)) for i in range(5)]})
    with pytest.raises(RemoteError) as ei:
        LiveSnapshot.read(fake, fx["room_name"], retry_opts=NO_SLEEP)
    assert ei.value.exit_code == ExitCode.REMOTE
    fake = FakeWorkspaceClient(fx, fail={"grants.get": [PermissionDenied("no MANAGE")]})
    with pytest.raises(PermissionDenied):
        LiveSnapshot.read(fake, fx["room_name"], retry_opts=NO_SLEEP)
