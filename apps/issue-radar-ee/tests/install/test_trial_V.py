"""Trial V, the carrier trial (``checks/V.py``, it#v1 to it#v5; ``brief-V.md``). #405, the trial of
``docs/designs/carrier-by-uv.md``.

Two factory gateways are homes as ``install.sh factory`` leaves them, each with a stub
``bin/ee-config`` in its app, a ``kirocrew`` stub in its core for the dashboard token, and a fake
gateway on its port that signs the token in and answers ``/api/health`` and ``GET /gateway``. The
person's HOME holds what carrier leaves: ``~/.carrier/src/<commit>`` (git checkouts at real
commits), ``~/.carrier/bundles/stand-<commit12>/``, ``~/.issue-radar-ee/factories``; uv's tool
folder holds carrier-cli's ``direct_url.json``. The run holds the carrier commands' output.
"""
from __future__ import annotations

import http.server
import json
import os
import subprocess
import sys
import threading
import urllib.parse
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
E2E = EE / "testenv" / "e2e"
sys.path[:0] = [str(TRIAL / "checks"), str(TRIAL), str(E2E)]
import V as checks_v  # noqa: E402
import run as check_run  # noqa: E402
import step  # noqa: E402

CORE = "0.13.0"
TOKEN = "v-dash-token-0123456789"
CODE = "ssh://git@code.example/group/kirocrew-factory-installer"


class _Gw(http.server.BaseHTTPRequestHandler):
    merges: int = 0  # #568: how many repositories the gateway merges
    up = True

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/":
            ok = urllib.parse.parse_qs(url.query).get("token") == [TOKEN]
            self.send_response(200 if ok else 401)
            if ok:
                self.send_header("Set-Cookie", "kirocrew_session=v1; Path=/")
            self.end_headers()
            return
        if url.path == "/api/health":
            return self._send(200 if self.up else 503, {"ok": self.up})
        if "kirocrew_session=v1" not in (self.headers.get("Cookie") or "") or not self.headers.get("Origin"):
            return self._send(401, {"error": "not signed in"})
        if url.path == "/api/apps/issue-radar-ee/gateway":
            return self._send(200, {"merges": type(self).merges})
        return self._send(404, {})

    def _send(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass


def _serve(**attrs):
    h = type("_Gw_t", (_Gw,), attrs)
    srv = http.server.HTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _git_commit(folder: Path, text: str) -> str:
    """A git checkout at a real commit: carrier's source folder."""
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
    folder.mkdir(parents=True)
    (folder / "README.md").write_text(text)
    for argv in (["init", "-q"], ["add", "README.md"], ["commit", "-q", "-m", text]):
        subprocess.run(["git", "-C", str(folder), *argv], check=True, env=env, capture_output=True)
    return subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], check=True, env=env,
                          capture_output=True, text=True).stdout.strip()


def _package(home: Path, commit: str):
    pkg = home / "apps" / "issue-radar-ee" / "data" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "TAG").write_text(checks_v.stand_tag(commit) + "\n")
    (pkg / "COMMIT").write_text(commit + "\n")


def _state(home: Path, commit: str, previous: str, result: str = "ok"):
    (home / "factory.state.json").write_text(json.dumps(
        {"version": 1, "result": result, "commit": commit, "previous_commit": previous, "gateway": "running"}))


def _gateway(home: Path, commit: str, merges: int):
    """A factory home as install.sh factory leaves it, with its fake gateway; the server."""
    app = home / "apps" / "issue-radar-ee"
    (app / "bin").mkdir(parents=True)
    (app / "bin" / "ee-config").write_text(
        'case "$1" in gateway) echo running ;; export) cat "$KIROCREW_HOME/export.yaml" ;; *) exit 2 ;; esac\n')
    (home / "export.yaml").write_text(f"version: 1\nbindings: []\n# {home.name}\n")
    (home / ".ir-ee-factory").write_text(f"{home}\n")
    core = Path(f"{home}-core")
    (core / "lib" / "python3.12" / "site-packages" / f"kirocrew-{CORE}.dist-info").mkdir(parents=True)
    (core / "bin").mkdir()
    (core / ".ir-ee-factory-core").write_text(f"{home}\n")
    gw = _serve(merges=merges, up=True)
    (core / "bin" / "kirocrew").write_text(
        f'#!/bin/sh\n[ "$1" = token ] && echo "http://127.0.0.1:{gw.server_port}/?token={TOKEN}"\n')
    (core / "bin" / "kirocrew").chmod(0o755)
    _package(home, commit)
    return gw


def _direct_url(tools: Path, commit: str, url: str = CODE):
    d = tools / "carrier-cli" / "lib" / "python3.12" / "site-packages" / "carrier_cli-0.1.0.dist-info"
    d.mkdir(parents=True, exist_ok=True)
    (d / "direct_url.json").write_text(json.dumps(
        {"url": url, "vcs_info": {"vcs": "git", "requested_revision": commit, "commit_id": commit},
         "subdirectory": "carrier"}))


def _bundle(home_dir: Path, commit: str):
    b = home_dir / ".carrier" / "bundles" / checks_v.stand_tag(commit) / f"kirocrew-factory-{commit[:12]}"
    (b / "ee").mkdir(parents=True)
    (b / "COMMIT").write_text(commit + "\n")
    (b / "ee" / "issue-radar-ee-0.1.0.zip").write_bytes(b"PK")   # inside ~/.carrier: not by hand


def _out(run: Path, name: str, home: Path, port: int, commit: str, ok: bool = True):
    d = run / "carrier"
    d.mkdir(parents=True, exist_ok=True)
    tail = "setup check: no problem." if ok else "setup check: 1 problem (role_cannot_label)."
    (d / f"{name}.out").write_text(f"carrier: fetching {commit[:12]}\n"
                                   f"carrier: {home.name} on port {port} runs {checks_v.stand_tag(commit)}; {tail}\n")


@pytest.fixture
def trial(tmp_path, monkeypatch):
    """A good trial V: the install at A and its take, the upgrade to B, the added gateway."""
    home_dir = tmp_path / "person"
    home_dir.mkdir()
    monkeypatch.setenv("HOME", str(home_dir))
    tools = tmp_path / "uv-tools"
    monkeypatch.setenv("UV_TOOL_DIR", str(tools))
    src = home_dir / ".carrier" / "src"
    a = _git_commit(tmp_path / "a", "A")
    b = _git_commit(tmp_path / "b", "B")
    src.mkdir(parents=True)
    (tmp_path / "a").rename(src / a)
    (tmp_path / "b").rename(src / b)
    root = tmp_path / "e2e-t1-1"
    h1, h2 = root / "factory", root / "factory-2"
    run = tmp_path / "run"

    # 1-2: the one line at A, carrier install --commit A, the take.
    _direct_url(tools, a)
    _bundle(home_dir, a)
    gw1 = _gateway(h1, a, 1)
    p1 = gw1.server_port
    _state(h1, a, "0" * 40)
    _out(run, "install", h1, p1, a)
    reg = home_dir / ".issue-radar-ee" / "factories"
    reg.parent.mkdir()
    reg.write_text(f"{h1}\t{p1}\n")
    take = ["run.py", "--take", "--stage", "V-installed", "--run", str(run), "--own-home", str(tmp_path / "nohome"),
            "--factory-home", str(h1), "--factory-port", str(p1), "--commit-a", a]
    assert check_run.main(take) == 0

    # 3: the one line at B, carrier upgrade --commit B.
    _direct_url(tools, b)
    _bundle(home_dir, b)
    _package(h1, b)
    _state(h1, b, a)
    _out(run, "upgrade", h1, p1, b)

    # 4: carrier add --commit B.
    gw2 = _gateway(h2, b, 0)
    p2 = gw2.server_port
    reg.write_text(f"{h1}\t{p1}\n{h2}\t{p2}\n")
    _out(run, "add", h2, p2, b)

    args = ["run.py", "V", "--run", str(run), "--factory-home", str(h1), "--factory-port", str(p1),
            "--factory-home", str(h2), "--factory-port", str(p2), "--commit-a", a, "--commit-b", b]
    yield {"tmp": tmp_path, "home_dir": home_dir, "tools": tools, "a": a, "b": b, "h1": h1, "h2": h2, "p1": p1,
           "p2": p2, "run": run, "args": args, "take": take, "gw1": gw1.RequestHandlerClass,
           "gw2": gw2.RequestHandlerClass, "reg": reg}
    gw1.shutdown()
    gw2.shutdown()


def _status(t):
    return {k: v["status"] for k, v in step._latest(t["run"]).items()}


GOOD = {f"it#v{i}": "ok" for i in range(1, 6)} | {"it#k1": "ok"}


def test_v_a_good_trial_passes_every_check(trial):
    rc = check_run.main(trial["args"])
    recs = step._latest(trial["run"])
    assert _status(trial) == GOOD, {k: v["actual"] for k, v in recs.items()}
    assert rc == 0
    saved = json.loads((trial["run"] / "V-installed.json").read_text())
    assert saved["commit"] == trial["a"] and saved["tag"] == checks_v.stand_tag(trial["a"]) and saved["core"] == CORE
    assert saved["direct_url"]["vcs_info"]["commit_id"] == trial["a"] and saved["mark"] and saved["health"]
    assert oct((trial["run"] / "V-installed.json").stat().st_mode & 0o777) == "0o600"
    assert (trial["run"] / "own-manifest.json").is_file()   # the take also takes the own gateway's manifest


def _break(t, cid):
    a, b, h1, h2 = t["a"], t["b"], t["h1"], t["h2"]
    if cid == "it#v1":     # carrier from a folder, not the code host
        _direct_url(t["tools"], b, url="file:///home/p/kirocrew-factory-installer")
    elif cid == "it#v2":   # the install's end check found a problem
        _out(t["run"], "install", h1, t["p1"], a, ok=False)
    elif cid == "it#v3":   # a bundle unpacked by hand in HOME
        (t["home_dir"] / "Downloads").mkdir()
        (t["home_dir"] / "Downloads" / f"kirocrew-factory-{b[:12]}.zip").write_bytes(b"PK")
    elif cid == "it#v4":   # the upgrade did not keep the factory's settings
        (h1 / "export.yaml").write_text("version: 1\nbindings: []\n# changed\n")
    else:                  # the added gateway merges a repository
        t["gw2"].merges = 1


@pytest.mark.parametrize("broken", [c[0] for c in checks_v.CHECKS])
def test_v_fails_naming_the_check_that_is_broken(trial, broken, capsys):
    _break(trial, broken)
    rc = check_run.main(trial["args"])
    recs = step._latest(trial["run"])
    assert rc != 0 and recs[broken]["status"] == "mismatch", recs[broken]
    others = {k: v["status"] for k, v in recs.items() if k != broken and v["status"] != "ok"}
    assert not others, others
    assert f"first failed check: {broken}" in capsys.readouterr().out


@pytest.mark.parametrize("change, cid, words", [
    ("requested a tag", "it#v1", "requested 'v0.2.6'"),
    ("no direct_url", "it#v1", "no direct_url.json of carrier-cli"),
    ("installed at B", "it#v2", "COMMIT {B12} and TAG 'stand-{B12}', not {A12} and stand-{A12}"),
    ("no install.out", "it#v2", "no install.out under <run>/carrier/"),
    ("source not at its commit", "it#v3", "is not a checkout at that commit"),
    ("no bundle folder", "it#v3", "holds no bundle with COMMIT"),
    ("upgrade failed", "it#v4", "factory.state.json result 'verify'"),
    ("still at A", "it#v4", "COMMIT {A12} and TAG 'stand-{A12}', not {B12} and stand-{B12}"),
    ("another core", "it#v4", f"kirocrew {CORE} at V-installed"),
    ("upgrade found a problem", "it#v4", "upgrade.out ends with"),
    ("same home", "it#v5", "has gateway 1's home or port"),
    ("not listed", "it#v5", "is not a line of ~/.issue-radar-ee/factories"),
    ("add on port 1", "it#v5", "add.out ends with"),
])
def test_v_sees_each_way_a_step_goes_wrong(trial, change, cid, words):
    t = trial
    a, b, h1, h2 = t["a"], t["b"], t["h1"], t["h2"]
    args = list(t["args"])
    if change == "requested a tag":
        d = next(t["tools"].glob("carrier-cli/lib/*/site-packages/*/direct_url.json"))
        doc = json.loads(d.read_text())
        doc["vcs_info"]["requested_revision"] = "v0.2.6"
        d.write_text(json.dumps(doc))
    elif change == "no direct_url":
        next(t["tools"].glob("carrier-cli/lib/*/site-packages/*/direct_url.json")).unlink()
    elif change == "installed at B":
        p = t["run"] / "V-installed.json"
        doc = json.loads(p.read_text())
        doc.update(commit=b, tag=checks_v.stand_tag(b))
        p.write_text(json.dumps(doc))
    elif change == "no install.out":
        (t["run"] / "carrier" / "install.out").unlink()
    elif change == "source not at its commit":
        (t["home_dir"] / ".carrier" / "src" / a / ".git").rename(t["tmp"] / "moved.git")
    elif change == "no bundle folder":
        import shutil
        shutil.rmtree(t["home_dir"] / ".carrier" / "bundles" / checks_v.stand_tag(b))
    elif change == "upgrade failed":
        _state(h1, a, a, result="verify")
    elif change == "still at A":
        _package(h1, a)
    elif change == "upgrade found a problem":
        _out(t["run"], "upgrade", h1, t["p1"], b, ok=False)
    elif change == "another core":
        d = Path(f"{h1}-core") / "lib" / "python3.12" / "site-packages"
        (d / f"kirocrew-{CORE}.dist-info").rename(d / "kirocrew-0.14.0.dist-info")
    elif change == "same home":
        args[args.index(str(h2))] = str(h1)
        args[args.index(str(t["p2"]))] = str(t["p1"])
    elif change == "not listed":
        t["reg"].write_text(f"{h1}\t{t['p1']}\n")
    else:
        _out(t["run"], "add", h2, t["p1"], b)
    check_run.main(args)
    rec = step._latest(t["run"])[cid]
    words = words.format(A12=a[:12], B12=b[:12])
    assert rec["status"] == "mismatch" and words in rec["actual"], rec


def test_v_without_its_take_or_options_is_blocked(trial):
    t = trial
    (t["run"] / "V-installed.json").unlink()
    check_run.main(t["args"])
    recs = step._latest(t["run"])
    assert all(recs[f"it#v{i}"]["status"] == "blocked" for i in (1, 2, 4)), recs
    assert recs["it#v3"]["status"] == "ok" and recs["it#v5"]["status"] == "ok", recs
    assert check_run.main(t["take"]) == 0      # taken again for A: the checks read it
    same = [x if x != t["b"] else t["a"] for x in t["args"]]
    check_run.main(same)
    recs = step._latest(t["run"])
    assert all(recs[f"it#v{i}"]["status"] == "blocked" for i in range(1, 6)), recs
    assert "the same commit" in recs["it#v1"]["actual"]
    short = [x if x != t["b"] else t["b"][:12] for x in t["args"]]
    check_run.main(short)
    assert "full 40-character sha" in step._latest(t["run"])["it#v1"]["actual"]
    one = t["args"][:t["args"].index("--factory-home", 6)] + ["--commit-a", t["a"], "--commit-b", t["b"]]
    check_run.main(one)
    assert "twice" in step._latest(t["run"])["it#v1"]["actual"]
    other = [x if x != t["a"] else t["b"] for x in t["take"]]
    with pytest.raises(SystemExit):
        check_run.main(other[:other.index("--factory-port")])     # the take needs a port
    with pytest.raises(SystemExit):
        check_run.parse(["V", "--run", str(t["run"]), "--stage", "V-installed"])   # --stage goes with --take
    with pytest.raises(SystemExit):
        check_run.parse(["--take", "--run", str(t["run"]), "--stage", "V-upgraded"])


def test_v_a_take_for_another_commit_blocks_the_check(trial):
    t = trial
    p = t["run"] / "V-installed.json"
    doc = json.loads(p.read_text())
    doc["commit_a"] = "f" * 40
    p.write_text(json.dumps(doc))
    check_run.main(t["args"])
    rec = step._latest(t["run"])["it#v2"]
    assert rec["status"] == "blocked" and "was taken for ffffffffffff" in rec["actual"], rec


def test_v_ids_are_its_own():
    assert check_run.OPERATIONS["V"] == ("v", "V")
    checks, _fn = check_run.operation_checks("V")
    assert [c[0] for c in checks] == [f"it#v{i}" for i in range(1, 6)]


# ---------------------------------------------------------------- brief-V.md


def _flat(text):
    return " ".join(text.split())


def _block(text, marker):
    from test_trial_tester_brief import unwrap

    at = text.index(marker)
    start = text.index("```bash\n", at) + len("```bash\n")
    return unwrap(text[start:text.index("\n```", start)])


def _argv(block, env):
    r = subprocess.run(["bash", "-c", "capture() { printf '%s\\0' \"$@\"; }\n" + block.replace("trial/check.sh", "capture")],
                       capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", **env})
    assert r.returncode == 0, r.stderr
    return [*r.stdout.split("\0")[:-1], "--run", "/tmp/r"]   # parse() takes main's argv[1:]


@pytest.mark.repo_wide   # #495: reads the real testenv/
def test_brief_v_runs_the_person_s_commands_in_order_and_unpacks_nothing():
    b = (TRIAL / "brief-V.md").read_text(encoding="utf-8")
    flat = _flat(b)
    order = [flat.index(w) for w in (
        'uv tool install "git+ssh://$CODE@$A#subdirectory=carrier"', 'carrier install --commit "$A"',
        "--stage V-installed", 'uv tool install --force "git+ssh://$CODE@$B#subdirectory=carrier"',
        'carrier upgrade "$FY_HOME" --commit "$B"', 'carrier add --commit "$B"')]
    assert order == sorted(order), order
    for name in checks_v.OUTS:   # each carrier command's output where the checks read it
        assert f'| tee "$TRIAL_RUN/carrier/{name}.out"' in flat, name
    assert "unzip" not in b.split("## What you never do here")[0]
    never = _flat(b[b.index("## What you never do here"):])
    for words in ("**Never download, unzip or unpack a bundle or an EE zip**", "never run `install.sh`",
                  "**Never install carrier but by the one line**"):
        assert words in never, words
    # Every home and port is a line of made.jsonl before carrier makes it, the root first, so
    # trial-clean.sh uninstalls the homes and then deletes the root.
    prep = _block(b, "<!-- tester: prepare V -->")
    assert prep.index('made.py "$TRIAL_RUN" home "$E2E_ROOT"\n') < prep.index("mkdir -m 700 \"$E2E_ROOT\"")
    for home in ("factory", "factory-2"):
        assert f'made.py "$TRIAL_RUN" home "$E2E_ROOT/{home}"' in prep
    assert '"$HOME" > "$E2E_ROOT/factory.user-home"' in prep


@pytest.mark.repo_wide   # #495: reads the real testenv/
def test_brief_v_take_and_tester_check_give_check_sh_what_it_takes():
    a, b = "a" * 40, "b" * 40
    brief = (TRIAL / "brief-V.md").read_text(encoding="utf-8")
    what, opts = check_run.parse(_argv(_block(brief, "<!-- tester: take V -->"),
                                       {"FY_HOME": "/h", "FY_PORT": "5602", "A": a}))
    assert what == "--take" and opts["stage"] == "V-installed" and opts["commit-a"] == a
    assert opts["factory-home"] == ["/h"] and opts["factory-port"] == ["5602"]
    tester = (TRIAL / "tester.md").read_text(encoding="utf-8")
    what, opts = check_run.parse(_argv(_block(tester, "<!-- tester: check V -->"),
                                       {"FY_HOME": "/h", "FY_PORT": "5602", "FY2_HOME": "/h2", "FY2_PORT": "5603",
                                        "A": a, "B": b}))
    assert what == "V" and opts["factory-home"] == ["/h", "/h2"] and opts["factory-port"] == ["5602", "5603"]
    assert (opts["commit-a"], opts["commit-b"]) == (a, b)
