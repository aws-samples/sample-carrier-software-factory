"""#597: the app's hooks, loaded the way the gateway loads them.

Kiro Crew's loader (``kiro_crew/apps/module_loader.py``, ``load_app_module``) makes a new module
object for every hook in ``app.json`` and puts it over the entry in ``sys.modules``. The other
tests import ``backend`` the ordinary way, with one copy of each module, so they cannot see a
hook that names a module another module imports: the page then reads one copy of the reader
and the loop runs in another. These tests load the hooks as the gateway does: with the core's
loader when Kiro Crew is installed, else with :func:`_mirror`, which does what that loader does
(the installer's ``test`` job has no Kiro Crew).
"""

from __future__ import annotations

import ast
import asyncio
import importlib.machinery
import importlib.util
import json
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from test_github import _Store

APP_DIR = Path(__file__).resolve().parent.parent
APP = "factory-costs"
ROOT = f"_kirocrew_app_{APP}"


def _hooks() -> dict[str, str]:
    return json.loads((APP_DIR / "app.json").read_text(encoding="utf-8"))["backend"]["hooks"]


def _mirror(app_name: str, app_dir: Path, hook: str):
    """What ``load_app_module`` does: a synthetic package per folder, a new module object for the
    hook's file under ``_kirocrew_app_<app>.<module>`` put over any entry already there, bound
    on its parent package."""
    dotted, name = hook.rsplit(":", 1)
    root = f"_kirocrew_app_{app_name}"
    chain = [(root, app_dir)]
    for segment in dotted.split(".")[:-1]:
        chain.append((f"{chain[-1][0]}.{segment}", chain[-1][1] / segment))
    for pkg_name, folder in chain:
        if pkg_name not in sys.modules:
            pkg = importlib.util.module_from_spec(importlib.machinery.ModuleSpec(pkg_name, None, is_package=True))
            pkg.__path__ = [str(folder)]
            sys.modules[pkg_name] = pkg
    unique = f"{root}.{dotted}"
    spec = importlib.util.spec_from_file_location(unique, str(app_dir / (dotted.replace(".", "/") + ".py")))
    module = importlib.util.module_from_spec(spec)
    sys.modules[unique] = module
    spec.loader.exec_module(module)
    parent, _, leaf = unique.rpartition(".")
    setattr(sys.modules[parent], leaf, module)
    return getattr(module, name)


def _loader(monkeypatch):
    """The core's ``load_app_module`` when Kiro Crew is installed, else :func:`_mirror`."""
    # #645: the changing routes call the owner gate; owner-allowed stub so a handler runs here.
    shared = types.ModuleType("kiro_crew.dashboard.handlers._shared")
    async def _require_owner(request, operation):  # noqa: ARG001
        return None
    shared.require_owner_dashboard_request = _require_owner
    monkeypatch.setitem(sys.modules, "kiro_crew.dashboard.handlers._shared", shared)
    try:
        from kiro_crew.apps import module_loader
    except Exception:  # noqa: BLE001 - no Kiro Crew here, or another test's stand-in of it
        fake = types.ModuleType("kiro_crew.apps.route_registry")
        fake.AppRoute = lambda *a: types.SimpleNamespace(method=a[0], path=a[1], handler=a[2])
        for name in ("kiro_crew", "kiro_crew.apps"):
            monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
        monkeypatch.setitem(sys.modules, "kiro_crew.apps.route_registry", fake)
        return _mirror
    # The app's trust and the audit log belong to a gateway; the loading itself is the core's.
    monkeypatch.setattr(module_loader, "app_execution_denied", lambda *a, **k: "")
    monkeypatch.setattr(module_loader, "sel", lambda: types.SimpleNamespace(log_api_access=lambda **k: None))
    return module_loader.load_app_module


@pytest.fixture
def loaded(monkeypatch, tmp_path):
    """Every hook of ``app.json``, loaded in the manifest's order, as the gateway enables the app."""
    pytest.importorskip("aiohttp")
    for k in [k for k in sys.modules if k == ROOT or k.startswith(ROOT + ".")]:
        monkeypatch.delitem(sys.modules, k)
    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "crew"))
    load = _loader(monkeypatch)
    hooks = {kind: load(APP, APP_DIR, path) for kind, path in _hooks().items()}
    mod = lambda name: sys.modules[f"{ROOT}.backend.{name}"]  # noqa: E731
    monkeypatch.setattr(mod("mrstore"), "DIR", tmp_path / "mr-store")
    monkeypatch.setattr(mod("via"), "roles_file", lambda: None)
    routes = mod("routes")
    monkeypatch.setattr(routes, "PROVISIONED", tmp_path / "data" / "forge.json")
    monkeypatch.setattr(routes, "PROVISIONED_LEGACY", tmp_path / "data" / "gitlab.json")
    monkeypatch.setattr(routes.collect, "collect", lambda days=30, project="": {
        "attempts": [], "radar": [], "human_messages": []})
    yield hooks, mod
    stop = sys.modules.get(f"{ROOT}.backend.reader")
    if stop is not None:
        stop.stop(timeout=5)
    for k in [k for k in sys.modules if k == ROOT or k.startswith(ROOT + ".")]:
        sys.modules.pop(k, None)


def _loops():
    return [t for t in threading.enumerate() if t.name == "factory-costs-reader" and t.is_alive()]


def _until(check, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return check()


def test_the_page_refresh_and_stop_reach_the_loop_that_on_startup_started(loaded, monkeypatch):
    hooks, mod = loaded
    radar, forge = mod("radar"), mod("forge")
    repo = radar.Repo(binding="calc", kind="gitlab", base="http://gl", project="team/app", token=lambda: "t")
    monkeypatch.setattr(radar, "repositories", lambda: ([repo], ""))
    now = time.time()
    attempt = {"id": "ci:101:review", "ts": now - 600, "end": now - 500, "source": "ci", "slot": "ci:review",
               "session": "", "agent": "review", "model": "m", "credits": 3.0, "metered": True, "agent_ms": 1000,
               "outcome": "end_turn", "issue": None, "mr": None, "stage": "CI: review", "attribution": "ci",
               "human": False, "queued_ms": 0}
    reads = []

    def collect(kind, base, token, project, days=30, deadline_s=0, bots=frozenset(), progress=None, cancel=None):
        reads.append(time.monotonic())
        return {"issues": {}, "mrs": {}, "attempts": [dict(attempt)], "error": "", "calls": 1}

    monkeypatch.setattr(forge, "collect", collect)
    ctx = types.SimpleNamespace(storage=_Store())
    handlers = {(r.method, r.path): r.handler for r in hooks["routes"](ctx)}

    def summary():
        req = types.SimpleNamespace(query={"days": "7"})
        return json.loads(asyncio.run(handlers[("GET", "/summary")](req, ctx)).text)

    asyncio.run(hooks["on_startup"](ctx))
    assert len(_loops()) == 1
    # The page reads what the loop read: the numbers, and no first-read notice.
    assert _until(lambda: not summary()["coverage"]["forge_first_read"])
    out = summary()
    assert out["coverage"]["forge_read_at"] and out["coverage"]["forge_error"] == ""
    assert out["kpis"]["credits"] == pytest.approx(3.0)
    # "Refresh" starts a round in that loop at once (the next one is two minutes away otherwise).
    before = len(reads)
    res = json.loads(asyncio.run(handlers[("POST", "/refresh")](types.SimpleNamespace(), ctx)).text)
    assert res == {"ok": True, "running": True}
    assert _until(lambda: len(reads) > before)
    # on_shutdown ends that loop's thread.
    asyncio.run(hooks["on_shutdown"](ctx))
    assert _until(lambda: _loops() == [])


def _imported(path: Path) -> set[str]:
    """The app's own modules that *path* imports (``from . import x``, ``from .x import``,
    ``from backend import x``, ``import backend.x``)."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            if node.level and node.module:
                names.add(node.module.split(".")[0])
            elif node.level:
                names.update(a.name for a in node.names)
            elif node.module == "backend":
                names.update(a.name for a in node.names)
            elif node.module and node.module.startswith("backend."):
                names.add(node.module.split(".")[1])
        elif isinstance(node, ast.Import):
            names.update(a.name.split(".")[1] for a in node.names if a.name.startswith("backend."))
    return names


def hook_modules_imported_elsewhere(app_dir: Path) -> list[str]:
    """Each hook of ``app.json`` whose module another module of the app imports."""
    hooks = json.loads((app_dir / "app.json").read_text(encoding="utf-8"))["backend"]["hooks"]
    found = []
    for kind, path in hooks.items():
        module = path.split(":", 1)[0].split(".")[-1]
        for src in sorted((app_dir / "backend").glob("*.py")):
            if src.stem != module and module in _imported(src):
                found.append(f"{kind}: {path} (imported by backend/{src.name})")
    return found


def test_no_hook_names_a_module_another_module_of_the_app_imports():
    # A second copy of such a module would run the hook while the rest of the app reads the first.
    assert hook_modules_imported_elsewhere(APP_DIR) == []


def test_the_check_finds_a_hook_in_a_module_that_routes_imports(tmp_path):
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / "reader.py").write_text("async def on_startup(ctx): pass\n", encoding="utf-8")
    (tmp_path / "backend" / "routes.py").write_text("from . import reader\n", encoding="utf-8")
    (tmp_path / "app.json").write_text(json.dumps({"backend": {"hooks": {
        "routes": "backend.routes:register_routes", "on_startup": "backend.reader:on_startup"}}}), encoding="utf-8")
    assert hook_modules_imported_elsewhere(tmp_path) == [
        "on_startup: backend.reader:on_startup (imported by backend/routes.py)"]
