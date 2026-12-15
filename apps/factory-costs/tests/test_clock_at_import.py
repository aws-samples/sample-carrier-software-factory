"""#475: no test module of Factory Costs reads the clock when it is imported.

A time read at import ages while the rest of the suite runs, so a test that compares with it fails
on a slow machine (the window test failed after 684 s). Each module reads it when its test starts.
"""

from __future__ import annotations

import ast
from pathlib import Path

CLOCK = {("time", "time"), ("time", "monotonic"), ("datetime", "now"), ("datetime", "utcnow"), ("date", "today")}


def _clock_calls(node: ast.AST) -> list[str]:
    found = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) and isinstance(sub.func.value, ast.Name):
            if (sub.func.value.id, sub.func.attr) in CLOCK:
                found.append(f"{sub.func.value.id}.{sub.func.attr}()")
    return found


def _import_time(tree: ast.Module) -> list[ast.AST]:
    """What runs at import: module statements, class bodies, decorators and default arguments,
    not the bodies of functions."""
    out: list[ast.AST] = []
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out += stmt.decorator_list + stmt.args.defaults + [d for d in stmt.args.kw_defaults if d]
        elif isinstance(stmt, ast.ClassDef):
            body = [s for s in stmt.body if not isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))]
            out += stmt.decorator_list + body
        else:
            out.append(stmt)
    return out


def _per_test_time_uses(tree: ast.Module, nodes: list[ast.AST]) -> list[str]:
    """What reads, at import, the time ``_clock`` sets when a test starts (not set yet then):
    those names themselves, or a call of a module function that reads them (review of
    0faa938e: ``LOCAL`` was built from ``T0`` at import)."""
    funcs = {s.name: s for s in tree.body if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))}
    clock = funcs.get("_clock")
    names = {n for s in ast.walk(clock) if isinstance(s, ast.Global) for n in s.names} if clock else set()
    reads = {name for name, f in funcs.items() if name != "_clock"
             and any(isinstance(n, ast.Name) and n.id in names for n in ast.walk(f))}
    found = []
    for node in nodes:
        assigned = {t.id for t in getattr(node, "targets", []) if isinstance(t, ast.Name)}
        for sub in ast.walk(node):
            if isinstance(sub, ast.Name) and sub.id in names and sub.id not in assigned:
                found.append(sub.id)
            elif isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id in reads:
                found.append(f"{sub.func.id}()")
    return found


def test_no_test_module_reads_the_clock_at_import():
    here = Path(__file__).parent
    bad = {}
    for f in sorted(here.glob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        nodes = _import_time(tree)
        calls = [c for node in nodes for c in _clock_calls(node)] + _per_test_time_uses(tree, nodes)
        if calls:
            bad[f.name] = calls
    assert bad == {}
