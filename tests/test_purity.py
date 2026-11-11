"""The engine is pure (brief 5.2; ARCHITECTURE.md section 3): imports and literals are scanned."""
from __future__ import annotations

import ast
from pathlib import Path

import f1sim

ENGINE = Path(f1sim.__file__).parent / "engine"
ALLOWED_MODULES = {"__future__", "math", "dataclasses", "typing", "numpy"}
ALLOWED_PREFIXES = ("f1sim.models", "f1sim.engine", "f1sim.errors")
FORBIDDEN_CALLS = {"open", "print", "input", "exec", "eval", "__import__"}
# Distinctive regulation values that must come from the regulation files, never from engine code.
FORBIDDEN_NUMBERS = {305, 305000, 260, 7200, 10800, 8.5, 350, 101, 25, 18, 0.9, 90}


def _engine_trees():
    files = sorted(ENGINE.glob("*.py"))
    assert files, "no engine modules found"
    return [(f.name, ast.parse(f.read_text(encoding="utf-8"))) for f in files]


def test_engine_imports_only_numpy_stdlib_maths_and_models():
    for name, tree in _engine_trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                mods = [node.module or ""]
            else:
                continue
            for mod in mods:
                ok = mod.split(".")[0] in ALLOWED_MODULES or mod.startswith(ALLOWED_PREFIXES)
                assert ok, f"{name} imports {mod}"


def test_engine_does_no_io_and_hard_codes_no_regulation_value():
    for name, tree in _engine_trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in FORBIDDEN_CALLS, f"{name} calls {node.func.id}()"
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                assert node.value not in FORBIDDEN_NUMBERS, f"{name} contains the regulation-like literal {node.value}"
