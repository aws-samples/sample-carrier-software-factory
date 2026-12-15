"""EE (#272, step 4 of ``docs/designs/release-and-update.md``, sections 7 to 9): the update after
the person's yes.

The download runs against the reading side's web server (``test_ee_release.py``). The updater
runs as a real process on a bundle built here: its ``SHA256SUMS``, a ``tools/ee_pin.py`` and an EE
zip whose ``install.sh`` stands in for operation B and writes ``factory.state.json`` as it does.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from kirocrew_ee.issue_radar.backend import ee_release, ee_release_notice, ee_release_update, ee_updater, store

from .test_ee_release import (  # noqa: F401 - channel and gateway are fixtures
    CHANNEL,
    COMMIT,
    INDEX_PATH,
    PATH,
    TOKEN,
    _index,
    channel,
    gateway,
)

BUNDLE = f"kirocrew-factory-{COMMIT[:12]}.zip"
EE_ZIP = "issue-radar-ee-0.1.0+kc0.12.1.zip"


def _zip(files: dict[str, bytes], modes: dict[str, int] | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name)
            info.external_attr = (modes or {}).get(name, 0o644) << 16
            z.writestr(info, data)
    return buf.getvalue()


#: install.sh of the EE zip: operation B's stand-in. It prints two lines and writes the state the
#: test names, as `fy_state` does (result and gateway).
INSTALL = """#!/bin/bash
[ "$1 $2 $3" = "factory upgrade --home" ] || {{ echo "usage"; exit 2; }}
echo "${{@:5}}" > "$4/upgrade-mode"
echo "upgrade: step check ok"
echo "upgrade: {last}"
printf '{{"version": 1, "result": "{result}", "gateway": "{gateway}"}}\\n' > "$4/factory.state.json"
exit {rc}
"""

PIN = """import sys
ok = {ok}
print("EE zip: " + sys.argv[2] + (" matches ee.lock" if ok else " does not match ee.lock"))
sys.exit(0 if ok else 1)
"""


def bundle(result="ok", gateway="running", rc=0, last="done", pin_ok=True, break_sums=False) -> bytes:
    top = f"kirocrew-factory-{COMMIT[:12]}"
    install = INSTALL.format(result=result, gateway=gateway, rc=rc, last=last).encode()
    ee = _zip({"issue-radar-ee-0.1.0+kc0.12.1/install.sh": install},
              {"issue-radar-ee-0.1.0+kc0.12.1/install.sh": 0o755})
    files = {f"{top}/COMMIT": (COMMIT + "\n").encode(), f"{top}/TAG": b"v0.3.0\n",
             f"{top}/tools/ee_pin.py": PIN.format(ok=pin_ok).encode(), f"{top}/ee/{EE_ZIP}": ee}
    sums = "".join(f"{hashlib.sha256(d).hexdigest()}  {n[len(top) + 1:]}\n" for n, d in sorted(files.items()))
    if break_sums:
        files[f"{top}/TAG"] = b"v0.3.1\n"  # changed after the sums were written
    files[f"{top}/SHA256SUMS"] = sums.encode()
    return _zip(files)


@pytest.fixture
def home(gateway, tmp_path, monkeypatch):
    """The factory home is three folders above the app's data (the gateway fixture's)."""
    h = store.app_data_dir(store.APP_NAME).parents[2]
    h.mkdir(parents=True, exist_ok=True)
    ee_release_notice._reset()
    monkeypatch.setattr(ee_release_update, "_task", None)
    monkeypatch.setattr(ee_release_update, "_reserved", None)
    monkeypatch.setattr(ee_release_update, "is_first_gateway", lambda: False)
    yield h
    ee_release_notice._reset()


#: #643: the release on the code host, as tools/release.py makes it (the GitLab releases API).
RELEASE_PATH = "/api/v4/projects/7/releases/{version}"


def _release(channel, version="v0.3.0", commit=COMMIT, bundle_name=BUNDLE, sha="", tag=None):
    channel.put(RELEASE_PATH.format(version=version), {
        "tag_name": tag or version, "name": version, "commit": {"id": commit},
        "description": f"# Upgrade note: {version}\n\n---\n\nBundle `{bundle_name}`, sha256 `{sha}`.\n"})


def _offer(channel, data: bytes, version="v0.3.0", release=True):
    sha = hashlib.sha256(data).hexdigest()
    channel.put(INDEX_PATH, {**_index(version), "sha256": sha})
    channel.put(f"{PATH}/{version}/{BUNDLE}", data)
    channel.put(f"{PATH}/{version}/UPGRADE-NOTE.md", b"## What changed\n\n- a change\n")
    if release:
        _release(channel, version, sha=sha)
    asyncio.run(ee_release_notice.look({"state": None}))
    return sha


# ---------------------------------------------------------------- the download (items 3 and 4)


def test_the_bundle_is_downloaded_with_the_channels_login(home, channel, tmp_path):
    data = bundle()
    sha = _offer(channel, data)
    dest = tmp_path / "b.zip"
    assert ee_release.download("v0.3.0", BUNDLE, sha, dest) is None
    assert dest.read_bytes() == data
    assert channel.seen[-1][0] == f"{PATH}/v0.3.0/{BUNDLE}" and channel.tokens()[-1] == TOKEN


def test_a_bundle_whose_sha256_differs_is_not_kept(home, channel, tmp_path):
    _offer(channel, bundle())
    dest = tmp_path / "b.zip"
    assert ee_release.download("v0.3.0", BUNDLE, "0" * 64, dest) == \
        "the downloaded bundle does not match the published sha256"
    assert not dest.exists()
    channel.answers.pop(f"{PATH}/v0.3.0/{BUNDLE}")
    assert ee_release.download("v0.3.0", BUNDLE, "0" * 64, dest) == "the bundle answered HTTP 404"
    assert ee_release.download("v0.3.0", "../x.zip", "0" * 64, dest) == \
        "the release names no valid version, bundle or sha256"


def test_a_bundle_larger_than_the_cap_is_not_kept(home, channel, tmp_path, monkeypatch):
    # The cap (MAX_BUNDLE_BYTES) stops the download; nothing is left at the destination.
    data = b"x" * (2 * 1024 * 1024)
    _offer(channel, data)
    monkeypatch.setattr(ee_release, "MAX_BUNDLE_BYTES", 1024 * 1024)
    dest = tmp_path / "b.zip"
    why = ee_release.download("v0.3.0", BUNDLE, hashlib.sha256(data).hexdigest(), dest)
    assert why is not None and "larger than 1 MB" in why
    assert not dest.exists()


# ---------------------------------------------------------------- the yes (items 1 and 2)


def test_update_is_refused_without_a_newer_release(home, channel):
    channel.put(INDEX_PATH, _index("v0.2.0"))
    asyncio.run(ee_release_notice.look({"state": None}))
    with pytest.raises(ee_release_update.UpdateError) as exc:
        ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    assert exc.value.code == "not_offered"
    assert ee_release_update.read_request() is None


def test_the_first_gateway_asks_for_its_added_gateways_first(home, channel, monkeypatch):
    _offer(channel, bundle())
    monkeypatch.setattr(ee_release_update, "is_first_gateway", lambda: True)
    with pytest.raises(ee_release_update.UpdateError) as exc:
        ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    assert exc.value.code == "confirm_added_gateways"
    doc = ee_release_update.start({"added_gateways_done": True, "mode": "when-it-suits"}, "ada via dashboard")
    assert doc["first_gateway"] is True and doc["to"] == "v0.3.0" and doc["from"] == "v0.2.0"


def test_the_request_file_names_the_release_and_holds_no_token(home, channel):
    sha = _offer(channel, bundle())
    doc = ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    path = home / "release-update.json"
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    kept = json.loads(path.read_text())
    assert kept == doc
    assert (kept["to"], kept["sha256"], kept["bundle"], kept["state"]) == ("v0.3.0", sha, BUNDLE, "downloading")
    assert TOKEN not in path.read_text()
    # Reserved by this process until its download task ends: it runs.
    assert ee_release_notice.notice()["update"]["kind"] == "updating"
    # A restarted gateway holds no reservation and no task: stopped before the upgrade, unchanged.
    ee_release_update._reserved = None
    assert ee_release_notice.notice()["update"]["kind"] == "unchanged"


def test_a_second_yes_before_the_download_task_is_refused(home, channel):
    # The gap between the request file and kick(): a second tab's yes sees the first as running.
    _offer(channel, bundle())
    ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    with pytest.raises(ee_release_update.UpdateError) as exc:
        ee_release_update.start({"mode": "when-it-suits"}, "bob via dashboard")
    assert exc.value.code == "update_running"


def test_a_second_update_is_refused_while_one_runs(home, channel, monkeypatch):
    _offer(channel, bundle())
    ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    monkeypatch.setattr(ee_release_update, "running", lambda doc: True)
    with pytest.raises(ee_release_update.UpdateError) as exc:
        ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    assert exc.value.code == "update_running"


def test_kick_downloads_then_starts_the_updater(home, channel, monkeypatch):
    _offer(channel, bundle())
    doc = ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    started = []
    monkeypatch.setattr(ee_release_update, "spawn_updater", lambda req: started.append(req) or 4242)

    async def main():
        await ee_release_update.kick(doc)
        await ee_release_update._task

    asyncio.run(main())
    assert started == [home / "release-update.json"]
    kept = ee_release_update.read_request()
    # The hand-over: the gateway writes "starting" and nothing after it; the updater writes the rest.
    assert kept["state"] == "starting" and "updater_pid" not in kept
    assert ee_release_update.running(kept) and ee_release_update._reserved is None
    assert (Path(kept["folder"]) / BUNDLE).is_file()
    assert Path(kept["folder"]).name == f"v0.3.0-{kept['id']}"


def test_a_download_that_does_not_match_changes_nothing(home, channel, monkeypatch):
    _offer(channel, bundle())
    doc = ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    channel.put(f"{PATH}/v0.3.0/{BUNDLE}", b"another bundle")
    monkeypatch.setattr(ee_release_update, "spawn_updater", lambda req: pytest.fail("no updater"))

    async def main():
        await ee_release_update.kick(doc)
        await ee_release_update._task

    asyncio.run(main())
    res = ee_release_update.result(ee_release_update.read_request())
    assert (res["kind"], res["result"]) == ("unchanged", "download")
    assert not Path(doc["folder"]).exists()
    assert not (home / "factory.state.json").exists()


# ---------------------------------------------------------------- the release on the code host (#643)


def _kick(doc):
    async def main():
        await ee_release_update.kick(doc)
        await ee_release_update._task

    asyncio.run(main())


@pytest.mark.parametrize("case", ["commit", "sha256", "bundle", "tag", "missing"])
def test_a_bundle_the_code_host_does_not_name_is_refused_before_anything_runs(home, channel, monkeypatch, case):
    """#643: the index and the bundle agree with each other, but the release on the code host
    names another commit, bundle or sha256, or there is none: no updater starts and the
    downloaded bundle is gone. The refusal names the two values that differ."""
    sha = _offer(channel, bundle())
    other = "c" * 40
    if case == "commit":
        _release(channel, commit=other, sha=sha)
    elif case == "sha256":
        _release(channel, sha="d" * 64)
    elif case == "bundle":
        _release(channel, bundle_name=f"kirocrew-factory-{other[:12]}.zip", sha=sha)
    elif case == "tag":
        _release(channel, sha=sha, tag="v0.2.9")
    else:
        channel.answers.pop(RELEASE_PATH.format(version="v0.3.0"))
    doc = ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    monkeypatch.setattr(ee_release_update, "spawn_updater", lambda req: pytest.fail("no updater"))
    _kick(doc)
    kept = ee_release_update.read_request()
    res = ee_release_update.result(kept)
    assert (res["kind"], res["result"]) == ("unchanged", "download")
    reason = kept["reason"]
    assert "the update is refused" in reason
    if case == "commit":
        assert f"built from {COMMIT[:12]}" in reason and f"names {other[:12]}" in reason
    elif case in ("sha256", "bundle"):
        assert f"does not name {BUNDLE} with sha256 {sha[:12]}" in reason
    elif case == "tag":
        assert "names no tag and commit" in reason
    else:
        assert "has no release v0.3.0" in reason
    assert not Path(doc["folder"]).exists()
    assert not (home / "factory.state.json").exists()
    assert TOKEN not in json.dumps(kept)
    # The release was read with the channel's login, from the project the channel belongs to.
    seen = [(p, h.get("private-token")) for p, h in channel.seen if "/releases/" in p]
    assert seen == [(RELEASE_PATH.format(version="v0.3.0"), TOKEN)]


def test_a_bundle_whose_commit_the_tag_names_goes_on_to_the_updater(home, channel, monkeypatch):
    _offer(channel, bundle())
    doc = ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    started = []
    monkeypatch.setattr(ee_release_update, "spawn_updater", lambda req: started.append(req) or 4242)
    _kick(doc)
    assert started and ee_release_update.read_request()["state"] == "starting"


def test_the_bundles_commit_comes_from_its_one_commit_file(tmp_path):
    good = tmp_path / "good.zip"
    good.write_bytes(bundle())
    assert ee_release.bundle_commit(good) == COMMIT
    top = f"kirocrew-factory-{COMMIT[:12]}"
    for name, files, why in (
        ("two", {f"{top}/COMMIT": COMMIT.encode(), f"kirocrew-factory-{'c' * 12}/COMMIT": b"c" * 40}, "2 COMMIT files"),
        ("none", {f"{top}/TAG": b"v0.3.0\n"}, "0 COMMIT files"),
        ("short", {f"{top}/COMMIT": b"bbbb\n"}, "not one commit"),
        ("renamed", {f"kirocrew-factory-{'c' * 12}/COMMIT": COMMIT.encode()}, "not named after its COMMIT"),
    ):
        path = tmp_path / f"{name}.zip"
        path.write_bytes(_zip(files))
        with pytest.raises(ValueError, match=why):
            ee_release.bundle_commit(path)
    # Review of !675: a member the zip module cannot read is a refusal, not an error.
    for name, at in (("encrypted", (6, 8, 1)), ("compression", (8, 10, 99))):
        data = bytearray(_zip({f"{top}/COMMIT": COMMIT.encode()}))
        local, central, value = at
        cd = data.find(b"PK\x01\x02")
        if value == 1:
            data[local] |= 1
            data[cd + central] |= 1
        else:
            data[local] = value
            data[cd + central] = value
        path = tmp_path / f"{name}.zip"
        path.write_bytes(bytes(data))
        with pytest.raises(ValueError, match="COMMIT cannot be read"):
            ee_release.bundle_commit(path)
    junk = tmp_path / "junk.zip"
    junk.write_bytes(b"not a zip")
    with pytest.raises(ValueError, match="not a zip file"):
        ee_release.bundle_commit(junk)


def test_an_index_that_names_the_bundle_of_another_commit_is_refused(home, channel, tmp_path):
    # Review of !675: the bundle's file name names the commit it was built from.
    data = bundle()
    path = tmp_path / BUNDLE
    path.write_bytes(data)
    other = f"kirocrew-factory-{'c' * 12}.zip"
    why = ee_release.check_release("v0.3.0", other, hashlib.sha256(data).hexdigest(), path)
    assert why == f"the bundle {other} was built from {COMMIT[:12]}; the update is refused"


def test_a_check_that_fails_on_its_own_refuses_and_cleans_up(home, channel, monkeypatch):
    _offer(channel, bundle())
    doc = ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    monkeypatch.setattr(ee_release, "check_release", lambda *a, **k: (_ for _ in ()).throw(KeyError("x")))
    monkeypatch.setattr(ee_release_update, "spawn_updater", lambda req: pytest.fail("no updater"))
    _kick(doc)
    kept = ee_release_update.read_request()
    assert kept["result"] == "download" and "could not be checked against its release (KeyError)" in kept["reason"]
    assert not Path(doc["folder"]).exists()


def test_a_channel_that_is_no_project_package_is_refused(home, channel, tmp_path, monkeypatch):
    data = bundle()
    path = tmp_path / BUNDLE
    path.write_bytes(data)
    monkeypatch.setattr(ee_release, "where", lambda roles=None: {
        "channel": "https://gitlab.example.test/downloads/kirocrew-factory", "from": "CHANNEL",
        "binding": "factory", "problem": None})
    why = ee_release.check_release("v0.3.0", BUNDLE, hashlib.sha256(data).hexdigest(), path, roles={})
    assert why is not None and "is not the package of a project" in why and "refused" in why


# ---------------------------------------------------------------- the updater (items 5 and 6)


def _updater(home: Path, data: bytes, **extra) -> dict:
    folder = home / "updates" / "v0.3.0"
    folder.mkdir(parents=True)
    (folder / BUNDLE).write_bytes(data)
    req = home / "release-update.json"
    req.write_text(json.dumps({"version": 1, "to": "v0.3.0", "from": "v0.2.0", "bundle": BUNDLE,
                               "home": str(home), "folder": str(folder), "state": "running", **extra}))
    p = subprocess.run([sys.executable, "-I", str(Path(ee_updater.__file__)), str(req)],
                       capture_output=True, text=True, timeout=120)
    doc = json.loads(req.read_text())
    doc["_rc"] = p.returncode
    return doc


def test_a_good_bundle_ends_ok(tmp_path):
    doc = _updater(tmp_path, bundle())
    assert (doc["state"], doc["result"], doc["gateway"], doc["_rc"]) == ("done", "ok", "running", 0)
    assert doc["lines"][-1] == "upgrade: done"
    assert ee_release_update.result(doc)["kind"] == "ok"


@pytest.mark.parametrize(("mode", "option"), [("when-it-suits", "--when-it-suits --wait-quiet 120"), ("now", "--now"),
                                              (None, "--when-it-suits --wait-quiet 120")], ids=["suits", "now", "older-request"])
def test_the_updater_runs_the_upgrade_in_the_mode_the_person_chose(tmp_path, mode, option):
    """#340: the dialog's choice reaches install.sh factory upgrade; a request written before the
    choice existed waits for the running turns, as the upgrade did."""
    doc = _updater(tmp_path, bundle(), **({"mode": mode} if mode else {}))
    assert doc["result"] == "ok", doc
    assert (tmp_path / "upgrade-mode").read_text().strip() == option


def test_an_update_without_a_mode_is_refused(home, channel):
    """#340: the person says how the factory stops; the route writes no request without it."""
    _offer(channel, bundle())
    for body in ({}, {"mode": "later"}):
        with pytest.raises(ee_release_update.UpdateError) as exc:
            ee_release_update.start(body, "ada via dashboard")
        assert (exc.value.status, exc.value.code) == (400, "mode_required")
    assert ee_release_update.read_request() is None
    doc = ee_release_update.start({"mode": "now"}, "ada via dashboard")
    assert doc["mode"] == "now"


def test_sums_that_do_not_match_stop_before_anything_runs(tmp_path):
    doc = _updater(tmp_path, bundle(break_sums=True))
    assert (doc["result"], doc["reason"]) == ("check", "sums")
    assert not (tmp_path / "factory.state.json").exists()
    assert ee_release_update.result(doc)["kind"] == "unchanged"


def test_an_ee_zip_that_is_not_the_pinned_one_stops_before_anything_runs(tmp_path):
    doc = _updater(tmp_path, bundle(pin_ok=False))
    assert (doc["result"], doc["reason"]) == ("check", "pin")
    assert any("does not match ee.lock" in ln for ln in doc["lines"])
    assert not (tmp_path / "factory.state.json").exists()


def test_a_failed_verify_says_the_previous_release_runs(tmp_path):
    # A bundle like break-bundle.py's: its sums match, the new release does not answer, and
    # operation B puts the previous one back (result verify, the gateway running).
    doc = _updater(tmp_path, bundle(result="verify", rc=1, last="upgrade failed at step verify"))
    res = ee_release_update.result(doc)
    assert (res["kind"], res["step"], res["from"]) == ("failed", "verify", "v0.2.0")
    assert res["lines"][-1] == "upgrade: upgrade failed at step verify"


def test_a_failed_step_that_left_the_gateway_stopped_says_so(tmp_path):
    doc = _updater(tmp_path, bundle(result="start", gateway="stopped", rc=1))
    assert ee_release_update.result(doc)["kind"] == "stopped"


def test_the_updater_refuses_a_bundle_with_a_path_outside_its_folder(tmp_path):
    doc = _updater(tmp_path, _zip({"../evil": b"x"}))
    assert (doc["result"], doc["reason"]) == ("check", "unpack")
    assert not (tmp_path / "updates" / "evil").exists()


# ---------------------------------------------------------------- after a restart (item 7)


def test_after_the_restart_only_this_runs_state_file_says_how_it_ended(home):
    # The gpt-5.6-sol review of 788a43a4: an earlier run's factory.state.json is not this one's.
    state = home / "factory.state.json"
    state.write_text(json.dumps({"version": 1, "result": "ok", "gateway": "running"}))
    before = ee_updater.digest(state)
    req = {"version": 1, "to": "v0.3.0", "from": "v0.2.0", "state": "running", "updater_pid": 0,
           "step": "upgrade", "state_before": before}
    ee_release_update._write_request(req)
    assert ee_release_update.result(ee_release_update.read_request())["kind"] == "failed"  # the old "ok"
    state.write_text(json.dumps({"version": 1, "result": "quiet", "gateway": "running"}))
    assert ee_release_update.result(ee_release_update.read_request())["kind"] == "unchanged"
    state.write_text(json.dumps({"version": 1, "result": "ok", "gateway": "running", "time": "later"}))
    assert ee_release_update.result(ee_release_update.read_request())["kind"] == "ok"
    # Cut off before operation B ran: nothing was changed, whatever the state file says.
    ee_release_update._write_request({**req, "step": "pin"})
    res = ee_release_update.result(ee_release_update.read_request())
    assert (res["kind"], res["result"]) == ("unchanged", "check")


def test_a_failed_resume_says_the_new_release_runs(tmp_path):
    # The gpt-5.6-sol review of 788a43a4: a Resume that was not taken is not a rollback.
    doc = _updater(tmp_path, bundle(result="resume", rc=1))
    assert ee_release_update.result(doc)["kind"] == "resume"


def test_a_finished_update_gives_way_to_a_newer_release(home, channel):
    # Both reviews of 788a43a4: an old result never hides the next release's notice.
    ee_release_update._write_request({"version": 1, "to": "v0.3.0", "from": "v0.2.0", "state": "done",
                                      "result": "ok", "gateway": "running", "first_gateway": False})
    channel.put(INDEX_PATH, _index("v0.3.0"))
    (store.app_data_dir(store.APP_NAME) / "package" / "TAG").write_text("v0.3.0\n")
    asyncio.run(ee_release_notice.look({"state": None}))
    assert ee_release_notice.notice()["update"]["kind"] == "ok"
    _offer(channel, bundle(), version="v0.4.0")
    out = ee_release_notice.notice()
    assert out["state"] == "offered" and out["version"] == "v0.4.0" and out["update"] is None


def test_a_stopped_gateway_rings_the_bell_once(home, channel, monkeypatch):
    from kirocrew_ee.issue_radar.backend import needs_you_notify

    pushed = []

    async def push(state, note, *, channel=needs_you_notify.CHANNEL):
        pushed.append((channel, note.title))
        return needs_you_notify.DELIVERED

    monkeypatch.setattr(needs_you_notify, "push", push)
    channel.put(INDEX_PATH, _index("v0.3.0"))
    ee_release_update._write_request({"version": 1, "to": "v0.3.0", "from": "v0.2.0", "state": "done",
                                      "result": "start", "gateway": "stopped", "requested_at": "2026-11-22T10:00:00Z"})
    asyncio.run(ee_release_notice.look({"state": None}))
    asyncio.run(ee_release_notice.look({"state": None}))
    stops = [t for c, t in pushed if "is stopped" in t]
    assert stops == ["The update to v0.3.0 failed and the factory gateway is stopped"]
    assert "stopped:2026-11-22T10:00:00Z" in ee_release_notice._rung()


def test_an_ok_result_names_the_repository_part_on_every_gateway(home):
    # Decision A on #272: one button per repository; it opens the chat with the second phrase of
    # upgrade.md and the folder of the unpacked EE zip. The owner's decision on #568: named after
    # every gateway's update, first gateway or not; no guess from the merger rows decides it.
    (store.app_data_dir(store.APP_NAME) / "package" / "TAG").write_text("v0.3.0\n")  # the new release runs
    ee_release_update._write_request({"version": 1, "to": "v0.3.0", "from": "v0.2.0", "state": "done",
                                      "result": "ok", "gateway": "running", "first_gateway": True,
                                      "ee_folder": "/x/ee/issue-radar-ee-0.1.0"})
    out = ee_release_notice.notice()["update"]
    assert out["kind"] == "ok"
    assert out["finish"] == [{"repository": "ee/factory", "message": (
        "finish the upgrade on ee/factory\n\nThe unpacked EE zip of v0.3.0, with `install.sh`, "
        "is in `/x/ee/issue-radar-ee-0.1.0`.")}]
    doc = ee_release_update.read_request()
    ee_release_update._write_request({**doc, "first_gateway": False})
    assert ee_release_notice.notice()["update"]["finish"] == out["finish"]  # an added gateway names it too
    ee_release_update._write_request({**doc, "result": "verify"})
    assert "finish" not in ee_release_notice.notice()["update"]


def test_655_a_first_button_finishes_the_upgrade_on_every_repository_when_two_or_more(home):
    # #655: with two or more repositories served, the notice offers one button first that finishes
    # the upgrade on all of them, with the phrase "finish the upgrade on every repository this
    # gateway serves"; the per-repository buttons stay after it. One repository: that button only.
    from kirocrew_ee.issue_radar.backend import ee_creds

    (store.app_data_dir(store.APP_NAME) / "package" / "TAG").write_text("v0.3.0\n")
    ee_release_update._write_request({"version": 1, "to": "v0.3.0", "from": "v0.2.0", "state": "done",
                                      "result": "ok", "gateway": "running", "ee_folder": "/x/ee/zip"})
    note = "\n\nThe unpacked EE zip of v0.3.0, with `install.sh`, is in `/x/ee/zip`."

    roles = ee_creds.load_roles()
    roles["bindings"] = {"a": {"forge": "lab", "project": "ee/one"}, "b": {"forge": "lab", "project": "ee/two"}}
    ee_creds.save_roles(roles)
    finish = ee_release_notice.notice()["update"]["finish"]
    assert finish[0] == {"repository": "all repositories",
                         "message": "finish the upgrade on every repository this gateway serves" + note}
    assert [f["repository"] for f in finish] == ["all repositories", "ee/one", "ee/two"]

    roles["bindings"] = {"a": {"forge": "lab", "project": "ee/one"}}
    ee_creds.save_roles(roles)
    finish = ee_release_notice.notice()["update"]["finish"]
    assert [f["repository"] for f in finish] == ["ee/one"]  # one repository: no all-repositories button


def test_the_route_is_for_the_owner_only(gw):  # noqa: F811 - gw is not needed by name
    from aiohttp.test_utils import TestClient, TestServer

    from .test_ee_setup_routes import _app

    async def main():
        async with TestClient(TestServer(_app())) as client:
            resp = await client.post("/api/apps/issue-radar-ee/release/update", data="{}",
                                     headers={"X-Test-Caller": "crew", "Content-Type": "application/json"})
            return resp.status

    assert asyncio.run(main()) == 403


from .test_ee_setup_routes import gw  # noqa: E402,F401 - gw is a fixture


def test_a_gateway_that_merges_a_repository_or_cannot_say_is_the_first_gateway(monkeypatch):
    from kirocrew_ee.issue_radar.backend import ee_gateway

    # #568: the first gateway merges at least one repository; an unreadable role store counts too
    monkeypatch.setattr(ee_gateway, "merger_accounts_count", lambda: 0)
    monkeypatch.setattr(ee_gateway, "merges_count", lambda: None)
    assert ee_release_update.is_first_gateway() is True
    monkeypatch.setattr(ee_gateway, "merges_count", lambda: 2)
    assert ee_release_update.is_first_gateway() is True
    monkeypatch.setattr(ee_gateway, "merges_count", lambda: 0)
    assert ee_release_update.is_first_gateway() is False  # an added gateway: no merger account here
    # review of !611: an only gateway whose "Merges here" is off still holds its merger account,
    # so it stays the first gateway and still offers the repository part
    monkeypatch.setattr(ee_gateway, "merger_accounts_count", lambda: 1)
    assert ee_release_update.is_first_gateway() is True
    monkeypatch.setattr(ee_gateway, "merger_accounts_count", lambda: None)
    assert ee_release_update.is_first_gateway() is True


def test_the_hand_over_age_is_read_as_utc(monkeypatch):
    monkeypatch.setattr(ee_release_update.time, "time", lambda: 1_790_000_100.0)
    stamp = ee_release_update.time.strftime("%Y-%m-%dT%H:%M:%SZ", ee_release_update.time.gmtime(1_790_000_000))
    assert ee_release_update._age(stamp) == 100.0


def test_spawn_updater_starts_its_own_session_and_logs_next_to_the_bundle(home, channel, tmp_path, monkeypatch):
    # A stand-in updater: it reports its session and ends the request, as the real one does.
    script = tmp_path / "fake_updater.py"
    script.write_text(
        "import json, os, sys\n"
        "p = sys.argv[1]\n"
        "doc = json.load(open(p))\n"
        "print('updater ran')\n"
        "doc.update(state='done', result='ok', sid=os.getsid(0), pid=os.getpid())\n"
        "json.dump(doc, open(p, 'w'))\n")
    monkeypatch.setattr(ee_release_update, "UPDATER", script)
    monkeypatch.setattr(ee_release_update, "_systemd_service", lambda: False)  # the session branch
    _offer(channel, bundle())
    ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    request = home / "release-update.json"
    pid = ee_release_update.spawn_updater(request)
    os.waitpid(pid, 0)
    kept = json.loads(request.read_text())
    assert (kept["state"], kept["pid"]) == ("done", pid)
    assert kept["sid"] == pid != os.getsid(0)  # a session of its own, outside the gateway's
    assert "updater ran" in (Path(kept["folder"]) / "updater.log").read_text()


def test_the_updater_is_not_a_process_the_stop_waits_for(monkeypatch):
    # install.sh's fy_processes selects a venv executable with KIROCREW_HOME=<home> in its
    # environment; the updater runs the base interpreter and leaves that variable out.
    monkeypatch.setenv("KIROCREW_HOME", "/some/home")
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))
    assert "KIROCREW_HOME" not in ee_release_update._updater_env()
    assert "PATH" in ee_release_update._updater_env()
    py = ee_release_update._updater_python()
    if sys.prefix != sys.base_prefix:  # in a venv
        assert not Path(py).is_relative_to(sys.prefix)


def test_under_systemd_the_updater_is_a_transient_unit_of_its_own(tmp_path, monkeypatch):
    monkeypatch.setattr(ee_release_update, "_systemd_service", lambda: False)
    assert ee_release_update.updater_command(tmp_path / "r.json", "abc", tmp_path / "u.log") is None
    monkeypatch.setattr(ee_release_update, "_systemd_service", lambda: True)
    monkeypatch.setattr(ee_release_update.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setenv("IR_EE_SECRET_LIKE", "a-value-that-must-not-show")
    cmd = ee_release_update.updater_command(tmp_path / "r.json", "abc", tmp_path / "u.log")
    assert cmd[:5] == ["/usr/bin/systemd-run", "--user", "--quiet", "--collect", "--unit=issue-radar-ee-updater-abc"]
    assert f"StandardOutput=append:{tmp_path / 'u.log'}" in cmd
    assert "--setenv=IR_EE_SECRET_LIKE" in cmd and "--setenv=KIROCREW_HOME" not in cmd
    assert not any("a-value-that-must-not-show" in a for a in cmd)  # names only, never values
    assert cmd[-3:] == ["-I", str(ee_release_update.UPDATER), str(tmp_path / "r.json")]
    monkeypatch.setattr(ee_release_update.shutil, "which", lambda name: None)
    with pytest.raises(OSError):
        ee_release_update.updater_command(tmp_path / "r.json", "abc", tmp_path / "u.log")


def test_an_updater_that_cannot_start_changes_nothing(home, channel, monkeypatch):
    _offer(channel, bundle())
    doc = ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")

    def refuse(_req):
        raise OSError("systemd-run is not found")

    monkeypatch.setattr(ee_release_update, "spawn_updater", refuse)

    async def main():
        await ee_release_update.kick(doc)
        await ee_release_update._task

    asyncio.run(main())
    kept = ee_release_update.read_request()
    assert (kept["state"], kept["result"]) == ("done", "check")
    assert "systemd-run is not found" in kept["reason"]
    res = ee_release_update.result(kept)
    assert (res["kind"], res["result"]) == ("unchanged", "check")


def test_a_release_for_another_core_is_refused_after_later_too(home, channel):
    # "later" hides an other_core notice as well; Update must still refuse a release for another core.
    data = bundle()
    channel.put(INDEX_PATH, {**_index("v0.3.0", core="0.13.0"), "sha256": hashlib.sha256(data).hexdigest()})
    asyncio.run(ee_release_notice.look({"state": None}))
    assert ee_release_notice.notice()["state"] == "other_core"
    assert ee_release_notice.later()["state"] == "later"
    with pytest.raises(ee_release_update.UpdateError) as exc:
        ee_release_update.start({"mode": "when-it-suits"}, "ada via dashboard")
    assert exc.value.code == "not_offered" and "0.13.0" in exc.value.message
    assert ee_release_update.read_request() is None


def test_the_owner_starts_the_update_through_the_route(home, channel, monkeypatch):
    # POST /release/update as the owner, on the first gateway: first the confirmation, then the
    # download and the hand-over to the updater, and the notice says it runs.
    from aiohttp.test_utils import TestClient, TestServer

    from kirocrew_ee.issue_radar.backend import routes

    from .test_ee_setup_routes import _app

    monkeypatch.setattr(routes, "is_app_enabled", lambda _name: True)
    _offer(channel, bundle())
    monkeypatch.setattr(ee_release_update, "is_first_gateway", lambda: True)
    started = []
    monkeypatch.setattr(ee_release_update, "spawn_updater", lambda req: started.append(req) or 4242)
    url = "/api/apps/issue-radar-ee/release/update"
    head = {"X-Test-Caller": "owner", "Content-Type": "application/json"}

    async def main():
        async with TestClient(TestServer(_app())) as client:
            first = await client.post(url, data=json.dumps({"mode": "when-it-suits"}), headers=head)
            asked = (first.status, (await first.json()).get("error"))
            yes = await client.post(url, data=json.dumps({"added_gateways_done": True, "mode": "when-it-suits"}), headers=head)
            body = await yes.json()
            assert ee_release_update._task is not None, (asked, yes.status, body)
            await ee_release_update._task
            return asked, yes.status, body

    asked, status, body = asyncio.run(main())
    assert asked[0] == 409 and "confirm_added_gateways" in json.dumps(asked[1])
    assert status == 200 and body["update"]["kind"] == "updating"
    assert started == [home / "release-update.json"]
    assert ee_release_update.read_request()["state"] == "starting"
