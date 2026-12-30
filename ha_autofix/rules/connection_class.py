"""`CONNECTION_CLASS = config_entries.CONN_CLASS_*` must go before 2027.5.

Home Assistant has ignored the attribute since 2021, so deleting it is safe on
every version. Leaving it breaks the whole config flow once the constant is gone.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from . import Edit, Finding, Project, Rule, register
from ..imports import edit_import

_PREFIX = "homeassistant.config_entries.CONN_CLASS_"


@register
class ConnectionClass(Rule):
    id = "connection-class"
    summary = "Remove CONNECTION_CLASS and the CONN_CLASS_* constants"
    removed_in = "2027.5"
    covers = tuple(
        _PREFIX + name
        for name in ("CLOUD_PUSH", "CLOUD_POLL", "LOCAL_PUSH", "LOCAL_POLL")
    ) + (_PREFIX + "ASSUMED", _PREFIX + "UNKNOWN")

    def check(self, project: Project, options) -> Iterator[Finding]:
        for module in project.modules:
            uses = [
                node
                for node in module.nodes
                if isinstance(node, (ast.Name, ast.Attribute))
                and (module.resolve(node) or "").startswith(_PREFIX)
            ]
            if not uses:
                continue
            edits: list[Edit] = []
            handled: set[ast.AST] = set()
            line = None
            for node in uses:
                statement = node.parent
                if not isinstance(statement, (ast.Assign, ast.AnnAssign)):
                    continue
                klass = statement.parent
                targets = getattr(statement, "targets", None) or [statement.target]
                if (
                    isinstance(klass, ast.ClassDef)
                    and len(targets) == 1
                    and isinstance(targets[0], ast.Name)
                    and targets[0].id == "CONNECTION_CLASS"
                    and not module.guarded(statement)
                ):
                    if len(klass.body) == 1:
                        edits.append(module.replace(statement, "pass"))
                    else:
                        edits.append(
                            module.delete_lines(
                                statement.lineno, statement.end_lineno
                            )
                        )
                    handled.add(node)
                    line = line or statement.lineno

            left = [n for n in uses if n not in handled]
            for node in left:
                yield self.finding(
                    module,
                    node.lineno,
                    f"{module.src(node)} is removed in 2027.5. Delete this use.",
                )

            # Imports of the constants that nothing needs any more.
            still_used = {n.id for n in left if isinstance(n, ast.Name)}
            for node in module.nodes:
                if not (
                    isinstance(node, ast.ImportFrom)
                    and module.import_base(node) == "homeassistant.config_entries"
                ):
                    continue
                dead = {
                    a.asname or a.name
                    for a in node.names
                    if a.name.startswith("CONN_CLASS_")
                } - still_used
                if dead and not module.guarded(node):
                    changes = edit_import(module, node, remove=dead)
                    if changes:
                        edits += changes
                        line = line or node.lineno
            if edits:
                yield self.finding(
                    module, line, "Removed CONNECTION_CLASS / CONN_CLASS_*", edits
                )
