"""#46: `bin/ee-config` says which gateway it talks to and where that gateway keeps
its state. #568: it prints how many repositories the gateway merges, and there is no
gateway-wide triager or merger switch any more.

Run: uv run --no-project --with pytest pytest tests/install

The script runs against a stub `kirocrew` (prints a sign-in link) and a loopback
HTTP server that answers like the app's routes. Needs bash and curl.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

CLI = Path(__file__).resolve().parents[2] / "bin" / "ee-config"
FILE = "/gw/apps/issue-radar-ee/data/gateway-switches.json"

pytestmark = pytest.mark.skipif(shutil.which("curl") is None, reason="needs curl")


class Gateway:
    def __init__(self, tmp_path: Path) -> None:
        self.switches = {"merges": 0, "migrated": None, "problem": None, "file": FILE, "written": False,
                         "stopped": False, "stopped_by": None, "stopped_at": None}
        self.puts: list[dict] = []
        self.put_paths: list[str] = []
        self.posts: list[tuple[str, dict]] = []
        self.apply_text = ""
        self.release: dict = {"installed": "v0.2.0", "newest": "v0.3.0", "error": None}
        self.release_status = 200
        self.check: dict = {"ok": True, "problems": [], "warnings": []}
        self.running: dict = {"crews": [], "steps": []}
        self.put_answer: dict | None = None  # #708: what a binding's switch route answers
        gw = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                pass

            def _send(self, body: str) -> None:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body.encode())

            def do_GET(self) -> None:
                if self.path.endswith("/release"):
                    self.send_response(gw.release_status)
                    self.end_headers()
                    self.wfile.write(json.dumps(gw.release).encode())
                elif self.path.endswith("/setup/check"):
                    self._send(json.dumps(gw.check, indent=2))
                elif self.path.endswith("/gateway"):
                    self._send(json.dumps(gw.switches))
                elif self.path.endswith("/gateway?running=1"):   # #575: with what runs, by name
                    self._send(json.dumps({**gw.switches, "running": gw.running}))
                elif "/config/export" in self.path:
                    self._send("version: 1\n")
                else:
                    self._send("signed in")

            def do_POST(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                gw.posts.append((self.path, json.loads(raw or b"{}")))
                self._send(gw.apply_text)

            def do_PUT(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                gw.puts.append(body)
                gw.put_paths.append(self.path)
                if gw.put_answer is not None:
                    self._send(json.dumps(gw.put_answer))
                    return
                if "stopped" in body:  # #166: Stop, Hard stop, Resume
                    on = body["stopped"]
                    gw.switches.update(stopped=on, stopped_by="ada via ee-config" if on else None,
                                       stopped_at="2026-11-20T15:00:00Z" if on else None, written=True)
                else:
                    gw.switches.update(body, written=True)
                self._send(json.dumps(gw.switches))

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        stub = self.bin / "kirocrew"
        stub.write_text(f'#!/bin/sh\necho "Dashboard: http://127.0.0.1:{self.port}/?token=tok"\n')
        stub.chmod(0o755)
        self.home = tmp_path

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home)}
        return subprocess.run(["bash", str(CLI), *args, "--port", str(self.port)], env=env,
                              capture_output=True, text=True, timeout=60)


@pytest.fixture
def gateway(tmp_path: Path):
    gw = Gateway(tmp_path)
    try:
        yield gw
    finally:
        gw.server.shutdown()
        gw.server.server_close()


def test_gateway_names_the_port_the_merges_and_the_switch_file(gateway: Gateway) -> None:
    r = gateway.run("gateway")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == ["merges: 0 repositories", "running", f"file: {FILE}", "file not written yet"]
    assert r.stderr.splitlines() == [f"ee-config: gateway on port {gateway.port}"]
    gateway.switches.update(merges=2, written=True)
    assert gateway.run("gateway").stdout.splitlines()[0] == "merges: 2 repositories"
    gateway.switches.update(merges=None)  # the role store cannot be read
    assert gateway.run("gateway").stdout.splitlines()[0] == "merges: unknown"
    # Review of !611: merging none but holding a merger account of its own: the first gateway still
    gateway.switches.update(merges=0, merger_accounts=1)
    assert gateway.run("gateway").stdout.splitlines()[:2] == ["merges: 0 repositories", "merger accounts: 1"]
    gateway.switches.update(merges=2)
    assert gateway.run("gateway").stdout.splitlines()[1] != "merger accounts: 1"


@pytest.mark.parametrize("args", [("triager", "off"), ("merger", "on"), ("triager", "off", "merger", "off")])
def test_the_gateway_wide_switches_are_refused_before_anything_is_asked(gateway: Gateway, args: tuple) -> None:
    """#568: the triager and the merger are switched per repository."""
    r = gateway.run("gateway", *args)
    assert r.returncode == 2
    assert "switched per repository, in its Merging and triage block on the Setup page" in r.stderr
    assert gateway.puts == []


def test_the_rows_the_migration_named_are_printed(gateway: Gateway) -> None:
    gateway.switches["migrated"] = {"version": 1, "needs_account": [{"binding": "stand-calc", "role": "merger"},
                                                                    {"binding": "stand-calc", "role": "triager"}]}
    r = gateway.run("gateway")
    assert r.stdout.splitlines()[1:3] == ["needs an account of its own: merger of stand-calc",
                                         "needs an account of its own: triager of stand-calc"]


def test_a_broken_switch_file_is_not_called_the_default(gateway: Gateway) -> None:
    gateway.switches.update(problem=f"{FILE} is not a valid switch file")
    r = gateway.run("gateway")
    assert r.returncode == 0, r.stderr
    assert "problem: " in r.stdout and "file not written yet" not in r.stdout


def test_export_keeps_stdout_for_the_config(gateway: Gateway) -> None:
    r = gateway.run("export")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "version: 1\n"
    assert r.stderr.splitlines() == [f"ee-config: gateway on port {gateway.port}"]


def _roles(home: Path, **bindings: dict) -> None:
    roles = {"version": 1, "credentials": {"m": {"kind": "env", "name": "M"}, "nc": {"kind": "not-carried"}},
             "forges": {"f": {"kind": "gitlab", "host": "h", "roles": {}}}, "bindings": bindings}
    p = home / "apps" / "issue-radar-ee" / "data" / "roles.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(roles))


def test_gateway_with_a_home_reads_its_files_without_a_token(gateway: Gateway, tmp_path: Path) -> None:
    """#62: an agent of another gateway may not mint a dashboard token. #568: the merges are
    counted from the home's role store as the app counts them."""
    (gateway.bin / "kirocrew").write_text("#!/bin/sh\necho 'not allowed' >&2\nexit 1\n")
    home = tmp_path / "sandbox"
    sw = home / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json"
    # A --home without the app (a typo) is an error.
    r = gateway.run("gateway", "--home", str(home))
    assert r.returncode == 1 and "has no Issue Radar EE" in r.stderr
    sw.parent.parent.mkdir(parents=True)
    r = gateway.run("gateway", "--home", str(home))
    assert r.returncode == 0, r.stderr
    assert "read from the files in --home" in r.stderr
    assert r.stdout.splitlines() == ["merges: 0 repositories", "running", f"file: {sw}", "file not written yet"]
    # one merges: its own account, switch on; the others: off, no account, or the old mark
    _roles(home, a={"forge": "f", "roles": {"merger": "m"}},
           b={"forge": "f", "roles": {"merger": "m"}, "merger_off": True},
           c={"forge": "f", "roles": {}}, d={"forge": "f", "roles": {"merger": "nc"}})
    sw.write_text('{"version": 1, "triager": false, "merger": true}\n')  # an earlier file: read as valid
    r = gateway.run("gateway", "--home", str(home))
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == ["merges: 1 repositories", "running", f"file: {sw}"]
    # Review of !611: an earlier "merger": false not migrated yet holds the merger here, as in the app.
    sw.write_text('{"version": 1, "triager": true, "merger": false}\n')
    r = gateway.run("gateway", "--home", str(home))
    assert r.stdout.splitlines()[0] == "merges: 0 repositories"
    # Review of !611: its only merger account with "Merges here" off: merges none, holds one.
    sw.write_text('{"version": 1}\n')
    _roles(home, b={"forge": "f", "roles": {"merger": "m"}, "merger_off": True})
    r = gateway.run("gateway", "--home", str(home))
    assert r.stdout.splitlines()[:2] == ["merges: 0 repositories", "merger accounts: 1"]
    _roles(home, a={"forge": "f", "roles": {"merger": "m"}},
           b={"forge": "f", "roles": {"merger": "m"}, "merger_off": True},
           c={"forge": "f", "roles": {}}, d={"forge": "f", "roles": {"merger": "nc"}})
    # The rows the migration named come from its record, as from the gateway.
    sw.write_text('{"version": 1}\n')
    (home / "apps" / "issue-radar-ee" / "data" / "role-switches-migrated.json").write_text(json.dumps(
        {"version": 1, "needs_account": [{"binding": "c", "role": "merger"}, {"binding": "c", "role": "triager"}]}))
    r = gateway.run("gateway", "--home", str(home))
    assert r.stdout.splitlines()[:3] == ["merges: 1 repositories", "needs an account of its own: merger of c",
                                         "needs an account of its own: triager of c"]
    (home / "apps" / "issue-radar-ee" / "data" / "role-switches-migrated.json").unlink()
    # Not a valid version 1 file: stopped, as the app reads it.
    sw.write_text('{"version": 2, "triager": true}\n')
    r = gateway.run("gateway", "--home", str(home))
    assert r.stdout.splitlines()[:2] == ["merges: 1 repositories", "stopped"] and "problem: " in r.stdout
    # A role store that cannot be read: unknown.
    (home / "apps" / "issue-radar-ee" / "data" / "roles.json").write_text("{")
    r = gateway.run("gateway", "--home", str(home))
    assert r.stdout.splitlines()[0] == "merges: unknown"
    assert gateway.puts == []
    # Stop keeps the token: refused here, because there is none.
    r = gateway.run("gateway", "--home", str(home), "stop")
    assert r.returncode == 1 and "no dashboard token" in r.stderr


def test_gateway_with_a_home_and_a_token_still_asks_the_gateway(gateway: Gateway, tmp_path: Path) -> None:
    """--port and --home together, with a token (add-gateway.sh): the live answer, not the files."""
    sw = tmp_path / "gw" / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json"
    sw.parent.mkdir(parents=True)
    sw.write_text('{"version": 1}\n')
    gateway.switches.update(merges=3, written=True)
    r = gateway.run("gateway", "--home", str(tmp_path / "gw"))
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[0] == "merges: 3 repositories" and "files in --home" not in r.stderr


@pytest.mark.parametrize("counts, code", [
    ("error=0 applied=true unverified=0", 0),
    ("error=4 applied=true unverified=4", 3),   # #17: applied, only the verification failed
    ("error=5 applied=true unverified=4", 1),
    ("error=1 applied=false unverified=1", 1),
    ("error=2 applied=true", 1),                 # an older gateway without `unverified`
])
def test_apply_exits_3_when_only_the_verification_failed(gateway: Gateway, tmp_path: Path, counts: str,
                                                          code: int) -> None:
    gateway.apply_text = f"OP KIND ID DETAIL\ncounts create=1 update=0 noop=0 unmanaged=0 unsupported=0 {counts}\n"
    cfg = tmp_path / "c.yaml"
    cfg.write_text("version: 1\n")
    r = gateway.run("apply", str(cfg))
    assert r.returncode == code, r.stdout + r.stderr
    assert counts in r.stdout


def test_usage_prints_the_whole_header(gateway: Gateway) -> None:
    # The review of 265ba4a: the exit-code line pushed "Needs bash, curl ..." out of `usage`.
    r = gateway.run("nonsense")
    assert "3 `apply` applied everything" in r.stdout and "Needs bash, curl, awk" in r.stdout


def test_stop_hard_stop_and_resume_send_their_bodies(gateway: Gateway) -> None:
    """#166, design test 9."""
    r = gateway.run("gateway", "stop")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[1] == "stopped by ada via ee-config at 2026-11-20T15:00:00Z"
    assert gateway.run("gateway", "hard-stop").returncode == 0
    r = gateway.run("gateway", "resume")
    assert r.returncode == 0 and r.stdout.splitlines()[1] == "running"
    assert gateway.puts == [{"stopped": True, "via": "ee-config"},
                            {"stopped": True, "hard": True, "via": "ee-config"},
                            {"stopped": False, "via": "ee-config"}]
    for bad in (("stop", "now"), ("pause",), ("stop", "resume")):
        assert gateway.run("gateway", *bad).returncode == 2, bad
    assert len(gateway.puts) == 3


def test_the_home_fallback_prints_the_stopped_line(gateway: Gateway, tmp_path: Path) -> None:
    (gateway.bin / "kirocrew").write_text("#!/bin/sh\nexit 1\n")
    sw = tmp_path / "sb" / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json"
    sw.parent.mkdir(parents=True)
    sw.write_text(json.dumps({"version": 1, "stopped": True,
                              "stopped_by": "ada via dashboard", "stopped_at": "2026-11-20T15:00:00Z"}, indent=2))
    r = gateway.run("gateway", "--home", str(tmp_path / "sb"))
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == ["merges: 0 repositories", "stopped by ada via dashboard at 2026-11-20T15:00:00Z",
                                     f"file: {sw}"]
    sw.write_text('{"version": 1, "stopped": true}\n')  # the app reads this as invalid
    r = gateway.run("gateway", "--home", str(tmp_path / "sb"))
    assert r.stdout.splitlines()[1] == "stopped" and "problem: " in r.stdout


def test_an_unreadable_file_reads_stopped_with_its_problem(gateway: Gateway) -> None:
    """The gateway's answer for a file it cannot read: stopped, no who and when."""
    gateway.switches.update(problem=f"{FILE} is not a valid switch file",
                            stopped=True, stopped_by=None, stopped_at=None)
    r = gateway.run("gateway")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[:2] == ["merges: 0 repositories", "stopped"] and "problem: " in r.stdout


def test_hard_stop_on_a_core_without_it_says_only_stop_was_done(gateway: Gateway) -> None:
    gateway.switches.update(hard_done=False)
    r = gateway.run("gateway", "hard-stop")
    assert r.returncode == 1 and "only Stop was done" in r.stderr
    assert r.stdout.splitlines()[1].startswith("stopped by ")


def test_gateway_prints_the_layouts_the_build_reads(gateway: Gateway) -> None:
    """#72: the upgrade's pre-check reads this line; a build that does not answer it prints none."""
    gateway.switches["layouts"] = ["legacy", "kcfactory"]
    r = gateway.run("gateway")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[:3] == ["merges: 0 repositories", "running", "layouts: [legacy, kcfactory]"]


def test_second_gateway_asks_for_a_bundle_without_the_merger_and_the_triager(gateway: Gateway, tmp_path: Path) -> None:
    """#194: `--with-secrets --second-gateway` sends `second_gateway: true`; a plain bundle
    sends it false, and the flag is refused wherever there is no bundle."""
    gateway.apply_text = json.dumps({"path": "x", "human_left_out": [], "human_included": []})
    r = gateway.run("export", "--with-secrets", "--second-gateway", "-o", str(tmp_path / "b.yaml"))
    assert r.returncode == 0, r.stderr
    path, body = gateway.posts[-1]
    assert path.endswith("/config/export-bundle")
    assert body["second_gateway"] is True and body["include_human_credentials"] is False
    assert "merging and triage switched off" in r.stderr
    r = gateway.run("export", "--with-secrets", "-o", str(tmp_path / "c.yaml"))
    assert r.returncode == 0, r.stderr
    assert gateway.posts[-1][1]["second_gateway"] is False and "switched off" not in r.stderr
    n = len(gateway.posts)
    for args in (("export", "--second-gateway"), ("apply", str(tmp_path / "b.yaml"), "--second-gateway"),
                 ("gateway", "--second-gateway")):
        r = gateway.run(*args)
        assert r.returncode == 2, (args, r.stderr)
    assert len(gateway.posts) == n and gateway.puts == []
    assert "--second-gateway" in gateway.run("nonsense").stdout


def test_a_gateway_only_removal_says_the_code_host_keeps_what_it_forgot(gateway: Gateway) -> None:
    """#595: the agent handed the person the accounts a `--gateway-only` removal forgot, which
    the repository's main gateway still used. Those are `kept_on_code_host`, and its line says
    none is to delete while the repository stays; it never says to delete them there."""
    gateway.apply_text = json.dumps({"id": "calc", "removed": True, "gateway_only": True, "not_revoked": [],
                                     "kept_on_code_host": [{"ref": "calc-automation", "login": "bot",
                                                            "kind": "app_made", "why": "gateway_only"}]})
    r = gateway.run("remove", "calc", "--gateway-only")
    assert r.returncode == 0, r.stderr
    assert "not_revoked lists" not in r.stderr and "delete them there" not in r.stderr
    assert "kept_on_code_host lists the accounts this gateway forgot" in r.stderr
    assert "none of them is to delete while the repository stays" in r.stderr
    gateway.apply_text = json.dumps({"id": "calc", "removed": True, "gateway_only": True, "not_revoked": [],
                                     "kept_on_code_host": []})
    r = gateway.run("remove", "calc", "--gateway-only")
    assert r.returncode == 0 and "kept_on_code_host" not in r.stderr, r.stderr


def test_remove_sends_the_id_twice_and_warns_about_what_it_did_not_revoke(gateway: Gateway) -> None:
    """#202: `remove <binding> [--gateway-only]` posts `{confirm: <id>, gateway_only}` to
    `/bindings/<id>/remove`; an id with other characters, a missing id and `--gateway-only`
    on another command are refused before any call."""
    gateway.apply_text = json.dumps({"id": "calc", "removed": True, "not_revoked": []})
    r = gateway.run("remove", "calc")
    assert r.returncode == 0, r.stderr
    assert gateway.posts[-1] == ("/api/apps/issue-radar-ee/bindings/calc/remove", {"confirm": "calc", "gateway_only": False})
    assert "not_revoked lists" not in r.stderr
    gateway.apply_text = json.dumps({"id": "calc", "removed": True,
                                     "not_revoked": [{"ref": "ops", "login": "maria", "kind": "own_token"}]})
    r = gateway.run("remove", "calc", "--gateway-only")
    assert r.returncode == 0, r.stderr
    assert gateway.posts[-1] == ("/api/apps/issue-radar-ee/bindings/calc/remove", {"confirm": "calc", "gateway_only": True})
    assert "not_revoked lists the accounts" in r.stderr and '"own_token"' in r.stdout
    n = len(gateway.posts)
    for args in (("remove",), ("remove", "Calc"), ("remove", "a/b"), ("export", "--gateway-only"),
                 ("gateway", "--gateway-only"), ("remove", "calc", "--check")):
        assert gateway.run(*args).returncode == 2, args
    assert len(gateway.posts) == n and gateway.puts == []
    assert "ee-config remove <binding> [--gateway-only]" in gateway.run("nonsense").stdout


def test_568_repo_turns_one_repositorys_merging_or_triage_on_or_off(gateway: Gateway) -> None:
    """#568: `repo <binding> merging|triage on|off` puts `{enabled}` to that binding's merger or
    triager route; anything else is refused before any call."""
    for args, route, on in ((("calc", "merging", "on"), "merger", True), (("calc", "triage", "off"), "triager", False)):
        r = gateway.run("repo", *args)
        assert r.returncode == 0, r.stderr
        assert gateway.put_paths[-1] == f"/api/apps/issue-radar-ee/bindings/calc/{route}"
        assert gateway.puts[-1] == {"enabled": on}
        assert r.stdout.strip() == f"{args[1]} {args[2]}: calc"
    n = len(gateway.puts)
    for args in (("repo",), ("repo", "calc"), ("repo", "calc", "merging"), ("repo", "Calc", "merging", "on"),
                 ("repo", "calc", "merger", "on"), ("repo", "calc", "triage", "maybe"),
                 ("repo", "calc", "triage", "on", "x"), ("repo", "calc", "triage", "on", "--check")):
        assert gateway.run(*args).returncode == 2, args
    assert len(gateway.puts) == n


def test_708_repo_merging_on_says_when_the_factorys_merger_waits_for_a_yes(gateway: Gateway) -> None:
    """#708: where the factory is in the repository, "on" switches nothing until a person's yes to
    the factory's merger plan; the command says so and fails, and a triage crew made is named."""
    gateway.put_answer = {"id": "calc", "enabled": False, "needs_yes": "factory_merger"}
    r = gateway.run("repo", "calc", "merging", "on")
    assert r.returncode == 1 and r.stdout == ""
    assert "merging stays off for calc: the factory is in this repository" in r.stderr
    gateway.put_answer = {"id": "calc", "enabled": False}
    r = gateway.run("repo", "calc", "merging", "on")
    assert r.returncode == 1 and "merging is still off for calc" in r.stderr
    gateway.put_answer = {"id": "calc", "enabled": True, "triage_crew": {"made": "Triage", "note": None}}
    r = gateway.run("repo", "calc", "triage", "on")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == ["triage on: calc", "made the crew Triage: calc"]
    gateway.put_answer = {"id": "calc", "enabled": False}
    assert gateway.run("repo", "calc", "merging", "off").returncode == 0


# ---------------------------------------------------------------- #243: the home's own core mints the token

def _core(home: Path, port: int, log: Path) -> Path:
    """A factory home's core with a `kirocrew` that records who called it and gives a sign-in link."""
    kc = Path(f"{home}-core") / "bin" / "kirocrew"
    kc.parent.mkdir(parents=True)
    kc.write_text(f'#!/bin/sh\necho "core $KIROCREW_HOME $*" >> "{log}"\n'
                  f'echo "Dashboard: http://127.0.0.1:{port}/?token=tok"\n')
    kc.chmod(0o755)
    return kc


def _run(gw: Gateway, *args: str, path: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(CLI), *args, "--port", str(gw.port)],
                          env={"PATH": path, "HOME": str(gw.home), **env}, capture_output=True, text=True, timeout=60)


def test_a_factory_home_with_no_kirocrew_on_path_uses_its_own_core(gateway: Gateway, tmp_path: Path) -> None:
    """A server with only a factory gateway: no `kirocrew` on PATH, the core in <home>-core."""
    home, log = tmp_path / "factory", tmp_path / "calls"
    (home / "apps" / "issue-radar-ee").mkdir(parents=True)
    _core(home, gateway.port, log)
    r = _run(gateway, "gateway", "stop", "--home", str(home), path="/usr/bin:/bin")
    assert r.returncode == 0, r.stderr
    assert gateway.puts == [{"stopped": True, "via": "ee-config"}]
    assert log.read_text().splitlines() == [f"core {home} token --port {gateway.port}"]
    # KIROCREW_HOME stands for --home.
    r = _run(gateway, "gateway", "resume", path="/usr/bin:/bin", KIROCREW_HOME=str(home))
    assert r.returncode == 0, r.stderr
    assert gateway.puts[-1] == {"stopped": False, "via": "ee-config"}


def test_another_kirocrew_on_path_is_not_used_when_the_home_has_its_own_core(gateway: Gateway, tmp_path: Path) -> None:
    home, log = tmp_path / "factory", tmp_path / "calls"
    _core(home, gateway.port, log)
    other = tmp_path / "other-bin"
    other.mkdir()
    (other / "kirocrew").write_text(f'#!/bin/sh\necho "path $*" >> "{log}"\nexit 1\n')
    (other / "kirocrew").chmod(0o755)
    core = tmp_path / "kc-core"   # KIROCREW_CORE comes after the home's own core too
    (core / "bin").mkdir(parents=True)
    (core / "bin" / "kirocrew").write_text(f'#!/bin/sh\necho "env-core $*" >> "{log}"\nexit 1\n')
    (core / "bin" / "kirocrew").chmod(0o755)
    r = _run(gateway, "gateway", "stop", "--home", str(home), path=f"{other}:/usr/bin:/bin",
             KIROCREW_CORE=str(core))
    assert r.returncode == 0, r.stderr
    assert log.read_text().splitlines() == [f"core {home} token --port {gateway.port}"]


def test_kirocrew_core_comes_before_path_when_the_home_has_no_core(gateway: Gateway, tmp_path: Path) -> None:
    log = tmp_path / "calls"
    core = tmp_path / "kc-core"
    _core(core.with_name("kc"), gateway.port, log)            # makes tmp/kc-core/bin/kirocrew
    r = _run(gateway, "gateway", "stop", "--home", str(tmp_path / "no-core"),
             path=f"{gateway.bin}:/usr/bin:/bin", KIROCREW_CORE=str(core))
    assert r.returncode == 0, r.stderr
    assert log.read_text().splitlines() == [f"core {tmp_path / 'no-core'} token --port {gateway.port}"]


def test_the_homes_launcher_comes_before_its_core(gateway: Gateway, tmp_path: Path) -> None:
    """#384: <home>/bin/kirocrew, the home's launcher, mints the token when it is there."""
    home, log = tmp_path / "factory", tmp_path / "calls"
    _core(home, gateway.port, log)
    launcher = home / "bin" / "kirocrew"
    launcher.parent.mkdir(parents=True)
    launcher.write_text(f'#!/bin/sh\necho "launcher $*" >> "{log}"\n'
                        f'echo "Dashboard: http://127.0.0.1:{gateway.port}/?token=tok"\n')
    launcher.chmod(0o755)
    r = _run(gateway, "gateway", "stop", "--home", str(home), path="/usr/bin:/bin")
    assert r.returncode == 0, r.stderr
    assert log.read_text().splitlines() == [f"launcher token --port {gateway.port}"]


def test_no_kirocrew_anywhere_names_the_places_it_looked_in(gateway: Gateway, tmp_path: Path) -> None:
    home = tmp_path / "factory"
    (home / "apps" / "issue-radar-ee").mkdir(parents=True)
    r = _run(gateway, "gateway", "stop", "--home", str(home), path="/usr/bin:/bin",
             KIROCREW_CORE=str(tmp_path / "nowhere"))
    assert r.returncode == 1
    assert (f"no Kiro Crew to mint the dashboard token: looked for {home}/bin/kirocrew, {home}-core/bin/kirocrew, "
            f"{tmp_path / 'nowhere'}/bin/kirocrew and kirocrew on PATH") in r.stderr
    r = _run(gateway, "apply", str(tmp_path / "c.yaml"), path="/usr/bin:/bin")
    assert r.returncode == 1
    assert ("looked for <--home>/bin/kirocrew, <--home>-core/bin/kirocrew, $KIROCREW_CORE (not set)/bin/kirocrew and kirocrew on PATH"
            in r.stderr)
    assert gateway.puts == [] and gateway.posts == []
    # The read-only `gateway --home` still reads the home's files with no Kiro Crew at all.
    r = _run(gateway, "gateway", "--home", str(home), path="/usr/bin:/bin")
    assert r.returncode == 0 and r.stdout.splitlines()[:2] == ["merges: 0 repositories", "running"]


def test_release_prints_the_gateway_answer_as_one_json_line(gateway: Gateway) -> None:
    """#260: `ee-config release` reads the release channel once."""
    r = gateway.run("release")
    assert r.returncode == 0, r.stderr
    assert r.stdout.count("\n") == 1
    assert json.loads(r.stdout) == gateway.release


def test_release_exits_1_when_the_channel_could_not_be_read(gateway: Gateway) -> None:
    gateway.release = {"installed": "v0.2.0", "newest": None, "error": "the channel answered HTTP 404"}
    r = gateway.run("release")
    assert r.returncode == 1
    assert json.loads(r.stdout)["error"] == "the channel answered HTTP 404"


def test_release_takes_no_file_and_says_an_http_error(gateway: Gateway) -> None:
    assert gateway.run("release", "x.yaml").returncode == 2
    gateway.release_status = 403
    r = gateway.run("release")
    assert r.returncode == 1 and r.stdout == ""
    assert "ee-config: HTTP 403" in r.stderr


def test_a_factory_home_without_a_port_talks_to_that_homes_gateway(gateway: Gateway, tmp_path: Path) -> None:
    """#274: `ee-config gateway --home <factory home>` with no --port and no KIROCREW_PORT takes
    the port the home has in ~/.issue-radar-ee/factories, so the agent's command names no port."""
    home = tmp_path / "factory-home"
    home.mkdir()
    (home / ".ir-ee-factory").write_text("")
    reg = gateway.home / ".issue-radar-ee" / "factories"
    reg.parent.mkdir(parents=True, exist_ok=True)
    reg.write_text(f"/elsewhere 6000\n{home.resolve()} {gateway.port}\n")
    env = {"PATH": f"{gateway.bin}:/usr/bin:/bin", "HOME": str(gateway.home)}
    r = subprocess.run(["bash", str(CLI), "gateway", "--home", str(home)], env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and f"gateway on port {gateway.port}" in r.stderr, r.stdout + r.stderr
    assert "merges: 0 repositories" in r.stdout
    # --port and KIROCREW_PORT still win; a home that is not a factory home keeps the default.
    r = subprocess.run(["bash", str(CLI), "gateway", "--home", str(home), "--port", "6001"], env=env,
                       capture_output=True, text=True, timeout=60)
    assert "gateway on port 6001" in r.stderr
    # A KIROCREW_PORT the agent's shell inherited from its own gateway does not win over the home.
    r = subprocess.run(["bash", str(CLI), "gateway", "--home", str(home)], env={**env, "KIROCREW_PORT": "6002"},
                       capture_output=True, text=True, timeout=60)
    assert f"gateway on port {gateway.port}" in r.stderr, r.stderr
    # A sandbox home (an old gateway of a move, gateways.md) reads its own sandbox.port.
    sandbox = tmp_path / "sandbox-home"
    sandbox.mkdir()
    (sandbox / ".ir-ee-sandbox").write_text("")
    (sandbox / "sandbox.port").write_text(f"{gateway.port}\n")
    r = subprocess.run(["bash", str(CLI), "gateway", "--home", str(sandbox)], env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and f"gateway on port {gateway.port}" in r.stderr, r.stdout + r.stderr
    plain = tmp_path / "plain"
    plain.mkdir()
    r = subprocess.run(["bash", str(CLI), "gateway", "--home", str(plain)], env=env,
                       capture_output=True, text=True, timeout=60)
    assert "gateway on port 5476" in r.stderr


def test_setup_check_prints_the_check_as_one_json_line(gateway: Gateway) -> None:
    """#285: `ee-config setup-check` reads GET /setup/check; exit 0 with no problem."""
    r = gateway.run("setup-check")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == gateway.check and len(r.stdout.splitlines()) == 1


def test_setup_check_exits_1_with_a_problem_and_takes_no_file(gateway: Gateway) -> None:
    gateway.check = {"ok": False, "problems": [{"code": "shims_missing", "message": "install the shims"}],
                     "warnings": []}
    r = gateway.run("setup-check")
    assert r.returncode == 1
    assert json.loads(r.stdout)["problems"][0]["code"] == "shims_missing"
    assert gateway.run("setup-check", "x.yaml").returncode == 2


def test_drain_sends_its_body_and_prints_the_draining_line(gateway: Gateway) -> None:
    """#393, design test 5: `gateway drain`, and the third line while draining."""
    gateway.switches.update(draining_by="ada via ee-config", draining_at="2026-11-24T22:00:00Z", held=2)
    r = gateway.run("gateway", "drain")
    assert r.returncode == 0, r.stderr
    assert gateway.puts == [{"draining": True, "via": "ee-config"}]
    assert r.stdout.splitlines()[1] == "draining since 2026-11-24T22:00:00Z by ada via ee-config, 2 issue(s) held"
    assert gateway.run("gateway", "drain", "now").returncode == 2
    assert len(gateway.puts) == 1


def test_the_home_fallback_reads_the_drain_keys(gateway: Gateway, tmp_path: Path) -> None:
    (gateway.bin / "kirocrew").write_text("#!/bin/sh\nexit 1\n")
    sw = tmp_path / "fy" / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json"
    sw.parent.mkdir(parents=True)
    drain = {"draining": True, "draining_by": "ada via dashboard", "draining_at": "2026-11-24T22:00:00Z"}
    sw.write_text(json.dumps({"version": 1, **drain}, indent=2))
    r = gateway.run("gateway", "--home", str(tmp_path / "fy"))
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == ["merges: 0 repositories", "draining since 2026-11-24T22:00:00Z by ada via dashboard",
                                     f"file: {sw}"]
    # The Drain keys with the Stop keys, or only some of them: invalid, as the app reads it.
    for doc in ({"version": 1, **drain, "stopped": True, "stopped_by": "x", "stopped_at": "2026-11-24T22:00:00Z"},
                {"version": 1, "draining": True, "draining_by": "x"}):
        sw.write_text(json.dumps(doc))
        r = gateway.run("gateway", "--home", str(tmp_path / "fy"))
        assert r.stdout.splitlines()[:2] == ["merges: 0 repositories", "stopped"] and "problem: " in r.stdout, doc


def test_gateway_running_names_each_crew_turn_and_step_that_runs(gateway: Gateway) -> None:
    """#575: `carrier pause --force` and `carrier upgrade --force` name what they cut, from
    `ee-config gateway --running` (GET /gateway?running=1); a plain read names nothing."""
    gateway.switches.update(finishing=2)
    gateway.running = {"crews": [{"name": "Cigar", "number": 571}, {"crew_id": "c_1"}],
                       "steps": [{"step": "triager"}]}
    r = gateway.run("gateway", "--running")
    assert r.returncode == 0, r.stderr
    assert "finishing: 2" in r.stdout.splitlines()
    assert "running: Cigar (#571), c_1, the triager step" in r.stdout.splitlines()
    assert not any(ln.startswith("running: ") for ln in gateway.run("gateway").stdout.splitlines())
    assert gateway.run("gateway", "stop", "--running").returncode == 2 and gateway.puts == []
