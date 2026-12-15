"""#314: `install.sh factory state pack`, step 5 of docs/designs/move-carries-state.md.

The pack of sections 3 and 4, on a fake factory home: its own core is a real venv whose
`kiro_crew` and `kirocrew` are fakes (the snapshot writes a small tar and records how it
was called), and the radar's own code in the home's `vendor/` is a fake `crew_store` that
answers the planted open work items. The worktree is a real git clone with a remote.
"""

from __future__ import annotations

import http.server
import json
import os
import socket
import stat
import subprocess
import sys
import tarfile
import threading
import venv
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
INSTALL = EE / "install.sh"
APP = "issue-radar-ee"
SECRET = "glpat-PLANTED-0123456789"
BODE, JRR, GONE = "c_1a2b3c4d", "c_5e6f7a8b", "c_99999999"


def _bundle_core() -> str:
    """The Kiro Crew version this installer is built for, as install.sh's bundle_core reads it."""
    patches = EE / "core-patches"
    versions = patches / "core-versions"
    if versions.is_file() and versions.read_text().strip():
        return versions.read_text().splitlines()[0].strip()
    (d,) = [p for p in patches.glob("kc*") if p.is_dir()]
    return d.name[2:]


KIROCREW = r'''#!/bin/sh
# A fake `kirocrew`: records its arguments and KIROCREW_HOME, and for `snapshot` writes one
# small .tar.gz into the folder it was given, as the core names its snapshots.
printf '%s|%s\n' "$KIROCREW_HOME" "$*" >>"LOG"
[ -f "LOG.fails" ] && { echo "snapshot refused" >&2; exit 4; }
if [ "$1" = snapshot ]; then
  echo "memory rows" >"$2/memory.db"
  tar -czf "$2/kirocrew-snapshot-20261124T000000Z.tar.gz" -C "$2" memory.db && rm "$2/memory.db"
fi
'''

VAULT = '''import json
from pathlib import Path


class SecretVault:
    """The core's vault, faked: list_names reads the names a test wrote beside secrets.enc."""

    def __init__(self, config_dir):
        self._dir = Path(config_dir) / ".vault"

    def list_names(self):
        return json.loads((self._dir / "names.json").read_text())
'''

CREW_STORE = '''import json, os
from pathlib import Path


def list_work_items_strict(owner, repo, crew_id, root=None, *, open_only=False):
    seen = Path(os.environ["KIROCREW_HOME"]) / "planted-roots.log"
    with seen.open("a") as fh:
        fh.write(f"{crew_id} {root}\\n")
    """The radar's strict reader, faked: the items a test planted, by crew id; a crew named
    in planted-unfoldable raises, as a crew log that cannot be folded does."""
    home = Path(os.environ["KIROCREW_HOME"])
    if (home / "planted-unfoldable").is_file() and crew_id in (home / "planted-unfoldable").read_text():
        raise ValueError("the crew log cannot be folded")
    items = json.loads((home / "planted-items.json").read_text())
    got = items.get(f"{owner}/{repo}:{crew_id}", [])
    return [i for i in got if not open_only or i.get("phase") != "resolved"]
'''

EE_CREDS = '''import json, os
from pathlib import Path


def home_for(data_dir):
    """This gateway's EE home, faked: the folder a test names."""
    return Path((Path(os.environ["KIROCREW_HOME"]) / "planted-ee-home").read_text().strip())
'''


STORE = '''from pathlib import Path


def provider_root(root=None, *, provider, host):
    """The radar's store root, faked: one folder per provider and host, as the real one keys it."""
    return Path("/store") / provider / (host or "-")
'''


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True,
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}).stdout


def _unit(root: Path, name: str, slot: str, lines: int = 3) -> None:
    d = root / "crew-log" / "sessions" / name
    d.mkdir(parents=True)
    rows = [{"type": "header", "slot": slot}] + [{"type": "radar", "n": i} for i in range(lines)]
    (d / "log-000001.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


class Home:
    """A fake factory home with its core, its app, a crew workspace and a git remote."""

    def __init__(self, root: Path) -> None:
        self.user = root / "user"
        self.user.mkdir()
        self.home = self.user / "ir-ee-factory"
        self.home.mkdir()
        (self.home / ".ir-ee-factory").touch()
        self.log = root / "kirocrew.log"
        self._core(Path(f"{self.home}-core"))
        self.data = self.home / "apps" / APP / "data"
        self.data.mkdir(parents=True)
        self._vendor(self.home / "apps" / APP / "vendor")
        self.ee = self.user / ".issue-radar-ee" / "gw" / "0123456789ab"
        (self.ee / "bin").mkdir(parents=True)
        self.ws = self.user / "ee-ws"
        (self.ee / "bin" / "shims.json").write_text(json.dumps({"crew_ws": str(self.ws)}))
        (self.home / "planted-ee-home").write_text(str(self.ee))
        self.switches(stopped=True)
        (self.data / "config-state.json").write_text(json.dumps(
            {"crews": {"stand-calc": {"Bode": BODE, "Jrr": JRR}}}))
        (self.data / "roles.json").write_text(json.dumps(
            {"version": 1, "forges": {"stand": {"kind": "gitlab", "host": "gitlab.stand.example"}},
             "bindings": {"stand-calc": {"forge": "stand", "project": "ee-probe/calc"}}}))
        crews = self.data / "repos" / "ee-probe" / "calc" / "crews"
        crews.mkdir(parents=True)
        (crews / f"{BODE}.unit-order").write_text("u1\n")
        (crews / f"{GONE}.unit-order").write_text("u9\n")
        (self.data / "repos" / "ee-probe" / "calc" / "crew-forge-closed.json").write_text("{}")
        (self.data / "gateway-switches.json").write_text(json.dumps(self._sw))
        _unit(self.home, "u1", f"crew-{BODE}")
        _unit(self.home, "u2", f"crew-{JRR}")
        _unit(self.home, "u9", f"crew-{GONE}")          # an id of no crew of this home
        _unit(self.home, "u3", "dashboard_a1")         # a chat's unit, not a crew's
        (self.home / "sessions").mkdir()
        (self.home / "sessions" / "chat.jsonl").write_text('{"role": "user", "content": "hello"}\n')
        (self.home / "mcp.json").write_text(json.dumps({"mcpServers": {"docs-search": {"command": "docs"}}}))
        vault = self.home / ".vault"
        vault.mkdir(mode=0o700)
        (vault / "secrets.enc").write_text(f"encrypted {SECRET}\n")
        (vault / ".vault_key").write_text("key bytes\n")
        (vault / "names.json").write_text(json.dumps(["docs-search-key", "merger-secret"]))
        (self.home / "template-mcp-additions").mkdir()
        (self.home / "template-mcp-additions" / "docs-search.json").write_text(json.dumps({"env": {"KEY": SECRET}}))
        self._work(root)

    def _core(self, core: Path) -> None:
        venv.EnvBuilder(with_pip=False, symlinks=True).create(core)
        site = next(core.glob("lib/python*/site-packages"))
        (site / "kiro_crew" / "secrets").mkdir(parents=True)
        (site / "kiro_crew" / "__init__.py").write_text("")
        (site / "kiro_crew" / "secrets" / "__init__.py").write_text("")
        (site / "kiro_crew" / "secrets" / "vault.py").write_text(VAULT)
        dist = site / f"kirocrew-{_bundle_core()}.dist-info"
        dist.mkdir()
        (dist / "METADATA").write_text(f"Metadata-Version: 2.1\nName: kirocrew\nVersion: {_bundle_core()}\n")
        kc = core / "bin" / "kirocrew"
        kc.write_text(KIROCREW.replace("LOG", str(self.log)))
        kc.chmod(0o755)

    @staticmethod
    def _vendor(vendor: Path) -> None:
        backend = vendor / "kirocrew_ee" / "issue_radar" / "backend"
        backend.mkdir(parents=True)
        for d in (vendor / "kirocrew_ee", vendor / "kirocrew_ee" / "issue_radar", backend):
            (d / "__init__.py").write_text("")
        (backend / "crew_store.py").write_text(CREW_STORE)
        (backend / "ee_creds.py").write_text(EE_CREDS)
        (backend / "store.py").write_text(STORE)

    def _work(self, root: Path) -> None:
        """Jrr on #15: a clone with two commits not pushed, a changed file and a new one."""
        origin = root / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
        seed = root / "seed"
        subprocess.run(["git", "clone", "-q", str(origin), str(seed)], check=True, capture_output=True)
        (seed / "app.py").write_text("print('v1')\n")
        _git(seed, "add", "app.py")
        _git(seed, "commit", "-q", "-m", "v1")
        _git(seed, "push", "-q", "origin", "HEAD:main")
        self.wt = self.ws / JRR / "calc-15"
        self.wt.parent.mkdir(parents=True)
        subprocess.run(["git", "clone", "-q", str(origin), str(self.wt)], check=True, capture_output=True)
        _git(self.wt, "checkout", "-q", "-b", "crew/jrr/issue-15")
        for i in (2, 3):
            (self.wt / "app.py").write_text(f"print('v{i}')\n")
            _git(self.wt, "commit", "-q", "-am", f"v{i}")
        (self.wt / "app.py").write_text("print('v4, not committed')\n")
        (self.wt / "new.py").write_text("print('new')\n")
        self.index = (self.wt / ".git" / "index").read_bytes()
        # A folder with changes that no open work item names.
        self.stray = self.ws / BODE / "scratch-9"
        subprocess.run(["git", "clone", "-q", str(origin), str(self.stray)], check=True, capture_output=True)
        (self.stray / "app.py").write_text("print('stray')\n")
        self.items({
            f"ee-probe/calc:{JRR}": [{"number": 15, "phase": "implementing", "worktree": str(self.wt),
                                      "branch": "crew/jrr/issue-15"}],
            f"ee-probe/calc:{BODE}": [
                {"number": 12, "phase": "awaiting-merge", "worktree": "", "branch": "crew/bode/issue-12"},
                {"number": 18, "phase": "implementing", "worktree": str(self.ws / BODE / "calc-18"), "branch": ""},
                {"number": 7, "phase": "resolved", "worktree": "", "branch": ""},
            ],
        })

    def items(self, items: dict) -> None:
        (self.home / "planted-items.json").write_text(json.dumps(items))

    def switches(self, **kw) -> None:
        self._sw = {"version": 1, "triager": False, "merger": False, "stopped": False, **kw}
        if kw.get("stopped"):
            self._sw.update(stopped_by="ada via ee-config", stopped_at="2026-11-24T10:00:00Z")
        if getattr(self, "data", None) is not None and self.data.is_dir():
            (self.data / "gateway-switches.json").write_text(json.dumps(self._sw))

    def pack(self, *args: str, out: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
        out = out or self.out()
        e = {"HOME": str(self.user), "PATH": os.environ["PATH"], "TMPDIR": str(self.user), **(env or {})}
        return subprocess.run(["bash", str(INSTALL), "factory", "state", "pack", "--home", str(self.home),
                               "-o", str(out), *args], capture_output=True, text=True, env=e, timeout=300)

    def out(self) -> Path:
        d = self.user / "packs"
        d.mkdir(mode=0o700, exist_ok=True)
        return d / "move.tar"


@pytest.fixture
def fy(tmp_path: Path) -> Home:
    return Home(tmp_path)


def _members(pack: Path) -> dict[str, tarfile.TarInfo]:
    with tarfile.open(pack) as tar:
        return {m.name: m for m in tar.getmembers()}


def _manifest(pack: Path) -> dict:
    with tarfile.open(pack) as tar:
        return json.load(tar.extractfile("MANIFEST.json"))


def _said(r: subprocess.CompletedProcess) -> str:
    return r.stdout + r.stderr


# ------------------------------------------------------------------ refusals


def _nothing_written(fy: Home, out: Path) -> None:
    assert not out.exists()
    assert not (fy.home / "tmp").exists() or not any((fy.home / "tmp").iterdir())
    assert not fy.log.exists()  # no snapshot was made


def test_a_home_without_a_mark_is_refused(fy):
    (fy.home / ".ir-ee-factory").unlink()
    r = fy.pack()
    assert r.returncode == 1 and "neither a factory home" in r.stderr
    _nothing_written(fy, fy.out())


def test_a_home_without_its_core_is_refused(fy):
    os.rename(f"{fy.home}-core", f"{fy.home}-elsewhere")
    r = fy.pack()
    assert r.returncode == 1 and "no core of its own" in r.stderr
    _nothing_written(fy, fy.out())


def test_a_core_of_another_version_is_refused(fy):
    site = next(Path(f"{fy.home}-core").glob("lib/python*/site-packages"))
    (dist,) = site.glob("kirocrew-*.dist-info")
    (dist / "METADATA").write_text("Metadata-Version: 2.1\nName: kirocrew\nVersion: 0.0.1\n")
    r = fy.pack()
    assert r.returncode == 1 and "not the one this installer is built for" in r.stderr
    _nothing_written(fy, fy.out())


def test_a_factory_that_is_not_stopped_is_refused(fy):
    fy.switches(stopped=False)
    r = fy.pack()
    assert r.returncode == 1 and "is not stopped" in r.stderr
    _nothing_written(fy, fy.out())


@pytest.fixture
def running(fy):
    """The gateway of the home answers on its port, as the registry of factories says."""
    class Health(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - the stdlib's name
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Health)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    reg = fy.user / ".issue-radar-ee" / "factories"
    reg.write_text(f"{os.path.realpath(fy.home)} {srv.server_address[1]}\n")
    yield fy
    srv.shutdown()


def test_a_running_gateway_without_quiet_at_is_refused(running):
    fy = running
    r = fy.pack()
    assert r.returncode == 1 and "not quiet" in r.stderr
    # #797: a plan of an older carrier had a plain pause as its line 1; the refusal names the
    # pause that waits until the factory is quiet.
    assert f"or run 'bash install.sh factory pause --home {fy.home}' when no pause is waiting" in r.stderr
    _nothing_written(fy, fy.out())
    # quiet_at of another Stop does not count either.
    (fy.home / "move.state.json").write_text(json.dumps(
        {"stopped": "move", "stopped_at": "2026-11-20T09:00:00Z", "quiet_at": "2026-11-20T09:04:00Z"}))
    assert fy.pack().returncode == 1


def test_a_running_gateway_with_quiet_at_for_this_stop_is_packed(running):
    fy = running
    (fy.home / "move.state.json").write_text(json.dumps(
        {"stopped": "move", "stopped_at": "2026-11-24T10:00:00Z", "mode": "suits", "quiet_at": "2026-11-24T10:04:00Z"}))
    r = fy.pack()
    assert r.returncode == 0, _said(r)


def test_an_existing_file_or_a_folder_others_can_open_is_refused(fy):
    out = fy.out()
    out.write_text("keep me")
    r = fy.pack(out=out)
    assert r.returncode == 1 and "it exists" in r.stderr and out.read_text() == "keep me"
    open_dir = fy.user / "shared"
    open_dir.mkdir(mode=0o755)
    os.chmod(open_dir, 0o755)
    r = fy.pack(out=open_dir / "move.tar")
    assert r.returncode == 1 and "others can open" in r.stderr
    assert not (open_dir / "move.tar").exists() and not fy.log.exists()


def test_a_failed_snapshot_leaves_no_pack(fy):
    Path(f"{fy.log}.fails").touch()
    r = fy.pack()
    assert r.returncode == 1 and "kirocrew snapshot failed" in r.stderr
    assert not fy.out().exists() and not any((fy.home / "tmp").iterdir())


# ------------------------------------------------------------------ the pack


def test_the_pack_is_a_new_private_file_with_every_part_and_its_sha256(fy):
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    out = fy.out()
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    assert stat.S_IMODE(out.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE((fy.home / "tmp").stat().st_mode) == 0o700 and not any((fy.home / "tmp").iterdir())
    m = _manifest(out)
    names = _members(out)
    import hashlib

    with tarfile.open(out) as tar:
        for rel, part in m["parts"].items():
            body = tar.extractfile(rel).read()
            assert hashlib.sha256(body).hexdigest() == part["sha256"] and len(body) == part["size"], rel
    files = {n for n, info in names.items() if info.isfile()} - {"MANIFEST.json"}
    assert files == set(m["parts"])
    assert m["format"] == 1 and m["crew_ids"] == {"stand-calc": {"Bode": BODE, "Jrr": JRR}}
    assert "state pack:" in r.stdout and "(mode 0600)" in r.stdout


def test_the_core_snapshot_was_asked_for_the_memory_of_this_home(fy):
    assert fy.pack().returncode == 0
    (line,) = fy.log.read_text().splitlines()
    home, args = line.split("|", 1)
    assert home == str(fy.home)
    argv = args.split()
    assert argv[0] == "snapshot" and argv[2:] == ["--components", "memory", "--purpose", "backup"]
    assert any(n.startswith("memory/kirocrew-snapshot-") for n in _members(fy.out()))


def test_only_the_units_of_known_crews_are_in_it(fy):
    assert fy.pack().returncode == 0
    names = _members(fy.out())
    units = {n.split("/")[2] for n in names if n.startswith("crew-log/sessions/") and n.count("/") >= 2}
    assert units == {"u1", "u2"}
    assert _manifest(fy.out())["units"] == 2
    assert f"app-data/repos/ee-probe/calc/crews/{BODE}.unit-order" in names
    assert f"app-data/repos/ee-probe/calc/crews/{GONE}.unit-order" not in names
    assert "app-data/repos/ee-probe/calc/crew-forge-closed.json" in names


def test_unpushed_commits_and_changes_give_a_bundle_and_a_patch(fy, tmp_path):
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    m = _manifest(fy.out())
    assert "#15: 2 commits, 2 changed files" in m["worktrees"]
    with tarfile.open(fy.out()) as tar:
        tar.extractall(tmp_path / "x", filter="data") if hasattr(tarfile, "data_filter") else tar.extractall(tmp_path / "x")
    bundle = tmp_path / "x" / "worktrees" / JRR / "issue-15.bundle"
    patch = tmp_path / "x" / "worktrees" / JRR / "issue-15.patch"
    assert "crew/jrr/issue-15" in _git(fy.wt, "bundle", "list-heads", str(bundle))
    text = patch.read_text()
    assert "v4, not committed" in text and "new.py" in text
    # The worktree itself is as it was: its index is not touched.
    assert (fy.wt / ".git" / "index").read_bytes() == fy.index
    assert m["work_items"] == {JRR: [15], BODE: [12, 18]}


def test_items_without_a_worktree_or_with_a_gone_folder_and_a_stray_folder_get_their_lines(fy):
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    m = _manifest(fy.out())
    assert "#12: the ledger names no worktree" in m["worktrees"]
    assert f"#18: the folder {fy.ws / BODE / 'calc-18'} is gone" in m["worktrees"]
    assert f"not carried: {fy.stray} has changes that no open work item names" in m["not_packed"]
    assert "#7" not in json.dumps(m["worktrees"])  # resolved: not open


def test_a_folder_on_another_branch_names_both(fy):
    _git(fy.wt, "stash", "-q", "-u")
    _git(fy.wt, "checkout", "-q", "-b", "other")
    assert fy.pack().returncode == 0
    (line,) = [x for x in _manifest(fy.out())["worktrees"] if x.startswith("#15")]
    assert "on other" in line and "crew/jrr/issue-15" in line


def test_without_secrets_nothing_of_the_vault_is_in_it(fy):
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    names = _members(fy.out())
    assert not [n for n in names if n.startswith((".vault", "template-mcp-additions"))]
    m = _manifest(fy.out())
    assert m["secrets"] == "not included" and "secrets: not included" in r.stdout
    assert any(x.startswith("template-mcp-additions/") for x in m["not_packed"])
    assert "mcp.json" not in names and any(x.startswith("mcp.json: only with --with-secrets") for x in m["not_packed"])


def test_with_secrets_the_two_vault_files_are_in_it_by_name_only(fy):
    r = fy.pack("--with-secrets")
    assert r.returncode == 0, _said(r)
    names = _members(fy.out())
    assert {".vault/secrets.enc", ".vault/.vault_key", "template-mcp-additions/docs-search.json", "mcp.json"} <= set(names)
    assert ".vault/names.json" not in names
    assert _manifest(fy.out())["secrets"] == ["docs-search-key", "merger-secret"]


@pytest.mark.parametrize("flags", [(), ("--with-secrets",)])
def test_no_output_holds_a_secret_value_and_no_chat_is_in_it(fy, flags):
    r = fy.pack(*flags)
    assert r.returncode == 0, _said(r)
    assert SECRET not in _said(r)
    assert not [n for n in _members(fy.out()) if n.startswith("sessions")]
    with tarfile.open(fy.out()) as tar:
        assert SECRET not in tar.extractfile("MANIFEST.json").read().decode()


def test_a_sandbox_home_is_packed_with_the_core_it_runs_on(fy):
    (fy.home / ".ir-ee-factory").unlink()
    (fy.home / ".ir-ee-sandbox").touch()
    core = Path(f"{fy.home}-core")
    r = fy.pack(env={"KIROCREW_CORE": str(core)})
    assert r.returncode == 0, _said(r)
    assert fy.log.read_text().startswith(f"{fy.home}|snapshot ")


def test_a_sandbox_home_not_converted_is_packed_with_the_core_beside_it(fy):
    """Review of !396 at 3874fee3: with no KIROCREW_CORE set, a sandbox home not converted yet is
    packed on <home>-core, not on whatever core the caller's PATH or ~/.local/bin names."""
    (fy.home / ".ir-ee-factory").unlink()
    (fy.home / ".ir-ee-sandbox").touch()
    r = fy.pack(env={"KIROCREW_CORE": "", "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, _said(r)
    assert fy.log.read_text().startswith(f"{fy.home}|snapshot ")


def test_usage_names_the_command(tmp_path):
    r = subprocess.run(["bash", str(INSTALL), "factory", "state", "unpack"], capture_output=True, text=True,
                       env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]})
    assert r.returncode == 2 and "factory state pack --home DIR -o FILE [--with-secrets]" in r.stdout


# ------------------------------------------------------------------ review of !375


def _extract(fy: Home, into: Path) -> Path:
    with tarfile.open(fy.out()) as tar:
        tar.extractall(into, filter="data") if hasattr(tarfile, "data_filter") else tar.extractall(into)
    return into


def test_a_patch_keeps_its_bytes_and_applies_to_a_clean_copy(fy, tmp_path):
    """CR line ends and bytes that are not UTF-8 come back as they were."""
    body = b"line one\r\nline two \xff\xfe\r\n"
    (fy.wt / "crlf.txt").write_bytes(body)
    assert fy.pack().returncode == 0
    patch = _extract(fy, tmp_path / "x") / "worktrees" / JRR / "issue-15.patch"
    clean = tmp_path / "clean"
    subprocess.run(["git", "clone", "-q", str(fy.wt), str(clean)], check=True, capture_output=True)
    _git(clean, "checkout", "-q", "crew/jrr/issue-15")
    subprocess.run(["git", "-C", str(clean), "apply", str(patch)], check=True, capture_output=True)
    assert (clean / "crlf.txt").read_bytes() == body
    assert (clean / "app.py").read_text() == "print('v4, not committed')\n"


def test_a_worktree_git_cannot_read_refuses_the_pack_and_names_it(fy):
    (fy.wt / ".git" / "HEAD").write_text("not a ref\n")
    r = fy.pack()
    assert r.returncode == 1 and f"cannot read the worktree {fy.wt}" in r.stderr
    assert not fy.out().exists() and not any((fy.home / "tmp").iterdir())


def test_the_same_issue_number_of_two_crews_keeps_both_parts(fy, tmp_path):
    other = fy.ws / BODE / "calc-15"
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(other)], check=True, capture_output=True)
    (other / "app.py").write_text("print('bode on its own 15')\n")
    items = json.loads((fy.home / "planted-items.json").read_text())
    items[f"ee-probe/calc:{BODE}"].append({"number": 15, "phase": "implementing", "worktree": str(other),
                                           "branch": "main"})
    fy.items(items)
    assert fy.pack().returncode == 0
    x = _extract(fy, tmp_path / "x")
    assert "bode on its own 15" in (x / "worktrees" / BODE / "issue-15.patch").read_text()
    assert "v4, not committed" in (x / "worktrees" / JRR / "issue-15.patch").read_text()


def test_a_crew_records_own_workspace_is_looked_at(fy, tmp_path):
    own = tmp_path / "bode-own-ws"
    stray = own / "left-over"
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(stray)], check=True, capture_output=True)
    (stray / "app.py").write_text("print('left over')\n")
    crews = fy.data / "repos" / "ee-probe" / "calc" / "crews"
    (crews / f"{BODE}.json").write_text(json.dumps({"id": BODE, "workspace": str(own), "worktree_root": ""}))
    assert fy.pack().returncode == 0
    assert f"not carried: {stray} has changes that no open work item names" in _manifest(fy.out())["not_packed"]


def test_a_factory_that_runs_is_told_to_pause_first(fy):
    """The pause of step 4 (#313) is the command that makes a factory stopped and quiet."""
    fy.switches(stopped=False)
    r = fy.pack()
    assert r.returncode == 1 and f"bash install.sh factory pause --home {os.path.realpath(fy.home)}" in r.stderr


def test_crews_of_a_removed_binding_are_left_out_and_named(fy):
    """Review of !375: a binding removed from roles.json keeps its ids in config-state.json."""
    (fy.data / "config-state.json").write_text(json.dumps(
        {"crews": {"stand-calc": {"Bode": BODE, "Jrr": JRR}, "removed-shop": {"Old": GONE}}}))
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    m = _manifest(fy.out())
    assert m["crew_ids"] == {"stand-calc": {"Bode": BODE, "Jrr": JRR}}
    assert "not carried: binding removed-shop is not connected on this gateway any more; its crews stay" in m["not_packed"]
    assert not [n for n in _members(fy.out()) if n.startswith("crew-log/sessions/u9")]


def test_a_running_sandbox_without_quiet_at_is_refused(running):
    """Review of !375: the sandbox's port is read from sandbox.port."""
    fy = running
    port = (fy.user / ".issue-radar-ee" / "factories").read_text().split()[1]
    (fy.user / ".issue-radar-ee" / "factories").unlink()
    (fy.home / ".ir-ee-factory").unlink()
    (fy.home / ".ir-ee-sandbox").touch()
    (fy.home / "sandbox.port").write_text(port + "\n")
    r = fy.pack(env={"KIROCREW_CORE": f"{fy.home}-core"})
    assert r.returncode == 1 and "not quiet" in r.stderr
    _nothing_written(fy, fy.out())


def test_a_ledger_that_cannot_be_folded_refuses_the_pack(fy):
    """Review of !375: an empty record would leave the crew's unpushed work behind."""
    (fy.home / "planted-unfoldable").write_text(JRR)
    r = fy.pack()
    assert r.returncode == 1 and f"the ledger of crew Jrr ({JRR}) cannot be read" in r.stderr
    _nothing_written(fy, fy.out())


def test_no_command_the_worktree_names_runs(fy, tmp_path):
    """Review of !375: a crew can write its worktree's git config and attributes; the pack
    runs outside its sandbox, so a planted fsmonitor, hook, clean filter or diff driver
    never runs, and the patch still holds the file's own bytes."""
    ran = tmp_path / "ran"
    cmd = f"sh -c 'echo ran >>{ran}'"
    for k, v in (("core.fsmonitor", cmd), ("filter.evil.clean", cmd), ("filter.evil.process", cmd),
                 ("diff.evil.command", cmd), ("diff.evil.textconv", cmd), ("core.hooksPath", str(tmp_path))):
        _git(fy.wt, "config", k, v)
    (tmp_path / "post-checkout").write_text(f"#!/bin/sh\n{cmd}\n")
    (tmp_path / "post-checkout").chmod(0o755)
    (fy.wt / ".gitattributes").write_text("* filter=evil diff=evil\n")
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    assert not ran.exists()
    x = _extract(fy, tmp_path / "x")
    assert "v4, not committed" in (x / "worktrees" / JRR / "issue-15.patch").read_text()


def test_a_folder_that_is_a_link_out_of_the_worktree_refuses_the_pack(fy):
    """Review of !375: a crew turns a tracked folder into a link to the vault; the pack must
    not copy the vault's files into the crew's patch."""
    (fy.wt / "conf").mkdir()
    (fy.wt / "conf" / "secrets.enc").write_text("tracked\n")
    _git(fy.wt, "add", "conf")
    _git(fy.wt, "commit", "-q", "-m", "conf")
    import shutil as _sh

    _sh.rmtree(fy.wt / "conf")
    (fy.wt / "conf").symlink_to(fy.home / ".vault")
    r = fy.pack()
    assert r.returncode == 1 and f"has a folder that is a link ({fy.wt / 'conf'})" in r.stderr
    _nothing_written(fy, fy.out())
    assert SECRET not in _said(r)


def test_an_untracked_repository_in_a_worktree_refuses_the_pack(fy, tmp_path):
    """Review of !375: a nested repository is a folder, not a deleted file; it must not vanish."""
    inner = fy.wt / "vendor-lib"
    subprocess.run(["git", "init", "-q", str(inner)], check=True)
    (inner / "work.py").write_text("print('only here')\n")
    r = fy.pack()
    assert r.returncode == 1 and f"holds a repository of its own at {inner}" in r.stderr
    _nothing_written(fy, fy.out())


def test_a_worktree_outside_the_crews_folders_is_not_read(fy, tmp_path):
    """Review of !375: a ledger's worktree path is the crew's own words."""
    elsewhere = tmp_path / "someone-elses-code"
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(elsewhere)], check=True, capture_output=True)
    (elsewhere / "app.py").write_text("print('not the crew s')\n")
    items = json.loads((fy.home / "planted-items.json").read_text())
    items[f"ee-probe/calc:{BODE}"].append({"number": 21, "phase": "implementing", "worktree": str(elsewhere),
                                           "branch": "main"})
    fy.items(items)
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    m = _manifest(fy.out())
    assert f"#21: the folder {elsewhere} is outside the folders of crew Bode; not read, not carried" in m["worktrees"]
    assert not [n for n in _members(fy.out()) if n.endswith("issue-21.patch")]


def test_control_characters_never_reach_the_output(fy):
    """Review of !375: a branch name a crew chose cannot write lines or escapes of its own."""
    items = json.loads((fy.home / "planted-items.json").read_text())
    items[f"ee-probe/calc:{JRR}"][0]["branch"] = "x\x1b[2J\nsecrets: not included"
    fy.items(items)
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    assert "\x1b" not in r.stdout
    assert [ln for ln in r.stdout.splitlines() if ln.startswith("secrets: ")] == ["secrets: not included"]



def test_a_quoted_file_name_never_makes_git_read_another_file(fy, tmp_path):
    """Review of !375: git decodes a C-quoted path given to it; the pack gives it none."""
    name = '"' + str(fy.home / ".vault" / ".vault_key").replace("/", "\\057") + '"'
    (fy.wt / name).write_text("the crew's own file\n")
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    patch = (_extract(fy, tmp_path / "x") / "worktrees" / JRR / "issue-15.patch").read_bytes()
    assert b"key bytes" not in patch and b"the crew's own file" in patch


def test_a_submodule_at_another_commit_refuses_the_pack(fy, tmp_path):
    """Review of !375: a patch cannot carry a submodule; its work must not vanish."""
    lib = tmp_path / "lib.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(lib)], check=True)
    seed = tmp_path / "lib-seed"
    subprocess.run(["git", "clone", "-q", str(lib), str(seed)], check=True, capture_output=True)
    (seed / "a.txt").write_text("1\n")
    _git(seed, "add", "a.txt")
    _git(seed, "commit", "-q", "-m", "1")
    _git(seed, "push", "-q", "origin", "HEAD:main")
    _git(fy.wt, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(lib), "lib")
    _git(fy.wt, "commit", "-q", "-m", "lib")
    (fy.wt / "lib" / "a.txt").write_text("2, only here\n")
    _git(fy.wt / "lib", "commit", "-q", "-am", "2")
    r = fy.pack()
    assert r.returncode == 1 and f"the submodule {fy.wt / 'lib'}" in r.stderr
    _nothing_written(fy, fy.out())


def test_a_plain_key_in_mcp_json_stays_out_without_secrets(fy):
    """Review of !375: mcp.json can hold a key typed in plain."""
    (fy.home / "mcp.json").write_text(json.dumps({"mcpServers": {"docs": {"command": "docs", "env": {"KEY": SECRET}}}}))
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    with tarfile.open(fy.out()) as tar:
        for m in tar.getmembers():
            if m.isfile():
                assert SECRET.encode() not in tar.extractfile(m).read(), m.name


def test_each_ledger_is_read_from_its_providers_store_root(fy):
    """Review of !375: a GitLab or Azure binding keeps its ledgers under its provider's root."""
    assert fy.pack().returncode == 0
    roots = set((fy.home / "planted-roots.log").read_text().splitlines())
    assert roots == {f"{BODE} /store/gitlab/gitlab.stand.example", f"{JRR} /store/gitlab/gitlab.stand.example"}


def test_a_large_file_is_packed_in_pieces(fy, tmp_path):
    """Review of !375: a file larger than the pack's buffer is hashed, written and diffed
    in pieces, and arrives whole."""
    big = fy.wt / "big.bin"
    body = os.urandom(1 << 20) * 3 + b"end"
    big.write_bytes(body)
    assert fy.pack().returncode == 0
    patch = _extract(fy, tmp_path / "x") / "worktrees" / JRR / "issue-15.patch"
    clean = tmp_path / "clean"
    subprocess.run(["git", "clone", "-q", str(fy.wt), str(clean)], check=True, capture_output=True)
    _git(clean, "checkout", "-q", "crew/jrr/issue-15")
    subprocess.run(["git", "-C", str(clean), "apply", str(patch)], check=True, capture_output=True)
    assert (clean / "big.bin").read_bytes() == body



def test_a_file_above_the_limit_is_left_out_with_its_line(fy, tmp_path):
    """The owner on #314: a worktree file above 100 MB is not packed; the pack goes on and names
    it, with the crew, the issue, the path, the size and what to do. A sparse file is read by
    its logical size, so this test writes no 100 MB."""
    big = fy.wt / "huge.iso"
    with open(big, "wb") as fh:
        fh.truncate(100 * 1024 * 1024 + 1)
    r = fy.pack()
    assert r.returncode == 0, _said(r)
    m = _manifest(fy.out())
    (line,) = [x for x in m["not_packed"] if "huge.iso" in x]
    assert line.startswith(f"not carried: crew Jrr, #15, {big}, {100 * 1024 * 1024 + 1} bytes: above the 100 MB limit")
    assert "stays in the old home's worktree" in line and "huge.iso" in r.stdout
    patch = (_extract(fy, tmp_path / "x") / "worktrees" / JRR / "issue-15.patch").read_text()
    assert "huge.iso" not in patch and "v4, not committed" in patch


def test_a_tracked_file_deleted_in_the_worktree_is_deleted_by_the_patch(fy, tmp_path):
    (fy.wt / "gone.txt").write_text("tracked\n")
    _git(fy.wt, "add", "gone.txt")
    _git(fy.wt, "commit", "-q", "-m", "gone")
    (fy.wt / "gone.txt").unlink()
    assert fy.pack().returncode == 0
    patch = _extract(fy, tmp_path / "x") / "worktrees" / JRR / "issue-15.patch"
    clean = tmp_path / "clean"
    subprocess.run(["git", "clone", "-q", str(fy.wt), str(clean)], check=True, capture_output=True)
    _git(clean, "checkout", "-q", "crew/jrr/issue-15")
    subprocess.run(["git", "-C", str(clean), "apply", str(patch)], check=True, capture_output=True)
    assert not (clean / "gone.txt").exists()


def test_a_gitlab_bindings_open_work_is_carried(fy, tmp_path):
    """The owner on #314: her bindings are on GitLab; their open work must be in the pack."""
    assert fy.pack().returncode == 0
    m = _manifest(fy.out())
    assert m["work_items"][JRR] == [15]
    assert (_extract(fy, tmp_path / "x") / "worktrees" / JRR / "issue-15.bundle").is_file()
    roles = json.loads((fy.data / "roles.json").read_text())
    assert roles["forges"]["stand"]["kind"] == "gitlab"
