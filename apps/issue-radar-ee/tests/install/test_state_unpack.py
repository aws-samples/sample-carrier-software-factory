"""#315: `install.sh factory state unpack` and the state report, step 6 of
docs/designs/move-carries-state.md (sections 3 and 6).

The old home is the fake factory home of test_state_pack (its fake core, its fake radar), packed
with `state pack --with-secrets`. The new home is a second one of the same kind whose crews have
the pack's ids (as `config --as moved --state` makes them) and no ledger yet. Its core's
`kirocrew restore` is a fake that records how it was called and can plant a named store.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import stat
import subprocess
import tarfile
from pathlib import Path

import pytest

from test_state_pack import BODE, INSTALL, JRR, SECRET, Home, _manifest

RESTORE = r'''
if [ "$1" = restore ]; then
  echo "$KIROCREW_PORT" >"$HOME/restore-port"
  # The pack's snapshot is refused; this home's own (memory-before) only with restore-fails-twice.
  case "$2" in
    # Putting this home's own memory back: the pack's restore failed before it wrote anything.
    *memory-before*) [ -f "LOG.restore-fails-twice" ] && { echo "restore refused" >&2; exit 5; }; exit 0 ;;
    *) [ -f "LOG.restore-fails" ] && { echo "restore refused" >&2; exit 5; } ;;
  esac
  mkdir -p "$KIROCREW_HOME/memory_stores"
  if [ -f "LOG.plant-store" ]; then
    mkdir -p "$KIROCREW_HOME/memory_stores/member-kiro-9f2c"
    echo '{"memory": {"bound": "member-kiro-9f2c"}}' >"$KIROCREW_HOME/config.json"
  fi
  echo restored >"$KIROCREW_HOME/memory.db"
fi
'''


class NewHome(Home):
    """The gateway the factory moves to: the pack's crews, no ledger, no worktree, no vault."""

    def __init__(self, root: Path) -> None:
        root.mkdir()
        super().__init__(root)
        kc = Path(f"{self.home}-core") / "bin" / "kirocrew"
        kc.write_text(kc.read_text() + RESTORE.replace("LOG", str(self.log)))
        for d in ("crew-log", ".vault", "template-mcp-additions"):
            shutil.rmtree(self.home / d, ignore_errors=True)
        for f in ("mcp.json", "planted-items.json"):
            (self.home / f).unlink(missing_ok=True)
        shutil.rmtree(self.data / "repos", ignore_errors=True)
        shutil.rmtree(self.ws, ignore_errors=True)
        (self.home / "config.json").write_text('{"agent": {"name": "factory"}}\n')
        # Its line in the registry, as `install.sh factory` writes it: a port nothing listens on.
        import socket
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        (self.user / ".issue-radar-ee" / "factories").write_text(f"{self.home} {self.port}\n")
        self.config = (self.home / "config.json").read_bytes()

    def unpack(self, pack: Path, env: dict | None = None) -> subprocess.CompletedProcess:
        e = {"HOME": str(self.user), "PATH": os.environ["PATH"], "TMPDIR": str(self.user), **(env or {})}
        return subprocess.run(["bash", str(INSTALL), "factory", "state", "unpack", "--home", str(self.home),
                               "--from", str(pack)], capture_output=True, text=True, env=e, timeout=300)

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def tree(self) -> dict[str, bytes]:
        """Every file of the home and the crews' workspace, by path, with its bytes."""
        out = {}
        for top in (self.home, self.ws):
            for f in sorted(top.rglob("*")) if top.exists() else []:
                if f.is_file() and "tmp" not in f.relative_to(top).parts:
                    out[str(f)] = f.read_bytes()
        return out


def _old(tmp_path: Path) -> Home:
    """The old home, stopped and quiet by its pause, which cut Jrr's turn on #15 (`ended`)."""
    (tmp_path / "old").mkdir()
    old = Home(tmp_path / "old")
    (old.home / "move.state.json").write_text(json.dumps(
        {"version": 1, "stopped": "move", "stopped_by": "ada via ee-config", "stopped_at": "2026-11-24T10:00:00Z",
         "quiet_at": "2026-11-24T10:05:00Z", "mode": "now",
         "ended": [{"crew_id": JRR, "name": "Jrr", "number": 15}]}))
    return old


@pytest.fixture
def move(tmp_path: Path):
    old = _old(tmp_path)
    r = old.pack("--with-secrets")
    assert r.returncode == 0, r.stdout + r.stderr
    new = NewHome(tmp_path / "new")
    pack = new.user / "move.tar"
    shutil.move(str(old.out()), pack)
    pack.chmod(0o600)
    return old, new, pack


def _said(r: subprocess.CompletedProcess) -> str:
    return r.stdout + r.stderr


def _report(new: NewHome) -> dict:
    return json.loads((new.home / "state-report.json").read_text())


def _words(new: NewHome) -> dict[str, str]:
    return {line["part"]: line["word"] for line in _report(new)["lines"]}


# ------------------------------------------------------------------ the move that works


def test_the_unpack_lays_the_ledgers_the_work_the_vault_and_the_memory_into_the_new_home(move):
    old, new, pack = move
    r = new.unpack(pack)
    assert r.returncode == 0, _said(r)
    # The ledgers of the pack's crews, and none of a slot that is no crew of this gateway.
    units = {p.name for p in (new.home / "crew-log" / "sessions").iterdir()}
    assert units == {"u1", "u2"}
    # Jrr's work not pushed, in its workspace's moved-in/ folder (section 4).
    moved = new.ws / JRR / "moved-in"
    assert sorted(p.name for p in moved.iterdir()) == ["issue-15.bundle", "issue-15.patch"]
    # The vault's two files, 0600 in a 0700 folder.
    vault = new.home / ".vault"
    assert stat.S_IMODE(vault.stat().st_mode) == 0o700
    for f in ("secrets.enc", ".vault_key"):
        assert stat.S_IMODE((vault / f).stat().st_mode) == 0o600
    # The memory: the core's restore, replace, memory only, never --force.
    restores = [c for c in new.calls() if c.split("|", 1)[1].startswith("restore ")]
    assert len(restores) == 1
    home_, args = restores[0].split("|", 1)
    assert home_ == str(new.home) and args.endswith("--mode replace --components memory")
    # The core asks this home's port whether a gateway runs, not 5476 (the owner's probe, P1).
    assert (new.user / "restore-port").read_text().strip() == str(new.port)
    assert not any("--force" in c for c in new.calls())
    words = _words(new)
    assert words["crew ids"] == words["ledgers"] == words["memory"] == words["secrets"] == "carried"
    assert words["work not pushed #15"] == "carried" and words["Jrr on #15"] == "ended"
    assert "deleted " + str(pack) in r.stdout and not pack.exists()


def test_the_report_is_printed_again_and_holds_no_secret_value(move):
    old, new, pack = move
    r = new.unpack(pack)
    assert r.returncode == 0, _said(r)
    again = subprocess.run(["bash", str(INSTALL), "factory", "state", "report", "--home", str(new.home)],
                           capture_output=True, text=True, env={"HOME": str(new.user), "PATH": os.environ["PATH"]})
    assert again.returncode == 0 and "State of" in again.stdout and "ended" in again.stdout, _said(again)
    for text in (_said(r), _said(again), (new.home / "state-report.json").read_text()):
        assert SECRET not in text


def test_an_existing_vault_is_set_aside_and_named_in_the_report(move):
    old, new, pack = move
    (new.home / ".vault").mkdir(mode=0o700)
    (new.home / ".vault" / "secrets.enc").write_text("the new home's own\n")
    r = new.unpack(pack)
    assert r.returncode == 0, _said(r)
    (aside,) = new.home.glob(".vault.before-move-*")
    assert (aside / "secrets.enc").read_text() == "the new home's own\n"
    secrets = next(line for line in _report(new)["lines"] if line["part"] == "secrets")
    assert aside.name in secrets["detail"]


def test_a_named_store_of_the_snapshot_is_not_bound_and_config_json_stays(move):
    old, new, pack = move
    Path(f"{new.log}.plant-store").touch()
    r = new.unpack(pack)
    assert r.returncode == 0, _said(r)
    assert (new.home / "memory_stores" / "member-kiro-9f2c").is_dir()
    assert (new.home / "config.json").read_bytes() == new.config
    assert _words(new)["named store member-kiro-9f2c"] == "not carried"


def test_planted_mcp_servers_get_the_four_words(tmp_path):
    """Section 6: a command not on this machine and a folder of the old home are `not carried`, a
    secret the vault lacks is `needs you`, the rest `carried`."""
    old = _old(tmp_path)
    tools = tmp_path / "tools"   # on both machines, outside either home and its user's folder
    tools.mkdir()
    (tools / "here-tool").write_text("#!/bin/sh\n")
    (tools / "here-tool").chmod(0o755)
    (old.home / "mcp.json").write_text(json.dumps({"mcpServers": {
        "docs": {"command": str(tools / "here-tool"), "env": {"KEY": "secret://docs-search-key"}},
        "local-db": {"command": "/opt/tools/local-db"},
        "notes": {"command": str(tools / "here-tool"), "args": [str(old.home / "notes")]},
        "wiki": {"url": "https://wiki.example/mcp", "headers": {"Authorization": "secret://wiki-key"}},
    }}))
    assert old.pack("--with-secrets").returncode == 0
    new = NewHome(tmp_path / "new")
    pack = new.user / "move.tar"
    shutil.move(str(old.out()), pack)
    pack.chmod(0o600)
    r = new.unpack(pack)
    assert r.returncode == 0, _said(r)
    words = _words(new)
    assert words["MCP server docs"] == "carried"
    assert words["MCP server local-db"] == "not carried"
    assert words["MCP server notes"] == "not carried"
    assert words["MCP server wiki"] == "needs you"


# ------------------------------------------------------------------ refusals and a failure


def _refused(new: NewHome, pack: Path, r: subprocess.CompletedProcess, before: dict, said: str) -> None:
    assert r.returncode == 1 and said in r.stderr, _said(r)
    assert new.tree() == before, "the refusal changed the home"
    assert not pack.exists() and "deleted" in r.stdout


def test_a_home_without_a_mark_is_refused_and_the_pack_deleted(move):
    old, new, pack = move
    (new.home / ".ir-ee-factory").unlink()
    before = new.tree()
    _refused(new, pack, new.unpack(pack), before, "not a factory home")


def test_a_pack_others_can_read_is_refused_and_deleted(move):
    old, new, pack = move
    pack.chmod(0o644)
    before = new.tree()
    _refused(new, pack, new.unpack(pack), before, "is not private")


def test_a_running_gateway_is_refused_and_the_pack_deleted(move):
    old, new, pack = move
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    try:
        registry = new.user / ".issue-radar-ee" / "factories"
        registry.write_text(f"{new.home} {s.getsockname()[1]}\n")  # the gateway's port answers
        before = new.tree()
        _refused(new, pack, new.unpack(pack), before, "runs; stop its process first")
    finally:
        s.close()


def test_a_ledger_is_never_laid_over_a_ledger(move):
    old, new, pack = move
    d = new.home / "crew-log" / "sessions" / "u7"
    d.mkdir(parents=True)
    (d / "log-000001.jsonl").write_text(json.dumps({"type": "header", "slot": f"crew-{BODE}"}) + "\n")
    before = new.tree()
    _refused(new, pack, new.unpack(pack), before, "a ledger is never laid over a ledger")


def test_a_part_that_does_not_match_its_sha256_is_refused(move):
    old, new, pack = move
    with tarfile.open(pack) as tar:
        members = [(m, tar.extractfile(m).read() if m.isfile() else None) for m in tar.getmembers()]
    pack.unlink()
    with tarfile.open(pack, "w") as tar:
        for m, body in members:
            if m.name == "lessons.jsonl" or m.name.endswith("issue-15.patch"):
                body = body + b"changed\n"
                m.size = len(body)
            tar.addfile(m, io.BytesIO(body) if body is not None else None)
    pack.chmod(0o600)
    before = new.tree()
    _refused(new, pack, new.unpack(pack), before, "does not match its sha256")


def test_a_pack_with_a_link_is_refused(move):
    old, new, pack = move
    with tarfile.open(pack, "a") as tar:
        link = tarfile.TarInfo("crew-log/sessions/u1/evil")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        tar.addfile(link)
    before = new.tree()
    _refused(new, pack, new.unpack(pack), before, "a link or leaves it")


def test_a_restore_that_fails_leaves_the_home_as_it_was_and_names_the_part(move):
    old, new, pack = move
    (new.home / ".vault").mkdir(mode=0o700)
    (new.home / ".vault" / "secrets.enc").write_text("the new home's own\n")
    Path(f"{new.log}.restore-fails").touch()
    before = new.tree()
    r = new.unpack(pack)
    assert r.returncode == 1 and "failed at memory" in r.stderr and "as it was before" in r.stderr, _said(r)
    assert new.tree() == before
    assert not list(new.home.glob(".vault.before-move-*")) and not pack.exists()


def test_a_put_back_that_fails_says_the_home_is_not_as_it_was_and_keeps_the_snapshot(move):
    """Review of 1dad3a72: when the restore of this home's own snapshot fails too, the unpack does
    not say the home is as it was; it names the memory, keeps the snapshot, and still undoes the
    rest (the vault set aside comes back)."""
    old, new, pack = move
    (new.home / ".vault").mkdir(mode=0o700)
    (new.home / ".vault" / "secrets.enc").write_text("the new home's own\n")
    Path(f"{new.log}.restore-fails").touch()
    Path(f"{new.log}.restore-fails-twice").touch()
    r = new.unpack(pack)
    assert r.returncode == 1 and "failed at memory" in r.stderr and "NOT as it was" in r.stderr, _said(r)
    assert "as it was before" not in r.stderr and "the memory could not be put back" in r.stderr
    (kept,) = new.home.glob("memory-before-move-*.tar.gz")
    assert str(kept) in r.stderr and stat.S_IMODE(kept.stat().st_mode) == 0o600
    assert (new.home / ".vault" / "secrets.enc").read_text() == "the new home's own\n"
    assert not list(new.home.glob(".vault.before-move-*")) and not pack.exists()
    assert not (new.home / "state-report.json").exists()


def test_a_file_that_is_not_a_pack_is_refused_and_left_as_it_is(move):
    """Review of 1dad3a72: the settings bundle of `config`, named by mistake, is not deleted."""
    old, new, pack = move
    other = new.user / "settings-bundle.tar"
    with tarfile.open(other, "w") as tar:
        body = b'{"format": "settings"}'
        info = tarfile.TarInfo("bundle.json")
        info.size = len(body)
        tar.addfile(info, io.BytesIO(body))
    other.chmod(0o600)
    before = new.tree()
    r = new.unpack(other)
    assert r.returncode == 1 and "is not a state pack" in r.stderr and "left as it is" in r.stderr, _said(r)
    assert other.exists() and new.tree() == before


def test_a_failure_that_is_not_a_failed_names_its_part(move):
    """Review of 1dad3a72: a vault with no key in the pack fails in part `secrets`, not `unpack`."""
    old, new, pack = move
    with tarfile.open(pack) as tar:
        members = [(m, tar.extractfile(m).read() if m.isfile() else None) for m in tar.getmembers()]
    pack.unlink()
    manifest = json.loads(next(b for m, b in members if m.name == "MANIFEST.json"))
    manifest["parts"].pop(".vault/.vault_key")
    with tarfile.open(pack, "w") as tar:
        for m, body in members:
            if m.name == ".vault/.vault_key":
                continue
            if m.name == "MANIFEST.json":
                body = json.dumps(manifest).encode()
                m.size = len(body)
            tar.addfile(m, io.BytesIO(body) if body is not None else None)
    pack.chmod(0o600)
    r = new.unpack(pack)
    assert r.returncode == 1 and "failed at secrets" in r.stderr and "as it was before" in r.stderr, _said(r)


def test_an_ended_entry_that_is_not_an_object_is_passed_over(move):
    """Review of 1dad3a72: MANIFEST.json has no sha256; an odd `ended` entry is skipped."""
    old, new, pack = move
    with tarfile.open(pack) as tar:
        members = [(m, tar.extractfile(m).read() if m.isfile() else None) for m in tar.getmembers()]
    pack.unlink()
    with tarfile.open(pack, "w") as tar:
        for m, body in members:
            if m.name == "MANIFEST.json":
                doc = json.loads(body)
                doc["ended"] = ["x", *doc.get("ended", [])]
                body = json.dumps(doc).encode()
                m.size = len(body)
            tar.addfile(m, io.BytesIO(body) if body is not None else None)
    pack.chmod(0o600)
    r = new.unpack(pack)
    assert r.returncode == 0, _said(r)
    assert _words(new)["Jrr on #15"] == "ended"


def test_a_worktree_left_behind_is_named_whatever_words_its_path_holds(move):
    """Review of 0527e7cc: only the pack's carried-summary form counts as carried; a note of a
    worktree left behind is `not carried` even when its path says "commit" or "changed file"."""
    old, new, pack = move
    note = "#21: no worktree at /srv/ws/commit-changed file/nothing to carry/homer-21; its work stays in the old home"
    with tarfile.open(pack) as tar:
        members = [(m, tar.extractfile(m).read() if m.isfile() else None) for m in tar.getmembers()]
    pack.unlink()
    with tarfile.open(pack, "w") as tar:
        for m, body in members:
            if m.name == "MANIFEST.json":
                doc = json.loads(body)
                doc["worktrees"] = [*doc.get("worktrees", []), note]
                body = json.dumps(doc).encode()
                m.size = len(body)
            tar.addfile(m, io.BytesIO(body) if body is not None else None)
    pack.chmod(0o600)
    r = new.unpack(pack)
    assert r.returncode == 0, _said(r)
    left = [x for x in _report(new)["lines"] if x["part"] == "work not pushed" and x["word"] == "not carried"]
    assert note in [x["detail"] for x in left]


def test_a_shell_refusal_deletes_the_report_of_an_earlier_unpack_and_says_so(move):
    """Review of a2d8256c: a check of the shell that refuses (here the gateway's port answers)
    leaves no earlier report for `state report` to show, and says it was deleted."""
    old, new, pack = move
    (new.home / "state-report.json").write_text('{"version": 1, "lines": [], "end": "every part is in place"}\n')
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    try:
        (new.user / ".issue-radar-ee" / "factories").write_text(f"{new.home} {s.getsockname()[1]}\n")
        r = new.unpack(pack)
    finally:
        s.close()
    assert r.returncode == 1 and "runs; stop its process first" in r.stderr, _said(r)
    assert "report of an earlier unpack, which is deleted" in r.stderr
    assert not (new.home / "state-report.json").exists() and not pack.exists()
