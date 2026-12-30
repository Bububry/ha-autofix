"""Work out which variables are a DeviceRegistry or a DeviceEntry.

Names like `.devices` and `.config_entries` mean other things on other objects
(`hass.config_entries`, `coordinator.devices`), so rules only edit code where
the object's type can be shown from the code itself.
"""

from __future__ import annotations

import ast

from .project import Module

DR = "homeassistant.helpers.device_registry"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def functions_around(node: ast.AST):
    while node is not None:
        if isinstance(node, FUNCTIONS):
            yield node
        node = getattr(node, "parent", None)


def annotated(module: Module, annotation: ast.AST | None, name: str) -> bool:
    """Does the annotation mention device_registry.<name>?"""
    if annotation is None:
        return False
    return any(
        isinstance(n, (ast.Name, ast.Attribute)) and module.resolve(n) == f"{DR}.{name}"
        for n in ast.walk(annotation)
    )


def is_factory(module: Module, expr: ast.AST | None) -> bool:
    return (
        isinstance(expr, ast.Call) and module.resolve(expr.func) == f"{DR}.async_get"
    )


def _assignments(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                yield target, node.value, None
        elif isinstance(node, ast.AnnAssign):
            yield node.target, node.value, node.annotation
        elif isinstance(node, ast.NamedExpr):
            yield node.target, node.value, None


def is_registry(module: Module, expr: ast.AST) -> bool:
    if is_factory(module, expr):
        return True
    wanted = ast.unparse(expr)
    if wanted.startswith("self."):  # set in one method, used in another
        scopes = [module.tree]
    else:
        scopes = list(functions_around(expr)) or [module.tree]
        scopes.append(None)  # module level
    for scope in scopes:
        if isinstance(scope, FUNCTIONS):
            args = scope.args.posonlyargs + scope.args.args + scope.args.kwonlyargs
            if any(
                a.arg == wanted and annotated(module, a.annotation, "DeviceRegistry")
                for a in args
            ):
                return True
        if scope is None:
            pairs = [
                (t, n.value, None)
                for n in module.tree.body
                if isinstance(n, ast.Assign)
                for t in n.targets
            ]
        else:
            pairs = _assignments(scope)
        for target, value, annotation in pairs:
            if ast.unparse(target) == wanted and (
                is_factory(module, value)
                or annotated(module, annotation, "DeviceRegistry")
            ):
                return True
    return False


def _entry_from_value(module: Module, value: ast.AST | None) -> str | None:
    if isinstance(value, ast.Await):
        value = value.value
    if not isinstance(value, ast.Call) or not isinstance(value.func, ast.Attribute):
        return None
    method = value.func.attr
    safe = (
        "async_get_or_create",
        "async_get_device_by_identifier",
        "async_get_device_by_connection",
    )
    if method not in (*safe, "async_get", "async_get_device"):
        return None
    if not is_registry(module, value.func.value):
        return None
    # async_get / async_get_device can return a read-only "composite" device that
    # spans several config entries, so membership tests on those stay manual.
    return "safe" if method in safe else "unsafe"


def _entry_from_loop(module: Module, iterable: ast.AST) -> str | None:
    if isinstance(iterable, ast.Call):
        target = module.resolve(iterable.func)
        if target == f"{DR}.async_entries_for_config_entry":
            return "safe"
        if target in (
            f"{DR}.async_entries_for_area",
            f"{DR}.async_entries_for_label",
        ):
            return "safe"
        if isinstance(iterable.func, ast.Attribute) and iterable.func.attr == "values":
            iterable = iterable.func.value
    if isinstance(iterable, ast.Attribute) and iterable.attr == "devices":
        return "safe" if is_registry(module, iterable.value) else None
    return None


def device_entry(module: Module, expr: ast.AST) -> str | None:
    """None: not known to be a DeviceEntry. "safe": never composite. "unsafe"."""
    if not isinstance(expr, ast.Name):
        return None
    name = expr.id
    found: set[str] = set()

    node = expr
    while node is not None:  # enclosing comprehensions
        for gen in getattr(node, "generators", []):
            if isinstance(gen.target, ast.Name) and gen.target.id == name:
                if kind := _entry_from_loop(module, gen.iter):
                    return kind
        node = getattr(node, "parent", None)

    for func in functions_around(expr):
        args = func.args.posonlyargs + func.args.args + func.args.kwonlyargs
        for index, arg in enumerate(args):
            if arg.arg != name:
                continue
            if func.name == "async_remove_config_entry_device" and index == 2:
                found.add("safe")
            elif annotated(module, arg.annotation, "DeviceEntry"):
                found.add("unsafe")
        for target, value, annotation in _assignments(func):
            if isinstance(target, ast.Name) and target.id == name:
                if kind := _entry_from_value(module, value):
                    found.add(kind)
                elif annotated(module, annotation, "DeviceEntry"):
                    found.add("unsafe")
        for node in ast.walk(func):
            if (
                isinstance(node, (ast.For, ast.AsyncFor))
                and isinstance(node.target, ast.Name)
                and node.target.id == name
            ):
                if kind := _entry_from_loop(module, node.iter):
                    found.add(kind)
        if found:
            break
    if not found:
        return None
    return "safe" if found == {"safe"} else "unsafe"
