"""Load an integration's Python files and answer questions about them.

Rules never edit text themselves. They return `Edit`s (byte ranges plus new
text) and the engine applies them, so formatting and comments survive.
"""

from __future__ import annotations

import ast
import codecs
import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

IGNORE_COMMENT = "# ha-autofix: ignore"
_VERSION_TEST = re.compile(
    r"MAJOR_VERSION|MINOR_VERSION|__version__|HA_?VERSION|AwesomeVersion|version_info",
    re.IGNORECASE,
)
# Home-made switches such as `if _HAS_NATIVE_TEMPERATURE:`
_SWITCH_NAME = re.compile(r"\b_?[A-Z0-9_]*NATIVE[A-Z0-9_]*\b")
_GUARD_ERRORS = {"ImportError", "ModuleNotFoundError", "AttributeError"}


@dataclass(frozen=True)
class Edit:
    """Replace data[start:end] with text."""

    start: int
    end: int
    text: str


class Module:
    """One parsed Python file."""

    def __init__(self, path: Path, rel: str, raw: bytes) -> None:
        self.path = path
        self.rel = rel
        self.bom = raw.startswith(codecs.BOM_UTF8)
        self.data = raw[len(codecs.BOM_UTF8) :] if self.bom else raw
        self.newline = "\r\n" if b"\r\n" in self.data else "\n"
        self.tree = ast.parse(self.data, filename=rel)
        self.nodes = list(ast.walk(self.tree))
        for node in self.nodes:
            for child in ast.iter_child_nodes(node):
                child.parent = node

        parts = rel[: -len(".py")].split("/")
        is_package = parts[-1] == "__init__"
        if is_package:
            parts = parts[:-1]
        self.name = ".".join(parts)
        self.package = self.name if is_package else ".".join(parts[:-1])

        self._line_starts = [0]
        for index, byte in enumerate(self.data):
            if byte == 0x0A:
                self._line_starts.append(index + 1)

        self.imports: dict[str, str] = {}
        self.star_imports: set[str] = set()
        for node in self.nodes:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.asname:
                        self.imports[alias.asname] = alias.name
                    else:
                        top = alias.name.split(".")[0]
                        self.imports[top] = top
            elif isinstance(node, ast.ImportFrom):
                base = self.import_base(node)
                for alias in node.names:
                    if alias.name == "*":
                        self.star_imports.add(base)
                    else:
                        target = f"{base}.{alias.name}" if base else alias.name
                        self.imports[alias.asname or alias.name] = target

    def import_base(self, node: ast.ImportFrom) -> str:
        """Return the absolute module a `from ... import` reads from."""
        if not node.level:
            return node.module or ""
        parts = self.package.split(".") if self.package else []
        if node.level > 1:
            parts = parts[: len(parts) - (node.level - 1)]
        if node.module:
            parts.append(node.module)
        return ".".join(parts)

    def resolve(self, expr: ast.AST) -> str | None:
        """Turn `dr.async_get` into `homeassistant.helpers.device_registry.async_get`."""
        if isinstance(expr, ast.Name):
            return self.imports.get(expr.id)
        if isinstance(expr, ast.Attribute):
            base = self.resolve(expr.value)
            return f"{base}.{expr.attr}" if base else None
        return None

    # Positions. ast columns are UTF-8 byte offsets, which is why data is bytes.
    def offset(self, line: int, col: int) -> int:
        return self._line_starts[line - 1] + col

    def line_start(self, line: int) -> int:
        if line - 1 >= len(self._line_starts):
            return len(self.data)
        return self._line_starts[line - 1]

    def span(self, node: ast.AST) -> tuple[int, int]:
        return (
            self.offset(node.lineno, node.col_offset),
            self.offset(node.end_lineno, node.end_col_offset),
        )

    def src(self, node: ast.AST) -> str:
        start, end = self.span(node)
        return self.data[start:end].decode("utf-8", "replace")

    def line_text(self, line: int) -> str:
        return self.data[self.line_start(line) : self.line_start(line + 1)].decode(
            "utf-8", "replace"
        )

    def indent_of(self, line: int) -> str:
        text = self.line_text(line)
        return text[: len(text) - len(text.lstrip())]

    def replace(self, node: ast.AST, text: str) -> Edit:
        return Edit(*self.span(node), text)

    def rename_attr(self, node: ast.Attribute, new: str) -> Edit:
        """Rename only the `.name` part of an attribute access."""
        _, end = self.span(node)
        return Edit(end - len(node.attr.encode()), end, new)

    def delete_lines(self, first: int, last: int) -> Edit:
        """Delete whole lines, without leaving a doubled blank line behind."""
        before = self.line_text(first - 1).strip() if first > 1 else "x"
        after = self.line_text(last + 1).strip()
        if not before and not after and self.line_start(last + 1) < len(self.data):
            last += 1
        return Edit(self.line_start(first), self.line_start(last + 1), "")

    def ignored(self, line: int) -> bool:
        return IGNORE_COMMENT in self.line_text(line)

    def guarded(self, node: ast.AST) -> bool:
        """Is this code a fallback for other Home Assistant versions?

        Code inside `try/except ImportError` or `if MAJOR_VERSION ...` exists on
        purpose for old releases, so rules leave it alone.
        """
        child, parent = node, getattr(node, "parent", None)
        while parent is not None:
            if isinstance(parent, ast.Try) and self._catches_version_errors(parent):
                if child in parent.body or isinstance(child, ast.ExceptHandler):
                    return True
            elif isinstance(parent, (ast.If, ast.IfExp)) and child is not parent.test:
                if self._is_version_test(parent.test):
                    return True
            child, parent = parent, getattr(parent, "parent", None)
        return False

    def _catches_version_errors(self, node: ast.Try) -> bool:
        for handler in node.handlers:
            types = handler.type
            if types is None:
                continue
            items = types.elts if isinstance(types, ast.Tuple) else [types]
            if any(isinstance(t, ast.Name) and t.id in _GUARD_ERRORS for t in items):
                return True
        return False

    def _is_version_test(self, test: ast.expr) -> bool:
        source = self.src(test)
        if _VERSION_TEST.search(source) or _SWITCH_NAME.search(source):
            return True
        for node in ast.walk(test):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "hasattr"
                and len(node.args) == 2
            ):
                target = self.resolve(node.args[0]) or ast.unparse(node.args[0])
                wanted = node.args[1]
                if target.startswith("homeassistant") or "registry" in target:
                    return True
                if isinstance(wanted, ast.Constant) and str(wanted.value).startswith(
                    ("native_", "_attr_native_", "async_")
                ):
                    return True
        return False


@dataclass(eq=False)
class Klass:
    """A class defined somewhere in the integration."""

    module: Module
    node: ast.ClassDef

    def __post_init__(self) -> None:
        self.parents: list[Klass] = []
        self.external_bases: list[str] = []
        self.children: list[Klass] = []

    @property
    def name(self) -> str:
        return self.node.name

    def ancestors(self) -> set[Klass]:
        return self._walk("parents")

    def descendants(self) -> set[Klass]:
        return self._walk("children")

    def _walk(self, attr: str) -> set[Klass]:
        seen: set[Klass] = set()
        todo = list(getattr(self, attr))
        while todo:
            item = todo.pop()
            if item not in seen and item is not self:
                seen.add(item)
                todo.extend(getattr(item, attr))
        return seen

    def platforms(self) -> set[str]:
        """Which entity platforms this class belongs to, e.g. {"climate"}."""
        found = set()
        for klass in {self, *self.ancestors()}:
            for base in klass.external_bases:
                if platform := _platform_of(base):
                    found.add(platform)
        return found


def _platform_of(base: str) -> str | None:
    name = base.rpartition(".")[2]
    if name == "ClimateEntity":
        return "climate"
    if name == "WaterHeaterEntity":
        return "water_heater"
    if match := re.match(r"homeassistant\.components\.(\w+)(?:\.(\w+))?", base):
        component, sub = match.groups()
        if sub in ("climate", "water_heater"):  # e.g. components.mqtt.climate
            return sub
        if name.endswith("Entity"):
            return component
    return None


class Project:
    """Every Python file of the integration, plus its class hierarchy."""

    def __init__(self, modules: list[Module]) -> None:
        self.modules = modules

    def module_named(self, dotted: str) -> Module | None:
        """Find the project file that `from <dotted> import ...` reads."""
        absolute = dotted.startswith("custom_components.")
        for module in self.modules:
            if (
                module.name == dotted
                or (dotted and module.name.endswith("." + dotted))
                or (absolute and dotted.endswith("." + module.name))
            ):
                return module
        return None

    @cached_property
    def classes(self) -> list[Klass]:
        classes = [
            Klass(module, node)
            for module in self.modules
            for node in module.nodes
            if isinstance(node, ast.ClassDef)
        ]
        by_module: dict[str, dict[str, Klass]] = {}
        for klass in classes:
            by_module.setdefault(klass.module.name, {})[klass.name] = klass
        modules = {module.name: module for module in self.modules}

        def find(dotted: str, seen: frozenset = frozenset()) -> Klass | None:
            if dotted.startswith("homeassistant.") or dotted in seen:
                return None
            module_name, _, name = dotted.rpartition(".")
            absolute = module_name.startswith("custom_components.")
            for candidate in modules:
                if (
                    candidate == module_name
                    or (module_name and candidate.endswith("." + module_name))
                    or (absolute and module_name.endswith("." + candidate))
                ):
                    if name in by_module.get(candidate, {}):
                        return by_module[candidate][name]
                    if target := modules[candidate].imports.get(name):
                        return find(target, seen | {dotted})
            return None

        for klass in classes:
            module = klass.module
            for base in klass.node.bases:
                if isinstance(base, ast.Subscript):
                    base = base.value
                parent = None
                if isinstance(base, ast.Name):
                    local = by_module.get(module.name, {}).get(base.id)
                    dotted = module.imports.get(base.id, base.id)
                    if local is not None and local is not klass:
                        parent = local
                else:
                    dotted = module.resolve(base) or ast.unparse(base)
                parent = parent or find(dotted)
                if parent is not None and parent is not klass:
                    klass.parents.append(parent)
                    parent.children.append(klass)
                else:
                    klass.external_bases.append(dotted)
        return classes
