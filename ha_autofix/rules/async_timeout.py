"""`async_timeout` is no longer a Home Assistant dependency.

On pip and Core installs `import async_timeout` fails; the official images still
happen to ship it. `asyncio.timeout` (Python 3.11+) does the same job and raises
the same TimeoutError, so `async with` uses swap one for one.
"""

from __future__ import annotations

import ast
import json
import sys
from collections.abc import Iterator

from . import Edit, Finding, Module, Project, Rule, register

SWAPS = ("timeout", "timeout_at")


def _declared(module: Module) -> bool:
    """The integration lists async_timeout itself, so it gets installed."""
    for folder in list(module.path.parents)[:4]:
        manifest = folder / "manifest.json"
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
                return any(
                    r.lower().replace("_", "-").startswith("async-timeout")
                    for r in data.get("requirements", [])
                )
            except (ValueError, AttributeError):
                return False
    return False


def _plain_async_with(call: ast.Call) -> bool:
    """`async with call:` with nothing that asyncio.timeout does differently."""
    item = call.parent
    return (
        all(k.arg == "delay" for k in call.keywords)
        and isinstance(item, ast.withitem)
        and item.optional_vars is None  # the object's methods differ
        and isinstance(item.parent, ast.AsyncWith)
    )


def _top(node: ast.stmt) -> str:
    name = node.names[0].name if isinstance(node, ast.Import) else node.module
    return (name or "").split(".")[0]


def _stdlib_import(module: Module, text: str) -> Edit:
    """Insert a standard library import where isort would put it."""
    imports = [
        n
        for n in module.tree.body
        if isinstance(n, (ast.Import, ast.ImportFrom))
        and getattr(n, "module", None) != "__future__"
    ]
    stdlib = [n for n in imports if _top(n) in sys.stdlib_module_names]
    nl, gap = module.newline, ""
    if stdlib:
        later = next((n for n in stdlib if _top(n) > "asyncio"), None)
        line = later.lineno if later else stdlib[-1].end_lineno + 1
    else:
        line, gap = imports[0].lineno, nl
    at = module.line_start(line)
    return Edit(at, at, f"{text}{nl}{gap}")


@register
class AsyncTimeout(Rule):
    id = "async-timeout"
    pack = "broken-today"
    summary = "import async_timeout can fail; use asyncio.timeout"
    removed_in = "2026"
    covers = ("async_timeout.timeout",)

    def check(self, project: Project, options) -> Iterator[Finding]:
        for module in project.modules:
            statements = [
                n
                for n in module.nodes
                if (
                    isinstance(n, ast.Import)
                    and any(a.name == "async_timeout" for a in n.names)
                )
                or (isinstance(n, ast.ImportFrom) and n.module == "async_timeout")
            ]
            if not statements or _declared(module):
                continue
            if any(module.guarded(n) for n in statements):
                continue
            edits = self._edits(module, statements)
            line = statements[0].lineno
            if edits is None:
                yield self.finding(
                    module,
                    line,
                    "async_timeout may be missing on current Home Assistant. "
                    "Switch to asyncio.timeout by hand.",
                )
            else:
                yield self.finding(
                    module, line, "async_timeout → asyncio.timeout", edits
                )

    def _edits(self, module: Module, statements) -> list[Edit] | None:
        if len(statements) != 1 or statements[0] not in module.tree.body:
            return None
        statement = statements[0]
        if isinstance(statement, ast.ImportFrom):
            if any(a.name not in SWAPS for a in statement.names):
                return None
            names = {a.asname or a.name for a in statement.names}
            for node in module.nodes:
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in names
                    and not _plain_async_with(node)
                ):
                    return None
            text = module.src(statement).replace("async_timeout", "asyncio", 1)
            return self._move(module, statement, text)

        if len(statement.names) != 1:
            return None
        local = statement.names[0].asname or "async_timeout"
        edits = []
        for node in module.nodes:
            if not (isinstance(node, ast.Name) and node.id == local):
                continue
            attribute = node.parent
            call = getattr(attribute, "parent", None)
            if not (
                isinstance(attribute, ast.Attribute)
                and attribute.attr in SWAPS
                and isinstance(call, ast.Call)
                and call.func is attribute
                and _plain_async_with(call)
            ):
                return None
            edits.append(module.replace(node, "asyncio"))
        has_asyncio = any(
            isinstance(n, ast.Import)
            and any(a.name == "asyncio" and not a.asname for a in n.names)
            for n in module.tree.body
        )
        if has_asyncio:
            edits.append(
                module.delete_lines(statement.lineno, statement.end_lineno)
            )
            return edits
        return edits + self._move(module, statement, "import asyncio")

    def _move(self, module: Module, statement, text: str) -> list[Edit]:
        """Replace an old third-party import with a standard library one."""
        add = _stdlib_import(module, text)
        start = module.line_start(statement.lineno)
        if add.start == module.line_start(statement.end_lineno + 1) or (
            add.start == start
        ):
            return [module.replace(statement, text)]
        return [add, module.delete_lines(statement.lineno, statement.end_lineno)]
