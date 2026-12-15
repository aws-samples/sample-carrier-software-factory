"""Trial U, the update from the notice (``checks/U.py``, it#u1 to it#u6; ``u-channel.py``;
``brief-U.md``). Step 5 of ``docs/designs/release-and-update.md`` (#273).

A factory gateway is a home as ``install.sh factory`` leaves it, with a stub ``bin/ee-config`` in
its app that answers from files in the home, a ``kirocrew`` stub in its core for the dashboard
token, and a fake gateway on its port that signs the token in and answers ``/api/health`` and
``GET /release/notice``. The forge is a fake GitLab or GitHub on loopback. The two updates are
played by rewriting the home's files and the notice between the takes.
"""
from __future__ import annotations

import hashlib
import http.server
import importlib.util
import json
import subprocess
import sys
import threading
import urllib.parse
import zipfile
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
E2E = EE / "testenv" / "e2e"
sys.path[:0] = [str(TRIAL / "checks"), str(TRIAL), str(E2E)]
import U as checks_u  # noqa: E402
import run as check_run  # noqa: E402
import step  # noqa: E402

N1, N = "1" * 40, "2" * 40
OLD, NEW = "v0.2.5", "v0.2.6-test.1"
CORE = "0.13.0"
TOKEN = "u-dash-token-0123456789"
PERSON = "person-token-0123456789"
REPO = "ee-trial/trial-1"
ASKED = "2026-11-24T10:00:00Z"


def _release_module():
    """``backend/ee_release.py`` by its path: its reading side is standard library only."""
    path = EE / "src" / "kirocrew_ee" / "issue_radar" / "backend" / "ee_release.py"
    spec = importlib.util.spec_from_file_location("ee_release_for_trial_u", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Gw(http.server.BaseHTTPRequestHandler):
    notice: dict = {}
    up = True

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/":
            ok = urllib.parse.parse_qs(url.query).get("token") == [TOKEN]
            self.send_response(200 if ok else 401)
            if ok:
                self.send_header("Set-Cookie", "kirocrew_session=u1; Path=/")
            self.end_headers()
            return
        if url.path == "/api/health":
            return self._send(200 if self.up else 503, {"ok": self.up})
        if "kirocrew_session=u1" not in (self.headers.get("Cookie") or "") or not self.headers.get("Origin"):
            return self._send(401, {"error": "not signed in"})
        if url.path == "/api/apps/issue-radar-ee/release/notice":
            return self._send(200, type(self).notice)
        return self._send(404, {})

    def _send(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass


class _Forge(http.server.BaseHTTPRequestHandler):
    answers: dict = {}

    def do_GET(self):  # noqa: N802
        if PERSON not in self.headers.get("PRIVATE-TOKEN", "") + self.headers.get("Authorization", ""):
            body, status = {"message": "401"}, 401
        else:
            body = self.answers.get(self.path, self.answers.get(self.path.split("?")[0]))
            status = 200 if body is not None else 404
        raw = json.dumps(body if body is not None else {"message": "404"}).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass


def _serve(handler, **attrs):
    h = type(handler.__name__ + "_t", (handler,), attrs)
    srv = http.server.HTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _notice(state, version=NEW, installed=OLD, update=None, **kw):
    return {"state": state, "installed": installed, "version": version if state != "current" else None,
            "sha256": "a" * 64 if state != "current" else None, "kirocrew": CORE if state != "current" else None,
            "core": CORE, "channel": "https://stand.example/api/v4/projects/1/packages/generic/kirocrew-factory-rehearsal",
            "from": "release_channel", "rehearsal": state != "current", "changed": ["- the release's change"],
            "note_error": None, "error": None, "update": update, "first_gateway": True, **kw}


def _gitlab_answers(draft=True, ready_note=False, branch="factory/upgrade-2026-11-24", created="2026-11-24T10:30:00Z"):
    p = f"/api/v4/projects/{urllib.parse.quote(REPO, safe='')}"
    notes = [{"body": "marked this merge request as **ready**", "system": True}] if ready_note else []
    return {"/api/v4/user": {"username": "ee-operator"},
            f"{p}/merge_requests?state=all&per_page=100": [
                {"iid": 3, "draft": draft, "source_branch": branch, "created_at": created, "state": "opened"},
                {"iid": 2, "draft": False, "source_branch": "crew/a/issue-7", "created_at": created, "state": "merged"},
                {"iid": 1, "draft": True, "source_branch": "factory/upgrade-2026-10-01", "created_at": "2026-10-01T00:00:00Z",
                 "state": "merged"}],
            f"{p}/merge_requests/3/notes?per_page=100&sort=asc": notes}


def _github_answers(draft=False, ready_event=True):
    events = [{"event": "ready_for_review"}] if ready_event else [{"event": "labeled"}]
    return {"/user": {"login": "ee-operator"},
            f"/repos/{REPO}/pulls?state=all&per_page=100": [
                {"number": 9, "draft": draft, "head": {"ref": "factory/upgrade-2026-11-24"},
                 "created_at": "2026-11-24T10:30:00Z", "state": "open"}],
            f"/repos/{REPO}/issues/9/events?per_page=100": events}


def _state(home, result, commit, previous, gateway="running"):
    (home / "factory.state.json").write_text(json.dumps(
        {"version": 1, "result": result, "commit": commit, "previous_commit": previous, "gateway": gateway,
         "stopped": None, "triager": True, "merger": True, "time": "2026-11-24T00:00:00Z"}))


def _package(home, tag, commit):
    pkg = home / "apps" / "issue-radar-ee" / "data" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "TAG").write_text(tag + "\n")
    (pkg / "COMMIT").write_text(commit + "\n")


def _request(home, result, to=NEW, state="done"):
    (home / "updates" / f"{to}-abc").mkdir(parents=True, exist_ok=True)
    (home / "release-update.json").write_text(json.dumps(
        {"version": 1, "id": "abc", "to": to, "from": OLD, "state": state, "result": result, "requested_at": ASKED}))


@pytest.fixture
def updated(tmp_path, monkeypatch):
    """A good trial U, read by the three takes and the check."""
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    monkeypatch.setenv("HOME", str(home_dir))
    home = tmp_path / "factory"
    app = home / "apps" / "issue-radar-ee"
    (app / "bin").mkdir(parents=True)
    (app / "bin" / "ee-config").write_text(
        'case "$1" in gateway) cat "$KIROCREW_HOME/switches.txt" ;; export) cat "$KIROCREW_HOME/export.yaml" ;;'
        ' *) exit 2 ;; esac\n')
    (home / "switches.txt").write_text("triager on\nmerger on\nrunning\n")
    (home / "export.yaml").write_text("version: 1\nbindings:\n  - id: b1\n    settings:\n      release_channel: x\n")
    core = Path(f"{home}-core")
    (core / "lib" / "python3.12" / "site-packages" / f"kirocrew-{CORE}.dist-info").mkdir(parents=True)
    (core / "bin").mkdir()
    gw = _serve(_Gw, notice=_notice("current"), up=True)
    (core / "bin" / "kirocrew").write_text(
        f'#!/bin/sh\n[ "$1" = token ] && echo "http://127.0.0.1:{gw.server_port}/?token={TOKEN}"\n')
    (core / "bin" / "kirocrew").chmod(0o755)
    _package(home, OLD, N1)
    _state(home, "ok", N1, "0" * 40)
    forge = _serve(_Forge, answers=_gitlab_answers())
    (tmp_path / "person").write_text(PERSON + "\n")
    run = tmp_path / "run"
    common_args = ["--run", str(run), "--factory-home", str(home), "--factory-port", str(gw.server_port)]
    h = gw.RequestHandlerClass

    def take(stage):
        assert check_run.main(["run.py", "--take", "--stage", stage, "--own-home", str(tmp_path / "nohome"), *common_args]) == 0

    take("U-start")
    h.notice = _notice("offered")                     # "Check now"
    take("U-before")
    # The broken bundle's update failed at the check after the start and put the release before back.
    _state(home, "verify", N1, N1)
    _request(home, "verify")
    h.notice = _notice("offered", update={"kind": "failed", "step": "verify", "to": NEW, "from": OLD, "result": "verify"})
    take("U-broken")
    # The rehearsal's update.
    _package(home, NEW, N)
    _state(home, "ok", N, N1)
    _request(home, "ok")
    h.notice = _notice("current", installed=NEW, update={"kind": "ok", "to": NEW, "from": OLD, "result": "ok"})
    args = ["run.py", "U", "--forge", "gitlab", "--api-base", f"http://127.0.0.1:{forge.server_port}", "--repo", REPO,
            "--token-file", str(tmp_path / "person"), *common_args]
    yield {"tmp": tmp_path, "home": home, "core": core, "run": run, "args": args, "gw": h, "forge": forge,
           "common": common_args}
    gw.shutdown()
    forge.shutdown()


def _status(t):
    return {k: v["status"] for k, v in step._latest(t["run"]).items()}


GOOD = {f"it#u{i}": "ok" for i in range(1, 7)} | {"it#k1": "ok"}


def test_u_a_good_trial_passes_every_check(updated):
    rc = check_run.main(updated["args"])
    recs = step._latest(updated["run"])
    assert _status(updated) == GOOD, {k: v["actual"] for k, v in recs.items()}
    assert rc == 0
    before = json.loads((updated["run"] / "U-before.json").read_text())
    assert before["tag"] == OLD and before["commit"] == N1 and before["core"] == CORE and before["notice"]["state"] == "offered"
    assert oct((updated["run"] / "U-start.json").stat().st_mode & 0o777) == "0o600"
    # it#k1 scans every answer the checks read: the notice was saved under <run>/api/.
    assert any("release_notice" in p.name for p in (updated["run"] / "api").iterdir())


def _edit(t, stage, fn):
    p = t["run"] / f"{stage}.json"
    doc = json.loads(p.read_text())
    fn(doc)
    p.write_text(json.dumps(doc))


def _break(t, cid):
    home = t["home"]
    if cid == "it#u1":     # the channel came from the bundle's CHANNEL, so it is no rehearsal's notice
        _edit(t, "U-before", lambda d: d["notice"].update({"from": "CHANNEL"}))
    elif cid == "it#u2":   # something was written before the yes
        _edit(t, "U-before", lambda d: d.update(updates=True, export=d["export"] + "x\n"))
    elif cid == "it#u3":   # the release before still runs
        _package(home, OLD, N)
    elif cid == "it#u4":
        d = t["core"] / "lib" / "python3.12" / "site-packages"
        (d / f"kirocrew-{CORE}.dist-info").rename(d / "kirocrew-0.14.0.dist-info")
    elif cid == "it#u5":   # opened ready, never a draft
        t["forge"].RequestHandlerClass.answers = _gitlab_answers(draft=False)
    else:                  # the broken bundle stayed installed
        _edit(t, "U-broken", lambda d: d.update(tag=NEW))


@pytest.mark.parametrize("broken", [c[0] for c in checks_u.CHECKS])
def test_u_fails_naming_the_check_that_is_broken(updated, broken, capsys):
    _break(updated, broken)
    rc = check_run.main(updated["args"])
    recs = step._latest(updated["run"])
    assert rc != 0 and recs[broken]["status"] == "mismatch", recs[broken]
    others = {k: v["status"] for k, v in recs.items() if k != broken and v["status"] != "ok"}
    assert not others, others
    assert f"first failed check: {broken}" in capsys.readouterr().out


@pytest.mark.parametrize("change, cid, words", [
    ("no health", "it#u3", "/api/health does not answer"),
    ("notice not ok", "it#u3", "the notice's update is 'failed'"),
    ("request for another version", "it#u3", "the request file"),
    ("not failed", "it#u6", "not failed at one of stop, core, install, tools, start, verify"),
    ("gateway stopped", "it#u6", "with the gateway 'stopped'"),
    ("another core", "it#u1", "built for Kiro Crew"),
    ("asked already", "it#u1", "an update was already asked for"),
    ("two merge requests", "it#u5", "2 merge requests"),
    ("old merge request only", "it#u5", "0 merge requests"),
])
def test_u_sees_each_way_a_step_goes_wrong(updated, change, cid, words):
    t = updated
    if change == "no health":
        t["gw"].up = False
    elif change == "notice not ok":
        t["gw"].notice = _notice("current", installed=NEW, update={"kind": "failed", "step": "start", "to": NEW})
    elif change == "request for another version":
        _request(t["home"], "ok", to="v0.2.7")
    elif change == "not failed":
        _edit(t, "U-broken", lambda d: d["notice"].update(update={"kind": "unchanged", "step": None, "to": NEW}))
    elif change == "gateway stopped":
        _edit(t, "U-broken", lambda d: d["state"].update(gateway="stopped"))
    elif change == "another core":
        _edit(t, "U-before", lambda d: d["notice"].update(kirocrew="0.14.0"))
    elif change == "asked already":
        _edit(t, "U-before", lambda d: d["notice"].update(update={"kind": "updating"}))
    elif change == "two merge requests":
        answers = _gitlab_answers()
        key = next(k for k in answers if k.endswith("merge_requests?state=all&per_page=100"))
        answers[key].append({"iid": 4, "draft": True, "source_branch": "factory/upgrade-2026-11-24-2",
                             "created_at": "2026-11-24T11:00:00Z", "state": "opened"})
        t["forge"].RequestHandlerClass.answers = answers
    else:
        t["forge"].RequestHandlerClass.answers = _gitlab_answers(created="2026-11-23T00:00:00Z")
    check_run.main(t["args"])
    rec = step._latest(t["run"])[cid]
    assert rec["status"] == "mismatch" and words in rec["actual"], rec


def test_u5_takes_a_draft_marked_ready_later_on_gitlab(updated):
    updated["forge"].RequestHandlerClass.answers = _gitlab_answers(draft=False, ready_note=True)
    check_run.main(updated["args"])
    rec = step._latest(updated["run"])["it#u5"]
    assert rec["status"] == "ok" and "marked ready later" in rec["actual"], rec


@pytest.mark.parametrize("ready_event, status", [(True, "ok"), (False, "mismatch")])
def test_u5_on_github_reads_the_pull_request_and_its_ready_event(updated, ready_event, status):
    t = updated
    t["forge"].RequestHandlerClass.answers = _github_answers(draft=False, ready_event=ready_event)
    args = [a for a in t["args"]]
    args[args.index("gitlab")] = "github"
    check_run.main(args)
    rec = step._latest(t["run"])["it#u5"]
    assert rec["status"] == status, rec
    if status == "ok":
        assert "#9 from factory/upgrade-2026-11-24" in rec["actual"]


def test_u_without_its_takes_or_options_is_blocked(updated):
    t = updated
    (t["run"] / "U-broken.json").unlink()
    check_run.main(t["args"])
    assert step._latest(t["run"])["it#u6"]["status"] == "blocked"
    (t["run"] / "U-start.json").unlink()
    check_run.main(t["args"])
    recs = step._latest(t["run"])
    assert recs["it#u2"]["status"] == "blocked" and recs["it#u4"]["status"] == "blocked", recs
    (t["run"] / "U-before.json").unlink()
    check_run.main(t["args"])
    recs = step._latest(t["run"])
    assert all(recs[f"it#u{i}"]["status"] == "blocked" for i in (1, 2, 3, 4, 6)), recs
    (t["home"] / "apps" / "issue-radar-ee" / "bin" / "ee-config").unlink()
    check_run.main(t["args"])
    assert all(v["status"] == "blocked" for k, v in step._latest(t["run"]).items() if k.startswith("it#u"))
    with pytest.raises(SystemExit):
        check_run.parse(["run.py", "U", "--run", str(t["run"]), "--stage", "U-start"])   # --stage goes with --take
    with pytest.raises(SystemExit):
        check_run.parse(["run.py", "--take", "--run", str(t["run"]), "--stage", "U-after"])


def test_u_ids_are_its_own():
    assert check_run.OPERATIONS["U"] == ("u", "U")
    checks, _fn = check_run.operation_checks("U")
    assert [c[0] for c in checks] == [f"it#u{i}" for i in range(1, 7)]


# ---------------------------------------------------------------- u-channel.py


def _bundle(root):
    """An unpacked installer bundle as tools/build_bundle.py leaves it, with its note."""
    root.mkdir(parents=True)
    (root / "COMMIT").write_text(N + "\n")
    (root / "TAG").write_text(NEW + "\n")
    (root / "UPGRADE-NOTE.md").write_text("# Upgrade note: next\n\nPrevious release: v0.2.5\n\n## What changed\n\n"
                                          "- the release's change\n\n## After the upgrade\n\nNothing.\n")
    (root / "ee").mkdir()
    (root / "ee" / "issue-radar-ee-0.1.0.zip").write_bytes(b"PK broken on purpose")
    (root / "ee.lock").write_text(f"# the pin\nzip=issue-radar-ee-0.1.0.zip\nsha256={'0' * 64}\ncommit={N}\nkirocrew={CORE}\n")
    sums = "".join(f"{hashlib.sha256((root / r).read_bytes()).hexdigest()}  {r}\n"
                   for r in ("COMMIT", "ee.lock", "ee/issue-radar-ee-0.1.0.zip"))
    (root / "SHA256SUMS").write_text(sums)
    return root


def test_u_channel_make_writes_a_channel_the_gateway_reads(tmp_path):
    rel = _release_module()
    like = tmp_path / "U-before.json"
    like.write_text(json.dumps({"notice": _notice("offered")}))
    out = tmp_path / "channel"
    r = subprocess.run([sys.executable, str(TRIAL / "u-channel.py"), "make", str(_bundle(tmp_path / "kirocrew-factory-x")),
                        "--like", str(like), "--out", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    index = rel.read_index((out / "latest" / "latest.json").read_bytes())
    assert index["version"] == NEW and index["kirocrew"] == CORE and index["commit"] == N
    bundle = out / NEW / index["bundle"]
    assert index["bundle"] == f"kirocrew-factory-{N[:12]}.zip"
    assert hashlib.sha256(bundle.read_bytes()).hexdigest() == index["sha256"]
    assert (out / NEW / "SHA256SUMS").read_text() == f"{index['sha256']}  {index['bundle']}\n"
    with zipfile.ZipFile(bundle) as z:   # one top folder, as the updater unpacks it
        assert {n.split("/", 1)[0] for n in z.namelist()} == {f"kirocrew-factory-{N[:12]}"}
        assert f"kirocrew-factory-{N[:12]}/ee/issue-radar-ee-0.1.0.zip" in z.namelist()
    note = (out / NEW / "UPGRADE-NOTE.md").read_bytes()
    assert note.startswith(f"# Upgrade note: {NEW}\n".encode()) and rel.changed_of(note) == (["- the release's change"], False)
    assert json.loads((out / "latest" / "latest.json").read_text())["previous"] == OLD
    # The bundle's own ee.lock pins the broken zip, and its SHA256SUMS that ee.lock, so the updater's
    # pin check passes and operation B is the one that fails (Claude's advisory on !387, round 1).
    folder = tmp_path / "kirocrew-factory-x"
    zip_sha = hashlib.sha256((folder / "ee" / "issue-radar-ee-0.1.0.zip").read_bytes()).hexdigest()
    assert f"sha256={zip_sha}\n" in (folder / "ee.lock").read_text()
    assert (folder / "ee.lock").read_text().startswith("# the pin\nzip=issue-radar-ee-0.1.0.zip\n")
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert digest == hashlib.sha256((folder / name).read_bytes()).hexdigest(), name
    rel.check_address("http://127.0.0.1:8765")   # the address the brief serves it at is one a gateway takes


def test_u_channel_make_refuses_a_take_without_a_notice_and_a_folder_without_commit(tmp_path):
    like = tmp_path / "U-before.json"
    like.write_text(json.dumps({"notice": {"state": "current"}}))
    r = subprocess.run([sys.executable, str(TRIAL / "u-channel.py"), "make", str(_bundle(tmp_path / "b")),
                        "--like", str(like), "--out", str(tmp_path / "c")], capture_output=True, text=True)
    assert r.returncode != 0 and "take U-before first" in r.stderr
    like.write_text(json.dumps({"notice": _notice("offered")}))
    (tmp_path / "b" / "COMMIT").unlink()
    r = subprocess.run([sys.executable, str(TRIAL / "u-channel.py"), "make", str(tmp_path / "b"),
                        "--like", str(like), "--out", str(tmp_path / "c")], capture_output=True, text=True)
    assert r.returncode != 0 and "no COMMIT" in r.stderr


EXPORT = """version: 1
bindings:
  - id: b1
    forge: stand
    settings:
      crew_writable_labels:
        - tier::1
      crew_idle_secs: 86400
    crews:
      - name: Triage
"""


def test_u_channel_setting_writes_and_replaces_the_one_release_channel(tmp_path):
    f = tmp_path / "export.yaml"
    f.write_text(EXPORT)
    cmd = [sys.executable, str(TRIAL / "u-channel.py"), "setting", str(f)]
    assert subprocess.run([*cmd, "https://stand.example/api/v4/projects/1/packages/generic/kirocrew-factory-rehearsal"]).returncode == 0
    assert subprocess.run([*cmd, "http://127.0.0.1:8765"]).returncode == 0
    text = f.read_text()
    assert text.count("release_channel:") == 1
    assert text == EXPORT.replace("      crew_idle_secs: 86400\n",
                                  "      crew_idle_secs: 86400\n      release_channel: http://127.0.0.1:8765\n")
    two = tmp_path / "two.yaml"
    two.write_text(EXPORT + "  - id: b2\n    settings:\n      crew_idle_secs: 60\n")
    r = subprocess.run([*cmd[:-1], str(two), "http://127.0.0.1:8765"], capture_output=True, text=True)
    assert r.returncode != 0 and "2 settings: blocks" in r.stderr
    r = subprocess.run([*cmd, "http://127.0.0.1:8765?x=1"], capture_output=True, text=True)
    assert r.returncode != 0


# ---------------------------------------------------------------- brief-U.md


def _flat(text):
    return " ".join(text.split())


def _section(text, heading):
    at = text.index(heading)
    nxt = text.find("\n## ", at + len(heading))
    return text[at:nxt if nxt > 0 else len(text)]


@pytest.mark.repo_wide   # #495: reads the real testenv/
def test_brief_u_runs_the_broken_bundle_first_and_takes_between_the_updates():
    b = (TRIAL / "brief-U.md").read_text(encoding="utf-8")
    flat = _flat(b)
    order = [flat.index(w) for w in ("`STAGE=U-start`", "`STAGE=U-before`", "python3 trial/break-bundle.py",
                                     "`STAGE=U-broken`", "Press **\"Try again\"**", "Finish the upgrade on <repository>")]
    assert order == sorted(order), order
    assert "python3 trial/u-channel.py make" in flat and "--bind 127.0.0.1" in flat
    never = _flat(_section(b, "## What you never do here"))
    for words in ("**Never run `install.sh` yourself**", "**Never resume the gateway by hand**",
                  "`ee-config gateway resume`", "Never merge the repository part's merge request"):
        assert words in never, words
    # The take block gives check.sh what it takes, for each stage.
    at = b.index("<!-- tester: take U -->")
    start = b.index("```bash\n", at) + len("```bash\n")
    block = b[start:b.index("\n```", start)]
    for stage in checks_u.STAGES:
        env = {"STAGE": stage, "FY_HOME": "/h", "FY_PORT": "5602", "PATH": "/usr/bin:/bin"}
        r = subprocess.run(["bash", "-c", "capture() { printf '%s\\0' \"$@\"; }\n" + block.replace("trial/check.sh", "capture")],
                           capture_output=True, text=True, env=env)
        argv = ["run.py", *r.stdout.split("\0")[:-1], "--run", "/tmp/r"]
        what, opts = check_run.parse(argv)
        assert what == "--take" and opts["stage"] == stage and opts["factory-home"] == ["/h"]
