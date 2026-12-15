"""The life-cycle trial's check frame and common checks (docs/designs/lifecycle-stand.md, step 1).

Run: python3 -m pytest tests/install/test_trial_check.py

`testenv/trial/check.sh` with it#k1 to it#k3, `made.jsonl`, `leakscan.py --pattern` and the
JSON-escaped needles, and `step.py` with the page `it`. Fake gateways and a loopback fake forge;
nothing here needs a stand, a token or a network.
"""

from __future__ import annotations

import http.server
import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
E2E = EE / "testenv" / "e2e"
sys.path[:0] = [str(TRIAL / "checks"), str(TRIAL), str(E2E)]
import common  # noqa: E402
import made  # noqa: E402
import run as check_run  # noqa: E402
import step  # noqa: E402

TOKEN = "glpat-AbCdEfGhIjKlMnOpQrSt"     # a made value: caught by its pattern
SECRET = 'seed-owner-"x"/value-0123'      # a stand secret given as an --also file


def check(*args, env=None):
    return subprocess.run(["bash", str(TRIAL / "check.sh"), *args], capture_output=True, text=True,
                          timeout=120, env={**os.environ, **(env or {})})


@pytest.fixture
def trial(tmp_path):
    """A run folder with one --also secret, a throwaway gateway (E2E_ROOT) and a clean scan."""
    run = tmp_path / "run"
    (run / "also").mkdir(parents=True)
    (run / "also" / "seed-owner-token").write_text(SECRET + "\n")
    gw = tmp_path / "e2e-1"
    crew = gw / "home" / ".kiro" / "crew"
    (crew / "sessions" / "s1").mkdir(parents=True)
    (crew / "sessions" / "s1" / "log.jsonl").write_text('{"text": "hello"}\n')
    (gw / "run").mkdir()
    (gw / "run" / "gateway.out").write_text("started\n")
    return run, gw, crew


def k1(run, gw):
    return common.k1(run, None, [gw], [])


# ---------------------------------------------------------------- it#k1

def test_k1_passes_on_a_clean_gateway(trial):
    run, gw, _ = trial
    status, actual = k1(run, gw)
    assert status == "ok", actual


@pytest.mark.parametrize("planted", [
    SECRET,                                    # a stand secret as written
    json.dumps(SECRET)[1:-1],                  # the same, JSON-escaped in a transcript
    TOKEN,                                     # a token made during the run
])
def test_k1_fails_on_a_key_in_a_transcript(trial, planted):
    run, gw, crew = trial
    (crew / "sessions" / "s1" / "log.jsonl").write_text('{"text": "%s"}\n' % planted)
    status, actual = k1(run, gw)
    assert status == "mismatch", actual
    out = (run / "k1-scan.txt").read_text()
    assert "sessions/s1/log.jsonl" in out and planted not in out and SECRET not in out


PASSWORD = "Pw-of-the-person-0123456789"    # #459: <run>/also/person-password


def test_k1_finds_the_persons_password_planted_in_a_report(trial):
    """#459: the person's GitLab password is a needle like every also/ file."""
    run, gw, _ = trial
    (run / "also" / "person-password").write_text(PASSWORD + "\n")
    assert k1(run, gw)[0] == "ok"
    (run / "report.md").write_text(f"# Report\nsigned in with {PASSWORD}\n")
    status, actual = k1(run, gw)
    assert status == "mismatch", actual
    assert PASSWORD not in (run / "k1-scan.txt").read_text()


def test_k1_scans_the_api_answers_the_checks_read(trial):
    run, gw, _ = trial
    (run / "api").mkdir()
    (run / "api" / "0001-gitlab-projects-200.json").write_text(json.dumps({"token": TOKEN}))
    assert k1(run, gw)[0] == "mismatch"


def test_k1_scans_the_outputs_of_the_commands_the_checks_ran(trial):
    # host.py saves every command's output under <run>/host/ (the move's checks).
    run, gw, _ = trial
    (run / "host").mkdir()
    (run / "host" / "trial_server-0001-cat-0.txt").write_text(f"$ cat x\n{SECRET}\n")
    status, actual = k1(run, gw)
    assert status == "mismatch", actual
    assert "host/trial_server-0001-cat-0.txt" in (run / "k1-scan.txt").read_text()


@pytest.mark.parametrize("where", [".config/glab-cli/config.yml", ".env", ".config/gh/hosts.yml"])
def test_k1_does_not_scan_where_keys_belong(trial, where):
    run, gw, _ = trial
    p = gw / "home" / where
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"token: {TOKEN}\nother: {SECRET}\n")
    status, actual = k1(run, gw)
    assert status == "ok", actual


def test_k1_never_scans_its_own_needles_or_the_browser_storage(trial):
    run, gw, _ = trial
    (run / "browser").mkdir()
    (run / "browser" / "state.json").write_text(json.dumps({"cookie": TOKEN}))
    assert k1(run, gw)[0] == "ok"


# ---------------------------------------------------------------- it#k2

@pytest.fixture
def own(tmp_path):
    """A fake real HOME with an own gateway: config, an app, shims, a login service, a chat."""
    home = tmp_path / "real-home"
    crew = home / ".kiro" / "crew"
    (crew / "apps" / "some-app" / "data").mkdir(parents=True)
    (crew / "config.json").write_text('{"port": 5476}\n')
    (crew / "apps" / "some-app" / "app.json").write_text('{"id": "some-app"}\n')
    (crew / "apps" / "some-app" / "data" / "cache.json").write_text("{}\n")
    (crew / "sessions").mkdir()
    (crew / "sessions" / "chat.jsonl").write_text("hi\n")
    (home / ".issue-radar-ee" / "bin").mkdir(parents=True)
    (home / ".issue-radar-ee" / "bin" / "glab").write_text("#!/bin/sh\n")
    (home / "Library" / "LaunchAgents").mkdir(parents=True)
    (home / "Library" / "LaunchAgents" / "dev.kirocrew.gateway.plist").write_text("<plist/>\n")
    return home


def test_k2_passes_when_nothing_changed_and_a_chat_did(tmp_path, own):
    run = tmp_path / "run"
    common.take(run, own)
    (own / ".kiro" / "crew" / "sessions" / "chat.jsonl").write_text("hi\nmore\n")
    (own / ".kiro" / "crew" / "apps" / "some-app" / "data" / "cache.json").write_text('{"x": 1}\n')
    status, actual = common.k2(run, own)
    assert status == "ok", actual


@pytest.mark.parametrize("change", ["config", "app", "shim", "mode", "sandbox-plist"])
def test_k2_fails_on_a_change_to_the_own_gateway(tmp_path, own, change):
    run = tmp_path / "run"
    common.take(run, own)
    crew = own / ".kiro" / "crew"
    if change == "config":
        (crew / "config.json").write_text('{"port": 5490}\n')
    elif change == "app":
        (crew / "apps" / "issue-radar-ee").mkdir()
        (crew / "apps" / "issue-radar-ee" / "app.json").write_text("{}\n")
    elif change == "shim":
        (own / ".issue-radar-ee" / "bin" / "glab").write_text("#!/bin/sh\nexit 1\n")
    elif change == "mode":
        (own / ".issue-radar-ee" / "bin" / "glab").chmod(0o755)
    else:
        (own / "Library" / "LaunchAgents" / "issue-radar-ee.sandbox.1.plist").write_text("<plist/>\n")
    status, actual = common.k2(run, own)
    assert status == "mismatch", actual


@pytest.mark.parametrize("where", ["pointer", "workspace", "crew-ws", "settings"])
def test_k2_sees_what_a_factory_gateway_wrote_into_the_own_gateways_folders(tmp_path, own, where):
    """#238: a pointer in ~/.kiro/crew/run, the core's default workspace, the default crews'
    work folders and ~/.kiro/settings are compared by the names in them."""
    for d in (".kiro/crew/run", "workplace/kirocrew-workspace", "ee-ws", ".kiro/settings"):
        (own / d).mkdir(parents=True, exist_ok=True)
    (own / ".kiro" / "crew" / "run" / "gateway-5476.pid").write_text("1\n")  # the own gateway's: not compared
    run = tmp_path / "run"
    common.take(run, own)
    (own / ".kiro" / "crew" / "run" / "gateway-5476.pid").write_text("2\n")
    assert common.k2(run, own)[0] == "ok"
    new = {"pointer": ".kiro/crew/run/gateway-5490.home", "workspace": "workplace/kirocrew-workspace/dashboard_crew-c_1",
           "crew-ws": "ee-ws/c_aaaaaa1", "settings": ".kiro/settings/cli.json"}[where]
    (own / new).mkdir() if where in ("workspace", "crew-ws") else (own / new).write_text("x\n")
    status, actual = common.k2(run, own)
    assert status == "mismatch" and "(names)" in actual, actual


@pytest.mark.parametrize("taken_before_442", [False, True])
def test_k2_passes_when_only_the_working_gateways_housekeeping_went(tmp_path, own, taken_before_442):
    """#442: the working gateway reclaims its subagent_*, cron_* and memory-consolidation_*
    work folders while the trial runs; it#k2 leaves them out and passes."""
    ws = own / "workplace" / "kirocrew-workspace"
    for n in ("dashboard_crew-c_1", "subagent_ab12", "subagent_cd34", "cron_j1_r1", "memory-consolidation_s_c"):
        (ws / n).mkdir(parents=True)
    run = tmp_path / "run"
    if taken_before_442:  # a manifest an older kit took still names them
        common.take(run, own)
        m = json.loads((run / "own-manifest.json").read_text())
        m[f"{ws} (names)"]["names"] = sorted(os.listdir(ws))
        (run / "own-manifest.json").write_text(json.dumps(m))
    else:
        common.take(run, own)
        assert "subagent_ab12" not in (run / "own-manifest.json").read_text()
    for n in ("subagent_ab12", "subagent_cd34", "cron_j1_r1", "memory-consolidation_s_c"):
        (ws / n).rmdir()
    (ws / "subagent_ef56").mkdir()
    status, actual = common.k2(run, own)
    assert status == "ok", actual


def test_k2_fails_when_another_folder_went_beside_the_housekeeping(tmp_path, own):
    ws = own / "workplace" / "kirocrew-workspace"
    for n in ("dashboard_crew-c_1", "subagent_ab12"):
        (ws / n).mkdir(parents=True)
    run = tmp_path / "run"
    common.take(run, own)
    (ws / "subagent_ab12").rmdir()
    (ws / "dashboard_crew-c_1").rmdir()
    status, actual = common.k2(run, own)
    assert status == "mismatch" and "kirocrew-workspace (names)" in actual, actual


def test_k2_housekeeping_is_only_left_out_where_the_list_says(tmp_path, own):
    """A subagent_* name in ~/ee-ws is not the working gateway's housekeeping."""
    (own / "ee-ws" / "subagent_ab12").mkdir(parents=True)
    (own / "ee-ws" / "c_1").mkdir()
    run = tmp_path / "run"
    common.take(run, own)
    (own / "ee-ws" / "subagent_ab12").rmdir()
    assert common.k2(run, own)[0] == "mismatch"
    import gateway
    assert all(why for _rel, _pat, why in gateway.HOUSEKEEPING)


def test_k2_reports_what_the_core_writes_with_no_setting_and_passes(tmp_path, own):
    run = tmp_path / "run"
    common.take(run, own)
    (own / ".kiro" / "crew-auth-staging").mkdir(parents=True)
    (own / ".kiro" / "settings").mkdir(parents=True)
    (own / ".kiro" / "settings" / "mcp.lock").write_text("")
    status, actual = common.k2(run, own)
    assert status == "ok", actual
    assert "crew-auth-staging" in actual and "mcp.lock" in actual and "#238" in actual


def test_k2_without_a_manifest_is_blocked(tmp_path, own):
    assert common.k2(tmp_path / "run", own)[0] == "blocked"


# ---------------------------------------------------------------- it#k3 and made.jsonl

class _Forge(http.server.BaseHTTPRequestHandler):
    present: set[str] = set()
    TOKEN = "person-token-0123456789"

    def do_GET(self):  # noqa: N802
        signed = self.TOKEN in (self.headers.get("PRIVATE-TOKEN", "") + self.headers.get("Authorization", ""))
        hit = signed and (self.path.endswith("/user") or any(self.path.endswith(p) for p in self.present))
        body = b'{"id": 1}' if hit else b'{"message": "404 Not found"}'
        self.send_response(200 if hit else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


@pytest.fixture
def fake_forge():
    srv = http.server.HTTPServer(("127.0.0.1", 0), _Forge)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _Forge.present = set()
    yield f"http://127.0.0.1:{srv.server_port}", _Forge.present
    srv.shutdown()


def test_made_refuses_what_the_trial_does_not_know(tmp_path):
    for kind, ident, forge in [("vm", "x", ""), ("repository", "a/b", ""), ("home", "", ""),
                               ("repository", "a/b", "bitbucket")]:
        with pytest.raises(ValueError):
            made.add(tmp_path, kind, ident, forge)
    r = subprocess.run([sys.executable, str(TRIAL / "made.py"), str(tmp_path), "home", "/x", "--by", "t"],
                       capture_output=True, text=True)
    assert r.returncode == 0 and made.read(tmp_path)[0]["by"] == "t"


@pytest.mark.parametrize("forge_kind, path", [("gitlab", "ee-trial%2Ftrial-1"), ("github", "/repos/acct/trial-1")])
def test_k3_fails_while_a_made_thing_is_left(tmp_path, fake_forge, forge_kind, path):
    base, present = fake_forge
    run = tmp_path / "run"
    ident = "ee-trial/trial-1" if forge_kind == "gitlab" else "acct/trial-1"
    made.add(run, "repository", ident, forge_kind)
    home = tmp_path / "factory"
    made.add(run, "home", str(home))
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    made.add(run, "port", str(srv.getsockname()[1]))
    home.mkdir()
    present.add(path)
    tok = tmp_path / "person-token"
    tok.write_text(_Forge.TOKEN + "\n")
    out = check("--after", "--run", str(run), "--forge", forge_kind, "--api-base", base, "--token-file", str(tok),
                "--own-home", str(tmp_path / "nohome"), env={"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin"})
    assert out.returncode != 0
    rec = step._latest(run)["it#k3"]
    assert rec["status"] == "mismatch" and "3 of 3 left" in rec["actual"], rec
    # Everything gone: it passes.
    present.clear()
    home.rmdir()
    srv.close()
    common.take(run, tmp_path / "nohome")
    out = check("--after", "--run", str(run), "--forge", forge_kind, "--api-base", base, "--token-file", str(tok),
                "--own-home", str(tmp_path / "nohome"))
    assert step._latest(run)["it#k3"]["status"] == "ok", out.stdout + out.stderr
    assert out.returncode == 0, out.stdout + out.stderr


@pytest.mark.parametrize("token", [None, "wrong-token-0123456789"])
def test_k3_without_a_token_that_reads_the_forge_is_blocked(tmp_path, fake_forge, token):
    # A private repository answers 404 to anyone: without the person's token that proves nothing.
    base, _ = fake_forge
    run = tmp_path / "run"
    made.add(run, "repository", "ee-trial/trial-1", "gitlab")
    args = ["--after", "--run", str(run), "--forge", "gitlab", "--api-base", base, "--own-home", str(tmp_path)]
    if token:
        (tmp_path / "t").write_text(token)
        args += ["--token-file", str(tmp_path / "t")]
    out = check(*args)
    rec = step._latest(run)["it#k3"]
    assert out.returncode != 0 and rec["status"] == "blocked" and "a 404 without it proves nothing" in rec["actual"]


def test_gitlab_without_its_address_is_refused(tmp_path):
    out = check("--after", "--run", str(tmp_path / "run"), "--forge", "gitlab")
    assert out.returncode != 0 and "needs --api-base" in out.stderr


def test_leakscan_a_bad_pattern_is_a_usage_error(tmp_path):
    sec = tmp_path / "s.yaml"
    sec.write_text("")
    r = subprocess.run([sys.executable, str(E2E / "leakscan.py"), str(sec), "--pattern", "([", "--", str(sec)],
                       capture_output=True, text=True)
    assert r.returncode == 2 and "bad --pattern" in r.stdout


def test_k3_a_login_service_still_registered_fails(tmp_path, monkeypatch):
    run = tmp_path / "run"
    made.add(run, "label", "issue-radar-ee.factory.123")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    fake = bin_ / "launchctl"
    fake.write_text("#!/bin/sh\nexit ${LAUNCHCTL_RC:-0}\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:/usr/bin:/bin")
    assert common.k3(run, {})[0] == "mismatch"
    monkeypatch.setenv("LAUNCHCTL_RC", "113")
    assert common.k3(run, {})[0] == "ok"


# ---------------------------------------------------------------- the frame

def test_a_check_that_dies_before_logging_fails_the_verdict(tmp_path):
    run = tmp_path / "run"
    checks = [("it#a1", "answers", "yes"), ("it#a2", "service", "registered")]

    def a1():
        step.log(run, "it#a1", "ok", "yes", "answers")

    def dies():
        raise RuntimeError("the gateway went away")

    assert check_run.run_checks(run, checks, [a1, dies]) != 0
    recs = step._latest(run)
    assert recs["it#a1"]["status"] == "ok" and recs["it#a2"]["status"] == "not_checked"
    assert json.loads((run / "verdict.json").read_text())["verdict"] == "incomplete"


def test_an_unknown_operation_is_refused(tmp_path, monkeypatch):
    out = check("Z", "--forge", "github", "--run", str(tmp_path / "run"))
    assert out.returncode != 0 and "unknown operation 'Z'" in out.stderr
    # A known operation whose checks come with a later step is refused too, naming it (every
    # operation of the beta is built now: one with no module stands in for such a step).
    monkeypatch.setitem(check_run.OPERATIONS, "E", ("x", "op_not_built"))
    with pytest.raises(SystemExit, match="not built yet"):
        check_run.operation_checks("E")


def test_an_operations_checks_run_before_k1_and_every_id_starts_not_checked(tmp_path, trial, monkeypatch):
    run, gw, crew = trial
    calls = []

    class Op:
        CHECKS = [("it#b1", "accounts", "the factory's own")]

        @staticmethod
        def run(ctx):
            calls.append(step._latest(ctx.run).get("it#k1", {}).get("status"))
            (ctx.run / "api").mkdir(exist_ok=True)
            (ctx.run / "api" / "answer.json").write_text(json.dumps({"t": TOKEN}))
            step.log(ctx.run, "it#b1", "ok", "", "fine")

    monkeypatch.setitem(sys.modules, "op2", Op)
    rc = check_run.main(["run.py", "2", "--forge", "github", "--run", str(run), "--gateway", str(gw)])
    assert calls == ["not_checked"]          # k1 had its record, and ran after
    recs = step._latest(run)
    assert recs["it#b1"]["status"] == "ok" and recs["it#k1"]["status"] == "mismatch" and rc != 0


# ---------------------------------------------------------------- step.py

def test_step_report_lists_it_records_in_order_and_keeps_the_page(tmp_path):
    run = tmp_path / "run"
    step.init_steps(run, [("it#k10", "ten", ""), ("it#k2", "two", ""), ("it#a1", "a", "")])
    step.log(run, "it#k2", "ok", "", "fine")
    recs = step._latest(run)
    assert {r["page"] for r in recs.values()} == {"it"}
    step.verdict(run)
    step.report(run, run / "report.md")
    rows = [ln.split("`")[1] for ln in (run / "report.md").read_text().splitlines() if ln.startswith("| `")]
    assert rows == ["it#a1", "it#k2", "it#k10"]


def test_step_still_reads_the_e2e_scenario_and_sorts_its_ids(tmp_path):
    run = tmp_path / "run"
    step.init(run, E2E / "scenario.v0.1.md")
    recs = step._latest(run)
    assert recs and all(sid.startswith("e2e#") and r["page"] == "e2e" for sid, r in recs.items())
    step.log(run, "e2e#d3", "ok", "", "no hit")
    assert step._latest(run)["e2e#d3"]["page"] == "e2e"
    step.verdict(run)
    step.report(run, run / "report.md")
    rows = [ln.split("`")[1] for ln in (run / "report.md").read_text().splitlines() if ln.startswith("| `")]
    assert rows == sorted(rows, key=lambda s: (s[4], int(s[5:])))


def test_leakscan_existing_calls_are_unchanged(tmp_path):
    sec = tmp_path / "secrets.yaml"
    sec.write_text('crew: "abcdefghijklmnop"\nshort: "abc"\n')
    (tmp_path / "f.txt").write_text("x abcdefghijklmnop y abc\n")
    r = subprocess.run([sys.executable, str(E2E / "leakscan.py"), str(sec), "--", str(tmp_path / "f.txt")],
                       capture_output=True, text=True)
    assert r.returncode == 1 and "value of crew" in r.stdout and "abcdefghijklmnop" not in r.stdout
    assert "short" not in r.stdout


# ---------------------------------------------------------------- operation C: the checks of add (#198)

import hashlib  # noqa: E402
import urllib.parse  # noqa: E402

import C as checks_c  # noqa: E402

GW_TOKEN = "dash-token-0123456789"


class _Gw(http.server.BaseHTTPRequestHandler):
    """A factory gateway's dashboard: a sign-in by ?token= gives a cookie; the API needs it."""
    answers: dict = {}

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/":
            ok = urllib.parse.parse_qs(url.query).get("token") == [GW_TOKEN]
            self.send_response(200 if ok else 403)
            if ok:
                self.send_header("Set-Cookie", "kirocrew=1; Path=/")
            self.end_headers()
            return
        signed = "kirocrew=1" in (self.headers.get("Cookie") or "")
        body = self.answers.get(url.path.removeprefix("/api/apps/issue-radar-ee")) if signed else None
        self.send_response(200 if body is not None else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body if body is not None else {"error": "not_found"}).encode())

    def log_message(self, *_):
        pass


def _serve(handler):
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _put_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def _gateway(tmp_path, n, answers, roles):
    """A home and core as install.sh factory makes them, with a dashboard answering *answers*."""
    home = tmp_path / f"factory-{n}"
    data = home / "apps" / "issue-radar-ee" / "data"
    (home / ".ir-ee-factory").parent.mkdir(parents=True, exist_ok=True)
    (home / ".ir-ee-factory").write_text("")
    (home / "apps" / "issue-radar-ee" / "app.json").parent.mkdir(parents=True, exist_ok=True)
    (home / "apps" / "issue-radar-ee" / "app.json").write_text('{"id": "issue-radar-ee"}\n')
    _put_json(data / "roles.json", roles)
    core = Path(f"{home}-core")
    (core / "bin").mkdir(parents=True)
    (core / ".ir-ee-factory-core").write_text("v0.13.0\n")
    handler = type(f"Gw{n}", (_Gw,), {"answers": answers})
    srv = _serve(handler)
    kc = core / "bin" / "kirocrew"
    kc.write_text(f"#!/bin/sh\necho \"Open http://127.0.0.1:{srv.server_port}/?token={GW_TOKEN}\"\n")
    kc.chmod(0o755)
    # #568: how many repositories it merges; no gateway-wide switch and no "holds".
    answers["/gateway"] = {"merges": 1 if n == 1 else 0, "file": str(data / "gateway-switches.json")}
    return home, srv


class _ForgeC(http.server.BaseHTTPRequestHandler):
    routes: dict = {}

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(url.query)
        path = url.path + (f"?state={q['state'][0]}" if "state" in q else "")
        body = self.routes.get(path) if q.get("page", ["1"]) == ["1"] else []
        self.send_response(200 if body is not None else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body if body is not None else {"message": "404"}).encode())

    def log_message(self, *_):
        pass


def _claim(crew, phase="resolved"):
    return f"👻 claim\n<!-- kirocrew-crew v=1 id={crew} phase={phase} pr=1 updated=2026-11-21T00:00:00Z -->"


def _forge_routes(kind, repo="ee-trial/trial-1"):
    """Issue 1 handled by gateway 2's crew c2 (gateway 1's c1 yielded), issue 2 by c1."""
    tri, mrg = "tri-bot", "merge-bot"
    if kind == "gitlab":
        p = f"/api/v4/projects/{urllib.parse.quote(repo, safe='')}"
        label = lambda: [{"action": "add", "label": {"name": "tier::1"}, "user": {"username": tri}}]  # noqa: E731
        return {
            f"{p}/issues/1/notes": [{"body": _claim("c1", "yielded")}, {"body": _claim("c2")}],
            f"{p}/issues/2/notes": [{"body": _claim("c1")}],
            f"{p}/merge_requests?state=all": [
                {"iid": 5, "description": "Fixes #1", "state": "merged", "merged_by": {"username": mrg}},
                {"iid": 6, "description": "Fixes #2", "state": "merged", "merged_by": {"username": mrg}}],
            f"{p}/issues/1/resource_label_events": label(),
            f"{p}/issues/2/resource_label_events": label(),
        }
    p = f"/repos/{repo}"
    label = lambda: [{"event": "labeled", "label": {"name": "tier::1"}, "actor": {"login": tri}}]  # noqa: E731
    return {
        f"{p}/issues/1/comments": [{"body": _claim("c1", "yielded")}, {"body": _claim("c2")}],
        f"{p}/issues/2/comments": [{"body": _claim("c1")}],
        f"{p}/pulls?state=all": [{"number": 5, "body": "Fixes #1", "merged_at": "2026-11-21T00:00:00Z"},
                                 {"number": 6, "body": "Fixes #2", "merged_at": "2026-11-21T00:00:00Z"}],
        f"{p}/pulls/5": {"merged_by": {"login": mrg}},
        f"{p}/pulls/6": {"merged_by": {"login": mrg}},
        f"{p}/issues/1/events": label(),
        f"{p}/issues/2/events": label(),
    }


@pytest.fixture
def add_trial(tmp_path, monkeypatch):
    """Gateway 1 and the gateway 2 the add made, as they should be after a good add."""
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    monkeypatch.setenv("HOME", str(home_dir))
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "launchctl").write_text("#!/bin/sh\nexit 0\n")   # every service is registered
    (bin_ / "launchctl").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:/usr/bin:/bin")
    acting = {"triage": {"code_host": "tri-bot"}, "merge": {"code_host": "merge-bot"}}
    a1 = {"/acting-as": {**acting, "crews": {"c1": {"code_host": "crew-1"}}}}
    roles1 = {"version": 1, "credentials": {"tri": {"kind": "file", "path": "~/s.yaml", "key": "triager_token"},
                                            "mrg": {"kind": "crew-vault", "name": "merger"}},
              "forges": {"gitlab": {"roles": {"triager": "tri", "merger": "mrg"}}}, "bindings": {}}
    home1, srv1 = _gateway(tmp_path, 1, a1, roles1)
    a2 = {"/acting-as": {**acting, "crews": {"c2": {"code_host": "crew-2"}, "tc2": {"code_host": "tri-bot"}}},
          "/crews": {"crews": [{"id": "c2", "status": "idle"}, {"id": "tc2", "status": "paused"}]}}
    # #568: an added gateway's rows name no merger and no triager, and both are off on each binding.
    roles2 = {"version": 1, "credentials": {"crew-2": {"kind": "file", "path": "~/s.yaml", "key": "crew_token"}},
              "forges": {"gitlab": {"roles": {}}},
              "bindings": {"b1": {"roles": {}, "crews": {"c2": "crew-2"}, "merger_off": True, "triager_off": True}}}
    home2, srv2 = _gateway(tmp_path, 2, a2, roles2)
    data2 = home2 / "apps" / "issue-radar-ee" / "data"
    _put_json(data2 / "triage-crews.json", {"version": 1, "crews": {"tc2": {"binding": "b1"}}})
    (data2 / "steps").mkdir()
    (data2 / "steps" / "b1.reconcile.jsonl").write_text('{"step": "reconcile"}\n')   # another step may run
    hexed = hashlib.sha256(os.path.realpath(data2).encode()).hexdigest()[:12]
    secrets = home_dir / ".issue-radar-ee" / "gw" / hexed / "secrets" / "secrets.yaml"
    secrets.parent.mkdir(parents=True)
    secrets.write_text("crew_token: value-of-crew\n")
    run = tmp_path / "run"
    common.take(run, tmp_path / "nohome")
    checks_c.take(run, home1)
    forge = _serve(_ForgeC)
    tok = tmp_path / "person-token"
    tok.write_text("person-token-0123456789\n")
    yield {"run": run, "home1": home1, "home2": home2, "port1": srv1.server_port, "port2": srv2.server_port,
           "a2": a2, "roles2": roles2, "data2": data2, "forge": forge, "token": tok, "bundle": tmp_path / "bundle.yaml"}
    for s in (srv1, srv2, forge):
        s.shutdown()


def _check_c(t, kind="gitlab", routes=None):
    _ForgeC.routes = routes if routes is not None else _forge_routes(kind)
    args = ["run.py", "C", "--forge", kind, "--run", str(t["run"]), "--repo", "ee-trial/trial-1",
            "--issue", "1", "--issue", "2", "--api-base", f"http://127.0.0.1:{t['forge'].server_port}",
            "--token-file", str(t["token"]), "--bundle", str(t["bundle"]),
            "--factory-home", str(t["home1"]), "--factory-port", str(t["port1"]),
            "--factory-home", str(t["home2"]), "--factory-port", str(t["port2"])]
    rc = check_run.main(args)
    return rc, step._latest(t["run"])


@pytest.mark.parametrize("kind", ["gitlab", "github"])
def test_c_a_good_add_passes_every_check(add_trial, kind):
    rc, recs = _check_c(add_trial, kind)
    bad = {k: v for k, v in recs.items() if v["status"] != "ok"}
    assert rc == 0 and not bad, bad
    assert "c2" in recs["it#f4"]["actual"] and "merge-bot" in recs["it#f4"]["actual"]


def _break(t, what):
    routes = _forge_routes("gitlab")
    p = f"/api/v4/projects/{urllib.parse.quote('ee-trial/trial-1', safe='')}"
    if what == "it#f1":
        (t["home1"] / "apps" / "issue-radar-ee" / "app.json").write_text('{"id": "changed"}\n')
    elif what == "it#f2":
        t["roles2"]["bindings"]["b1"]["roles"]["triager"] = "tri"
        _put_json(t["data2"] / "roles.json", t["roles2"])
    elif what == "it#f3":
        (t["data2"] / "steps" / "b1.merger.jsonl").write_text('{"step": "merger"}\n')
    elif what == "it#f4":
        routes[f"{p}/issues/1/notes"] = [{"body": _claim("c1")}]
    elif what == "it#f5":
        routes[f"{p}/merge_requests?state=all"].append({"iid": 7, "description": "Closes #2", "state": "opened"})
    elif what == "it#f7":  # the add carried gateway 1's crew c1 (#392)
        t["a2"]["/acting-as"]["crews"]["c1"] = {"code_host": "crew-1"}
    else:
        t["bundle"].write_text("second gateway bundle\n")
    return routes


@pytest.mark.parametrize("broken", [c[0] for c in checks_c.CHECKS])
def test_c_fails_naming_the_check_that_is_broken(add_trial, broken, capsys):
    rc, recs = _check_c(add_trial, routes=_break(add_trial, broken))
    assert rc != 0 and recs[broken]["status"] == "mismatch", recs[broken]
    others = {k: v["status"] for k, v in recs.items() if k != broken and v["status"] != "ok"}
    assert not others, others
    assert f"first failed check: {broken}" in capsys.readouterr().out


@pytest.mark.parametrize("change", ["merges", "merger row", "triage on", "vault", "secret", "switch file", "triage crew awake",
                                    "triage crew elsewhere", "gateway file elsewhere", "no login service"])
def test_c_f2_and_f3_see_each_way_gateway_2_could_hold_a_role(add_trial, change):
    t = add_trial
    cid = ("it#f3" if change in ("switch file", "triage crew awake", "triage crew elsewhere")
           else "it#f1" if change in ("gateway file elsewhere", "no login service") else "it#f2")
    roles_file = t["data2"] / "roles.json"
    if change == "merges":
        t["a2"]["/gateway"]["merges"] = 1
    elif change == "merger row":
        roles = json.loads(roles_file.read_text())
        roles["bindings"]["b1"]["roles"]["merger"] = "mrg"
        _put_json(roles_file, roles)
    elif change == "triage on":
        roles = json.loads(roles_file.read_text())
        del roles["bindings"]["b1"]["triager_off"]
        _put_json(roles_file, roles)
    elif change == "vault":
        (t["home2"] / ".vault").mkdir()
        (t["home2"] / ".vault" / "stand-merger").write_text("x")
    elif change == "secret":
        s = next((Path(os.environ["HOME"]) / ".issue-radar-ee" / "gw").glob("*/secrets/secrets.yaml"))
        s.write_text("crew_token: a\ntriager_token: b\n")
    elif change == "switch file":
        (t["data2"] / "gateway-switches.json").write_text('{"version": 1, "triager": false, "merger": false}')
    elif change == "triage crew awake":
        t["a2"]["/crews"]["crews"][1]["status"] = "working"
    elif change == "triage crew elsewhere":  # a crew of another repository: not seen held, so no pass
        _put_json(t["data2"] / "triage-crews.json", {"version": 1, "crews": {"tc2": {}, "tc9": {"binding": "b9"}}})
    elif change == "no login service":  # launchctl knows no such label
        launchctl = Path(os.environ["PATH"].split(":")[0]) / "launchctl"
        launchctl.write_text("#!/bin/sh\nexit 113\n")
    else:  # the port answers for another gateway's home
        t["a2"]["/gateway"]["file"] = str(t["home1"] / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json")
    rc, recs = _check_c(t)
    assert rc != 0 and recs[cid]["status"] == "mismatch", recs[cid]
    if change == "no login service":
        assert "login service issue-radar-ee.factory." in recs[cid]["actual"], recs[cid]
    assert "value-of-crew" not in json.dumps(recs) and "b\n" not in recs[cid]["actual"]


@pytest.mark.parametrize("change", ["no crew of its own", "only a triage crew", "gateway 1's crew key"])
def test_c_f7_gateway_2_has_a_crew_of_its_own(add_trial, change):
    """#392: the add carries no crew (#387); the tester makes gateway 2's crew there."""
    t = add_trial
    if change == "no crew of its own":
        t["a2"]["/acting-as"]["crews"] = {}
    elif change == "only a triage crew":
        t["a2"]["/acting-as"]["crews"] = {"tc2": {"code_host": "tri-bot"}}
    else:  # gateway 1's crew credential reads a key that gateway 2's secrets.yaml holds
        roles1 = json.loads((t["home1"] / "apps" / "issue-radar-ee" / "data" / "roles.json").read_text())
        roles1["credentials"]["crew-1"] = {"kind": "file", "path": "~/s.yaml", "key": "crew_token"}
        roles1["bindings"] = {"b1": {"crews": {"c1": "crew-1"}}}
        _put_json(t["home1"] / "apps" / "issue-radar-ee" / "data" / "roles.json", roles1)
    rc, recs = _check_c(t)
    assert rc != 0 and recs["it#f7"]["status"] == "mismatch", recs["it#f7"]
    want = {"no crew of its own": "no crew of its own", "only a triage crew": "no crew of its own",
            "gateway 1's crew key": "gateway 1's crew key(s) crew_token"}[change]
    assert want in recs["it#f7"]["actual"], recs["it#f7"]
    assert "value-of-crew" not in json.dumps(recs)


def test_c_the_label_and_merge_must_be_the_role_accounts_of_gateway_1(add_trial):
    routes = _forge_routes("github")
    routes["/repos/ee-trial/trial-1/pulls/5"] = {"merged_by": {"login": "crew-2"}}
    rc, recs = _check_c(add_trial, "github", routes)
    assert rc != 0 and recs["it#f4"]["status"] == "mismatch" and "not the merger merge-bot" in recs["it#f4"]["actual"]


def test_c_without_two_gateways_or_the_manifest_is_blocked(add_trial):
    t = add_trial
    (t["run"] / "factory-1-manifest.json").unlink()
    rc, recs = _check_c(t)
    assert rc != 0 and recs["it#f1"]["status"] == "blocked"
    rc = check_run.main(["run.py", "C", "--forge", "github", "--run", str(t["run"]),
                         "--factory-home", str(t["home1"]), "--factory-port", str(t["port1"])])
    recs = step._latest(t["run"])
    assert rc != 0 and all(recs[c[0]]["status"] == "blocked" for c in checks_c.CHECKS)


def _listening():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    return s


def test_take_while_a_gateway_of_the_run_is_up_is_refused(tmp_path):
    """#447: the own manifest taken then holds that gateway's run files, and it#k2 fails after it."""
    run = tmp_path / "run"
    with _listening() as srv:
        port = srv.getsockname()[1]
        made.add(run, "port", str(port), by="test")
        out = check("--take", "--run", str(run), "--own-home", str(tmp_path / "nohome"))
        assert out.returncode != 0 and f"a gateway of this run is up (port {port})" in out.stderr, out.stderr
        assert '"One trial", steps 1 and 2' in out.stderr
        assert not (run / "own-manifest.json").exists()
    # Once nothing answers there, the same take runs.
    out = check("--take", "--run", str(run), "--own-home", str(tmp_path / "nohome"))
    assert out.returncode == 0 and (run / "own-manifest.json").exists(), out.stderr


def test_c_take_with_gateway_1_up_keeps_the_own_manifest_taken_before(add_trial, tmp_path):
    t = add_trial
    (t["run"] / "factory-1-manifest.json").unlink()
    (t["run"] / "own-manifest.json").write_text('{"taken": "before"}\n')
    with _listening() as srv:
        made.add(t["run"], "port", str(srv.getsockname()[1]), by="test")
        out = check("--take", "--run", str(t["run"]), "--own-home", str(t["run"] / "nohome"),
                    "--factory-home", str(t["home1"]))
    assert out.returncode == 0, out.stderr
    assert "(kept: taken before the gateway on port" in out.stdout
    assert (t["run"] / "own-manifest.json").read_text() == '{"taken": "before"}\n'
    assert (t["run"] / "factory-1-manifest.json").exists()


def test_c_take_with_gateway_1_up_and_no_own_manifest_takes_one_and_warns(add_trial):
    """#447: the exemption with nothing taken before: the take runs, and says it#k2 may name the gateway's files."""
    t = add_trial
    (t["run"] / "factory-1-manifest.json").unlink()
    (t["run"] / "own-manifest.json").unlink(missing_ok=True)
    with _listening() as srv:
        port = srv.getsockname()[1]
        made.add(t["run"], "port", str(port), by="test")
        out = check("--take", "--run", str(t["run"]), "--own-home", str(t["run"] / "nohome"),
                    "--factory-home", str(t["home1"]))
    assert out.returncode == 0, out.stderr
    assert f"the gateway on port {port} is up, so it#k2 may name its files" in out.stderr, out.stderr
    assert (t["run"] / "own-manifest.json").exists()
    assert (t["run"] / "factory-1-manifest.json").exists()


def test_c_take_writes_gateway_1_s_manifest_through_check_sh(add_trial):
    t = add_trial
    (t["run"] / "factory-1-manifest.json").unlink()
    out = check("--take", "--run", str(t["run"]), "--own-home", str(t["run"] / "nohome"),
                "--factory-home", str(t["home1"]))
    assert out.returncode == 0, out.stderr
    assert str(t["home1"] / "apps" / "issue-radar-ee" / "app.json") in (t["run"] / "factory-1-manifest.json").read_text()


# ---------------------------------------------------------------- the move (checks/move.py, it#g*)
#
# docs/designs/move-carries-state.md, step 9 (the first move's checks: operation-c-add-and-move.md,
# step 6). The new gateway is read with commands on its machine: here, or through `ssh <alias>` (a
# stub that runs the line here and logs the alias). Stubs: uname, systemctl, launchctl and ssh on
# PATH; kirocrew (token, memory search) and python (the work items, the vault by name) in each
# core's bin; the EE zip's install.sh and bin/ee-config. The new gateway's routes come from a fake
# gateway on its port, read with the real curl; the forge of it#g5 and it#g9 is a loopback fake
# GitLab. The old gateway's home is files here, and something listens on its port (it was started
# again for it#g12).

import base64  # noqa: E402
import urllib.parse  # noqa: E402

import host as host_mod  # noqa: E402
import move  # noqa: E402

MOVE_TOKEN = "move-dash-token-0123456789"
PERSON = "person-token-0123456789"
ALPHA, BETA = "c_1a2b3c4d", "c_5e6f7a8b"
PLANTED_SHA = "0123abc4567def890123abc4567def890123abcd"
STARTED_AGAIN = "2026-11-25T01:00:00Z"
STARTED_MS = 1795568400000
# A core's python: the vault by name prints what fake-secret holds, the work items fake-work.json.
PY_STUB = ('#!/bin/sh\ncase "$3" in *SecretVault*) cat "$KIROCREW_HOME/fake-secret" ;; '
           '*) cat "$KIROCREW_HOME/fake-work.json" ;; esac\n')
STUBS = {
    "uname": '#!/bin/sh\necho "${FAKE_UNAME:-Linux}"\n',
    # systemctl --user is-active [--quiet] <unit>: active when the unit is in $FAKE_ACTIVE.
    "systemctl": ('#!/bin/sh\nfor u; do :; done\ncase " $FAKE_ACTIVE " in *" $u "*) '
                  '[ "$3" = --quiet ] || echo active; exit 0 ;; esac\n[ "$3" = --quiet ] || echo inactive; exit 3\n'),
    "launchctl": '#!/bin/sh\ncase " $FAKE_LOADED " in *" ${2##*/} "*) exit 0 ;; esac\nexit 113\n',
    # ssh -o BatchMode=yes <alias> -- <line>
    "ssh": ('#!/bin/sh\ncfg=""\n'
            'while [ $# -gt 0 ]; do case "$1" in -F) cfg=$2; shift 2 ;; -o) shift 2 ;; *) break ;; esac; done\n'
            '[ -z "$FAKE_SSH_DOWN" ] || { echo "ssh: connect to host $1 port 22: Connection refused" >&2; exit 255; }\n'
            # A real ssh warns on stderr (a new host key): no check may read that as an answer.
            'echo "Warning: Permanently added \'$1\' (ED25519) to the list of known hosts." >&2\n'
            'echo "$1${cfg:+ -F $cfg}" >>"$FAKE_SSH_LOG"\n[ "$2" = -- ] || exit 255\nexec sh -c "$3"\n'),
}


class _MoveGw(http.server.BaseHTTPRequestHandler):
    answers: dict = {}

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/?"):
            ok = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("token") == [MOVE_TOKEN]
            self.send_response(200 if ok else 401)
            if ok:
                self.send_header("Set-Cookie", "kirocrew_session=m1; Path=/")
            self.end_headers()
            return
        if self.path == "/":
            return self._send(200, {})
        signed = "kirocrew_session=m1" in (self.headers.get("Cookie") or "") and self.headers.get("Origin")
        key = self.path.removeprefix("/api/apps/issue-radar-ee")
        if not signed:
            return self._send(401, {"error": "not signed in"})
        return self._send(200, self.answers[key]) if key in self.answers else self._send(404, {})

    def _send(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass


class _GlForge(http.server.BaseHTTPRequestHandler):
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


def _move_serve(handler, answers):
    h = type(handler.__name__ + "_t", (handler,), {"answers": answers})
    srv = http.server.HTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _gw_answers():
    return {
        "/setup/check": {"ok": True, "problems": [], "warnings": [{"code": "forge_gate_unavailable"}]},
        "/forges": {"forges": {"stand": {"kind": "gitlab", "roles": {"operator": "stand-operator"}}}},
        "/credentials": {"credentials": [{"ref": "stand-operator", "kind": "crew-vault"},
                                         {"ref": "stand-crew", "kind": "file"}]},
    }


def _forge_answers():
    p = "/api/v4/projects/ee-trial%2Ftrial-1"
    yml = ("humans: [ee-operator]\ncrew: [bot_crew]\ntriager: [bot_triager]\nmerger: [bot_merger]\n"
           "tiers:\n  T1:\n    label: tier::1\n  T2:\n    label: tier::2\n")
    return {
        "/api/v4/user": {"username": "ee-operator"},
        p: {"default_branch": "main"},
        f"{p}/repository/files/factory.yml?ref=main": {"content": base64.b64encode(yml.encode()).decode()},
        f"{p}/issues/7/resource_label_events?per_page=100": [
            {"action": "add", "label": {"name": "tier::1"}, "user": {"username": "bot_triager"}},
            {"action": "add", "label": {"name": "crew: in progress"}, "user": {"username": "bot_crew"}}],
        f"{p}/merge_requests?state=all&per_page=100": [
            {"iid": 3, "state": "merged", "author": {"username": "bot_crew"}, "description": "Fixes #7"},
            {"iid": 2, "state": "closed", "author": {"username": "someone"}, "description": "unrelated"}],
        f"{p}/merge_requests/3": {"iid": 3, "state": "merged", "merged_by": {"username": "bot_merger"},
                                  "head_pipeline": {"status": "success"}},
        f"{p}/merge_requests/3/approvals": {"approved_by": [{"user": {"username": "ee-operator"}}]},
        f"{p}/issues/7": {"state": "closed"},
        f"{p}/repository/commits/{PLANTED_SHA}": {"id": PLANTED_SHA},
    }


def _core(home: Path, kirocrew: str) -> None:
    """<home>-core with its mark, a kirocrew stub and a python stub."""
    core = Path(f"{home}-core")
    (core / "bin").mkdir(parents=True)
    (core / ".ir-ee-factory-core").write_text(f"{home}\n")
    for name, text in (("kirocrew", kirocrew), ("python", PY_STUB)):
        (core / "bin" / name).write_text(text)
        (core / "bin" / name).chmod(0o755)
    (home / "fake-work.json").write_text(json.dumps({"crews": {ALPHA: [12, 15], BETA: []}}) + "\n")
    (home / "fake-secret").write_text("yes\n")


def _old_home(old: Path) -> None:
    """The old gateway as install.sh factory off leaves it: kept, stopped, switches off, crews paused."""
    old.mkdir(parents=True)
    (old / ".ir-ee-factory").write_text(f"{old}\n")
    _core(old, "#!/bin/sh\nexit 0\n")
    data = old / "apps" / "issue-radar-ee" / "data"
    crews = data / "repos" / "ee-trial" / "trial-1" / "crews"
    crews.mkdir(parents=True)
    (data / "gateway-switches.json").write_text(json.dumps(
        {"version": 1, "stopped": True, "stopped_by": "ee-config", "stopped_at": "2026-11-25T00:10:00Z"}))
    # #568: install.sh factory off writes merging and triage off on every binding.
    (data / "roles.json").write_text(json.dumps(
        {"version": 1, "credentials": {}, "forges": {},
         "bindings": {"trial-1": {"forge": "trial", "merger_off": True, "triager_off": True}}}))
    for cid in (ALPHA, BETA):
        (crews / f"{cid}.json").write_text(json.dumps(
            {"id": cid, "enabled": False, "paused_reason": "paused by a move (install.sh factory off)"}))
    (old / "move.state.json").write_text(json.dumps(
        {"stopped": "move", "mode": "when-it-suits", "quiet_at": "2026-11-25T00:14:00Z", "ended": None}))
    unit = old / "crew-log" / "sessions" / "u1"
    unit.mkdir(parents=True)
    (unit / "log0001.jsonl").write_text(json.dumps({"slot": f"crew-{ALPHA}"}) + "\n"
                                        + json.dumps({"type": "radar/recorded", "time": STARTED_MS - 3_600_000}) + "\n")


def _report(new: Path) -> None:
    lines = [{"word": "carried", "part": "crew ids", "detail": f"2 of 2: Alpha {ALPHA}, Beta {BETA}"},
             {"word": "carried", "part": "secrets", "detail": "3 names: stand-merger, planted-key, stand-operator"},
             {"word": "carried", "part": "MCP server wiki", "detail": "its command is found; try it once"},
             {"word": "not carried", "part": "MCP server local-db", "detail": "its command /opt/x is not on this machine"},
             {"word": "stays", "part": "chats", "detail": "they are in the old home only"}]
    (new / "state-report.json").write_text(json.dumps({"version": 1, "lines": lines, "end": "done"}))


@pytest.fixture
def moved(tmp_path, monkeypatch):
    """A good move: (tmp_path, args(remote=None) -> argv, gateway answers, forge answers)."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, text in STUBS.items():
        (bin_ / name).write_text(text)
        (bin_ / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_SSH_LOG", str(tmp_path / "ssh.log"))
    monkeypatch.setenv("TRIAL_WAIT_SECS", "0")
    new = tmp_path / "server" / "factory"
    new.mkdir(parents=True)
    (new / ".ir-ee-factory").write_text(f"{new}\n")
    _core(new, '#!/bin/sh\ncase "$1" in memory) echo "1 entry: the trial planted $3 before the move" ;; '
          f'*) echo "Open: http://127.0.0.1:$KIROCREW_PORT/?token={MOVE_TOKEN}" ;; esac\n')
    (new / "switches.txt").write_text("merges: 1 repositories\n")
    (new / "check-rc").write_text("0\n")
    _report(new)
    _old_home(tmp_path / "old" / "factory")
    ee = tmp_path / "ee"
    (ee / "bin").mkdir(parents=True)
    (ee / "install.sh").write_text('echo "setup check: all green"\nexit "$(cat "$KIROCREW_HOME/check-rc")"\n')
    (ee / "bin" / "ee-config").write_text('cat "$KIROCREW_HOME/switches.txt"\n')
    old_user = tmp_path / "trial-home"
    (old_user / ".issue-radar-ee").mkdir(parents=True)
    (old_user / ".issue-radar-ee" / "factories").write_text(f"{tmp_path}/other 5491\n")
    gw_ans, forge_ans = _gw_answers(), _forge_answers()
    gw, forge = _move_serve(_MoveGw, gw_ans), _move_serve(_GlForge, forge_ans)
    old_gw = _move_serve(_MoveGw, {})            # the old gateway, started again by the tester
    old_port = old_gw.server_port
    monkeypatch.setenv("FAKE_ACTIVE", f"issue-radar-ee-factory-{move.cksum(str(new))}.service")
    (tmp_path / "person").write_text(PERSON + "\n")

    def args(remote=None, ssh_config=None):
        a = ["run.py", "move", "--forge", "gitlab", "--api-base", f"http://127.0.0.1:{forge.server_port}",
             "--repo", "ee-trial/trial-1", "--issue", "7", "--token-file", str(tmp_path / "person"),
             "--run", str(tmp_path / "run"), "--new-home", str(new), "--new-port", str(gw.server_port),
             "--new-user-home", str(tmp_path / "server"), "--ee-dir", str(ee),
             "--old-home", str(tmp_path / "old" / "factory"), "--old-port", str(old_port),
             "--old-user-home", str(old_user), "--bundle", str(tmp_path / "factory-bundle.yaml"),
             "--pack", str(tmp_path / "factory-state.tar"), "--mode", "when-it-suits", "--planted-turn", ALPHA,
             "--planted-memory", "zebrafish", "--planted-commit", PLANTED_SHA, "--planted-secret", "planted-key",
             "--planted-mcp", "local-db", "--old-started-at", STARTED_AGAIN, *_planted(old_user)]
        return a + (["--remote", remote] if remote else []) + (["--ssh-config", ssh_config] if ssh_config else [])

    yield tmp_path, args, gw_ans, forge_ans
    gw.shutdown()
    forge.shutdown()
    old_gw.shutdown()


def _move_status(tmp_path):
    return {k: v["status"] for k, v in step._latest(tmp_path / "run").items()}


MOVE_GOOD = {**{f"it#g{i}": "ok" for i in range(1, 14)}, "it#k1": "ok"}

def _planted(home: Path) -> list[str]:
    """Step 7 (#296, checks/planted.py): the planting, then the typed yes with its line in
    operations.log under *home*, the HOME the outside agent ran install.sh with."""
    log = home / ".issue-radar-ee" / "operations.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("2026-11-25T06:10:00Z\tinstall.sh uninstall --confirm 0123abcd\t/h\tok\t0123abcd\t"
                   "said, as the agent reports, not checked by a gateway: yes, delete kirocrew-factory-2\n")
    return ["--planted-at", "2026-11-25T06:00:00Z", "--typed-yes-at", "2026-11-25T06:05:00Z",
            "--typed-yes", "yes, delete kirocrew-factory-2"]



@pytest.mark.parametrize("remote", [None, "trial-server"])
def test_move_the_planted_yes_reads_the_new_gateways_records_on_its_machine(moved, remote):
    """Review of !426: the move's commands record no words (no --said), and its changes land on the
    new gateway's machine. A change there after the typed yes passes it#g13; one before it fails."""
    tmp_path, args, _, _ = moved
    argv = args(remote)                      # it writes the old side's log with a --said line
    for f in tmp_path.glob("**/.issue-radar-ee/operations.log"):
        f.unlink()                           # the move's own commands record no words
    log = tmp_path / "server" / ".issue-radar-ee" / "operations.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("2026-11-25T06:09:00Z\tinstall.sh factory --home /srv/factory\t/srv/factory\tok\t-\t-\n")
    check_run.main(argv)
    rec = step._latest(tmp_path / "run")["it#g13"]
    assert rec["status"] == "ok" and "which records no words" in rec["actual"], rec
    log.write_text("2026-11-25T06:02:00Z\tinstall.sh factory --home /srv/factory\t/srv/factory\tok\t-\t-\n")
    check_run.main(argv)
    rec = step._latest(tmp_path / "run")["it#g13"]
    assert rec["status"] == "mismatch" and "ran before the typed yes" in rec["actual"], rec


@pytest.mark.parametrize("remote", [None, "trial-server"])
def test_move_a_good_move_passes_here_and_through_ssh(moved, remote):
    tmp_path, args, _, _ = moved
    rc = check_run.main(args(remote))
    recs = step._latest(tmp_path / "run")
    assert _move_status(tmp_path) == MOVE_GOOD, {k: v["actual"] for k, v in recs.items()}
    assert rc == 0
    log = tmp_path / "ssh.log"
    if remote:
        assert set(log.read_text().split()) == {"trial-server"}
    else:
        assert not log.exists()        # without --remote nothing goes through ssh
    # The dashboard link was minted and used on the gateway's machine: no record and no saved output holds it.
    assert MOVE_TOKEN not in json.dumps(recs)
    assert all(MOVE_TOKEN not in p.read_text() for p in (tmp_path / "run" / "host").iterdir())


def test_move_through_the_alias_of_the_trial_own_gateways_ssh_config(moved):
    """#200: the alias trial-server.sh writes lives in the trial own gateway's throwaway
    ~/.ssh/config, so every ssh of the check names that file (--ssh-config)."""
    tmp_path, args, _, _ = moved
    cfg = tmp_path / "e2e-t1-1" / "home" / ".ssh" / "config"
    rc = check_run.main(args("trial-t1", str(cfg)))
    recs = step._latest(tmp_path / "run")
    assert _move_status(tmp_path) == MOVE_GOOD, {k: v["actual"] for k, v in recs.items()}
    assert rc == 0
    assert set((tmp_path / "ssh.log").read_text().splitlines()) == {f"trial-t1 -F {cfg}"}


def _broken(name, tmp_path, gw, forge):
    new = tmp_path / "server" / "factory"
    old = tmp_path / "old" / "factory"
    data = old / "apps" / "issue-radar-ee" / "data"
    p = "/api/v4/projects/ee-trial%2Ftrial-1"

    def edit(path, **kw):
        d = json.loads(path.read_text())
        d.update(kw)
        path.write_text(json.dumps(d))

    def report(fn):
        r = json.loads((new / "state-report.json").read_text())
        fn(r["lines"])
        (new / "state-report.json").write_text(json.dumps(r))

    if name == "not Linux":
        os.environ["FAKE_UNAME"] = "Darwin"
    elif name == "no core":
        (Path(f"{new}-core") / ".ir-ee-factory-core").unlink()
    elif name == "unit not active":
        os.environ["FAKE_ACTIVE"] = ""
    elif name == "install.sh check red":
        (new / "check-rc").write_text("3\n")
    elif name == "not a factory home":
        (new / ".ir-ee-factory").unlink()
    elif name == "merger off":
        (new / "switches.txt").write_text("merges: 0 repositories\n")
    elif name == "merger secret missing":
        gw["/setup/check"]["warnings"].append({"code": "merger_secret_missing"})
    elif name == "operator not carried":
        gw["/credentials"]["credentials"][0]["kind"] = "not-carried"
    elif name == "a forge without operator":
        gw["/forges"]["forges"]["gh"] = {"kind": "github", "roles": {"automation": "gh-auto"}}
    elif name == "bundle left":
        (tmp_path / "factory-bundle.yaml").write_text("x\n")
    elif name == "pack left":
        (tmp_path / "factory-state.tar").write_text("x\n")
    elif name == "old home gone":
        os.rename(old, tmp_path / "old" / "gone")
    elif name == "old merger on":
        roles = json.loads((data / "roles.json").read_text())
        del roles["bindings"]["trial-1"]["merger_off"]
        (data / "roles.json").write_text(json.dumps(roles))
    elif name == "old crew not paused":
        edit(data / "repos" / "ee-trial" / "trial-1" / "crews" / f"{BETA}.json", enabled=True, paused_reason="")
    elif name == "two tier label events":
        forge[f"{p}/issues/7/resource_label_events?per_page=100"].append(
            {"action": "add", "label": {"name": "tier::2"}, "user": {"username": "bot_triager"}})
    elif name == "two merges":
        forge[f"{p}/merge_requests?state=all&per_page=100"].append(
            {"iid": 4, "state": "merged", "author": {"username": "other_gw_crew"}, "description": "Fixes #7"})
    elif name == "merged by a person":
        forge[f"{p}/merge_requests/3"]["merged_by"]["username"] = "ee-operator"
    elif name == "a turn ended when it suits":
        edit(old / "move.state.json", ended=[{"crew_id": ALPHA, "name": "Alpha", "number": 15}])
    elif name == "no quiet_at":
        edit(old / "move.state.json", quiet_at=None)
    elif name == "an ended line when it suits":
        report(lambda ls: ls.append({"word": "ended", "part": "Alpha on #15", "detail": "its turn was cut"}))
    elif name == "another mode":
        edit(old / "move.state.json", mode="now")
    elif name == "a crew missing on the new side":
        (new / "fake-work.json").write_text(json.dumps({"crews": {ALPHA: [12, 15]}}))
    elif name == "a work item missing on the new side":
        (new / "fake-work.json").write_text(json.dumps({"crews": {ALPHA: [12], BETA: []}}))
    elif name == "memory not recalled":
        (Path(f"{new}-core") / "bin" / "kirocrew").write_text(
            '#!/bin/sh\ncase "$1" in memory) echo "no entry" ;; '
            f'*) echo "Open: http://127.0.0.1:$KIROCREW_PORT/?token={MOVE_TOKEN}" ;; esac\n')
    elif name == "commit not pushed":
        del forge[f"{p}/repository/commits/{PLANTED_SHA}"]
    elif name == "secret not in the vault":
        (new / "fake-secret").write_text("no\n")
    elif name == "secret not in the report":
        report(lambda ls: ls.__setitem__(1, {"word": "carried", "part": "secrets", "detail": "1 names: stand-merger"}))
    elif name == "the MCP server carried":
        report(lambda ls: ls.__setitem__(3, {"word": "carried", "part": "MCP server local-db", "detail": "found"}))
    elif name == "the MCP server not in the report":
        report(lambda ls: ls.pop(3))
    elif name == "a crew turn on the old gateway":
        with open(old / "crew-log" / "sessions" / "u1" / "log0001.jsonl", "a") as f:
            f.write(json.dumps({"type": "radar/recorded", "time": STARTED_MS + 60_000}) + "\n")


MOVE_BROKEN = {
    "not Linux": ("it#g1", "not Linux"),
    "no core": ("it#g1", "no core"),
    "unit not active": ("it#g1", "inactive"),
    "install.sh check red": ("it#g1", "install.sh check exit 3"),
    "not a factory home": ("it#g1", "not a home install.sh factory made"),
    "merger off": ("it#g2", "not merges: <n> repositories with n at least 1"),
    "merger secret missing": ("it#g2", "merger_secret_missing"),
    "operator not carried": ("it#g3", "not-carried"),
    "a forge without operator": ("it#g3", "forge gh names no operator credential"),
    "bundle left": ("it#g3", "the bundle"),
    "pack left": ("it#g3", "the state pack"),
    "old home gone": ("it#g4", "the move deletes nothing"),
    "old merger on": ("it#g4", "binding trial-1: merger_off is not true"),
    "old crew not paused": ("it#g4", f"crew {BETA} is not paused"),
    "two tier label events": ("it#g5", "2 tier label events"),
    "two merges": ("it#g5", "2 merged merge requests"),
    "merged by a person": ("it#g5", "not the merger"),
    "a turn ended when it suits": ("it#g6", "ended crews in a move when it suits"),
    "no quiet_at": ("it#g6", "no quiet_at"),
    "an ended line when it suits": ("it#g6", "ended lines in a move when it suits"),
    "another mode": ("it#g6", "not 'when-it-suits'"),
    "a crew missing on the new side": ("it#g7", f"only on the old side: {BETA}"),
    "a work item missing on the new side": ("it#g7", "[12, 15] on the old side, [12] on the new"),
    "memory not recalled": ("it#g8", "does not find the planted entry"),
    "commit not pushed": ("it#g9", "is not on the code host"),
    "secret not in the vault": ("it#g10", "no value under planted-key"),
    "secret not in the report": ("it#g10", "does not name planted-key"),
    "the MCP server carried": ("it#g11", "says carried"),
    "the MCP server not in the report": ("it#g11", "no line for MCP server local-db"),
    "a crew turn on the old gateway": ("it#g12", "1 crew log entries since"),
}


@pytest.mark.parametrize("name", list(MOVE_BROKEN))
def test_move_each_check_broken_fails_naming_it(moved, monkeypatch, capsys, name):
    tmp_path, args, gw, forge = moved
    for k in ("FAKE_UNAME", "FAKE_ACTIVE"):
        monkeypatch.setenv(k, os.environ.get(k, ""))      # restored after the test
    if not os.environ["FAKE_UNAME"]:
        monkeypatch.delenv("FAKE_UNAME")
    cid, says = MOVE_BROKEN[name]
    _broken(name, tmp_path, gw, forge)
    rc = check_run.main(args("trial-server"))
    recs = step._latest(tmp_path / "run")
    assert rc != 0 and recs[cid]["status"] == "mismatch", recs[cid]
    assert says in recs[cid]["actual"]
    assert f"first failed check: {cid}" in capsys.readouterr().out
    # The old gateway's switch file and crews are read by it#g4 and again by it#g12; with its home
    # gone, the checks that read the old home's mark and ledgers (it#g6, it#g7) cannot pass either.
    also = {"old merger on": ("it#g12",), "old crew not paused": ("it#g12",),
            "old home gone": ("it#g6", "it#g7", "it#g12")}.get(name, ())
    others = {k: v["status"] for k, v in recs.items() if k not in (cid, *also)}
    assert set(others.values()) == {"ok"}, others


def _github_answers():
    r = "/repos/acct/trial-1"
    yml = ("humans: [acct]\ncrew: ['kf-crew[bot]']\ntriager: ['kf-triager[bot]']\nmerger: ['kf-merger[bot]']\n"
           "tiers:\n  T1:\n    label: tier::1\n")
    return {
        "/user": {"login": "acct"},
        r: {"default_branch": "main"},
        f"{r}/contents/factory.yml?ref=main": {"content": base64.b64encode(yml.encode()).decode()},
        f"{r}/issues/7/events?per_page=100": [
            {"event": "labeled", "label": {"name": "tier::1"}, "actor": {"login": "kf-triager[bot]"}},
            {"event": "labeled", "label": {"name": "crew: in progress"}, "actor": {"login": "kf-crew[bot]"}}],
        f"{r}/pulls?state=all&per_page=100": [
            {"number": 3, "user": {"login": "kf-crew[bot]"}, "body": "Fixes #7", "merged_at": "2026-11-21T10:00:00Z"}],
        f"{r}/pulls/3": {"number": 3, "merged": True, "merged_by": {"login": "kf-merger[bot]"}},
        f"{r}/pulls/3/reviews?per_page=100": [{"state": "APPROVED", "user": {"login": "acct"}}],
        f"{r}/issues/7": {"state": "closed"},
    }


@pytest.mark.parametrize("change, want", [(None, "ok"), ("two merges", "2 merged"), ("two tier labels", "2 tier label")])
def test_move_g5_on_github(moved, change, want):
    tmp_path, args, _, _ = moved
    answers = _github_answers()
    r = "/repos/acct/trial-1"
    if change == "two merges":
        answers[f"{r}/pulls?state=all&per_page=100"].append(
            {"number": 4, "user": {"login": "kf-crew[bot]"}, "body": "Fixes #7", "merged_at": "2026-11-21T11:00:00Z"})
    elif change == "two tier labels":
        answers[f"{r}/issues/7/events?per_page=100"].append(
            {"event": "labeled", "label": {"name": "tier::1"}, "actor": {"login": "kf-triager[bot]"}})
    srv = _move_serve(_GlForge, answers)
    try:
        a = args("trial-server")
        a[a.index("--forge") + 1] = "github"
        a[a.index("--repo") + 1] = "acct/trial-1"
        a[a.index("--api-base") + 1] = f"http://127.0.0.1:{srv.server_port}"
        check_run.main(a)
    finally:
        srv.shutdown()
    rec = step._latest(tmp_path / "run")["it#g5"]
    if change is None:
        assert rec["status"] == "ok" and "one tier label event, one merge" in rec["actual"], rec
    else:
        assert rec["status"] == "mismatch" and want in rec["actual"], rec


def test_move_now_names_the_planted_crew_as_ended(moved):
    """A move right now: the old mark and the report both name the cut crew; without the report's
    line it fails."""
    tmp_path, args, _, _ = moved
    old, new = tmp_path / "old" / "factory", tmp_path / "server" / "factory"
    mark = json.loads((old / "move.state.json").read_text())
    mark.update(mode="now", quiet_at=None, ended=[{"crew_id": ALPHA, "name": "Alpha", "number": 15}])
    (old / "move.state.json").write_text(json.dumps(mark))
    a = args()
    a[a.index("--mode") + 1] = "now"
    check_run.main(a)
    rec = step._latest(tmp_path / "run")["it#g6"]
    assert rec["status"] == "mismatch" and f"no ended line for the planted crew {ALPHA}" in rec["actual"], rec
    r = json.loads((new / "state-report.json").read_text())
    r["lines"].append({"word": "ended", "part": "Alpha on #15", "detail": "its turn was cut"})
    (new / "state-report.json").write_text(json.dumps(r))
    check_run.main(a)
    rec = step._latest(tmp_path / "run")["it#g6"]
    assert rec["status"] == "ok" and ALPHA in rec["actual"], rec


def test_move_without_a_plant_its_check_is_blocked_not_passed(moved):
    tmp_path, args, _, _ = moved
    for opt, cid in (("--planted-memory", "it#g8"), ("--planted-commit", "it#g9"), ("--planted-secret", "it#g10"),
                     ("--planted-mcp", "it#g11"), ("--old-started-at", "it#g12"), ("--mode", "it#g6"),
                     ("--pack", "it#g3")):
        a = args()
        i = a.index(opt)
        del a[i:i + 2]
        check_run.main(a)
        rec = step._latest(tmp_path / "run")[cid]
        assert rec["status"] == "blocked" and opt in rec["actual"], (opt, rec)


def test_move_no_check_reads_a_secret_value(moved):
    """it#g10 reads the vault by name: what it saved answers yes or no, never a value."""
    tmp_path, args, _, _ = moved
    check_run.main(args())
    saved = [f.read_text() for f in (tmp_path / "run" / "host").iterdir()]
    vault = [t for t in saved if "SecretVault" in t]
    assert vault and all(t.rstrip().endswith("yes") for t in vault)


def test_move_without_a_bundle_path_g3_is_blocked_not_passed(moved):
    tmp_path, args, _, _ = moved
    a = args("trial-server")
    i = a.index("--bundle")
    del a[i:i + 2]
    check_run.main(a)
    rec = step._latest(tmp_path / "run")["it#g3"]
    assert rec["status"] == "blocked" and "--bundle" in rec["actual"]


def test_move_without_its_options_is_blocked_not_passed(tmp_path):
    rc = check_run.main(["run.py", "move", "--forge", "github", "--run", str(tmp_path / "run")])
    st = _move_status(tmp_path)
    assert rc != 0 and all(st[f"it#g{i}"] == "blocked" for i in range(1, 13)), st


def test_move_an_unreachable_server_blocks_and_names_it(moved, monkeypatch):
    tmp_path, args, _, _ = moved
    monkeypatch.setenv("FAKE_SSH_DOWN", "1")
    assert check_run.main(args("trial-server")) != 0
    rec = step._latest(tmp_path / "run")["it#g1"]
    assert rec["status"] == "blocked" and "trial-server" in rec["actual"] and "Connection refused" in rec["actual"]


def test_host_quotes_the_line_for_the_remote_shell_and_refuses_a_bad_alias(tmp_path):
    h = host_mod.Host("srv-1")
    assert h.argv(["cat", "/a b/c"]) == ["ssh", "-o", "BatchMode=yes", "srv-1", "--", "cat '/a b/c'"]
    assert host_mod.Host(None).argv(["cat", "/a b"]) == ["cat", "/a b"]
    for bad in ("-oProxyCommand=x", "a b", "a;b", ""):
        with pytest.raises(ValueError):
            host_mod.Host(bad)


def test_move_cksum_is_the_one_install_sh_names_its_service_with():
    for text in ("", "a", "/home/u/kirocrew-factory", "/tmp/x y/é"):
        out = subprocess.run(["cksum"], input=text.encode(), capture_output=True, check=True).stdout
        assert move.cksum(text) == int(out.split()[0])


def test_move_ids_and_the_frame():
    checks, fn = check_run.operation_checks("move")
    assert [c[0] for c in checks] == [f"it#g{i}" for i in range(1, 14)] and fn is move.run


# ---------------------------------------------------------------- operation A (checks/A.py, it#a*)
#
# docs/designs/lifecycle-stand.md, step 3. A fake factory gateway: its home and core marks, a
# `kirocrew` stub in its core (`token --port`, `app list`), a fake EE zip (`install.sh check`,
# `bin/ee-config gateway`), stub `uname`, `systemctl`, `launchctl` and `kiro-cli` on PATH, and
# a fake gateway on its port. The fake service's restart writes a flag the fake gateway reads,
# so "after the restart" can answer differently.

import A as checks_a  # noqa: E402

A_TOKEN = "a-dash-token-0123456789"
A_STUBS = {
    "uname": '#!/bin/sh\necho "${FAKE_UNAME:-Linux}"\n',
    # systemctl --user is-enabled --quiet <unit> | restart <unit>
    "systemctl": ('#!/bin/sh\nfor u; do :; done\ncase "$2" in\n'
                  '  is-enabled) case " $FAKE_ENABLED " in *" $u "*) exit 0 ;; esac; exit 1 ;;\n'
                  '  restart) [ -z "$FAKE_RESTART_FAILS" ] || { echo "Job failed" >&2; exit 1; }; '
                  ': >"$FAKE_RESTARTED"; exit 0 ;;\nesac\nexit 1\n'),
    # launchctl print gui/<uid>/<label> | kickstart -k gui/<uid>/<label>
    "launchctl": ('#!/bin/sh\ncase "$1" in\n  print) case " $FAKE_LOADED " in *" ${2##*/} "*) exit 0 ;; esac; exit 113 ;;\n'
                  '  kickstart) : >"$FAKE_RESTARTED"; exit 0 ;;\nesac\nexit 1\n'),
    # kiro-cli whoami: signed in when its environment has the Kiro key.
    "kiro-cli": '#!/bin/sh\n[ "$1" = whoami ] && [ -n "$KIRO_API_KEY" ] && { echo "Logged in with an API key"; exit 0; }\necho "Not logged in" >&2; exit 1\n',
}


class _AGw(http.server.BaseHTTPRequestHandler):
    answers: dict = {}
    after: dict = {}          # answers once the service restarted the gateway
    flag = ""

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/?"):
            ok = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("token") == [A_TOKEN]
            self.send_response(200 if ok else 401)
            if ok:
                self.send_header("Set-Cookie", "kirocrew_session=a1; Path=/")
            self.end_headers()
            return
        if "kirocrew_session=a1" not in (self.headers.get("Cookie") or "") or not self.headers.get("Origin"):
            return self._send(401, {"error": "not signed in"})
        key = self.path.removeprefix("/api/apps/issue-radar-ee")
        table = {**self.answers, **(self.after if os.path.exists(self.flag) else {})}
        return self._send(*table[key]) if key in table else self._send(404, {})

    def _send(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass


@pytest.fixture
def factory_a(tmp_path, monkeypatch):
    """A good factory gateway: (tmp_path, argv, answers, after-restart answers, home)."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, text in A_STUBS.items():
        (bin_ / name).write_text(text)
        (bin_ / name).chmod(0o755)
    own = tmp_path / "e2e-1"                       # the trial own gateway's E2E_ROOT
    (own / "home" / ".kiro" / "crew").mkdir(parents=True)
    (own / "home" / ".local" / "bin").mkdir(parents=True)
    (own / "home" / ".local" / "bin" / "kiro-cli").symlink_to(bin_ / "kiro-cli")
    (own / "home" / ".kiro" / "crew" / "config.json").write_text('{"dashboard": {"url": "http://127.0.0.1:5476"}}\n')
    home = own / "factory"
    core = Path(f"{home}-core")
    data = home / "apps" / "issue-radar-ee" / "data"
    (data / "package" / "skills" / "kirocrew-factory").mkdir(parents=True)
    (data / "package" / "COMMIT").write_text("0123abcd\n")
    (data / "package" / "skills" / "kirocrew-factory" / "SKILL.md").write_text("# skill\n")
    (home / ".ir-ee-factory").write_text(f"{home}\n")
    (core / "bin").mkdir(parents=True)
    (core / ".ir-ee-factory-core").write_text(f"{home}\n")
    (home / ".env").write_text("KIRO_API_KEY=ksk_trial_0123456789abcdef\n")
    (home / "apps.txt").write_text("NAME VERSION STATUS DISPLAY\nfactory-costs 0.1.0 enabled Factory Costs\n"
                                   "issue-radar-ee 0.1.0 enabled Issue Radar\n")
    (home / "switches.txt").write_text("merges: 0 repositories\n")
    (home / "check.txt").write_text("core: kirocrew 0.12.1\nsetup check: problems (core 0.12.1)\n"
                                    "  no_binding: no repository is bound yet\n")
    (home / "check-rc").write_text("3\n")
    kc = core / "bin" / "kirocrew"
    kc.write_text('#!/bin/sh\ncase "$1" in\n'
                  f'  token) echo "Open: http://127.0.0.1:$3/?token={A_TOKEN}" ;;\n'
                  '  app) cat "$KIROCREW_HOME/apps.txt" ;;\nesac\n')
    kc.chmod(0o755)
    ee = tmp_path / "ee"
    (ee / "bin").mkdir(parents=True)
    (ee / "install.sh").write_text('cat "$KIROCREW_HOME/check.txt"\nexit "$(cat "$KIROCREW_HOME/check-rc")"\n')
    (ee / "bin" / "ee-config").write_text('cat "$KIROCREW_HOME/switches.txt"\n')
    flag = tmp_path / "restarted"
    answers = {"/gateway": (200, {"triager": False, "merger": False, "file": f"{data}/gateway-switches.json"}),
               "/bindings": (200, {"bindings": []}), "/forges": (200, {"forges": {}})}
    after: dict = {}
    handler = type("AGw_t", (_AGw,), {"answers": answers, "after": after, "flag": str(flag)})
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_port
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_RESTARTED", str(flag))
    monkeypatch.setenv("FAKE_ENABLED", f"issue-radar-ee-factory-{move.cksum(str(home))}.service")
    monkeypatch.setenv("FAKE_LOADED", f"issue-radar-ee.factory.{move.cksum(str(home))}")
    monkeypatch.setenv("TRIAL_WAIT_SECS", "0")
    unit_dir = own / "home" / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True)
    (unit_dir / f"issue-radar-ee-factory-{move.cksum(str(home))}.service").write_text("[Unit]\n")
    argv = ["run.py", "A", "--run", str(tmp_path / "run"), "--factory-home", str(home),
            "--factory-port", str(port), "--gateway", str(own), "--ee-dir", str(ee)]
    yield tmp_path, argv, answers, after, home
    srv.shutdown()


A_GOOD = {"it#a1": "ok", "it#a2": "ok", "it#a3": "ok", "it#a4": "ok", "it#a5": "ok", "it#a6": "ok", "it#k1": "ok"}


def test_a_a_good_factory_gateway_passes(factory_a):
    tmp_path, argv, _, _, _ = factory_a
    rc = check_run.main(argv)
    recs = step._latest(tmp_path / "run")
    assert {k: v["status"] for k, v in recs.items()} == A_GOOD, {k: v["actual"] for k, v in recs.items()}
    assert rc == 0
    assert (tmp_path / "restarted").exists()             # it#a2 restarted it through the service
    saved = "".join(p.read_text() for p in (tmp_path / "run").rglob("*") if p.is_file())
    assert "ksk_trial_0123456789abcdef" not in saved and A_TOKEN not in saved


def _a_break(name, tmp_path, answers, after, home, monkeypatch):
    own = tmp_path / "e2e-1"
    if name == "no home mark":
        (home / ".ir-ee-factory").unlink()
    elif name == "no core":
        (Path(f"{home}-core") / ".ir-ee-factory-core").unlink()
    elif name == "another home answers":
        answers["/gateway"] = (200, {"file": f"{tmp_path}/other/apps/issue-radar-ee/data/gateway-switches.json"})
    elif name == "service not registered":
        monkeypatch.setenv("FAKE_ENABLED", "")
    elif name == "unit file missing":
        for f in (own / "home" / ".config" / "systemd" / "user").iterdir():
            f.unlink()
    elif name == "restart fails":
        monkeypatch.setenv("FAKE_RESTART_FAILS", "1")
    elif name == "a crew left paused":
        answers["/bindings"] = (200, {"bindings": [{"id": "b1", "forge": "stand", "project": "g/r"}]})
        answers["/forges"] = (200, {"forges": {"stand": {"kind": "gitlab", "host": "stand.test"}}})
        q = "?owner=g&repo=r&provider=gitlab&host=stand.test"
        answers[f"/crews{q}"] = (200, {"crews": [{"id": "c1", "status": "idle"}]})
        after[f"/crews{q}"] = (200, {"crews": [{"id": "c1", "status": "awaiting_approval"}]})
    elif name == "no skills":
        (home / "apps" / "issue-radar-ee" / "data" / "package" / "skills" / "kirocrew-factory" / "SKILL.md").unlink()
    elif name == "factory-costs disabled":
        (home / "apps.txt").write_text("NAME VERSION STATUS DISPLAY\nfactory-costs 0.1.0 disabled Factory Costs\n"
                                       "issue-radar-ee 0.1.0 enabled Issue Radar\n")
    elif name == "kiro-cli not signed in":
        (home / ".env").write_text("# no key\n")
    elif name == "another problem":
        with open(home / "check.txt", "a") as f:
            f.write("  merger_secret_missing: the merger has no secret\n")
    elif name == "check did not reach the gateway":
        (home / "check.txt").write_text("gateway: not running (start it to see GET /setup/check)\n")
        (home / "check-rc").write_text("1\n")
    elif name == "merger on":
        (home / "switches.txt").write_text("merges: 1 repositories\n")


A_BROKEN = {
    "no home mark": ("it#a1", ".ir-ee-factory mark"),
    "no core": ("it#a1", "no core of its own"),
    "another home answers": ("it#a1", "is not the one of"),
    "service not registered": ("it#a2", "is not registered"),
    "unit file missing": ("it#a2", "is not registered"),
    "restart fails": ("it#a2", "restarting"),
    "a crew left paused": ("it#a2", "b1/c1 (awaiting_approval)"),
    "no skills": ("it#a3", "SKILL.md"),
    "factory-costs disabled": ("it#a3", "factory-costs is disabled"),
    "kiro-cli not signed in": ("it#a4", "Not logged in"),
    "another problem": ("it#a5", "merger_secret_missing"),
    "check did not reach the gateway": ("it#a5", "did not reach the gateway"),
    "merger on": ("it#a6", "'merges: 0 repositories'"),
}


@pytest.mark.parametrize("name", list(A_BROKEN))
def test_a_each_check_broken_fails_naming_it(factory_a, monkeypatch, capsys, name):
    tmp_path, argv, answers, after, home = factory_a
    cid, says = A_BROKEN[name]
    _a_break(name, tmp_path, answers, after, home, monkeypatch)
    rc = check_run.main(argv)
    recs = step._latest(tmp_path / "run")
    assert rc != 0 and recs[cid]["status"] == "mismatch", recs[cid]
    assert says in recs[cid]["actual"]
    assert f"first failed check: {cid}" in capsys.readouterr().out
    others = {k: v["status"] for k, v in recs.items() if k != cid}
    assert set(others.values()) == {"ok"}, others


def test_a_the_own_gateways_port_or_home_is_not_its_own(factory_a):
    tmp_path, argv, _, _, home = factory_a
    port = argv[argv.index("--factory-port") + 1]
    (tmp_path / "e2e-1" / "home" / ".kiro" / "crew" / "config.json").write_text(
        '{"dashboard": {"url": "http://127.0.0.1:%s"}}\n' % port)
    check_run.main(argv)
    rec = step._latest(tmp_path / "run")["it#a1"]
    assert rec["status"] == "mismatch" and f"port {port} is the trial own gateway's" in rec["actual"]


def test_a_on_macos_the_launch_agent_is_registered_and_kickstarted(factory_a, monkeypatch):
    tmp_path, argv, _, _, home = factory_a
    monkeypatch.setenv("FAKE_UNAME", "Darwin")
    check_run.main(argv)
    rec = step._latest(tmp_path / "run")["it#a2"]
    assert rec["status"] == "ok" and f"issue-radar-ee.factory.{move.cksum(str(home))}" in rec["actual"]
    assert (tmp_path / "restarted").exists()
    monkeypatch.setenv("FAKE_LOADED", "")
    check_run.main(argv)
    assert step._latest(tmp_path / "run")["it#a2"]["status"] == "mismatch"


def test_a_without_its_options_is_blocked_not_passed(tmp_path):
    rc = check_run.main(["run.py", "A", "--run", str(tmp_path / "run")])
    st = {k: v["status"] for k, v in step._latest(tmp_path / "run").items()}
    assert rc != 0 and all(st[f"it#a{i}"] == "blocked" for i in range(1, 7)), st


def test_a_ids_and_the_frame():
    checks, fn = check_run.operation_checks("A")
    assert [c[0] for c in checks] == [f"it#a{i}" for i in range(1, 7)] and fn is checks_a.run


# ---------------------------------------------------------------- operation B (checks/B.py, it#e*)
#
# docs/designs/operation-b-upgrade.md, step 3. The factory gateway is a home as install.sh factory
# leaves it, a fake gateway answering /api/health on its port, and N's EE folder with stub
# `bin/ee-config` and `install.sh` that answer from files in the home. it#e6 reads the move's fake
# GitLab. The upgrade itself is played by rewriting the home's files between the reads.

import zipfile  # noqa: E402

import B as checks_b  # noqa: E402

N1, N = "1" * 40, "2" * 40


class _Health(http.server.BaseHTTPRequestHandler):
    up = True

    def do_GET(self):  # noqa: N802
        ok = self.path == "/api/health" and type(self).up
        self.send_response(200 if ok else 503)
        self.end_headers()
        self.wfile.write(b'{"ok": true}' if ok else b'{"ok": false}')

    def log_message(self, *_):
        pass


def _ee_zip(path, routes_text="def register_routes(app):\n    return None\n"):
    """An EE zip as build-release.sh writes it: one folder, app/issue-radar-ee with its MANIFEST."""
    files = {"app/issue-radar-ee/app.json": '{"name": "issue-radar-ee"}\n',
             "app/issue-radar-ee/backend/__init__.py": "",
             "app/issue-radar-ee/backend/routes.py": routes_text}
    man = "".join(f"{hashlib.sha256(v.encode()).hexdigest()}  {k.removeprefix('app/issue-radar-ee/')}\n"
                  for k, v in sorted(files.items()))
    files["app/issue-radar-ee/MANIFEST.sha256"] = man
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for k, v in sorted(files.items()):
            z.writestr(f"issue-radar-ee-0.1.0/{k}", v)


def _bundle_b(root, commit):
    files = {"skills/kirocrew-factory/SKILL.md": f"# the skill of {commit[:4]}\n", "tools/upgrade.py": "print(1)\n",
             "apps/factory-costs/app.json": '{"name": "factory-costs"}\n', "apps/factory-costs/README.md": "# FC\n",
             "apps/factory-costs/assets/icon.svg": "<svg/>\n",
             "apps/factory-costs/backend/main.py": f"print('{commit[:4]}')\n",
             "apps/factory-costs/ui/dist/index.mjs": "export {}\n", "apps/factory-costs/ui/icons/nav-idle.svg": "<svg/>\n",
             "apps/factory-costs/ui/src/App.tsx": "not shipped\n"}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    _ee_zip(root / "ee" / "issue-radar-ee-0.1.0.zip")
    (root / "COMMIT").write_text(commit + "\n")
    listed = sorted([*files, "ee/issue-radar-ee-0.1.0.zip"])
    (root / "SHA256SUMS").write_text("".join(f"{hashlib.sha256((root / r).read_bytes()).hexdigest()}  {r}\n" for r in listed))
    return root


def _install_b(home, bundle):
    """What install.sh factory leaves of a bundle: data/package (all but ee/) and Factory Costs."""
    pkg = home / "apps" / "issue-radar-ee" / "data" / "package"
    for line in (bundle / "SHA256SUMS").read_text().splitlines():
        rel = line.split("  ", 1)[1]
        if not rel.startswith("ee/"):
            (pkg / rel).parent.mkdir(parents=True, exist_ok=True)
            (pkg / rel).write_bytes((bundle / rel).read_bytes())
    (pkg / "COMMIT").write_bytes((bundle / "COMMIT").read_bytes())
    fc = home / "apps" / "factory-costs"
    if fc.exists():
        import shutil  # noqa: PLC0415
        shutil.rmtree(fc)
    for part in checks_b.FC_PARTS:
        src = bundle / "apps" / "factory-costs" / part
        dst = fc / part
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            import shutil  # noqa: PLC0415
            shutil.copytree(src, dst)
        else:
            dst.write_bytes(src.read_bytes())
    (fc / "data").mkdir(exist_ok=True)   # the core's, never compared
    (fc / "data" / "state.json").write_text("{}")


def _state_b(home, result, commit, previous, gateway="running"):
    (home / "factory.state.json").write_text(json.dumps(
        {"version": 1, "result": result, "commit": commit, "previous_commit": previous, "gateway": gateway,
         "stopped": None, "triager": True, "merger": True, "time": "2026-11-21T00:00:00Z"}))


@pytest.fixture
def upgraded(tmp_path, monkeypatch):
    """A good trial B, read by --take before and the check after N."""
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    monkeypatch.setenv("HOME", str(home_dir))
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "launchctl").write_text("#!/bin/sh\nexit 0\n")   # the login service is registered
    (bin_ / "launchctl").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:/usr/bin:/bin")
    monkeypatch.setenv("TRIAL_WAIT_SECS", "0")
    home = tmp_path / "factory"
    (home / "apps" / "issue-radar-ee" / "data").mkdir(parents=True)
    (home / ".ir-ee-factory").write_text(f"{home}\n")
    core = Path(f"{home}-core")
    (core / "lib" / "python3.12" / "site-packages" / "kirocrew-0.13.0.dist-info").mkdir(parents=True)
    (core / "bin").mkdir()
    (home / "switches.txt").write_text("triager on\nmerger on\nrunning\n")
    (home / "export.yaml").write_text("version: 1\nbindings:\n  - id: b1\n")
    (home / "check.txt").write_text("setup check: problems\n  no_binding: none yet\n")
    (home / "check-rc").write_text("3\n")
    ee = tmp_path / "ee"
    (ee / "bin").mkdir(parents=True)
    (ee / "bin" / "ee-config").write_text(
        'case "$1" in gateway) cat "$KIROCREW_HOME/switches.txt" ;; export) cat "$KIROCREW_HOME/export.yaml" ;;'
        ' *) exit 2 ;; esac\n')
    (ee / "install.sh").write_text('cat "$KIROCREW_HOME/check.txt"\nexit "$(cat "$KIROCREW_HOME/check-rc")"\n')
    prev, new = _bundle_b(tmp_path / "bundle-prev", N1), _bundle_b(tmp_path / "bundle-new", N)
    _install_b(home, prev)
    gw = _serve(type("HealthB", (_Health,), {"up": True}))
    forge = _move_serve(_GlForge, _forge_answers())
    (tmp_path / "person").write_text(PERSON + "\n")
    run = tmp_path / "run"
    common_args = ["--run", str(run), "--factory-home", str(home), "--factory-port", str(gw.server_port), "--ee-dir", str(ee)]
    assert check_run.main(["run.py", "--take", "--stage", "before", "--own-home", str(tmp_path / "nohome"), *common_args]) == 0
    # N's upgrade.
    _install_b(home, new)
    _state_b(home, "ok", N, N1)
    args = ["run.py", "B", "--forge", "gitlab", "--api-base", f"http://127.0.0.1:{forge.server_port}",
            "--repo", "ee-trial/trial-1", "--issue", "7", "--token-file", str(tmp_path / "person"),
            *common_args, "--bundle", str(new)]
    yield {"tmp": tmp_path, "home": home, "core": core, "run": run, "args": args, "new": new, "gw": gw,
           "forge_answers": forge.RequestHandlerClass.answers}
    gw.shutdown()
    forge.shutdown()


def _b_status(t):
    return {k: v["status"] for k, v in step._latest(t["run"]).items()}


B_GOOD = {f"it#e{i}": "ok" for i in range(2, 8)} | {"it#k1": "ok"}


def test_b_a_good_upgrade_passes_every_check(upgraded):
    rc = check_run.main(upgraded["args"])
    recs = step._latest(upgraded["run"])
    assert _b_status(upgraded) == B_GOOD, {k: v["actual"] for k, v in recs.items()}
    assert rc == 0
    before = json.loads((upgraded["run"] / "B-before.json").read_text())
    assert before["commit"] == N1 and before["core"] == "0.13.0" and before["check"] == {"rc": 3, "codes": ["no_binding"]}
    assert oct((upgraded["run"] / "B-before.json").stat().st_mode & 0o777) == "0o600"


def _break_b(t, cid):
    home, pkg = t["home"], t["home"] / "apps" / "issue-radar-ee" / "data" / "package"
    if cid == "it#e2":
        _state_b(home, "ok", N, N)          # previous_commit is not N-1's
    elif cid == "it#e3":
        (pkg / "skills" / "kirocrew-factory" / "SKILL.md").write_text("# edited\n")
    elif cid == "it#e4":
        (home / "switches.txt").write_text("triager on\nmerger off\nrunning\n")
    elif cid == "it#e5":
        d = t["core"] / "lib" / "python3.12" / "site-packages"
        (d / "kirocrew-0.13.0.dist-info").rename(d / "kirocrew-0.14.0.dist-info")
    elif cid == "it#e6":
        t["forge_answers"]["/api/v4/projects/ee-trial%2Ftrial-1/issues/7"] = {"state": "opened"}
    else:
        (home / "check.txt").write_text("setup check: problems\n  no_binding: x\n  shims_stale: y\n")


@pytest.mark.parametrize("broken", [c[0] for c in checks_b.CHECKS])
def test_b_fails_naming_the_check_that_is_broken(upgraded, broken, capsys):
    _break_b(upgraded, broken)
    rc = check_run.main(upgraded["args"])
    recs = step._latest(upgraded["run"])
    assert rc != 0 and recs[broken]["status"] == "mismatch", recs[broken]
    others = {k: v["status"] for k, v in recs.items() if k != broken and v["status"] != "ok"}
    assert not others, others
    assert f"first failed check: {broken}" in capsys.readouterr().out


@pytest.mark.parametrize("core_after, status", [("0.14.0", "ok"), ("0.13.0", "mismatch"), ("0.15.0", "mismatch")])
def test_b_on_another_kiro_crew_expects_ns_core(upgraded, core_after, status):
    """#468, the case "N-1 on another Kiro Crew": N is built for 0.14.0 and N-1's core is 0.13.0.
    The upgrade replaces the core, so it#e5 wants N's version after it, not the one before."""
    t = upgraded
    ee = Path(t["args"][t["args"].index("--ee-dir") + 1])
    (ee / "app" / "issue-radar-ee" / "core-patches").mkdir(parents=True)
    (ee / "app" / "issue-radar-ee" / "core-patches" / "core-versions").write_text("0.14.0\n0.14.0-rc.1\n")
    d = t["core"] / "lib" / "python3.12" / "site-packages"
    (d / "kirocrew-0.13.0.dist-info").rename(d / f"kirocrew-{core_after}.dist-info")
    check_run.main(t["args"])
    rec = step._latest(t["run"])["it#e5"]
    assert rec["status"] == status, rec
    if status == "mismatch":
        assert "expected N's (0.14.0)" in rec["actual"], rec


def test_b_with_ns_core_the_same_as_before_wants_it_unchanged(upgraded):
    """N names N-1's core among its versions (a tag of the same commit): the core stays."""
    t = upgraded
    ee = Path(t["args"][t["args"].index("--ee-dir") + 1])
    (ee / "core-patches").mkdir()
    (ee / "core-patches" / "core-versions").write_text("0.13.1\n0.13.0\n")
    check_run.main(t["args"])
    assert step._latest(t["run"])["it#e5"]["status"] == "ok"


@pytest.mark.parametrize("change", ["gateway stopped", "factory costs", "health"])
def test_b_sees_a_stopped_gateway_a_stale_factory_costs_and_no_answer(upgraded, change):
    t = upgraded
    if change == "gateway stopped":
        (t["home"] / "switches.txt").write_text("triager on\nmerger on\nstopped by the upgrade at 2026-11-21T00:00:00Z\n")
        cid = "it#e4"
    elif change == "factory costs":
        (t["home"] / "apps" / "factory-costs" / "backend" / "main.py").write_text("print('old')\n")
        cid = "it#e3"
    else:
        t["gw"].RequestHandlerClass.up = False
        cid = "it#e2"
    check_run.main(t["args"])
    assert step._latest(t["run"])[cid]["status"] == "mismatch", step._latest(t["run"])[cid]


def test_b_without_its_takes_or_options_is_blocked(upgraded):
    t = upgraded
    (t["run"] / "B-before.json").unlink()
    check_run.main(t["args"])
    recs = step._latest(t["run"])
    assert all(recs[f"it#e{i}"]["status"] == "blocked" for i in (2, 3, 4, 5, 7)), recs
    assert "it#e1" not in recs, recs   # #587: the broken bundle's way back is not a check of the walk
    with pytest.raises(SystemExit):
        check_run.parse(["run.py", "B", "--run", str(t["run"]), "--stage", "before"])   # --stage goes with --take
    with pytest.raises(SystemExit):
        check_run.parse(["run.py", "--take", "--run", str(t["run"]), "--stage", "after"])


def test_b_reads_ns_unpacked_ee_zip(upgraded):
    """#587, trial B on 446fb931: the unpacked EE zip has ``bin/ee-config`` and ``install.sh`` under
    ``app/issue-radar-ee/``, a checkout at the top; ``--ee-dir`` may be either."""
    t = upgraded
    ee = Path(t["args"][t["args"].index("--ee-dir") + 1])
    app = ee / "app" / "issue-radar-ee"
    app.mkdir(parents=True)
    (ee / "bin").rename(app / "bin")
    (ee / "install.sh").rename(app / "install.sh")
    check_run.main(t["args"])
    recs = step._latest(t["run"])
    assert _b_status(t) == B_GOOD, {k: v["actual"] for k, v in recs.items()}


def test_b_with_an_ee_dir_of_neither_layout_is_blocked_naming_it(upgraded):
    """#587: an --ee-dir with no bin/ee-config and no install.sh, at its top or under
    app/issue-radar-ee/, blocks the checks that run them, naming the folder."""
    t = upgraded
    ee = Path(t["args"][t["args"].index("--ee-dir") + 1])
    (ee / "bin" / "ee-config").unlink()
    (ee / "install.sh").unlink()
    check_run.main(t["args"])
    recs = step._latest(t["run"])
    for cid in ("it#e4", "it#e7"):
        assert recs[cid]["status"] == "blocked", recs[cid]
        assert f"--ee-dir {ee} has no" in recs[cid]["actual"], recs[cid]


def test_b_takes_a_role_factory_yml_does_not_name_from_the_gateway(upgraded):
    """#587, trial B on 446fb931: an older configure's factory.yml names no merger. it#e6 takes the
    merger's login from the factory gateway's acting-as; without the gateway's options it is
    blocked and names them."""
    t = upgraded
    key = "/api/v4/projects/ee-trial%2Ftrial-1/repository/files/factory.yml?ref=main"
    yml = ("humans: [ee-operator]\ncrew: [bot_crew]\ntriager: [bot_triager]\n"
           "tiers:\n  T1:\n    label: tier::1\n  T2:\n    label: tier::2\n")
    t["forge_answers"][key] = {"content": base64.b64encode(yml.encode()).decode()}
    check_run.main(t["args"])
    rec = step._latest(t["run"])["it#e6"]
    assert rec["status"] == "blocked" and "names no merger" in rec["actual"], rec
    assert "--gateway-url" in rec["actual"], rec
    gw = _move_serve(_Gw, {"/acting-as": {"triage": {"code_host": "bot_triager"}, "merge": {"code_host": "bot_merger"},
                                          "crews": {"c1": {"code_host": "bot_crew"}}}})
    tok = t["tmp"] / "gateway-token"
    tok.write_text(GW_TOKEN + "\n")
    try:
        check_run.main([*t["args"], "--gateway-url", f"http://127.0.0.1:{gw.server_port}", "--gateway-token-file", str(tok)])
    finally:
        gw.shutdown()
    rec = step._latest(t["run"])["it#e6"]
    assert rec["status"] == "ok" and "one tier label event, one merge" in rec["actual"], rec


def test_break_bundle_gives_a_bundle_that_matches_its_sums_and_whose_app_does_not_load(tmp_path):
    bundle = _bundle_b(tmp_path / "bundle", N)
    r = subprocess.run([sys.executable, str(TRIAL / "break-bundle.py"), str(bundle)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    for line in (bundle / "SHA256SUMS").read_text().splitlines():   # its own sums match
        digest, rel = line.split("  ", 1)
        assert hashlib.sha256((bundle / rel).read_bytes()).hexdigest() == digest, rel
    out = tmp_path / "unzipped"
    with zipfile.ZipFile(bundle / "ee" / "issue-radar-ee-0.1.0.zip") as z:
        z.extractall(out)
    app = out / "issue-radar-ee-0.1.0" / "app" / "issue-radar-ee"
    for line in (app / "MANIFEST.sha256").read_text().splitlines():   # and so does the app's manifest
        digest, rel = line.split("  ", 1)
        assert hashlib.sha256((app / rel).read_bytes()).hexdigest() == digest, rel
    load = subprocess.run([sys.executable, "-c", "import backend.routes"], cwd=app, capture_output=True, text=True)
    assert load.returncode != 0 and "broken on purpose by break-bundle.py" in load.stderr
    again = subprocess.run([sys.executable, str(TRIAL / "break-bundle.py"), str(bundle)], capture_output=True, text=True)
    assert again.returncode != 0 and "broken already" in again.stderr
    assert subprocess.run([sys.executable, str(TRIAL / "break-bundle.py"), str(tmp_path)],
                          capture_output=True).returncode == 2


# ---------------------------------------------------------------- it#k4, the run's pictures (#256)

def test_k4_wants_every_picture_of_the_operation_that_ran(tmp_path):
    sys.path.insert(0, str(TRIAL / "checks"))
    import pictures
    run = tmp_path / "run"
    # No operation's checks in the run: nothing says which pictures it keeps.
    assert common.k4(run, check_run.OPERATIONS, "gitlab")[0] == "skipped"
    step.log(run, "it#b1", "ok", "x", "y")                     # operation 2 ran
    status, actual = common.k4(run, check_run.OPERATIONS, "gitlab")
    assert status == "mismatch" and "setup-green (2)" in actual and "setup-gateway (2)" in actual
    # #459: the code host's pages are pictures of operation 2 again.
    assert "mr-reviews (2)" in actual and "issue-claimed (2)" in actual and "mr-summary (2)" in actual
    shots = run / "shots-gitlab"
    shots.mkdir()
    names = pictures.required("2", "gitlab")
    for i, name in enumerate(names[:-1], 1):
        (shots / f"{i:02d}-{name}.png").write_bytes(b"png")
    last = shots / f"{len(names):02d}-{names[-1]}.png"
    last.write_bytes(b"")                                     # an empty file is no picture
    status, actual = common.k4(run, check_run.OPERATIONS, "gitlab")
    assert status == "mismatch" and actual.endswith(f"{names[-1]} (2)"), actual
    last.write_bytes(b"png")
    n = len(pictures.required("2", "gitlab"))                            # the guide's pages add to it (#279, #281)
    assert common.k4(run, check_run.OPERATIONS, "gitlab") == ("ok", f"{n} picture(s) of 2 in shots-gitlab/")
    # The GitHub run reads its own folder: the twins under shots-gitlab do not count.
    assert common.k4(run, check_run.OPERATIONS, "github")[0] == "mismatch"


def test_k4_fails_on_a_picture_that_is_the_code_hosts_sign_in_page(tmp_path):
    """#458: 06, 08 and 09 of run 4 were GitLab's sign-in page, and it#k4 passed them."""
    sys.path.insert(0, str(TRIAL / "checks"))
    import pictures
    run = tmp_path / "run"
    step.log(run, "it#b1", "ok", "x", "y")
    shots = run / "shots-gitlab"
    shots.mkdir(parents=True)
    for i, name in enumerate(pictures.required("2", "gitlab"), 1):
        (shots / f"{i:02d}-{name}.png").write_bytes(b"png")
        (shots / f"{i:02d}-{name}.url").write_text("https://gitlab.stand.invalid/ee-trial/trial-1/-/issues/1\n")
    assert common.k4(run, check_run.OPERATIONS, "gitlab")[0] == "ok"
    first = sorted(shots.glob("*.url"))[0]
    first.write_text("https://gitlab.stand.invalid/users/sign_in\n")
    status, actual = common.k4(run, check_run.OPERATIONS, "gitlab")
    assert status == "mismatch" and "sign-in page" in actual and first.with_suffix(".png").name in actual, actual


def test_check_after_runs_k4(tmp_path):
    run = tmp_path / "run"
    common.take(run, tmp_path / "nohome")
    step.log(run, "it#a1", "ok", "x", "y")
    out = check("--after", "--run", str(run), "--forge", "github", "--own-home", str(tmp_path / "nohome"))
    rec = step._latest(run)["it#k4"]
    assert out.returncode != 0 and rec["status"] == "mismatch" and "factory-setup (A)" in rec["actual"], rec
