"""`async_forward_entry_setup` was removed in 2025.6.

The replacement takes a list and has to be awaited, so three common shapes are
rewritten: a plain await, a scheduled task (often in a loop), and
`asyncio.gather` over the platforms. Anything else is reported.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from . import Finding, Module, Project, Rule, register
from ..devices import functions_around

OLD = "async_forward_entry_setup"
SCHEDULERS = ("async_create_task", "async_add_job", "create_task")


@register
class ForwardEntrySetup(Rule):
    id = "forward-entry-setup"
    pack = "broken-today"
    summary = "async_forward_entry_setup is gone; use ..._setups"
    removed_in = "2025.6"
    covers = (f"homeassistant.config_entries.ConfigEntries.{OLD}",)

    def check(self, project: Project, options) -> Iterator[Finding]:
        for module in project.modules:
            for call in module.nodes:
                if not (
                    isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Attribute)
                    and call.func.attr == OLD
                    and ast.unparse(call.func.value).endswith("config_entries")
                ) or module.guarded(call):
                    continue
                edit = self._edit(module, call)
                if edit:
                    yield self.finding(
                        module, call.lineno, f"{OLD} → {OLD}s", [edit]
                    )
                else:
                    yield self.finding(
                        module,
                        call.lineno,
                        f"{OLD} was removed. Await {OLD}s(entry, platforms) instead.",
                    )

    def _new(self, module: Module, at: ast.AST, receiver, entry, platforms, prefix):
        """The new call, wrapped if the line would be too long."""
        head = f"{prefix}{receiver}.{OLD}s("
        arguments = f"{entry}, {platforms}"
        if at.col_offset + len(head) + len(arguments) + 1 <= 88:
            return f"{head}{arguments})"
        nl, indent = module.newline, module.indent_of(at.lineno)
        return f"{head}{nl}{indent}    {arguments}{nl}{indent})"

    def _edit(self, module: Module, call: ast.Call):
        if len(call.args) != 2 or call.keywords:
            return None
        receiver = module.src(call.func.value)
        entry, platform = (module.src(a) for a in call.args)
        function = next(functions_around(call), None)
        if not isinstance(function, ast.AsyncFunctionDef):
            return None
        parent = call.parent

        # await hass.config_entries.async_forward_entry_setup(entry, "sensor")
        if isinstance(parent, ast.Await) and isinstance(parent.parent, ast.Expr):
            new = self._new(module, parent, receiver, entry, f"[{platform}]", "await ")
            return module.replace(parent, new)

        # hass.async_create_task(...), often inside `for platform in PLATFORMS:`
        if (
            isinstance(parent, ast.Call)
            and isinstance(parent.func, ast.Attribute)
            and parent.func.attr in SCHEDULERS
            and parent.args[:1] == [call]
            and isinstance(parent.parent, ast.Expr)
        ):
            statement, loop = parent.parent, parent.parent.parent
            if (
                isinstance(loop, ast.For)
                and loop.body == [statement]
                and not loop.orelse
                and isinstance(loop.target, ast.Name)
                and platform == loop.target.id
                and loop.target.id not in entry
            ):
                platforms = module.src(loop.iter)
                new = self._new(module, loop, receiver, entry, platforms, "await ")
                return module.replace(loop, new)
            new = self._new(
                module, parent, receiver, entry, f"[{platform}]", "await "
            )
            return module.replace(parent, new)

        # await asyncio.gather(*[... for platform in PLATFORMS])
        if isinstance(parent, (ast.ListComp, ast.GeneratorExp)):
            star = parent.parent
            gather = getattr(star, "parent", None)
            waited = getattr(gather, "parent", None)
            if not (
                parent.elt is call
                and len(parent.generators) == 1
                and isinstance(star, ast.Starred)
                and isinstance(gather, ast.Call)
                and module.resolve(gather.func) == "asyncio.gather"
                and gather.args == [star]
                and isinstance(waited, ast.Await)
                and isinstance(waited.parent, ast.Expr)
            ):
                return None
            loop = parent.generators[0]
            if not isinstance(loop.target, ast.Name) or loop.target.id != platform:
                return None
            platforms = module.src(loop.iter)
            if loop.ifs:
                tests = " ".join(f"if {module.src(test)}" for test in loop.ifs)
                platforms = f"[{platform} for {platform} in {platforms} {tests}]"
            new = self._new(module, waited, receiver, entry, platforms, "await ")
            return module.replace(waited, new)
        return None
