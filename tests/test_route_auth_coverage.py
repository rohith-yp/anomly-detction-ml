"""Static auth-coverage check.

Every Flask route in ``backend/api/`` that mutates state (POST / PUT / PATCH /
DELETE) MUST carry either ``@require_auth`` or ``@require_role(...)``. This
test fails the build the moment a new mutating endpoint is added without one.

A focused allow-list captures the small set of legitimately public endpoints
(login, register, public demo-request creation, public health). Anything else
that lacks a guard is a bug.
"""

from __future__ import annotations

import ast
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent / "backend" / "api"

# Routes that intentionally accept anonymous traffic. Keep this set tight —
# every addition is a security decision and should be reviewed.
PUBLIC_ROUTES: set[tuple[str, str]] = {
    ("POST", "/auth/login"),
    ("POST", "/auth/register"),
    ("POST", "/api/demo-bookings"),
    ("POST", "/api/demo-requests"),
}

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
GUARD_DECORATORS = {"require_auth", "require_role"}


def _decorator_name(decorator: ast.expr) -> str:
    if isinstance(decorator, ast.Call):
        return _decorator_name(decorator.func)
    if isinstance(decorator, ast.Attribute):
        return decorator.attr
    if isinstance(decorator, ast.Name):
        return decorator.id
    return ""


def _route_path_and_methods(decorator: ast.Call) -> tuple[str | None, list[str]]:
    if not decorator.args:
        return None, []
    first_arg = decorator.args[0]
    if not isinstance(first_arg, ast.Constant) or not isinstance(first_arg.value, str):
        return None, []
    path = first_arg.value

    methods: list[str] = ["GET"]
    for kw in decorator.keywords:
        if kw.arg != "methods":
            continue
        if isinstance(kw.value, (ast.List, ast.Tuple)):
            methods = []
            for element in kw.value.elts:
                if isinstance(element, ast.Constant) and isinstance(element.value, str):
                    methods.append(element.value.upper())
    return path, methods


def _is_route_decorator(decorator: ast.expr) -> bool:
    if not isinstance(decorator, ast.Call):
        return False
    name = _decorator_name(decorator.func)
    return name == "route"


def _has_auth_guard(decorators: list[ast.expr]) -> bool:
    for decorator in decorators:
        if _decorator_name(decorator) in GUARD_DECORATORS:
            return True
    return False


def _iter_route_definitions(tree: ast.AST):
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            if not _is_route_decorator(decorator):
                continue
            yield node, decorator


def test_every_mutating_route_has_auth_guard():
    unguarded: list[str] = []
    for source_path in sorted(API_DIR.glob("*.py")):
        if source_path.name in {"__init__.py", "common.py", "security.py", "state.py", "logging_context.py", "socket_events.py"}:
            continue
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        for node, decorator in _iter_route_definitions(tree):
            path, methods = _route_path_and_methods(decorator)
            if path is None:
                continue
            mutating_methods = [method for method in methods if method in MUTATING_METHODS]
            if not mutating_methods:
                continue
            if _has_auth_guard(node.decorator_list):
                continue
            for method in mutating_methods:
                if (method, path) in PUBLIC_ROUTES:
                    continue
                unguarded.append(
                    f"{source_path.name}::{node.name} ({method} {path})"
                )

    assert not unguarded, (
        "Mutating routes missing @require_auth or @require_role: "
        + ", ".join(unguarded)
    )
