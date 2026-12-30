"""Climate and water heater temperature names gain a `native_` prefix.

Home Assistant 2026.11 added the new names and 2027.11 removes the old ones.
https://developers.home-assistant.io/blog/2026/10/08/climate-native-temperature

Older releases only read the old names, so a plain rename breaks the entity for
anyone who has not upgraded (tests/behaviour proves it). By default this rule renames
AND keeps the old names as aliases. Core does not warn about a class that has
both (see `migrate_deprecated_entity_members` in helpers/deprecation.py).
`--modern` renames without aliases.

Only code inside classes that really are climate (or water heater) entities is
touched: `self.device.current_temperature` is somebody else's attribute.
"""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from collections.abc import Iterator

from . import Edit, Finding, Module, Project, Rule, register
from ..project import Klass

NAMES = (
    "current_temperature",
    "target_temperature",
    "target_temperature_high",
    "target_temperature_low",
    "temperature_unit",
)
ATTRS = {f"_attr_{name}": name for name in NAMES}
NATIVE = {f"native_{name}": name for name in NAMES}
NATIVE |= {f"_attr_native_{name}": name for name in NAMES}


class Uses:
    """Where one class mentions the old (and new) names."""

    def __init__(self, klass: Klass) -> None:
        self.defs: dict[str, list] = defaultdict(list)  # def current_temperature
        self.assigns: dict[str, list] = defaultdict(list)  # temperature_unit = ...
        self.attr_targets: dict[str, list] = defaultdict(list)  # _attr_x = ...
        self.body_names: dict[str, list] = defaultdict(list)  # @x.setter
        self.attr_refs: dict[str, list] = defaultdict(list)  # self._attr_x
        self.refs: dict[str, list] = defaultdict(list)  # self.x
        self.super_refs: dict[str, list] = defaultdict(list)  # super().x
        self.strings: dict[str, list] = defaultdict(list)  # getattr(self, "x")
        self.attr_strings: dict[str, list] = defaultdict(list)  # "_attr_x"
        self.native: set[str] = set()  # already uses native_x
        self.guarded: set[str] = set()
        self.module = klass.module
        for statement in klass.node.body:
            self._class_statement(statement)

    def _add(self, table: dict, name: str, node: ast.AST) -> None:
        table[name].append(node)
        if self.module.guarded(node):
            self.guarded.add(name)

    def _class_statement(self, node: ast.stmt) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in NAMES:
                self._add(self.defs, node.name, node)
            elif node.name in NATIVE:
                self.native.add(NATIVE[node.name])
            for decorator in node.decorator_list:
                if (
                    isinstance(decorator, ast.Attribute)
                    and isinstance(decorator.value, ast.Name)
                    and decorator.value.id in NAMES
                ):
                    self._add(self.body_names, decorator.value.id, decorator.value)
            self._function(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if not isinstance(target, ast.Name):
                    continue
                if target.id in NAMES:
                    self._add(self.assigns, target.id, node)
                elif target.id in ATTRS:
                    self._add(self.attr_targets, ATTRS[target.id], target)
                elif target.id in NATIVE:
                    self.native.add(NATIVE[target.id])
            if node.value is not None:
                for child in ast.walk(node.value):
                    if isinstance(child, ast.Name) and child.id in NAMES:
                        self._add(self.body_names, child.id, child)
                    self._string(child)
        elif isinstance(node, (ast.If, ast.Try)):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.stmt):
                    self._class_statement(child)
                elif isinstance(child, ast.ExceptHandler):
                    for inner in child.body:
                        self._class_statement(inner)

    def _function(self, func: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        args = func.args.posonlyargs + func.args.args
        if not args:
            return
        me = args[0].arg
        for node in ast.walk(func):
            self._string(node)
            if isinstance(node, ast.Attribute):
                value = node.value
                if isinstance(value, ast.Name) and value.id == me:
                    if node.attr in NAMES:
                        self._add(self.refs, node.attr, node)
                    elif node.attr in ATTRS:
                        self._add(self.attr_refs, ATTRS[node.attr], node)
                    elif node.attr in NATIVE:
                        self.native.add(NATIVE[node.attr])
                elif (
                    isinstance(value, ast.Call)
                    and isinstance(value.func, ast.Name)
                    and value.func.id == "super"
                ):
                    if node.attr in NAMES:
                        self._add(self.super_refs, node.attr, node)
                    elif node.attr in NATIVE:
                        self.native.add(NATIVE[node.attr])
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in ("getattr", "hasattr", "setattr")
                and len(node.args) >= 2
                and isinstance(node.args[0], ast.Name)
                and node.args[0].id == me
                and isinstance(node.args[1], ast.Constant)
            ):
                wanted = node.args[1].value
                if wanted in NAMES:
                    self._add(self.strings, wanted, node)

    def _string(self, node: ast.AST) -> None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value in ATTRS:
                self._add(self.attr_strings, ATTRS[node.value], node)
            elif node.value in NATIVE and node.value.startswith("_attr_"):
                self.native.add(NATIVE[node.value])

    def defines(self, name: str) -> bool:
        return name in self.defs or name in self.assigns

    def stores(self, name: str) -> bool:
        return any(
            name in table
            for table in (self.attr_targets, self.attr_refs, self.attr_strings)
        )

    def mentions(self, name: str) -> bool:
        return any(
            name in table
            for table in (
                self.defs,
                self.assigns,
                self.attr_targets,
                self.body_names,
                self.attr_refs,
                self.refs,
                self.super_refs,
                self.strings,
                self.attr_strings,
            )
        )


def _function_name_edit(module: Module, func: ast.AST, old: str, new: str) -> Edit:
    start, end = module.span(func)
    match = re.compile(rb"def\s+(" + old.encode() + rb")\b").search(
        module.data, start, end
    )
    return Edit(match.start(1), match.end(1), new)


def _names_an_attribute(klass: Klass, node: ast.Constant) -> bool:
    """Is this "_attr_x" string provably used as an attribute name?

    True for getattr/setattr(self, "_attr_x") and for self.helper("_attr_x")
    when that helper passes the argument to setattr(self, ...). Other strings
    may be saved-data keys, which must not be renamed.
    """
    call = node.parent
    if not isinstance(call, ast.Call) or node not in call.args:
        return False
    index = call.args.index(node)
    func = call.func
    if isinstance(func, ast.Name):
        return (
            func.id in ("getattr", "hasattr", "setattr")
            and index == 1
            and ast.unparse(call.args[0]) == "self"
        )
    if not (isinstance(func, ast.Attribute) and ast.unparse(func.value) == "self"):
        return False
    for owner in (klass, *klass.ancestors()):
        for method in owner.node.body:
            if not isinstance(method, ast.FunctionDef) or method.name != func.attr:
                continue
            params = [a.arg for a in method.args.args[1:]]
            if index >= len(params):
                return False
            return any(
                isinstance(n, ast.Call)
                and ast.unparse(n.func) == "setattr"
                and len(n.args) == 3
                and ast.unparse(n.args[0]) == "self"
                and ast.unparse(n.args[1]) == params[index]
                for n in ast.walk(method)
            )
    return False


def _runtime_names(component, name: str):
    """Places that may set `_attr_<name>` in ways a rename would miss."""
    for klass in component:
        for node in ast.walk(klass.node):
            if (
                isinstance(node, ast.Call)
                and ast.unparse(node.func) == "setattr"
                and len(node.args) == 3
                and ast.unparse(node.args[0]) == "self"
                and isinstance(node.args[1], ast.JoinedStr)
                and ast.unparse(node.args[1])[2:].startswith("_attr_{")
            ):
                return klass, node, "builds attribute names at runtime."
        todo = list(klass.module.tree.body)  # module-level constants
        while todo:
            node = todo.pop()
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if isinstance(node, ast.Constant) and node.value == f"_attr_{name}":
                return klass, node, f'has "_attr_{name}" as a module constant.'
            todo.extend(ast.iter_child_nodes(node))
    return None


def _is_cached(func: ast.AST) -> bool:
    return any("cached_property" in ast.unparse(d) for d in func.decorator_list)


@register
class NativeTemperature(Rule):
    # One rule for both platforms: integrations often share a base class.
    id = "native-temperature"
    summary = "Climate and water heater temperatures gain a native_ prefix"
    platforms = {"climate", "water_heater"}
    removed_in = "2027.11"
    covers = tuple(
        f"homeassistant.components.{platform}.{entity}.{name}"
        for platform, entity in (
            ("climate", "ClimateEntity"),
            ("water_heater", "WaterHeaterEntity"),
        )
        for name in NAMES
    )

    def check(self, project: Project, options) -> Iterator[Finding]:
        derived = {k for k in project.classes if self.platforms & k.platforms()}
        if not derived:
            return
        family = set(derived)
        shared: set[Klass] = set()
        for klass in {a for d in derived for a in d.ancestors()} - derived:
            leaves = [c for c in klass.descendants() if not c.children]
            (family if all(c in derived for c in leaves) else shared).add(klass)

        uses = {klass: Uses(klass) for klass in family | shared}

        for klass in sorted(shared, key=lambda k: (k.module.rel, k.node.lineno)):
            used = [
                n
                for n in NAMES
                if (n in uses[klass].defs or n in uses[klass].attr_refs)
                and n not in uses[klass].native
            ]
            if used:
                yield self.finding(
                    klass.module,
                    klass.node.lineno,
                    f"{klass.name} is also used by other kinds of entity, so "
                    f"{', '.join(used)} was left alone. Check it by hand.",
                )

        seen: set[Klass] = set()
        for start in sorted(family, key=lambda k: (k.module.rel, k.node.lineno)):
            if start in seen:
                continue
            component, todo = set(), [start]
            while todo:
                klass = todo.pop()
                if klass in family and klass not in component:
                    component.add(klass)
                    todo.extend(klass.parents + klass.children)
            seen |= component
            ordered = sorted(component, key=lambda k: (k.module.rel, k.node.lineno))
            yield from self._component(ordered, derived, uses, options.modern)

    def _component(self, component, derived, uses, modern) -> Iterator[Finding]:
        edits: dict[Klass, list[Edit]] = defaultdict(list)
        changed: dict[Klass, set[str]] = defaultdict(set)
        aliases: dict[Klass, list[tuple[str, bool]]] = defaultdict(list)
        storage: dict[Klass, list[str]] = defaultdict(list)

        def manual(klass, node, text):
            return self.finding(klass.module, node.lineno, f"{klass.name}: {text}")

        for name in NAMES:
            users = [k for k in component if uses[k].mentions(name)]
            if not users:
                continue
            native = f"native_{name}"

            if any(name in uses[k].native for k in component):
                # Somebody already started migrating this one. Don't pile on.
                for k in users:
                    leftovers = [
                        f
                        for f in uses[k].defs.get(name, [])
                        if native not in k.module.src(f)
                    ]
                    leftovers += [
                        a
                        for a in uses[k].attr_refs.get(name, [])
                        if isinstance(a.ctx, ast.Store)
                    ]
                    if leftovers and name not in uses[k].guarded:
                        yield manual(
                            k,
                            leftovers[0],
                            f"already uses {native} but still sets {name} too. "
                            "Check that this is deliberate.",
                        )
                continue

            guarded = [k for k in users if name in uses[k].guarded]
            if guarded:
                yield manual(
                    guarded[0],
                    guarded[0].node,
                    f"{name} is inside a version check or fallback, left alone.",
                )
                continue

            blocker = self._blocker(name, component, users, uses, modern)
            if not blocker and any(uses[k].stores(name) for k in component):
                blocker = _runtime_names(component, name)
            if blocker:
                yield manual(*blocker)
                continue

            for k in users:
                use, module = uses[k], k.module
                found = []
                for func in use.defs.get(name, []):
                    found.append(_function_name_edit(module, func, name, native))
                for node in use.body_names.get(name, []):
                    found.append(module.replace(node, native))
                for statement in use.assigns.get(name, []):
                    targets = getattr(statement, "targets", None) or [statement.target]
                    found += [
                        module.replace(t, native)
                        for t in targets
                        if isinstance(t, ast.Name) and t.id == name
                    ]
                for node in use.attr_targets.get(name, []):
                    found.append(module.replace(node, f"_attr_{native}"))
                for node in use.attr_refs.get(name, []):
                    found.append(module.rename_attr(node, f"_attr_{native}"))
                for node in use.super_refs.get(name, []):
                    found.append(module.rename_attr(node, native))
                for node in use.attr_strings.get(name, []):
                    text = module.src(node).replace(f"_attr_{name}", f"_attr_{native}")
                    found.append(module.replace(node, text))
                if modern:
                    for node in use.refs.get(name, []):
                        found.append(module.rename_attr(node, native))
                if found:
                    edits[k] += found
                    changed[k].add(name)

            if modern:
                continue

            # Compatibility aliases for releases that only read the old names.
            for k in users:
                if uses[k].defines(name):
                    cached = any(_is_cached(f) for f in uses[k].defs.get(name, []))
                    aliases[k].append((name, cached))
                    changed[k].add(name)
            if any(uses[k].stores(name) for k in component):
                for top in component:
                    if top not in derived or top.ancestors() & derived:
                        continue
                    above = {top, *top.ancestors()} & set(component)
                    below = {top, *top.descendants()} & set(component)
                    if not any(uses[k].stores(name) for k in above | below):
                        continue
                    if any(uses[k].defines(name) for k in above):
                        continue
                    storage[top].append(name)
                    changed[top].add(name)

            for k in users:
                reachable = {k, *k.ancestors()}
                covered = any(
                    a in storage and name in storage[a]
                    or a in uses and uses[a].defines(name)
                    for a in reachable
                )
                if uses[k].refs.get(name) and not covered:
                    yield manual(
                        k,
                        uses[k].refs[name][0],
                        f"reads self.{name} but never sets it. Switch to "
                        f"self.{native} once HA 2026.11 is your minimum.",
                    )

        for klass in component:
            if not changed[klass]:
                continue
            found = edits[klass]
            if aliases[klass] or storage[klass]:
                found = [*found, self._alias_block(klass, aliases[klass], storage[klass])]
            if not found:
                continue
            names = ", ".join(n for n in NAMES if n in changed[klass])
            how = "renamed to native_" if modern else "native_, aliases kept for older releases"
            yield self.finding(
                klass.module,
                klass.node.lineno,
                f"{klass.name}: {names} → {how}",
                found,
                needs_ha="2026.11" if modern else None,
            )

    def _blocker(self, name, component, users, uses, modern):
        """Return (class, node, reason) if this name can't be rewritten safely."""
        for k in users:
            use = uses[k]
            for node in use.attr_strings.get(name, []):
                if not _names_an_attribute(k, node):
                    return (
                        k,
                        node,
                        f'"_attr_{name}" is used as a string, so {name} was left '
                        "alone. Check it by hand.",
                    )
            if modern and use.strings.get(name):
                return k, use.strings[name][0], f'uses "{name}" as a string.'
            if modern:
                continue
            writes = [
                n for n in use.refs.get(name, []) if isinstance(n.ctx, ast.Store)
            ]
            if writes:
                return k, writes[0], f"writes to self.{name} directly."
            for statement in use.assigns.get(name, []):
                if getattr(statement, "value", None) is None:
                    return k, statement, f"declares {name} without a value."
            if use.super_refs.get(name) and not any(
                uses[a].defines(name) for a in k.ancestors() if a in uses
            ):
                node = use.super_refs[name][0]
                return (
                    k,
                    node,
                    f"calls super().{name} on Home Assistant's own class, which "
                    "can't work on both old and new releases. Try --modern.",
                )
        return None

    def _alias_block(self, klass: Klass, aliases, storage) -> Edit:
        module, body = klass.module, klass.node.body
        indent = module.indent_of(body[0].lineno)
        lines = [
            "",
            "# Home Assistant before 2026.11 reads the old names. Delete this",
            "# block once 2026.11 is the oldest version you support.",
        ]
        for name in storage:
            lines += [
                "@property",
                f"def native_{name}(self):",
                f'    return getattr(self, "_attr_native_{name}", None)',
                "",
            ]
        for name in storage:
            lines.append(f"{name} = native_{name}")
        for name, cached in aliases:
            if cached:
                lines.append(f"{name} = property(lambda self: self.native_{name})")
            else:
                lines.append(f"{name} = native_{name}")
        nl = module.newline
        text = "".join(f"{indent}{line}{nl}" if line else nl for line in lines)
        at = module.line_start(body[-1].end_lineno + 1)
        if at == len(module.data) and not module.data.endswith(b"\n"):
            text = nl + text
        return Edit(at, at, text)

