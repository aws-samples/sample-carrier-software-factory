"""#579: the release of a repository's copy of the factory, next to the gateway's.

The copy's ``PACKAGE`` names its release on its ``tag`` line. A step run keeps it from its
verified checkout (``ee_needs_you.remember_repo_facts``); until one has, the gateway reads that
one file at the head of the default branch, and keeps the answer. When the copy is behind, the
setup check warns with the phrase (which ``carrier upgrade`` prints), the repository's page shows
both releases, and the design chat and a route's refusal say why.
"""

from __future__ import annotations

import os

import pytest

from kirocrew_ee.issue_radar.backend import ee_copy_release, ee_needs_you, ee_steps

from .test_ee_setup_routes import HOST, _setup_stand, gw, run  # noqa: F401 - gw is a fixture

RECORD = "package 0123456789abcdef\ntag v0.2.8\nfile 0123456789abcdef0123456789abcdef01234567 fcore.py\n"
#: factory.yml that gates .kcfactory/, so the checkout's copy is read from there (ee_layout).
GATED = "gate_paths:\n  - .kcfactory/**\ntiers:\n  T1: {label: T1}\n"


@pytest.fixture
def data(tmp_path, monkeypatch):
    d = tmp_path / "app-data"
    d.mkdir()
    monkeypatch.setattr(ee_steps, "_data_dir", lambda: d)
    ee_copy_release._reset()
    yield d
    ee_copy_release._reset()


def _checkout(root, record: str | None = RECORD):
    wt = root / "wt"
    (wt / ".kcfactory").mkdir(parents=True)
    (wt / "factory.yml").write_text(GATED)
    (wt / ".kcfactory" / "fcore.py").write_text("# the factory\n")
    (wt / ".kcfactory" / "factory-merger.py").write_text("KNOWS_ROUTE_LOCK = 2\n")
    if record is not None:
        (wt / ".kcfactory" / "PACKAGE").write_text(record)
    return wt


def test_the_record_names_the_copys_release(tmp_path):
    wt = _checkout(tmp_path)
    assert ee_copy_release.record_of_checkout(wt, ".kcfactory") == {"record": "ok", "tag": "v0.2.8"}
    (wt / ".kcfactory" / "PACKAGE").write_text("package 0123456789abcdef\n")
    assert ee_copy_release.record_of_checkout(wt, ".kcfactory") == {"record": "ok", "tag": None}
    (wt / ".kcfactory" / "PACKAGE").unlink()
    assert ee_copy_release.record_of_checkout(wt, ".kcfactory") == {"record": "absent", "tag": None}
    # A link out of the checkout is no record to read.
    (tmp_path / "outside").write_text(RECORD)
    os.symlink(tmp_path / "outside", wt / ".kcfactory" / "PACKAGE")
    assert ee_copy_release.record_of_checkout(wt, ".kcfactory") == {"record": "absent", "tag": None}


@pytest.mark.parametrize(("copy", "gateway", "late"), [
    ("v0.2.8", "v0.3.0", True), ("v0.2.10", "v0.2.9", False), ("v0.3.0", "v0.3.0", False),
    ("v0.3.1", "v0.3.0", False),  # a newer copy is not behind
    (None, "v0.3.0", True),  # a record with no tag line came before tags were written
    ("stand-0123456789ab", "v0.3.0", True), ("v0.2.8", None, False),
])
def test_behind_compares_two_releases(copy, gateway, late):
    assert ee_copy_release.is_behind(copy, gateway) is late


def test_a_step_run_keeps_the_copys_release(tmp_path, data):
    wt = _checkout(tmp_path)
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.copy_facts("storefront") == {"record": "ok", "tag": "v0.2.8"}
    (wt / ".kcfactory" / "PACKAGE").unlink()
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.copy_facts("storefront") == {"record": "absent", "tag": None}
    # Facts a release before #579 wrote have no copy: not known, so the gateway reads the file.
    ee_needs_you._keep_facts("other", {"version": 1, "factory": {"config": "ok", "merger": "ok"}})
    assert ee_needs_you.copy_facts("other") is None


def test_behind_names_both_releases_and_the_phrase(tmp_path, data, monkeypatch):
    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: "v0.3.0")
    ee_needs_you.remember_repo_facts("storefront", "main", _checkout(tmp_path))
    late = ee_copy_release.behind("storefront", "northwind/storefront", kept=True)
    assert late == {
        "copy": "v0.2.8", "gateway": "v0.3.0", "phrase": "finish the upgrade on northwind/storefront",
        "sentence": "The factory's copy in northwind/storefront is v0.2.8; this gateway runs v0.3.0. Say "
                    "\"finish the upgrade on northwind/storefront\" in this gateway's chat.",
        "first": "This repository's copy of the factory is v0.2.8; this gateway runs v0.3.0, and the order of a "
                 "design's steps and routes need the copy at v0.3.0: finish the upgrade first (\"finish the "
                 "upgrade on northwind/storefront\").",
    }
    # At the release, with no release of its own, or with no copy of the factory: nothing is said.
    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: "v0.2.8")
    assert ee_copy_release.behind("storefront", "northwind/storefront", kept=True) is None
    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: None)
    assert ee_copy_release.behind("storefront", "northwind/storefront", kept=True) is None
    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: "v0.3.0")
    monkeypatch.setattr(ee_needs_you, "factory_files", lambda _b: {"config": "absent", "merger": "absent"})
    assert ee_copy_release.behind("storefront", "northwind/storefront", kept=True) is None


def test_without_a_kept_release_the_file_is_read_once_and_kept(data, monkeypatch):
    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: "v0.3.0")
    reads = []

    def read(binding, role, path, *, max_bytes, busy_wait):
        reads.append((binding, role, path, busy_wait))
        return RECORD, "a" * 40

    monkeypatch.setattr(ee_steps, "read_default_branch_file", read)
    # A poll that reads local files only starts no read and knows nothing yet.
    assert ee_copy_release.behind("storefront", "northwind/storefront", live=False) is None and reads == []
    assert ee_copy_release.behind("storefront", "northwind/storefront")["copy"] == "v0.2.8"
    # No step has told the layout: .kcfactory/ first; the read waits for no running step.
    assert reads == [("storefront", "triager", ".kcfactory/PACKAGE", 0)]
    assert ee_copy_release.behind("storefront", "northwind/storefront")["copy"] == "v0.2.8"
    assert ee_copy_release.behind("storefront", "northwind/storefront", live=False)["copy"] == "v0.2.8"
    assert len(reads) == 1  # kept

    # A read that does not answer says nothing, and is tried again only after RETRY_SECS.
    ee_copy_release._reset()

    def busy(*_a, **_k):
        reads.append("busy")
        raise ee_steps.StepError(409, "busy", "storefront/triager is running")

    monkeypatch.setattr(ee_steps, "read_default_branch_file", busy)
    assert ee_copy_release.behind("storefront", "northwind/storefront") is None
    assert ee_copy_release.behind("storefront", "northwind/storefront") is None
    assert reads.count("busy") == 1
    clock = [ee_copy_release.time.monotonic() + ee_copy_release.RETRY_SECS + 1]
    monkeypatch.setattr(ee_copy_release.time, "monotonic", lambda: clock[0])
    assert ee_copy_release.behind("storefront", "northwind/storefront") is None
    assert reads.count("busy") == 2


def test_the_setup_check_warns_with_the_phrase(gw, monkeypatch):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import ee_gateway, ee_repo_state

    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: "v0.3.0")
    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {"stand-calc": {"merger": {"kind": "builtin"}}})
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, _step: True)
    monkeypatch.setattr(ee_needs_you, "factory_files", lambda _bid: {"config": "ok", "merger": "ok"})
    kept = {"record": "ok", "tag": "v0.2.8"}
    monkeypatch.setattr(ee_needs_you, "copy_facts", lambda _bid: kept)

    async def bound(call):
        await _setup_stand(call)
        return await call("GET", "/setup/check")

    out = run(bound)
    (said,) = [w for w in out["warnings"] if w["code"] == "factory_copy_behind"]
    assert said["detail"] == ("The factory's copy in ee-probe/calc is v0.2.8; this gateway runs v0.3.0. Say "
                              "\"finish the upgrade on ee-probe/calc\" in this gateway's chat.")
    assert (said["copy"], said["release"], said["phrase"]) == ("v0.2.8", "v0.3.0", "finish the upgrade on ee-probe/calc")
    assert said["where"] == "ee-probe/calc" and said["fix"].startswith("Say \"finish the upgrade on ee-probe/calc\"")
    assert "factory_copy_behind" not in {p["code"] for p in out["problems"]}  # `ok` is about this install
    kept["tag"] = "v0.3.0"
    out = run(bound)
    assert "factory_copy_behind" not in {w["code"] for w in out["warnings"]}


def test_the_repository_page_shows_both_releases_only_when_behind(gw, monkeypatch):  # noqa: F811
    from kirocrew_ee.issue_radar.backend import ee_gateway, ee_repo_state, store

    monkeypatch.setattr(ee_repo_state, "_steps", lambda: {"stand-calc": {"merger": {"kind": "builtin"}}})
    monkeypatch.setattr(ee_gateway, "step_runs", lambda _bid, _step: True)
    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: "v0.3.0")
    monkeypatch.setattr(ee_needs_you, "factory_files", lambda _bid: {"config": "ok", "merger": "ok"})
    kept = {"record": "ok", "tag": "v0.2.8"}
    monkeypatch.setattr(ee_needs_you, "copy_facts", lambda _bid: kept)
    monkeypatch.setattr(store, "list_connected_repos", lambda: [
        {"host": HOST, "owner": "ee-probe", "repo": "calc"}])

    async def bound(call):
        await _setup_stand(call)
        return ee_repo_state.repos_state()

    (row,) = run(bound)["repos"]
    assert row["copy"] == {"copy": "v0.2.8", "gateway": "v0.3.0", "phrase": "finish the upgrade on ee-probe/calc",
                           "sentence": "The factory's copy in ee-probe/calc is v0.2.8; this gateway runs v0.3.0. "
                                       "Say \"finish the upgrade on ee-probe/calc\" in this gateway's chat.",
                           "message": "finish the upgrade on ee-probe/calc"}
    kept["tag"] = "v0.3.0"
    (row,) = run(bound)["repos"]
    assert row["copy"] is None


def test_a_kept_release_counts_only_while_a_step_reads_the_repository_here(data, monkeypatch):
    """Review of !622: a fact an earlier step run left, while no step reads the repository here any
    more, may be from long ago: the read at the head of the default branch answers instead."""
    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: "v0.3.0")
    monkeypatch.setattr(ee_needs_you, "copy_facts", lambda _b: {"record": "ok", "tag": "v0.2.8"})
    reads = []

    def read(*_a, **_k):
        reads.append(1)
        return "package 0123456789abcdef\ntag v0.3.0\n", "a" * 40

    monkeypatch.setattr(ee_steps, "read_default_branch_file", read)
    assert ee_copy_release.behind("storefront", "northwind/storefront", kept=True)["copy"] == "v0.2.8" and reads == []
    assert ee_copy_release.behind("storefront", "northwind/storefront", kept=False) is None and reads == [1]
    # Asked of no caller (a design start, a route walk): kept only while a step reads it here.
    ee_copy_release._reset()
    assert ee_copy_release.behind("storefront", "northwind/storefront") is None and reads == [1, 1]
    monkeypatch.setattr(ee_copy_release, "read_here", lambda _b: True)
    assert ee_copy_release.behind("storefront", "northwind/storefront")["copy"] == "v0.2.8" and len(reads) == 2
    # Without a read (local files only, nothing read yet) nothing is said, never the old fact.
    ee_copy_release._reset()
    assert ee_copy_release.behind("storefront", "northwind/storefront", live=False, kept=False) is None


def test_the_setup_check_reads_copies_for_a_bounded_time(gw, monkeypatch):  # noqa: F811
    """Review of !622: the reads stop at COPY_READ_SECS for the whole check, so carrier's end
    check (120 s) is never cut by a stalled forge."""
    from kirocrew_ee.issue_radar.backend import ee_setup_routes

    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: "v0.3.0")
    monkeypatch.setattr(ee_needs_you, "factory_files", lambda _bid: {"config": "ok", "merger": "ok"})
    asked = []
    monkeypatch.setattr(ee_copy_release, "behind", lambda bid, _p, *, kept, wait: asked.append((bid, kept, wait)))
    monkeypatch.setattr(ee_setup_routes, "COPY_READ_SECS", -1)

    async def bound(call):
        await _setup_stand(call)
        return await call("GET", "/setup/check")

    run(bound)
    assert asked == [("stand-calc", False, 0.0)]  # past the time: no wait for a read; not read here


def test_a_legacy_copy_is_read_where_kcfactory_has_no_record(data, monkeypatch):
    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: "v0.3.0")
    paths = []

    def read(_b, _r, path, **_k):
        paths.append(path)
        if path.startswith(".kcfactory/"):
            raise ee_steps.StepError(404, "file_missing", f"{path} is not on the default branch")
        return RECORD, "a" * 40

    monkeypatch.setattr(ee_steps, "read_default_branch_file", read)
    assert ee_copy_release.behind("storefront", "northwind/storefront")["copy"] == "v0.2.8"
    assert paths == [".kcfactory/PACKAGE", "factory/PACKAGE"]


def test_a_slow_read_is_not_waited_for_and_keeps_its_answer(data, monkeypatch):
    """Review of !622: a read that outlasts the caller's wait goes on alone; its answer, stamped
    when it ended, is there for the next caller."""
    import threading

    monkeypatch.setattr(ee_copy_release, "gateway_release", lambda: "v0.3.0")
    go = threading.Event()

    def read(*_a, **_k):
        go.wait(10)
        return RECORD, "a" * 40

    monkeypatch.setattr(ee_steps, "read_default_branch_file", read)
    assert ee_copy_release.behind("storefront", "northwind/storefront", wait=0.05) is None
    assert ee_copy_release.behind("storefront", "northwind/storefront", wait=0.05) is None  # one read, still on
    go.set()
    for _ in range(100):
        if ee_copy_release.behind("storefront", "northwind/storefront", live=False) is not None:
            break
        ee_copy_release.time.sleep(0.05)
    assert ee_copy_release.behind("storefront", "northwind/storefront", live=False)["copy"] == "v0.2.8"


def test_a_design_and_a_route_refusal_say_the_copy_is_behind(monkeypatch):
    from types import SimpleNamespace

    from kirocrew_ee.issue_radar.backend import ee_design, route_judge

    late = {"first": "This repository's copy of the factory is v0.2.8; finish the upgrade first."}
    monkeypatch.setattr(ee_copy_release, "behind", lambda _bid, _project, **_k: late)
    key = SimpleNamespace(owner="northwind", repo="storefront", provider="gitlab", host="gitlab.example.com")
    assert ee_design._copy_note("storefront", key) == ". This repository's copy of the factory is v0.2.8; finish the upgrade first."
    # The design chat's first message: the sentence before the instructions, which _start uses.
    assert ee_design.copy_first("storefront", key, "Design it.") == (
        "This repository's copy of the factory is v0.2.8; finish the upgrade first.\n\nDesign it.")
    import inspect

    start = inspect.getsource(ee_design._start)
    assert start.index("instructions, source = _instructions(bid)") < start.index(
        "instructions = copy_first(bid, key, instructions)") < start.index("build_prompt(instructions")
    monkeypatch.setattr(ee_needs_you, "decides", lambda _b: {"humans": ["maria"]})
    monkeypatch.setattr(ee_needs_you, "knows_route_lock", lambda _b: False)
    monkeypatch.setattr(ee_steps, "load_steps", lambda: {"storefront": {"merger": {
        "kind": "command", "run": ["python3", "-I", ".kcfactory/factory-merger.py", "--once"]}}})
    monkeypatch.setattr(ee_needs_you, "is_source", lambda _b: False)
    from kirocrew_ee.issue_radar.backend import crew_store, store

    monkeypatch.setattr(store, "provider_root", lambda **_k: None)
    monkeypatch.setattr(crew_store, "list_crews", lambda *_a: [])
    facts = route_judge.repo_facts(key, "storefront", "bot")
    assert facts.not_kept == ("the factory's merger file on the default branch does not keep the route lock; "
                              "upgrade it. This repository's copy of the factory is v0.2.8; finish the upgrade first.")
    monkeypatch.setattr(ee_copy_release, "behind", lambda *_a, **_k: None)
    assert ee_design._copy_note("storefront", key) == ""
    assert ee_design.copy_first("storefront", key, "Design it.") == "Design it."
    assert route_judge.repo_facts(key, "storefront", "bot").not_kept.endswith("upgrade it")
