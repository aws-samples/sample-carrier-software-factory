"""factory/docs_gate.py: the deterministic docs check."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import pytest

import docs_gate

CFG = """\
version: 1
forge: {kind: gitlab, url: https://g.example, project: a/b}
default_branch: main
tiers: {T1: {checks: []}}
overview: docs/overview.md
areas:
  - {name: Engine, paths: ["src/engine/**"], doc: docs/areas/engine.md}
  - {name: Web, paths: ["web/**"], doc: docs/areas/web.md}
"""

AGENTS = """\
# Agents

See [the overview](docs/overview.md).

| Area | Paths | Doc |
|---|---|---|
| Engine | `src/engine/` | [engine](docs/areas/engine.md) |
| Web | `web/` | [web](docs/areas/web.md) |
"""


def repo(tmp_path, agents=AGENTS, cfg=CFG, engine_doc=None):
    files = {
        "AGENTS.md": agents,
        "factory.yml": cfg,
        "docs/overview.md": "# Overview\n\n- [Engine](areas/engine.md)\n- [Web](areas/web.md)\n",
        "docs/areas/engine.md": engine_doc or "# Engine\n\n- `src/engine/core.py:2`: `run_round()`\n",
        "docs/areas/web.md": "# Web\n\n- `web/app.ts`\n",
        "src/engine/core.py": "import x\n\ndef run_round():\n    pass\n",
        "web/app.ts": "export {}\n",
    }
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    return tmp_path


def gate(root, *extra):
    return docs_gate.main(["docs_gate.py", "--root", str(root), *extra])


def test_clean_repo_passes(tmp_path, capsys):
    assert gate(repo(tmp_path)) == 0, capsys.readouterr().out


def test_out_of_scope_skips_with_exit_3(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("FACTORY_IN_SCOPE", "0")
    assert gate(tmp_path) == 3  # nothing read: not even a factory.yml
    assert "out of the factory's scope" in capsys.readouterr().out
    monkeypatch.setenv("FACTORY_IN_SCOPE", "1")
    assert gate(repo(tmp_path)) == 0


def test_each_finding_kind(tmp_path, capsys):
    doc = ("# Engine\n\n[gone](missing.md) [bad anchor](engine.md#nope)\n- `src/engine/core.py:40`\n"
           "- `src/engine/gone.py`\n- `vanished_helper()` and `run_round()`\n")
    root = repo(tmp_path, engine_doc=doc)
    (root / "docs" / "orphan.md").write_text("# Orphan\n")
    cfg = CFG.replace('doc: docs/areas/web.md}', 'doc: docs/areas/web.md}\n  - {name: Ghost, paths: ["ghost/**"], doc: docs/areas/ghost.md}')
    (root / "factory.yml").write_text(cfg)
    findings, map_findings = docs_gate.run(str(root), cfg, [])
    text = "\n".join(findings)
    assert "LINK docs/areas/engine.md: missing.md" in text
    assert "LINK docs/areas/engine.md: engine.md#nope" in text
    assert "STALE-LINE docs/areas/engine.md: src/engine/core.py:40" in text
    assert "PATH docs/areas/engine.md: src/engine/gone.py" in text
    assert "PHANTOM-CODE docs/areas/engine.md: vanished_helper()" in text
    assert "run_round()" not in text
    assert "MISSING-DOC docs/areas/ghost.md" in text
    assert "PHANTOM-AREA docs/areas/ghost.md: ghost/**" in text
    assert any("docs/areas/ghost.md is in factory.yml areas but not in the AGENTS.md table" in f for f in map_findings)


def test_unreachable_doc(tmp_path):
    root = repo(tmp_path, agents=AGENTS.replace("See [the overview](docs/overview.md).", ""))
    findings, _ = docs_gate.run(str(root), CFG, [])
    assert findings == ["UNREACHABLE docs/overview.md: no link chain from AGENTS.md"]


def test_baseline_holds_debt_and_reports_fixed(tmp_path, capsys):
    root = repo(tmp_path, engine_doc="# Engine\n\n- `src/engine/old.py`\n")
    assert gate(root) == 1
    assert gate(root, "--write-baseline") == 0
    capsys.readouterr()
    assert gate(root) == 0
    assert "known PATH docs/areas/engine.md: src/engine/old.py" in capsys.readouterr().out
    (root / "docs/areas/engine.md").write_text("# Engine\n\n- `src/engine/core.py`\n")
    assert gate(root) == 0
    assert "fixed PATH" in capsys.readouterr().out


def test_area_map_differs_fails_and_is_not_baselinable(tmp_path, capsys):
    agents = AGENTS.replace("`web/`", "`web/src/`")
    root = repo(tmp_path, agents=agents)
    assert gate(root) == 1
    out = capsys.readouterr().out
    assert "AREA-MAP docs/areas/web.md: AGENTS.md has ['web/src'], factory.yml has ['web']" in out
    gate(root, "--write-baseline")
    assert gate(root) == 1


def test_a_borderline_case_copied_from_the_example_fails_and_is_not_baselinable(tmp_path, capsys):
    """#549: Configure wrote the example file's twelve borderline cases into a Godot game's
    factory.yml, about a host doc, a server command and a CSV import it does not have. A case
    that is the example's word for word (spacing and letter case aside) fails factory-docs; a
    case of this repository and an empty list pass."""
    import yaml
    with open(docs_gate.EXAMPLE, encoding="utf-8") as fh:
        theirs = yaml.safe_load(fh)["triage"]["borderline"]
    copied = dict(theirs[0], case="  " + theirs[0]["case"].upper().replace(" ", "  ") + " ")
    own = {"case": "The save file loads, but `docs/areas/save.md` says a missing slot shows an empty one",
           "tier": "T1", "why": "the line is there, the code contradicts it"}
    for rows, want in (([copied, own], 1), ([own], 0), ([], 0)):
        root = repo(tmp_path / str(len(rows)) / str(want), cfg=CFG + "triage:\n  borderline: " + json.dumps(rows) + "\n")
        assert gate(root) == want, capsys.readouterr().out
        out = capsys.readouterr().out
        assert ("NEW   COPIED-CASE factory.yml: triage.borderline" in out) == bool(want), out
    gate(root := repo(tmp_path / "b", cfg=CFG + "triage:\n  borderline: " + json.dumps([copied]) + "\n"), "--write-baseline")
    assert gate(root) == 1, "a copied case is never debt"


def test_agents_without_table(tmp_path, capsys):
    root = repo(tmp_path, agents="# Agents\n\n[overview](docs/overview.md)\n")
    assert gate(root) == 1
    assert "no table mapping paths to area docs" in capsys.readouterr().out


def test_area_table_skips_overview_and_no_area_rows_and_excepts(tmp_path, capsys):
    agents = AGENTS.replace("| Web | `web/` | [web](docs/areas/web.md) |",
                            "| Web | `web/` (except `legacy.ts`) | [web](docs/areas/web.md) |\n"
                            "| CI | `Makefile` | \"Commands\"; CI in `docs/overview.md` |\n"
                            "| Project | `README.md`, `SECURITY.md` | project files, no area |")
    root = repo(tmp_path, agents=agents)
    (root / "Makefile").write_text("x:\n")
    assert gate(root) == 0, capsys.readouterr().out


def test_area_table_braces_match_globs_and_expanded_lists(tmp_path, capsys):
    """An AGENTS.md row like `src/engine/{core,util}.py` equals the same braces in factory.yml,
    or the expanded list, and the globs match the files (no PHANTOM-AREA)."""
    agents = AGENTS.replace("`src/engine/`", "`src/engine/{core,util}.py`")
    cfg = CFG.replace('paths: ["src/engine/**"]', 'paths: ["src/engine/core.py", "src/engine/util.py"]')
    root = repo(tmp_path, agents=agents, cfg=cfg)
    (root / "src/engine/util.py").write_text("x = 1\n")
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    assert gate(root) == 0, capsys.readouterr().out
    (root / "factory.yml").write_text(CFG.replace('"src/engine/**"', '"src/engine/{core,util}.py"'))
    assert gate(root) == 0, capsys.readouterr().out


def test_docs_allow_covers_build_outputs(tmp_path, capsys):
    doc = "# Web\n\n- `web/app.ts`\n- `web/test-results/` and `web/test-results/run/trace.zip`\n"
    root = repo(tmp_path)
    (root / "docs/areas/web.md").write_text(doc)
    assert gate(root) == 1
    assert "PATH docs/areas/web.md: web/test-results/" in capsys.readouterr().out
    (root / "factory.yml").write_text(CFG + 'docs_allow: ["./web/test-results/"]\n')
    assert gate(root) == 0, capsys.readouterr().out


def test_docs_allow_refuses_globs_and_root(tmp_path, capsys):
    root = repo(tmp_path)
    for bad in ('"web/**"', '"."', '"/"', '"../x"'):
        (root / "factory.yml").write_text(CFG + f"docs_allow: [{bad}]\n")
        assert gate(root) == 1
        assert "docs_allow[0]" in capsys.readouterr().out


# ---------------------------------------------------------------- test node ids, brace limits

GATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "factory", "docs_gate.py")


def _engine_doc(root, *lines):
    (root / "docs/areas/engine.md").write_text("# Engine\n\n" + "".join(f"- `{x}`\n" for x in lines), encoding="utf-8")
    return docs_gate.run(str(root), CFG, [])[0]


def test_test_node_id_is_checked_as_its_file(tmp_path):
    """`tests/test_x.py::test_y[param]` names a file and a test in it: the file is the path."""
    root = repo(tmp_path)
    (root / "tests").mkdir()
    (root / "tests/test_x.py").write_text("def test_y():\n    pass\n")
    (root / "tests/тест_ю.py").write_text("def test_z():\n    pass\n", encoding="utf-8")
    assert _engine_doc(
        root,
        "tests/test_x.py::test_y",
        "tests/test_x.py::test_y[param]",
        "tests/test_x.py::TestCase::test_y[a-1,b/2]",
        "tests/test_x.py::test_y[{a,b}{c,d}]",        # braces in a parameter are not a path
        "tests/test_x.py::test_y[*<>$]",              # nor are glob characters there
        "tests/test_x.py::test_y[" + "x" * 10000 + "]",
        "tests/тест_ю.py::test_z[значение-ü]",
        "./tests/test_x.py::test_y",
        "tests/test_x.py:2::test_y",                  # a line inside the file, then the id
    ) == []
    # The file must still exist, and a line number before `::` is still checked.
    assert _engine_doc(root, "tests/test_gone.py::test_y[param]", "tests/test_x.py:99::test_y") == [
        "PATH docs/areas/engine.md: tests/test_gone.py::test_y[param]",
        "STALE-LINE docs/areas/engine.md: tests/test_x.py:99::test_y"]


def test_node_id_with_a_space_is_no_path_token(tmp_path):
    """A backticked text with a space was never read as a path; a parameter with a space keeps
    that: no finding, whether the file exists or not."""
    root = repo(tmp_path)
    (root / "tests").mkdir()
    (root / "tests/test_x.py").write_text("x = 1\n")
    assert _engine_doc(root, "tests/test_x.py::test_y[a b]", "tests/test_gone.py::test_y[a b]") == []


def test_braces_expand_up_to_the_limit():
    assert docs_gate.expand("a/{b,c}/{d,e}.py") == ["a/b/d.py", "a/b/e.py", "a/c/d.py", "a/c/e.py"]
    assert docs_gate.expand("a/{b}.py") == ["a/b.py"] and docs_gate.expand("plain.py") == ["plain.py"]
    assert docs_gate.expand("a/{b,{c,d}}.py") == ["a/b.py", "a/c.py", "a/d.py"]  # nested, each path once
    for odd in ("a/{b,c.py", "a/b,c}.py", "a/}{b.py", "}" * 50 + "{" * 50):  # unbalanced: no group
        assert docs_gate.expand(odd) == [odd]
    assert docs_gate.expand("{" * 50 + "}") == ["{" * 49]  # the one closed group is empty
    exact = "{a,b}" * 8                           # 256 paths: still expanded
    assert len(docs_gate.expand(exact)) == docs_gate.MAX_VARIANTS == 256
    over = exact + "{a,b}"                        # 512: as written
    assert docs_gate.expand(over) == [over] and docs_gate.brace_variants(over) is None
    wide = "{" + ",".join("x" * 3 for _ in range(257)) + "}"
    assert docs_gate.expand(wide) == [wide]


BOMBS = [
    "{a,b}" * 30,                                  # 2**30 paths: the reported hang
    "src/" + "{a,b}" * 2000,                       # a 10 kB line
    "src/" + "{a}" * 3300,                         # 10 kB, one path, thousands of groups
    "src/" + "{" * 5000 + "a,b" + "}" * 5000,      # 10 kB of nesting
    "src/" + "}{" * 5000,                          # 10 kB, nothing balanced
    "src/{" + "a," * 5000 + "b}",                  # one group, 5001 alternatives
    "src/" + "{a,b}" * 8 + "x" * 1000000,          # 256 paths of 1 MB each
    "src/" + "{a}" * 64 + "{a,b}" * 8,             # 65 groups
]


def test_brace_expansion_is_bounded():
    """Each pattern comes back as written. In its own process, so a pattern that never comes
    back fails on the timeout instead of hanging the run."""
    code = ("import sys, docs_gate\n"
            "for p in eval(sys.stdin.read()):\n"
            "    assert docs_gate.expand(p) == [p], p[:40]\n"
            "    assert docs_gate.brace_variants(p) is None\n")
    done = subprocess.run([sys.executable, "-c", code], input=repr(BOMBS), capture_output=True, text=True,
                          timeout=60, env=dict(os.environ, PYTHONPATH=os.path.dirname(GATE)))
    assert done.returncode == 0, done.stderr


def test_gate_ends_on_thirty_brace_groups(tmp_path):
    """The whole gate, as CI runs it, on a doc path, an AGENTS.md table row and a factory.yml
    glob with thirty `{a,b}` groups each. Before the limit this never came back; the timeout
    turns that hang into a failure."""
    bomb = "src/engine/" + "{a,b}" * 30
    root = repo(tmp_path, agents=AGENTS.replace("`src/engine/`", f"`{bomb}`"),
                cfg=CFG.replace('"src/engine/**"', f'"{bomb}"'),
                engine_doc=f"# Engine\n\n- `{bomb}`\n- `src/engine/core.py`\n")
    start = time.monotonic()
    done = subprocess.run([sys.executable, GATE, "--root", str(root)], capture_output=True, text=True, timeout=60)
    assert time.monotonic() - start < 30
    assert done.returncode == 1, done.stdout + done.stderr
    # Checked as written: the path does not exist, and the glob is refused, not compiled.
    assert f"NEW   PATH docs/areas/engine.md: {bomb}" in done.stdout
    assert f"NEW   AREA-MAP factory.yml: the glob {bomb[:80]}... of docs/areas/engine.md is over the limits" in done.stdout
    assert done.stdout.count("AREA-MAP") == 1  # the same text on both sides of the area map is equal
    # Not a debt the baseline can take: the review reads the same glob.
    subprocess.run([sys.executable, GATE, "--root", str(root), "--write-baseline"], capture_output=True, timeout=60)
    again = subprocess.run([sys.executable, GATE, "--root", str(root)], capture_output=True, text=True, timeout=60)
    assert again.returncode == 1 and "NEW   AREA-MAP factory.yml: the glob" in again.stdout


@pytest.mark.parametrize("glob", ["src/engine/" + "{a}" * 1200, "src/" + "{a,b}" * 8 + "x" * 40000])
def test_area_glob_too_deep_or_too_long_is_refused_not_compiled(tmp_path, glob):
    """1200 one-alternative groups overflowed the stack in fcore's expansion; 256 alternatives
    of a 40 kB glob took 20 s and 1 GB to compile."""
    root = repo(tmp_path, cfg=CFG.replace('"src/engine/**"', f'"{glob}"'))
    done = subprocess.run([sys.executable, GATE, "--root", str(root)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "Traceback" not in done.stderr, done.stderr[-500:]
    assert "AREA-MAP factory.yml: the glob " in done.stdout and "is over the limits" in done.stdout


def test_over_the_limit_path_that_exists_as_written_is_fine(tmp_path):
    root = repo(tmp_path)
    name = "{a,b}" * 9
    (root / "src/engine" / name).write_text("x\n")
    assert _engine_doc(root, f"src/engine/{name}") == []


@pytest.mark.parametrize("folder, want", [(".kcfactory", ".kcfactory/docs-baseline.txt"),
                                          ("factory", "factory/docs-baseline.txt"),
                                          (None, "factory/docs-baseline.txt"),
                                          ("/etc", "factory/docs-baseline.txt")])
def test_the_baseline_default_is_in_the_folder_the_probe_chose(monkeypatch, folder, want):
    import fcore

    if folder is None:
        monkeypatch.delenv("FACTORY_FOLDER", raising=False)
    else:
        monkeypatch.setenv("FACTORY_FOLDER", folder)
    assert docs_gate.default_baseline() == want
    # fcore's default calibration follows the same folder.
    cal = fcore.parse_config("version: 1\nforge: {kind: gitlab, url: https://g.example, project: a/b}\n"
                             "default_branch: main\nhumans: [alice]\ntiers: {T1: {checks: []}}\n").calibration
    assert cal == want.replace("docs-baseline.txt", "review-calibration.md")


def test_a_line_citation_into_a_file_the_merge_request_changes_is_a_finding(tmp_path, capsys):
    # #119: a change above a cited line moves it, and the citation goes wrong silently.
    root = repo(tmp_path)
    g = lambda *a: subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *a],  # noqa: E731
                                  check=True, capture_output=True, text=True).stdout.strip()
    g("commit", "-qm", "base")
    base = g("rev-parse", "HEAD")
    assert gate(root, "--base", base) == 0, capsys.readouterr().out          # nothing changed
    (root / "src/engine/core.py").write_text("import x\nimport y\n\ndef run_round():\n    pass\n")
    g("commit", "-qam", "change")
    assert gate(root, "--base", base) == 0                                    # a warning by default
    assert "warn  LINE-CITE docs/areas/engine.md: src/engine/core.py:2" in capsys.readouterr().out
    assert gate(root, "--base", base, "--line-citations", "fail") == 1
    assert "NEW   LINE-CITE docs/areas/engine.md: src/engine/core.py:2" in capsys.readouterr().out
    assert gate(root) == 0                                                    # no --base: not checked
    assert gate(root, "--base", "deadbeef", "--line-citations", "fail") == 1  # fail closed


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_every_file_under_tests_of_this_repository_has_an_area():
    # A test file in no area's `paths` loads no area doc in the self-review or the AI review (#122).
    import yaml
    from fcore import match_any
    from harness import ROOT
    with open(os.path.join(ROOT, "factory.yml"), encoding="utf-8") as fh:
        pats = [p for a in yaml.safe_load(fh)["areas"] for p in a["paths"]]
    files = subprocess.run(["git", "-C", ROOT, "ls-files", "--", "tests/"], capture_output=True, text=True,
                           check=True).stdout.split()
    assert files
    assert [f for f in files if not match_any(f, pats)] == []
