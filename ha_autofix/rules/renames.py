"""Renames and moves, described as data in ../packs/*.toml.

Most Home Assistant deprecations are a name changing. Those need no code: add a
block to a pack, or a whole new pack file, plus a test case.
"""

from __future__ import annotations

import ast
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from . import Finding, Module, Project, Rule, add
from ..imports import add_statement, edit_import

PACKS = Path(__file__).parent.parent / "packs"


@dataclass(frozen=True)
class Entry:
    old: str
    removed_in: str
    new: str | None = None
    literal: str | None = None
    needs_ha: str | None = None
    also: tuple[str, ...] = ()

    @property
    def old_module(self) -> str:
        return self.old.partition(":")[0]

    @property
    def old_name(self) -> str:
        return self.old.partition(":")[2]

    @property
    def paths(self) -> list[str]:
        return [f"{m}.{self.old_name}" for m in (self.old_module, *self.also)]


def _bound_names(module: Module) -> set[str]:
    """Names this file defines itself, which must not be rewritten."""
    found = set()
    for node in module.nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            found.add(node.id)
        elif isinstance(node, ast.arg):
            found.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.add(node.name)
    return found


def _exported(module: Module) -> set[str]:
    found = set()
    for node in module.tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets
        ):
            found |= {
                c.value for c in ast.walk(node.value) if isinstance(c, ast.Constant)
            }
    return found


def _in_fstring(node: ast.AST) -> bool:
    while node is not None:
        if isinstance(node, ast.JoinedStr):
            return True
        node = getattr(node, "parent", None)
    return False


class Rename(Rule):
    def __init__(self, rule_id: str, summary: str, entries, pack: str) -> None:
        self.id = rule_id
        self.pack = pack
        self.summary = summary
        self.entries = entries
        self.removed_in = min(
            (e.removed_in for e in entries),
            key=lambda v: [int(part) for part in v.split(".")],
        )
        self.covers = tuple(path for e in entries for path in e.paths)

    def check(self, project: Project, options) -> Iterator[Finding]:
        objects = {p: e for e in self.entries if "." not in e.old_name for p in e.paths}
        members = {p: e for e in self.entries if "." in e.old_name for p in e.paths}
        bound = self._imports(project, objects)
        starred = {s for module in project.modules for s in module.star_imports}
        borrowed = set()  # (file, name) reached as `const.NAME` from another file
        for module in project.modules:
            for node in module.nodes:
                if not isinstance(node, ast.Attribute):
                    continue
                base = module.resolve(node.value) or ""
                if base.startswith("homeassistant"):
                    continue
                source = project.module_named(base)
                if source and node.attr in bound.get(source.rel, {}):
                    borrowed.add((source.rel, node.attr))
        for module in project.modules:
            names = dict(bound.get(module.rel, {}))
            for rel, name in sorted(borrowed):
                if rel == module.rel:
                    yield self.finding(
                        module,
                        names.pop(name)[1].lineno,
                        f"{name} is used by other files through this one. "
                        "Change those by hand.",
                    )
            if names and any(
                module.name == s or module.name.endswith("." + s) for s in starred if s
            ):
                line = min(node.lineno for _, node in names.values())
                yield self.finding(
                    module,
                    line,
                    f"{', '.join(sorted(names))}: another file does `import *` from "
                    "here, so change these by hand.",
                )
                names = {}
            yield from self._module(project, module, names, objects, members)

    def _imports(self, project: Project, objects: dict) -> dict:
        """file -> {local name: (entry, import statement)}, following re-exports."""
        bound: dict[str, dict] = {}
        imports = [
            (module, node)
            for module in project.modules
            for node in module.nodes
            if isinstance(node, ast.ImportFrom)
        ]
        changed = True
        while changed:
            changed = False
            for module, node in imports:
                base = module.import_base(node)
                source = None
                if not base.startswith("homeassistant"):
                    source = project.module_named(base)
                for alias in node.names:
                    local = alias.asname or alias.name
                    if local in bound.get(module.rel, {}):
                        continue
                    entry = objects.get(f"{base}.{alias.name}")
                    if source is not None:
                        origin = bound.get(source.rel, {}).get(alias.name)
                        entry = origin[0] if origin else None
                    if entry:
                        bound.setdefault(module.rel, {})[local] = (entry, node)
                        changed = True
        return bound

    def _attribute(self, module: Module, node: ast.Attribute, entry: Entry):
        """New text for `alias.OLD_NAME`, or None if a person should do it."""
        if entry.literal is not None:
            return None if _in_fstring(node) else f'"{entry.literal}"'
        new_module, _, new_path = entry.new.partition(":")
        if new_module == entry.old_module:
            return f"{module.src(node.value)}.{new_path}"
        inner = node.value
        if entry.old_module.startswith(new_module + ".") and isinstance(
            inner, ast.Attribute
        ):
            return f"{module.src(inner.value)}.{new_path}"
        return None

    def _module(self, project, module, names, objects, members) -> Iterator[Finding]:
        edits, done, versions, removals = [], [], [], []
        plan: dict[ast.ImportFrom, tuple[set, list]] = {}
        fresh: dict[ast.ImportFrom, dict[str, list[str]]] = {}
        first = None

        def record(node, entry, text):
            nonlocal first
            done.append(text)
            removals.append(entry.removed_in)
            versions.append(entry.needs_ha)
            first = node.lineno if first is None else min(first, node.lineno)

        def manual(node, text):
            return self.finding(module, node.lineno, text)

        stores, exported = _bound_names(module), _exported(module)
        for local, (entry, node) in sorted(names.items()):
            if module.guarded(node):
                continue  # a deliberate fallback for older releases
            if any(module.guarded(n) for n in module.nodes
                   if isinstance(n, ast.Name) and n.id == local
                   and isinstance(n.ctx, ast.Store)):
                continue
            if local in stores or local in exported:
                yield manual(
                    node,
                    f"{local} is redefined or re-exported here. Change it by hand.",
                )
                continue
            uses = [
                n
                for n in module.nodes
                if isinstance(n, ast.Name)
                and n.id == local
                and isinstance(n.ctx, ast.Load)
            ]
            remove, _ = plan.setdefault(node, (set(), []))
            if entry.literal is not None:
                if any(_in_fstring(n) for n in uses):
                    yield manual(uses[0], f'{local} is used in an f-string. Use "'
                                 f'{entry.literal}" by hand.')
                    continue
                remove.add(local)
                edits += [module.replace(n, f'"{entry.literal}"') for n in uses]
                record(node, entry, f'{local} → "{entry.literal}"')
                continue

            new_module, _, new_path = entry.new.partition(":")
            new_name, dot, rest = new_path.partition(".")
            moved_only = new_name == entry.old_name and not rest
            if moved_only:
                wanted = new_name if local == new_name else f"{new_name} as {local}"
                replacement = local
            else:
                binding = next(
                    (
                        key
                        for key, value in module.imports.items()
                        if value == f"{new_module}.{new_name}" and key != local
                    ),
                    None,
                )
                wanted = None if binding or not uses else new_name
                if wanted and new_name in stores:
                    yield manual(node, f"{new_name} already means something else here.")
                    continue
                replacement = (binding or new_name) + dot + rest
                edits += [module.replace(n, replacement) for n in uses]
            remove.add(local)
            if wanted:
                if module.import_base(node) == new_module:
                    plan[node][1].append(wanted)
                else:
                    fresh.setdefault(node, {}).setdefault(new_module, []).append(wanted)
            record(node, entry, f"{local} → {new_path if not moved_only else new_module}")

        # `alias.OLD_NAME` and enum members such as `Enum.OLD`.
        for node in module.nodes:
            if not isinstance(node, ast.Attribute) or module.guarded(node):
                continue
            dotted = module.resolve(node)
            if dotted in members:
                entry = members[dotted]
                member = entry.new.rpartition(".")[2]
                edits.append(module.rename_attr(node, member))
                record(node, entry, f"{entry.old_name} → {member}")
            elif dotted in objects:
                entry = objects[dotted]
                replacement = self._attribute(module, node, entry)
                if replacement is None:
                    yield manual(node, f"{module.src(node)} must change by hand.")
                    continue
                edits.append(module.replace(node, replacement))
                record(node, entry, f"{module.src(node)} → {replacement}")

        for node, (remove, extra) in list(plan.items()):
            # Reuse an import of the target module that sits in the same block.
            for new_module in list(fresh.get(node, {})):
                for other in module.nodes:
                    if (
                        isinstance(other, ast.ImportFrom)
                        and other is not node
                        and other.parent is node.parent
                        and not other.level
                        and other.module == new_module
                    ):
                        target = plan.setdefault(other, (set(), []))
                        target[1].extend(fresh[node].pop(new_module))
                        break
        for node, (remove, extra) in plan.items():
            additions = fresh.get(node, {})
            if not remove and not extra and not additions:
                continue
            if remove == {a.asname or a.name for a in node.names} and not extra:
                indent = module.indent_of(node.lineno)
                if additions:
                    statements = [
                        add_statement(module, node, m, n).text.strip()
                        for m, n in additions.items()
                    ]
                    joined = f"{module.newline}{indent}".join(statements)
                    edits.append(module.replace(node, joined))
                    continue
            changes = edit_import(module, node, remove, extra)
            if changes is None:
                yield manual(node, "This import has comments inside. Edit by hand.")
                return
            edits += changes
            edits += [add_statement(module, node, m, n) for m, n in additions.items()]

        if edits:
            shown = ", ".join(done[:3])
            more = f" and {len(done) - 3} more" if len(done) > 3 else ""
            needed = [v for v in versions if v]
            yield self.finding(
                module,
                first,
                shown + more,
                edits,
                needs_ha=max(
                    needed, key=lambda v: [int(p) for p in v.split(".")], default=None
                ),
                removed_in=min(
                    removals, key=lambda v: [int(p) for p in v.split(".")]
                ),
            )


def _load() -> None:
    """Every .toml file in packs/ is loaded. Adding a pack is adding a file."""
    grouped: dict[str, list[Entry]] = {}
    about: dict[str, tuple[str, str]] = {}
    for path in sorted(PACKS.glob("*.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        for block in data["rename"]:
            rule_id = block.pop("rule")
            block["also"] = tuple(block.get("also", ()))
            grouped.setdefault(rule_id, []).append(Entry(**block))
            summary = data.get("rules", {}).get(rule_id, rule_id)
            about[rule_id] = (summary, data["pack"]["name"])
    for rule_id, entries in grouped.items():
        summary, pack = about[rule_id]
        add(Rename(rule_id, summary, entries, pack))


_load()
