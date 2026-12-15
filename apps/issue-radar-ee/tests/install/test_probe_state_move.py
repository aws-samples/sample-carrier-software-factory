"""The probe of step 1 of docs/designs/move-carries-state.md (#310), on fake homes.

The live questions are run by the tester on real homes; these tests hold what the probe reads
from a home's files, its output format, and that no secret value reaches its output.
"""
from __future__ import annotations

import json
import os
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
sys.path.insert(0, str(TRIAL))
import probe_state_move as probe  # noqa: E402

SECRET = "glpat-probe-secret-0123456789"


def _home(tmp_path: Path) -> Path:
    h = tmp_path / "ir-ee-factory"
    data = h / probe.APP_DATA
    data.mkdir(parents=True)
    (h / probe.FACTORY_MARK).write_text("")
    (data / "config-state.json").write_text(json.dumps(
        {"version": 1, "crews": {"calc": {"Bode": "c_1a2b3c4d", "Jrr": "c_5e6f7a8b", "odd": "not-an-id"}}}))
    con = sqlite3.connect(h / "memory.db")
    con.execute("create table memory_items (id integer, body text)")
    con.executemany("insert into memory_items values (?, ?)", [(1, SECRET), (2, "x")])
    con.commit()
    con.close()
    (h / "memory_stores" / "member-abc-123").mkdir(parents=True)
    (h / "memory_stores" / "member-abc-123" / "s.db").write_bytes(b"x" * 10)
    (h / "config.json").write_text(json.dumps({"memory_stores": {"bode": {}}, "agents": {"a": {"memory_store": "bode"}}}))
    (h / "lessons.jsonl").write_text('{"rule": 1}\n{"rule": 2}\n')
    (data / "roles.json").write_text(json.dumps({"credentials": {
        "op": {"kind": "vault", "name": "op"}, "ci": {"kind": "file", "path": "/x"},
        "kc": {"kind": "keychain", "name": "kc"}}}))
    (h / "crons.json").write_text(json.dumps({"jobs": [{"id": "j"}]}))
    (h / "skills" / "mine").mkdir(parents=True)
    (h / "skills" / "mine" / "SKILL.md").write_text("x")
    (h / "mcp.json").write_text(json.dumps({"mcpServers": {"docs-search": {"env": {"KEY": SECRET}}}}))
    unit = h / "crew-log" / "sessions" / "u1"
    unit.mkdir(parents=True)
    (unit / "log.jsonl").write_text(json.dumps({"id": "u1", "slot": "crew-c_1a2b3c4d"}) + "\n"
                                    + json.dumps({"type": "radar/recorded", "seq": 1, "time": 2000, "data": {}}) + "\n")
    (h / "crew-log" / "sessions" / "u2").mkdir()
    (h / "crew-log" / "sessions" / "u2" / "log.jsonl").write_text(json.dumps({"id": "u2", "slot": "crew-other"}) + "\n")
    return h


def _probe(h: Path, answers=()) -> probe.Probe:
    it = iter(answers)
    return probe.Probe(h, None, None, lambda _q: next(it, ""), lambda _s: None)


def test_it_reads_the_crews_and_their_units(tmp_path):
    h = _home(tmp_path)
    assert probe.crew_ids(h) == {"c_1a2b3c4d": "Bode", "c_5e6f7a8b": "Jrr"}
    units = probe.slot_units(h, "crew-c_1a2b3c4d")
    assert [u.name for u in units] == ["u1"] and probe.unit_lines(units) == 2
    assert probe.entries_since(units, 1000) == [{"kind": "radar/recorded", "ts_ms": 2000}]


def test_the_questions_answered_from_the_home_s_files(tmp_path):
    p = _probe(_home(tmp_path))
    assert p.p2() == ("the main database: memory.db holds 2 rows, the named stores 0 in 1 folders; config.json "
                      "binds 1 store to a member (bode)")
    assert p.p5() == "in lessons.jsonl only (2 lines); memory.db has no table for them"
    assert p.p10() == "yes: crons.json 1 jobs; skills/ 1 files; mcp.json 1 servers"
    assert p.p16() == "yes: 1 of kind keychain; these become needs you"


def test_the_tester_s_answers_are_the_answer(tmp_path):
    p = _probe(_home(tmp_path), ["refused: a factory home's crew log is outside the workspace"])
    assert p.p4() == "no: refused: a factory home's crew log is outside the workspace"


def test_a_question_that_needs_the_linux_home_says_so_and_fails_the_run(tmp_path, capsys):
    h = _home(tmp_path)
    assert probe.main(["--home", str(h), "--only", "P2,P7"], ask=lambda _q: "") == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "P7: unknown: needs --to <ssh host>:<Linux factory home>"
    assert out[1].startswith("P2: the main database")


def test_one_line_per_question_in_the_design_s_form_and_no_secret_value(tmp_path, capsys):
    h = _home(tmp_path)
    log = tmp_path / "probe.out"
    rc = probe.main(["--home", str(h), "--only", "P2,P5,P10,P16", "--out", str(log)], ask=lambda _q: "")
    captured = capsys.readouterr()
    lines = captured.out.splitlines()
    assert rc == 0 and [ln.split(":", 1)[0] for ln in lines] == ["P2", "P5", "P10", "P16"]
    assert all(ln.startswith("P") and ": " in ln and "unknown" not in ln for ln in lines)
    assert SECRET not in captured.out + captured.err + log.read_text()
    assert stat.S_IMODE(log.stat().st_mode) == 0o600


def test_it_refuses_a_home_that_is_not_a_factory_and_an_unknown_question(tmp_path):
    assert probe.main(["--home", str(tmp_path)], ask=lambda _q: "") == 1
    assert probe.main(["--home", str(_home(tmp_path)), "--only", "P17"], ask=lambda _q: "") == 2
    assert probe.main(["--home", str(_home(tmp_path / "b")), "--to", "build1:relative"], ask=lambda _q: "") == 2


def test_every_question_has_its_check():
    assert sorted(probe.Probe.ORDER, key=lambda q: int(q[1:])) == probe.QUESTIONS
    assert all(callable(getattr(probe.Probe, q.lower())) for q in probe.QUESTIONS)
    # P7 and P14 read the Linux home before P1 restores into it.
    assert probe.Probe.ORDER.index("P7") < probe.Probe.ORDER.index("P1")
    assert probe.Probe.ORDER.index("P14") < probe.Probe.ORDER.index("P1")


def test_the_wrapper_runs_the_module(tmp_path):
    sh = TRIAL / "probe-state-move.sh"
    assert os.access(sh, os.X_OK)
    r = subprocess.run(["bash", str(sh), "--home", str(_home(tmp_path)), "--only", "P5"], capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0 and r.stdout == "P5: in lessons.jsonl only (2 lines); memory.db has no table for them\n"


def test_odd_files_answer_and_never_stop_the_run(tmp_path, capsys):
    """Review of 17818396: a crons.json that is a list, a home without learned rules, an --out file
    that was readable by others."""
    h = _home(tmp_path)
    (h / "crons.json").write_text(json.dumps([{"id": "a"}, {"id": "b"}]))
    (h / "lessons.jsonl").unlink()
    assert _probe(h).p10().startswith("yes: crons.json 2 jobs")
    assert _probe(h).p5() == "no learned rule in this home: memory.db has no table for them and there is no lessons.jsonl line"
    log = tmp_path / "old.out"
    log.write_text("old")
    log.chmod(0o644)
    assert probe.main(["--home", str(h), "--only", "P10", "--out", str(log)], ask=lambda _q: "") == 0
    assert stat.S_IMODE(log.stat().st_mode) == 0o600 and log.read_text().startswith("P10: yes")
    (h / "crons.json").write_text("[1, 2")   # not JSON: P10 still answers
    assert probe.main(["--home", str(h), "--only", "P10"], ask=lambda _q: "") == 0


def test_p15_reads_only_the_stopped_turn(tmp_path, monkeypatch):
    h = _home(tmp_path)
    unit = h / "crew-log" / "sessions" / "u1" / "log.jsonl"
    times = iter([10_000, 20_000])
    monkeypatch.setattr(probe.time, "sleep", lambda _s: None)
    p = _probe(h, ["c_1a2b3c4d", "", "picked the issue"])
    monkeypatch.setattr(p, "wait", lambda _t: next(times))
    with unit.open("a") as fh:   # a ledger entry of an earlier turn (2000) and one of the stopped turn
        fh.write(json.dumps({"type": "message/chunk", "time": 14_000}) + "\n")
        fh.write(json.dumps({"type": "radar/recorded", "time": 15_000}) + "\n")
    assert p.p15().startswith("yes: the stopped turn's ledger entries are in the crew log (1 of 2 entries")
    p = _probe(h, ["c_1a2b3c4d", "", "x"])
    times = iter([16_000, 20_000])
    monkeypatch.setattr(p, "wait", lambda _t: next(times))
    assert p.p15().startswith("no: ")


def test_p8_counts_the_turn_the_tester_waited_for(tmp_path, monkeypatch):
    """Review of 95236a26: the window opens before the tester moves the worktree, not after the turn."""
    h = _home(tmp_path)
    unit = h / "crew-log" / "sessions" / "u1" / "log.jsonl"
    p = _probe(h, ["c_1a2b3c4d", "made it again"])

    def turn(_text):  # the crew's turn happens while the probe waits
        with unit.open("a") as fh:
            fh.write(json.dumps({"type": "turn/started", "time": int(probe.time.time() * 1000)}) + "\n")
        return int(probe.time.time() * 1000) + 1
    monkeypatch.setattr(p, "wait", turn)
    assert p.p8() == "made it again (1 log entries in that turn)"


def test_entries_are_read_in_the_core_s_shape_only(tmp_path):
    """Review of ddbde341: a crew log entry is {"type", "time" in ms}; other lines are not entries."""
    h = _home(tmp_path)
    unit = h / "crew-log" / "sessions" / "u1" / "log.jsonl"
    with unit.open("a") as fh:
        fh.write(json.dumps({"kind": "ledger/recorded", "ts_ms": 9000}) + "\n")   # not the core's shape
        fh.write(json.dumps({"type": "work/recorded", "time": 9000}) + "\n")
        fh.write("not json\n")
    got = probe.entries_since(probe.slot_units(h, "crew-c_1a2b3c4d"), 0)
    assert got == [{"kind": "radar/recorded", "ts_ms": 2000}, {"kind": "work/recorded", "ts_ms": 9000}]


@pytest.mark.parametrize("fresh, want", [
    ({"mark": True, "db": False, "rows": {}, "stores": 0}, "no: a freshly installed factory home has no memory.db"),
    ({"mark": True, "db": True, "rows": {"memory_items": 0}, "stores": 0}, "no: its memory.db is there but every table is empty"),
    ({"mark": True, "db": True, "rows": {"memory_items": 3, "sqlite_sequence": 1}, "stores": 2},
     "yes: 3 rows in 1 tables of memory.db, 2 named stores"),
])
def test_p7_reads_what_a_fresh_home_holds(tmp_path, fresh, want):
    p = _probe(_home(tmp_path))
    p.fresh = fresh
    assert p.p7().startswith(want)


def test_p2_counts_rows_not_bytes(tmp_path):
    """The tester's run of d35fd523: a store folder is larger (the core's own member, backups) while
    the crews' rows are in memory.db."""
    h = _home(tmp_path)
    store = h / "memory_stores" / "member-mate-1"
    store.mkdir()
    con = sqlite3.connect(store / "m.db")
    con.execute("create table schema_version (v integer)")
    con.execute("insert into schema_version values (3)")
    con.execute("create table blob (b blob)")
    con.execute("insert into blob values (?)", (b"x" * 200_000,))
    con.commit()
    con.close()
    (h / "memory_stores" / ".member-backups").mkdir()
    assert _probe(h).p2().startswith("the main database: memory.db holds 2 rows, the named stores 1 in 2 folders")


def test_p16_reads_roles_json(tmp_path):
    h = _home(tmp_path)
    (h / probe.APP_DATA / "roles.json").write_text(json.dumps({"credentials": {
        f"c{i}": {"kind": "file", "path": "/x"} for i in range(5)}}))
    assert _probe(h).p16() == "no: every credential is vault or file (file 5)"


def _core(home: Path, fake: Path) -> None:
    """A stand-in core beside *home*: kirocrew (snapshot, restore, memory) and a python whose
    kiro_crew.secrets.vault opens a vault folder."""
    core = Path(f"{home}-core") / "bin"
    core.mkdir(parents=True)
    (core / "kirocrew").write_text("""#!/bin/sh
case "$1" in
  snapshot) printf 'snap' > "$2/kirocrew-snapshot-1.tar.gz" ;;
  restore) echo restored >> "$KIROCREW_HOME/restore.log" ;;
  memory) if [ "$2" = list ]; then echo "  1  Remember the deployment checklist before shipping releases"; \
          else echo "found: Remember the deployment checklist"; fi ;;
esac
""")
    (core / "kirocrew").chmod(0o755)
    (core / "python").write_text(f"#!/bin/sh\nPYTHONPATH={fake} exec {sys.executable} \"$@\"\n")
    (core / "python").chmod(0o755)


def test_the_two_halves_answer_without_ssh(tmp_path, capsys):
    """The tester's run of d35fd523 asked for it: pack on the source machine, carried by hand,
    answer on the target. Stand-in cores on both sides."""
    fake = tmp_path / "fake"
    (fake / "kiro_crew" / "secrets").mkdir(parents=True)
    for d in (fake / "kiro_crew", fake / "kiro_crew" / "secrets"):
        (d / "__init__.py").write_text("")
    (fake / "kiro_crew" / "secrets" / "vault.py").write_text(
        "import os, json\n"
        "class SecretVault:\n"
        "    def __init__(self, d): self.e = json.load(open(os.path.join(d, '.vault', 'secrets.enc')))\n"
        "    def list_names(self): return sorted(self.e)\n"
        "    def get(self, n): return self.e.get(n)\n")
    src = _home(tmp_path / "src")
    (src / ".vault").mkdir()
    (src / ".vault" / "secrets.enc").write_text(json.dumps({"merger": SECRET, "op": SECRET}))
    (src / ".vault" / ".vault_key").write_text("k")
    (src / "sessions").mkdir()
    (src / "sessions" / "chat-1.jsonl").write_text('{"m": "hello"}\n')
    _core(src, fake)
    target = tmp_path / "dst" / "kirocrew-factory"
    target.mkdir(parents=True)
    (target / probe.FACTORY_MARK).write_text("")
    (target / ".vault").mkdir()
    _core(target, fake)
    pack = tmp_path / "carried.tar"

    assert probe.main(["pack", "--home", str(src), "-o", str(pack)], ask=lambda _q: "") == 0
    out = capsys.readouterr()
    assert [ln.split(":", 1)[0] for ln in out.out.splitlines()] == ["P2", "P5", "P10", "P16"]
    assert stat.S_IMODE(pack.stat().st_mode) == 0o600 and SECRET not in out.out + out.err
    assert probe.main(["pack", "--home", str(src), "-o", str(pack)], ask=lambda _q: "") == 1  # never over a file

    answers = iter(["", "yes", "c_1a2b3c4d", "", "yes"])
    assert probe.main(["answer", "--home", str(target), "--from", str(pack)], ask=lambda _q: next(answers, "")) == 0
    out = capsys.readouterr()
    lines = dict(ln.split(": ", 1) for ln in out.out.splitlines())
    assert list(lines) == ["P7", "P14", "P1", "P11", "P3"]
    assert lines["P7"].startswith("no: a freshly installed factory home has no memory.db")
    assert lines["P14"] == ("a fresh home has a vault (empty); the vault copied from macOS opens on Linux and 2 of 2 "
                            "credentials kept by name read their secret there")
    assert lines["P1"].startswith("yes: a memory snapshot from macOS restores on Linux and recall finds")
    assert lines["P11"] == "yes: a copied chat file opens in the other home"
    assert (target / "sessions" / "chat-1.jsonl").is_file() and (target / "restore.log").is_file()
    assert (target / "crew-log" / "sessions" / "u1" / "log.jsonl").is_file()
    assert not pack.exists() and SECRET not in out.out + out.err
    assert not (target / "probe-vault").exists()


def test_answer_refuses_a_pack_others_can_read_or_one_that_points_outside(tmp_path):
    import tarfile
    target = tmp_path / "t"
    target.mkdir()
    (target / probe.FACTORY_MARK).write_text("")
    bad = tmp_path / "bad.tar"
    with tarfile.open(bad, "w") as tar:
        info = tarfile.TarInfo("probe-pack/../../escape")
        tar.addfile(info)
    bad.chmod(0o600)
    assert probe.main(["answer", "--home", str(target), "--from", str(bad)], ask=lambda _q: "") == 1
    bad.chmod(0o644)
    assert probe.main(["answer", "--home", str(target), "--from", str(bad)], ask=lambda _q: "") == 1
    assert not (tmp_path / "escape").exists()


def test_a_line_names_the_home_folder_as_a_tilde(tmp_path, monkeypatch, capsys):
    """CI of ec4fe9f8: the run's output is committed, so no line names the person's home path."""
    monkeypatch.setenv("HOME", str(tmp_path))
    h = _home(tmp_path)
    assert probe.main(["--home", str(h), "--only", "P7"], ask=lambda _q: "") == 1
    assert probe.tilde(f"{tmp_path}/x and {tmp_path}") == "~/x and ~"
