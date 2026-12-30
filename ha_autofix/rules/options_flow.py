"""Options flows can no longer assign `self.config_entry`.

Since 2025.12 the assignment raises AttributeError and the "Configure" button
fails. Home Assistant provides the property itself (from 2024.12), but not while
`__init__` is running, so reads there use the argument instead.
https://developers.home-assistant.io/blog/2024/11/12/options-flow
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from . import Finding, Project, Rule, register

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _is_own_entry(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "config_entry"
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
    )


@register
class OptionsFlowEntry(Rule):
    id = "options-flow-entry"
    pack = "broken-today"
    summary = "Assigning self.config_entry in an options flow now fails"
    removed_in = "2025.12"
    needs_ha = "2024.12"
    covers = ("homeassistant.config_entries.OptionsFlow.config_entry",)

    def check(self, project: Project, options) -> Iterator[Finding]:
        for klass in project.classes:
            bases = {
                base.rpartition(".")[2]
                for k in (klass, *klass.ancestors())
                for base in k.external_bases
            }
            if not any(base.startswith("OptionsFlow") for base in bases):
                continue
            methods = [n for n in klass.node.body if isinstance(n, FUNCTIONS)]
            if any(method.name == "config_entry" for method in methods):
                continue  # the class defines its own property
            for method in methods:
                yield from self._method(klass, method)

    def _method(self, klass, method) -> Iterator[Finding]:
        module = klass.module
        params = {a.arg for a in method.args.args[1:] + method.args.kwonlyargs}
        for node in ast.walk(method):
            targets = getattr(node, "targets", None) or [getattr(node, "target", None)]
            if not isinstance(node, (ast.Assign, ast.AnnAssign)) or not any(
                _is_own_entry(t) for t in targets
            ):
                continue
            if module.guarded(node):
                continue
            if not (
                method.name == "__init__"
                and len(targets) == 1
                and isinstance(node.value, ast.Name)
                and node.value.id in params
            ):
                yield self.finding(
                    module,
                    node.lineno,
                    f"{klass.name} assigns self.config_entry, which now fails. "
                    "Remove the assignment.",
                )
                continue
            siblings = next(
                block
                for name in ("body", "orelse", "finalbody")
                if node in (block := getattr(node.parent, name, []))
            )
            if len(siblings) == 1:
                edits = [module.replace(node, "pass")]
            else:
                edits = [module.delete_lines(node.lineno, node.end_lineno)]
            edits += [
                module.replace(read, node.value.id)
                for read in ast.walk(method)
                if _is_own_entry(read) and isinstance(read.ctx, ast.Load)
            ]
            yield self.finding(
                module,
                node.lineno,
                f"{klass.name}: removed the self.config_entry assignment",
                edits,
            )
