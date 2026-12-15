"""#495: a test of tests/install that reads a real file of the repository is marked `repo_wide`.

`repo-wide-merge` (.factory/ci.gitlab.yml) is the one check that runs on the merge result of a
merge request, and it runs only the tests marked `repo_wide`. On 2026-11-26 two merge requests
that passed alone failed together and both merged: !455 changed the trial's brief
(testenv/trial/tester.md), !467 added tests here that read it, unmarked, so no check ran them on
the merge result. So these tests read every test module of this folder (they parse it; nothing is
imported or run) and hold two rules:

- A test that reads a file under `apps/issue-radar-ee/testenv/` or `skills/` of this checkout,
  not a copy its fixture made, carries `repo_wide` (on the test, its class, or the module's
  `pytestmark`).
- A test marked `repo_wide` installs nothing, starts no gateway and opens no port: the mark adds
  it to every merge request's merge-result run, which must stay quick (the owner's condition on
  #495).

"Reads" is a call of `read_text`, `read_bytes` or `open` on a path built from this checkout's
`testenv` or `skills` folder, in the test or in a function of its module it calls. A copy into
`tmp_path` is not this checkout: reading it needs no mark.
"""

from __future__ import annotations

import ast
import functools
from pathlib import Path

import pytest

pytestmark = pytest.mark.repo_wide

HERE = Path(__file__).resolve().parent

#: The folders of this checkout whose files a test reads in place (#495, "Expected" 3).
REAL = ("testenv", "skills")
READS = {"read_text", "read_bytes", "open"}
#: What a test that installs, starts a gateway or opens a port uses: never a `repo_wide` test.
HEAVY_NAMES = {"socket", "HTTPServer", "ThreadingHTTPServer", "TCPServer", "serve_forever", "create_server",
               "sandbox_kit", "gateways"}
HEAVY_FIXTURES = {"factory", "gateway", "sandbox", "stand_gateway"}
#: The scripts that install or start a gateway: a test that runs one (not one that reads it).
HEAVY_FILES = ("install.sh", "install-gw.sh", "add-gateway.sh")
RUNS = {"run", "Popen", "call", "check_call", "check_output"}


def _names(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _strings(node: ast.AST) -> set[str]:
    return {n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def _real(node: ast.AST, tainted: set[str]) -> bool:
    """`node` builds a path of this checkout's testenv/ or skills/ folder (not one under a test's
    temporary folder)."""
    names = _names(node)
    if any(n.startswith("tmp") for n in names):
        return False
    return bool(names & tainted) or any(s.split("/")[0] in REAL for s in _strings(node))


def _assigned(body: list[ast.stmt], tainted: set[str]) -> set[str]:
    """`tainted` and every name assigned from a tainted expression in `body`, to a fixed point."""
    out = set(tainted)
    while True:
        more = set(out)
        for st in body:
            for node in ast.walk(st):
                if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    if _real(node.value, out):
                        more |= {n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)}
        if more == out:
            return out
        out = more


def _reads(fn: ast.AST, tainted: set[str]) -> bool:
    # Most functions read nothing of the real tree: no read call, or no name or string of it.
    nodes = list(ast.walk(fn))
    if not any(isinstance(n, ast.Call) and (getattr(n.func, "attr", None) in READS or getattr(n.func, "id", None) == "open")
               for n in nodes):
        return False
    if not any((isinstance(n, ast.Name) and n.id in tainted)
               or (isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.split("/")[0] in REAL)
               for n in nodes):
        return False
    local = _assigned(fn.body, tainted)
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in READS and _real(f.value, local):
            return True
        if isinstance(f, ast.Name) and f.id == "open" and node.args and _real(node.args[0], local):
            return True
    return False


def _marked(decorators: list[ast.expr]) -> bool:
    return any("repo_wide" in ast.unparse(d) for d in decorators)


class Module:
    def __init__(self, path: Path):
        self.path = path
        self.tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        top = self.tree.body
        # Module-level names that hold a path of the real testenv/ or skills/ (EE / "testenv"...).
        seeds = {n.id for st in top if isinstance(st, (ast.Assign, ast.AnnAssign)) and st.value is not None
                 and any(s.split("/")[0] in REAL for s in _strings(st.value))
                 for t in (st.targets if isinstance(st, ast.Assign) else [st.target])
                 for n in ast.walk(t) if isinstance(n, ast.Name)}
        self.tainted = _assigned([st for st in top if isinstance(st, (ast.Assign, ast.AnnAssign))], seeds)
        self.module_mark = any(isinstance(st, ast.Assign) and any(getattr(t, "id", "") == "pytestmark" for t in st.targets)
                               and "repo_wide" in ast.unparse(st.value) for st in top)
        self.module_reads = any(_reads(ast.Module(body=[st], type_ignores=[]), self.tainted) for st in top
                                if not isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
        # Module-level names that hold the path of a script that installs or starts a gateway.
        self.scripts = {n.id for st in top if isinstance(st, (ast.Assign, ast.AnnAssign)) and st.value is not None
                        and any(s.endswith(HEAVY_FILES) for s in _strings(st.value))
                        for t in (st.targets if isinstance(st, ast.Assign) else [st.target])
                        for n in ast.walk(t) if isinstance(n, ast.Name)}
        # Names this module takes from the helpers that start gateways (sandbox_kit, gateways).
        self.heavy_imports = {a.asname or a.name for st in top if isinstance(st, ast.ImportFrom)
                              and st.module in HEAVY_NAMES for a in st.names}
        self._read: dict[int, bool] = {}
        self._calls: dict[int, set[str]] = {}
        self._heavy: dict[int, str] = {}
        self.funcs: dict[str, ast.FunctionDef] = {}
        self.tests: list[tuple[str, ast.FunctionDef, bool]] = []   # (id, def, marked)
        for st in top:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.funcs[st.name] = st
                if st.name.startswith("test"):
                    self.tests.append((st.name, st, self.module_mark or _marked(st.decorator_list)))
            elif isinstance(st, ast.ClassDef):
                cls = self.module_mark or _marked(st.decorator_list)
                for m in st.body:
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        self.funcs[m.name] = m
                        if st.name.startswith("Test") and m.name.startswith("test"):
                            self.tests.append((f"{st.name}::{m.name}", m, cls or _marked(m.decorator_list)))

    def closure(self, fn: ast.FunctionDef) -> list[ast.FunctionDef]:
        """`fn` and every function of this module it calls, or takes as a fixture, transitively."""
        seen, todo = {fn.name: fn}, [fn]
        while todo:
            f = todo.pop()
            if id(f) not in self._calls:
                self._calls[id(f)] = (({n.id for n in ast.walk(f) if isinstance(n, ast.Name)}
                                       | {a.arg for a in f.args.args}) & self.funcs.keys())
            for name in self._calls[id(f)]:
                if name not in seen:
                    seen[name] = self.funcs[name]
                    todo.append(self.funcs[name])
        return list(seen.values())

    def reads_real(self, fn: ast.FunctionDef) -> bool:
        return self.module_reads or any(self._reads_one(f) for f in self.closure(fn))

    def _reads_one(self, f: ast.FunctionDef) -> bool:
        # One answer per function: a helper is in the closure of many tests.
        if id(f) not in self._read:
            self._read[id(f)] = _reads(f, self.tainted)
        return self._read[id(f)]

    def heavy(self, fn: ast.FunctionDef) -> str:
        """What in `fn` installs, starts a gateway or opens a port; "" when nothing does."""
        if hit := {a.arg for a in fn.args.args} & HEAVY_FIXTURES:
            return f"the fixture {sorted(hit)[0]}"
        for f in self.closure(fn):
            if id(f) not in self._heavy:
                self._heavy[id(f)] = self._heavy_one(f)
            if self._heavy[id(f)]:
                return self._heavy[id(f)]
        return ""

    def _heavy_one(self, f: ast.FunctionDef) -> str:
        """What in `f` itself installs, starts a gateway or opens a port."""
        used = _names(f) | {n.attr for n in ast.walk(f) if isinstance(n, ast.Attribute)}
        if hit := used & (HEAVY_NAMES | self.heavy_imports):
            return sorted(hit)[0]
        scripts = _assigned(f.body, self.scripts)
        for node in ast.walk(f):
            if (isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))
                    and getattr(node.func, "attr", getattr(node.func, "id", "")) in RUNS):
                args = ast.Module(body=[ast.Expr(a) for a in node.args], type_ignores=[])
                if hit := [s for s in _strings(args) if s.endswith(HEAVY_FILES)]:
                    return sorted(hit)[0]
                if hit := _names(args) & scripts:
                    return sorted(hit)[0]
        return ""


@functools.cache
def modules() -> tuple[Module, ...]:
    """The test modules of this folder; not this one, whose sources hold the cases as text."""
    return tuple(Module(p) for p in sorted(HERE.glob("test_*.py")) if p.name != Path(__file__).name)


def test_every_test_that_reads_a_real_file_of_testenv_or_skills_is_marked_repo_wide():
    # A test that installs, starts a gateway or opens a port stays out however much it reads:
    # ee-install runs it, and the merge-result run must stay quick.
    missing = [f"{m.path.name}::{tid}" for m in modules() for tid, fn, marked in m.tests
               if not marked and m.reads_real(fn) and not m.heavy(fn)]
    assert not missing, ("these tests read a file of this checkout's testenv/ or skills/ and are not "
                         "marked repo_wide, so no check runs them on the merge result (#495):\n"
                         + "\n".join(missing))


def test_no_repo_wide_test_installs_starts_a_gateway_or_opens_a_port():
    heavy = [f"{m.path.name}::{tid} ({why})" for m in modules() for tid, fn, marked in m.tests
             if marked and (why := m.heavy(fn))]
    assert not heavy, ("a repo_wide test runs on every merge request's merge result and must stay quick; "
                       "these install, start a gateway or open a port (#495):\n" + "\n".join(heavy))


# ---------------------------------------------------------------- the rules on small modules

def _module(tmp_path: Path, source: str) -> Module:
    p = tmp_path / "test_m.py"
    p.write_text(source)
    return Module(p)


HEAD = 'from pathlib import Path\nimport pytest\nEE = Path(__file__).resolve().parents[2]\nBRIEF = EE / "testenv" / "trial" / "tester.md"\n'


@pytest.mark.parametrize("body", [
    "def test_x():\n    assert 'x' in BRIEF.read_text()\n",
    "def text():\n    return BRIEF.read_text()\n\ndef test_x():\n    assert text()\n",
    "def test_x():\n    with open(BRIEF) as f:\n        assert f.read()\n",
    "def test_x():\n    p = EE / 'skills' / 'go-live.md'\n    assert p.read_text()\n",
    "TEXT = BRIEF.read_text()\n\ndef test_x():\n    assert TEXT\n",
], ids=["direct", "through a helper", "open()", "a local path", "at import"])
def test_a_read_of_the_real_tree_needs_the_mark(tmp_path, body):
    m = _module(tmp_path, HEAD + body)
    (tid, fn, marked), = m.tests
    assert m.reads_real(fn) and not marked


@pytest.mark.parametrize("body", [
    "import shutil\n\ndef test_x(tmp_path):\n    shutil.copytree(EE / 'testenv', tmp_path / 't')\n"
    "    assert (tmp_path / 't' / 'trial' / 'tester.md').read_text()\n",
    "def test_x(tmp_path):\n    (tmp_path / 'a').write_text('x')\n    assert (tmp_path / 'a').read_text()\n",
    "def test_x(tmp_path):\n    (tmp_path / 'skills' / 'a.md').write_text('x')\n"
    "    assert (tmp_path / 'skills' / 'a.md').read_text()\n",
], ids=["a fixture copy", "tmp only", "a skills folder under tmp"])
def test_a_read_of_a_copy_needs_no_mark(tmp_path, body):
    m = _module(tmp_path, HEAD + body)
    (tid, fn, marked), = m.tests
    assert not m.reads_real(fn)


@pytest.mark.parametrize("src", [
    "pytestmark = pytest.mark.repo_wide\n\ndef test_x():\n    assert BRIEF.read_text()\n",
    "@pytest.mark.repo_wide\ndef test_x():\n    assert BRIEF.read_text()\n",
    "@pytest.mark.repo_wide\nclass TestX:\n    def test_x(self):\n        assert BRIEF.read_text()\n",
], ids=["module", "test", "class"])
def test_the_mark_counts_on_the_module_the_test_or_its_class(tmp_path, src):
    m = _module(tmp_path, HEAD + src)
    (tid, fn, marked), = m.tests
    assert marked


@pytest.mark.parametrize("body, why", [
    ("def test_x(factory):\n    assert factory\n", "the fixture factory"),
    ("import socket\n\ndef test_x():\n    socket.socket()\n", "socket"),
    ("import subprocess\n\ndef test_x():\n    subprocess.run(['bash', str(EE / 'install.sh')])\n", "install.sh"),
    ("def start():\n    import http.server\n    http.server.ThreadingHTTPServer(('', 0), None)\n\n"
     "def test_x():\n    start()\n", "ThreadingHTTPServer"),
    ("GW = EE / 'testenv' / 'e2e' / 'install-gw.sh'\n\ndef test_x():\n    import subprocess\n"
     "    subprocess.run(['bash', str(GW), 'install'])\n", "GW"),
], ids=["factory fixture", "socket", "install.sh", "a server in a helper", "a script by its name"])
def test_a_marked_test_that_installs_or_opens_a_port_is_refused(tmp_path, body, why):
    m = _module(tmp_path, HEAD + body.replace("def test_x", "@pytest.mark.repo_wide\ndef test_x"))
    (tid, fn, marked), = m.tests
    assert marked and m.heavy(fn) == why


def test_reading_a_script_that_starts_a_gateway_is_not_running_it(tmp_path):
    m = _module(tmp_path, HEAD + "GW = EE / 'testenv' / 'e2e' / 'install-gw.sh'\n\n"
                "def test_x():\n    assert 'gateway triager on' in GW.read_text()\n    assert GW.is_file()\n")
    (tid, fn, marked), = m.tests
    assert m.reads_real(fn) and not m.heavy(fn)
